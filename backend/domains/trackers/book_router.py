"""
API router for the Book Tracker domain.
Prefix: /trackers/books

Regola d'ordine rotte: TUTTE le rotte con segmento statico (`/search`, `/preview`, `/works`,
`/works/manual`, `/manual`, `/recommendations/preview`, `/enrich-preview`, `/resolve-preview`,
`/stats`, `/full-stats`, `/quotes`, `/quotes/{quote_id}`, `/sessions/{session_id}`, `/logs/{log_id}`)
sono dichiarate PRIMA di qualsiasi rotta parametrica `/{book_id}`.
"""
from __future__ import annotations

from datetime import date
from typing import List, Optional

from fastapi import APIRouter, Depends, Query, Response, status
from sqlalchemy.orm import Session

from backend.core.deps import get_current_app_user, get_db
from backend.domains.trackers import book_ingest_service as ingest_service
from backend.domains.trackers import book_recommendations_service as recs_service
from backend.domains.trackers import book_recs_service as work_recs_service
from backend.domains.trackers import book_repository as repo
from backend.domains.trackers import book_search_service as search_service
from backend.domains.trackers import book_service as service
from backend.domains.trackers import book_stats_service as stats_service
from backend.domains.trackers.book_recs_provider_base import BookWorkRecommendationsResponse
from backend.domains.trackers.book_schemas import (
    BookCreate,
    BookDashboardStats,
    BookFullStats,
    BookManualCreate,
    BookPaginatedSearch,
    BookPreviewEnrichmentResponse,
    BookProgressUpdate,
    BookQuoteCreate,
    BookQuoteResponse,
    BookQuoteUpdate,
    BookRecommendationsResponse,
    BookResponse,
    BookSearchResult,
    BookUpdate,
    FriendBookLogResponse,
    UserBookLogCreate,
    UserBookLogUpdate,
)
from backend.domains.trackers.book_work_schemas import (
    BookPreviewResponse,
    BookWorkAddRequest,
    BookWorkIngestResponse,
    BookWorkManualCreateRequest,
)
from backend.domains.users.models import User

router = APIRouter(prefix="/trackers/books", tags=["Trackers - Books"])


# ============================================================================
# 1. ROTTE BASE E STATICA v15.10.0 (dichiarate SEMPRE prima di `/{book_id}`)
# ============================================================================

@router.get("", response_model=List[BookResponse])
def get_my_books(
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_app_user),
):
    """Restituisce tutti i libri tracciati dall'utente (legacy, sostituito nel Blocco 4A)."""
    return service.list_user_books(db, current_user)


@router.post("", response_model=BookResponse, status_code=status.HTTP_201_CREATED)
async def add_book(
    payload: BookCreate,
    current_user: User = Depends(get_current_app_user),
):
    """Aggiunge un libro nel catalogo legacy (mantenuto fino al Blocco 4A)."""
    return await service.add_book(None, current_user, payload)


@router.post("/manual", response_model=BookResponse, status_code=status.HTTP_201_CREATED)
def create_manual_book(
    payload: BookManualCreate,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_app_user),
):
    """Crea e traccia un libro manualmente (legacy, mantenuto fino al Blocco 4A)."""
    return service.create_manual_book(db, current_user, payload)


# --- Ricerca Multi-Fonte, Ricerca Locale Istantanea, Anteprima & Aggiunta Opera + Edizioni ---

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
    """
    Ricerca unificata su Apple Books IT, Google Books e Open Library + catalogo locale Vita.
    Zero scritture sulle tabelle Libri, nessuna sessione DB aperta durante le chiamate HTTP.
    """
    return await search_service.search_books_unified(None, query=query, page=page, lang=lang)


@router.get("/search/complete", response_model=BookPaginatedSearch)
async def complete_search_books(
    query: str = Query(..., min_length=1, description="Titolo, autore o ISBN-10/13"),
    sources: str = Query(..., min_length=1, description="Fonti pending separate da virgola (es. open_library,google_books)"),
    page: int = Query(1, ge=1),
    lang: Optional[str] = Query("it"),
    current_user: User = Depends(get_current_app_user),
):
    """
    Completa in UNA sola richiesta le fonti rimaste `pending` dopo `/search` fino al timeout normale.
    Non richiama mai fonti già arrivate; zero scritture su tabelle Libri, zero DB aperto durante HTTP.
    """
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


