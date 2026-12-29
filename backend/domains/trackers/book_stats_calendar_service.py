"""
Servizio Dashboard Contatori (`stats_delta`), Obiettivi e Calendario Mensile Libri (Blocco 5).
"""
from __future__ import annotations

import calendar
from datetime import date, datetime, timezone
from typing import Dict, Optional
from zoneinfo import ZoneInfo

from sqlalchemy.orm import Session

from backend.domains.trackers.book_stats_daily_avg import compute_reading_streaks
from backend.domains.trackers.book_stats_dashboard_queries import (
    fetch_dashboard_aggregates_core,
    fetch_reading_calendar_month_core,
    resolve_stats_row_cover,
)
from backend.domains.trackers.book_stats_goal_service import (
    build_book_yearly_goal_response,
    fetch_raw_book_goals_for_year,
    upsert_book_yearly_goal_sync,
)
from backend.domains.trackers.book_stats_schemas import (
    BookCalendarCompletedBookItem,
    BookCalendarSessionItem,
    BookDashboardStatsResponse,
    BookReadingCalendarDayResponse,
    BookReadingCalendarMonthResponse,
    BookYearlyGoalResponse,
    BookYearlyGoalUpdateRequest,
)
from backend.domains.trackers.rating_utils import db_rating_to_stars

ROME_TZ = ZoneInfo("Europe/Rome")


def today_rome_date(now_utc: Optional[datetime] = None) -> date:
    dt = now_utc or datetime.now(timezone.utc)
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(ROME_TZ).date()


def get_book_dashboard_stats_sync(
    db: Session,
    *,
    user_id: int,
    year: Optional[int] = None,
    now_utc: Optional[datetime] = None,
) -> BookDashboardStatsResponse:
    """Contatori sintetici `O(1)` (`GET /trackers/books/stats` e `stats_delta` nelle mutazioni)."""
    today = today_rome_date(now_utc)
    target_year = int(year) if year is not None else today.year
    conn = db.connection()
    agg = fetch_dashboard_aggregates_core(conn, user_id=user_id, year=target_year)

    pages_year = agg.session_pages_year + agg.log_residual_pages_year + agg.abandoned_pages_year + agg.dropped_open_pages_year
    audio_year = agg.session_audio_year + agg.log_residual_audio_year + agg.abandoned_audio_year + agg.dropped_open_audio_year
    pages_all = agg.session_pages_all + agg.log_residual_pages_all + agg.abandoned_pages_all + agg.dropped_open_pages_all
    audio_all = agg.session_audio_all + agg.log_residual_audio_all + agg.abandoned_audio_all + agg.dropped_open_audio_all

    cur_streak, best_streak = compute_reading_streaks(agg.streak_dates, today_rome=today)
    mode, b_tgt, p_tgt = fetch_raw_book_goals_for_year(conn, user_id, target_year)
    goal = build_book_yearly_goal_response(
        year=target_year, mode=mode, books_target=b_tgt, pages_target=p_tgt,
        books_current=agg.books_read_year, pages_current=pages_year,
    )

    return BookDashboardStatsResponse(
        year=target_year,
        books_read_this_year=agg.books_read_year,
        rereads_this_year=agg.rereads_year,
        pages_read_this_year=pages_year,
        audio_minutes_this_year=audio_year,
        total_books_read_all_time=agg.books_read_all,
        total_distinct_works_read_all_time=agg.distinct_works_read_all,
        total_rereads_all_time=max(0, agg.books_read_all - agg.distinct_works_read_all),
        total_pages_read_all_time=pages_all,
        total_audio_minutes_all_time=audio_all,
        total_books_tracked=agg.total_tracked,
        books_currently_reading=agg.reading_count,
        books_to_read=agg.to_read_count,
        books_on_hold=agg.on_hold_count,
        books_dropped=agg.dropped_count,
        books_read_status_count=agg.read_status_count,
        reading_streak_days=cur_streak,
        best_streak_days=best_streak,
        last_added_book=agg.last_added_book,
        last_read_book=agg.last_read_book,
        goal=goal,
    )


def build_book_stats_delta_dict(
    db: Session, *, user_id: int, now_utc: Optional[datetime] = None
) -> Dict[str, object]:
    """Snapshot contatori sempre ricalcolati dal server (`0 GET` lato client nelle mutazioni 4B/4C)."""
    return get_book_dashboard_stats_sync(db, user_id=user_id, now_utc=now_utc).model_dump(mode="json")


