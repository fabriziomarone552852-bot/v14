"""
O(1) SQLAlchemy Core batch loader for `GET /trackers/movies/summary` (`v15.9.13`).
Never hydrates ORM entities and never reads `TMDBMovie.overview`, `UserMovieLog.notes`,
`MovieQuote` rows, or `Interaction` review comments.
"""
from __future__ import annotations

from collections import defaultdict
from datetime import datetime
from typing import Dict, Iterable, List, Optional, Set

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from backend.domains.categories.models import CategoryGenre, UserCategory
from backend.domains.trackers.models import (
    TMDBMovie,
    TrackerReviewTag,
    UserMovieLog,
    UserMovieTracking,
    UserTVPlatform,
)
from backend.domains.trackers.movie_schemas import (
    MovieSummaryCreditItem,
    MovieSummaryResponse,
    MovieSummaryTagCountItem,
    MovieWatchProvider,
)
from backend.domains.trackers.stats_period_utils import ensure_utc
from backend.domains.users.models import User

_CONSTRUCT_CREDIT = MovieSummaryCreditItem.model_construct
_CONSTRUCT_PROVIDER = MovieWatchProvider.model_construct
_CONSTRUCT_TAG_COUNT = MovieSummaryTagCountItem.model_construct
_CONSTRUCT_SUMMARY = MovieSummaryResponse.model_construct


def compute_movie_average_rating(ratings: Iterable[Optional[float]]) -> Optional[float]:
    """
    Calcola la media aritmetica dei voti validi (> 0) in scala DB 1..10.
    Restituisce `None` se nessun log ha voto, garantendo parità 1:1 con `calculateMovieRating` nel frontend.
    """
    total = 0.0
    count = 0
    for val in ratings:
        if val is not None:
            num = float(val)
            if num > 0:
                total += num
                count += 1
    if count == 0:
        return None
    return total / count


def _compact_movie_credits(
    raw_credits: Optional[list],
) -> Optional[List[MovieSummaryCreditItem]]:
    """
    Preserve `None` ("never synced") vs `[]` ("no data / TMDB 404"), while
    stripping `role`, `department` and `profile_path`.
    """
    if raw_credits is None:
        return None
    out: List[MovieSummaryCreditItem] = []
    for item in raw_credits:
        if not isinstance(item, dict):
            continue
        cid = item.get("id")
        cname = item.get("name")
        if isinstance(cid, int) and isinstance(cname, str) and cname.strip():
            out.append(_CONSTRUCT_CREDIT(id=cid, name=cname))
    return out


def _compact_movie_providers(
    raw_providers: Optional[list],
) -> Optional[List[MovieWatchProvider]]:
    if raw_providers is None:
        return None
    out: List[MovieWatchProvider] = []
    for item in raw_providers:
        if isinstance(item, MovieWatchProvider):
            out.append(item)
            continue
        if not isinstance(item, dict):
            continue
        pid = item.get("provider_id")
        pname = item.get("provider_name")
        if isinstance(pid, int) and isinstance(pname, str):
            logo = item.get("logo_path")
            out.append(
                _CONSTRUCT_PROVIDER(
                    provider_id=pid,
                    provider_name=pname,
                    logo_path=logo if isinstance(logo, str) else None,
                )
            )
    return out


