"""
Anteprima e rimozione libro dalla libreria personale (`DELETE /trackers/books/{work_id}`) — Blocco 4B-E.
Allineato a Film e Serie TV: rimuove la riga `UserBookTracking` dell'utente preservando catalogo comune,
dati di altri utenti e storico personale (letture, sessioni, tentativi abbandonati, citazioni, possesso, liste).
"""
from __future__ import annotations

from fastapi import HTTPException, status
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from backend.domains.trackers.book_models import (
    BookQuote,
    UserBookLog,
    UserBookReadingSession,
    UserBookTracking,
)
from backend.domains.trackers.book_progress_helpers import (
    acquire_user_work_lock,
    load_tracking_for_update,
)
from backend.domains.trackers.book_progress_schemas import (
    BookMutationResponse,
    BookRemovePreviewResponse,
)
from backend.domains.trackers.book_sessions_cursor_service import resolve_canonical_work_sync
from backend.domains.trackers.book_work_models import BookAbandonedAttempt
from backend.domains.trackers.media_ownership_models import UserMediaOwnership
from backend.domains.trackers.models import MediaList, MediaListItem


def _count_user_book_history(db: Session, *, user_id: int, work_id: int) -> dict[str, int]:
    logs_c = int(db.execute(select(func.count(UserBookLog.id)).where(UserBookLog.user_id == user_id, UserBookLog.work_id == work_id)).scalar_one() or 0)
    sess_c = int(db.execute(select(func.count(UserBookReadingSession.id)).where(UserBookReadingSession.user_id == user_id, UserBookReadingSession.work_id == work_id)).scalar_one() or 0)
    quotes_c = int(db.execute(select(func.count(BookQuote.id)).where(BookQuote.user_id == user_id, BookQuote.work_id == work_id)).scalar_one() or 0)
    ab_c = int(db.execute(select(func.count(BookAbandonedAttempt.id)).where(BookAbandonedAttempt.user_id == user_id, BookAbandonedAttempt.work_id == work_id)).scalar_one() or 0)
    own_c = int(
        db.execute(
            select(func.count(UserMediaOwnership.id)).where(
                UserMediaOwnership.user_id == user_id,
                UserMediaOwnership.media_type == "book",
                UserMediaOwnership.book_work_id == work_id,
            )
        ).scalar_one()
        or 0
    )
    lists_c = int(
        db.execute(
            select(func.count(MediaListItem.id))
            .join(MediaList, MediaList.id == MediaListItem.list_id)
            .where(
                MediaList.user_id == user_id,
                MediaListItem.media_type == "book",
                MediaListItem.book_work_id == work_id,
            )
        ).scalar_one()
        or 0
    )
    return {
        "logs_count": logs_c,
        "sessions_count": sess_c,
        "quotes_count": quotes_c,
        "abandoned_attempts_count": ab_c,
        "ownerships_count": own_c,
        "lists_count": lists_c,
    }


def preview_remove_book_sync(db: Session, *, user_id: int, work_id: int) -> BookRemovePreviewResponse:
    """Anteprima rimozione libro con conteggi e descrizione esplicita di cosa viene eliminato vs conservato."""
    work, redirected_from = resolve_canonical_work_sync(db, work_id)
    cid = work.id
    exists = db.execute(
        select(UserBookTracking.id).where(UserBookTracking.user_id == user_id, UserBookTracking.work_id == cid)
    ).scalar_one_or_none()
    if exists is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Libro non presente nella tua libreria.")

    counts = _count_user_book_history(db, user_id=user_id, work_id=cid)
    requires_conf = (counts["logs_count"] + counts["sessions_count"] + counts["quotes_count"] + counts["abandoned_attempts_count"]) > 0
    return BookRemovePreviewResponse(
        work_id=cid,
        redirected_from_work_id=redirected_from,
        **counts,
        requires_confirmation=requires_conf,
        will_remove_description=(
            "Il libro verrà tolto dalla tua libreria personale insieme allo stato attuale, "
            "al progresso non storicizzato, agli override pagine/minuti e alla copertina personalizzata."
        ),
        will_preserve_description=(
            "Come in Film e Serie TV, restano intatti: il catalogo comune di Vita, i dati degli altri utenti "
            "e il tuo storico personale (letture/recensioni, sessioni, tentativi abbandonati, citazioni, possesso e liste)."
        ),
    )


def remove_book_from_library_sync(
    db: Session,
    *,
    user_id: int,
    work_id: int,
    confirm: bool = False,
) -> BookMutationResponse:
    """Rimuove il libro dalla libreria dell'utente richiedendo `confirm=true` se esiste storico collegato."""
    work, redirected_from = resolve_canonical_work_sync(db, work_id)
    cid = work.id
    acquire_user_work_lock(db, user_id=user_id, work_id=cid)
    tracking = load_tracking_for_update(db, user_id=user_id, work_id=cid)

    counts = _count_user_book_history(db, user_id=user_id, work_id=cid)
    has_history = (counts["logs_count"] + counts["sessions_count"] + counts["quotes_count"] + counts["abandoned_attempts_count"]) > 0
    if has_history and not confirm:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail={
                "code": "CONFIRMATION_REQUIRED",
                "message": (
                    "Questo libro ha letture, sessioni o citazioni collegate. "
                    "Conferma per rimuoverlo dalla libreria (lo storico, il catalogo e i dati altrui resteranno intatti)."
                ),
                **counts,
            },
        )

    db.delete(tracking)
    db.commit()

    return BookMutationResponse(
        work_id=cid,
        redirected_from_work_id=redirected_from,
        summary_item=None,
        changed=True,
        removed_from_library=True,
        preserved_counts=counts,
    )
