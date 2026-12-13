"""
Core catalog and tracking service for the Book Tracker domain.
Re-exports log, session, and quote operations from `book_log_service.py`.
"""
from __future__ import annotations

from datetime import datetime, timezone
from typing import Dict, List, Optional, Sequence

from fastapi import HTTPException, status
from sqlalchemy.orm import Session

from backend.domains.trackers import book_external_client as ext_client
from backend.domains.trackers import book_repository as repo
from backend.domains.trackers.book_log_service import (
    add_book_log,
    add_book_quote,
    default_progress_unit,
    delete_book_log,
    delete_book_quote,
    delete_reading_session,
    effective_pages,
    get_user_quotes,
    record_reading_progress,
    update_book_log,
    update_book_quote,
)
from backend.domains.trackers.book_models import (
    BookCatalog,
    BookQuote,
    UserBookLog,
    UserBookReadingSession,
    UserBookTracking,
)
from backend.domains.trackers.book_schemas import (
    BookCreate,
    BookManualCreate,
    BookPaginatedSearch,
    BookQuoteResponse,
    BookResponse,
    BookUpdate,
    UserBookLogResponse,
    UserBookReadingSessionResponse,
)
from backend.domains.trackers.review_tag_service import get_tags_map_for_book_logs
from backend.domains.users.models import User

__all__ = [
    "list_user_books",
    "get_book_detail",
    "search_books",
    "add_book",
    "create_manual_book",
    "update_book",
    "delete_book",
    "record_reading_progress",
    "delete_reading_session",
    "add_book_log",
    "update_book_log",
    "delete_book_log",
    "get_user_quotes",
    "add_book_quote",
    "update_book_quote",
    "delete_book_quote",
]


def _build_book_response(
    book: BookCatalog,
    tracking: Optional[UserBookTracking],
    logs: Sequence[UserBookLog],
    sessions: Sequence[UserBookReadingSession],
    quotes: Sequence[BookQuote],
    comments_map: Dict[int, List[dict]],
    tags_map: Dict[int, List[dict]],
) -> BookResponse:
    eff_pages = effective_pages(tracking, book)
    log_responses = [
        UserBookLogResponse(
            id=l.id,
            user_id=l.user_id,
            book_id=l.book_id,
            rating=l.rating,
            notes=l.notes,
            review_visibility=l.review_visibility,
            reading_format=l.reading_format,
            started_at=l.started_at,
            finished_at=l.finished_at,
            created_at=l.created_at,
            updated_at=l.updated_at,
            comments=comments_map.get(l.id, []),
            tags=tags_map.get(l.id, []),
        )
        for l in logs
    ]
    session_responses = [UserBookReadingSessionResponse.model_validate(s) for s in sessions]
    quote_responses = [
        BookQuoteResponse(
            id=q.id,
            user_id=q.user_id,
            book_id=q.book_id,
            quote_text=q.quote_text,
            page_number=q.page_number,
            created_at=q.created_at,
            book_title=book.title,
            book_cover_url=book.cover_url,
            book_authors=book.authors_text,
        )
        for q in quotes
    ]

    latest_rated = next((l for l in logs if l.rating is not None), None)
    latest_dated = next((l for l in logs if l.finished_at is not None), None)
    authors_list = [str(a) for a in (book.authors or []) if str(a).strip()]
    authors_text = book.authors_text or (", ".join(authors_list) if authors_list else None)
    series_name = (tracking.custom_series_name if tracking and tracking.custom_series_name else None) or book.series_name
    series_pos = (
        tracking.custom_series_position
        if tracking and tracking.custom_series_position is not None
        else book.series_position
    )

    return BookResponse(
        id=book.id,
        book_id=book.id,
        google_books_id=book.google_books_id,
        open_library_key=book.open_library_key,
        isbn_10=book.isbn_10,
        isbn_13=book.isbn_13,
        source=book.source,
        title=book.title,
        subtitle=book.subtitle,
        original_title=book.original_title,
        authors=authors_list,
        authors_text=authors_text,
        overview=book.overview,
        publisher=book.publisher,
        published_date=book.published_date,
        italy_release_date=book.italy_release_date,
        published_year=book.published_year,
        page_count=book.page_count,
        effective_page_count=eff_pages,
        language=book.language,
        genres=book.genres,
        cover_url=book.cover_url,
        poster_path=book.cover_url,
        average_rating=book.average_rating,
        series_name=series_name,
        series_position=series_pos,
        status=tracking.status if tracking else "untracked",
        current_page=tracking.current_page if tracking else 0,
        progress_percent=tracking.progress_percent if tracking else 0.0,
        progress_unit=tracking.progress_unit if tracking else default_progress_unit(None, eff_pages),
        total_pages_override=tracking.total_pages_override if tracking else None,
        preferred_format=tracking.preferred_format if tracking else None,
        is_rereading=tracking.is_rereading if tracking else False,
        obtained_at=tracking.obtained_at if tracking else None,
        is_obtained=bool(tracking and tracking.obtained_at),
        custom_poster_path=tracking.custom_poster_path if tracking else None,
        custom_backdrop_path=tracking.custom_backdrop_path if tracking else None,
        custom_series_name=tracking.custom_series_name if tracking else None,
        custom_series_position=tracking.custom_series_position if tracking else None,
        started_at=tracking.started_at if tracking else None,
        added_at=tracking.added_at if tracking else None,
        updated_at=tracking.updated_at if tracking else None,
        read_count=len(logs),
        my_rating=latest_rated.rating if latest_rated else None,
        my_last_finished_at=latest_dated.finished_at if latest_dated else None,
        logs=log_responses,
        reading_sessions=session_responses,
        quotes=quote_responses,
    )