def load_user_movie_summary_batch(
    db: Session,
    current_user: User,
) -> List[MovieSummaryResponse]:
    """
    Assemble `List[MovieSummaryResponse]` in 3 O(1) SQLAlchemy Core scalar queries:
    1. Tracked movies + 1:1 TMDB columns (omitting `overview`, `collection_backdrop_path`, `last_sync_at`);
    2. Scalar log rollup (count, avg rating, max watched_at, viewing platforms) joined with `user_movie_tracking`;
    3. Grouped review tag counts per movie (`GROUP BY movie_tmdb_id, category_id`).
    """
    conn = db.connection()
    uid = current_user.id

    # 1. Core scalar scan of tracked movies (no `TMDBMovie.overview`)
    movie_rows = conn.execute(
        select(
            UserMovieTracking.id,
            TMDBMovie.tmdb_id,
            TMDBMovie.title,
            TMDBMovie.original_title,
            TMDBMovie.poster_path,
            TMDBMovie.backdrop_path,
            UserMovieTracking.custom_poster_path,
            UserMovieTracking.custom_backdrop_path,
            TMDBMovie.genres,
            TMDBMovie.runtime,
            TMDBMovie.release_date,
            TMDBMovie.italy_release_date,
            TMDBMovie.vote_average,
            TMDBMovie.collection_id,
            TMDBMovie.collection_name,
            TMDBMovie.collection_poster_path,
            TMDBMovie.watch_providers,
            TMDBMovie.providers_synced_at,
            TMDBMovie.credits_summary,
            UserMovieTracking.status,
            UserMovieTracking.is_rewatching,
            UserMovieTracking.obtained_at,
            UserMovieTracking.added_at,
            UserMovieTracking.updated_at,
        )
        .join(TMDBMovie, TMDBMovie.tmdb_id == UserMovieTracking.movie_tmdb_id)
        .where(UserMovieTracking.user_id == uid)
        .order_by(UserMovieTracking.added_at.desc())
    ).all()

    if not movie_rows:
        return []

    # 2. Core scalar scan of user's movie logs + platform names (no `notes`, no second join to `tmdb_movies`)
    log_counts: Dict[int, int] = defaultdict(int)
    ratings_by_movie: Dict[int, List[float]] = defaultdict(list)
    last_watched_by_movie: Dict[int, datetime] = {}
    platforms_by_movie: Dict[int, Set[str]] = defaultdict(set)

    log_rows = conn.execute(
        select(
            UserMovieLog.movie_tmdb_id,
            UserMovieLog.rating,
            UserMovieLog.watched_at,
            UserTVPlatform.name,
        )
        .join(
            UserMovieTracking,
            (UserMovieTracking.user_id == UserMovieLog.user_id)
            & (UserMovieTracking.movie_tmdb_id == UserMovieLog.movie_tmdb_id),
        )
        .outerjoin(UserTVPlatform, UserTVPlatform.id == UserMovieLog.viewing_platform_id)
        .where(UserMovieLog.user_id == uid)
    ).all()

    for mid_raw, rating_val, watched_at_val, plat_name in log_rows:
        mid = int(mid_raw)
        log_counts[mid] += 1
        if rating_val is not None and float(rating_val) > 0:
            ratings_by_movie[mid].append(float(rating_val))
        if watched_at_val is not None:
            prev_dt = last_watched_by_movie.get(mid)
            if prev_dt is None:
                last_watched_by_movie[mid] = watched_at_val
            else:
                cur_u = ensure_utc(watched_at_val)
                prev_u = ensure_utc(prev_dt)
                if cur_u is not None and (prev_u is None or cur_u > prev_u):
                    last_watched_by_movie[mid] = watched_at_val
        if isinstance(plat_name, str) and plat_name.strip():
            platforms_by_movie[mid].add(plat_name.strip())

    # 3. Core grouped tag counts per movie
    tags_by_movie: Dict[int, List[MovieSummaryTagCountItem]] = defaultdict(list)
    tag_rows = conn.execute(
        select(
            UserMovieLog.movie_tmdb_id,
            UserCategory.id,
            UserCategory.category_name,
            UserCategory.colore,
            func.count(TrackerReviewTag.id),
        )
        .join(UserMovieLog, UserMovieLog.id == TrackerReviewTag.movie_log_id)
        .join(
            UserMovieTracking,
            (UserMovieTracking.user_id == UserMovieLog.user_id)
            & (UserMovieTracking.movie_tmdb_id == UserMovieLog.movie_tmdb_id),
        )
        .join(UserCategory, UserCategory.id == TrackerReviewTag.category_id)
        .where(
            UserMovieLog.user_id == uid,
            UserCategory.genre == CategoryGenre.MEDIA_TAG,
        )
        .group_by(
            UserMovieLog.movie_tmdb_id,
            UserCategory.id,
            UserCategory.category_name,
            UserCategory.colore,
        )
        .order_by(UserCategory.category_name.asc())
    ).all()

    for mid_raw, cat_id, cat_name, cat_color, use_cnt in tag_rows:
        tags_by_movie[int(mid_raw)].append(
            _CONSTRUCT_TAG_COUNT(
                id=int(cat_id),
                category_name=str(cat_name),
                colore=cat_color,
                count=int(use_cnt),
            )
        )

    responses: List[MovieSummaryResponse] = []
    for row in movie_rows:
        (
            trk_id,
            tmdb_id_raw,
            title,
            original_title,
            poster_path,
            backdrop_path,
            custom_poster,
            custom_backdrop,
            genres,
            runtime,
            release_date,
            italy_release_date,
            vote_average,
            collection_id,
            collection_name,
            collection_poster_path,
            watch_providers_raw,
            providers_synced_at,
            credits_raw,
            status_val,
            is_rewatching,
            obtained_at,
            added_at,
            updated_at,
        ) = row
        mid = int(tmdb_id_raw)
        w_cnt = log_counts.get(mid, 0)
        plat_set = platforms_by_movie.get(mid)

        responses.append(
            _CONSTRUCT_SUMMARY(
                id=int(trk_id),
                tmdb_id=mid,
                title=str(title),
                original_title=original_title,
                poster_path=poster_path,
                backdrop_path=backdrop_path,
                custom_poster_path=custom_poster,
                custom_backdrop_path=custom_backdrop,
                genres=genres,
                runtime=runtime,
                release_date=release_date,
                italy_release_date=italy_release_date,
                vote_average=vote_average,
                collection_id=collection_id,
                collection_name=collection_name,
                collection_poster_path=collection_poster_path,
                watch_providers=_compact_movie_providers(watch_providers_raw),
                providers_synced_at=providers_synced_at,
                credits_summary=_compact_movie_credits(credits_raw),
                status=str(status_val),
                is_rewatching=bool(is_rewatching),
                obtained_at=obtained_at,
                is_obtained=bool(obtained_at),
                added_at=added_at,
                updated_at=updated_at,
                watch_count=w_cnt,
                reviews_count=w_cnt,
                my_rating=compute_movie_average_rating(ratings_by_movie.get(mid, ())),
                my_last_watched_at=last_watched_by_movie.get(mid),
                viewing_platforms=sorted(plat_set) if plat_set else [],
                review_tags=tags_by_movie.get(mid, []),
            )
        )

    return responses
