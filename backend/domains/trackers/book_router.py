"""
API router for the Book Tracker domain.
Prefix: /trackers/books
"""
from __future__ import annotations

from datetime import date
from typing import List, Optional

from fastapi import APIRouter, Depends, Query, status
from sqlalchemy.orm import Session

from backend.core.deps import get_current_app_user, get_db
from backend.domains.trackers import book_recommendations_service as recs_service
from backend.domains.trackers import book_repository as repo
from backend.domains.trackers import book_service as service
from backend.domains.trackers import book_stats_service as stats_service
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
from backend.domains.users.models import User

router = APIRouter(prefix="/trackers/books", tags=["Trackers - Books"])


# --- Catalogo Personale ---

@router.get("", response_model=List[BookResponse])
def get_my_books(
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_app_user),
):
    """Restituisce tutti i libri tracciati dall'utente (Mazzo di Carte in RAM)."""
    return service.list_user_books(db, current_user)


@router.post("", response_model=BookResponse, status_code=status.HTTP_201_CREATED)
async def add_book(
    payload: BookCreate,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_app_user),
):
    """Aggiunge un libro da ricerca esterna (con arricchimento singolo HD/IT al salvataggio) o già in catalogo."""
    return await service.add_book(db, current_user, payload)


@router.post("/manual", response_model=BookResponse, status_code=status.HTTP_201_CREATED)
def create_manual_book(
    payload: BookManualCreate,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_app_user),
):
    """Crea e traccia un libro manualmente."""
    return service.create_manual_book(db, current_user, payload)


# --- Ricerca Esterna ---

@router.get("/search", response_model=BookPaginatedSearch)
async def search_books(
    query: str = Query(..., min_length=1, description="Titolo, autore o ISBN-10/13"),
    page: int = Query(1, ge=1),
    lang: Optional[str] = Query("it"),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_app_user),
):
    """Ricerca ibrida: Apple Books IT primario (copertine HD IT) con supporto Google Books e Open Library (ISBN prima Google)."""
    return await service.search_books(db, query=query, page=page, lang=lang)


@router.get("/recommendations/preview", response_model=BookRecommendationsResponse)
async def get_preview_book_recommendations(
    title: str = Query(..., min_length=1, description="Titolo del libro in anteprima"),
    genres: Optional[str] = Query(None, description="Generi separati da virgola"),
    author: Optional[str] = Query(None),
    google_books_id: Optional[str] = Query(None),
    isbn_13: Optional[str] = Query(None),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_app_user),
):
    """Consigliati pre-aggiunta ordinati a cascata per combinazioni di generi (zero chiamate Big Book API)."""
    return await recs_service.get_preview_book_recommendations(
        db,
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
    """Arricchimento leggero pre-aggiunta (copertina HD, pagine, editore, ISBN, data uscita IT, generi IT)."""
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
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_app_user),
):
    """Arricchisce un libro consigliato con trama, autori, pagine, editore e copertina HD prima dell'aggiunta."""
    return await recs_service.resolve_book_preview(
        db,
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


# --- Citazioni ---

@router.get("/quotes", response_model=List[BookQuoteResponse])
def get_my_quotes(
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_app_user),
):
    return service.get_user_quotes(db, current_user)


@router.post("/{book_id}/quotes", response_model=BookQuoteResponse)
def add_quote(
    book_id: int,
    payload: BookQuoteCreate,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_app_user),
):
    return service.add_book_quote(db, current_user, book_id, payload)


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


# --- Sessioni di Lettura (Avanzamento Pagine / Percentuale) ---

@router.post("/{book_id}/progress", response_model=BookResponse)
def record_progress(
    book_id: int,
    payload: BookProgressUpdate,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_app_user),
):
    """Aggiorna pagina/% corrente e salva una sessione di lettura per calendario e statistiche."""
    return service.record_reading_progress(db, current_user, book_id, payload)


@router.delete("/sessions/{session_id}", response_model=BookResponse)
def delete_session(
    session_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_app_user),
):
    return service.delete_reading_session(db, current_user, session_id)


# --- Diario Letture & Recensioni ---

@router.post("/{book_id}/logs", response_model=BookResponse)
def add_book_log(
    book_id: int,
    payload: UserBookLogCreate,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_app_user),
):
    return service.add_book_log(db, current_user, book_id, payload)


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


# --- Recensioni Amici & Dettaglio Singolo ---

@router.get("/{book_id}/recommendations", response_model=BookRecommendationsResponse)
async def get_book_recommendations(
    book_id: int,
    refresh: bool = Query(False, description="Forza il ricalcolo ignorando la cache DB"),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_app_user),
):
    """Restituisce i libri consigliati (Big Book API con cache DB + fallback automatico Google Books)."""
    return await recs_service.get_book_recommendations(db, book_id, force_refresh=refresh)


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
