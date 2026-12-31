"""
API router definitivo per il dominio Libri `Opera + Edizioni` (`v15.10.0` Blocco 4A).
Prefix: /trackers/books

Regola d'ordine rotte: TUTTE le rotte con segmento statico (`/summary`, `/manual`, `/search/local`,
`/search`, `/search/complete`, `/preview`, `/stats`, `/full-stats`, `/quotes`) sono dichiarate
PRIMA di qualsiasi rotta parametrica `/{work_id}`.

Nessuna rotta scrive più nel vecchio schema `book_catalog`: le vecchie rotte di scrittura sono
state rimosse e saranno riattivate sul nuovo schema nei Blocchi 4B (progressi/letture/stato) e
4C (citazioni/possesso/saghe/friends-reviews); `/stats` e `/full-stats` restano in sola lettura
fino alla riscrittura SQL `Europe/Rome` del Blocco 5.
"""
from __future__ import annotations

from datetime import date
from typing import List, Optional

from fastapi import APIRouter, Depends, Query, Response, status
from sqlalchemy.orm import Session

from backend.core.concurrency import run_with_db_in_thread
from backend.core.deps import get_current_app_user, get_db
from backend.domains.trackers import book_author_service as author_service
from backend.domains.trackers import book_detail_service as detail_service
from backend.domains.trackers import book_edition_create_service as edition_create_service
from backend.domains.trackers import book_enrichment_service as enrichment_service
from backend.domains.trackers import book_google_overview_service as google_overview_service
from backend.domains.trackers import book_ingest_service as ingest_service
from backend.domains.trackers import book_recs_service as work_recs_service
from backend.domains.trackers import book_saga_suggestion_service as saga_suggestion_service
from backend.domains.trackers import book_search_service as search_service
from backend.domains.trackers import book_stats_service as stats_service
from backend.domains.trackers import book_summary_service as summary_service
from backend.domains.trackers.book_progress_router import (
    progress_static_router,
    progress_work_router,
)
from backend.domains.trackers.book_social_router import (
    social_static_router,
    social_work_router,
)
from backend.domains.trackers.book_read_schemas import (
    BookEditionDetailItem,
    BookGoogleOverviewResponse,
    BookSessionsPageResponse,
    BookSummaryItem,
    BookWorkDetailResponse,
)
from backend.domains.trackers.book_recs_provider_base import BookWorkRecommendationsResponse
from backend.domains.trackers.book_schemas import BookPaginatedSearch
from backend.domains.trackers.book_stats_schemas import (
    BookDashboardStatsResponse,
    BookFullStatsResponse,
    BookReadingCalendarMonthResponse,
    BookYearlyGoalResponse,
    BookYearlyGoalUpdateRequest,
)
from backend.domains.trackers.book_work_schemas import (
    BookPreviewResponse,
    BookWorkAddRequest,
    BookWorkEditionCreateRequest,
    BookWorkIngestResponse,
    BookWorkManualCreateRequest,
)
from backend.domains.users.models import User

router = APIRouter(prefix="/trackers/books", tags=["Trackers - Books"])


# ============================================================================
# 1. ROTTE STATICHE (dichiarate SEMPRE prima di `/{work_id}`)
# ============================================================================

@router.get("/summary", response_model=List[BookSummaryItem])
def get_my_books_summary(
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_app_user),
):
    """Riepilogo leggero 1:1 della libreria utente (4 query SQL fisse O(1), zero testi lunghi/sessioni)."""
    return summary_service.list_user_books_summary_sync(db, user_id=current_user.id)


@router.post("", response_model=BookWorkIngestResponse, status_code=status.HTTP_201_CREATED)
async def add_book_work(
    payload: BookWorkAddRequest,
    current_user: User = Depends(get_current_app_user),
):
    """Aggiunge/collega un libro nel modello Opera + Edizioni con anti-doppioni e lock concorrenti."""
    return await ingest_service.add_book_work(None, current_user, payload)


