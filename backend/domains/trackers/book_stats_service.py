"""
Servizio Statistiche Complete Libri (`GET /trackers/books/full-stats`, Blocco 5 / 7C-BIS).

Coordina le 5 query SQL Core fisse `O(1)` (`book_stats_queries.py` + `user_yearly_goals`),
il motore di distribuzione pagine/velocità/streak (`book_stats_daily_avg.py`) e i costruttori
puri (`book_stats_builders.py`). Riesporta inoltre dashboard, calendario e obiettivi.
"""
from __future__ import annotations

from collections import Counter, defaultdict
from datetime import date, datetime, timedelta
from typing import Dict, List, Optional, Set, Tuple

from sqlalchemy.orm import Session

from backend.domains.trackers.book_stats_builders import (
    build_genres_and_ratings_rereads,
    build_graveyard,
    build_recent_7_days_and_time_trend,
    build_recent_windows,
    build_watchlist_forecast,
    compute_binge_record,
    to_distribution_list,
)
from backend.domains.trackers.book_stats_calendar_service import (
    build_book_stats_delta_dict,
    get_book_dashboard_stats_sync,
    get_book_reading_calendar_sync,
    get_book_yearly_goal_sync,
    today_rome_date,
    update_book_yearly_goal_sync,
)
from backend.domains.trackers.book_stats_daily_avg import (
    DailyAvgCycleInput,
    compute_daily_pages_average,
    compute_daily_pages_distribution_map,
    compute_reading_speed_30d,
    compute_reading_speed_for_period,
    compute_reading_streaks,
)
from backend.domains.trackers.book_stats_goal_service import (
    build_book_yearly_goal_response,
    fetch_raw_book_goals_for_year,
)
from backend.domains.trackers.book_stats_queries import (
    BookLogStatsRow,
    BookSessionBucketRow,
    TrackedBookStatsRow,
    fetch_full_stats_inputs_core,
)
from backend.domains.trackers.book_stats_schemas import (
    BookFullStatsResponse,
    BookMonthlyTrendItem,
    BookReadingSpeedResponse,
)

__all__ = [
    "build_book_stats_delta_dict",
    "get_book_dashboard_stats_sync",
    "get_book_full_stats_sync",
    "get_book_reading_calendar_sync",
    "get_book_yearly_goal_sync",
    "update_book_yearly_goal_sync",
]

FORMAT_LABELS: Dict[str, str] = {"paper": "Carta", "ebook": "eBook", "audiobook": "Audiolibro"}


def _normalize_filter_dates(
    start_date: Optional[date], end_date: Optional[date]
) -> Tuple[bool, Optional[date], Optional[date]]:
    if start_date is None and end_date is None:
        return False, None, None
    if start_date is not None and end_date is not None and end_date < start_date:
        return True, end_date, start_date
    return True, start_date, end_date


def _date_in_filter(d: Optional[date], f_start: Optional[date], f_end: Optional[date]) -> bool:
    if f_start is None and f_end is None:
        return True
    if d is None:
        return False
    return (f_start is None or d >= f_start) and (f_end is None or d <= f_end)


def _log_in_filter(log: BookLogStatsRow, f_start: Optional[date], f_end: Optional[date]) -> bool:
    if f_start is None and f_end is None:
        return True
    if log.finished_date_precision == "day" and log.finished_rome_date is not None:
        return _date_in_filter(log.finished_rome_date, f_start, f_end)
    if log.finished_date_precision == "year" and log.finished_year is not None:
        y = log.finished_year
        return (f_start is None or f_start <= date(y, 1, 1)) and (f_end is None or f_end >= date(y, 12, 31))
    return False


