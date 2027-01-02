"""
Costruttori puri (senza query DB) per Generale Libri Blocco 7C-BIS:
- Proiezioni future (`watchlist_forecast`)
- Binge record (solo sessioni reali + letture iniziate e finite lo stesso giorno)
- Finestre fisse 30g / 365g (`recent_windows`)
- Il Cimitero dei Libri (`graveyard`: abbandonati + in pausa).
"""
from __future__ import annotations

from collections import defaultdict
from datetime import date, datetime, timedelta
import math
from typing import Dict, List, Optional, Sequence, Tuple
from zoneinfo import ZoneInfo

from backend.domains.trackers.book_stats_distributions import (
    build_genres_and_ratings_rereads,
    build_recent_7_days_and_time_trend,
    to_distribution_list,
)
from backend.domains.trackers.book_stats_queries import (
    BookAbandonedStatsRow,
    BookLogStatsRow,
    BookSessionBucketRow,
    TrackedBookStatsRow,
)
from backend.domains.trackers.book_stats_schemas import (
    BookBingeRecordResponse,
    BookGraveyardItem,
    BookGraveyardResponse,
    BookRecentWindowsResponse,
    BookWatchlistForecastResponse,
)

__all__ = [
    "build_genres_and_ratings_rereads",
    "build_graveyard",
    "build_recent_7_days_and_time_trend",
    "build_recent_windows",
    "build_watchlist_forecast",
    "compute_binge_record",
    "to_distribution_list",
]

ROME_TZ = ZoneInfo("Europe/Rome")
DEFAULT_FALLBACK_BOOK_PAGES = 300
MAX_FORECAST_DAYS = 36500


def compute_binge_record(
    *,
    sessions: Sequence[BookSessionBucketRow],
    logs: Sequence[BookLogStatsRow],
    attempts: Sequence[BookAbandonedStatsRow],
    open_drops: Sequence[TrackedBookStatsRow],
    session_day_pages: Optional[Dict[date, int]] = None,
) -> BookBingeRecordResponse:
    """
    Giorno con più pagine lette: SOLO sessioni reali (audiolibri esclusi) e residui di letture
    iniziate e finite lo stesso giorno (`started == end`). Mai pagine distribuite su più giorni.
    """
    if session_day_pages is not None:
        day_totals: Dict[date, int] = defaultdict(int, session_day_pages)
    else:
        day_totals = defaultdict(int)
        for s in sessions:
            if not s.is_audiobook and s.pages_read > 0:
                day_totals[s.session_rome_date] += s.pages_read

    for lg in logs:
        if (
            not lg.is_audiobook
            and lg.finished_date_precision == "day"
            and lg.started_rome_date is not None
            and lg.finished_rome_date is not None
            and lg.started_rome_date == lg.finished_rome_date
            and lg.residual_pages > 0
        ):
            day_totals[lg.finished_rome_date] += lg.residual_pages

    for att in attempts:
        if (
            not att.is_audiobook
            and att.started_rome_date is not None
            and att.dropped_rome_date is not None
            and att.started_rome_date == att.dropped_rome_date
            and att.unlogged_pages > 0
        ):
            day_totals[att.dropped_rome_date] += att.unlogged_pages

    for t in open_drops:
        if (
            not t.is_audiobook
            and t.started_rome_date is not None
            and t.dropped_rome_date is not None
            and t.started_rome_date == t.dropped_rome_date
            and t.dropped_unlogged_pages > 0
        ):
            day_totals[t.dropped_rome_date] += t.dropped_unlogged_pages

    if not day_totals:
        return BookBingeRecordResponse(max_pages=0, best_day=None)

    best_day, best_pages = max(day_totals.items(), key=lambda kv: (kv[1], kv[0]))
    if best_pages <= 0:
        return BookBingeRecordResponse(max_pages=0, best_day=None)
    return BookBingeRecordResponse(max_pages=best_pages, best_day=best_day.isoformat())


def build_watchlist_forecast(
    *,
    tracked: Sequence[TrackedBookStatsRow],
    fallback_avg_pages: Optional[float],
    speed_pages_per_day: Optional[float],
    today_rome: date,
) -> BookWatchlistForecastResponse:
    """
    Pagine residue (`to_read` + mancanti di `reading`, esclusi `on_hold`, `dropped`, `audiobook`).
    Se un libro non ha pagine usa `fallback_avg_pages` (media pagine/libro utente), altrimenti 300.
    """
    fallback_pages = (
        int(round(fallback_avg_pages))
        if (fallback_avg_pages is not None and fallback_avg_pages > 0)
        else DEFAULT_FALLBACK_BOOK_PAGES
    )
    remaining_pages = 0
    for t in tracked:
        if t.status not in ("to_read", "reading"):
            continue
        if (t.preferred_format or "paper").strip().lower() == "audiobook":
            continue
        total_p = t.effective_page_count if t.effective_page_count > 0 else fallback_pages
        if t.status == "to_read":
            remaining_pages += total_p
        else:
            remaining_pages += max(0, total_p - max(0, int(t.current_page or 0)))

    if remaining_pages <= 0 or speed_pages_per_day is None or speed_pages_per_day <= 0:
        return BookWatchlistForecastResponse(
            estimated_date=None,
            remaining_pages=remaining_pages,
            daily_pace=speed_pages_per_day,
        )

    days_needed = min(MAX_FORECAST_DAYS, int(math.ceil(remaining_pages / speed_pages_per_day)))
    est_date = (today_rome + timedelta(days=days_needed)).isoformat()
    return BookWatchlistForecastResponse(
        estimated_date=est_date,
        remaining_pages=remaining_pages,
        daily_pace=round(speed_pages_per_day, 1),
    )


