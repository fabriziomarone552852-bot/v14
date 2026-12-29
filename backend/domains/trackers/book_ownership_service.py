"""
Servizio transazionale per "Ce l'ho" multi-formato (`UserMediaOwnership`) — Blocco 4C-1 (Sezione A).

Regole vincolanti:
- Formati supportati: `paper`, `ebook`, `audiobook`, anche insieme, con `copies_count >= 1` ed edizione facoltativa.
- Indipendente da stato e lettura; consentito SOLO per libri presenti nella libreria dell'utente (come per i Film).
- Togliendo l'ultimo formato, `tracking.obtained_at` diventa `None` e il libro non risulta più posseduto.
- Prestiti e scaffali restano fuori (nessuna esposizione né scrittura).
- Transazione unica con lock `(user_id, work_id)`, doppio tocco sicuro e redirect Opere unite.
"""
from __future__ import annotations

from datetime import datetime, timezone
from typing import List, Optional

from fastapi import HTTPException, status
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from backend.domains.trackers.book_models import UserBookTracking
from backend.domains.trackers.book_progress_helpers import (
    acquire_user_work_lock,
    load_edition_for_work,
)
from backend.domains.trackers.book_read_schemas import BookOwnershipItem
from backend.domains.trackers.book_sessions_cursor_service import resolve_canonical_work_sync
from backend.domains.trackers.book_social_schemas import (
    BookOwnershipMutationResponse,
    BookOwnershipUpsertRequest,
)
from backend.domains.trackers.book_stats_calendar_service import build_book_stats_delta_dict
from backend.domains.trackers.book_summary_service import get_user_book_summary_item_sync
from backend.domains.trackers.media_ownership_models import UserMediaOwnership

_VALID_OWNED_FORMATS = ("paper", "ebook", "audiobook")


def _load_tracking_in_library_or_409(db: Session, *, user_id: int, work_id: int) -> UserBookTracking:
    stmt = select(UserBookTracking).where(
        UserBookTracking.user_id == user_id,
        UserBookTracking.work_id == work_id,
    )
    if db.bind is not None and db.bind.dialect.name == "postgresql":
        stmt = stmt.with_for_update()
    tracking = db.execute(stmt).scalar_one_or_none()
    if tracking is None:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Aggiungi prima il libro alla tua libreria per indicare che lo possiedi.",
        )
    return tracking


def _list_user_work_ownerships(db: Session, *, user_id: int, work_id: int) -> List[UserMediaOwnership]:
    return list(
        db.execute(
            select(UserMediaOwnership)
            .where(
                UserMediaOwnership.user_id == user_id,
                UserMediaOwnership.media_type == "book",
                UserMediaOwnership.book_work_id == work_id,
            )
            .order_by(UserMediaOwnership.owned_format.asc(), UserMediaOwnership.id.asc())
        ).scalars().all()
    )