def list_user_books(db: Session, current_user: User) -> List[BookResponse]:
    trackings = list(repo.list_user_book_trackings(db, current_user.id))
    if not trackings:
        return []

    all_logs = list(repo.get_all_user_book_logs(db, current_user.id))
    all_sessions = list(repo.get_all_user_reading_sessions(db, current_user.id))
    all_quotes = list(repo.get_user_book_quotes(db, current_user.id))

    log_ids = [l.id for l in all_logs]
    comments_map = repo.get_comments_for_book_logs(db, log_ids)
    tags_map = get_tags_map_for_book_logs(db, log_ids)

    logs_by_book: Dict[int, List[UserBookLog]] = {}
    for l in all_logs:
        logs_by_book.setdefault(l.book_id, []).append(l)

    sessions_by_book: Dict[int, List[UserBookReadingSession]] = {}
    for s in all_sessions:
        sessions_by_book.setdefault(s.book_id, []).append(s)

    quotes_by_book: Dict[int, List[BookQuote]] = {}
    for q in all_quotes:
        quotes_by_book.setdefault(q.book_id, []).append(q)

    return [
        _build_book_response(
            book=t.book,
            tracking=t,
            logs=logs_by_book.get(t.book_id, []),
            sessions=sessions_by_book.get(t.book_id, []),
            quotes=quotes_by_book.get(t.book_id, []),
            comments_map=comments_map,
            tags_map=tags_map,
        )
        for t in trackings
        if t.book is not None
    ]


def get_book_detail(db: Session, current_user: User, book_id: int) -> BookResponse:
    book = repo.get_book_catalog(db, book_id)
    if not book:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Libro non trovato.")
    tracking = repo.get_user_book_tracking(db, current_user.id, book_id)
    logs = list(repo.get_user_logs_for_book(db, current_user.id, book_id))
    sessions = list(repo.get_user_sessions_for_book(db, current_user.id, book_id))
    quotes = list(repo.get_user_book_quotes(db, current_user.id, book_id))
    log_ids = [l.id for l in logs]
    comments_map = repo.get_comments_for_book_logs(db, log_ids)
    tags_map = get_tags_map_for_book_logs(db, log_ids)
    return _build_book_response(book, tracking, logs, sessions, quotes, comments_map, tags_map)


