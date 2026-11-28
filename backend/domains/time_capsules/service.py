"""Service per il dominio Time Capsules."""
from __future__ import annotations

from datetime import datetime, timezone
from zoneinfo import ZoneInfo

from fastapi import HTTPException, status
from sqlalchemy.orm import Session

from backend.domains.notifications import push_service, service as notif_service
from backend.domains.notifications.models import Interaction
from backend.domains.time_capsules import repository as repo
from backend.domains.time_capsules import schemas
from backend.domains.time_capsules.crypto import (
    decrypt_optional_text,
    decrypt_text,
    encrypt_optional_text,
    encrypt_text,
)
from backend.domains.time_capsules.models import TimeCapsule
from backend.domains.users.models import User

_ROME_TZ = ZoneInfo("Europe/Rome")


def _ensure_utc(dt: datetime) -> datetime:
    if dt.tzinfo is None:
        return dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(timezone.utc)


def _format_sealed_date_rome(dt: datetime) -> str:
    utc_dt = _ensure_utc(dt)
    return utc_dt.astimezone(_ROME_TZ).strftime("%d/%m/%Y")


def deliver_due_capsules_for_user(db: Session, user_id: int) -> int:
    """
    Verifica le capsule scadute dell'utente e genera in modo idempotente
    la notifica permanente di sblocco + eventuale push Android.
    """
    now_utc = datetime.now(timezone.utc)
    due_capsules = repo.list_due_unnotified(db, user_id, now_utc)
    if not due_capsules:
        return 0

    delivered_interactions: list[Interaction] = []

    for capsule in due_capsules:
        if not repo.claim_unlock_notification(db, capsule.id, now_utc):
            continue

        sealed_date = _format_sealed_date_rome(capsule.created_at)
        interaction = Interaction(
            interaction_type="TIME_CAPSULE_UNLOCKED",
            author_id=None,
            recipient_id=user_id,
            reference_id=capsule.id,
            content=f"La tua capsula temporale sigillata il {sealed_date} si è sbloccata!",
            created_at=now_utc,
            read_at=None,
        )
        db.add(interaction)
        delivered_interactions.append(interaction)

    if not delivered_interactions:
        db.rollback()
        return 0

    db.commit()
    for interaction in delivered_interactions:
        db.refresh(interaction)
        try:
            hydrated = notif_service._hydrate_interaction(db, interaction)
            push_service.notify_interaction_async(db, hydrated)
        except Exception:
            pass

    return len(delivered_interactions)


def _to_response(capsule: TimeCapsule) -> schemas.TimeCapsuleResponse:
    return schemas.TimeCapsuleResponse(
        id=capsule.id,
        user_id=capsule.user_id,
        title=decrypt_optional_text(capsule.title),
        content=decrypt_text(capsule.content),
        created_at=capsule.created_at,
        unlock_at=capsule.unlock_at,
        unlock_notified_at=capsule.unlock_notified_at,
        read_at=capsule.read_at,
    )


def get_overview(db: Session, current_user: User) -> schemas.TimeCapsuleOverviewResponse:
    deliver_due_capsules_for_user(db, current_user.id)
    now_utc = datetime.now(timezone.utc)
    sealed_count = repo.count_sealed(db, current_user.id, now_utc)
    unlocked = repo.list_unlocked(db, current_user.id, now_utc)
    return schemas.TimeCapsuleOverviewResponse(
        sealed_count=sealed_count,
        unlocked=[_to_response(c) for c in unlocked],
    )


def create_capsule(
    db: Session,
    current_user: User,
    payload: schemas.TimeCapsuleCreate,
) -> schemas.TimeCapsuleSealReceiptResponse:
    now_utc = datetime.now(timezone.utc)
    unlock_utc = _ensure_utc(payload.unlock_at)

    if unlock_utc <= now_utc:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="La data e l'ora di sblocco devono essere nel futuro.",
        )

    capsule = TimeCapsule(
        user_id=current_user.id,
        title=encrypt_optional_text(payload.title),
        content=encrypt_text(payload.content),
        created_at=now_utc,
        unlock_at=unlock_utc,
        unlock_notified_at=None,
    )
    saved = repo.add(db, capsule)
    sealed_count = repo.count_sealed(db, current_user.id, now_utc)
    return schemas.TimeCapsuleSealReceiptResponse(
        id=saved.id,
        created_at=saved.created_at,
        unlock_at=saved.unlock_at,
        sealed_count=sealed_count,
    )


def get_unlocked_capsule(
    db: Session,
    current_user: User,
    capsule_id: int,
) -> schemas.TimeCapsuleResponse:
    deliver_due_capsules_for_user(db, current_user.id)
    now_utc = datetime.now(timezone.utc)
    capsule = repo.get_unlocked_by_id(db, capsule_id, current_user.id, now_utc)
    if not capsule:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Capsula temporale non trovata o non ancora sbloccata.",
        )
    return _to_response(capsule)


def mark_unlocked_capsule_read(
    db: Session,
    current_user: User,
    capsule_id: int,
) -> schemas.TimeCapsuleResponse:
    now_utc = datetime.now(timezone.utc)
    capsule = repo.get_unlocked_by_id(db, capsule_id, current_user.id, now_utc)
    if not capsule:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Capsula temporale non trovata o non ancora sbloccata.",
        )
    updated = repo.mark_unlocked_as_read(db, capsule, now_utc)
    return _to_response(updated)


def delete_unlocked_capsule(
    db: Session,
    current_user: User,
    capsule_id: int,
) -> None:
    now_utc = datetime.now(timezone.utc)
    capsule = repo.get_unlocked_by_id(db, capsule_id, current_user.id, now_utc)
    if not capsule:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Capsula temporale non trovata o non ancora sbloccata.",
        )
    repo.delete(db, capsule)