def upsert_book_ownership_sync(
    db: Session,
    *,
    user_id: int,
    work_id: int,
    payload: BookOwnershipUpsertRequest,
    now_utc: Optional[datetime] = None,
) -> BookOwnershipMutationResponse:
    """Aggiunge o aggiorna un formato posseduto per un libro in libreria (doppio tocco sicuro)."""
    ref_now = now_utc or datetime.now(timezone.utc)
    work, redirected_from = resolve_canonical_work_sync(db, work_id)
    cid = work.id

    acquire_user_work_lock(db, user_id=user_id, work_id=cid)
    tracking = _load_tracking_in_library_or_409(db, user_id=user_id, work_id=cid)

    if payload.book_edition_id is not None:
        load_edition_for_work(db, work_id=cid, edition_id=payload.book_edition_id)

    existing = db.execute(
        select(UserMediaOwnership).where(
            UserMediaOwnership.user_id == user_id,
            UserMediaOwnership.media_type == "book",
            UserMediaOwnership.book_work_id == cid,
            UserMediaOwnership.owned_format == payload.owned_format,
        )
    ).scalar_one_or_none()

    if existing is None:
        row = UserMediaOwnership(
            user_id=user_id,
            media_type="book",
            book_work_id=cid,
            book_edition_id=payload.book_edition_id,
            owned_format=payload.owned_format,
            copies_count=int(payload.copies_count),
            obtained_at=ref_now,
            created_at=ref_now,
        )
        try:
            with db.begin_nested():
                db.add(row)
                db.flush()
        except IntegrityError:
            existing = db.execute(
                select(UserMediaOwnership).where(
                    UserMediaOwnership.user_id == user_id,
                    UserMediaOwnership.media_type == "book",
                    UserMediaOwnership.book_work_id == cid,
                    UserMediaOwnership.owned_format == payload.owned_format,
                )
            ).scalar_one()
            existing.copies_count = int(payload.copies_count)
            if "book_edition_id" in payload.model_fields_set:
                existing.book_edition_id = payload.book_edition_id
    else:
        existing.copies_count = int(payload.copies_count)
        if "book_edition_id" in payload.model_fields_set:
            existing.book_edition_id = payload.book_edition_id

    if tracking.obtained_at is None:
        tracking.obtained_at = ref_now
    tracking.updated_at = ref_now
    db.commit()

    rows = _list_user_work_ownerships(db, user_id=user_id, work_id=cid)
    owned_fmts = [r.owned_format for r in rows]
    return BookOwnershipMutationResponse(
        work_id=cid,
        redirected_from_work_id=redirected_from,
        ownerships=[BookOwnershipItem.model_validate(r) for r in rows],
        owned_formats=owned_fmts,
        is_obtained=bool(owned_fmts),
        summary_item=get_user_book_summary_item_sync(db, user_id=user_id, work_id=cid),
        stats_delta=build_book_stats_delta_dict(db, user_id=user_id, now_utc=ref_now),
        changed=True,
    )


def delete_book_ownership_sync(
    db: Session,
    *,
    user_id: int,
    work_id: int,
    owned_format: str,
    now_utc: Optional[datetime] = None,
) -> BookOwnershipMutationResponse:
    """Rimuove un formato posseduto; se era l'ultimo formato, azzera `obtained_at` (`is_obtained=False`)."""
    if owned_format not in _VALID_OWNED_FORMATS:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail=f"Formato non valido. Valori ammessi: {', '.join(_VALID_OWNED_FORMATS)}.",
        )
    ref_now = now_utc or datetime.now(timezone.utc)
    work, redirected_from = resolve_canonical_work_sync(db, work_id)
    cid = work.id

    acquire_user_work_lock(db, user_id=user_id, work_id=cid)
    tracking = _load_tracking_in_library_or_409(db, user_id=user_id, work_id=cid)

    target = db.execute(
        select(UserMediaOwnership).where(
            UserMediaOwnership.user_id == user_id,
            UserMediaOwnership.media_type == "book",
            UserMediaOwnership.book_work_id == cid,
            UserMediaOwnership.owned_format == owned_format,
        )
    ).scalar_one_or_none()

    changed = False
    if target is not None:
        db.delete(target)
        db.flush()
        changed = True

    remaining = _list_user_work_ownerships(db, user_id=user_id, work_id=cid)
    if not remaining:
        tracking.obtained_at = None
    tracking.updated_at = ref_now
    db.commit()

    owned_fmts = [r.owned_format for r in remaining]
    return BookOwnershipMutationResponse(
        work_id=cid,
        redirected_from_work_id=redirected_from,
        ownerships=[BookOwnershipItem.model_validate(r) for r in remaining],
        owned_formats=owned_fmts,
        is_obtained=bool(owned_fmts),
        summary_item=get_user_book_summary_item_sync(db, user_id=user_id, work_id=cid),
        stats_delta=build_book_stats_delta_dict(db, user_id=user_id, now_utc=ref_now),
        changed=changed,
    )
