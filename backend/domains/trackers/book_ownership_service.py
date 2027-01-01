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


def _find_exact_ownership_row(
    db: Session,
    *,
    user_id: int,
    work_id: int,
    owned_format: str,
    book_edition_id: Optional[int],
) -> Optional[UserMediaOwnership]:
    ed_cond = (
        UserMediaOwnership.book_edition_id == book_edition_id
        if book_edition_id is not None
        else UserMediaOwnership.book_edition_id.is_(None)
    )
    return db.execute(
        select(UserMediaOwnership).where(
            UserMediaOwnership.user_id == user_id,
            UserMediaOwnership.media_type == "book",
            UserMediaOwnership.book_work_id == work_id,
            UserMediaOwnership.owned_format == owned_format,
            ed_cond,
        )
    ).scalar_one_or_none()


def detach_edition_ownerships_before_delete_sync(db: Session, edition_id: int) -> None:
    """
    Evita violazioni di `uq_user_book_ownership_no_edition` prima dell'eliminazione di una `BookEdition`:
    se l'utente ha già una riga generica (`book_edition_id IS NULL`) sullo stesso formato, somma le copie
    su quella riga e rimuove la riga duplicata; altrimenti azzera `book_edition_id` in sicurezza.
    """
    rows = list(
        db.execute(
            select(UserMediaOwnership)
            .where(
                UserMediaOwnership.media_type == "book",
                UserMediaOwnership.book_edition_id == edition_id,
            )
            .order_by(UserMediaOwnership.id.asc())
        ).scalars().all()
    )
    for row in rows:
        if row.book_work_id is None:
            row.book_edition_id = None
            continue
        generic = _find_exact_ownership_row(
            db,
            user_id=row.user_id,
            work_id=row.book_work_id,
            owned_format=row.owned_format,
            book_edition_id=None,
        )
        if generic is not None and generic.id != row.id:
            generic.copies_count = min(99, int(generic.copies_count or 1) + int(row.copies_count or 1))
            db.delete(row)
        else:
            row.book_edition_id = None
    if rows:
        db.flush()


