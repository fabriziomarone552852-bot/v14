"""API router per il dominio Quotes (prefix /api/v1/quotes)."""
from __future__ import annotations

from datetime import date
from typing import Optional

from fastapi import APIRouter, Depends, Query, Response, status
from sqlalchemy.orm import Session

from backend.core.deps import get_current_app_user, get_db
from backend.domains.quotes import schemas, service
from backend.domains.users.models import User

router = APIRouter(prefix="/api/v1/quotes", tags=["quotes"])


@router.get("/daily", response_model=schemas.DailyQuoteResponse)
def get_daily_quote(
    quote_date: Optional[date] = Query(
        None,
        description="Data locale client YYYY-MM-DD (default: data server corrente)",
    ),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_app_user),
):
    """Restituisce la citazione del giorno sincronizzata per l'utente corrente."""
    resolved_date = quote_date or date.today()
    return service.get_daily_quote(db, current_user, resolved_date)


@router.get("/personal", response_model=schemas.PersonalQuotesOverviewResponse)
def list_personal_quotes(
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_app_user),
):
    """Elenca tutte le citazioni personali dell'utente corrente."""
    return service.list_personal_quotes(db, current_user)


@router.post(
    "/personal",
    response_model=schemas.PersonalQuoteResponse,
    status_code=status.HTTP_201_CREATED,
)
def create_personal_quote(
    payload: schemas.PersonalQuoteCreate,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_app_user),
):
    """Crea una nuova citazione personale visibile solo all'utente corrente."""
    return service.create_personal_quote(db, current_user, payload)


@router.patch("/personal/{quote_id}", response_model=schemas.PersonalQuoteResponse)
def update_personal_quote(
    quote_id: int,
    payload: schemas.PersonalQuoteUpdate,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_app_user),
):
    """Aggiorna una citazione personale dell'utente corrente."""
    return service.update_personal_quote(db, current_user, quote_id, payload)


@router.delete("/personal/{quote_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_personal_quote(
    quote_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_app_user),
):
    """Elimina una citazione personale dell'utente corrente."""
    service.delete_personal_quote(db, current_user, quote_id)
    return Response(status_code=status.HTTP_204_NO_CONTENT)
