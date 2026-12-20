"""
Pure domain types and zero-allocation tuple computation for TV Series progress,
canonical status, counters, next episode, and Mobile Diary section placement.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date, datetime, timedelta, timezone
from typing import Dict, List, Literal, Optional, Sequence, Tuple
from zoneinfo import ZoneInfo

from backend.domains.trackers.series_stats_utils import DEFAULT_EPISODE_RUNTIME

ROME_TZ = ZoneInfo("Europe/Rome")
UPCOMING_ONLY_SERIES_STATUSES = frozenset(
    {"returning series", "in production", "planned", "pilot"}
)
DiarySectionType = Literal["next", "on_hold", "unstarted"]
RawEpisodeTuple = Tuple[int, int, int, Optional[date], Optional[int]]
WatchStatsMap = Dict[int, Tuple[int, Optional[datetime]]]


def ensure_utc_datetime(dt: Optional[datetime]) -> Optional[datetime]:
    if dt is None:
        return None
    if dt.tzinfo is None:
        return dt.replace(tzinfo=timezone.utc)
    if dt.tzinfo is timezone.utc:
        return dt
    return dt.astimezone(timezone.utc)


def is_episode_available_to_watch(
    ep_air_date: Optional[date],
    series_first_air_date: Optional[date],
    series_tmdb_status: Optional[str],
    today_rome: date,
) -> bool:
    """Exact Python mirror of `isEpisodeAvailableToWatch` in `diarySortUtils.ts`."""
    if ep_air_date is not None:
        return ep_air_date <= today_rome
    if series_first_air_date is not None and series_first_air_date > today_rome:
        return False
    status_norm = (series_tmdb_status or "").strip().lower()
    if status_norm in UPCOMING_ONLY_SERIES_STATUSES:
        return False
    return True


@dataclass(frozen=True)
class EpisodeProgressInput:
    id: int
    series_tmdb_id: int
    season_number: int
    episode_number: int
    air_date: Optional[date]
    runtime: Optional[int]
    watch_count: int = 0
    last_watched_at: Optional[datetime] = None


@dataclass(frozen=True)
class SeriesMetaInput:
    tmdb_id: int
    tmdb_status: Optional[str]
    first_air_date: Optional[date]
    tracking_status: str
    is_rewatching: bool
    added_at: Optional[datetime]
    updated_at: Optional[datetime]


@dataclass(frozen=True)
class DiaryPlacement:
    section: DiarySectionType
    episode_id: int
    remaining_after: int
    last_activity_at: datetime
    is_new_release: bool = False


@dataclass
class SeriesProgressResult:
    status: str
    episodes_total: int
    episodes_aired: int
    episodes_watched: int
    watched_minutes: int
    last_watched_at: Optional[datetime]
    next_episode_id: Optional[int]
    diary: Optional[DiaryPlacement]
    episode_platforms: List[str] = field(default_factory=list)


def _compute_diary_placement_tuples(
    *,
    meta: SeriesMetaInput,
    has_regular_eps: bool,
    available_eps: Sequence[Tuple[int, Optional[date], int]],
    episodes_watched: int,
    latest_watched_at: Optional[datetime],
    effective_now: datetime,
    today_rome: date,
    thirty_days_ago: datetime,
) -> Optional[DiaryPlacement]:
    if meta.tracking_status == "dropped" or not has_regular_eps or not available_eps:
        return None

    added_utc = ensure_utc_datetime(meta.added_at) or effective_now
    updated_utc = ensure_utc_datetime(meta.updated_at) or added_utc

    if episodes_watched == 0 and not meta.is_rewatching:
        first_ep_id = available_eps[0][0]
        return DiaryPlacement(
            section="unstarted",
            episode_id=first_ep_id,
            remaining_after=len(available_eps) - 1,
            last_activity_at=added_utc,
            is_new_release=False,
        )

    if meta.is_rewatching:
        max_wc = max(wc for _, _, wc in available_eps)
        min_wc = min(wc for _, _, wc in available_eps)
        target_cycle = max_wc + 1 if max_wc == min_wc else max_wc

        next_rew_id: Optional[int] = None
        remaining = 0
        for ep_id, _air_dt, wc in available_eps:
            if wc < target_cycle:
                if next_rew_id is None:
                    next_rew_id = ep_id
                remaining += 1
        if next_rew_id is None:
            return None
        activity_at = latest_watched_at or updated_utc
        section: DiarySectionType = "next" if activity_at >= thirty_days_ago else "on_hold"
        return DiaryPlacement(
            section=section,
            episode_id=next_rew_id,
            remaining_after=remaining - 1,
            last_activity_at=activity_at,
            is_new_release=False,
        )

    next_unw_id: Optional[int] = None
    next_unw_air: Optional[date] = None
    remaining_unwatched = 0
    for ep_id, air_dt, wc in available_eps:
        if wc == 0:
            if next_unw_id is None:
                next_unw_id = ep_id
                next_unw_air = air_dt
            remaining_unwatched += 1
    if next_unw_id is None:
        return None

    if latest_watched_at is not None and next_unw_air is not None and next_unw_air <= today_rome:
        ep_air_dt = datetime(
            next_unw_air.year,
            next_unw_air.month,
            next_unw_air.day,
            tzinfo=ROME_TZ,
        ).astimezone(timezone.utc)
        is_watched_recently = latest_watched_at >= thirty_days_ago
        is_new_release_recent = ep_air_dt >= thirty_days_ago
        in_next = is_watched_recently or is_new_release_recent
        return DiaryPlacement(
            section="next" if in_next else "on_hold",
            episode_id=next_unw_id,
            remaining_after=remaining_unwatched - 1,
            last_activity_at=latest_watched_at if is_watched_recently else ep_air_dt,
            is_new_release=(not is_watched_recently and is_new_release_recent),
        )

    if latest_watched_at is not None:
        in_next = latest_watched_at >= thirty_days_ago
        return DiaryPlacement(
            section="next" if in_next else "on_hold",
            episode_id=next_unw_id,
            remaining_after=remaining_unwatched - 1,
            last_activity_at=latest_watched_at,
            is_new_release=False,
        )

    return DiaryPlacement(
        section="on_hold",
        episode_id=next_unw_id,
        remaining_after=remaining_unwatched - 1,
        last_activity_at=datetime.fromtimestamp(0, tz=timezone.utc),
        is_new_release=False,
    )


def compute_series_progress_from_raw_tuples(
    meta: SeriesMetaInput,
    raw_eps: Sequence[RawEpisodeTuple],
    watch_stats_by_ep: WatchStatsMap,
    *,
    effective_now: datetime,
    today_rome: date,
    thirty_days_ago: datetime,
    episode_platforms: Optional[List[str]] = None,
) -> SeriesProgressResult:
    """Zero-allocation tuple calculation equivalent to `compute_series_progress`."""
    regular_raw: List[RawEpisodeTuple] = []
    special_watched_minutes = 0
    latest_watched_at: Optional[datetime] = None

    for row in raw_eps:
        sea_num = row[1] or 0
        if sea_num > 0:
            regular_raw.append(row)
        else:
            st = watch_stats_by_ep.get(row[0])
            if st is not None and st[0] > 0:
                rt = row[4]
                eff_rt = rt if (rt and rt > 0) else DEFAULT_EPISODE_RUNTIME
                special_watched_minutes += st[0] * eff_rt
                lw = st[1]
                if lw is not None and (latest_watched_at is None or lw > latest_watched_at):
                    latest_watched_at = lw

    regular_raw.sort(key=lambda r: (r[1], r[2]))
    episodes_total = len(regular_raw)

    undated_avail = not (
        meta.first_air_date is not None and meta.first_air_date > today_rome
    ) and ((meta.tmdb_status or "").strip().lower() not in UPCOMING_ONLY_SERIES_STATUSES)

    available_eps: List[Tuple[int, Optional[date], int]] = []
    episodes_watched = 0
    watched_aired = 0
    watched_minutes = special_watched_minutes
    next_episode_id: Optional[int] = None

    for ep_id, _sea_num, _ep_num, air_dt, rt in regular_raw:
        is_avail = (air_dt <= today_rome) if air_dt is not None else undated_avail
        st = watch_stats_by_ep.get(ep_id)
        if st is not None:
            wc, lw = st
        else:
            wc, lw = 0, None

        if is_avail:
            available_eps.append((ep_id, air_dt, wc))

        if wc > 0:
            episodes_watched += 1
            if is_avail:
                watched_aired += 1
            eff_rt = rt if (rt and rt > 0) else DEFAULT_EPISODE_RUNTIME
            watched_minutes += wc * eff_rt
        elif next_episode_id is None:
            next_episode_id = ep_id

        if lw is not None and (latest_watched_at is None or lw > latest_watched_at):
            latest_watched_at = lw

    episodes_aired = len(available_eps)
    if meta.tracking_status == "dropped":
        computed_status = "dropped"
    elif episodes_watched == 0:
        computed_status = "to_watch"
    elif episodes_aired > 0 and watched_aired >= episodes_aired:
        computed_status = "watched"
    else:
        computed_status = "watching"

    diary_placement = _compute_diary_placement_tuples(
        meta=meta,
        has_regular_eps=episodes_total > 0,
        available_eps=available_eps,
        episodes_watched=episodes_watched,
        latest_watched_at=latest_watched_at,
        effective_now=effective_now,
        today_rome=today_rome,
        thirty_days_ago=thirty_days_ago,
    )

    return SeriesProgressResult(
        status=computed_status,
        episodes_total=episodes_total,
        episodes_aired=episodes_aired,
        episodes_watched=episodes_watched,
        watched_minutes=watched_minutes,
        last_watched_at=latest_watched_at,
        next_episode_id=next_episode_id,
        diary=diary_placement,
        episode_platforms=list(episode_platforms or []),
    )


def compute_series_progress(
    meta: SeriesMetaInput,
    episodes: Sequence[EpisodeProgressInput],
    *,
    now_utc: Optional[datetime] = None,
    episode_platforms: Optional[List[str]] = None,
) -> SeriesProgressResult:
    """Pure O(E) calculation tested against the shared JSON parity fixture."""
    effective_now = ensure_utc_datetime(now_utc) or datetime.now(timezone.utc)
    today_rome = effective_now.astimezone(ROME_TZ).date()
    thirty_days_ago = effective_now - timedelta(days=30)

    raw_eps: List[RawEpisodeTuple] = [
        (e.id, e.season_number, e.episode_number, e.air_date, e.runtime) for e in episodes
    ]
    watch_stats: WatchStatsMap = {
        e.id: (int(e.watch_count or 0), ensure_utc_datetime(e.last_watched_at))
        for e in episodes
        if (e.watch_count or 0) > 0 or e.last_watched_at is not None
    }
    return compute_series_progress_from_raw_tuples(
        meta,
        raw_eps,
        watch_stats,
        effective_now=effective_now,
        today_rome=today_rome,
        thirty_days_ago=thirty_days_ago,
        episode_platforms=episode_platforms,
    )
