"""
Router HTTP del dominio Sync (prefix /sync).
Endpoint aggregato per la sincronizzazione giornaliera del frontend.
"""
from datetime import date

from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from backend.core import deps
from backend.domains.users.models import User
from backend.domains.sync import service
from backend.domains.sync.schemas import (
    MonthReviewResponse,
    SyncDayResponse,
    SyncMonthResponse,
    SyncWeekResponse,
    SyncYearResponse,
)

router = APIRouter(prefix="/sync", tags=["sync"])


@router.get("/day", response_model=SyncDayResponse)
def get_day_sync(
    data_riferimento: date = Query(...),
    current_user: User = Depends(deps.get_current_app_user),
    db: Session = Depends(deps.get_db),
):
    """
    Ritorna tutti i dati di un dato giorno per l'utente corrente:
    tasks, events, habits, categories, shopping lists, countdowns,
    daily entries (obiettivo, priorità, note).
    """
    return service.get_day_sync(db, current_user, data_riferimento)


@router.get("/week", response_model=SyncWeekResponse)
def get_week_sync(
    start_date: date = Query(...),
    end_date: date = Query(...),
    current_user: User = Depends(deps.get_current_app_user),
    db: Session = Depends(deps.get_db),
):
    """
    Ritorna tutti i dati di una data settimana per l'utente corrente.
    """
    return service.get_week_sync(db, current_user, start_date, end_date)


@router.get("/month", response_model=SyncMonthResponse)
def get_month_sync(
    start_date: date = Query(...),
    end_date: date = Query(...),
    current_user: User = Depends(deps.get_current_app_user),
    db: Session = Depends(deps.get_db),
):
    """
    Ritorna tutti i dati di un dato mese per l'utente corrente.
    """
    return service.get_month_sync(db, current_user, start_date, end_date)


@router.get("/month-review", response_model=MonthReviewResponse)
def get_month_review(
    year: int = Query(..., ge=2000),
    month: int = Query(..., ge=1, le=12),
    current_user: User = Depends(deps.get_current_app_user),
    db: Session = Depends(deps.get_db),
):
    """
    Ritorna i dati per il recap/review di un mese specifico:
    habits con log, eventi settimanali, statistiche task.
    """
    return service.get_month_review(db, current_user, year, month)


@router.get("/year", response_model=SyncYearResponse)
def get_year_sync(
    year: int = Query(..., ge=1900, le=2200),
    current_user: User = Depends(deps.get_current_app_user),
    db: Session = Depends(deps.get_db),
):
    """
    Endpoint aggregato per la vista Anno (`PERF-004`):
    yearly_entries, bingo, events espansi, tasks recenti (90gg `Europe/Rome`),
    daily_entries filtrati su `tipo='PX'` in SQL e habits con log recenti.
    """
    return service.get_year_sync(db, current_user, year)