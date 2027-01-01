"""
Mutazioni transazionali per Saghe Libri N:M (creazione, collegamento libri, modifica/scollegamento/eliminazione Admin)
— Blocco 4C-1 (Sezione B).
"""
from __future__ import annotations

from datetime import datetime, timezone
import hashlib

from fastapi import HTTPException, status
from sqlalchemy import func, select, text
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from backend.domains.trackers.book_saga_models import BookSaga, BookWorkSaga
from backend.domains.trackers.book_sessions_cursor_service import resolve_canonical_work_sync
from backend.domains.trackers.book_social_schemas import (
    BookSagaCreateRequest,
    BookSagaDeletePreviewResponse,
    BookSagaLinkWorkRequest,
    BookSagaMutationResponse,
    BookSagaUpdateRequest,
)
from backend.domains.trackers.book_stats_calendar_service import build_book_stats_delta_dict
from backend.domains.trackers.book_summary_service import get_user_book_summary_item_sync
from backend.domains.trackers.book_text_utils import normalize_book_text, utf8_safe_truncate
from backend.domains.trackers.book_work_models import BookWork


def _acquire_saga_lock(db: Session, lock_key: str) -> None:
    if db.bind is None or db.bind.dialect.name != "postgresql":
        return
    digest = hashlib.blake2b(f"vita:book_saga:{lock_key}".encode("utf-8"), digest_size=8).digest()
    db.execute(text("SELECT pg_advisory_xact_lock(:k)"), {"k": int.from_bytes(digest, "big", signed=True)})


def create_book_saga_sync(
    db: Session,
    *,
    user_id: int,
    payload: BookSagaCreateRequest,
) -> BookSagaMutationResponse:
    """Crea una saga (aperta a tutti). Stesso nome normalizzato -> propone l'esistente senza doppioni."""
    from backend.domains.trackers.book_saga_service import get_single_saga_summary_sync

    clean_name = utf8_safe_truncate(payload.name.strip(), 255)
    norm_name = normalize_book_text(clean_name, 255)
    if not clean_name or not norm_name:
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_CONTENT, detail="Il nome della saga non può essere vuoto.")

    _acquire_saga_lock(db, norm_name)
    existing = db.execute(select(BookSaga).where(BookSaga.normalized_name == norm_name)).scalar_one_or_none()
    if existing is not None:
        if not payload.force_use_existing:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail={
                    "code": "SAGA_ALREADY_EXISTS",
                    "message": f"Esiste già una saga chiamata '{existing.name}'. Usa quella esistente invece di crearne una doppia.",
                    "existing_saga": {
                        "saga_id": existing.id,
                        "name": existing.name,
                        "total_planned_volumes": existing.total_planned_volumes,
                    },
                },
            )
        return BookSagaMutationResponse(
            saga=get_single_saga_summary_sync(db, user_id=user_id, saga_id=existing.id),
            reused_existing=True,
            stats_delta=build_book_stats_delta_dict(db, user_id=user_id),
        )

    saga = BookSaga(
        name=clean_name,
        normalized_name=norm_name,
        description=payload.description.strip() if payload.description and payload.description.strip() else None,
        total_planned_volumes=payload.total_planned_volumes,
        source="manual",
        created_by_user_id=user_id,
    )
    try:
        with db.begin_nested():
            db.add(saga)
            db.flush()
    except IntegrityError:
        winner = db.execute(select(BookSaga).where(BookSaga.normalized_name == norm_name)).scalar_one()
        if not payload.force_use_existing:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail={
                    "code": "SAGA_ALREADY_EXISTS",
                    "message": f"Esiste già una saga chiamata '{winner.name}'.",
                    "existing_saga": {"saga_id": winner.id, "name": winner.name},
                },
            )
        return BookSagaMutationResponse(
            saga=get_single_saga_summary_sync(db, user_id=user_id, saga_id=winner.id),
            reused_existing=True,
            stats_delta=build_book_stats_delta_dict(db, user_id=user_id),
        )

    db.commit()
    return BookSagaMutationResponse(
        saga=get_single_saga_summary_sync(db, user_id=user_id, saga_id=saga.id),
        reused_existing=False,
        stats_delta=build_book_stats_delta_dict(db, user_id=user_id),
    )