def get_book_full_stats_sync(
    db: Session,
    *,
    user_id: int,
    start_date: Optional[date] = None,
    end_date: Optional[date] = None,
    now_utc: Optional[datetime] = None,
) -> BookFullStatsResponse:
    """Statistiche complete Libri (`GET /trackers/books/full-stats`, 5 query SQL fisse `O(1)`)."""
    today = today_rome_date(now_utc)
    period_active, f_start, f_end = _normalize_filter_dates(start_date, end_date)
    goal_year = f_end.year if (f_start and f_end and f_start.year == f_end.year) else today.year
    conn = db.connection()

    tracked, all_logs, all_attempts, all_sessions = fetch_full_stats_inputs_core(conn, user_id=user_id)
    tracked_by_work: Dict[int, TrackedBookStatsRow] = {t.work_id: t for t in tracked}

    first_log_id_by_work: Dict[int, int] = {}
    for lg in all_logs:
        first_log_id_by_work.setdefault(lg.work_id, lg.log_id)

    f_logs = [lg for lg in all_logs if _log_in_filter(lg, f_start, f_end)] if period_active else all_logs
    f_attempts = [a for a in all_attempts if _date_in_filter(a.dropped_rome_date, f_start, f_end)] if period_active else all_attempts
    f_open_drops = [t for t in tracked if t.status == "dropped" and _date_in_filter(t.dropped_rome_date, f_start, f_end)]

    # Singolo passaggio su `all_sessions` (taglia 12 cicli ripetuti su 5.000+ sessioni)
    s30 = today - timedelta(days=29)
    s365 = today - timedelta(days=364)
    f_sessions: List[BookSessionBucketRow] = []
    pages_by_cycle_all: Dict[Tuple[int, int], int] = defaultdict(int)
    session_daily_pages_all: Dict[date, float] = defaultdict(float)
    session_daily_audio_all: Dict[date, float] = defaultdict(float)
    binge_session_days: Dict[date, int] = defaultdict(int)
    m_pages: Dict[str, int] = defaultdict(int)
    m_audio: Dict[str, int] = defaultdict(int)
    all_sess_dates: Set[date] = set()
    f_sess_dates: Set[date] = set()
    sess_pages_filtered = 0
    sess_audio_filtered = 0
    sess_pages_30d = 0
    sess_pages_365d = 0
    g_pages_cur = 0

    for s in all_sessions:
        sd = s.session_rome_date
        all_sess_dates.add(sd)
        p = s.pages_read
        am = s.audio_minutes
        non_audio_p = 0 if s.is_audiobook else p

        if non_audio_p > 0:
            pages_by_cycle_all[(s.work_id, s.cycle_number)] += non_audio_p
            session_daily_pages_all[sd] += float(non_audio_p)
            if sd <= today and sd >= s365:
                sess_pages_365d += non_audio_p
                if sd >= s30:
                    sess_pages_30d += non_audio_p
            if sd.year == goal_year:
                g_pages_cur += non_audio_p
        if am > 0:
            session_daily_audio_all[sd] += float(am)

        in_f = (not period_active) or ((f_start is None or sd >= f_start) and (f_end is None or sd <= f_end))
        if in_f:
            f_sessions.append(s)
            f_sess_dates.add(sd)
            mk = f"{sd.year}-{sd.month:02d}"
            if non_audio_p > 0:
                sess_pages_filtered += non_audio_p
                binge_session_days[sd] += non_audio_p
                m_pages[mk] += non_audio_p
            if am > 0:
                sess_audio_filtered += am
                m_audio[mk] += am

    total_pages_read = (
        sess_pages_filtered
        + sum(lg.residual_pages for lg in f_logs)
        + sum(a.unlogged_pages for a in f_attempts)
        + sum(t.dropped_unlogged_pages for t in f_open_drops)
    )
    total_audio_minutes = (
        sess_audio_filtered
        + sum(lg.residual_audio_minutes for lg in f_logs)
        + sum(a.unlogged_audio_minutes for a in f_attempts)
        + sum(t.dropped_unlogged_audio_minutes for t in f_open_drops)
    )

    total_books_read = len(f_logs)
    distinct_works_read = len({lg.work_id for lg in f_logs})
    new_reads_count = sum(1 for lg in f_logs if first_log_id_by_work.get(lg.work_id) == lg.log_id)
    rereads_count = total_books_read - new_reads_count
    books_year_only = sum(1 for lg in f_logs if lg.finished_date_precision == "year")
    books_unknown = sum(
        1 for lg in f_logs
        if lg.finished_date_precision == "unknown" or (lg.finished_date_precision == "day" and lg.finished_rome_date is None)
    )

    check_rows = (
        [tracked_by_work[wid] for wid in ({lg.work_id for lg in f_logs} | {s.work_id for s in f_sessions}) if wid in tracked_by_work]
        if period_active
        else tracked
    )
    books_without_page_total = sum(
        1 for t in check_rows
        if not t.is_audiobook and t.effective_page_count <= 0
    )

    da_cycles: List[DailyAvgCycleInput] = [
        DailyAvgCycleInput(
            lg.work_id, lg.cycle_number, "log", lg.started_rome_date, lg.finished_rome_date,
            lg.finished_date_precision, lg.residual_pages,
        )
        for lg in all_logs
    ] + [
        DailyAvgCycleInput(
            att.work_id, att.cycle_number, "abandoned", att.started_rome_date, att.dropped_rome_date,
            "day" if att.dropped_rome_date is not None else "unknown", att.unlogged_pages,
        )
        for att in all_attempts
    ] + [
        DailyAvgCycleInput(
            t.work_id, t.current_cycle_number,
            "abandoned" if t.status == "dropped" else "open",
            t.started_rome_date,
            t.dropped_rome_date if t.status == "dropped" else None,
            ("day" if t.dropped_rome_date is not None else "unknown") if t.status == "dropped" else "open",
            t.dropped_unlogged_pages if t.status == "dropped" else 0,
        )
        for t in tracked
        if t.status in ("dropped", "reading", "on_hold")
    ]
    daily_avg = compute_daily_pages_average(
        sessions=all_sessions, cycles=da_cycles, filter_start=f_start, filter_end=f_end  # type: ignore[arg-type]
    )
    daily_pages_all, first_useful_date = compute_daily_pages_distribution_map(
        sessions=all_sessions, cycles=da_cycles, precomputed_session_daily=session_daily_pages_all  # type: ignore[arg-type]
    )

    if period_active:
        speed_ppd, speed_pages, speed_denom = compute_reading_speed_for_period(
            daily_pages_all, filter_start=f_start, filter_end=f_end, today_rome=today
        )
        reading_speed_30d = BookReadingSpeedResponse(
            pages_per_day=speed_ppd,
            pages_in_window=speed_pages,
            window_days=speed_denom,
            is_clamped_since_first_read=False,
            is_period_average=True,
        )
    else:
        speed_ppd, speed_pages_30d, speed_denom, speed_clamped = compute_reading_speed_30d(
            daily_pages_all, first_useful_date, today_rome=today
        )
        reading_speed_30d = BookReadingSpeedResponse(
            pages_per_day=speed_ppd,
            pages_in_window=speed_pages_30d,
            window_days=speed_denom,
            is_clamped_since_first_read=speed_clamped,
            is_period_average=False,
        )

    def _compute_avg_book_pages(target_logs: List[BookLogStatsRow]) -> Optional[float]:
        vals: List[int] = []
        for lg in target_logs:
            meta = tracked_by_work.get(lg.work_id)
            if meta is None:
                continue
            if lg.is_audiobook or (not lg.reading_format and meta.is_audiobook):
                continue
            p_tot = pages_by_cycle_all.get((lg.work_id, lg.cycle_number), 0) + lg.residual_pages
            if p_tot > 0:
                vals.append(p_tot)
        return round(sum(vals) / len(vals), 1) if vals else None

    avg_pages_per_book = _compute_avg_book_pages(f_logs)
    global_avg_pages_per_book = _compute_avg_book_pages(all_logs) if period_active else avg_pages_per_book

    # Proiezioni future: usa SEMPRE la stessa velocità mostrata nel riquadro accanto
    watchlist_forecast = build_watchlist_forecast(
        tracked=tracked,
        fallback_avg_pages=global_avg_pages_per_book,
        speed_pages_per_day=reading_speed_30d.pages_per_day,
        today_rome=today,
    )
    binge_record = compute_binge_record(
        sessions=f_sessions, logs=f_logs, attempts=f_attempts, open_drops=f_open_drops,
        session_day_pages=binge_session_days,
    )
    recent_windows = build_recent_windows(
        all_logs=all_logs, all_sessions=all_sessions, all_attempts=all_attempts, tracked=tracked,
        today_rome=today, session_pages_30d=sess_pages_30d, session_pages_365d=sess_pages_365d,
    )
    graveyard = build_graveyard(
        tracked=tracked, period_active=period_active, f_start=f_start, f_end=f_end
    )

    cur_streak, best_all = compute_reading_streaks(all_sess_dates, today_rome=today)
    best_streak = (
        compute_reading_streaks(f_sess_dates, today_rome=today)[1]
        if period_active
        else best_all
    )

    # Trend mensile (in Generale: all-time; per periodo: filtrato) + recent_7_days + time_trend
    m_books: Dict[str, int] = defaultdict(int)
    m_new: Dict[str, int] = defaultdict(int)
    m_rereads: Dict[str, int] = defaultdict(int)
    for lg in f_logs:
        if lg.finished_date_precision == "day" and lg.finished_rome_date is not None:
            mk = f"{lg.finished_rome_date.year}-{lg.finished_rome_date.month:02d}"
            m_books[mk] += 1
            (m_new if first_log_id_by_work.get(lg.work_id) == lg.log_id else m_rereads)[mk] += 1
            m_pages[mk] += lg.residual_pages
            m_audio[mk] += lg.residual_audio_minutes
    for att in f_attempts:
        if att.dropped_rome_date is not None:
            mk = f"{att.dropped_rome_date.year}-{att.dropped_rome_date.month:02d}"
            m_pages[mk] += att.unlogged_pages
            m_audio[mk] += att.unlogged_audio_minutes
    for t in f_open_drops:
        if t.dropped_rome_date is not None:
            mk = f"{t.dropped_rome_date.year}-{t.dropped_rome_date.month:02d}"
            m_pages[mk] += t.dropped_unlogged_pages
            m_audio[mk] += t.dropped_unlogged_audio_minutes

    monthly_trend = [
        BookMonthlyTrendItem(
            period=mk, books=m_books[mk], new_reads=m_new[mk], rereads=m_rereads[mk],
            pages=m_pages[mk], audio_minutes=m_audio[mk],
        )
        for mk in sorted(set(m_books) | set(m_pages) | set(m_audio))
    ]
    recent_7_days, time_trend = build_recent_7_days_and_time_trend(
        daily_pages_all=daily_pages_all, all_sessions=all_sessions, all_logs=all_logs,
        monthly_trend=monthly_trend, period_active=period_active, f_start=f_start, f_end=f_end,
        today_rome=today, daily_audio_sessions=session_daily_audio_all,
    )

    fmt_c: Counter[str] = Counter()
    for lg in f_logs:
        meta = tracked_by_work.get(lg.work_id)
        if meta is not None:
            fmt_c[(lg.reading_format or meta.preferred_format or "paper").strip().lower()] += 1

    genres_dist, genres_completed_dist, ratings_resp, reread_resp = build_genres_and_ratings_rereads(
        tracked=tracked, tracked_by_work=tracked_by_work, f_logs=f_logs, f_sessions=f_sessions,
        period_active=period_active, new_reads_count=new_reads_count, rereads_count=rereads_count,
    )

    st_counts = Counter(t.status for t in tracked)
    tot_tr = len(tracked)
    read_st = st_counts.get("read", 0)
    g_mode, g_bt, g_pt = fetch_raw_book_goals_for_year(conn, user_id, goal_year)
    g_books_cur = sum(1 for lg in all_logs if lg.finished_year == goal_year)
    g_pages_cur += (
        sum(lg.residual_pages for lg in all_logs if lg.finished_year == goal_year)
        + sum(a.unlogged_pages for a in all_attempts if a.dropped_rome_date is not None and a.dropped_rome_date.year == goal_year)
        + sum(t.dropped_unlogged_pages for t in tracked if t.status == "dropped" and t.dropped_rome_date is not None and t.dropped_rome_date.year == goal_year)
    )

    return BookFullStatsResponse(
        is_period_filtered=period_active, filter_start_date=f_start, filter_end_date=f_end,
        total_books_read=total_books_read, distinct_works_read=distinct_works_read,
        new_reads_count=new_reads_count, rereads_count=rereads_count,
        books_without_month_count=books_year_only + books_unknown,
        books_year_only_count=books_year_only, books_unknown_date_count=books_unknown,
        books_without_page_total_count=books_without_page_total,
        total_pages_read=total_pages_read, total_audio_minutes=total_audio_minutes,
        avg_pages_per_book=avg_pages_per_book, avg_pages_per_day=daily_avg.avg_pages_per_day,
        daily_pages_average=daily_avg, reading_speed_30d=reading_speed_30d,
        watchlist_forecast=watchlist_forecast, binge_record=binge_record,
        recent_windows=recent_windows, graveyard=graveyard,
        reading_streak_days=cur_streak, best_streak_days=best_streak,
        completion_rate={
            "percentage": round((read_st / tot_tr) * 100.0, 1) if tot_tr > 0 else 0.0,
            "read": float(read_st), "reading": float(st_counts.get("reading", 0)),
            "to_read": float(st_counts.get("to_read", 0)), "on_hold": float(st_counts.get("on_hold", 0)),
            "dropped": float(st_counts.get("dropped", 0)), "total_tracked": float(tot_tr),
        },
        status_breakdown={
            "to_read": st_counts.get("to_read", 0), "reading": st_counts.get("reading", 0),
            "read": read_st, "on_hold": st_counts.get("on_hold", 0), "dropped": st_counts.get("dropped", 0),
        },
        recent_7_days=recent_7_days, time_is_audiobook_only=True,
        monthly_trend=monthly_trend, time_trend=time_trend,
        format_distribution=to_distribution_list(fmt_c, FORMAT_LABELS),
        genres_distribution=genres_dist, genres_completed_distribution=genres_completed_dist,
        ratings=ratings_resp, reread=reread_resp,
        goal=build_book_yearly_goal_response(
            year=goal_year, mode=g_mode, books_target=g_bt, pages_target=g_pt,
            books_current=g_books_cur, pages_current=g_pages_cur,
        ),
    )
