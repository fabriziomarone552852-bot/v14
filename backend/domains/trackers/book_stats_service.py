"""
Statistics service for the Book Tracker domain.
Reuses shared rating (0.5..5.0★) and period filtering helpers.
"""
from __future__ import annotations

from collections import Counter, defaultdict
from datetime import date, datetime, timedelta, timezone
from typing import Any, Dict, List, Optional, Sequence, Set, Tuple

from sqlalchemy.orm import Session

from backend.domains.trackers import book_repository as repo
from backend.domains.trackers.book_models import (
    BookCatalog,
    UserBookLog,
    UserBookReadingSession,
    UserBookTracking,
)
from backend.domains.trackers.book_schemas import BookDashboardStats, BookFullStats
from backend.domains.trackers.rating_utils import (
    build_half_star_distribution,
    compute_average_star_rating,
    db_rating_to_stars,
)
from backend.domains.trackers.stats_period_utils import (
    WEEKDAYS_ITA,
    compute_effective_period_days,
    ensure_utc,
    is_datetime_in_period,
    is_period_filtered,
    normalize_period_bounds,
)
from backend.domains.users.models import User

FORMAT_LABELS: Dict[str, str] = {
    "paperback": "Brossura",
    "hardcover": "Copertina rigida",
    "ebook": "eBook",
    "audiobook": "Audiolibro",
}


def _effective_pages(tracking: Optional[UserBookTracking], book: Optional[BookCatalog]) -> int:
    if tracking and tracking.total_pages_override and tracking.total_pages_override > 0:
        return tracking.total_pages_override
    if book and book.page_count and book.page_count > 0:
        return book.page_count
    return 0


def _compute_streaks(active_dates: Set[date], today: Optional[date] = None) -> Tuple[int, int]:
    """Computes `(current_streak_days, best_streak_days)` from unique reading dates."""
    if not active_dates:
        return 0, 0
    sorted_days = sorted(active_dates)
    best = 1
    run = 1
    for i in range(1, len(sorted_days)):
        if (sorted_days[i] - sorted_days[i - 1]).days == 1:
            run += 1
            if run > best:
                best = run
        else:
            run = 1

    ref_today = today or date.today()
    current = 0
    cursor = ref_today if ref_today in active_dates else (ref_today - timedelta(days=1))
    while cursor in active_dates:
        current += 1
        cursor -= timedelta(days=1)

    return current, best


def get_book_dashboard_stats(db: Session, current_user: User) -> BookDashboardStats:
    trackings = repo.list_user_book_trackings(db, current_user.id)
    logs = repo.get_all_user_book_logs(db, current_user.id)
    sessions = repo.get_all_user_reading_sessions(db, current_user.id)

    current_year = datetime.now(timezone.utc).year
    books_read_this_year = sum(
        1
        for log in logs
        if log.finished_at is not None and ensure_utc(log.finished_at).year == current_year
    )

    pages_from_sessions = sum(
        max(0, s.pages_read)
        for s in sessions
        if ensure_utc(s.session_date).year == current_year
    )
    # Fallback: if a user completed books this year without recording page sessions, count book pages
    session_book_ids_this_year = {
        s.book_id for s in sessions if ensure_utc(s.session_date).year == current_year and s.pages_read > 0
    }
    tracking_by_book = {t.book_id: t for t in trackings}
    fallback_pages = sum(
        _effective_pages(tracking_by_book.get(log.book_id), log.book)
        for log in logs
        if log.finished_at is not None
        and ensure_utc(log.finished_at).year == current_year
        and log.book_id not in session_book_ids_this_year
    )

    currently_reading = sum(1 for t in trackings if t.status == "reading")
    to_read = sum(1 for t in trackings if t.status == "to_read")

    last_added = trackings[0].book.title if trackings and trackings[0].book else None
    dated_logs = [l for l in logs if l.finished_at is not None]
    last_read = dated_logs[0].book.title if dated_logs and dated_logs[0].book else (
        logs[0].book.title if logs and logs[0].book else None
    )

    return BookDashboardStats(
        books_read_this_year=books_read_this_year,
        pages_read_this_year=pages_from_sessions + fallback_pages,
        total_books_tracked=len(trackings),
        books_currently_reading=currently_reading,
        books_to_read=to_read,
        last_added_book=last_added,
        last_read_book=last_read,
    )


