"""
Reading progress sessions, reading logs/reviews, and book quotes service.
Extracted from `book_service.py` to keep domain services modular and concise.
"""
from __future__ import annotations

from datetime import date, datetime, time, timezone
from typing import List, Optional, Union

from fastapi import HTTPException
from sqlalchemy.orm import Session

from backend.domains.trackers import book_repository as repo
from backend.domains.trackers.book_models import (
    BookCatalog,
    BookQuote,
    UserBookLog,
    UserBookReadingSession,
    UserBookTracking,
)
from backend.domains.trackers.book_schemas import (
    BookProgressUpdate,
    BookQuoteCreate,
    BookQuoteResponse,
    BookQuoteUpdate,
    BookResponse,
    UserBookLogCreate,
    UserBookLogUpdate,
)
from backend.domains.trackers.review_tag_service import sync_review_tags
from backend.domains.users.models import User


def normalize_dt(value: Optional[Union[datetime, date]]) -> Optional[datetime]:
    if value is None:
        return None
    if isinstance(value, datetime):
        return value if value.tzinfo is not None else value.replace(tzinfo=timezone.utc)
    # Date-only: store at 12:00 UTC to avoid midnight timezone shift issues (TRACKERS-059)
    return datetime.combine(value, time(12, 0, 0), tzinfo=timezone.utc)


def effective_pages(tracking: Optional[UserBookTracking], book: BookCatalog) -> Optional[int]:
    if tracking and tracking.total_pages_override and tracking.total_pages_override > 0:
        return tracking.total_pages_override
    if book.page_count and book.page_count > 0:
        return book.page_count
    return None


def default_progress_unit(preferred_format: Optional[str], eff_pages: Optional[int]) -> str:
    if preferred_format == "audiobook" or not eff_pages:
        return "percent"
    return "pages"


def record_reading_progress(
    db: Session,
    current_user: User,
    book_id: int,
    payload: BookProgressUpdate,
) -> BookResponse:
    from backend.domains.trackers.book_service import get_book_detail

    tracking = repo.get_user_book_tracking(db, current_user.id, book_id)
    if not tracking or not tracking.book:
        raise HTTPException(status_code=404, detail="Libro non trovato nella tua libreria.")

    now_utc = datetime.now(timezone.utc)
    eff_pages = effective_pages(tracking, tracking.book)
    prev_page = tracking.current_page or 0
    prev_pct = float(tracking.progress_percent or 0.0)

    requested_unit = payload.progress_unit or tracking.progress_unit
    if payload.progress_percent is not None and payload.current_page is None:
        requested_unit = "percent"
    elif payload.current_page is not None and payload.progress_percent is None and eff_pages:
        requested_unit = "pages"
    elif not eff_pages:
        requested_unit = "percent"

    new_page = prev_page
    new_pct = prev_pct

    if requested_unit == "percent" or not eff_pages:
        pct_val = payload.progress_percent if payload.progress_percent is not None else prev_pct
        new_pct = round(max(0.0, min(100.0, float(pct_val))), 1)
        new_page = int(round((new_pct / 100.0) * eff_pages)) if (eff_pages and eff_pages > 0) else 0
    else:
        raw_page = payload.current_page if payload.current_page is not None else prev_page
        new_page = max(0, min(eff_pages, int(raw_page))) if eff_pages else max(0, int(raw_page))
        new_pct = round((new_page / eff_pages) * 100.0, 1) if eff_pages else 0.0

    pages_delta = max(0, new_page - prev_page) if eff_pages else 0
    pct_delta = round(max(0.0, new_pct - prev_pct), 1)

    tracking.progress_unit = requested_unit
    tracking.current_page = new_page
    tracking.progress_percent = new_pct

    if tracking.status in ("to_read", "on_hold") and (new_page > 0 or new_pct > 0):
        tracking.status = "reading"
        if not tracking.started_at:
            tracking.started_at = now_utc

    session_dt = normalize_dt(payload.session_date) or now_utc
    if pages_delta > 0 or pct_delta > 0 or (payload.duration_minutes and payload.duration_minutes > 0) or payload.note:
        session = UserBookReadingSession(
            user_id=current_user.id,
            book_id=book_id,
            session_date=session_dt,
            from_page=prev_page if eff_pages else None,
            to_page=new_page if eff_pages else None,
            pages_read=pages_delta,
            from_percent=prev_pct,
            to_percent=new_pct,
            percent_delta=pct_delta,
            duration_minutes=payload.duration_minutes,
            note=payload.note,
        )
        repo.save_reading_session(db, session)

    if payload.mark_as_read:
        tracking.status = "read"
        tracking.progress_percent = 100.0
        if eff_pages:
            tracking.current_page = eff_pages
        tracking.is_rereading = False
        log = UserBookLog(
            user_id=current_user.id,
            book_id=book_id,
            reading_format=tracking.preferred_format,
            started_at=tracking.started_at,
            finished_at=session_dt,
            review_visibility="friends_only",
        )
        repo.save_book_log(db, log)

    repo.save_user_book_tracking(db, tracking)
    return get_book_detail(db, current_user, book_id)