def upsert_book_ownership_sync(
    db: Session,
    *,
    user_id: int,
    work_id: int,
    payload: BookOwnershipUpsertRequest,
    now_utc: Optional[datetime] = None,
) -> BookOwnershipMutationResponse:
    """Aggiunge o aggiorna un'edizione/formato posseduto per un libro in libreria (multi-edizione, doppio tocco sicuro)."""
    ref_now = now_utc or datetime.now(timezone.utc)
    work, redirected_from = resolve_canonical_work_sync(db, work_id)
    cid = work.id

    acquire_user_work_lock(db, user_id=user_id, work_id=cid)
    tracking = _load_tracking_in_library_or_409(db, user_id=user_id, work_id=cid)

    eff_format = payload.owned_format
    if payload.book_edition_id is not None:
        ed = load_edition_for_work(db, work_id=cid, edition_id=payload.book_edition_id)
        if ed is not None and ed.format in _VALID_OWNED_FORMATS:
            eff_format = ed.format

    existing: Optional[UserMediaOwnership] = None
    if payload.ownership_id is not None:
        existing = db.execute(
            select(UserMediaOwnership).where(
                UserMediaOwnership.id == payload.ownership_id,
                UserMediaOwnership.user_id == user_id,
                UserMediaOwnership.media_type == "book",
                UserMediaOwnership.book_work_id == cid,
            )
        ).scalar_one_or_none()
        if existing is None:
            raise HTTPException(status_code=404, detail="Possesso non trovato per questo libro.")

    if existing is None:
        existing = _find_exact_ownership_row(
            db,
            user_id=user_id,
            work_id=cid,
            owned_format=eff_format,
            book_edition_id=payload.book_edition_id,
        )

    if existing is None:
        row = UserMediaOwnership(
            user_id=user_id,
            media_type="book",
            book_work_id=cid,
            book_edition_id=payload.book_edition_id,
            owned_format=eff_format,
            copies_count=int(payload.copies_count),
            obtained_at=ref_now,
            created_at=ref_now,
        )
        try:
            with db.begin_nested():
                db.add(row)
                db.flush()
        except IntegrityError:
            existing = _find_exact_ownership_row(
                db,
                user_id=user_id,
                work_id=cid,
                owned_format=eff_format,
                book_edition_id=payload.book_edition_id,
            )
            if existing is None:
                raise
            existing.copies_count = int(payload.copies_count)
    else:
        existing.copies_count = int(payload.copies_count)
        if "book_edition_id" in payload.model_fields_set and existing.book_edition_id != payload.book_edition_id:
            clash = _find_exact_ownership_row(
                db,
                user_id=user_id,
                work_id=cid,
                owned_format=eff_format,
                book_edition_id=payload.book_edition_id,
            )
            if clash is not None and clash.id != existing.id:
                clash.copies_count = min(99, int(clash.copies_count or 1) + int(payload.copies_count))
                db.delete(existing)
            else:
                existing.book_edition_id = payload.book_edition_id
                existing.owned_format = eff_format

    if tracking.obtained_at is None:
        tracking.obtained_at = ref_now
    tracking.updated_at = ref_now
    db.commit()

    rows = _list_user_work_ownerships(db, user_id=user_id, work_id=cid)
    owned_fmts = list(dict.fromkeys(r.owned_format for r in rows))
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
    ownership_id: Optional[int] = None,
    book_edition_id: Optional[int] = None,
    now_utc: Optional[datetime] = None,
) -> BookOwnershipMutationResponse:
    """Rimuove un'edizione/formato posseduto; se era l'ultimo, azzera `obtained_at` (`is_obtained=False`)."""
    if ownership_id is None and owned_format not in _VALID_OWNED_FORMATS:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail=f"Formato non valido. Valori ammessi: {', '.join(_VALID_OWNED_FORMATS)}.",
        )
    ref_now = now_utc or datetime.now(timezone.utc)
    work, redirected_from = resolve_canonical_work_sync(db, work_id)
    cid = work.id

    acquire_user_work_lock(db, user_id=user_id, work_id=cid)
    tracking = _load_tracking_in_library_or_409(db, user_id=user_id, work_id=cid)

    if ownership_id is not None:
        targets = list(
            db.execute(
                select(UserMediaOwnership).where(
                    UserMediaOwnership.id == ownership_id,
                    UserMediaOwnership.user_id == user_id,
                    UserMediaOwnership.media_type == "book",
                    UserMediaOwnership.book_work_id == cid,
                )
            ).scalars().all()
        )
    elif book_edition_id is not None:
        targets = list(
            db.execute(
                select(UserMediaOwnership).where(
                    UserMediaOwnership.user_id == user_id,
                    UserMediaOwnership.media_type == "book",
                    UserMediaOwnership.book_work_id == cid,
                    UserMediaOwnership.owned_format == owned_format,
                    UserMediaOwnership.book_edition_id == book_edition_id,
                )
            ).scalars().all()
        )
    else:
        targets = list(
            db.execute(
                select(UserMediaOwnership).where(
                    UserMediaOwnership.user_id == user_id,
                    UserMediaOwnership.media_type == "book",
                    UserMediaOwnership.book_work_id == cid,
                    UserMediaOwnership.owned_format == owned_format,
                )
            ).scalars().all()
        )

    changed = False
    for target in targets:
        db.delete(target)
        changed = True
    if changed:
        db.flush()

    remaining = _list_user_work_ownerships(db, user_id=user_id, work_id=cid)
    if not remaining:
        tracking.obtained_at = None
    tracking.updated_at = ref_now
    db.commit()

    owned_fmts = list(dict.fromkeys(r.owned_format for r in remaining))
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
