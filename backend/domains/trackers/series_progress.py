"""
Shared pure computation and O(1) batch SQL loader for TV Series progress,
status, counters, next episode, and Mobile Diary placement.
"""
from __future__ import annotations

from collections import defaultdict
from dataclasses import dataclass, field
from datetime import date, datetime, timedelta, timezone
from typing import Dict, Iterable, List, Literal, Optional, Sequence
from zoneinfo import ZoneInfo

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from backend.domains.trackers.models import (
    TMDBEpisode,
    UserEpisodeLog,
    UserSeriesTracking,
    UserTVPlatform,
)
from backend.domains.trackers.series_stats_utils import DEFAULT_EPISODE_RUNTIME

ROME_TZ = ZoneInfo("Europe/Rome")
UPCOMING_ONLY_SERIES_STATUSES = frozenset(
    {"returning series", "in production", "planned", "pilot"}
)
DiarySectionType = Literal["next", "on_hold", "unstarted"]
_CHUNK_SIZE = 500


def _chunked(items: Sequence[int], size: int = _CHUNK_SIZE) -> List[Sequence[int]]:
    return [items[i : i + size] for i in range(0, len(items), size)]


def ensure_utc_datetime(dt: Optional[datetime]) -> Optional[datetime]:
    if dt is None:
        return None
    if dt.tzinfo is None:
        return dt.replace(tzinfo=timezone.utc)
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


