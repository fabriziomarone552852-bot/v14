"""
Servizio di ricerca unificata e anteprima in sola lettura per i Libri (v15.10.0 Blocco 2A).

Garanzie:
- Ricerca e anteprima NON scrivono mai righe nelle tabelle Libri.
- Nessuna sessione DB aperta durante le chiamate HTTP esterne.
- ISBN errato -> 422 chiaro con 0 chiamate esterne.
- Matching locale e raggruppamento solo visivo delegati a `book_search_matcher.py`.
"""
from __future__ import annotations

from typing import List, Optional

from fastapi import HTTPException, status
from sqlalchemy.orm import Session

from backend.core.concurrency import run_with_db_in_thread
from backend.domains.trackers.book_cover_utils import resolve_book_cover
from backend.domains.trackers.book_providers import (
    MultiProviderSearchResult,
    PROVIDER_OVERALL_TIMEOUT_SECONDS,
    PROVIDER_SOFT_BUDGET_SECONDS,
    search_three_providers,
)
from backend.domains.trackers.book_schemas import BookPaginatedSearch, BookSearchResult
from backend.domains.trackers.book_search_matcher import (
    LocalMatchSnapshot,
    apply_local_matches_and_build_groups,
    lookup_local_catalog_sync,
)
from backend.domains.trackers.book_text_utils import (
    normalize_isbn_pair,
    parse_isbn_query,
    visual_group_key,
)
from backend.domains.trackers.book_work_schemas import BookPreviewResponse


def search_local_books_sync(
    db: Session,
    *,
    query: str,
    page: int = 1,
    page_size: int = 20,
) -> BookPaginatedSearch:
    """
    Ricerca ISTANTANEA solo sul catalogo locale di Vita (`< 300ms`, zero chiamate esterne).
    Permette al client di mostrare subito i libri "Già presente in Vita" mentre le 3 fonti
    esterne rispondono in parallelo (max 2 richieste totali dal dispositivo).
    """
    cleaned_q = query.strip()
    if not cleaned_q:
        return BookPaginatedSearch(
            page=page,
            results=[],
            total_pages=0,
            total_results=0,
            provider="vita_local_only",
            sources_status={"vita_catalog": "ok"},
            unavailable_sources=[],
            local_matches_count=0,
            can_create_manual=True,
        )

    isbn_check = parse_isbn_query(cleaned_q)
    if isbn_check.is_isbn_candidate and not isbn_check.valid:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail=isbn_check.error or "Codice ISBN non valido: controlla la cifra finale.",
        )

    isbn_13 = isbn_check.isbn_13 if isbn_check.valid else None
    snap = lookup_local_catalog_sync(db, query=cleaned_q, isbn_13=isbn_13, external_items=[])
    flat_results, groups_payload = apply_local_matches_and_build_groups([], snap, limit=max(page_size, 20))
    total_results = len(flat_results)
    return BookPaginatedSearch(
        page=page,
        results=flat_results,
        total_pages=1 if total_results > 0 else 0,
        total_results=total_results,
        provider="vita_local_only",
        groups=groups_payload,
        sources_status={"vita_catalog": "ok"},
        unavailable_sources=[],
        local_matches_count=total_results,
        can_create_manual=True,
        normalized_isbn_13=isbn_13,
    )


async def search_books_unified(
    db: Optional[Session],
    *,
    query: str,
    page: int = 1,
    page_size: int = 20,
    lang: Optional[str] = "it",
    use_persistent_db: bool = True,
    soft_budget_seconds: float = PROVIDER_SOFT_BUDGET_SECONDS,
    provider_timeout_seconds: float = PROVIDER_OVERALL_TIMEOUT_SECONDS,
) -> BookPaginatedSearch:
    """Ricerca unificata 3 fonti + catalogo locale Vita (sola lettura su tabelle Libri)."""
    cleaned_q = query.strip()
    if not cleaned_q:
        return BookPaginatedSearch(
            page=page,
            results=[],
            total_pages=0,
            total_results=0,
            provider="none",
            sources_status={},
            unavailable_sources=[],
            can_create_manual=True,
        )

    isbn_check = parse_isbn_query(cleaned_q)
    if isbn_check.is_isbn_candidate and not isbn_check.valid:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail=isbn_check.error or "Codice ISBN non valido: controlla la cifra finale.",
        )

    isbn_13 = isbn_check.isbn_13 if isbn_check.valid else None
    multi: MultiProviderSearchResult = await search_three_providers(
        query=cleaned_q,
        isbn_13=isbn_13,
        page=page,
        page_size=page_size,
        lang=lang,
        use_persistent_db=use_persistent_db,
        cache_db=db,
        soft_budget_seconds=soft_budget_seconds,
        provider_timeout_seconds=provider_timeout_seconds,
    )

    provider_order = (
        ("google_books", "open_library", "apple_books")
        if isbn_13 or (lang and lang.lower() != "it")
        else ("apple_books", "google_books", "open_library")
    )
    external_ordered: List[BookSearchResult] = []
    active_providers: List[str] = []
    for pname in provider_order:
        items = multi.results_by_provider.get(pname, [])
        if multi.sources_status.get(pname) == "ok":
            active_providers.append(pname)
        external_ordered.extend(items)

    snap: LocalMatchSnapshot = await run_with_db_in_thread(
        lookup_local_catalog_sync,
        query=cleaned_q,
        isbn_13=isbn_13,
        external_items=external_ordered,
        db=db,
    )

    flat_results, groups_payload = apply_local_matches_and_build_groups(
        external_ordered, snap, limit=max(page_size, 30)
    )

    notice: Optional[str] = None
    if len(active_providers) == 0:
        notice = (
            "Le fonti esterne non sono raggiungibili al momento: sono mostrati i libri già "
            "presenti in Vita e puoi comunque inserire il libro manualmente."
        )
    elif multi.unavailable_sources:
        missing = ", ".join(multi.unavailable_sources)
        notice = f"Alcune fonti esterne non hanno risposto ({missing}): risultati parziali dalle altre fonti."

    provider_label = "+".join(active_providers) if active_providers else "vita_local_only"
    total_results = len(flat_results)

    return BookPaginatedSearch(
        page=page,
        results=flat_results,
        total_pages=1 if total_results > 0 else 0,
        total_results=total_results,
        provider=provider_label,
        groups=groups_payload,
        sources_status=multi.sources_status,
        unavailable_sources=multi.unavailable_sources,
        local_matches_count=len(snap.local_results),
        can_create_manual=True,
        normalized_isbn_13=isbn_13,
        notice=notice,
    )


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
