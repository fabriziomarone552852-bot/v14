"""
Cleanup sicuro dei dati Libri durante l'eliminazione definitiva di un account (`purge-user`).

- Ripulisce eventuali riferimenti numerici `user_id` dentro `book_work_merge_ledger.reversal_snapshot`
  (solo su voci non ancora annullate) così un futuro `revert` Admin non incontrerà mai un utente rimosso.
- Elimina i dati personali Libri dell'utente e azzera i riferimenti `SET NULL` sul catalogo condiviso
  garantendo comportamento deterministico identico su PostgreSQL 17 e SQLite.
"""
from __future__ import annotations

import copy
from typing import Any

from sqlalchemy import delete, select, update
from sqlalchemy.orm import Session

from backend.domains.trackers.book_models import (
    BookAbandonedAttempt,
    BookCatalog,
    BookEdition,
    BookQuote,
    BookSaga,
    BookWork,
    BookWorkMergeLedger,
    BookWorkMergeProposal,
    BookWorkSaga,
    UserBookLog,
    UserBookReadingSession,
    UserBookTracking,
    UserMediaOwnership,
)
from backend.domains.trackers.models import TrackerReviewTag


def _scrub_user_id_from_snapshot(snapshot: Any, user_id: int) -> tuple[Any, bool]:
    """Rimuove le voci riferite a `user_id` da un `reversal_snapshot` JSON senza mutare il resto."""
    if not isinstance(snapshot, dict):
        return snapshot, False

    changed = False
    cleaned = copy.deepcopy(snapshot)

    for key, val in list(cleaned.items()):
        if isinstance(val, list):
            new_list = []
            for item in val:
                if isinstance(item, dict) and item.get("user_id") == user_id:
                    changed = True
                    continue
                new_list.append(item)
            if len(new_list) != len(val):
                cleaned[key] = new_list
        elif isinstance(val, dict):
            str_uid = str(user_id)
            if str_uid in val:
                del val[str_uid]
                changed = True
            if user_id in val:
                del val[user_id]
                changed = True

    return cleaned, changed


def cleanup_book_user_data_on_purge(db: Session, user_id: int) -> None:
    """Rimuove i dati personali Libri e scrubba gli snapshot di merge prima di `db.delete(user)`."""
    # 1. Scrub riferimenti numerici a `user_id` in eventuali snapshot non ancora annullati
    open_ledgers = (
        db.execute(
            select(BookWorkMergeLedger).where(BookWorkMergeLedger.reverted_at.is_(None))
        )
        .scalars()
        .all()
    )
    for ledger in open_ledgers:
        scrubbed, changed = _scrub_user_id_from_snapshot(ledger.reversal_snapshot, user_id)
        if changed:
            ledger.reversal_snapshot = scrubbed

    # 2. Azzeramento esplicito riferimenti audit/autore (ON DELETE SET NULL anche su SQLite)
    db.execute(
        update(BookWorkMergeLedger)
        .where(BookWorkMergeLedger.performed_by_user_id == user_id)
        .values(performed_by_user_id=None)
    )
    db.execute(
        update(BookWorkMergeLedger)
        .where(BookWorkMergeLedger.reverted_by_user_id == user_id)
        .values(reverted_by_user_id=None)
    )
    db.execute(
        update(BookWorkMergeProposal)
        .where(BookWorkMergeProposal.resolved_by_user_id == user_id)
        .values(resolved_by_user_id=None)
    )
    db.execute(
        update(BookWork)
        .where(BookWork.created_by_user_id == user_id)
        .values(created_by_user_id=None)
    )
    db.execute(
        update(BookEdition)
        .where(BookEdition.created_by_user_id == user_id)
        .values(created_by_user_id=None)
    )
    db.execute(
        update(BookSaga)
        .where(BookSaga.created_by_user_id == user_id)
        .values(created_by_user_id=None)
    )
    db.execute(
        update(BookWorkSaga)
        .where(BookWorkSaga.created_by_user_id == user_id)
        .values(created_by_user_id=None)
    )
    db.execute(
        update(BookCatalog)
        .where(BookCatalog.created_by_user_id == user_id)
        .values(created_by_user_id=None)
    )

    # 3. Rimozione esplicita dati personali Libri dell'utente (ON DELETE CASCADE anche su SQLite)
    db.execute(delete(TrackerReviewTag).where(TrackerReviewTag.user_id == user_id, TrackerReviewTag.book_log_id.is_not(None)))
    db.execute(delete(UserMediaOwnership).where(UserMediaOwnership.user_id == user_id))
    db.execute(delete(BookAbandonedAttempt).where(BookAbandonedAttempt.user_id == user_id))
    db.execute(delete(UserBookReadingSession).where(UserBookReadingSession.user_id == user_id))
    db.execute(delete(UserBookLog).where(UserBookLog.user_id == user_id))
    db.execute(delete(BookQuote).where(BookQuote.user_id == user_id))
    db.execute(delete(UserBookTracking).where(UserBookTracking.user_id == user_id))
