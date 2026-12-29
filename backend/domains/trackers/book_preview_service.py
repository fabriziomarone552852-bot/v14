"""
Servizio di anteprima in sola lettura di un libro (`GET /trackers/books/preview`, v15.10.0).
Garanzie: ZERO scritture DB, ordine copertine Rev. 3, nessuna sessione DB aperta durante HTTP.
"""
from __future__ import annotations

from typing import List, Optional

from sqlalchemy.orm import Session

from backend.core.concurrency import run_with_db_in_thread
from backend.domains.trackers.book_cover_utils import resolve_book_cover
from backend.domains.trackers.book_schemas import BookSearchResult
from backend.domains.trackers.book_search_matcher import (
    LocalMatchSnapshot,
    lookup_local_catalog_sync,
)
from backend.domains.trackers.book_text_utils import (
    normalize_isbn_pair,
    visual_group_key,
)
from backend.domains.trackers.book_work_schemas import BookPreviewResponse


async def preview_book_unified(
    db: Optional[Session],
    *,
    title: str,
    source: str = "apple_books",
    authors: Optional[List[str]] = None,
    isbn_13: Optional[str] = None,
    isbn_10: Optional[str] = None,
    google_books_id: Optional[str] = None,
    apple_track_id: Optional[str] = None,
    openlibrary_work_id: Optional[str] = None,
    openlibrary_edition_key: Optional[str] = None,
    openlibrary_cover_id: Optional[int] = None,
    cover_url: Optional[str] = None,
    overview: Optional[str] = None,
    source_url: Optional[str] = None,
    publisher: Optional[str] = None,
    published_date: Optional[str] = None,
    published_year: Optional[int] = None,
    page_count: Optional[int] = None,
    language: Optional[str] = None,
    genres: Optional[str] = None,
    book_format: str = "paper",
) -> BookPreviewResponse:
    """Anteprima in sola lettura di un libro (zero scritture DB, ordine copertine Rev. 3)."""
    valid_10, valid_13 = normalize_isbn_pair(isbn_13, isbn_10)
    clean_authors = [a.strip() for a in (authors or []) if a.strip()]
    src = (source or "apple_books").strip().lower()

    probe_item = BookSearchResult(
        external_id=apple_track_id or google_books_id or openlibrary_edition_key or title,
        apple_track_id=apple_track_id,
        google_books_id=google_books_id,
        openlibrary_work_id=openlibrary_work_id,
        openlibrary_edition_key=openlibrary_edition_key,
        openlibrary_cover_id=openlibrary_cover_id,
        isbn_10=valid_10,
        isbn_13=valid_13,
        source=src,
        source_url=source_url,
        title=title.strip(),
        authors=clean_authors,
        visual_group_key=visual_group_key(title, clean_authors),
    )

    snap: LocalMatchSnapshot = await run_with_db_in_thread(
        lookup_local_catalog_sync,
        query=valid_13 or title,
        isbn_13=valid_13,
        external_items=[probe_item],
        db=db,
    )

    existing_work_id: Optional[int] = None
    existing_edition_id: Optional[int] = None
    if valid_13 and valid_13 in snap.by_isbn13:
        existing_work_id, existing_edition_id = snap.by_isbn13[valid_13]
    elif google_books_id and google_books_id in snap.by_google_id:
        existing_work_id, existing_edition_id = snap.by_google_id[google_books_id]
    elif apple_track_id and apple_track_id in snap.by_apple_id:
        existing_work_id, existing_edition_id = snap.by_apple_id[apple_track_id]
    elif openlibrary_edition_key and openlibrary_edition_key in snap.by_ol_edition:
        existing_work_id, existing_edition_id = snap.by_ol_edition[openlibrary_edition_key]
    elif openlibrary_work_id and openlibrary_work_id in snap.by_ol_work:
        existing_work_id = snap.by_ol_work[openlibrary_work_id]

    gkey = visual_group_key(title, clean_authors)
    candidates = snap.candidates_by_group_key.get(gkey, []) if existing_work_id is None else []

    resolved_cover, resolved_src = resolve_book_cover(
        edition_cover_url=cover_url if src != "google_books" else None,
        edition_cover_source=src if src in ("apple_books", "open_library") else None,
        edition_openlibrary_cover_id=openlibrary_cover_id,
        edition_openlibrary_edition_key=openlibrary_edition_key,
        edition_google_books_id=google_books_id,
    )

    attribution_map = {
        "apple_books": "Vedi su Apple Books",
        "google_books": "Powered by Google",
        "open_library": "Dati da Open Library",
    }

    return BookPreviewResponse(
        title=title.strip(),
        authors=clean_authors,
        source=src,
        source_url=source_url,
        attribution_label=attribution_map.get(src),
        overview=None if src == "google_books" else overview,
        overview_source=None if (src == "google_books" or not overview) else src,
        google_overview_deferred=(src == "google_books"),
        publisher=publisher,
        published_date=published_date,
        published_year=published_year,
        page_count=page_count,
        language=language,
        genres=genres,
        format=book_format,
        isbn_10=valid_10,
        isbn_13=valid_13,
        apple_track_id=apple_track_id,
        google_books_id=google_books_id,
        openlibrary_work_id=openlibrary_work_id,
        openlibrary_edition_key=openlibrary_edition_key,
        openlibrary_cover_id=openlibrary_cover_id,
        resolved_cover_url=resolved_cover,
        resolved_cover_source=resolved_src,
        existing_work_id=existing_work_id,
        existing_edition_id=existing_edition_id,
        already_in_vita=existing_work_id is not None,
        candidate_existing_works=candidates,
        can_create_manual=True,
    )
