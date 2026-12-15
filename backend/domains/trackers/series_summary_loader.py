"""
O(1) batch loader for `GET /trackers/series/summary` (and single-series summary
recomputation for canonical episode mutation responses).
Never loads episode arrays, overviews, season_logs, or nested review comments.
"""
from __future__ import annotations

from collections import defaultdict
from datetime import datetime
from typing import Dict, List, Optional, Sequence

from sqlalchemy import select
from sqlalchemy.orm import Session

from backend.domains.trackers import repository, review_tag_service
from backend.domains.trackers.models import (
    TMDBEpisode,
    UserSeriesLog,
    UserSeriesTracking,
)
from backend.domains.trackers.schemas import (
    SeriesSummaryCreditItem,
    SeriesSummaryLogItem,
    SeriesSummaryResponse,
    TVEpisodeLiteResponse,
)
from backend.domains.trackers.series_progress import (
    SeriesProgressResult,
    load_progress_batch,
)
from backend.domains.users.models import User


def _compact_credits_summary(
    raw_credits: Optional[list],
) -> Optional[List[SeriesSummaryCreditItem]]:
    """
    Preserve `None` ("never synced") vs `[]` ("no data / TMDB 404"), while
    stripping heavy `role`, `department` and `profile_path` strings.
    """
    if raw_credits is None:
        return None
    compact: List[SeriesSummaryCreditItem] = []
    for item in raw_credits:
        if not isinstance(item, dict):
            continue
        cid = item.get("id")
        cname = item.get("name")
        if isinstance(cid, int) and isinstance(cname, str) and cname.strip():
            compact.append(SeriesSummaryCreditItem(id=cid, name=cname))
    return compact


def load_series_summaries_for_trackings(
    db: Session,
    user_id: int,
    trackings: Sequence[UserSeriesTracking],
    *,
    precomputed_progress: Optional[Dict[int, SeriesProgressResult]] = None,
    now_utc: Optional[datetime] = None,
) -> List[SeriesSummaryResponse]:
    """
    Assemble `SeriesSummaryResponse` rows for the given `trackings` in ~6 constant
    SQL queries (or ~3 if `precomputed_progress` is passed).
    """
    valid_trackings = [t for t in trackings if t.tmdb_series is not None]
    if not valid_trackings:
        return []

    series_ids = [t.series_tmdb_id for t in valid_trackings]
    progress_map = (
        precomputed_progress
        if precomputed_progress is not None
        else load_progress_batch(db, user_id, valid_trackings, now_utc=now_utc)
    )

    # Batch-load series-level reviews (without nested friend comments) + tags
    series_logs_by_tmdb: Dict[int, List[UserSeriesLog]] = defaultdict(list)
    series_log_ids: List[int] = []
    logs_stmt = (
        select(UserSeriesLog)
        .where(
            UserSeriesLog.user_id == user_id,
            UserSeriesLog.series_tmdb_id.in_(series_ids),
        )
        .order_by(UserSeriesLog.updated_at.desc())
    )
    for slog in db.execute(logs_stmt).scalars().all():
        series_logs_by_tmdb[slog.series_tmdb_id].append(slog)
        series_log_ids.append(slog.id)

    series_tags_map = (
        review_tag_service.get_tags_map_for_series_logs(db, series_log_ids)
        if series_log_ids
        else {}
    )

    # Batch-load ONLY the `next_episode_id` rows (at most 1 per series)
    next_ep_ids = [
        prog.next_episode_id
        for prog in progress_map.values()
        if prog.next_episode_id is not None
    ]
    next_ep_by_id: Dict[int, TMDBEpisode] = {}
    if next_ep_ids:
        ep_stmt = select(TMDBEpisode).where(TMDBEpisode.id.in_(next_ep_ids))
        for ep in db.execute(ep_stmt).scalars().all():
            next_ep_by_id[ep.id] = ep

    responses: List[SeriesSummaryResponse] = []
    for tracking in valid_trackings:
        s = tracking.tmdb_series
        if s is None:
            continue
        prog = progress_map.get(tracking.series_tmdb_id)

        logs_resp = [
            SeriesSummaryLogItem(
                id=raw_log.id,
                user_id=raw_log.user_id,
                series_tmdb_id=raw_log.series_tmdb_id,
                rating=raw_log.rating,
                notes=raw_log.notes,
                review_visibility=raw_log.review_visibility,
                watched_at=raw_log.watched_at,
                updated_at=raw_log.updated_at,
                tags=series_tags_map.get(raw_log.id, []),
            )
            for raw_log in series_logs_by_tmdb.get(tracking.series_tmdb_id, [])
        ]

        next_ep_resp: Optional[TVEpisodeLiteResponse] = None
        if prog and prog.next_episode_id is not None:
            nep = next_ep_by_id.get(prog.next_episode_id)
            if nep is not None:
                next_ep_resp = TVEpisodeLiteResponse(
                    id=nep.id,
                    series_tmdb_id=nep.series_tmdb_id,
                    season_number=nep.season_number,
                    episode_number=nep.episode_number,
                    title=nep.title,
                    air_date=nep.air_date,
                    still_path=nep.still_path,
                    vote_average=nep.vote_average,
                    is_watched=False,
                    watch_count=0,
                )

        responses.append(
            SeriesSummaryResponse(
                id=tracking.id,
                tmdb_id=s.tmdb_id,
                title=s.title,
                original_title=s.original_title,
                poster_path=tracking.custom_poster_path or s.poster_path,
                backdrop_path=tracking.custom_backdrop_path or s.backdrop_path,
                tmdb_status=s.tmdb_status,
                genres=s.genres,
                networks=s.networks,
                creators=s.creators,
                total_seasons=s.total_seasons,
                total_episodes=s.total_episodes,
                first_air_date=s.first_air_date,
                last_air_date=s.last_air_date,
                vote_average=s.vote_average,
                watch_providers=s.watch_providers,
                providers_synced_at=s.providers_synced_at,
                credits_summary=_compact_credits_summary(s.credits_summary),
                last_sync_at=s.last_sync_at,
                status=prog.status if prog else tracking.status,
                is_rewatching=bool(getattr(tracking, "is_rewatching", False)),
                custom_poster_path=tracking.custom_poster_path,
                custom_backdrop_path=tracking.custom_backdrop_path,
                added_at=tracking.added_at,
                updated_at=tracking.updated_at,
                logs=logs_resp,
                episodes_total=prog.episodes_total if prog else 0,
                episodes_aired=prog.episodes_aired if prog else 0,
                episodes_watched=prog.episodes_watched if prog else 0,
                watched_minutes=prog.watched_minutes if prog else 0,
                last_watched_at=prog.last_watched_at if prog else None,
                episode_platforms=prog.episode_platforms if prog else [],
                next_episode_to_watch=next_ep_resp,
            )
        )

    return responses


def load_user_series_summary_batch(
    db: Session,
    current_user: User,
    *,
    now_utc: Optional[datetime] = None,
) -> List[SeriesSummaryResponse]:
    trackings = [t for t in repository.list_user_series(db, current_user.id) if t.tmdb_series]
    return load_series_summaries_for_trackings(
        db, current_user.id, trackings, now_utc=now_utc
    )