@router.post("/works", response_model=BookWorkIngestResponse, status_code=status.HTTP_201_CREATED)
async def add_book_work(
    payload: BookWorkAddRequest,
    current_user: User = Depends(get_current_app_user),
):
    """Aggiunge/collega un libro nel modello Opera + Edizioni con anti-doppioni e lock concorrenti."""
    return await ingest_service.add_book_work(None, current_user, payload)


@router.post("/works/manual", response_model=BookWorkIngestResponse, status_code=status.HTTP_201_CREATED)
async def create_manual_book_work(
    payload: BookWorkManualCreateRequest,
    current_user: User = Depends(get_current_app_user),
):
    """Inserimento manuale nel modello Opera + Edizioni (libro non trovato nelle fonti esterne)."""
    return await ingest_service.create_manual_book_work(None, current_user, payload)


@router.get("/works/{work_id}/recommendations", response_model=BookWorkRecommendationsResponse)
async def get_work_recommendations(
    work_id: int,
    limit: int = Query(12, ge=1, le=30),
    include_external: bool = Query(True),
    current_user: User = Depends(get_current_app_user),
):
    """
    Motore di Vita predefinito (saga -> stesso autore -> generi simili).
    ZERO chiamate Big Book API, ZERO scritture nelle tabelle Libri, nessun DB aperto durante HTTP.
    """
    return await work_recs_service.get_work_recommendations_default(
        None,
        user_id=current_user.id,
        work_id=work_id,
        limit=limit,
        include_external=include_external,
    )


@router.post("/works/{work_id}/similar-live", response_model=BookWorkRecommendationsResponse)
async def get_work_similar_live(
    work_id: int,
    response: Response,
    limit: int = Query(12, ge=1, le=20),
    current_user: User = Depends(get_current_app_user),
):
    """
    Big Book API on-demand (SOLO su azione esplicita "Altri libri simili").
    Risposta SEMPRE `Cache-Control: no-store`, zero salvataggio risultati, quota 45/giorno UTC,
    fallback automatico al Motore di Vita.
    """
    response.headers["Cache-Control"] = "no-store"
    return await work_recs_service.get_work_similar_live_bigbook(
        None,
        user_id=current_user.id,
        work_id=work_id,
        limit=limit,
    )


@router.get("/recommendations/preview", response_model=BookRecommendationsResponse)
async def get_preview_book_recommendations(
    title: str = Query(..., min_length=1, description="Titolo del libro in anteprima"),
    genres: Optional[str] = Query(None, description="Generi separati da virgola"),
    author: Optional[str] = Query(None),
    google_books_id: Optional[str] = Query(None),
    isbn_13: Optional[str] = Query(None),
    current_user: User = Depends(get_current_app_user),
):
    """Consigliati pre-aggiunta ordinati a cascata per combinazioni di generi (zero chiamate Big Book API)."""
    return await recs_service.get_preview_book_recommendations(
        None,
        title=title,
        genres=genres,
        author=author,
        google_books_id=google_books_id,
        isbn_13=isbn_13,
    )


@router.get("/enrich-preview", response_model=BookPreviewEnrichmentResponse)
async def enrich_book_preview(
    title: str = Query(..., min_length=1),
    author: Optional[str] = Query(None),
    isbn_13: Optional[str] = Query(None),
    isbn_10: Optional[str] = Query(None),
    cover_url: Optional[str] = Query(None),
    published_date: Optional[str] = Query(None),
    publisher: Optional[str] = Query(None),
    page_count: Optional[int] = Query(None),
    genres: Optional[str] = Query(None),
    current_user: User = Depends(get_current_app_user),
):
    """Arricchimento leggero pre-aggiunta (sola lettura)."""
    return await recs_service.enrich_book_preview(
        title=title,
        author=author,
        isbn_13=isbn_13,
        isbn_10=isbn_10,
        cover_url=cover_url,
        published_date=published_date,
        publisher=publisher,
        page_count=page_count,
        genres=genres,
    )


@router.get("/resolve-preview", response_model=Optional[BookSearchResult])
async def resolve_book_preview(
    title: str = Query(..., min_length=1, description="Titolo del libro consigliato"),
    author: Optional[str] = Query(None),
    isbn_13: Optional[str] = Query(None),
    google_books_id: Optional[str] = Query(None),
    current_user: User = Depends(get_current_app_user),
):
    """Risolve i metadati di un libro consigliato prima dell'aggiunta (sola lettura)."""
    return await recs_service.resolve_book_preview(
        None,
        title=title,
        author=author,
        isbn_13=isbn_13,
        google_books_id=google_books_id,
    )


