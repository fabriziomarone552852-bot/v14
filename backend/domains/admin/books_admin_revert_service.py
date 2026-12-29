"""
Annullamento (revert) reversibile e conservativo delle operazioni Admin di unione e separazione
Opere Libri (v15.10.0 Blocco 2B).

Garanzie:
- Idempotente: annullare due volte la stessa voce del registro non cambia nulla (`already_reverted=True`).
- Protezione operazioni concatenate: se esistono operazioni successive non annullate collegate
  a sorgente o destinazione (es. `A -> B` seguito da `B -> C`), blocca con `409` e chiede di
  annullare prima quelle in ordine inverso.
- Conserva TUTTO ciò che è stato creato o modificato DOPO l'unione/separazione.
"""
from __future__ import annotations

from datetime import date, datetime, timezone
from decimal import Decimal
from typing import Any, Dict, Optional

from fastapi import HTTPException, status
from sqlalchemy import or_, select
from sqlalchemy.orm import Session

from backend.domains.admin.books_admin_merge_service import (
    acquire_ordered_work_locks,
    serialize_tracking_technical,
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
    BookSaga,
    BookWorkMergeLedger,
    BookWorkSaga,
)
from backend.domains.trackers.book_work_models import (
    BookAbandonedAttempt,
    BookEdition,
    BookWork,
)
from backend.domains.trackers.media_ownership_models import UserMediaOwnership
from backend.domains.trackers.models import MediaList, MediaListItem


def _parse_dt(raw: Optional[str]) -> Optional[datetime]:
    if not raw:
        return None
    try:
        dt = datetime.fromisoformat(raw)
        return dt if dt.tzinfo is not None else dt.replace(tzinfo=timezone.utc)
    except ValueError:
        return None


def _parse_date(raw: Optional[str]) -> Optional[date]:
    if not raw:
        return None
    try:
        return date.fromisoformat(raw)
    except ValueError:
        return None


def _ensure_utc(dt: Optional[datetime]) -> Optional[datetime]:
    if dt is None:
        return None
    return dt if dt.tzinfo is not None else dt.replace(tzinfo=timezone.utc)


def _apply_tracking_state(tr: UserBookTracking, state: Dict[str, Any]) -> None:
    tr.edition_id = state.get("edition_id")
    tr.status = state.get("status") or "to_read"
    tr.preferred_format = state.get("preferred_format")
    tr.is_rereading = bool(state.get("is_rereading", False))
    tr.current_cycle_number = int(state.get("current_cycle_number") or 1)
    tr.progress_unit = state.get("progress_unit") or "pages"
    tr.current_page = int(state.get("current_page") or 0)
    tr.progress_percent = float(state.get("progress_percent") or 0.0)
    tr.current_minutes = int(state.get("current_minutes") or 0)
    tr.total_pages_override = state.get("total_pages_override")
    tr.total_minutes_override = state.get("total_minutes_override")
    tr.personal_italy_release_date = _parse_date(state.get("personal_italy_release_date"))
    tr.current_segment_number = int(state.get("current_segment_number") or 1)
    tr.segment_start_page = int(state.get("segment_start_page") or 0)
    tr.segment_start_minutes = int(state.get("segment_start_minutes") or 0)
    tr.prior_segments_unlogged_pages = int(state.get("prior_segments_unlogged_pages") or 0)
    tr.prior_segments_unlogged_audio_minutes = int(state.get("prior_segments_unlogged_audio_minutes") or 0)
    tr.started_at = _parse_dt(state.get("started_at"))
    tr.started_rome_date = _parse_date(state.get("started_rome_date"))
    tr.dropped_rome_date = _parse_date(state.get("dropped_rome_date"))
    tr.dropped_unlogged_pages = int(state.get("dropped_unlogged_pages") or 0)
    tr.dropped_unlogged_audio_minutes = int(state.get("dropped_unlogged_audio_minutes") or 0)
    tr.obtained_at = _parse_dt(state.get("obtained_at"))
    if state.get("added_at"):
        tr.added_at = _parse_dt(state.get("added_at")) or tr.added_at
    tr.updated_at = _parse_dt(state.get("updated_at"))


