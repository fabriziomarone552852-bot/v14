"""
Servizio di ricerca unificata, ricerca locale istantanea e completamento fonti pending
per i Libri (v15.10.0 Blocco 2A / Parte 1).

Garanzie:
- Ricerca e anteprima NON scrivono mai righe nelle tabelle Libri.
- Nessuna sessione DB aperta durante le chiamate HTTP esterne.
- ISBN errato -> 422 chiaro con 0 chiamate esterne.
- Matching locale e raggruppamento solo visivo delegati a `book_search_matcher.py`;
  anteprima delegata (e re-esportata) da `book_preview_service.py`.
"""
from __future__ import annotations

from typing import List, Optional, Sequence

from fastapi import HTTPException, status
from sqlalchemy.orm import Session

from backend.core.concurrency import run_with_db_in_thread
from backend.domains.trackers.book_preview_service import preview_book_unified
from backend.domains.trackers.book_providers import (
    MultiProviderSearchResult,
    PROVIDER_OVERALL_TIMEOUT_SECONDS,
    PROVIDER_SOFT_BUDGET_SECONDS,
    VALID_SEARCH_PROVIDERS,
    search_selected_providers,
    search_three_providers,
)
from backend.domains.trackers.book_schemas import BookPaginatedSearch, BookSearchResult
from backend.domains.trackers.book_search_matcher import (
    LocalMatchSnapshot,
    apply_local_matches_and_build_groups,
    lookup_local_catalog_sync,
)
from backend.domains.trackers.book_text_utils import parse_isbn_query

__all__ = [
    "complete_pending_books_search",
    "preview_book_unified",
    "search_books_unified",
    "search_local_books_sync",
]


def search_local_books_sync(
    db: Session,
    *,
    query: str,
    page: int = 1,
    page_size: int = 20,
) -> BookPaginatedSearch:
    """Ricerca ISTANTANEA solo sul catalogo locale di Vita (`< 300ms`, zero chiamate esterne)."""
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
    pending_sources = [p for p, st in multi.sources_status.items() if st == "pending"]

    return BookPaginatedSearch(
        page=page,
        results=flat_results,
        total_pages=1 if total_results > 0 else 0,
        total_results=total_results,
        provider=provider_label,
        groups=groups_payload,
        sources_status=multi.sources_status,
        pending_sources=pending_sources,
        unavailable_sources=multi.unavailable_sources,
        local_matches_count=len(snap.local_results),
        can_create_manual=True,
        normalized_isbn_13=isbn_13,
        notice=notice,
    )


async def complete_pending_books_search(
    db: Optional[Session],
    *,
    query: str,
    sources: Sequence[str],
    page: int = 1,
    page_size: int = 20,
    lang: Optional[str] = "it",
    use_persistent_db: bool = True,
    provider_timeout_seconds: float = PROVIDER_OVERALL_TIMEOUT_SECONDS,
) -> BookPaginatedSearch:
    """
    Completamento in UNA sola richiesta delle fonti rimaste `pending` dopo `/search`.
    Non richiama mai fonti già arrivate; restituisce solo i nuovi risultati esterni annotati.
    """
    cleaned_q = query.strip()
    if not cleaned_q:
        return BookPaginatedSearch(
            page=page, results=[], total_pages=0, total_results=0, provider="none", can_create_manual=True
        )

    normalized_sources: List[str] = []
    invalid_sources: List[str] = []
    for raw in sources:
        s = raw.strip().lower()
        if not s:
            continue
        if s not in VALID_SEARCH_PROVIDERS:
            invalid_sources.append(s)
        elif s not in normalized_sources:
            normalized_sources.append(s)

    if invalid_sources or not normalized_sources:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail=(
                "Parametro `sources` non valido. Indicare una o più fonti tra: "
                + ", ".join(VALID_SEARCH_PROVIDERS)
            ),
        )

    isbn_check = parse_isbn_query(cleaned_q)
    if isbn_check.is_isbn_candidate and not isbn_check.valid:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail=isbn_check.error or "Codice ISBN non valido: controlla la cifra finale.",
        )

    isbn_13 = isbn_check.isbn_13 if isbn_check.valid else None
    multi: MultiProviderSearchResult = await search_selected_providers(
        providers=normalized_sources,
        query=cleaned_q,
        isbn_13=isbn_13,
        page=page,
        page_size=page_size,
        lang=lang,
        use_persistent_db=use_persistent_db,
        cache_db=db,
        soft_budget_seconds=None,
        provider_timeout_seconds=provider_timeout_seconds,
        allow_background_warmup=False,
    )

    external_ordered: List[BookSearchResult] = []
    active_providers: List[str] = []
    for pname in normalized_sources:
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
    snap_annotations_only = LocalMatchSnapshot(
        local_results=[],
        by_isbn13=snap.by_isbn13,
        by_google_id=snap.by_google_id,
        by_apple_id=snap.by_apple_id,
        by_ol_edition=snap.by_ol_edition,
        by_ol_work=snap.by_ol_work,
        works_by_group_key=snap.works_by_group_key,
        candidates_by_group_key=snap.candidates_by_group_key,
    )
    flat_results, groups_payload = apply_local_matches_and_build_groups(
        external_ordered, snap_annotations_only, limit=max(page_size, 30)
    )
    ext_only_flat = [r for r in flat_results if r.source != "vita_catalog"]
    for g in groups_payload:
        g_items = g.get("items")
        if isinstance(g_items, list):
            g["items"] = [it for it in g_items if isinstance(it, dict) and it.get("source") != "vita_catalog"]
    groups_payload = [g for g in groups_payload if g.get("items")]

    notice: Optional[str] = None
    if multi.unavailable_sources:
        missing = ", ".join(multi.unavailable_sources)
        notice = f"Alcune fonti non hanno completato in tempo ({missing})."

    return BookPaginatedSearch(
        page=page,
        results=ext_only_flat,
        total_pages=1 if ext_only_flat else 0,
        total_results=len(ext_only_flat),
        provider="+".join(active_providers) if active_providers else "none",
        groups=groups_payload,
        sources_status=multi.sources_status,
        pending_sources=[],
        unavailable_sources=multi.unavailable_sources,
        local_matches_count=0,
        can_create_manual=True,
        normalized_isbn_13=isbn_13,
        notice=notice,
    )
