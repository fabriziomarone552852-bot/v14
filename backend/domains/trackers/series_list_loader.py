"""
High-performance batch loader for `GET /trackers/series` (list_user_series).
Replaces per-series and per-episode-log N+1 queries (~23,000 queries for large libraries)
with 8 constant batch queries so catalogs with 200+ series and 10,000+ episodes load in <2s.
"""

from collections import defaultdict
from typing import Dict, List, Optional

from sqlalchemy import select
from sqlalchemy.orm import Session, defer, joinedload

from backend.domains.notifications.models import Interaction
from backend.domains.trackers import repository, review_tag_service, season_service
from backend.domains.trackers.models import (
    TMDBEpisode,
    TVQuote,
    UserEpisodeLog,
    UserSeriesLog,
    UserSeriesTracking,
)
from backend.domains.trackers.schemas import (
    EpisodeLogResponse,
    TVEpisodeResponse,
    TVQuoteResponse,
    TVSeriesResponse,
)
from backend.domains.users.models import User

_CHUNK_SIZE = 500


def _chunked(items: List[int], size: int = _CHUNK_SIZE) -> List[List[int]]:
    return [items[i : i + size] for i in range(0, len(items), size)]


def _build_episode_response_fast(
    tmdb_ep: TMDBEpisode,
    user_logs: List[UserEpisodeLog],
    quotes: List[TVQuote],
    ep_comments_by_log: Dict[int, List[dict]],
    *,
    include_overview: bool = True,
    include_still_path: bool = True,
) -> TVEpisodeResponse:
    logs_resp = [
        EpisodeLogResponse(
            id=log.id,
            rating=log.rating,
            notes=log.notes,
            review_visibility=log.review_visibility,
            viewing_platform_name=log.viewing_platform.name if log.viewing_platform else None,
            watched_at=log.watched_at,
            comments=ep_comments_by_log.get(log.id, []),
        )
        for log in user_logs
    ]

    quotes_resp = [
        TVQuoteResponse(
            id=q.id,
            episode_id=q.episode_id,
            quote_text=q.quote_text,
            created_at=q.created_at,
        )
        for q in quotes
    ]

    return TVEpisodeResponse(
        id=tmdb_ep.id,
        series_tmdb_id=tmdb_ep.series_tmdb_id,
        season_number=tmdb_ep.season_number,
        episode_number=tmdb_ep.episode_number,
        title=tmdb_ep.title,
        overview=tmdb_ep.overview if include_overview else None,
        air_date=tmdb_ep.air_date,
        still_path=tmdb_ep.still_path if include_still_path else None,
        vote_average=tmdb_ep.vote_average,
        is_watched=len(user_logs) > 0,
        watch_count=len(user_logs),
        logs=logs_resp,
        quotes=quotes_resp,
    )