def link_work_to_saga_sync(
    db: Session,
    *,
    user_id: int,
    is_admin: bool,
    saga_id: int,
    payload: BookSagaLinkWorkRequest,
) -> BookSagaMutationResponse:
    """Collega un libro a una saga (aperto a tutti; modificare un collegamento esistente è solo Admin)."""
    from backend.domains.trackers.book_saga_service import get_single_saga_summary_sync

    saga = db.get(BookSaga, saga_id)
    if saga is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Saga non trovata.")

    work, redirected_from = resolve_canonical_work_sync(db, payload.work_id)
    cid = work.id
    _acquire_saga_lock(db, f"link:{saga.id}:{cid}")

    pos_label = utf8_safe_truncate(payload.position_label.strip(), 32) if payload.position_label and payload.position_label.strip() else None
    existing = db.execute(
        select(BookWorkSaga).where(BookWorkSaga.saga_id == saga.id, BookWorkSaga.work_id == cid)
    ).scalar_one_or_none()

    if existing is not None:
        same_pos = existing.position == payload.position and existing.position_label == pos_label
        if not same_pos:
            if not is_admin:
                raise HTTPException(
                    status_code=status.HTTP_403_FORBIDDEN,
                    detail="Questo libro è già collegato alla saga. Solo un Admin può modificarne la posizione.",
                )
            existing.position = payload.position
            existing.position_label = pos_label
            work.saga_auto_link_blocked = True
            db.commit()
        return BookSagaMutationResponse(
            saga=get_single_saga_summary_sync(db, user_id=user_id, saga_id=saga.id),
            reused_existing=same_pos,
            work_id=cid,
            redirected_from_work_id=redirected_from,
            summary_item=get_user_book_summary_item_sync(db, user_id=user_id, work_id=cid),
            stats_delta=build_book_stats_delta_dict(db, user_id=user_id),
        )

    link = BookWorkSaga(
        saga_id=saga.id,
        work_id=cid,
        position=payload.position,
        position_label=pos_label,
        created_by_user_id=user_id,
    )
    try:
        with db.begin_nested():
            db.add(link)
            db.flush()
    except IntegrityError:
        pass
    db.commit()

    return BookSagaMutationResponse(
        saga=get_single_saga_summary_sync(db, user_id=user_id, saga_id=saga.id),
        reused_existing=False,
        work_id=cid,
        redirected_from_work_id=redirected_from,
        summary_item=get_user_book_summary_item_sync(db, user_id=user_id, work_id=cid),
        stats_delta=build_book_stats_delta_dict(db, user_id=user_id),
    )


def update_book_saga_admin_sync(
    db: Session,
    *,
    admin_user_id: int,
    saga_id: int,
    payload: BookSagaUpdateRequest,
) -> BookSagaMutationResponse:
    """Modifica nome, descrizione o totale previsto di una saga (solo Admin)."""
    from backend.domains.trackers.book_saga_service import get_single_saga_summary_sync

    saga = db.get(BookSaga, saga_id)
    if saga is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Saga non trovata.")

    fields = payload.model_fields_set
    if "name" in fields and payload.name is not None:
        clean_name = utf8_safe_truncate(payload.name.strip(), 255)
        norm_name = normalize_book_text(clean_name, 255)
        if not clean_name or not norm_name:
            raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_CONTENT, detail="Il nome della saga non può essere vuoto.")
        dup = db.execute(
            select(BookSaga).where(BookSaga.normalized_name == norm_name, BookSaga.id != saga.id)
        ).scalar_one_or_none()
        if dup is not None:
            raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=f"Esiste già un'altra saga chiamata '{dup.name}'.")
        saga.name = clean_name
        saga.normalized_name = norm_name
    if "description" in fields:
        saga.description = payload.description.strip() if payload.description and payload.description.strip() else None
    if "total_planned_volumes" in fields:
        saga.total_planned_volumes = payload.total_planned_volumes

    saga.updated_at = datetime.now(timezone.utc)
    db.commit()
    return BookSagaMutationResponse(
        saga=get_single_saga_summary_sync(db, user_id=admin_user_id, saga_id=saga.id),
        stats_delta=build_book_stats_delta_dict(db, user_id=admin_user_id),
    )


