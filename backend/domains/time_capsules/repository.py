"""Repository per il dominio Time Capsules."""
from __future__ import annotations

from datetime import datetime
from typing import List, Optional

from sqlalchemy.orm import Session

from backend.domains.time_capsules.models import TimeCapsule


def add(db: Session, capsule: TimeCapsule) -> TimeCapsule:
    db.add(capsule)
    db.commit()
    db.refresh(capsule)
    return capsule


def count_sealed(db: Session, user_id: int, now_utc: datetime) -> int:
    """Conta le capsule ancora sigillate senza restituirne mai contenuto o metadati."""
    return (
        db.query(TimeCapsule)
        .filter(
            TimeCapsule.user_id == user_id,
            TimeCapsule.unlock_at > now_utc,
        )
        .count()
    )


def list_unlocked(db: Session, user_id: int, now_utc: datetime) -> List[TimeCapsule]:
    """Restituisce esclusivamente le capsule il cui istante di sblocco è già trascorso."""
    return (
        db.query(TimeCapsule)
        .filter(
            TimeCapsule.user_id == user_id,
            TimeCapsule.unlock_at <= now_utc,
        )
        .order_by(TimeCapsule.unlock_at.desc(), TimeCapsule.id.desc())
        .all()
    )


def get_unlocked_by_id(
    db: Session,
    capsule_id: int,
    user_id: int,
    now_utc: datetime,
) -> Optional[TimeCapsule]:
    """Recupera una capsula solo se appartiene all'utente ed è già sbloccata."""
    return (
        db.query(TimeCapsule)
        .filter(
            TimeCapsule.id == capsule_id,
            TimeCapsule.user_id == user_id,
            TimeCapsule.unlock_at <= now_utc,
        )
        .first()
    )


def list_due_unnotified(db: Session, user_id: int, now_utc: datetime) -> List[TimeCapsule]:
    """Recupera le capsule scadute per cui non è ancora stata emessa notifica."""
    return (
        db.query(TimeCapsule)
        .filter(
            TimeCapsule.user_id == user_id,
            TimeCapsule.unlock_at <= now_utc,
            TimeCapsule.unlock_notified_at.is_(None),
        )
        .order_by(TimeCapsule.unlock_at.asc(), TimeCapsule.id.asc())
        .all()
    )


def claim_unlock_notification(db: Session, capsule_id: int, now_utc: datetime) -> bool:
    """Marca atomicamente la capsula come notificata per evitare duplicati concorrenti."""
    updated = (
        db.query(TimeCapsule)
        .filter(
            TimeCapsule.id == capsule_id,
            TimeCapsule.unlock_notified_at.is_(None),
        )
        .update({"unlock_notified_at": now_utc}, synchronize_session=False)
    )
    db.flush()
    return updated == 1


def mark_unlocked_as_read(db: Session, capsule: TimeCapsule, read_at: datetime) -> TimeCapsule:
    """Segna una capsula sbloccata come letta se non è già stata aperta in precedenza."""
    if capsule.read_at is None:
        capsule.read_at = read_at
        db.commit()
        db.refresh(capsule)
    return capsule


def delete(db: Session, capsule: TimeCapsule) -> None:
    db.delete(capsule)
    db.commit()