def load_user_series_list_batch(
    db: Session,
    current_user: User,
) -> List[TVSeriesResponse]:
    """Load the full user TV series catalog using constant batch SQL queries."""
    trackings = [t for t in repository.list_user_series(db, current_user.id) if t.tmdb_series]
    if not trackings:
        return []

    series_ids = [t.series_tmdb_id for t in trackings]

    # 1. Batch-load all TMDBEpisode rows for tracked series (deferring heavy episode overview text)
    episodes_by_series: Dict[int, List[TMDBEpisode]] = defaultdict(list)
    for chunk in _chunked(series_ids):
        eps_stmt = (
            select(TMDBEpisode)
            .options(defer(TMDBEpisode.overview))
            .where(TMDBEpisode.series_tmdb_id.in_(chunk))
            .order_by(TMDBEpisode.season_number.asc(), TMDBEpisode.episode_number.asc())
        )
        for ep in db.execute(eps_stmt).scalars().all():
            episodes_by_series[ep.series_tmdb_id].append(ep)

    # 2. Batch-load all UserEpisodeLog rows for this user (with eager viewing_platform)
    logs_by_episode: Dict[int, List[UserEpisodeLog]] = defaultdict(list)
    ep_logs_stmt = (
        select(UserEpisodeLog)
        .options(joinedload(UserEpisodeLog.viewing_platform))
        .where(UserEpisodeLog.user_id == current_user.id)
        .order_by(UserEpisodeLog.watched_at.desc().nullslast(), UserEpisodeLog.id.desc())
    )
    for log in db.execute(ep_logs_stmt).scalars().all():
        logs_by_episode[log.episode_id].append(log)

    # 3. Batch-load all TVQuote rows for this user
    quotes_by_episode: Dict[int, List[TVQuote]] = defaultdict(list)
    quotes_stmt = (
        select(TVQuote)
        .where(TVQuote.user_id == current_user.id)
        .order_by(TVQuote.created_at.desc())
    )
    for q in db.execute(quotes_stmt).scalars().all():
        quotes_by_episode[q.episode_id].append(q)

    # 4. Batch-load all EPISODE_REVIEW_COMMENT interactions for this user's episode logs
    ep_comments_by_log: Dict[int, List[dict]] = defaultdict(list)
    ep_comments_stmt = (
        select(Interaction, User)
        .join(User, User.id == Interaction.author_id)
        .join(UserEpisodeLog, UserEpisodeLog.id == Interaction.reference_id)
        .where(
            Interaction.interaction_type == "EPISODE_REVIEW_COMMENT",
            UserEpisodeLog.user_id == current_user.id,
        )
        .order_by(Interaction.created_at.asc())
    )
    for c_int, c_user in db.execute(ep_comments_stmt).all():
        ep_comments_by_log[c_int.reference_id].append(
            {
                "id": c_int.id,
                "author_id": c_user.id,
                "author_name": c_user.username,
                "author_avatar": c_user.profile_picture_url,
                "text": c_int.content,
                "created_at": c_int.created_at,
            }
        )

    # 5. Batch-load all UserSeriesLog rows + tags + comments
    series_logs_by_tmdb: Dict[int, List[UserSeriesLog]] = defaultdict(list)
    series_log_ids: List[int] = []
    series_logs_stmt = (
        select(UserSeriesLog)
        .where(UserSeriesLog.user_id == current_user.id)
        .order_by(UserSeriesLog.updated_at.desc())
    )
    for slog in db.execute(series_logs_stmt).scalars().all():
        series_logs_by_tmdb[slog.series_tmdb_id].append(slog)
        series_log_ids.append(slog.id)

    series_tags_map = (
        review_tag_service.get_tags_map_for_series_logs(db, series_log_ids)
        if series_log_ids
        else {}
    )

    series_comments_by_log: Dict[int, List[dict]] = defaultdict(list)
    if series_log_ids:
        series_comments_stmt = (
            select(Interaction, User)
            .join(User, User.id == Interaction.author_id)
            .join(UserSeriesLog, UserSeriesLog.id == Interaction.reference_id)
            .where(
                Interaction.interaction_type == "SERIES_REVIEW_COMMENT",
                UserSeriesLog.user_id == current_user.id,
            )
            .order_by(Interaction.created_at.asc())
        )
        for c_int, c_user in db.execute(series_comments_stmt).all():
            series_comments_by_log[c_int.reference_id].append(
                {
                    "id": c_int.id,
                    "author_id": c_user.id,
                    "author_name": c_user.username,
                    "author_avatar": c_user.profile_picture_url,
                    "text": c_int.content,
                    "created_at": c_int.created_at,
                }
            )

    # 6. Batch-load season logs
    season_logs_map = season_service.get_user_season_logs_map(db, current_user.id, series_ids)

    # 7. Assemble responses purely in RAM (0 additional DB queries)
    responses: List[TVSeriesResponse] = []
    for tracking in trackings:
        s = tracking.tmdb_series
        if not s:
            continue

        raw_series_logs = series_logs_by_tmdb.get(tracking.series_tmdb_id, [])
        logs_data = [
            {
                "id": raw_log.id,
                "user_id": raw_log.user_id,
                "series_tmdb_id": raw_log.series_tmdb_id,
                "rating": raw_log.rating,
                "notes": raw_log.notes,
                "review_visibility": raw_log.review_visibility,
                "watched_at": raw_log.watched_at,
                "updated_at": raw_log.updated_at,
                "comments": series_comments_by_log.get(raw_log.id, []),
                "tags": series_tags_map.get(raw_log.id, []),
            }
            for raw_log in raw_series_logs
        ]

        tmdb_eps = episodes_by_series.get(tracking.series_tmdb_id, [])
        ep_responses: List[TVEpisodeResponse] = []
        next_episode_resp: Optional[TVEpisodeResponse] = None

        for tmdb_ep in tmdb_eps:
            ep_logs = logs_by_episode.get(tmdb_ep.id, [])
            ep_quotes = quotes_by_episode.get(tmdb_ep.id, [])
            is_next_candidate = (
                next_episode_resp is None
                and (tmdb_ep.season_number or 0) > 0
                and len(ep_logs) == 0
            )
            ep_resp = _build_episode_response_fast(
                tmdb_ep,
                ep_logs,
                ep_quotes,
                ep_comments_by_log,
                include_overview=False,
                include_still_path=is_next_candidate,
            )
            ep_responses.append(ep_resp)
            if is_next_candidate:
                next_episode_resp = ep_resp

        responses.append(
            TVSeriesResponse(
                id=tracking.id,
                tmdb_id=s.tmdb_id,
                title=s.title,
                original_title=s.original_title,
                overview=s.overview,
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
                credits_summary=s.credits_summary,
                watch_providers=s.watch_providers,
                providers_synced_at=s.providers_synced_at,
                last_sync_at=s.last_sync_at,
                status=tracking.status,
                is_rewatching=getattr(tracking, "is_rewatching", False) or False,
                custom_poster_path=tracking.custom_poster_path,
                custom_backdrop_path=tracking.custom_backdrop_path,
                added_at=tracking.added_at,
                logs=logs_data,
                season_logs=season_logs_map.get(tracking.series_tmdb_id, []),
                updated_at=tracking.updated_at,
                episodes=ep_responses,
                next_episode_to_watch=next_episode_resp,
            )
        )

    return responses