@router.post("/manual", response_model=BookWorkIngestResponse, status_code=status.HTTP_201_CREATED)
async def create_manual_book_work(
    payload: BookWorkManualCreateRequest,
    current_user: User = Depends(get_current_app_user),
):
    """Inserimento manuale nel modello Opera + Edizioni (libro non trovato nelle fonti esterne)."""
    return await ingest_service.create_manual_book_work(None, current_user, payload)


@router.get("/search/local", response_model=BookPaginatedSearch)
def search_local_books(
    query: str = Query(..., min_length=1, description="Titolo, autore o ISBN-10/13"),
    page: int = Query(1, ge=1),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_app_user),
):
    """Ricerca immediata (< 300ms) solo nel catalogo locale Vita (zero attesa fonti esterne)."""
    return search_service.search_local_books_sync(db, query=query, page=page)


@router.get("/search", response_model=BookPaginatedSearch)
async def search_books(
    query: str = Query(..., min_length=1, description="Titolo, autore o ISBN-10/13"),
    page: int = Query(1, ge=1),
    lang: Optional[str] = Query("it"),
    current_user: User = Depends(get_current_app_user),
):
    """Ricerca unificata su Apple Books IT, Google Books e Open Library + catalogo locale Vita."""
    return await search_service.search_books_unified(None, query=query, page=page, lang=lang)


@router.get("/search/complete", response_model=BookPaginatedSearch)
async def complete_search_books(
    query: str = Query(..., min_length=1, description="Titolo, autore o ISBN-10/13"),
    sources: str = Query(..., min_length=1, description="Fonti pending separate da virgola"),
    page: int = Query(1, ge=1),
    lang: Optional[str] = Query("it"),
    current_user: User = Depends(get_current_app_user),
):
    """Completa in UNA sola richiesta le fonti rimaste `pending` dopo `/search` fino al timeout normale."""
    requested_sources = [s.strip() for s in sources.split(",") if s.strip()]
    return await search_service.complete_pending_books_search(
        None, query=query, sources=requested_sources, page=page, lang=lang
    )


@router.get("/preview", response_model=BookPreviewResponse)
async def preview_book(
    title: str = Query(..., min_length=1),
    source: str = Query("apple_books"),
    author: Optional[str] = Query(None),
    isbn_13: Optional[str] = Query(None),
    isbn_10: Optional[str] = Query(None),
    google_books_id: Optional[str] = Query(None),
    apple_track_id: Optional[str] = Query(None),
    openlibrary_work_id: Optional[str] = Query(None),
    openlibrary_edition_key: Optional[str] = Query(None),
    openlibrary_cover_id: Optional[int] = Query(None),
    cover_url: Optional[str] = Query(None),
    overview: Optional[str] = Query(None),
    source_url: Optional[str] = Query(None),
    publisher: Optional[str] = Query(None),
    published_date: Optional[str] = Query(None),
    published_year: Optional[int] = Query(None),
    page_count: Optional[int] = Query(None),
    language: Optional[str] = Query(None),
    genres: Optional[str] = Query(None),
    book_format: str = Query("paper", alias="format"),
    current_user: User = Depends(get_current_app_user),
):
    """Anteprima in sola lettura di un libro (zero scritture DB, ordine copertine Rev. 3)."""
    authors = [a.strip() for a in author.split(",")] if author else []
    return await search_service.preview_book_unified(
        None,
        title=title,
        source=source,
        authors=authors,
        isbn_13=isbn_13,
        isbn_10=isbn_10,
        google_books_id=google_books_id,
        apple_track_id=apple_track_id,
        openlibrary_work_id=openlibrary_work_id,
        openlibrary_edition_key=openlibrary_edition_key,
        openlibrary_cover_id=openlibrary_cover_id,
        cover_url=cover_url,
        overview=overview,
        source_url=source_url,
        publisher=publisher,
        published_date=published_date,
        published_year=published_year,
        page_count=page_count,
        language=language,
        genres=genres,
        book_format=book_format,
    )