async def search_books(
    db: Session,
    query: str,
    page: int = 1,
    lang: Optional[str] = "it",
) -> BookPaginatedSearch:
    result = await ext_client.search_external_books(query=query, page=page, lang=lang)
    if not result.results:
        return result

    gb_ids = [r.google_books_id for r in result.results if r.google_books_id]
    isbn13s = [r.isbn_13 for r in result.results if r.isbn_13]
    gb_map, isbn_map = repo.find_catalog_ids_for_external_keys(db, gb_ids, isbn13s)
    for r in result.results:
        if r.google_books_id and r.google_books_id in gb_map:
            r.existing_book_id = gb_map[r.google_books_id]
        elif r.isbn_13 and r.isbn_13 in isbn_map:
            r.existing_book_id = isbn_map[r.isbn_13]
    return result


async def add_book(db: Session, current_user: User, payload: BookCreate) -> BookResponse:
    book: Optional[BookCatalog] = None
    if payload.book_id is not None:
        book = repo.get_book_catalog(db, payload.book_id)
        if not book:
            raise HTTPException(status_code=404, detail="Libro non trovato nel catalogo.")
    elif payload.external_data is not None:
        ext = payload.external_data
        book = repo.find_existing_catalog_book(
            db,
            google_books_id=ext.google_books_id,
            open_library_key=ext.open_library_key,
            isbn_13=ext.isbn_13,
            isbn_10=ext.isbn_10,
        )
        if not book:
            enriched = await ext_client.enrich_book_on_save(
                title=ext.title,
                authors=ext.authors,
                isbn_13=ext.isbn_13,
                isbn_10=ext.isbn_10,
                google_cover_url=ext.cover_url,
                published_date=ext.published_date,
                publisher=ext.publisher,
                page_count=ext.page_count,
            )
            authors_clean = [a.strip() for a in ext.authors if a.strip()]
            book = BookCatalog(
                google_books_id=ext.google_books_id,
                open_library_key=ext.open_library_key,
                isbn_10=ext.isbn_10 or enriched.isbn_10,
                isbn_13=ext.isbn_13 or enriched.isbn_13,
                source=ext.source or "google_books",
                title=ext.title.strip(),
                subtitle=ext.subtitle,
                original_title=ext.original_title,
                authors=authors_clean,
                authors_text=", ".join(authors_clean) if authors_clean else None,
                overview=ext.overview,
                publisher=ext.publisher or enriched.publisher,
                published_date=ext.published_date,
                italy_release_date=ext.italy_release_date or enriched.italy_release_date,
                published_year=ext.published_year,
                page_count=ext.page_count or enriched.page_count,
                language=ext.language,
                genres=ext.genres,
                cover_url=enriched.cover_url,
                average_rating=ext.average_rating,
                series_name=ext.series_name,
                series_position=ext.series_position,
            )
            book = repo.create_book_catalog(db, book)
    else:
        raise HTTPException(status_code=400, detail="Specificare book_id o external_data.")

    tracking = repo.get_user_book_tracking(db, current_user.id, book.id)
    now_utc = datetime.now(timezone.utc)
    if not tracking:
        eff_pages = payload.total_pages_override or book.page_count
        unit = default_progress_unit(payload.preferred_format, eff_pages)
        tracking = UserBookTracking(
            user_id=current_user.id,
            book_id=book.id,
            status=payload.status,
            preferred_format=payload.preferred_format,
            total_pages_override=payload.total_pages_override,
            progress_unit=unit,
            current_page=eff_pages if (payload.status == "read" and eff_pages) else 0,
            progress_percent=100.0 if payload.status == "read" else 0.0,
            started_at=now_utc if payload.status == "reading" else None,
            obtained_at=payload.obtained_at or (now_utc if payload.is_obtained else None),
        )
        repo.save_user_book_tracking(db, tracking)
    else:
        tracking.status = payload.status
        if payload.preferred_format is not None:
            tracking.preferred_format = payload.preferred_format
        if payload.status == "reading" and not tracking.started_at:
            tracking.started_at = now_utc
        repo.save_user_book_tracking(db, tracking)

    return get_book_detail(db, current_user, book.id)


