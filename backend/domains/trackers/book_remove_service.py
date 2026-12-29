"""
Anteprima e rimozione libro dalla libreria personale (`DELETE /trackers/books/{work_id}`).

- Default (`purge_history=False`): allineato a Film e Serie TV, elimina solo `UserBookTracking`
  preservando catalogo comune, dati altrui e storico personale (finché il libro non è in libreria
  le sue letture non contano nelle statistiche; se riaggiunto tornano a contare).
- Opzione facoltativa (`purge_history=True`, richiede conferma separata `confirm_purge_history=True`):
  elimina SOLO i dati dell'utente su quel libro (letture, commenti e tag delle sue recensioni,
  sessioni, tentativi abbandonati, citazioni, formati posseduti e tracking).
  Le liste personali (`media_list_items`), il catalogo comune e i dati degli altri utenti restano
  SEMPRE invariati.
"""
from __future__ import annotations

from fastapi import HTTPException, status
from sqlalchemy import delete, func, select
from sqlalchemy.orm import Session

from backend.domains.notifications.models import Interaction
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
from backend.domains.trackers.book_stats_calendar_service import build_book_stats_delta_dict
from backend.domains.trackers.book_sessions_cursor_service import resolve_canonical_work_sync
from backend.domains.trackers.book_work_models import BookAbandonedAttempt
from backend.domains.trackers.media_ownership_models import UserMediaOwnership
from backend.domains.trackers.models import MediaList, MediaListItem, TrackerReviewTag

_BOOK_COMMENT_TYPES = ("BOOK_REVIEW_COMMENT", "BOOK_REVIEW_COMMENT_THREAD", "BOOK_REVIEW_MENTION")
_LISTS_PRESERVED_NOTICE = "Le liste personali restano invariate."


def _count_user_book_history(db: Session, *, user_id: int, work_id: int) -> dict[str, int]:
    log_ids = list(
        db.execute(
            select(UserBookLog.id).where(UserBookLog.user_id == user_id, UserBookLog.work_id == work_id)
        ).scalars().all()
    )
    logs_c = len(log_ids)
    comments_c = (
        int(
            db.execute(
                select(func.count(Interaction.id)).where(
                    Interaction.interaction_type.in_(_BOOK_COMMENT_TYPES),
                    Interaction.reference_id.in_(log_ids),
                )
            ).scalar_one()
            or 0
        )
        if log_ids
        else 0
    )
    tags_c = (
        int(
            db.execute(
                select(func.count(TrackerReviewTag.id)).where(TrackerReviewTag.book_log_id.in_(log_ids))
            ).scalar_one()
            or 0
        )
        if log_ids
        else 0
    )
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
        "review_comments_count": comments_c,
        "review_tags_count": tags_c,
        "sessions_count": sess_c,
        "quotes_count": quotes_c,
        "abandoned_attempts_count": ab_c,
        "ownerships_count": own_c,
        "lists_count": lists_c,
    }


def preview_remove_book_sync(db: Session, *, user_id: int, work_id: int) -> BookRemovePreviewResponse:
    """Anteprima rimozione libro con conteggi reali e descrizione di rimozione standard vs elimina tutto lo storico."""
    work, redirected_from = resolve_canonical_work_sync(db, work_id)
    cid = work.id
    exists = db.execute(
        select(UserBookTracking.id).where(UserBookTracking.user_id == user_id, UserBookTracking.work_id == cid)
    ).scalar_one_or_none()
    if exists is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Libro non presente nella tua libreria.")

    counts = _count_user_book_history(db, user_id=user_id, work_id=cid)
    requires_conf = (
        counts["logs_count"]
        + counts["sessions_count"]
        + counts["quotes_count"]
        + counts["abandoned_attempts_count"]
    ) > 0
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
        purge_history_description=(
            "Se attivi 'Elimina anche tutto lo storico', verranno cancellati definitivamente SOLO i tuoi dati "
            "su questo libro (letture, recensioni con commenti e tag, sessioni, tentativi abbandonati, citazioni e formati posseduti)."
        ),
        lists_preserved_notice=_LISTS_PRESERVED_NOTICE,
    )