def delete_reading_session(db: Session, current_user: User, session_id: int) -> BookResponse:
    from backend.domains.trackers.book_service import get_book_detail

    session = repo.get_reading_session_by_id(db, session_id)
    if not session or session.user_id != current_user.id:
        raise HTTPException(status_code=404, detail="Sessione di lettura non trovata.")
    book_id = session.book_id
    repo.delete_reading_session(db, session)
    return get_book_detail(db, current_user, book_id)


def add_book_log(
    db: Session,
    current_user: User,
    book_id: int,
    payload: UserBookLogCreate,
) -> BookResponse:
    from backend.domains.trackers.book_service import get_book_detail

    tracking = repo.get_user_book_tracking(db, current_user.id, book_id)
    if not tracking or not tracking.book:
        book = repo.get_book_catalog(db, book_id)
        if not book:
            raise HTTPException(status_code=404, detail="Libro non trovato.")
        eff = book.page_count
        tracking = UserBookTracking(
            user_id=current_user.id,
            book_id=book_id,
            status="read",
            progress_unit=default_progress_unit(payload.reading_format, eff),
            current_page=eff or 0,
            progress_percent=100.0,
            preferred_format=payload.reading_format,
        )
        repo.save_user_book_tracking(db, tracking)

    now_utc = datetime.now(timezone.utc)
    finished_dt = None if payload.is_historic else (normalize_dt(payload.finished_at) or now_utc)
    started_dt = normalize_dt(payload.started_at) or (None if payload.is_historic else tracking.started_at)

    log = UserBookLog(
        user_id=current_user.id,
        book_id=book_id,
        rating=payload.rating,
        notes=payload.notes,
        review_visibility=payload.review_visibility or "friends_only",
        reading_format=payload.reading_format or tracking.preferred_format,
        started_at=started_dt,
        finished_at=finished_dt,
    )
    log = repo.save_book_log(db, log)

    if payload.tag_ids is not None:
        sync_review_tags(db, current_user.id, payload.tag_ids, book_log_id=log.id)

    eff_pages = effective_pages(tracking, tracking.book)
    tracking.status = "read"
    tracking.is_rereading = False
    tracking.progress_percent = 100.0
    if eff_pages:
        tracking.current_page = eff_pages
    if payload.reading_format and not tracking.preferred_format:
        tracking.preferred_format = payload.reading_format
    repo.save_user_book_tracking(db, tracking)

    return get_book_detail(db, current_user, book_id)


def update_book_log(
    db: Session,
    current_user: User,
    log_id: int,
    payload: UserBookLogUpdate,
) -> BookResponse:
    from backend.domains.trackers.book_service import get_book_detail

    log = repo.get_book_log_by_id(db, log_id)
    if not log or log.user_id != current_user.id:
        raise HTTPException(status_code=404, detail="Recensione libro non trovata.")

    data = payload.model_dump(exclude_unset=True)
    tag_ids = data.pop("tag_ids", None)

    if "started_at" in data:
        log.started_at = normalize_dt(data.pop("started_at"))
    if "finished_at" in data:
        log.finished_at = normalize_dt(data.pop("finished_at"))

    for key, val in data.items():
        if hasattr(log, key):
            setattr(log, key, val)

    repo.save_book_log(db, log)
    if tag_ids is not None:
        sync_review_tags(db, current_user.id, tag_ids, book_log_id=log.id)

    return get_book_detail(db, current_user, log.book_id)


