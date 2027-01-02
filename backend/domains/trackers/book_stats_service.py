"""
Servizio Statistiche Complete Libri (`GET /trackers/books/full-stats`, Blocco 5).

Coordina le 6 query SQL Core fisse `O(1)` (`book_stats_queries.py` + `user_yearly_goals`),
il motore di media giornaliera e streak (`book_stats_daily_avg.py`) e l'unificazione generi
(`book_genre_taxonomy.py`). Riesporta inoltre dashboard, calendario e obiettivi.
"""
from __future__ import annotations

from collections import Counter, defaultdict
from datetime import date, datetime
from functools import lru_cache
from typing import Dict, List, Optional, Tuple

from sqlalchemy.orm import Session

from backend.domains.trackers.book_genre_taxonomy import parse_book_genres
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
    DailyAvgSessionInput,
    compute_daily_pages_average,
    compute_reading_streaks,
)
from backend.domains.trackers.book_stats_goal_service import (
    build_book_yearly_goal_response,
    fetch_raw_book_goals_for_year,
)
from backend.domains.trackers.book_stats_queries import (
    BookLogStatsRow,
    TrackedBookStatsRow,
    fetch_full_stats_inputs_core,
)
from backend.domains.trackers.book_stats_schemas import (
    BookAuthorStatItem,
    BookDistributionItem,
    BookFullStatsResponse,
    BookGenreRatingItem,
    BookHighlightItem,
    BookHighlightsResponse,
    BookMonthlyTrendItem,
    BookRatingDistributionItem,
    BookRatingsStatsResponse,
    BookReadingHabitsResponse,
    BookRereadItem,
    BookRereadStatsResponse,
    BookWeekdayHabitItem,
)
from backend.domains.trackers.rating_utils import (
    build_half_star_distribution,
    compute_average_star_rating,
    db_rating_to_stars,
)
from backend.domains.trackers.stats_period_utils import WEEKDAYS_ITA

__all__ = [
    "build_book_stats_delta_dict",
    "get_book_dashboard_stats_sync",
    "get_book_full_stats_sync",
    "get_book_reading_calendar_sync",
    "get_book_yearly_goal_sync",
    "update_book_yearly_goal_sync",
]

FORMAT_LABELS: Dict[str, str] = {"paper": "Carta", "ebook": "eBook", "audiobook": "Audiolibro"}


@lru_cache(maxsize=1024)
def _cached_genre_labels(raw_genres: Optional[str]) -> Tuple[str, ...]:
    if not raw_genres:
        return ()
    return tuple(parse_book_genres(raw_genres).display_labels(include_generic_fallback=True))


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


def _minutes_to_time_dict(total_minutes: int) -> Dict[str, int]:
    tm = max(0, int(total_minutes))
    days, rem = divmod(tm, 1440)
    hours, mins = divmod(rem, 60)
    return {"days": days, "hours": hours, "minutes": mins, "total_minutes": tm}


def _to_dist(counter: Counter[str], labels: Optional[Dict[str, str]] = None) -> List[BookDistributionItem]:
    total = sum(counter.values())
    if total <= 0:
        return []
    return [
        BookDistributionItem(
            key=k, label=(labels.get(k, k) if labels else k), count=c, percentage=round((c / total) * 100.0, 1)
        )
        for k, c in sorted(counter.items(), key=lambda kv: (-kv[1], kv[0].lower()))
    ]


