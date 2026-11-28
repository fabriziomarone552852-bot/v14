"""API router per il dominio Time Capsules (prefix /api/v1/time-capsules)."""
from __future__ import annotations

from fastapi import APIRouter, Depends, Response, status
from sqlalchemy.orm import Session

from backend.core.deps import get_current_app_user, get_db
from backend.domains.time_capsules import schemas, service
from backend.domains.users.models import User

router = APIRouter(prefix="/api/v1/time-capsules", tags=["time-capsules"])


@router.get("", response_model=schemas.TimeCapsuleOverviewResponse)
def get_time_capsules_overview(
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_app_user),
):
    """Restituisce il contatore anonimo delle capsule sigillate e l'elenco delle sole capsule già sbloccate."""
    return service.get_overview(db, current_user)


@router.post("", response_model=schemas.TimeCapsuleSealReceiptResponse, status_code=status.HTTP_201_CREATED)
def create_time_capsule(
    payload: schemas.TimeCapsuleCreate,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_app_user),
):
    """Sigilla una nuova lettera nel futuro."""
    return service.create_capsule(db, current_user, payload)


@router.get("/{capsule_id}", response_model=schemas.TimeCapsuleResponse)
def get_time_capsule_detail(
    capsule_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_app_user),
):
    """Restituisce una capsula solo se appartiene all'utente ed è già scaduta."""
    return service.get_unlocked_capsule(db, current_user, capsule_id)


@router.patch("/{capsule_id}/read", response_model=schemas.TimeCapsuleResponse)
def mark_time_capsule_read(
    capsule_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_app_user),
):
    """Segna una capsula sbloccata come letta dall'utente."""
    return service.mark_unlocked_capsule_read(db, current_user, capsule_id)


@router.delete("/{capsule_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_time_capsule(
    capsule_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_app_user),
):
    """Elimina definitivamente una capsula già sbloccata."""
    service.delete_unlocked_capsule(db, current_user, capsule_id)
    return Response(status_code=status.HTTP_204_NO_CONTENT)
