"""
Query SQLAlchemy Core `O(1)` per le Statistiche Complete Libri (`GET /trackers/books/full-stats`, Blocco 5).

Esegue esattamente 5 query SQL Core pure (+1 obiettivo = 6 totali) senza idratare ORM,
senza `AT TIME ZONE`, senza `OFFSET` e filtrando solo i libri presenti in `user_book_tracking`.
"""
from __future__ import annotations

from dataclasses import dataclass
from datetime import date
from typing import Dict, List, Optional, Tuple

from sqlalchemy import Connection, and_, case, func, select

from backend.domains.trackers.book_author_identity import canonicalize_authors_list
from backend.domains.trackers.book_models import (
    UserBookLog,
    UserBookReadingSession,
    UserBookTracking,
)
from backend.domains.trackers.book_stats_dashboard_queries import (
    resolve_stats_row_cover,
    work_ids_filter_clause,
)
from backend.domains.trackers.book_work_models import (
    BookAbandonedAttempt,
    BookEdition,
    BookWork,
)


@dataclass(frozen=True)
class TrackedBookStatsRow:
    work_id: int
    status: str
    preferred_format: Optional[str]
    total_pages_override: Optional[int]
    total_minutes_override: Optional[int]
    custom_poster_path: Optional[str]
    current_cycle_number: int
    started_rome_date: Optional[date]
    dropped_rome_date: Optional[date]
    dropped_unlogged_pages: int
    dropped_unlogged_audio_minutes: int
    title: str
    authors: List[str]
    genres: Optional[str]
    cover_url: Optional[str]
    edition_page_count: Optional[int]
    edition_language: Optional[str]

    @property
    def effective_page_count(self) -> int:
        if self.total_pages_override and self.total_pages_override > 0:
            return int(self.total_pages_override)
        if self.edition_page_count and self.edition_page_count > 0:
            return int(self.edition_page_count)
        return 0


@dataclass(frozen=True)
class BookLogStatsRow:
    log_id: int
    work_id: int
    cycle_number: int
    rating: Optional[float]
    reading_format: Optional[str]
    started_rome_date: Optional[date]
    finished_date_precision: str
    finished_rome_date: Optional[date]
    finished_year: Optional[int]
    residual_pages: int
    residual_audio_minutes: int
    edition_page_count: Optional[int]
    edition_language: Optional[str]


@dataclass(frozen=True)
class BookAbandonedStatsRow:
    work_id: int
    cycle_number: int
    reading_format: str
    started_rome_date: Optional[date]
    dropped_rome_date: Optional[date]
    unlogged_pages: int
    unlogged_audio_minutes: int


@dataclass(frozen=True)
class BookSessionBucketRow:
    work_id: int
    cycle_number: int
    session_rome_date: date
    reading_format: str
    sessions_count: int
    pages_read: int
    audio_minutes: int


