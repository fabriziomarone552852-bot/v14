"""
Operazioni atomiche e concorrenti di unione Opere Libri (v15.10.0 Blocco 2B).

Garanzie:
- Lock per chiave (`KeyedThreadLocks`) + `pg_advisory_xact_lock` ordinato su PostgreSQL:
  due Admin simultanei o doppio tocco non corrompono mai lo stato.
- Transazione unica: un errore a metà fa rollback integrale (nessuna modifica parziale).
- Nessuna lettura, recensione, sessione, citazione o tentativo abbandonato viene mai eliminata;
  i cicli in conflitto sullo stesso utente vengono rinumerati insieme a sessioni/letture/abbandoni;
  due letture in corso restano in cicli separati (le pagine non si sommano mai per errore).
- `reversal_snapshot` salva SOLO ID interi e campi tecnici minimi (ZERO testi personali).
"""
from __future__ import annotations

from datetime import datetime, timezone
from typing import Any, Callable, Dict, Optional, Tuple

from fastapi import HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session

from backend.domains.admin.books_admin_merge_helpers import (
    acquire_ordered_work_locks,
    build_work_brief,
    compute_merge_impact_counts,
    copy_tracking_fields_from_source,
    dt_iso,
    max_user_cycle_on_work,
    preview_merge_works,
    serialize_tracking_technical,
    tracking_recency_key,
    validate_merge_pair,
)
from backend.domains.admin.books_admin_schemas import (
    AdminBookImpactCounts,
    AdminBookMergeActionResponse,
)
from backend.domains.trackers.book_models import (
    BookQuote,
    UserBookLog,
    UserBookReadingSession,
    UserBookTracking,
)
from backend.domains.trackers.book_saga_models import (
    BookWorkMergeLedger,
    BookWorkMergeProposal,
    BookWorkSaga,
)
from backend.domains.trackers.book_work_models import (
    BookAbandonedAttempt,
    BookEdition,
    BookWork,
)
from backend.domains.trackers.media_ownership_models import UserMediaOwnership
from backend.domains.trackers.models import MediaListItem

__all__ = [
    "acquire_ordered_work_locks",
    "build_work_brief",
    "compute_merge_impact_counts",
    "merge_book_works",
    "preview_merge_works",
    "serialize_tracking_technical",
]