def get_book_full_stats(
    db: Session,
    current_user: User,
    start_date: Optional[date] = None,
    end_date: Optional[date] = None,
) -> BookFullStats:
    trackings = list(repo.list_user_book_trackings(db, current_user.id))
    all_logs = list(repo.get_all_user_book_logs(db, current_user.id))
    all_sessions = list(repo.get_all_user_reading_sessions(db, current_user.id))

    tracking_by_book: Dict[int, UserBookTracking] = {t.book_id: t for t in trackings}
    book_by_id: Dict[int, BookCatalog] = {t.book_id: t.book for t in trackings if t.book is not None}

    period_active = is_period_filtered(start_date, end_date)
    start_dt, end_dt = normalize_period_bounds(start_date, end_date)

    if period_active:
        filtered_logs = [l for l in all_logs if is_datetime_in_period(l.finished_at, start_dt, end_dt)]
        filtered_sessions = [s for s in all_sessions if is_datetime_in_period(s.session_date, start_dt, end_dt)]
    else:
        filtered_logs = all_logs
        filtered_sessions = all_sessions

    # Total pages read (sessions + fallback for completed logs without sessions)
    sessions_by_book: Dict[int, int] = defaultdict(int)
    for s in filtered_sessions:
        sessions_by_book[s.book_id] += max(0, s.pages_read)

    total_pages_read = sum(sessions_by_book.values())
    for log in filtered_logs:
        if sessions_by_book.get(log.book_id, 0) == 0:
            total_pages_read += _effective_pages(tracking_by_book.get(log.book_id), log.book)

    total_books_read = len(filtered_logs)
    avg_pages_per_book = round(total_pages_read / total_books_read, 1) if total_books_read > 0 else 0.0

    # Active dates & streaks
    activity_dates: List[date] = []
    for s in filtered_sessions:
        dt = ensure_utc(s.session_date)
        if dt:
            activity_dates.append(dt.date())
    for l in filtered_logs:
        dt = ensure_utc(l.finished_at)
        if dt:
            activity_dates.append(dt.date())

    _, _, range_days, weekday_occurrences = compute_effective_period_days(
        start_date=start_date,
        end_date=end_date,
        log_dates=activity_dates,
    )
    avg_pages_per_day = round(total_pages_read / range_days, 1) if total_pages_read > 0 else 0.0
    reading_streak_days, best_streak_days = _compute_streaks(set(activity_dates))

    # Status breakdown & completion rate
    status_counts = Counter(t.status for t in trackings)
    read_count = status_counts.get("read", 0)
    to_read_count = status_counts.get("to_read", 0)
    reading_count = status_counts.get("reading", 0)
    total_tracked = len(trackings)
    completion_pct = round((read_count / total_tracked) * 100.0, 1) if total_tracked > 0 else 0.0

    # Genres & Authors & Formats
    genre_counter: Counter[str] = Counter()
    genre_ratings: Dict[str, List[float]] = defaultdict(list)
    author_counter: Counter[str] = Counter()
    format_counter: Counter[str] = Counter()

    counted_books = set()
    for log in filtered_logs:
        book = log.book or book_by_id.get(log.book_id)
        if not book:
            continue
        fmt = log.reading_format or (tracking_by_book.get(log.book_id).preferred_format if log.book_id in tracking_by_book else None)
        if fmt:
            format_counter[FORMAT_LABELS.get(fmt, fmt)] += 1
        if book.genres:
            for g in [x.strip() for x in book.genres.split(",") if x.strip()]:
                genre_counter[g] += 1
                stars = db_rating_to_stars(log.rating)
                if stars is not None:
                    genre_ratings[g].append(stars)
        if book.id not in counted_books:
            counted_books.add(book.id)
            for author in (book.authors or []):
                if author:
                    author_counter[str(author)] += 1

    # Fallback format breakdown from tracking if no logs yet
    if not format_counter:
        for t in trackings:
            if t.preferred_format:
                format_counter[FORMAT_LABELS.get(t.preferred_format, t.preferred_format)] += 1

    total_genre_hits = sum(genre_counter.values()) or 1
    genres_distribution = [
        {"genre": g, "count": c, "percentage": round((c / total_genre_hits) * 100, 1)}
        for g, c in genre_counter.most_common(12)
    ]
    total_fmt_hits = sum(format_counter.values()) or 1
    format_distribution = [
        {"platform": name, "count": c, "percentage": round((c / total_fmt_hits) * 100, 1)}
        for name, c in format_counter.most_common()
    ]
    top_authors = [{"author": a, "count": c} for a, c in author_counter.most_common(10)]

    # Monthly trend (books completed + pages read)
    monthly_books: Dict[str, int] = defaultdict(int)
    monthly_pages: Dict[str, int] = defaultdict(int)
    for l in filtered_logs:
        dt = ensure_utc(l.finished_at)
        if dt:
            key = f"{dt.year}-{dt.month:02d}"
            monthly_books[key] += 1
    for s in filtered_sessions:
        dt = ensure_utc(s.session_date)
        if dt:
            key = f"{dt.year}-{dt.month:02d}"
            monthly_pages[key] += max(0, s.pages_read)

    all_months = sorted(set(monthly_books.keys()) | set(monthly_pages.keys()))
    monthly_trend = [
        {"month": m, "count": monthly_books[m], "pages": monthly_pages[m]}
        for m in all_months[-12:]
    ]

    # Habits by weekday & hour
    weekday_pages: Dict[int, int] = {wd: 0 for wd in range(7)}
    weekday_sessions: Dict[int, int] = {wd: 0 for wd in range(7)}
    hourly_counts: Dict[int, int] = {h: 0 for h in range(24)}
    for s in filtered_sessions:
        dt = ensure_utc(s.session_date)
        if not dt:
            continue
        wd = dt.weekday()
        weekday_pages[wd] += max(0, s.pages_read)
        weekday_sessions[wd] += 1
        hourly_counts[dt.hour] += 1
    for l in filtered_logs:
        dt = ensure_utc(l.finished_at)
        if not dt:
            continue
        if not filtered_sessions:
            weekday_sessions[dt.weekday()] += 1
            hourly_counts[dt.hour] += 1

    by_day_of_week = {WEEKDAYS_ITA[wd]: weekday_sessions[wd] for wd in range(7)}
    avg_pages_by_day_of_week = {
        WEEKDAYS_ITA[wd]: round(weekday_pages[wd] / weekday_occurrences[wd], 1)
        if weekday_occurrences[wd] > 0
        else 0.0
        for wd in range(7)
    }

    # Ratings (0.5..5.0★)
    raw_ratings = [l.rating for l in filtered_logs if l.rating is not None]
    distribution = build_half_star_distribution(raw_ratings)
    avg_rating = compute_average_star_rating(raw_ratings)

    # Best rated books
    best_by_book: Dict[int, Tuple[float, BookCatalog]] = {}
    for l in filtered_logs:
        stars = db_rating_to_stars(l.rating)
        book = l.book or book_by_id.get(l.book_id)
        if stars is not None and book is not None:
            prev = best_by_book.get(book.id)
            if prev is None or stars > prev[0]:
                best_by_book[book.id] = (stars, book)

    top_books = [
        {
            "id": b.id,
            "title": b.title,
            "poster_path": (tracking_by_book[b.id].custom_poster_path if b.id in tracking_by_book and tracking_by_book[b.id].custom_poster_path else b.cover_url),
            "rating": stars,
            "subtitle": b.authors_text or "",
        }
        for stars, b in sorted(best_by_book.values(), key=lambda x: (-x[0], x[1].title))[:10]
    ]

    avg_by_genre = [
        {"genre": g, "avg_rating": round(sum(vals) / len(vals), 2), "count": len(vals)}
        for g, vals in sorted(genre_ratings.items(), key=lambda kv: (-sum(kv[1]) / len(kv[1]), -len(kv[1])))[:10]
    ]

    # Rereads
    logs_per_book: Dict[int, List[UserBookLog]] = defaultdict(list)
    for l in filtered_logs:
        logs_per_book[l.book_id].append(l)

    reread_entries = []
    reread_logs_count = 0
    for bid, blist in logs_per_book.items():
        if len(blist) > 1:
            reread_logs_count += len(blist) - 1
            book = blist[0].book or book_by_id.get(bid)
            if book:
                reread_entries.append(
                    {
                        "id": book.id,
                        "title": book.title,
                        "poster_path": (tracking_by_book[bid].custom_poster_path if bid in tracking_by_book and tracking_by_book[bid].custom_poster_path else book.cover_url),
                        "watch_count": len(blist),
                    }
                )
    reread_entries.sort(key=lambda x: -x["watch_count"])

    total_logs_n = len(filtered_logs)
    first_read_count = max(0, total_logs_n - reread_logs_count)
    exploration_pct = round((first_read_count / total_logs_n) * 100.0, 1) if total_logs_n > 0 else 100.0

    # Calendar day map (`YYYY-MM-DD` -> list of book reading events)
    cal_days: Dict[str, List[Dict[str, Any]]] = defaultdict(list)
    for s in filtered_sessions:
        dt = ensure_utc(s.session_date)
        book = s.book or book_by_id.get(s.book_id)
        if not dt or not book:
            continue
        day_key = dt.date().isoformat()
        poster = (
            tracking_by_book[book.id].custom_poster_path
            if book.id in tracking_by_book and tracking_by_book[book.id].custom_poster_path
            else book.cover_url
        )
        cal_days[day_key].append(
            {
                "type": "session",
                "book_id": book.id,
                "title": book.title,
                "poster_path": poster,
                "pages_read": s.pages_read,
                "to_page": s.to_page,
                "to_percent": s.to_percent,
                "duration_minutes": s.duration_minutes,
            }
        )
    for l in filtered_logs:
        dt = ensure_utc(l.finished_at)
        book = l.book or book_by_id.get(l.book_id)
        if not dt or not book:
            continue
        day_key = dt.date().isoformat()
        poster = (
            tracking_by_book[book.id].custom_poster_path
            if book.id in tracking_by_book and tracking_by_book[book.id].custom_poster_path
            else book.cover_url
        )
        cal_days[day_key].append(
            {
                "type": "completed",
                "book_id": book.id,
                "title": book.title,
                "poster_path": poster,
                "rating": db_rating_to_stars(l.rating),
            }
        )

    return BookFullStats(
        total_pages_read=total_pages_read,
        total_books_read=total_books_read,
        avg_pages_per_book=avg_pages_per_book,
        avg_pages_per_day=avg_pages_per_day,
        reading_streak_days=reading_streak_days,
        best_streak_days=best_streak_days,
        completion_rate={
            "percentage": completion_pct,
            "read": read_count,
            "reading": reading_count,
            "to_read": to_read_count,
            "total": total_tracked,
        },
        status_breakdown={
            "to_read": to_read_count,
            "reading": reading_count,
            "read": read_count,
            "on_hold": status_counts.get("on_hold", 0),
            "dropped": status_counts.get("dropped", 0),
        },
        genres_distribution=genres_distribution,
        format_distribution=format_distribution,
        top_authors=top_authors,
        monthly_trend=monthly_trend,
        habits={
            "by_day_of_week": by_day_of_week,
            "avg_pages_by_day_of_week": avg_pages_by_day_of_week,
            "by_hour": hourly_counts,
            "reading_streak_days": reading_streak_days,
            "best_streak_days": best_streak_days,
        },
        ratings={
            "average": avg_rating,
            "total_rated": len(raw_ratings),
            "distribution": distribution,
            "top_books": top_books,
            "avg_by_genre": avg_by_genre,
        },
        reread={
            "total_rereads": reread_logs_count,
            "exploration_percentage": exploration_pct,
            "nostalgia_percentage": round(100.0 - exploration_pct, 1) if total_logs_n > 0 else 0.0,
            "most_reread": reread_entries[:10],
        },
        calendar={"days": dict(cal_days)},
    )
