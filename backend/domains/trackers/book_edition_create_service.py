"""
Creazione di una nuova edizione concreta collegata a un'Opera esistente (`POST /trackers/books/{work_id}/editions`)
senza alterare lo stato di lettura o il progresso dell'utente.
"""
from __future__ import annotations

from typing import Optional

from fastapi import HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session

from backend.domains.trackers.book_cover_utils import resolve_book_cover
from backend.domains.trackers.book_ingest_repository import (
    acquire_pg_advisory_lock,
    create_edition_from_external,
    resolve_active_work_db,
)
from backend.domains.trackers.book_ingest_service import _validate_optional_isbns
from backend.domains.trackers.book_read_schemas import BookEditionDetailItem
from backend.domains.trackers.book_work_models import BookEdition
from backend.domains.trackers.book_work_schemas import (
    BookWorkEditionCreateRequest,
    BookWorkExternalInput,
)


def create_edition_for_work_sync(
    db: Session,
    *,
    user_id: int,
    work_id: int,
    payload: BookWorkEditionCreateRequest,
) -> BookEditionDetailItem:
    """Aggiunge una nuova edizione a un'Opera (o riusa quella con lo stesso ISBN-13) senza toccare il tracking."""
    work = resolve_active_work_db(db, work_id)
    if work is None:
        raise HTTPException(status_code=404, detail="Libro non trovato nel catalogo.")

    valid_10, valid_13 = _validate_optional_isbns(payload.isbn_13, payload.isbn_10)
    acquire_pg_advisory_lock(db, f"isbn13:{valid_13}" if valid_13 else f"work_ed:{work.id}")

    edition: Optional[BookEdition] = (
        db.execute(select(BookEdition).where(BookEdition.isbn_13 == valid_13)).scalar_one_or_none()
        if valid_13
        else None
    )
    if edition is None:
        ext = BookWorkExternalInput(
            source="manual",
            title=(payload.title or work.canonical_title).strip() or work.canonical_title,
            authors=[str(a) for a in (work.authors or [])],
            publisher=payload.publisher,
            published_year=payload.published_year,
            language=payload.language,
            format=payload.format,
            binding_detail=payload.binding_detail,
            page_count=payload.page_count if payload.format != "audiobook" else None,
            audio_duration_minutes=payload.audio_duration_minutes if payload.format == "audiobook" else None,
            isbn_10=valid_10,
            isbn_13=valid_13,
        )
        edition = create_edition_from_external(db, user_id, work.id, ext, valid_10, valid_13)
        db.commit()
        db.refresh(edition)

    resolved_cover, resolved_src = resolve_book_cover(
        edition_cover_url=edition.cover_url,
        edition_cover_source=edition.cover_source,
        edition_openlibrary_cover_id=edition.openlibrary_cover_id,
        edition_openlibrary_edition_key=edition.openlibrary_edition_key,
        work_default_cover_url=work.default_cover_url,
        work_cover_source=work.cover_source,
        edition_google_books_id=edition.google_books_id,
    )
    return BookEditionDetailItem(
        id=edition.id,
        work_id=edition.work_id,
        title=edition.title,
        subtitle=edition.subtitle,
        authors=[str(a) for a in (edition.authors or work.authors or [])],
        publisher=edition.publisher,
        published_date=edition.published_date,
        published_year=edition.published_year,
        language=edition.language,
        format=edition.format,
        binding_detail=edition.binding_detail,
        page_count=edition.page_count,
        audio_duration_minutes=edition.audio_duration_minutes,
        isbn_10=edition.isbn_10,
        isbn_13=edition.isbn_13,
        cover_url=resolved_cover,
        cover_source=resolved_src,
        source=edition.source,
        source_url=edition.source_url,
        apple_track_id=edition.apple_track_id,
        google_books_id=edition.google_books_id,
        openlibrary_edition_key=edition.openlibrary_edition_key,
        is_default_italian=bool(edition.is_default_italian),
    )
