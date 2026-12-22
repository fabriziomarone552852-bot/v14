"""
O(1) SQLAlchemy Core batch SQL loader for TV Series progress, re-exporting pure
domain types and calculation functions from `series_progress_calc.py`.
"""
from __future__ import annotations

from collections import defaultdict
from datetime import datetime, timedelta, timezone
from typing import Dict, List, Optional, Sequence, Tuple

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from backend.domains.trackers.models import (
    TMDBEpisode,
    UserEpisodeLog,
    UserSeriesTracking,
    UserTVPlatform,
)
from backend.domains.trackers.series_progress_calc import (
    ROME_TZ,
    UPCOMING_ONLY_SERIES_STATUSES,
    DiaryPlacement,
    DiarySectionType,
    EpisodeProgressInput,
    RawEpisodeTuple,
    SeriesMetaInput,
    SeriesProgressResult,
    WatchStatsMap,
    compute_series_progress,
    compute_series_progress_from_raw_tuples,
    ensure_utc_datetime,
    is_episode_available_to_watch,
)

__all__ = [
    "ROME_TZ",
    "UPCOMING_ONLY_SERIES_STATUSES",
    "DiaryPlacement",
    "DiarySectionType",
    "EpisodeProgressInput",
    "RawEpisodeTuple",
    "SeriesMetaInput",
    "SeriesProgressResult",
    "WatchStatsMap",
    "compute_series_progress",
    "ensure_utc_datetime",
    "is_episode_available_to_watch",
    "load_progress_and_watch_counts_for_metas",
    "load_progress_batch",
]

_SQLITE_CHUNK_SIZE = 500


def _chunked(items: Sequence[int], size: int = _SQLITE_CHUNK_SIZE) -> List[Sequence[int]]:
    return [items[i : i + size] for i in range(0, len(items), size)]


def load_progress_and_watch_counts_for_metas(
    db: Session,
    user_id: int,
    metas: Sequence[SeriesMetaInput],
    *,
    now_utc: Optional[datetime] = None,
    include_platforms: bool = True,
) -> Tuple[Dict[int, SeriesProgressResult], WatchStatsMap]:
    """
    Core batch loader using lightweight tuples (no ORM hydration, no temp-disk
    SQL sort on multi-series chunks, covering index `COUNT(*)` on episode logs).
    """
    if not metas:
        return {}, {}

    effective_now = ensure_utc_datetime(now_utc) or datetime.now(timezone.utc)
    today_rome = effective_now.astimezone(ROME_TZ).date()
    thirty_days_ago = effective_now - timedelta(days=30)

    conn = db.connection()
    series_ids = [m.tmdb_id for m in metas]
    dialect_name = conn.dialect.name
    chunks = (
        _chunked(series_ids, _SQLITE_CHUNK_SIZE)
        if dialect_name == "sqlite" and len(series_ids) > _SQLITE_CHUNK_SIZE
        else [series_ids]
    )

    raw_eps_by_series: Dict[int, List[RawEpisodeTuple]] = defaultdict(list)
    has_any_episodes = False
    for chunk in chunks:
        ep_rows = conn.execute(
            select(
                TMDBEpisode.id,
                TMDBEpisode.series_tmdb_id,
                TMDBEpisode.season_number,
                TMDBEpisode.episode_number,
                TMDBEpisode.air_date,
                TMDBEpisode.runtime,
            ).where(TMDBEpisode.series_tmdb_id.in_(chunk))
        ).all()
        if ep_rows:
            has_any_episodes = True
        for ep_id, s_id, sea_num, ep_num, air_dt, rt in ep_rows:
            raw_eps_by_series[int(s_id)].append((int(ep_id), int(sea_num), int(ep_num), air_dt, rt))

    watch_stats_by_ep: WatchStatsMap = {}
    if has_any_episodes:
        if len(series_ids) == 1:
            agg_stmt = (
                select(
                    UserEpisodeLog.episode_id,
                    func.count(),
                    func.max(UserEpisodeLog.watched_at),
                )
                .join(TMDBEpisode, TMDBEpisode.id == UserEpisodeLog.episode_id)
                .where(
                    UserEpisodeLog.user_id == user_id,
                    TMDBEpisode.series_tmdb_id == series_ids[0],
                )
                .group_by(UserEpisodeLog.episode_id)
            )
        elif len(series_ids) <= 400:
            agg_stmt = (
                select(
                    UserEpisodeLog.episode_id,
                    func.count(),
                    func.max(UserEpisodeLog.watched_at),
                )
                .join(TMDBEpisode, TMDBEpisode.id == UserEpisodeLog.episode_id)
                .where(
                    UserEpisodeLog.user_id == user_id,
                    TMDBEpisode.series_tmdb_id.in_(series_ids),
                )
                .group_by(UserEpisodeLog.episode_id)
            )
        else:
            agg_stmt = (
                select(
                    UserEpisodeLog.episode_id,
                    func.count(),
                    func.max(UserEpisodeLog.watched_at),
                )
                .where(UserEpisodeLog.user_id == user_id)
                .group_by(UserEpisodeLog.episode_id)
            )
        for ep_id, cnt, max_watched in conn.execute(agg_stmt).all():
            watch_stats_by_ep[int(ep_id)] = (int(cnt or 0), ensure_utc_datetime(max_watched))

    platforms_by_series: Dict[int, List[str]] = defaultdict(list)
    if include_platforms and has_any_episodes:
        for chunk in chunks:
            plat_stmt = (
                select(TMDBEpisode.series_tmdb_id, UserTVPlatform.name)
                .join(UserEpisodeLog, UserEpisodeLog.episode_id == TMDBEpisode.id)
                .join(UserTVPlatform, UserTVPlatform.id == UserEpisodeLog.viewing_platform_id)
                .where(
                    UserEpisodeLog.user_id == user_id,
                    TMDBEpisode.series_tmdb_id.in_(chunk),
                )
                .distinct()
            )
            for s_id, plat_name in conn.execute(plat_stmt).all():
                if plat_name:
                    platforms_by_series[int(s_id)].append(str(plat_name))

    results: Dict[int, SeriesProgressResult] = {}
    for meta in metas:
        plats = sorted(platforms_by_series[meta.tmdb_id]) if meta.tmdb_id in platforms_by_series else []
        results[meta.tmdb_id] = compute_series_progress_from_raw_tuples(
            meta,
            raw_eps_by_series.get(meta.tmdb_id, ()),
            watch_stats_by_ep,
            effective_now=effective_now,
            today_rome=today_rome,
            thirty_days_ago=thirty_days_ago,
            episode_platforms=plats,
        )
    return results, watch_stats_by_ep


def load_progress_batch(
    db: Session,
    user_id: int,
    trackings: Sequence[UserSeriesTracking],
    *,
    now_utc: Optional[datetime] = None,
) -> Dict[int, SeriesProgressResult]:
    """Backward-compatible wrapper accepting ORM `UserSeriesTracking` instances."""
    metas = [
        SeriesMetaInput(
            tmdb_id=t.tmdb_series.tmdb_id,
            tmdb_status=t.tmdb_series.tmdb_status,
            first_air_date=t.tmdb_series.first_air_date,
            tracking_status=t.status,
            is_rewatching=bool(getattr(t, "is_rewatching", False)),
            added_at=t.added_at,
            updated_at=t.updated_at,
        )
        for t in trackings
        if t.tmdb_series is not None
    ]
    progress_map, _ = load_progress_and_watch_counts_for_metas(
        db, user_id, metas, now_utc=now_utc, include_platforms=True
    )
    return progress_map