def get_book_yearly_goal_sync(
    db: Session,
    *,
    user_id: int,
    year: Optional[int] = None,
    now_utc: Optional[datetime] = None,
) -> BookYearlyGoalResponse:
    return get_book_dashboard_stats_sync(db, user_id=user_id, year=year, now_utc=now_utc).goal


def update_book_yearly_goal_sync(
    db: Session,
    *,
    user_id: int,
    payload: BookYearlyGoalUpdateRequest,
    now_utc: Optional[datetime] = None,
) -> BookYearlyGoalResponse:
    dash = get_book_dashboard_stats_sync(db, user_id=user_id, year=payload.year, now_utc=now_utc)
    return upsert_book_yearly_goal_sync(
        db, user_id=user_id, payload=payload,
        books_current=dash.books_read_this_year, pages_current=dash.pages_read_this_year,
    )


def get_book_reading_calendar_sync(
    db: Session,
    *,
    user_id: int,
    year: Optional[int] = None,
    month: Optional[int] = None,
    now_utc: Optional[datetime] = None,
) -> BookReadingCalendarMonthResponse:
    """Calendario mensile lettura (`Europe/Rome`, esattamente 2 query SQL Core)."""
    today = today_rome_date(now_utc)
    y = int(year) if year is not None else today.year
    m = int(month) if month is not None else today.month
    last_day = calendar.monthrange(y, m)[1]
    start_d = date(y, m, 1)
    end_d = date(y, m, last_day)

    sess_rows, comp_rows = fetch_reading_calendar_month_core(
        db.connection(), user_id=user_id, start_date=start_d, end_date=end_d
    )

    days_map: Dict[str, BookReadingCalendarDayResponse] = {}

    def _get_day(d: date) -> BookReadingCalendarDayResponse:
        key = d.isoformat()
        if key not in days_map:
            days_map[key] = BookReadingCalendarDayResponse(date_str=key)
        return days_map[key]

    tot_sessions = tot_pages = tot_audio = tot_completed = 0

    for r in sess_rows:
        d_day = _get_day(r[2])
        fmt = str(r[4] or "paper").strip().lower()
        pages = 0 if fmt == "audiobook" else max(0, int(r[5] or 0))
        audio = max(0, int(r[6] or 0))
        cover = resolve_stats_row_cover(r[8], r[9], r[10], r[11], r[12], r[13], r[14], r[15])
        d_day.sessions.append(
            BookCalendarSessionItem(
                session_id=int(r[0]), work_id=int(r[1]), book_title=str(r[7]), cover_url=cover,
                reading_format=fmt, pages_read=pages, audio_minutes_delta=audio,
                session_rome_hour=int(r[3]) if r[3] is not None else None,
            )
        )
        d_day.sessions_count += 1
        d_day.session_pages += pages
        d_day.pages_read += pages
        d_day.session_audio_minutes += audio
        d_day.audio_minutes += audio
        tot_sessions += 1
        tot_pages += pages
        tot_audio += audio

    for r in comp_rows:
        d_day = _get_day(r[2])
        res_p = max(0, int(r[5] or 0))
        res_a = max(0, int(r[6] or 0))
        raw_r = float(r[4]) if r[4] is not None else None
        cover = resolve_stats_row_cover(r[8], r[9], r[10], r[11], r[12], r[13], r[14], r[15])
        d_day.completed_books.append(
            BookCalendarCompletedBookItem(
                log_id=int(r[0]), work_id=int(r[1]), book_title=str(r[7]), cover_url=cover,
                reading_format=r[3], rating=raw_r, stars=db_rating_to_stars(raw_r),
                residual_pages=res_p, residual_audio_minutes=res_a, is_reread=bool(r[16]),
            )
        )
        d_day.books_completed_count += 1
        d_day.residual_pages += res_p
        d_day.pages_read += res_p
        d_day.residual_audio_minutes += res_a
        d_day.audio_minutes += res_a
        tot_completed += 1
        tot_pages += res_p
        tot_audio += res_a

    return BookReadingCalendarMonthResponse(
        year=y, month=m, start_date=start_d, end_date=end_d, today_rome=today,
        total_sessions=tot_sessions, total_pages=tot_pages,
        total_audio_minutes=tot_audio, total_books_completed=tot_completed,
        days=[days_map[k] for k in sorted(days_map.keys())],
    )
