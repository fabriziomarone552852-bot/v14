"""
Sotto-router per il Blocco 4C-1 ("Ce l'ho", Saghe N:M, Citazioni a cursore e Citazione del giorno).

Separato in due `APIRouter` senza prefisso:
- `social_static_router`: rotte con primo segmento statico (`/quotes`, `/quotes/daily`, `/quotes/{quote_id}`,
  `/sagas-summary`, `/sagas`, `/sagas/{saga_id}...`), montate in `book_router.py` PRIMA di `/{work_id}`.
- `social_work_router`: rotte parametriche `/{work_id}/ownership...` e `/{work_id}/quotes`.
"""
from __future__ import annotations

from typing import List, Optional

from fastapi import APIRouter, Depends, Query, status
from sqlalchemy.orm import Session

from backend.core.deps import get_current_app_user, get_db, require_superuser
from backend.domains.trackers import book_ownership_service as ownership_service
from backend.domains.trackers import book_quotes_service as quotes_service
from backend.domains.trackers import book_saga_full_service as saga_full_service
from backend.domains.trackers import book_saga_service as saga_service
from backend.domains.trackers.book_saga_full_schemas import BookSagaFullResponse
from backend.domains.trackers.book_social_schemas import (
    BookDailyQuoteResponse,
    BookOwnershipMutationResponse,
    BookOwnershipUpsertRequest,
    BookQuoteCreateRequest,
    BookQuoteMutationResponse,
    BookQuotesCursorPageResponse,
    BookQuoteUpdateRequest,
    BookSagaCreateRequest,
    BookSagaDeletePreviewResponse,
    BookSagaLinkWorkRequest,
    BookSagaMutationResponse,
    BookSagaSummaryItem,
    BookSagaUpdateRequest,
)
from backend.domains.users.models import User

social_static_router = APIRouter()
social_work_router = APIRouter()


# ============================================================================
# ROTTE STATICHE (`/quotes...`, `/sagas...`) — montate PRIMA di `/{work_id}`
# ============================================================================

@social_static_router.get("/quotes", response_model=BookQuotesCursorPageResponse)
def list_my_book_quotes(
    cursor: Optional[str] = Query(None),
    limit: int = Query(30, ge=1, le=50),
    work_id: Optional[int] = Query(None, ge=1),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_app_user),
):
    """Elenco citazioni personali a cursore keyset (`0 OFFSET`, sostituisce la vecchia rotta provvisoria)."""
    return quotes_service.list_book_quotes_cursor_sync(
        db, user_id=current_user.id, cursor=cursor, limit=limit, work_id=work_id
    )


@social_static_router.get("/quotes/daily", response_model=BookDailyQuoteResponse)
def get_my_daily_book_quote(
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_app_user),
):
    """Risposta leggera `O(1)` per il widget 'Citazione del giorno' (solo citazioni dell'utente collegato)."""
    return quotes_service.get_daily_book_quote_sync(db, user_id=current_user.id)


@social_static_router.patch("/quotes/{quote_id}", response_model=BookQuoteMutationResponse)
def update_book_quote(
    quote_id: int,
    payload: BookQuoteUpdateRequest,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_app_user),
):
    """Modifica una propria citazione esistente."""
    return quotes_service.update_book_quote_sync(
        db, user_id=current_user.id, quote_id=quote_id, payload=payload
    )


@social_static_router.delete("/quotes/{quote_id}", response_model=BookQuoteMutationResponse)
def delete_book_quote(
    quote_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_app_user),
):
    """Elimina una propria citazione."""
    return quotes_service.delete_book_quote_sync(db, user_id=current_user.id, quote_id=quote_id)


@social_static_router.get("/sagas-summary", response_model=List[BookSagaSummaryItem])
def get_my_sagas_summary(
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_app_user),
):
    """Tutte le saghe della libreria dell'utente con stato lettura, possesso, prossimo volume e volumi mancanti."""
    return saga_service.get_user_sagas_summary_sync(db, user_id=current_user.id)


@social_static_router.post("/sagas", response_model=BookSagaMutationResponse, status_code=status.HTTP_201_CREATED)
def create_book_saga(
    payload: BookSagaCreateRequest,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_app_user),
):
    """Crea una saga (tutti gli utenti; stesso nome normalizzato -> propone l'esistente)."""
    return saga_service.create_book_saga_sync(db, user_id=current_user.id, payload=payload)


@social_static_router.get("/sagas/full", response_model=BookSagaFullResponse)
async def get_book_full_sagas(
    work_id: Optional[int] = Query(None, ge=1),
    title: Optional[str] = Query(None, max_length=240),
    author: Optional[str] = Query(None, max_length=160),
    original_title: Optional[str] = Query(None, max_length=240),
    current_user: User = Depends(get_current_app_user),
):
    """Saga completa di un libro (tutti i volumi conosciuti anche in anteprima, senza scrivere in DB)."""
    return await saga_full_service.get_full_sagas_for_book(
        user_id=current_user.id,
        work_id=work_id,
        title=title,
        author=author,
        original_title=original_title,
    )


