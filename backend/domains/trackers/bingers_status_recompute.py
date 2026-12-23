"""
Shared series tracking status recomputation (`to_watch` / `watching` / `watched`, preserving `dropped`)
used both at the end of Bingers CSV/ZIP imports and after phantom-episode DB cleanup (`v15.9.12.1`).
"""
from __future__ import annotations

from datetime import date, datetime, timezone
from typing import Dict, Iterable, List, Mapping, Optional, Sequence, Set, Tuple
from zoneinfo import ZoneInfo

from sqlalchemy import select
from sqlalchemy.orm import Session

from backend.domains.trackers.models import (
    TMDBEpisode,
    TMDBSeries,
    UserEpisodeLog,
    UserSeriesTracking,
)

ROME_TZ = ZoneInfo("Europe/Rome")
_UPCOMING_ONLY_TMDB_STATUSES = {"returning series", "in production", "planned", "pilot"}


def is_episode_released_for_status(
    ep: TMDBEpisode,
    tmdb_status_norm: str,
    today_rome: date,
) -> bool:
    if ep.air_date is not None:
        return ep.air_date <= today_rome
    return tmdb_status_norm not in _UPCOMING_ONLY_TMDB_STATUSES


def compute_expected_tracking_status(
    current_status: str,
    tmdb_status: Optional[str],
    total_episodes_hint: Optional[int],
    regular_episodes: Sequence[TMDBEpisode],
    watched_ep_ids: Set[int],
    *,
    has_synced_catalog: bool,
    today_rome: date,
) -> str:
    """Compute target `UserSeriesTracking.status` using the exact Bingers end-of-import rule."""
    if current_status == "dropped":
        return "dropped"

    any_watched_eps = sum(1 for ep in regular_episodes if ep.id in watched_ep_ids)
    if any_watched_eps == 0:
        return "to_watch"

    tmdb_status_norm = (tmdb_status or "").strip().lower()
    released_eps = [
        ep
        for ep in regular_episodes
        if is_episode_released_for_status(ep, tmdb_status_norm, today_rome)
    ]
    watched_released_eps = sum(1 for ep in released_eps if ep.id in watched_ep_ids)

    if has_synced_catalog and len(released_eps) > 0:
        expected_total = len(released_eps)
        effective_watched = watched_released_eps
    else:
        expected_total = total_episodes_hint or 0
        effective_watched = any_watched_eps

    if expected_total > 0 and effective_watched >= expected_total:
        return "watched"
    return "watching"


def recompute_imported_series_statuses(
    series_ids: Set[int],
    newly_created_series_ids: Set[int],
    series_cache: Mapping[int, TMDBSeries],
    existing_series_trackings: Mapping[int, UserSeriesTracking],
    episodes_cache: Mapping[Tuple[int, int, int], TMDBEpisode],
    existing_ep_logs: Mapping[int, List[UserEpisodeLog]],
) -> List[int]:
    """
    Recompute in memory the status of each imported TV series (`to_watch` / `watching` / `watched`),
    preserving `dropped`. Returns IDs of pre-existing series lacking synced catalog metadata.
    """
    if not series_ids:
        return []

    now_utc = datetime.now(timezone.utc)
    today_rome = now_utc.astimezone(ROME_TZ).date()
    extra_series_needing_sync: List[int] = []

    eps_by_series: Dict[int, List[TMDBEpisode]] = {}
    for (sid, season_num, _ep_num), ep in episodes_cache.items():
        if season_num > 0 and sid in series_ids:
            eps_by_series.setdefault(sid, []).append(ep)

    watched_ep_ids = {eid for eid, logs in existing_ep_logs.items() if logs}

    for sid in series_ids:
        tracking = existing_series_trackings.get(sid)
        if not tracking or tracking.status == "dropped":
            continue

        series_obj = series_cache.get(sid)
        series_eps = eps_by_series.get(sid, [])

        has_synced_catalog = (sid not in newly_created_series_ids) and any(
            ep.air_date is not None or ep.still_path is not None or ep.overview is not None
            for ep in series_eps
        )
        if sid not in newly_created_series_ids and not has_synced_catalog:
            extra_series_needing_sync.append(sid)

        new_status = compute_expected_tracking_status(
            current_status=tracking.status,
            tmdb_status=series_obj.tmdb_status if series_obj else None,
            total_episodes_hint=series_obj.total_episodes if series_obj else None,
            regular_episodes=series_eps,
            watched_ep_ids=watched_ep_ids,
            has_synced_catalog=has_synced_catalog,
            today_rome=today_rome,
        )
        if tracking.status != new_status:
            tracking.status = new_status
            if new_status == "to_watch":
                tracking.is_rewatching = False
            tracking.updated_at = now_utc

    return extra_series_needing_sync