# --- Statistiche SQL O(1), Calendario Mensile e Obiettivi (Blocco 5) ---

@router.get("/stats", response_model=BookDashboardStatsResponse)
def get_stats(
    year: Optional[int] = Query(None, ge=1900, le=2200),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_app_user),
):
    """Contatori sintetici `O(1)` in `Europe/Rome` con streak e stato obiettivo annuale."""
    return stats_service.get_book_dashboard_stats_sync(db, user_id=current_user.id, year=year)


@router.get("/full-stats", response_model=BookFullStatsResponse)
def get_full_stats(
    start_date: Optional[date] = None,
    end_date: Optional[date] = None,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_app_user),
):
    """Statistiche complete `O(1)` in `Europe/Rome` con filtro periodo, media giornaliera e distribuzioni."""
    return stats_service.get_book_full_stats_sync(
        db, user_id=current_user.id, start_date=start_date, end_date=end_date
    )


@router.get("/reading-calendar", response_model=BookReadingCalendarMonthResponse)
def get_reading_calendar(
    year: Optional[int] = Query(None, ge=1900, le=2200),
    month: Optional[int] = Query(None, ge=1, le=12),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_app_user),
):
    """Calendario mensile di lettura (sessioni, minuti audio, libri completati — max 2 query SQL)."""
    return stats_service.get_book_reading_calendar_sync(
        db, user_id=current_user.id, year=year, month=month
    )


@router.get("/goal", response_model=BookYearlyGoalResponse)
def get_book_yearly_goal(
    year: Optional[int] = Query(None, ge=1900, le=2200),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_app_user),
):
    """Obiettivo annuale Libri (`books`, `pages` o `both`) per l'anno indicato."""
    return stats_service.get_book_yearly_goal_sync(db, user_id=current_user.id, year=year)


@router.put("/goal", response_model=BookYearlyGoalResponse)
def update_book_yearly_goal(
    payload: BookYearlyGoalUpdateRequest,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_app_user),
):
    """Imposta o aggiorna l'obiettivo annuale Libri senza cancellare l'altra modalità."""
    return stats_service.update_book_yearly_goal_sync(db, user_id=current_user.id, payload=payload)


@router.get("/authors/detail", response_model=author_service.BookAuthorDetailResponse)
async def get_book_author_detail_route(
    name: str = Query(..., min_length=1, max_length=200),
    work_id: Optional[int] = Query(None, ge=1),
    current_user: User = Depends(get_current_app_user),
):
    """Scheda Autore Libri (disambiguazione omonimi da work_id, cache 14gg, privacy catalogo comune)."""
    return await author_service.get_book_author_detail(
        None,
        user_id=current_user.id,
        name=name,
        work_id=work_id,
    )


# Rotte statiche Blocco 4B (`/logs/...`, `/sessions/...`) e Blocco 4C-1 (`/quotes...`, `/sagas...`) — PRIMA di `/{work_id}`
router.include_router(progress_static_router)
router.include_router(social_static_router)


# ============================================================================
# 2. ROTTE PARAMETRICHE `/{work_id}` (sempre in coda)
# ============================================================================

@router.get("/{work_id}/google-overview", response_model=BookGoogleOverviewResponse)
async def get_book_google_overview(
    work_id: int,
    response: Response,
    current_user: User = Depends(get_current_app_user),
):
    """Trama Google Books on-demand (MAI salvata nel DB; rispetta `Cache-Control`/`Expires` o `no-store`)."""
    payload, cc_header = await google_overview_service.fetch_google_book_overview_live(
        None, work_id=work_id
    )
    response.headers["Cache-Control"] = cc_header
    return payload


