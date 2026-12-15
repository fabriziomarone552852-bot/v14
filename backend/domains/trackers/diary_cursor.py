"""
Cursor encoding/decoding, Europe/Rome day boundary math, deterministic display
rank helpers, and lightweight DTO builders for TV Series Mobile Diary.
"""
from __future__ import annotations

import base64
import json
from dataclasses import dataclass
from datetime import date, datetime, timedelta, timezone
from typing import Any, Dict, List, Optional, Sequence, Tuple

from backend.domains.trackers.models import (
    TMDBEpisode,
    TMDBSeries,
    UserSeriesTracking,
)
from backend.domains.trackers.schemas import (
    DiaryEpisodeCard,
    DiaryEpisodeLite,
    DiaryHistoryItem,
    DiarySeriesLite,
)
from backend.domains.trackers.series_progress import ROME_TZ, ensure_utc_datetime

MAX_PAGE_ITEMS = 120
_EPOCH_UTC = datetime(1970, 1, 1, tzinfo=timezone.utc)
RankTuple = Tuple[str, int, int, int, int, int, int, int]


def to_js_epoch_ms(dt: datetime) -> int:
    """Exact integer milliseconds since Unix epoch (matches JS `Date.getTime()`)."""
    utc_dt = ensure_utc_datetime(dt)
    assert utc_dt is not None
    delta = utc_dt - _EPOCH_UTC
    return (delta.days * 86400 + delta.seconds) * 1000 + (delta.microseconds // 1000)


def rome_day_str(dt: datetime) -> str:
    utc_dt = ensure_utc_datetime(dt)
    assert utc_dt is not None
    return utc_dt.astimezone(ROME_TZ).date().isoformat()


def rome_day_bounds_utc(day: date) -> Tuple[datetime, datetime]:
    """Convert `[00:00 Europe/Rome, next day 00:00 Europe/Rome)` to UTC in Python."""
    start_rome = datetime(day.year, day.month, day.day, 0, 0, 0, tzinfo=ROME_TZ)
    next_d = day + timedelta(days=1)
    end_rome = datetime(next_d.year, next_d.month, next_d.day, 0, 0, 0, tzinfo=ROME_TZ)
    return start_rome.astimezone(timezone.utc), end_rome.astimezone(timezone.utc)


@dataclass(frozen=True)
class RankedHistoryRow:
    rank: RankTuple
    item: DiaryHistoryItem


def compute_display_ranks_for_items(
    items: Sequence[DiaryHistoryItem],
) -> List[RankedHistoryRow]:
    """
    Assign deterministic display rank identical to `sortDiaryWatchedHistory` in
    `diarySortUtils.ts`:
    `(rome_day, group_max_ms, group_min_log_id, series_tmdb_id, season, episode, ts_ms, log_id)`
    Ascending order = oldest (top of screen) -> newest (bottom, above anchor).
    """
    group_stats: Dict[Tuple[str, int], Tuple[int, int]] = {}
    pre: List[Tuple[DiaryHistoryItem, str, int]] = []

    for it in items:
        day_s = rome_day_str(it.watched_at)
        ts_ms = to_js_epoch_ms(it.watched_at)
        gkey = (day_s, it.series.tmdb_id)
        prev = group_stats.get(gkey)
        if prev is None:
            group_stats[gkey] = (ts_ms, it.log_id)
        else:
            group_stats[gkey] = (max(prev[0], ts_ms), min(prev[1], it.log_id))
        pre.append((it, day_s, ts_ms))

    ranked: List[RankedHistoryRow] = []
    for it, day_s, ts_ms in pre:
        max_ms, min_lid = group_stats[(day_s, it.series.tmdb_id)]
        rank: RankTuple = (
            day_s,
            max_ms,
            min_lid,
            it.series.tmdb_id,
            it.episode.season_number,
            it.episode.episode_number,
            ts_ms,
            it.log_id,
        )
        ranked.append(RankedHistoryRow(rank=rank, item=it))
    return ranked


def encode_diary_cursor(payload: Dict[str, Any]) -> str:
    raw = json.dumps(payload, separators=(",", ":")).encode("utf-8")
    return base64.urlsafe_b64encode(raw).decode("ascii").rstrip("=")


def decode_diary_cursor(cursor: Optional[str]) -> Optional[Dict[str, Any]]:
    if not cursor or not cursor.strip():
        return None
    padded = cursor.strip()
    rem = len(padded) % 4
    if rem:
        padded += "=" * (4 - rem)
    raw = base64.urlsafe_b64decode(padded.encode("ascii"))
    parsed = json.loads(raw.decode("utf-8"))
    return parsed if isinstance(parsed, dict) else None


def build_diary_series_lite(
    tracking: UserSeriesTracking,
    series: TMDBSeries,
) -> DiarySeriesLite:
    return DiarySeriesLite(
        id=tracking.id,
        tmdb_id=series.tmdb_id,
        title=series.title,
        poster_path=tracking.custom_poster_path or series.poster_path,
        custom_poster_path=tracking.custom_poster_path,
        backdrop_path=tracking.custom_backdrop_path or series.backdrop_path,
        tmdb_status=series.tmdb_status,
        status=tracking.status,
        is_rewatching=bool(getattr(tracking, "is_rewatching", False)),
        added_at=tracking.added_at,
        updated_at=tracking.updated_at,
    )


def build_diary_episode_lite(ep: TMDBEpisode, watch_count: int) -> DiaryEpisodeLite:
    return DiaryEpisodeLite(
        id=ep.id,
        series_tmdb_id=ep.series_tmdb_id,
        season_number=ep.season_number,
        episode_number=ep.episode_number,
        title=ep.title,
        air_date=ep.air_date,
        still_path=ep.still_path,
        watch_count=watch_count,
        is_watched=watch_count > 0,
    )


def sort_on_hold_cards(cards: List[DiaryEpisodeCard]) -> List[DiaryEpisodeCard]:
    """Exact mirror of `sortDiaryOnHoldItems` in `diarySortUtils.ts`."""
    def _fallback_ms(c: DiaryEpisodeCard) -> int:
        dt = c.series.updated_at or c.series.added_at
        return to_js_epoch_ms(dt) if dt is not None else 0

    def _cmp_key(c: DiaryEpisodeCard) -> Tuple[int, int, int, int, int]:
        has_air = 1 if c.episode.air_date is not None else 0
        air_ord = c.episode.air_date.toordinal() if c.episode.air_date is not None else -1
        act_ms = to_js_epoch_ms(c.last_activity_at) if c.last_activity_at is not None else 0
        return (has_air, air_ord, act_ms, _fallback_ms(c), c.series.tmdb_id)

    return sorted(cards, key=_cmp_key, reverse=True)
