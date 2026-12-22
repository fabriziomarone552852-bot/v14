"""
Configurazione modalita' (`shadow` | `table` | `legacy`) e calcolo puro in memoria
dei fatti indipendenti dal calendario (`StoredProgressRow`) per `user_series_progress`.
"""
from __future__ import annotations

import os
import threading
import time
from dataclasses import dataclass
from datetime import date, datetime
from typing import List, Literal, Optional, Sequence

from sqlalchemy import select
from sqlalchemy.orm import Session

from backend.domains.config.models import Config
from backend.domains.trackers.series_progress_calc import (
    RawEpisodeTuple,
    WatchStatsMap,
)
from backend.domains.trackers.series_stats_utils import DEFAULT_EPISODE_RUNTIME

SeriesProgressMode = Literal["shadow", "table", "legacy"]
VALID_PROGRESS_MODES: tuple[SeriesProgressMode, ...] = ("shadow", "table", "legacy")
CONFIG_KEY_PROGRESS_MODE = "series_progress_mode"
CONFIG_KEY_FALLBACK_COUNT = "series_progress_fallback_count"
RECONCILE_ADVISORY_NAMESPACE = 20261511
_MODE_CACHE_TTL_SECONDS = 5.0

_mode_lock = threading.Lock()
_cached_mode: tuple[float, SeriesProgressMode] | None = None


def invalidate_series_progress_mode_cache() -> None:
    global _cached_mode
    with _mode_lock:
        _cached_mode = None


def _parse_mode(raw_val: str | None) -> SeriesProgressMode | None:
    if not raw_val:
        return None
    norm = raw_val.strip().lower()
    if norm in VALID_PROGRESS_MODES:
        return norm  # type: ignore[return-value]
    return None


def get_series_progress_mode(db: Session, *, bypass_cache: bool = False) -> SeriesProgressMode:
    global _cached_mode
    now_mono = time.monotonic()
    if not bypass_cache:
        with _mode_lock:
            if _cached_mode is not None and (now_mono - _cached_mode[0]) < _MODE_CACHE_TTL_SECONDS:
                return _cached_mode[1]

    resolved: SeriesProgressMode | None = None
    try:
        row_val = db.connection().execute(
            select(Config.value).where(Config.key == CONFIG_KEY_PROGRESS_MODE)
        ).scalar_one_or_none()
        resolved = _parse_mode(str(row_val) if row_val is not None else None)
    except Exception:
        resolved = None

    if resolved is None:
        resolved = _parse_mode(os.environ.get("SERIES_PROGRESS_MODE")) or "shadow"

    with _mode_lock:
        _cached_mode = (now_mono, resolved)
    return resolved


def set_series_progress_mode(db: Session, mode: SeriesProgressMode) -> SeriesProgressMode:
    if mode not in VALID_PROGRESS_MODES:
        raise ValueError(f"Modalita' non valida: {mode!r}")
    existing = db.get(Config, CONFIG_KEY_PROGRESS_MODE)
    desc = "Modalita' lettura progressi Serie TV: shadow (default), table (O(1)), legacy (v15.9.10)"
    if existing is None:
        db.add(Config(key=CONFIG_KEY_PROGRESS_MODE, value=mode, descrizione=desc))
    else:
        existing.value = mode
        if not existing.descrizione:
            existing.descrizione = desc
    db.commit()
    invalidate_series_progress_mode_cache()
    return mode


@dataclass(frozen=True)
class StoredProgressRow:
    user_id: int
    series_tmdb_id: int
    regular_episodes_total: int
    regular_episodes_watched: int
    watched_minutes: int
    last_watched_at: Optional[datetime]
    first_unwatched_ep_id: Optional[int]
    first_unwatched_air_date: Optional[date]
    next_rewatch_ep_id: Optional[int]
    rewatch_remaining_in_cycle: int
    regular_max_air_date: Optional[date]
    regular_undated_count: int
    episode_platforms: List[str]
    computed_at: datetime


@dataclass(frozen=True)
class ReconcileOutcome:
    recomputed_count: int
    orphans_cleaned: int
    lock_timed_out: bool
    unreconciled_series_ids: List[int]


def compute_stored_row_from_raw_tuples(
    *,
    user_id: int,
    series_tmdb_id: int,
    raw_eps: Sequence[RawEpisodeTuple],
    watch_stats_by_ep: WatchStatsMap,
    episode_platforms: Sequence[str],
    computed_at: datetime,
) -> StoredProgressRow:
    """Calcola tutti e soli i fatti indipendenti dal calendario per una singola serie."""
    regular_raw: List[RawEpisodeTuple] = []
    watched_minutes = 0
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
                watched_minutes += st[0] * eff_rt
                lw = st[1]
                if lw is not None and (latest_watched_at is None or lw > latest_watched_at):
                    latest_watched_at = lw

    regular_raw.sort(key=lambda r: (r[1], r[2]))
    reg_total = len(regular_raw)
    reg_watched = 0
    first_unw_id: Optional[int] = None
    first_unw_air: Optional[date] = None
    reg_max_air: Optional[date] = None
    reg_undated = 0
    wcs: List[int] = []

    for ep_id, _sea, _epn, air_dt, rt in regular_raw:
        if air_dt is None:
            reg_undated += 1
        elif reg_max_air is None or air_dt > reg_max_air:
            reg_max_air = air_dt

        st = watch_stats_by_ep.get(ep_id)
        wc, lw = st if st is not None else (0, None)
        wcs.append(wc)

        if wc > 0:
            reg_watched += 1
            eff_rt = rt if (rt and rt > 0) else DEFAULT_EPISODE_RUNTIME
            watched_minutes += wc * eff_rt
        elif first_unw_id is None:
            first_unw_id = ep_id
            first_unw_air = air_dt

        if lw is not None and (latest_watched_at is None or lw > latest_watched_at):
            latest_watched_at = lw

    next_rew_id: Optional[int] = None
    rew_remaining = 0
    if regular_raw:
        max_wc = max(wcs)
        min_wc = min(wcs)
        target_cycle = max_wc + 1 if max_wc == min_wc else max_wc
        for (ep_id, *_rest), wc in zip(regular_raw, wcs):
            if wc < target_cycle:
                if next_rew_id is None:
                    next_rew_id = ep_id
                rew_remaining += 1

    return StoredProgressRow(
        user_id=user_id,
        series_tmdb_id=series_tmdb_id,
        regular_episodes_total=reg_total,
        regular_episodes_watched=reg_watched,
        watched_minutes=watched_minutes,
        last_watched_at=latest_watched_at,
        first_unwatched_ep_id=first_unw_id,
        first_unwatched_air_date=first_unw_air,
        next_rewatch_ep_id=next_rew_id,
        rewatch_remaining_in_cycle=rew_remaining,
        regular_max_air_date=reg_max_air,
        regular_undated_count=reg_undated,
        episode_platforms=sorted(set(episode_platforms)),
        computed_at=computed_at,
    )