def recompute_series_tracking_statuses_in_db(
    db: Session,
    series_ids: Iterable[int],
    *,
    apply_changes: bool,
) -> Dict[Tuple[int, int], Tuple[str, str]]:
    """
    Evaluate (and when `apply_changes=True`, update) `UserSeriesTracking.status` for all users
    tracking `series_ids` using the Bingers end-of-import status rule.
    Returns `(user_id, series_tmdb_id) -> (old_status, new_status)`.
    """
    target_sids = sorted(set(series_ids))
    if not target_sids:
        return {}

    now_utc = datetime.now(timezone.utc)
    today_rome = now_utc.astimezone(ROME_TZ).date()

    series_map: Dict[int, TMDBSeries] = {
        s.tmdb_id: s
        for s in db.execute(select(TMDBSeries).where(TMDBSeries.tmdb_id.in_(target_sids))).scalars().all()
    }
    trackings = (
        db.execute(select(UserSeriesTracking).where(UserSeriesTracking.series_tmdb_id.in_(target_sids)))
        .scalars()
        .all()
    )
    reg_eps_by_series: Dict[int, List[TMDBEpisode]] = {}
    for ep in (
        db.execute(
            select(TMDBEpisode).where(
                TMDBEpisode.series_tmdb_id.in_(target_sids),
                TMDBEpisode.season_number > 0,
            )
        )
        .scalars()
        .all()
    ):
        reg_eps_by_series.setdefault(ep.series_tmdb_id, []).append(ep)

    user_ids = sorted({t.user_id for t in trackings})
    watched_by_user: Dict[int, Set[int]] = {uid: set() for uid in user_ids}
    if user_ids:
        rows = db.execute(
            select(UserEpisodeLog.user_id, UserEpisodeLog.episode_id)
            .join(TMDBEpisode, TMDBEpisode.id == UserEpisodeLog.episode_id)
            .where(
                UserEpisodeLog.user_id.in_(user_ids),
                TMDBEpisode.series_tmdb_id.in_(target_sids),
                TMDBEpisode.season_number > 0,
            )
            .distinct()
        ).all()
        for uid, eid in rows:
            watched_by_user.setdefault(int(uid), set()).add(int(eid))

    transitions: Dict[Tuple[int, int], Tuple[str, str]] = {}
    for tr in trackings:
        s_obj = series_map.get(tr.series_tmdb_id)
        s_eps = reg_eps_by_series.get(tr.series_tmdb_id, [])
        has_synced = any(
            ep.air_date is not None or ep.still_path is not None or ep.overview is not None
            for ep in s_eps
        )
        new_st = compute_expected_tracking_status(
            current_status=tr.status,
            tmdb_status=s_obj.tmdb_status if s_obj else None,
            total_episodes_hint=s_obj.total_episodes if s_obj else None,
            regular_episodes=s_eps,
            watched_ep_ids=watched_by_user.get(tr.user_id, set()),
            has_synced_catalog=has_synced,
            today_rome=today_rome,
        )
        transitions[(tr.user_id, tr.series_tmdb_id)] = (tr.status, new_st)
        if apply_changes and tr.status != new_st:
            tr.status = new_st
            if new_st == "to_watch":
                tr.is_rewatching = False
            tr.updated_at = now_utc

    return transitions