def remove_book_from_library_sync(
    db: Session,
    *,
    user_id: int,
    work_id: int,
    confirm: bool = False,
    purge_history: bool = False,
    confirm_purge_history: bool = False,
) -> BookMutationResponse:
    """
    Rimuove il libro dalla libreria dell'utente.
    - `purge_history=False` (default): elimina solo `UserBookTracking` (richiede `confirm=True` se esiste storico).
    - `purge_history=True`: richiede conferma separata `confirm_purge_history=True` ed elimina solo lo storico
      dell'utente su quel libro; liste personali, catalogo comune e dati altrui restano invariati.
    """
    work, redirected_from = resolve_canonical_work_sync(db, work_id)
    cid = work.id
    acquire_user_work_lock(db, user_id=user_id, work_id=cid)
    tracking = load_tracking_for_update(db, user_id=user_id, work_id=cid)

    counts = _count_user_book_history(db, user_id=user_id, work_id=cid)
    has_history = (
        counts["logs_count"]
        + counts["sessions_count"]
        + counts["quotes_count"]
        + counts["abandoned_attempts_count"]
    ) > 0

    if purge_history:
        if not confirm_purge_history:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail={
                    "code": "PURGE_HISTORY_CONFIRMATION_REQUIRED",
                    "message": (
                        "Conferma separatamente l'eliminazione definitiva di tutto il tuo storico per questo libro "
                        "(letture, commenti e tag delle recensioni, sessioni, tentativi, citazioni e formati posseduti). "
                        f"{_LISTS_PRESERVED_NOTICE}"
                    ),
                    **counts,
                    "lists_preserved_notice": _LISTS_PRESERVED_NOTICE,
                },
            )
        user_log_ids = list(
            db.execute(
                select(UserBookLog.id).where(UserBookLog.user_id == user_id, UserBookLog.work_id == cid)
            ).scalars().all()
        )
        if user_log_ids:
            db.execute(
                delete(Interaction).where(
                    Interaction.interaction_type.in_(_BOOK_COMMENT_TYPES),
                    Interaction.reference_id.in_(user_log_ids),
                )
            )
            db.execute(delete(TrackerReviewTag).where(TrackerReviewTag.book_log_id.in_(user_log_ids)))
        db.execute(
            delete(UserBookReadingSession).where(
                UserBookReadingSession.user_id == user_id, UserBookReadingSession.work_id == cid
            )
        )
        db.execute(delete(UserBookLog).where(UserBookLog.user_id == user_id, UserBookLog.work_id == cid))
        db.execute(
            delete(BookAbandonedAttempt).where(
                BookAbandonedAttempt.user_id == user_id, BookAbandonedAttempt.work_id == cid
            )
        )
        db.execute(delete(BookQuote).where(BookQuote.user_id == user_id, BookQuote.work_id == cid))
        db.execute(
            delete(UserMediaOwnership).where(
                UserMediaOwnership.user_id == user_id,
                UserMediaOwnership.media_type == "book",
                UserMediaOwnership.book_work_id == cid,
            )
        )
        db.delete(tracking)
        db.commit()

        purged_counts = {k: v for k, v in counts.items() if k != "lists_count"}
        return BookMutationResponse(
            work_id=cid,
            redirected_from_work_id=redirected_from,
            summary_item=None,
            stats_delta=build_book_stats_delta_dict(db, user_id=user_id),
            changed=True,
            removed_from_library=True,
            purged_history=True,
            purged_counts=purged_counts,
            preserved_counts={"lists_count": counts["lists_count"]},
            lists_preserved_notice=_LISTS_PRESERVED_NOTICE,
        )

    if has_history and not confirm:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail={
                "code": "CONFIRMATION_REQUIRED",
                "message": (
                    "Questo libro ha letture, sessioni o citazioni collegate. "
                    "Conferma per rimuoverlo dalla libreria (lo storico, le liste, il catalogo e i dati altrui resteranno intatti)."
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
        stats_delta=build_book_stats_delta_dict(db, user_id=user_id),
        changed=True,
        removed_from_library=True,
        purged_history=False,
        preserved_counts=counts,
        lists_preserved_notice=_LISTS_PRESERVED_NOTICE,
    )