def compute_series_progress(
    meta: SeriesMetaInput,
    episodes: Sequence[EpisodeProgressInput],
    *,
    now_utc: Optional[datetime] = None,
    episode_platforms: Optional[List[str]] = None,
) -> SeriesProgressResult:
    """
    Pure O(E) calculation of counters, canonical status, `next_episode_id` and
    Mobile Diary section for a single series. Tested against the shared JSON
    parity fixture alongside TypeScript.
    """
    effective_now = ensure_utc_datetime(now_utc) or datetime.now(timezone.utc)
    today_rome = effective_now.astimezone(ROME_TZ).date()
    thirty_days_ago = effective_now - timedelta(days=30)

    regular_eps = sorted(
        (e for e in episodes if (e.season_number or 0) > 0),
        key=lambda e: (e.season_number, e.episode_number),
    )

    episodes_total = len(regular_eps)
    available_eps = [
        e
        for e in regular_eps
        if is_episode_available_to_watch(
            e.air_date, meta.first_air_date, meta.tmdb_status, today_rome
        )
    ]
    episodes_aired = len(available_eps)

    episodes_watched = 0
    watched_aired = 0
    watched_minutes = 0
    latest_watched_at: Optional[datetime] = None
    next_episode_id: Optional[int] = None

    available_ids = {e.id for e in available_eps}

    for ep in regular_eps:
        wc = ep.watch_count or 0
        if wc > 0:
            episodes_watched += 1
            if ep.id in available_ids:
                watched_aired += 1
            eff_runtime = ep.runtime if (ep.runtime and ep.runtime > 0) else DEFAULT_EPISODE_RUNTIME
            watched_minutes += wc * eff_runtime
        elif next_episode_id is None:
            next_episode_id = ep.id

        ep_last = ensure_utc_datetime(ep.last_watched_at)
        if ep_last is not None and (latest_watched_at is None or ep_last > latest_watched_at):
            latest_watched_at = ep_last

    # Also include Season 0 watched minutes and latest_watched_at if any specials were logged
    for ep in episodes:
        if (ep.season_number or 0) <= 0 and (ep.watch_count or 0) > 0:
            eff_runtime = ep.runtime if (ep.runtime and ep.runtime > 0) else DEFAULT_EPISODE_RUNTIME
            watched_minutes += (ep.watch_count or 0) * eff_runtime
            ep_last = ensure_utc_datetime(ep.last_watched_at)
            if ep_last is not None and (latest_watched_at is None or ep_last > latest_watched_at):
                latest_watched_at = ep_last

    # Canonical series status (mirrors `_sync_series_status` in `service.py`)
    if meta.tracking_status == "dropped":
        computed_status = "dropped"
    elif episodes_watched == 0:
        computed_status = "to_watch"
    elif episodes_aired > 0 and watched_aired >= episodes_aired:
        computed_status = "watched"
    else:
        computed_status = "watching"

    diary_placement = _compute_diary_placement(
        meta=meta,
        regular_eps=regular_eps,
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


def _compute_diary_placement(
    *,
    meta: SeriesMetaInput,
    regular_eps: Sequence[EpisodeProgressInput],
    available_eps: Sequence[EpisodeProgressInput],
    episodes_watched: int,
    latest_watched_at: Optional[datetime],
    effective_now: datetime,
    today_rome: date,
    thirty_days_ago: datetime,
) -> Optional[DiaryPlacement]:
    if meta.tracking_status == "dropped" or not regular_eps or not available_eps:
        return None

    added_utc = ensure_utc_datetime(meta.added_at) or effective_now
    updated_utc = ensure_utc_datetime(meta.updated_at) or added_utc

    # 1. Unstarted series (0 watched regular episodes and not rewatching)
    if episodes_watched == 0 and not meta.is_rewatching:
        first_ep = available_eps[0]
        return DiaryPlacement(
            section="unstarted",
            episode_id=first_ep.id,
            remaining_after=len(available_eps) - 1,
            last_activity_at=added_utc,
            is_new_release=False,
        )

    # 2. Active rewatch cycle
    if meta.is_rewatching:
        counts = [e.watch_count or 0 for e in available_eps]
        max_wc = max(counts, default=0)
        min_wc = min(counts, default=0)
        target_cycle = max_wc + 1 if max_wc == min_wc else max_wc

        next_rewatch_ep = next((e for e in available_eps if (e.watch_count or 0) < target_cycle), None)
        if next_rewatch_ep is None:
            return None
        remaining = sum(1 for e in available_eps if (e.watch_count or 0) < target_cycle)
        activity_at = latest_watched_at or updated_utc
        section: DiarySectionType = "next" if activity_at >= thirty_days_ago else "on_hold"
        return DiaryPlacement(
            section=section,
            episode_id=next_rewatch_ep.id,
            remaining_after=remaining - 1,
            last_activity_at=activity_at,
            is_new_release=False,
        )

    # 3. Normal first-watch cycle on available episodes
    next_unwatched = next((e for e in available_eps if (e.watch_count or 0) == 0), None)
    if next_unwatched is None:
        return None

    remaining_unwatched = sum(1 for e in available_eps if (e.watch_count or 0) == 0)
    is_aired_dated = next_unwatched.air_date is not None and next_unwatched.air_date <= today_rome

    if latest_watched_at is not None and is_aired_dated and next_unwatched.air_date is not None:
        ep_air_dt = datetime(
            next_unwatched.air_date.year,
            next_unwatched.air_date.month,
            next_unwatched.air_date.day,
            tzinfo=ROME_TZ,
        ).astimezone(timezone.utc)
        is_watched_recently = latest_watched_at >= thirty_days_ago
        is_new_release_recent = ep_air_dt >= thirty_days_ago
        in_next = is_watched_recently or is_new_release_recent
        return DiaryPlacement(
            section="next" if in_next else "on_hold",
            episode_id=next_unwatched.id,
            remaining_after=remaining_unwatched - 1,
            last_activity_at=latest_watched_at if is_watched_recently else ep_air_dt,
            is_new_release=(not is_watched_recently and is_new_release_recent),
        )

    if latest_watched_at is not None:
        in_next = latest_watched_at >= thirty_days_ago
        return DiaryPlacement(
            section="next" if in_next else "on_hold",
            episode_id=next_unwatched.id,
            remaining_after=remaining_unwatched - 1,
            last_activity_at=latest_watched_at,
            is_new_release=False,
        )

    # Historic-only logs (`watched_at IS NULL` on every watched episode): tail of `on_hold`
    return DiaryPlacement(
        section="on_hold",
        episode_id=next_unwatched.id,
        remaining_after=remaining_unwatched - 1,
        last_activity_at=datetime.fromtimestamp(0, tz=timezone.utc),
        is_new_release=False,
    )


def load_progress_batch(
    db: Session,
    user_id: int,
    trackings: Sequence[UserSeriesTracking],
    *,
    now_utc: Optional[datetime] = None,
) -> Dict[int, SeriesProgressResult]:
    """
    Compute `SeriesProgressResult` for all given `trackings` in 3 constant SQL queries
    (independent of library size; works identically for 1 series or 500 series).
    """
    valid_trackings = [t for t in trackings if t.tmdb_series is not None]
    if not valid_trackings:
        return {}

    series_ids = [t.series_tmdb_id for t in valid_trackings]

    # Query 1: lightweight episode columns only (no overview, no still_path, no title)
    raw_eps_by_series: Dict[int, List[ tuple[int, int, int, int, Optional[date], Optional[int]] ]] = defaultdict(list)
    all_ep_ids: List[int] = []
    for chunk in _chunked(series_ids):
        ep_rows = db.execute(
            select(
                TMDBEpisode.id,
                TMDBEpisode.series_tmdb_id,
                TMDBEpisode.season_number,
                TMDBEpisode.episode_number,
                TMDBEpisode.air_date,
                TMDBEpisode.runtime,
            )
            .where(TMDBEpisode.series_tmdb_id.in_(chunk))
            .order_by(TMDBEpisode.season_number.asc(), TMDBEpisode.episode_number.asc())
        ).all()
        for row in ep_rows:
            raw_eps_by_series[row.series_tmdb_id].append(
                (row.id, row.series_tmdb_id, row.season_number, row.episode_number, row.air_date, row.runtime)
            )
            all_ep_ids.append(row.id)

    # Query 2: aggregated watch_count + max(watched_at) per episode for this user
    watch_stats_by_ep: Dict[int, tuple[int, Optional[datetime]]] = {}
    if all_ep_ids:
        if len(series_ids) == 1:
            agg_stmt = (
                select(
                    UserEpisodeLog.episode_id,
                    func.count(UserEpisodeLog.id),
                    func.max(UserEpisodeLog.watched_at),
                )
                .join(TMDBEpisode, TMDBEpisode.id == UserEpisodeLog.episode_id)
                .where(
                    UserEpisodeLog.user_id == user_id,
                    TMDBEpisode.series_tmdb_id == series_ids[0],
                )
                .group_by(UserEpisodeLog.episode_id)
            )
        else:
            agg_stmt = (
                select(
                    UserEpisodeLog.episode_id,
                    func.count(UserEpisodeLog.id),
                    func.max(UserEpisodeLog.watched_at),
                )
                .where(UserEpisodeLog.user_id == user_id)
                .group_by(UserEpisodeLog.episode_id)
            )
        for ep_id, cnt, max_watched in db.execute(agg_stmt).all():
            watch_stats_by_ep[ep_id] = (int(cnt or 0), ensure_utc_datetime(max_watched))

    # Query 3: distinct viewing platforms per series on episode logs
    platforms_by_series: Dict[int, List[str]] = defaultdict(list)
    plat_stmt = (
        select(TMDBEpisode.series_tmdb_id, UserTVPlatform.name)
        .join(UserEpisodeLog, UserEpisodeLog.episode_id == TMDBEpisode.id)
        .join(UserTVPlatform, UserTVPlatform.id == UserEpisodeLog.viewing_platform_id)
        .where(
            UserEpisodeLog.user_id == user_id,
            TMDBEpisode.series_tmdb_id.in_(series_ids),
        )
        .distinct()
    )
    for s_id, plat_name in db.execute(plat_stmt).all():
        if plat_name:
            platforms_by_series[s_id].append(plat_name)

    results: Dict[int, SeriesProgressResult] = {}
    for t in valid_trackings:
        s = t.tmdb_series
        if s is None:
            continue
        ep_inputs: List[EpisodeProgressInput] = []
        for ep_id, s_id, sea_num, ep_num, air_dt, rt in raw_eps_by_series.get(t.series_tmdb_id, []):
            wc, last_w = watch_stats_by_ep.get(ep_id, (0, None))
            ep_inputs.append(
                EpisodeProgressInput(
                    id=ep_id,
                    series_tmdb_id=s_id,
                    season_number=sea_num,
                    episode_number=ep_num,
                    air_date=air_dt,
                    runtime=rt,
                    watch_count=wc,
                    last_watched_at=last_w,
                )
            )
        meta = SeriesMetaInput(
            tmdb_id=s.tmdb_id,
            tmdb_status=s.tmdb_status,
            first_air_date=s.first_air_date,
            tracking_status=t.status,
            is_rewatching=bool(getattr(t, "is_rewatching", False)),
            added_at=t.added_at,
            updated_at=t.updated_at,
        )
        results[t.series_tmdb_id] = compute_series_progress(
            meta,
            ep_inputs,
            now_utc=now_utc,
            episode_platforms=sorted(platforms_by_series.get(t.series_tmdb_id, [])),
        )
    return results