@router.get("/{work_id}/sessions", response_model=BookSessionsPageResponse)
def get_book_sessions_page(
    work_id: int,
    cursor: Optional[str] = Query(None),
    limit: int = Query(30, ge=1, le=50),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_app_user),
):
    """Sessioni di lettura paginazione a cursore keyset (`30` per volta, `cursor_reset: true` se alterato)."""
    return detail_service.get_book_sessions_page_sync(
        db, user_id=current_user.id, work_id=work_id, cursor=cursor, limit=limit
    )


@router.get("/{work_id}/saga-suggestion", response_model=saga_suggestion_service.BookSagaSuggestionResponse)
async def get_book_saga_suggestion_route(
    work_id: int,
    current_user: User = Depends(get_current_app_user),
):
    """Proposta automatica saga da Wikidata (chiamata SOLO aprendo 'Personalizza edizione e saga')."""
    return await saga_suggestion_service.get_book_saga_suggestion(None, work_id=work_id)


@router.get("/{work_id}/recommendations", response_model=BookWorkRecommendationsResponse)
async def get_work_recommendations(
    work_id: int,
    limit: int = Query(6, ge=1, le=30),
    include_external: bool = Query(True),
    current_user: User = Depends(get_current_app_user),
):
    """Motore di Vita predefinito (varietà saga/autore/generi in comune, zero chiamate Big Book)."""
    return await work_recs_service.get_work_recommendations_default(
        None,
        user_id=current_user.id,
        work_id=work_id,
        limit=limit,
        include_external=include_external,
    )


@router.post("/{work_id}/similar-live", response_model=BookWorkRecommendationsResponse)
async def get_work_similar_live(
    work_id: int,
    response: Response,
    limit: int = Query(6, ge=1, le=20),
    current_user: User = Depends(get_current_app_user),
):
    """Big Book API on-demand (`Cache-Control: no-store`, quota 45/giorno UTC, fallback Vita)."""
    response.headers["Cache-Control"] = "no-store"
    return await work_recs_service.get_work_similar_live_bigbook(
        None,
        user_id=current_user.id,
        work_id=work_id,
        limit=limit,
    )


@router.post("/{work_id}/editions", response_model=BookEditionDetailItem, status_code=status.HTTP_201_CREATED)
def add_edition_to_book_work(
    work_id: int,
    payload: BookWorkEditionCreateRequest,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_app_user),
):
    """Aggiunge una nuova edizione a un'Opera esistente senza alterare lo stato o il progresso di lettura."""
    return edition_create_service.create_edition_for_work_sync(
        db, user_id=current_user.id, work_id=work_id, payload=payload
    )


@router.get("/{work_id}", response_model=BookWorkDetailResponse)
def get_book_work_detail(
    work_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_app_user),
):
    """Scheda completa di un'Opera (funziona anche se non in libreria, risolve redirect unioni, 404 se inesistente)."""
    detail = detail_service.get_book_work_detail_sync(
        db, user_id=current_user.id, work_id=work_id
    )
    if detail.in_user_library and detail.editions and not all(e.source == "manual" for e in detail.editions):
        cached_ram = enrichment_service.get_cached_enrichment_sources_ram(detail.work_id)
        ed_years = {e.published_year for e in detail.editions if e.published_year is not None}
        has_gaps = (
            detail.first_published_year is None
            or detail.first_published_year in ed_years
            or not detail.original_title
            or not detail.overview
            or not detail.genres
            or any(
                e.source != "manual" and (not e.publisher or not e.isbn_13 or (e.format != "audiobook" and e.page_count is None))
                for e in detail.editions
            )
        )
        if cached_ram is None and has_gaps:
            detail.enrichment_pending = enrichment_service.schedule_book_work_enrichment(detail.work_id)
    return detail


# Rotte parametriche Blocco 4B e Blocco 4C-1 (`/{work_id}/ownership`, `/{work_id}/quotes`)
router.include_router(progress_work_router)
router.include_router(social_work_router)