def build_recent_windows(
    *,
    all_logs: Sequence[BookLogStatsRow],
    all_sessions: Sequence[BookSessionBucketRow],
    all_attempts: Sequence[BookAbandonedStatsRow],
    tracked: Sequence[TrackedBookStatsRow],
    today_rome: date,
    session_pages_30d: Optional[int] = None,
    session_pages_365d: Optional[int] = None,
) -> BookRecentWindowsResponse:
    """Finestre fisse ultimi 30 e 365 giorni (non dipendono dal filtro periodo, singolo passaggio)."""
    s30 = today_rome - timedelta(days=29)
    s365 = today_rome - timedelta(days=364)

    b30 = b365 = 0
    p30 = session_pages_30d if session_pages_30d is not None else 0
    p365 = session_pages_365d if session_pages_365d is not None else 0

    if session_pages_30d is None or session_pages_365d is None:
        p30 = p365 = 0
        for s in all_sessions:
            if not s.is_audiobook and s.pages_read > 0 and s.session_rome_date <= today_rome:
                if s.session_rome_date >= s365:
                    p365 += s.pages_read
                    if s.session_rome_date >= s30:
                        p30 += s.pages_read

    for lg in all_logs:
        if lg.finished_date_precision == "day" and lg.finished_rome_date is not None and lg.finished_rome_date <= today_rome:
            if lg.finished_rome_date >= s365:
                b365 += 1
                p365 += lg.residual_pages
                if lg.finished_rome_date >= s30:
                    b30 += 1
                    p30 += lg.residual_pages

    for a in all_attempts:
        if a.dropped_rome_date is not None and a.dropped_rome_date <= today_rome:
            if a.dropped_rome_date >= s365:
                p365 += a.unlogged_pages
                if a.dropped_rome_date >= s30:
                    p30 += a.unlogged_pages

    for t in tracked:
        if t.status == "dropped" and t.dropped_rome_date is not None and t.dropped_rome_date <= today_rome:
            if t.dropped_rome_date >= s365:
                p365 += t.dropped_unlogged_pages
                if t.dropped_rome_date >= s30:
                    p30 += t.dropped_unlogged_pages

    return BookRecentWindowsResponse(
        books_last_30_days=b30,
        pages_last_30_days=p30,
        books_last_365_days=b365,
        pages_last_365_days=p365,
    )


def _to_rome_date(dt: Optional[datetime]) -> Optional[date]:
    if dt is None:
        return None
    return dt.astimezone(ROME_TZ).date() if dt.tzinfo else dt.date()


def build_graveyard(
    *,
    tracked: Sequence[TrackedBookStatsRow],
    period_active: bool,
    f_start: Optional[date],
    f_end: Optional[date],
) -> BookGraveyardResponse:
    """Il Cimitero dei Libri: liste separate `abandoned` e `on_hold`, cliccabili per aprire la scheda."""
    def _in_range(d: Optional[date]) -> bool:
        if not period_active:
            return True
        if d is None:
            return False
        return (f_start is None or d >= f_start) and (f_end is None or d <= f_end)

    abandoned: List[Tuple[date, BookGraveyardItem]] = []
    on_hold: List[Tuple[date, BookGraveyardItem]] = []

    for t in tracked:
        if t.status == "dropped":
            ref_d = t.dropped_rome_date or _to_rome_date(t.updated_at) or _to_rome_date(t.added_at)
            if _in_range(ref_d):
                abandoned.append((
                    ref_d or date.min,
                    BookGraveyardItem(work_id=t.work_id, title=t.title, date=ref_d.isoformat() if ref_d else None),
                ))
        elif t.status == "on_hold":
            ref_d = _to_rome_date(t.updated_at) or _to_rome_date(t.added_at)
            if _in_range(ref_d):
                on_hold.append((
                    ref_d or date.min,
                    BookGraveyardItem(work_id=t.work_id, title=t.title, date=ref_d.isoformat() if ref_d else None),
                ))

    abandoned.sort(key=lambda x: (x[0], x[1].title.lower()), reverse=True)
    on_hold.sort(key=lambda x: (x[0], x[1].title.lower()), reverse=True)
    return BookGraveyardResponse(
        abandoned=[x[1] for x in abandoned],
        on_hold=[x[1] for x in on_hold],
    )