def fetch_full_stats_inputs_core(
    conn: Connection,
    *,
    user_id: int,
    filter_start: Optional[date],
    filter_end: Optional[date],
) -> Tuple[
    List[TrackedBookStatsRow],
    List[BookLogStatsRow],
    List[BookAbandonedStatsRow],
    List[BookSessionBucketRow],
    Dict[Optional[int], int],
]:
    """Esegue esattamente 5 query SQL Core pure (`O(1)`) senza idratare ORM né testi lunghi."""
    tr_rows = conn.execute(
        select(
            UserBookTracking.work_id, UserBookTracking.status, UserBookTracking.preferred_format,
            UserBookTracking.total_pages_override, UserBookTracking.total_minutes_override,
            UserBookTracking.custom_poster_path, UserBookTracking.current_cycle_number,
            UserBookTracking.started_rome_date, UserBookTracking.dropped_rome_date,
            UserBookTracking.dropped_unlogged_pages, UserBookTracking.dropped_unlogged_audio_minutes,
            BookWork.canonical_title, BookWork.authors, BookWork.genres,
            BookWork.default_cover_url, BookWork.cover_source,
            BookEdition.page_count, BookEdition.language,
            BookEdition.cover_url, BookEdition.cover_source,
            BookEdition.openlibrary_cover_id, BookEdition.openlibrary_edition_key,
            BookEdition.google_books_id,
        )
        .select_from(UserBookTracking)
        .join(BookWork, BookWork.id == UserBookTracking.work_id)
        .outerjoin(BookEdition, BookEdition.id == UserBookTracking.edition_id)
        .where(UserBookTracking.user_id == user_id, UserBookTracking.work_id.is_not(None))
    ).all()
    tracked = [
        TrackedBookStatsRow(
            work_id=int(r[0]), status=str(r[1]), preferred_format=r[2],
            total_pages_override=r[3], total_minutes_override=r[4], custom_poster_path=r[5],
            current_cycle_number=int(r[6] or 1), started_rome_date=r[7], dropped_rome_date=r[8],
            dropped_unlogged_pages=int(r[9] or 0), dropped_unlogged_audio_minutes=int(r[10] or 0),
            title=str(r[11]), authors=canonicalize_authors_list(str(a) for a in (r[12] or []) if str(a).strip()),
            genres=r[13], cover_url=resolve_stats_row_cover(r[5], r[18], r[19], r[20], r[21], r[22], r[14], r[15]),
            edition_page_count=r[16], edition_language=r[17],
        )
        for r in tr_rows
    ]

    tracked_ids = [t.work_id for t in tracked]
    tracked_set = set(tracked_ids)
    wid_log = work_ids_filter_clause(conn, UserBookLog.work_id, tracked_ids)
    wid_att = work_ids_filter_clause(conn, BookAbandonedAttempt.work_id, tracked_ids)
    wid_sess = work_ids_filter_clause(conn, UserBookReadingSession.work_id, tracked_ids)

    lg_rows = conn.execute(
        select(
            UserBookLog.id, UserBookLog.work_id, UserBookLog.cycle_number,
            UserBookLog.rating, UserBookLog.reading_format, UserBookLog.started_rome_date,
            UserBookLog.finished_date_precision, UserBookLog.finished_rome_date,
            UserBookLog.finished_year, UserBookLog.residual_pages, UserBookLog.residual_audio_minutes,
            BookEdition.page_count, BookEdition.language,
        )
        .select_from(UserBookLog)
        .outerjoin(BookEdition, BookEdition.id == UserBookLog.edition_id)
        .where(UserBookLog.user_id == user_id, UserBookLog.work_id.is_not(None), wid_log)
        .order_by(
            case((UserBookLog.finished_rome_date.is_not(None), 0), else_=1),
            UserBookLog.finished_rome_date.asc(),
            case((UserBookLog.finished_year.is_not(None), 0), else_=1),
            UserBookLog.finished_year.asc(),
            UserBookLog.id.asc(),
        )
    ).all()
    logs = [
        BookLogStatsRow(
            log_id=int(r[0]), work_id=int(r[1]), cycle_number=int(r[2] or 1),
            rating=float(r[3]) if r[3] is not None else None, reading_format=r[4],
            started_rome_date=r[5], finished_date_precision=(str(r[6] or "day")).strip().lower(),
            finished_rome_date=r[7], finished_year=int(r[8]) if r[8] is not None else None,
            residual_pages=int(r[9] or 0), residual_audio_minutes=int(r[10] or 0),
            edition_page_count=r[11], edition_language=r[12],
        )
        for r in lg_rows
        if int(r[1]) in tracked_set
    ]

    att_rows = conn.execute(
        select(
            BookAbandonedAttempt.work_id, BookAbandonedAttempt.cycle_number,
            BookAbandonedAttempt.reading_format, BookAbandonedAttempt.started_rome_date,
            BookAbandonedAttempt.dropped_rome_date, BookAbandonedAttempt.unlogged_pages,
            BookAbandonedAttempt.unlogged_audio_minutes,
        )
        .select_from(BookAbandonedAttempt)
        .where(BookAbandonedAttempt.user_id == user_id, wid_att)
    ).all()
    attempts = [
        BookAbandonedStatsRow(
            work_id=int(r[0]), cycle_number=int(r[1] or 1), reading_format=str(r[2] or "paper"),
            started_rome_date=r[3], dropped_rome_date=r[4],
            unlogged_pages=int(r[5] or 0), unlogged_audio_minutes=int(r[6] or 0),
        )
        for r in att_rows
        if int(r[0]) in tracked_set
    ]

    sess_rows = conn.execute(
        select(
            UserBookReadingSession.work_id, UserBookReadingSession.cycle_number,
            UserBookReadingSession.session_rome_date, UserBookReadingSession.reading_format,
            func.count(UserBookReadingSession.id),
            func.coalesce(func.sum(UserBookReadingSession.pages_read), 0),
            func.coalesce(func.sum(UserBookReadingSession.audio_minutes_delta), 0),
        )
        .select_from(UserBookReadingSession)
        .where(UserBookReadingSession.user_id == user_id, UserBookReadingSession.work_id.is_not(None), wid_sess)
        .group_by(
            UserBookReadingSession.work_id, UserBookReadingSession.cycle_number,
            UserBookReadingSession.session_rome_date, UserBookReadingSession.reading_format,
        )
    ).all()
    sessions = [
        BookSessionBucketRow(
            work_id=int(r[0]), cycle_number=int(r[1] or 1), session_rome_date=r[2],
            reading_format=str(r[3] or "paper"), sessions_count=int(r[4] or 0),
            pages_read=int(r[5] or 0), audio_minutes=int(r[6] or 0),
        )
        for r in sess_rows
        if isinstance(r[2], date) and int(r[0]) in tracked_set
    ]

    hour_conds = [UserBookReadingSession.user_id == user_id, UserBookReadingSession.work_id.is_not(None), wid_sess]
    if filter_start is not None:
        hour_conds.append(UserBookReadingSession.session_rome_date >= filter_start)
    if filter_end is not None:
        hour_conds.append(UserBookReadingSession.session_rome_date <= filter_end)
    hour_rows = conn.execute(
        select(UserBookReadingSession.session_rome_hour, func.count(UserBookReadingSession.id))
        .select_from(UserBookReadingSession)
        .where(*hour_conds)
        .group_by(UserBookReadingSession.session_rome_hour)
    ).all()
    hour_buckets: Dict[Optional[int], int] = {
        (int(h) if h is not None else None): int(cnt or 0) for h, cnt in hour_rows
    }

    return tracked, logs, attempts, sessions, hour_buckets