def _check_subsequent_linked_operations(db: Session, ledger: BookWorkMergeLedger) -> None:
    involved = [wid for wid in (ledger.source_work_id, ledger.target_work_id) if wid is not None]
    if not involved:
        return
    later = db.execute(
        select(BookWorkMergeLedger)
        .where(
            BookWorkMergeLedger.id > ledger.id,
            BookWorkMergeLedger.reverted_at.is_(None),
            or_(
                BookWorkMergeLedger.source_work_id.in_(involved),
                BookWorkMergeLedger.target_work_id.in_(involved),
            ),
        )
        .order_by(BookWorkMergeLedger.id.desc())
        .limit(1)
    ).scalar_one_or_none()
    if later is not None:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=(
                f"Esistono operazioni successive collegate (registro #{later.id}, "
                f"{later.operation_type}). Annulla prima quelle in ordine inverso."
            ),
        )


def revert_merge_ledger_entry(
    db: Session,
    *,
    ledger_id: int,
    admin_user_id: int,
) -> AdminBookMergeActionResponse:
    """Annulla un'unione o una separazione conservando i dati creati/modificati dopo l'operazione."""
    ledger = db.get(BookWorkMergeLedger, ledger_id)
    if ledger is None:
        raise HTTPException(status_code=404, detail="Voce di registro non trovata.")

    lock_ids = [wid for wid in (ledger.source_work_id, ledger.target_work_id) if wid is not None]
    with acquire_ordered_work_locks(db, lock_ids):
        db.refresh(ledger)
        if ledger.reverted_at is not None:
            return AdminBookMergeActionResponse(
                ledger_id=ledger.id,
                operation_type=ledger.operation_type,
                source_work_id=ledger.source_work_id,
                target_work_id=ledger.target_work_id,
                already_reverted=True,
                counts=AdminBookImpactCounts(),
            )

        _check_subsequent_linked_operations(db, ledger)

        snap = ledger.reversal_snapshot if isinstance(ledger.reversal_snapshot, dict) else {}
        source_work_id = ledger.source_work_id or snap.get("source_work_id")
        target_work_id = ledger.target_work_id
        if source_work_id is None:
            raise HTTPException(status_code=409, detail="Opera sorgente non più disponibile per l'annullamento.")

        src_work = db.get(BookWork, source_work_id)
        tgt_work = db.get(BookWork, target_work_id)
        if src_work is None:
            raise HTTPException(status_code=409, detail="Opera sorgente eliminata: impossibile annullare.")

        performed_at_utc = _ensure_utc(ledger.performed_at) or datetime.now(timezone.utc)
        now_utc = datetime.now(timezone.utc)

        try:
            # 1. Ripristina stato delle Opere
            if ledger.operation_type == "merge_works":
                src_work.merged_into_work_id = None
                src_work.updated_at = now_utc
            elif ledger.operation_type == "split_edition" and tgt_work is not None:
                # L'Opera temporanea creata dallo split viene marcata unita nell'Opera originale
                # così eventuali dati aggiunti post-split restano accessibili senza errori FK
                tgt_work.merged_into_work_id = source_work_id
                tgt_work.updated_at = now_utc

            # 2. Riporta le edizioni spostate sull'Opera sorgente
            ed_ids = [int(eid) for eid in (snap.get("moved_edition_ids") or [])]
            for eid in ed_ids:
                ed = db.get(BookEdition, eid)
                if ed is not None and ed.work_id == target_work_id:
                    ed.work_id = source_work_id

            # 3. Riporta log, sessioni e abbandoni (ripristinando il vecchio cycle_number)
            for item in snap.get("moved_logs") or []:
                lg = db.get(UserBookLog, int(item["id"]))
                if lg is not None and lg.work_id == target_work_id:
                    lg.work_id = source_work_id
                    lg.cycle_number = int(item.get("old_cycle") or 1)

            for item in snap.get("moved_sessions") or []:
                sess = db.get(UserBookReadingSession, int(item["id"]))
                if sess is not None and sess.work_id == target_work_id:
                    sess.work_id = source_work_id
                    sess.cycle_number = int(item.get("old_cycle") or 1)

            for item in snap.get("moved_abandoned") or []:
                ab = db.get(BookAbandonedAttempt, int(item["id"]))
                if ab is not None and ab.work_id == target_work_id:
                    ab.work_id = source_work_id
                    ab.cycle_number = int(item.get("old_cycle") or 1)

            # 4. Riporta i tracking spostati (non in conflitto) e ripristina i tracking uniti
            for item in snap.get("moved_tracking_ids") or []:
                tr = db.get(UserBookTracking, int(item["id"]))
                if tr is not None and tr.work_id == target_work_id:
                    # Verifica assenza conflitto UNIQUE se nel frattempo l'utente ha creato un altro tracking
                    exists_src = db.execute(
                        select(UserBookTracking).where(
                            UserBookTracking.user_id == tr.user_id,
                            UserBookTracking.work_id == source_work_id,
                        )
                    ).scalar_one_or_none()
                    if exists_src is None:
                        tr.work_id = source_work_id
                        if "cycle_offset" in item:
                            off = int(item.get("cycle_offset") or 0)
                            tr.current_cycle_number = max(1, int(tr.current_cycle_number or 1) - off)
                        else:
                            tr.current_cycle_number = int(item.get("old_cycle") or 1)

            for item in snap.get("merged_trackings") or []:
                uid = int(item["user_id"])
                src_state = item.get("source_state") or {}
                tgt_before = item.get("target_before") or {}
                # Ricrea il tracking dell'Opera sorgente se non esiste già
                exists_src = db.execute(
                    select(UserBookTracking).where(
                        UserBookTracking.user_id == uid,
                        UserBookTracking.work_id == source_work_id,
                    )
                ).scalar_one_or_none()
                if exists_src is None and src_state:
                    restored = UserBookTracking(user_id=uid, book_id=None, work_id=source_work_id)
                    _apply_tracking_state(restored, src_state)
                    db.add(restored)

                # Se il tracking sorgente aveva sovrascritto quello destinazione E quest'ultimo
                # NON è stato modificato dall'utente dopo l'unione, ripristina il target precedente
                if item.get("source_won") and item.get("target_tracking_id"):
                    tt = db.get(UserBookTracking, int(item["target_tracking_id"]))
                    if tt is not None and tgt_before:
                        post_tech = item.get("target_post_merge_tech")
                        if isinstance(post_tech, dict):
                            cur_tech = serialize_tracking_technical(tt)
                            cur_tech.pop("updated_at", None)
                            tt_upd = _ensure_utc(tt.updated_at)
                            modified_after = (cur_tech != post_tech) or (
                                tt_upd is not None and tt_upd > performed_at_utc
                            )
                        else:
                            post_sig = item.get("target_post_merge_sig")
                            cur_sig = [
                                tt.edition_id,
                                tt.status,
                                int(tt.current_cycle_number or 1),
                                int(tt.current_page or 0),
                                float(tt.progress_percent or 0.0),
                                int(tt.current_minutes or 0),
                            ]
                            if post_sig is not None:
                                modified_after = cur_sig != post_sig
                            else:
                                tt_upd = _ensure_utc(tt.updated_at)
                                modified_after = tt_upd is not None and tt_upd > performed_at_utc
                        if not modified_after:
                            _apply_tracking_state(tt, tgt_before)

            # 5. Riporta citazioni
            for item in snap.get("moved_quote_ids") or []:
                q = db.get(BookQuote, int(item["id"]))
                if q is not None and q.work_id == target_work_id:
                    q.work_id = source_work_id

            # 6. Riporta elementi liste + ricrea quelli deduplicati
            for li_id in snap.get("moved_list_item_ids") or []:
                li = db.get(MediaListItem, int(li_id))
                if li is not None and li.book_work_id == target_work_id:
                    li.book_work_id = source_work_id

            for dup_li in snap.get("deduped_list_items") or []:
                lid = int(dup_li["list_id"])
                if db.get(MediaList, lid) is None:
                    continue
                already = db.execute(
                    select(MediaListItem).where(
                        MediaListItem.list_id == lid,
                        MediaListItem.book_work_id == source_work_id,
                    )
                ).scalar_one_or_none()
                if already is None:
                    db.add(
                        MediaListItem(
                            list_id=lid,
                            media_type="book",
                            book_id=None,
                            book_work_id=source_work_id,
                            sort_order=int(dup_li.get("sort_order") or 0),
                            added_at=_parse_dt(dup_li.get("added_at")) or now_utc,
                        )
                    )

            # 7. Riporta possessi + separa quelli combinati
            for item in snap.get("moved_ownership_ids") or []:
                own = db.get(UserMediaOwnership, int(item["id"]))
                if own is not None and own.book_work_id == target_work_id:
                    own.book_work_id = source_work_id

            for comb in snap.get("combined_ownerships") or []:
                uid = int(comb["user_id"])
                fmt = str(comb["owned_format"])
                added = int(comb.get("added_copies") or 1)
                tgt_own = db.get(UserMediaOwnership, int(comb["target_ownership_id"]))
                if tgt_own is not None:
                    tgt_own.copies_count = max(1, int(tgt_own.copies_count or 1) - added)
                already_own = db.execute(
                    select(UserMediaOwnership).where(
                        UserMediaOwnership.user_id == uid,
                        UserMediaOwnership.media_type == "book",
                        UserMediaOwnership.book_work_id == source_work_id,
                        UserMediaOwnership.owned_format == fmt,
                    )
                ).scalar_one_or_none()
                if already_own is None:
                    db.add(
                        UserMediaOwnership(
                            user_id=uid,
                            media_type="book",
                            book_work_id=source_work_id,
                            book_edition_id=comb.get("book_edition_id"),
                            owned_format=fmt,
                            copies_count=added,
                            obtained_at=_parse_dt(comb.get("obtained_at")) or now_utc,
                            created_at=_parse_dt(comb.get("created_at")) or now_utc,
                        )
                    )

            # 8. Riporta saghe + ricrea i link deduplicati
            for sl_id in snap.get("moved_saga_link_ids") or []:
                sl = db.get(BookWorkSaga, int(sl_id))
                if sl is not None and sl.work_id == target_work_id:
                    sl.work_id = source_work_id

            for dup_sl in snap.get("deduped_saga_links") or []:
                sid = int(dup_sl["saga_id"])
                if db.get(BookSaga, sid) is None:
                    continue
                already_sl = db.execute(
                    select(BookWorkSaga).where(
                        BookWorkSaga.saga_id == sid,
                        BookWorkSaga.work_id == source_work_id,
                    )
                ).scalar_one_or_none()
                if already_sl is None:
                    pos_raw = dup_sl.get("position")
                    db.add(
                        BookWorkSaga(
                            saga_id=sid,
                            work_id=source_work_id,
                            position=Decimal(pos_raw) if pos_raw is not None else None,
                            position_label=dup_sl.get("position_label"),
                            created_by_user_id=dup_sl.get("created_by_user_id"),
                        )
                    )

            ledger.reverted_at = now_utc
            ledger.reverted_by_user_id = admin_user_id
            db.commit()
        except HTTPException:
            db.rollback()
            raise
        except Exception:
            db.rollback()
            raise

        counts = AdminBookImpactCounts(
            editions_count=len(ed_ids),
            logs_count=len(snap.get("moved_logs") or []),
            sessions_count=len(snap.get("moved_sessions") or []),
            abandoned_attempts_count=len(snap.get("moved_abandoned") or []),
            quotes_count=len(snap.get("moved_quote_ids") or []),
            list_items_count=len(snap.get("moved_list_item_ids") or []) + len(snap.get("deduped_list_items") or []),
            ownerships_count=len(snap.get("moved_ownership_ids") or []) + len(snap.get("combined_ownerships") or []),
            sagas_count=len(snap.get("moved_saga_link_ids") or []) + len(snap.get("deduped_saga_links") or []),
        )
        return AdminBookMergeActionResponse(
            ledger_id=ledger.id,
            operation_type=ledger.operation_type,
            source_work_id=source_work_id,
            target_work_id=target_work_id,
            already_reverted=False,
            counts=counts,
        )