def create_manual_book(db: Session, current_user: User, payload: BookManualCreate) -> BookResponse:
    authors_clean = [a.strip() for a in payload.authors if a.strip()]
    pub_year = ext_client._parse_year(payload.published_date)
    if not pub_year and payload.italy_release_date:
        pub_year = payload.italy_release_date.year

    book = BookCatalog(
        source="manual",
        title=payload.title.strip(),
        subtitle=payload.subtitle.strip() if payload.subtitle else None,
        authors=authors_clean,
        authors_text=", ".join(authors_clean) if authors_clean else None,
        overview=payload.overview,
        publisher=payload.publisher,
        published_date=payload.published_date,
        italy_release_date=payload.italy_release_date or ext_client._parse_iso_date(payload.published_date),
        published_year=pub_year,
        page_count=payload.page_count,
        isbn_10=payload.isbn_10,
        isbn_13=payload.isbn_13,
        language=payload.language,
        genres=payload.genres,
        cover_url=payload.cover_url,
        series_name=payload.series_name,
        series_position=payload.series_position,
        created_by_user_id=current_user.id,
    )
    book = repo.create_book_catalog(db, book)

    now_utc = datetime.now(timezone.utc)
    unit = default_progress_unit(payload.preferred_format, payload.page_count)
    tracking = UserBookTracking(
        user_id=current_user.id,
        book_id=book.id,
        status=payload.status,
        preferred_format=payload.preferred_format,
        progress_unit=unit,
        current_page=payload.page_count if (payload.status == "read" and payload.page_count) else 0,
        progress_percent=100.0 if payload.status == "read" else 0.0,
        started_at=now_utc if payload.status == "reading" else None,
    )
    repo.save_user_book_tracking(db, tracking)
    return get_book_detail(db, current_user, book.id)


def update_book(db: Session, current_user: User, book_id: int, payload: BookUpdate) -> BookResponse:
    tracking = repo.get_user_book_tracking(db, current_user.id, book_id)
    if not tracking or not tracking.book:
        raise HTTPException(status_code=404, detail="Libro non trovato nella tua libreria.")

    data = payload.model_dump(exclude_unset=True)
    now_utc = datetime.now(timezone.utc)

    if "italy_release_date" in data:
        tracking.book.italy_release_date = data.pop("italy_release_date")

    if "is_obtained" in data:
        is_obt = data.pop("is_obtained")
        if is_obt is True and not tracking.obtained_at:
            tracking.obtained_at = now_utc
        elif is_obt is False:
            tracking.obtained_at = None

    if "total_pages_override" in data and data["total_pages_override"] == 0:
        data["total_pages_override"] = None

    for key, val in data.items():
        if hasattr(tracking, key):
            setattr(tracking, key, val)

    if "preferred_format" in data and data["preferred_format"] == "audiobook" and "progress_unit" not in data:
        tracking.progress_unit = "percent"

    eff_pages = effective_pages(tracking, tracking.book)
    if tracking.status == "reading" and not tracking.started_at:
        tracking.started_at = now_utc
    elif tracking.status == "read":
        tracking.progress_percent = 100.0
        if eff_pages:
            tracking.current_page = eff_pages
    elif tracking.status == "to_read":
        tracking.current_page = 0
        tracking.progress_percent = 0.0

    repo.save_user_book_tracking(db, tracking)
    return get_book_detail(db, current_user, book_id)


def delete_book(db: Session, current_user: User, book_id: int) -> None:
    tracking = repo.get_user_book_tracking(db, current_user.id, book_id)
    if not tracking:
        raise HTTPException(status_code=404, detail="Libro non trovato nella tua libreria.")
    repo.delete_user_book_tracking(db, tracking)