def merge_book_works(
    db: Session,
    *,
    source_work_id: int,
    target_work_id: int,
    admin_user_id: int,
    _fail_after_step_for_test: Optional[Callable[[], None]] = None,
) -> AdminBookMergeActionResponse:
    """Unisce `source_work_id` dentro `target_work_id` in un'unica transazione atomica reversibile."""
    with acquire_ordered_work_locks(db, [source_work_id, target_work_id]):
        src_check = db.get(BookWork, source_work_id)
        if src_check is not None and src_check.merged_into_work_id == target_work_id:
            existing_ledger = db.execute(
                select(BookWorkMergeLedger)
                .where(
                    BookWorkMergeLedger.operation_type == "merge_works",
                    BookWorkMergeLedger.source_work_id == source_work_id,
                    BookWorkMergeLedger.target_work_id == target_work_id,
                    BookWorkMergeLedger.reverted_at.is_(None),
                )
                .order_by(BookWorkMergeLedger.id.desc())
                .limit(1)
            ).scalar_one_or_none()
            if existing_ledger is not None:
                return AdminBookMergeActionResponse(
                    ledger_id=existing_ledger.id,
                    operation_type="merge_works",
                    source_work_id=source_work_id,
                    target_work_id=target_work_id,
                    already_merged=True,
                    counts=AdminBookImpactCounts(),
                )

        src, _ = validate_merge_pair(db, source_work_id, target_work_id)
        counts = compute_merge_impact_counts(db, source_work_id, target_work_id)
        now_utc = datetime.now(timezone.utc)

        snapshot: Dict[str, Any] = {
            "source_work_id": source_work_id,
            "target_work_id": target_work_id,
            "moved_edition_ids": [],
            "moved_tracking_ids": [],
            "merged_trackings": [],
            "moved_logs": [],
            "moved_sessions": [],
            "moved_abandoned": [],
            "moved_quote_ids": [],
            "moved_list_item_ids": [],
            "deduped_list_items": [],
            "moved_ownership_ids": [],
            "combined_ownerships": [],
            "moved_saga_link_ids": [],
            "deduped_saga_links": [],
        }

        try:
            # 1. Sposta edizioni
            for ed in db.execute(select(BookEdition).where(BookEdition.work_id == source_work_id)).scalars().all():
                snapshot["moved_edition_ids"].append(ed.id)
                ed.work_id = target_work_id

            # 2. Calcola offset cicli per gli utenti presenti su entrambe le Opere
            src_logs = list(db.execute(select(UserBookLog).where(UserBookLog.work_id == source_work_id)).scalars().all())
            src_sessions = list(db.execute(select(UserBookReadingSession).where(UserBookReadingSession.work_id == source_work_id)).scalars().all())
            src_abandoned = list(db.execute(select(BookAbandonedAttempt).where(BookAbandonedAttempt.work_id == source_work_id)).scalars().all())
            src_trackings = list(db.execute(select(UserBookTracking).where(UserBookTracking.work_id == source_work_id)).scalars().all())
            tgt_tracking_by_user = {
                t.user_id: t
                for t in db.execute(select(UserBookTracking).where(UserBookTracking.work_id == target_work_id)).scalars().all()
            }

            involved_users = (
                {t.user_id for t in src_trackings}
                | {l.user_id for l in src_logs}
                | {s.user_id for s in src_sessions}
                | {a.user_id for a in src_abandoned}
            )
            user_cycle_offsets = {uid: max_user_cycle_on_work(db, uid, target_work_id) for uid in involved_users}

            # 3. Sposta log, sessioni e tentativi abbandonati (MAI eliminare nulla!)
            for log in src_logs:
                old_c = int(log.cycle_number or 1)
                snapshot["moved_logs"].append({"id": log.id, "user_id": log.user_id, "old_cycle": old_c})
                log.work_id = target_work_id
                log.cycle_number = old_c + user_cycle_offsets.get(log.user_id, 0)

            for sess in src_sessions:
                old_c = int(sess.cycle_number or 1)
                snapshot["moved_sessions"].append({"id": sess.id, "user_id": sess.user_id, "old_cycle": old_c})
                sess.work_id = target_work_id
                sess.cycle_number = old_c + user_cycle_offsets.get(sess.user_id, 0)

            for ab in src_abandoned:
                old_c = int(ab.cycle_number or 1)
                snapshot["moved_abandoned"].append({"id": ab.id, "user_id": ab.user_id, "old_cycle": old_c})
                ab.work_id = target_work_id
                ab.cycle_number = old_c + user_cycle_offsets.get(ab.user_id, 0)

            # 4. Gestisci UserBookTracking (unico vs sovrapposto con archiviazione stato nel ledger)
            for st in src_trackings:
                tt = tgt_tracking_by_user.get(st.user_id)
                off = user_cycle_offsets.get(st.user_id, 0)
                if tt is None:
                    snapshot["moved_tracking_ids"].append(
                        {"id": st.id, "user_id": st.user_id, "old_cycle": int(st.current_cycle_number or 1), "cycle_offset": off}
                    )
                    st.work_id = target_work_id
                    st.current_cycle_number = int(st.current_cycle_number or 1) + off
                else:
                    src_snap = serialize_tracking_technical(st)
                    tgt_snap = serialize_tracking_technical(tt)
                    src_wins = tracking_recency_key(st) > tracking_recency_key(tt)
                    if src_wins:
                        copy_tracking_fields_from_source(tt, st, cycle_offset=off)
                    post_tech = serialize_tracking_technical(tt)
                    post_tech.pop("updated_at", None)
                    snapshot["merged_trackings"].append(
                        {
                            "user_id": st.user_id,
                            "target_tracking_id": tt.id,
                            "source_won": src_wins,
                            "source_state": src_snap,
                            "target_before": tgt_snap,
                            "target_post_merge_tech": post_tech,
                        }
                    )
                    db.delete(st)

            if _fail_after_step_for_test is not None:
                _fail_after_step_for_test()

            # 5. Citazioni (solo ID nello snapshot, MAI testi!)
            for q in db.execute(select(BookQuote).where(BookQuote.work_id == source_work_id)).scalars().all():
                snapshot["moved_quote_ids"].append({"id": q.id, "user_id": q.user_id})
                q.work_id = target_work_id

            # 6. Liste media (combina senza violare UNIQUE su list_id + book_work_id)
            tgt_list_ids = set(
                db.execute(select(MediaListItem.list_id).where(MediaListItem.book_work_id == target_work_id)).scalars().all()
            )
            for li in db.execute(select(MediaListItem).where(MediaListItem.book_work_id == source_work_id)).scalars().all():
                if li.list_id in tgt_list_ids:
                    snapshot["deduped_list_items"].append(
                        {"list_id": li.list_id, "sort_order": li.sort_order, "added_at": dt_iso(li.added_at)}
                    )
                    db.delete(li)
                else:
                    snapshot["moved_list_item_ids"].append(li.id)
                    li.book_work_id = target_work_id
                    tgt_list_ids.add(li.list_id)

            # 7. Possessi "Ce l'ho" (combina solo se stesso (user, format, edition_id): 2 edizioni diverse restano distinte!)
            tgt_own_map: Dict[Tuple[int, str, Optional[int]], UserMediaOwnership] = {
                (o.user_id, o.owned_format, o.book_edition_id): o
                for o in db.execute(
                    select(UserMediaOwnership).where(
                        UserMediaOwnership.media_type == "book",
                        UserMediaOwnership.book_work_id == target_work_id,
                    )
                ).scalars().all()
            }
            for own in db.execute(
                select(UserMediaOwnership).where(
                    UserMediaOwnership.media_type == "book",
                    UserMediaOwnership.book_work_id == source_work_id,
                )
            ).scalars().all():
                key = (own.user_id, own.owned_format, own.book_edition_id)
                existing_own = tgt_own_map.get(key)
                if existing_own is not None:
                    added_copies = int(own.copies_count or 1)
                    existing_own.copies_count = int(existing_own.copies_count or 1) + added_copies
                    snapshot["combined_ownerships"].append(
                        {
                            "user_id": own.user_id,
                            "target_ownership_id": existing_own.id,
                            "book_edition_id": own.book_edition_id,
                            "owned_format": own.owned_format,
                            "added_copies": added_copies,
                            "obtained_at": dt_iso(own.obtained_at),
                            "created_at": dt_iso(own.created_at),
                        }
                    )
                    db.delete(own)
                else:
                    snapshot["moved_ownership_ids"].append({"id": own.id, "user_id": own.user_id})
                    own.book_work_id = target_work_id
                    tgt_own_map[key] = own

            # 8. Saghe N:M (combina senza violare UNIQUE su saga_id + work_id)
            tgt_saga_ids = set(
                db.execute(select(BookWorkSaga.saga_id).where(BookWorkSaga.work_id == target_work_id)).scalars().all()
            )
            for sl in db.execute(select(BookWorkSaga).where(BookWorkSaga.work_id == source_work_id)).scalars().all():
                if sl.saga_id in tgt_saga_ids:
                    snapshot["deduped_saga_links"].append(
                        {
                            "saga_id": sl.saga_id,
                            "position": str(sl.position) if sl.position is not None else None,
                            "position_label": sl.position_label,
                            "created_by_user_id": sl.created_by_user_id,
                        }
                    )
                    db.delete(sl)
                else:
                    snapshot["moved_saga_link_ids"].append(sl.id)
                    sl.work_id = target_work_id
                    tgt_saga_ids.add(sl.saga_id)

            # 9. Marca l'Opera sorgente come unita e chiudi eventuali proposte pending tra le due
            src.merged_into_work_id = target_work_id
            src.updated_at = now_utc
            left_id, right_id = (source_work_id, target_work_id) if source_work_id < target_work_id else (target_work_id, source_work_id)
            prop = db.execute(
                select(BookWorkMergeProposal).where(
                    BookWorkMergeProposal.left_work_id == left_id,
                    BookWorkMergeProposal.right_work_id == right_id,
                )
            ).scalar_one_or_none()
            if prop is not None and prop.status == "pending":
                prop.status = "approved"
                prop.resolved_by_user_id = admin_user_id
                prop.resolved_at = now_utc

            ledger = BookWorkMergeLedger(
                operation_type="merge_works",
                target_work_id=target_work_id,
                source_work_id=source_work_id,
                affected_edition_ids=list(snapshot["moved_edition_ids"]),
                reversal_snapshot=snapshot,
                performed_by_user_id=admin_user_id,
                performed_at=now_utc,
            )
            db.add(ledger)
            db.flush()
            db.commit()
        except HTTPException:
            db.rollback()
            raise
        except Exception:
            db.rollback()
            raise

        return AdminBookMergeActionResponse(
            ledger_id=ledger.id,
            operation_type="merge_works",
            source_work_id=source_work_id,
            target_work_id=target_work_id,
            already_merged=False,
            counts=counts,
        )