def get_book_full_stats_sync(
    db: Session,
    *,
    user_id: int,
    start_date: Optional[date] = None,
    end_date: Optional[date] = None,
    now_utc: Optional[datetime] = None,
) -> BookFullStatsResponse:
    """Statistiche complete Libri (`GET /trackers/books/full-stats`, 6 query SQL fisse `O(1)`)."""
    today = today_rome_date(now_utc)
    period_active, f_start, f_end = _normalize_filter_dates(start_date, end_date)
    conn = db.connection()

    tracked, all_logs, all_attempts, all_sessions, hour_buckets = fetch_full_stats_inputs_core(
        conn, user_id=user_id, filter_start=f_start, filter_end=f_end
    )
    tracked_by_work: Dict[int, TrackedBookStatsRow] = {t.work_id: t for t in tracked}

    first_log_id_by_work: Dict[int, int] = {}
    for lg in all_logs:
        first_log_id_by_work.setdefault(lg.work_id, lg.log_id)

    f_logs = [lg for lg in all_logs if _log_in_filter(lg, f_start, f_end)]
    f_sessions = [s for s in all_sessions if _date_in_filter(s.session_rome_date, f_start, f_end)]
    f_attempts = [a for a in all_attempts if _date_in_filter(a.dropped_rome_date, f_start, f_end)]
    f_open_drops = [t for t in tracked if t.status == "dropped" and _date_in_filter(t.dropped_rome_date, f_start, f_end)]

    pages_by_cycle_all: Dict[Tuple[int, int], int] = defaultdict(int)
    for s in all_sessions:
        if (s.reading_format or "").strip().lower() != "audiobook":
            pages_by_cycle_all[(s.work_id, s.cycle_number)] += max(0, s.pages_read)

    total_pages_read = (
        sum(max(0, s.pages_read) for s in f_sessions if (s.reading_format or "").strip().lower() != "audiobook")
        + sum(max(0, lg.residual_pages) for lg in f_logs)
        + sum(max(0, a.unlogged_pages) for a in f_attempts)
        + sum(max(0, t.dropped_unlogged_pages) for t in f_open_drops)
    )
    total_audio_minutes = (
        sum(max(0, s.audio_minutes) for s in f_sessions)
        + sum(max(0, lg.residual_audio_minutes) for lg in f_logs)
        + sum(max(0, a.unlogged_audio_minutes) for a in f_attempts)
        + sum(max(0, t.dropped_unlogged_audio_minutes) for t in f_open_drops)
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
        if (t.preferred_format or "paper").strip().lower() != "audiobook" and t.effective_page_count <= 0
    )

    da_sessions = [
        DailyAvgSessionInput(s.work_id, s.cycle_number, s.session_rome_date, s.reading_format, s.pages_read)
        for s in all_sessions
    ]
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
        sessions=da_sessions, cycles=da_cycles, filter_start=f_start, filter_end=f_end
    )

    cur_streak, best_all = compute_reading_streaks((s.session_rome_date for s in all_sessions), today_rome=today)
    best_streak = (
        compute_reading_streaks((s.session_rome_date for s in f_sessions), today_rome=today)[1]
        if period_active
        else best_all
    )

    # Trend mensile & abitudini
    m_books: Dict[str, int] = defaultdict(int)
    m_new: Dict[str, int] = defaultdict(int)
    m_rereads: Dict[str, int] = defaultdict(int)
    m_pages: Dict[str, int] = defaultdict(int)
    m_audio: Dict[str, int] = defaultdict(int)

    for lg in f_logs:
        if lg.finished_date_precision == "day" and lg.finished_rome_date is not None:
            mk = f"{lg.finished_rome_date.year}-{lg.finished_rome_date.month:02d}"
            m_books[mk] += 1
            (m_new if first_log_id_by_work.get(lg.work_id) == lg.log_id else m_rereads)[mk] += 1
            m_pages[mk] += max(0, lg.residual_pages)
            m_audio[mk] += max(0, lg.residual_audio_minutes)
    for s in f_sessions:
        mk = f"{s.session_rome_date.year}-{s.session_rome_date.month:02d}"
        if (s.reading_format or "").strip().lower() != "audiobook":
            m_pages[mk] += max(0, s.pages_read)
        m_audio[mk] += max(0, s.audio_minutes)
    for att in f_attempts:
        if att.dropped_rome_date is not None:
            mk = f"{att.dropped_rome_date.year}-{att.dropped_rome_date.month:02d}"
            m_pages[mk] += max(0, att.unlogged_pages)
            m_audio[mk] += max(0, att.unlogged_audio_minutes)
    for t in f_open_drops:
        if t.dropped_rome_date is not None:
            mk = f"{t.dropped_rome_date.year}-{t.dropped_rome_date.month:02d}"
            m_pages[mk] += max(0, t.dropped_unlogged_pages)
            m_audio[mk] += max(0, t.dropped_unlogged_audio_minutes)

    monthly_trend = [
        BookMonthlyTrendItem(
            period=mk, books=m_books[mk], new_reads=m_new[mk], rereads=m_rereads[mk],
            pages=m_pages[mk], audio_minutes=m_audio[mk],
        )
        for mk in sorted(set(m_books) | set(m_pages) | set(m_audio))
    ]

    wd_sess = {i: 0 for i in range(7)}
    wd_pages = {i: 0 for i in range(7)}
    wd_audio = {i: 0 for i in range(7)}
    for s in f_sessions:
        wd = s.session_rome_date.weekday()
        wd_sess[wd] += s.sessions_count
        if (s.reading_format or "").strip().lower() != "audiobook":
            wd_pages[wd] += max(0, s.pages_read)
        wd_audio[wd] += max(0, s.audio_minutes)
    by_weekday = {
        WEEKDAYS_ITA[wd]: BookWeekdayHabitItem(
            sessions=wd_sess[wd], pages=wd_pages[wd], audio_minutes=wd_audio[wd],
            avg_pages=round(wd_pages[wd] / wd_sess[wd], 1) if wd_sess[wd] > 0 else 0.0,
        )
        for wd in range(7)
    }

    # Distribuzioni, voti, autori, generi unificati e record
    fmt_c: Counter[str] = Counter()
    lang_c: Counter[str] = Counter()
    genre_c: Counter[str] = Counter()
    genre_r: Dict[str, List[float]] = defaultdict(list)
    auth_c: Counter[str] = Counter()
    auth_p: Dict[str, int] = defaultdict(int)
    auth_raw_r: Dict[str, List[float]] = defaultdict(list)
    rated_raw: List[float] = []
    work_r: Dict[int, List[float]] = defaultdict(list)
    work_raw_r: Dict[int, List[float]] = defaultdict(list)
    work_reads: Dict[int, int] = defaultdict(int)
    book_pages_list: List[int] = []
    longest_item: Optional[BookHighlightItem] = None

    for lg in f_logs:
        meta = tracked_by_work.get(lg.work_id)
        if meta is None:
            continue
        work_reads[lg.work_id] += 1
        fmt = (lg.reading_format or meta.preferred_format or "paper").strip().lower()
        fmt_c[fmt] += 1
        lang = (lg.edition_language or meta.edition_language or "").strip().lower()
        if lang:
            lang_c[lang] += 1

        read_pages = pages_by_cycle_all.get((lg.work_id, lg.cycle_number), 0) + max(0, lg.residual_pages)
        if fmt != "audiobook" and read_pages > 0:
            book_pages_list.append(read_pages)
            if longest_item is None or read_pages > (longest_item.pages or 0):
                longest_item = BookHighlightItem(
                    work_id=meta.work_id, title=meta.title, authors=meta.authors,
                    cover_url=meta.cover_url, pages=read_pages,
                )

        stars = db_rating_to_stars(lg.rating)
        if stars is not None and lg.rating is not None:
            raw_val = float(lg.rating)
            rated_raw.append(raw_val)
            work_r[lg.work_id].append(stars)
            work_raw_r[lg.work_id].append(raw_val)
        for glabel in _cached_genre_labels(meta.genres):
            genre_c[glabel] += 1
            if stars is not None:
                genre_r[glabel].append(stars)
        for auth in meta.authors:
            auth_c[auth] += 1
            if fmt != "audiobook":
                auth_p[auth] += read_pages
            if stars is not None and lg.rating is not None:
                auth_raw_r[auth].append(float(lg.rating))

    top_rated = sorted(
        [
            BookHighlightItem(
                work_id=wid, title=tracked_by_work[wid].title, authors=tracked_by_work[wid].authors,
                cover_url=tracked_by_work[wid].cover_url,
                rating=round((sum(vals) / len(vals)) * 2.0, 2), stars=round(sum(vals) / len(vals), 2),
            )
            for wid, vals in work_r.items() if wid in tracked_by_work and vals
        ],
        key=lambda b: (-(b.stars or 0.0), b.title.lower()),
    )
    most_reread = sorted(
        [
            BookRereadItem(
                work_id=wid, title=tracked_by_work[wid].title, reads_count=cnt, rereads_count=cnt - 1,
                average_stars=compute_average_star_rating(work_raw_r.get(wid, [])),
            )
            for wid, cnt in work_reads.items() if cnt > 1 and wid in tracked_by_work
        ],
        key=lambda r: (-r.reads_count, r.title.lower()),
    )

    st_counts = Counter(t.status for t in tracked)
    tot_tr = len(tracked)
    read_st = st_counts.get("read", 0)
    goal_year = f_start.year if (f_start and f_end and f_start.year == f_end.year) else today.year
    g_mode, g_bt, g_pt = fetch_raw_book_goals_for_year(conn, user_id, goal_year)
    g_books_cur = sum(1 for lg in all_logs if _log_in_filter(lg, date(goal_year, 1, 1), date(goal_year, 12, 31)))
    g_pages_cur = (
        sum(max(0, s.pages_read) for s in all_sessions if s.session_rome_date.year == goal_year and (s.reading_format or "").strip().lower() != "audiobook")
        + sum(max(0, lg.residual_pages) for lg in all_logs if _log_in_filter(lg, date(goal_year, 1, 1), date(goal_year, 12, 31)))
        + sum(max(0, a.unlogged_pages) for a in all_attempts if a.dropped_rome_date and a.dropped_rome_date.year == goal_year)
        + sum(max(0, t.dropped_unlogged_pages) for t in tracked if t.status == "dropped" and t.dropped_rome_date and t.dropped_rome_date.year == goal_year)
    )

    return BookFullStatsResponse(
        is_period_filtered=period_active, filter_start_date=f_start, filter_end_date=f_end,
        total_books_read=total_books_read, distinct_works_read=distinct_works_read,
        new_reads_count=new_reads_count, rereads_count=rereads_count,
        books_without_month_count=books_year_only + books_unknown,
        books_year_only_count=books_year_only, books_unknown_date_count=books_unknown,
        books_without_page_total_count=books_without_page_total,
        total_pages_read=total_pages_read, total_audio_minutes=total_audio_minutes,
        total_audio_time=_minutes_to_time_dict(total_audio_minutes),
        avg_pages_per_book=round(sum(book_pages_list) / len(book_pages_list), 1) if book_pages_list else None,
        avg_pages_per_day=daily_avg.avg_pages_per_day, daily_pages_average=daily_avg,
        reading_streak_days=cur_streak, best_streak_days=best_streak,
        completion_rate={
            "percentage": round((read_st / tot_tr) * 100.0, 1) if tot_tr > 0 else 0.0,
            "read": float(read_st), "reading": float(st_counts.get("reading", 0)),
            "to_read": float(st_counts.get("to_read", 0)), "on_hold": float(st_counts.get("on_hold", 0)),
            "dropped": float(st_counts.get("dropped", 0)), "total_tracked": float(tot_tr),
        },
        status_breakdown={
            "read": read_st, "reading": st_counts.get("reading", 0), "to_read": st_counts.get("to_read", 0),
            "on_hold": st_counts.get("on_hold", 0), "dropped": st_counts.get("dropped", 0),
        },
        monthly_trend=monthly_trend,
        habits=BookReadingHabitsResponse(
            by_weekday=by_weekday,
            by_hour={f"{h:02d}": hour_buckets.get(h, 0) for h in range(24)},
            sessions_with_known_hour_count=sum(v for k, v in hour_buckets.items() if k is not None),
            sessions_without_known_hour_count=hour_buckets.get(None, 0),
        ),
        format_distribution=_to_dist(fmt_c, FORMAT_LABELS),
        language_distribution=_to_dist(lang_c),
        genres_distribution=_to_dist(genre_c),
        top_authors=[
            BookAuthorStatItem(
                author=a, count=c, pages=auth_p[a], average_rating=compute_average_star_rating(auth_raw_r[a])
            )
            for a, c in sorted(auth_c.items(), key=lambda kv: (-kv[1], kv[0].lower()))[:15]
        ],
        ratings=BookRatingsStatsResponse(
            average=compute_average_star_rating(rated_raw),
            rated_count=len(rated_raw), unrated_count=max(0, total_books_read - len(rated_raw)),
            distribution=[BookRatingDistributionItem(rating=float(d["rating"]), count=int(d["count"])) for d in build_half_star_distribution(rated_raw)],
            by_genre=[
                BookGenreRatingItem(genre=g, average_rating=round(sum(v) / len(v), 2), count=len(v))
                for g, v in sorted(genre_r.items(), key=lambda kv: (-sum(kv[1]) / len(kv[1]), kv[0].lower())) if v
            ],
            top_rated_books=top_rated[:10],
        ),
        reread=BookRereadStatsResponse(
            total_new_reads=new_reads_count, total_rereads=rereads_count, most_reread=most_reread[:10]
        ),
        highlights=BookHighlightsResponse(
            longest_book=longest_item, highest_rated_book=(top_rated[0] if top_rated else None)
        ),
        goal=build_book_yearly_goal_response(
            year=goal_year, mode=g_mode, books_target=g_bt, pages_target=g_pt,
            books_current=g_books_cur, pages_current=g_pages_cur,
        ),
    )