def delete_book_log(db: Session, current_user: User, log_id: int) -> BookResponse:
    from backend.domains.trackers.book_service import get_book_detail

    log = repo.get_book_log_by_id(db, log_id)
    if not log or log.user_id != current_user.id:
        raise HTTPException(status_code=404, detail="Recensione libro non trovata.")
    book_id = log.book_id
    repo.delete_book_log(db, log)
    remaining = repo.get_user_logs_for_book(db, current_user.id, book_id)
    if not remaining:
        tracking = repo.get_user_book_tracking(db, current_user.id, book_id)
        if tracking and tracking.status == "read":
            tracking.status = "to_read"
            tracking.current_page = 0
            tracking.progress_percent = 0.0
            repo.save_user_book_tracking(db, tracking)
    return get_book_detail(db, current_user, book_id)


def get_user_quotes(db: Session, current_user: User) -> List[BookQuoteResponse]:
    quotes = repo.get_user_book_quotes(db, current_user.id)
    return [
        BookQuoteResponse(
            id=q.id,
            user_id=q.user_id,
            book_id=q.book_id,
            quote_text=q.quote_text,
            page_number=q.page_number,
            created_at=q.created_at,
            book_title=q.book.title if q.book else None,
            book_cover_url=q.book.cover_url if q.book else None,
            book_authors=q.book.authors_text if q.book else None,
        )
        for q in quotes
    ]


def add_book_quote(
    db: Session,
    current_user: User,
    book_id: int,
    payload: BookQuoteCreate,
) -> BookQuoteResponse:
    book = repo.get_book_catalog(db, book_id)
    if not book:
        raise HTTPException(status_code=404, detail="Libro non trovato.")
    quote = BookQuote(
        user_id=current_user.id,
        book_id=book_id,
        quote_text=payload.quote_text.strip(),
        page_number=payload.page_number,
    )
    quote = repo.save_book_quote(db, quote)
    return BookQuoteResponse(
        id=quote.id,
        user_id=quote.user_id,
        book_id=quote.book_id,
        quote_text=quote.quote_text,
        page_number=quote.page_number,
        created_at=quote.created_at,
        book_title=book.title,
        book_cover_url=book.cover_url,
        book_authors=book.authors_text,
    )


def update_book_quote(
    db: Session,
    current_user: User,
    quote_id: int,
    payload: BookQuoteUpdate,
) -> BookQuoteResponse:
    quote = repo.get_book_quote_by_id(db, quote_id)
    if not quote or quote.user_id != current_user.id:
        raise HTTPException(status_code=404, detail="Citazione non trovata.")
    data = payload.model_dump(exclude_unset=True)
    if "quote_text" in data and data["quote_text"]:
        quote.quote_text = data["quote_text"].strip()
    if "page_number" in data:
        quote.page_number = data["page_number"]
    quote = repo.save_book_quote(db, quote)
    book = repo.get_book_catalog(db, quote.book_id)
    return BookQuoteResponse(
        id=quote.id,
        user_id=quote.user_id,
        book_id=quote.book_id,
        quote_text=quote.quote_text,
        page_number=quote.page_number,
        created_at=quote.created_at,
        book_title=book.title if book else None,
        book_cover_url=book.cover_url if book else None,
        book_authors=book.authors_text if book else None,
    )


def delete_book_quote(db: Session, current_user: User, quote_id: int) -> None:
    quote = repo.get_book_quote_by_id(db, quote_id)
    if not quote or quote.user_id != current_user.id:
        raise HTTPException(status_code=404, detail="Citazione non trovata.")
    repo.delete_book_quote(db, quote)
