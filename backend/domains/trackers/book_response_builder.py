"""
DTO builder for Book Tracker API responses (`BookResponse`).
Resolves user-specific overrides (custom title, authors, pages, series) over shared catalog entries.
"""
from __future__ import annotations

from typing import Dict, List, Optional, Sequence

from backend.domains.trackers.book_log_service import (
    default_progress_unit,
    effective_pages,
)
from backend.domains.trackers.book_models import (
    BookCatalog,
    BookQuote,
    UserBookLog,
    UserBookReadingSession,
    UserBookTracking,
)
from backend.domains.trackers.book_schemas import (
    BookQuoteResponse,
    BookResponse,
    UserBookLogResponse,
    UserBookReadingSessionResponse,
)


def build_book_response(
    book: BookCatalog,
    tracking: Optional[UserBookTracking],
    logs: Sequence[UserBookLog],
    sessions: Sequence[UserBookReadingSession],
    quotes: Sequence[BookQuote],
    comments_map: Dict[int, List[dict]],
    tags_map: Dict[int, List[dict]],
) -> BookResponse:
    eff_pages = effective_pages(tracking, book)
    effective_title = (
        tracking.custom_title.strip()
        if tracking and tracking.custom_title and tracking.custom_title.strip()
        else book.title
    )
    raw_authors = (
        tracking.custom_authors
        if tracking and tracking.custom_authors
        else (book.authors or [])
    )
    authors_list = [str(a).strip() for a in raw_authors if str(a).strip()]
    authors_text = ", ".join(authors_list) if authors_list else book.authors_text
    series_name = (
        tracking.custom_series_name if tracking and tracking.custom_series_name else None
    ) or book.series_name
    series_pos = (
        tracking.custom_series_position
        if tracking and tracking.custom_series_position is not None
        else book.series_position
    )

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
            book_title=effective_title,
            book_cover_url=book.cover_url,
            book_authors=authors_text,
        )
        for q in quotes
    ]

    latest_rated = next((l for l in logs if l.rating is not None), None)
    latest_dated = next((l for l in logs if l.finished_at is not None), None)

    return BookResponse(
        id=book.id,
        book_id=book.id,
        google_books_id=book.google_books_id,
        open_library_key=book.open_library_key,
        isbn_10=book.isbn_10,
        isbn_13=book.isbn_13,
        source=book.source,
        title=effective_title,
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
        custom_title=tracking.custom_title if tracking else None,
        custom_authors=tracking.custom_authors if tracking else None,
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