def unlink_work_from_saga_admin_sync(
    db: Session,
    *,
    admin_user_id: int,
    saga_id: int,
    work_id: int,
) -> BookSagaMutationResponse:
    """Scollega un libro da una saga senza eliminare il libro (solo Admin)."""
    from backend.domains.trackers.book_saga_service import get_single_saga_summary_sync

    saga = db.get(BookSaga, saga_id)
    if saga is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Saga non trovata.")
    work, redirected_from = resolve_canonical_work_sync(db, work_id)
    cid = work.id

    link = db.execute(
        select(BookWorkSaga).where(BookWorkSaga.saga_id == saga.id, BookWorkSaga.work_id == cid)
    ).scalar_one_or_none()
    if link is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Il libro non è collegato a questa saga.")
    db.delete(link)
    work.saga_auto_link_blocked = True
    db.commit()
    return BookSagaMutationResponse(
        saga=get_single_saga_summary_sync(db, user_id=admin_user_id, saga_id=saga.id),
        work_id=cid,
        redirected_from_work_id=redirected_from,
        summary_item=get_user_book_summary_item_sync(db, user_id=admin_user_id, work_id=cid),
        unlinked_works_count=1,
        stats_delta=build_book_stats_delta_dict(db, user_id=admin_user_id),
    )


def preview_delete_book_saga_admin_sync(db: Session, *, saga_id: int) -> BookSagaDeletePreviewResponse:
    """Anteprima eliminazione saga (solo Admin): indica il numero di libri collegati (mai eliminati)."""
    saga = db.get(BookSaga, saga_id)
    if saga is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Saga non trovata.")
    cnt = int(db.execute(select(func.count(BookWorkSaga.id)).where(BookWorkSaga.saga_id == saga.id)).scalar_one() or 0)
    return BookSagaDeletePreviewResponse(saga_id=saga.id, saga_name=saga.name, linked_works_count=cnt)


def delete_book_saga_admin_sync(
    db: Session,
    *,
    saga_id: int,
    confirm: bool = False,
) -> BookSagaMutationResponse:
    """Elimina una saga (solo Admin). Richiede conferma se ha libri collegati; non elimina MAI i libri."""
    saga = db.get(BookSaga, saga_id)
    if saga is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Saga non trovata.")
    cnt = int(db.execute(select(func.count(BookWorkSaga.id)).where(BookWorkSaga.saga_id == saga.id)).scalar_one() or 0)
    if cnt > 0 and not confirm:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail={
                "code": "CONFIRMATION_REQUIRED",
                "message": f"La saga '{saga.name}' ha {cnt} libri collegati. Conferma per eliminare solo la saga (i libri resteranno intatti).",
                "linked_works_count": cnt,
            },
        )
    linked_work_ids = list(
        db.execute(select(BookWorkSaga.work_id).where(BookWorkSaga.saga_id == saga.id)).scalars().all()
    )
    if linked_work_ids:
        works_to_block = list(
            db.execute(select(BookWork).where(BookWork.id.in_(linked_work_ids))).scalars().all()
        )
        for w in works_to_block:
            w.saga_auto_link_blocked = True
    db.delete(saga)
    db.commit()
    return BookSagaMutationResponse(deleted_saga_id=saga_id, unlinked_works_count=cnt)