@social_static_router.get("/sagas/{saga_id}/delete-preview", response_model=BookSagaDeletePreviewResponse)
def preview_delete_book_saga(
    saga_id: int,
    db: Session = Depends(get_db),
    admin_user: User = Depends(require_superuser),
):
    """Anteprima eliminazione saga con numero di libri collegati (solo Admin)."""
    return saga_service.preview_delete_book_saga_admin_sync(db, saga_id=saga_id)


@social_static_router.get("/sagas/{saga_id}", response_model=BookSagaSummaryItem)
def get_book_saga_detail(
    saga_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_app_user),
):
    """Dettaglio di una singola saga personalizzato sullo stato dell'utente collegato."""
    return saga_service.get_single_saga_summary_sync(db, user_id=current_user.id, saga_id=saga_id)


@social_static_router.post("/sagas/{saga_id}/works", response_model=BookSagaMutationResponse, status_code=status.HTTP_201_CREATED)
def link_work_to_book_saga(
    saga_id: int,
    payload: BookSagaLinkWorkRequest,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_app_user),
):
    """Collega un libro a una saga (tutti gli utenti; modifica posizione esistente solo Admin)."""
    return saga_service.link_work_to_saga_sync(
        db,
        user_id=current_user.id,
        is_admin=bool(current_user.is_superuser),
        saga_id=saga_id,
        payload=payload,
    )


@social_static_router.patch("/sagas/{saga_id}", response_model=BookSagaMutationResponse)
def update_book_saga(
    saga_id: int,
    payload: BookSagaUpdateRequest,
    db: Session = Depends(get_db),
    admin_user: User = Depends(require_superuser),
):
    """Modifica nome, descrizione o totale volumi previsti di una saga (solo Admin)."""
    return saga_service.update_book_saga_admin_sync(
        db, admin_user_id=admin_user.id, saga_id=saga_id, payload=payload
    )


@social_static_router.delete("/sagas/{saga_id}/works/{work_id}", response_model=BookSagaMutationResponse)
def unlink_work_from_book_saga(
    saga_id: int,
    work_id: int,
    db: Session = Depends(get_db),
    admin_user: User = Depends(require_superuser),
):
    """Scollega un libro da una saga senza eliminare il libro (solo Admin)."""
    return saga_service.unlink_work_from_saga_admin_sync(
        db, admin_user_id=admin_user.id, saga_id=saga_id, work_id=work_id
    )


@social_static_router.delete("/sagas/{saga_id}", response_model=BookSagaMutationResponse)
def delete_book_saga(
    saga_id: int,
    confirm: bool = Query(False, description="Obbligatorio se la saga ha libri collegati"),
    db: Session = Depends(get_db),
    admin_user: User = Depends(require_superuser),
):
    """Elimina una saga senza eliminare i libri collegati (solo Admin)."""
    return saga_service.delete_book_saga_admin_sync(db, saga_id=saga_id, confirm=confirm)


# ============================================================================
# ROTTE PARAMETRICHE `/{work_id}/...`
# ============================================================================

@social_work_router.put("/{work_id}/ownership", response_model=BookOwnershipMutationResponse)
def upsert_book_ownership(
    work_id: int,
    payload: BookOwnershipUpsertRequest,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_app_user),
):
    """Imposta/aggiorna un formato posseduto 'Ce l'ho' (solo per libri in libreria)."""
    return ownership_service.upsert_book_ownership_sync(
        db, user_id=current_user.id, work_id=work_id, payload=payload
    )


@social_work_router.delete("/{work_id}/ownership/{owned_format}", response_model=BookOwnershipMutationResponse)
def delete_book_ownership(
    work_id: int,
    owned_format: str,
    ownership_id: Optional[int] = Query(None, ge=1),
    book_edition_id: Optional[int] = Query(None, ge=1),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_app_user),
):
    """Rimuove un'edizione o formato posseduto 'Ce l'ho' (se era l'ultimo, il libro non risulta più posseduto)."""
    return ownership_service.delete_book_ownership_sync(
        db,
        user_id=current_user.id,
        work_id=work_id,
        owned_format=owned_format,
        ownership_id=ownership_id,
        book_edition_id=book_edition_id,
    )


@social_work_router.post("/{work_id}/quotes", response_model=BookQuoteMutationResponse, status_code=status.HTTP_201_CREATED)
def create_book_quote(
    work_id: int,
    payload: BookQuoteCreateRequest,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_app_user),
):
    """Aggiunge una citazione personale per un libro (pagina facoltativa)."""
    return quotes_service.create_book_quote_sync(
        db, user_id=current_user.id, work_id=work_id, payload=payload
    )