# --- Statistiche ---

@router.get("/stats", response_model=BookDashboardStats)
def get_stats(
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_app_user),
):
    """Statistiche sintetiche per header e dashboard."""
    return stats_service.get_book_dashboard_stats(db, current_user)


@router.get("/full-stats", response_model=BookFullStats)
def get_full_stats(
    start_date: Optional[date] = None,
    end_date: Optional[date] = None,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_app_user),
):
    """Statistiche complete libri filtrate per periodo."""
    return stats_service.get_book_full_stats(
        db, current_user, start_date=start_date, end_date=end_date
    )


# --- Citazioni, Sessioni & Log (rotte a prefisso statico PRIMA di `/{book_id}`) ---

@router.get("/quotes", response_model=List[BookQuoteResponse])
def get_my_quotes(
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_app_user),
):
    return service.get_user_quotes(db, current_user)


@router.patch("/quotes/{quote_id}", response_model=BookQuoteResponse)
@router.put("/quotes/{quote_id}", response_model=BookQuoteResponse)
def update_quote(
    quote_id: int,
    payload: BookQuoteUpdate,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_app_user),
):
    return service.update_book_quote(db, current_user, quote_id, payload)


@router.delete("/quotes/{quote_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_quote(
    quote_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_app_user),
):
    service.delete_book_quote(db, current_user, quote_id)


@router.delete("/sessions/{session_id}", response_model=BookResponse)
def delete_session(
    session_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_app_user),
):
    return service.delete_reading_session(db, current_user, session_id)


@router.patch("/logs/{log_id}", response_model=BookResponse)
def update_book_log(
    log_id: int,
    payload: UserBookLogUpdate,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_app_user),
):
    return service.update_book_log(db, current_user, log_id, payload)


@router.delete("/logs/{log_id}", response_model=BookResponse)
def delete_book_log(
    log_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_app_user),
):
    return service.delete_book_log(db, current_user, log_id)


# ============================================================================
# 2. ROTTE PARAMETRICHE `/{book_id}` (sempre in coda)
# ============================================================================

@router.post("/{book_id}/quotes", response_model=BookQuoteResponse)
def add_quote(
    book_id: int,
    payload: BookQuoteCreate,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_app_user),
):
    return service.add_book_quote(db, current_user, book_id, payload)


@router.post("/{book_id}/progress", response_model=BookResponse)
def record_progress(
    book_id: int,
    payload: BookProgressUpdate,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_app_user),
):
    """Aggiorna pagina/% corrente e salva una sessione di lettura per calendario e statistiche."""
    return service.record_reading_progress(db, current_user, book_id, payload)


@router.post("/{book_id}/logs", response_model=BookResponse)
def add_book_log(
    book_id: int,
    payload: UserBookLogCreate,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_app_user),
):
    return service.add_book_log(db, current_user, book_id, payload)


@router.post("/{book_id}/read-complete", response_model=BookResponse)
def mark_book_read(
    book_id: int,
    is_historic: bool = Query(False, description="Se true registra la lettura nello storico senza data"),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_app_user),
):
    """Azione rapida per segnare il libro come letto (o nello storico)."""
    return service.add_book_log(
        db,
        current_user,
        book_id,
        UserBookLogCreate(review_visibility="friends_only", is_historic=is_historic),
    )


@router.get("/{book_id}/recommendations", response_model=BookRecommendationsResponse)
async def get_book_recommendations(
    book_id: int,
    refresh: bool = Query(False, description="Forza il ricalcolo ignorando la cache DB"),
    current_user: User = Depends(get_current_app_user),
):
    """Restituisce i libri consigliati (mantenuto fino al Blocco 3)."""
    return await recs_service.get_book_recommendations(None, book_id, force_refresh=refresh)


@router.get("/{book_id}/friends-reviews", response_model=List[FriendBookLogResponse])
def get_friends_reviews(
    book_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_app_user),
):
    return repo.get_friends_book_logs(db, current_user.id, book_id)


@router.get("/{book_id}", response_model=BookResponse)
def get_book_detail(
    book_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_app_user),
):
    return service.get_book_detail(db, current_user, book_id)


@router.patch("/{book_id}", response_model=BookResponse)
def update_book(
    book_id: int,
    payload: BookUpdate,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_app_user),
):
    return service.update_book(db, current_user, book_id, payload)


@router.delete("/{book_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_book(
    book_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_app_user),
):
    service.delete_book(db, current_user, book_id)
