"""
Operazioni atomiche e concorrenti di anteprima, unione e separazione Opere Libri (v15.10.0 Blocco 2B).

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

from contextlib import ExitStack
from datetime import date, datetime, timezone
from decimal import Decimal
from typing import Any, Callable, Dict, List, Optional, Sequence, Set, Tuple

from fastapi import HTTPException, status
from sqlalchemy import func, select, text
from sqlalchemy.orm import Session

from backend.core.concurrency import KeyedThreadLocks
from backend.domains.admin.books_admin_schemas import (
    AdminBookImpactCounts,
    AdminBookMergeActionResponse,
    AdminBookMergePreviewResponse,
    AdminBookWorkBrief,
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
from backend.domains.trackers.book_text_utils import (
    extract_primary_author_norm,
    normalize_book_text,
    utf8_safe_truncate,
)
from backend.domains.trackers.book_work_models import (
    BookAbandonedAttempt,
    BookEdition,
    BookWork,
)
from backend.domains.trackers.media_ownership_models import UserMediaOwnership
from backend.domains.trackers.models import MediaListItem

_admin_book_work_locks: KeyedThreadLocks[int] = KeyedThreadLocks()


def _dt_iso(val: Optional[datetime]) -> Optional[str]:
    return val.isoformat() if val is not None else None


def _date_iso(val: Optional[date]) -> Optional[str]:
    return val.isoformat() if val is not None else None


def serialize_tracking_technical(t: UserBookTracking) -> Dict[str, Any]:
    """Serializza SOLO ID e valori tecnici minimi di `UserBookTracking` (ZERO testi personali)."""
    return {
        "id": t.id,
        "user_id": t.user_id,
        "work_id": t.work_id,
        "edition_id": t.edition_id,
        "status": t.status,
        "preferred_format": t.preferred_format,
        "is_rereading": bool(t.is_rereading),
        "current_cycle_number": int(t.current_cycle_number or 1),
        "progress_unit": t.progress_unit,
        "current_page": int(t.current_page or 0),
        "progress_percent": float(t.progress_percent or 0.0),
        "current_minutes": int(t.current_minutes or 0),
        "total_pages_override": t.total_pages_override,
        "total_minutes_override": t.total_minutes_override,
        "personal_italy_release_date": _date_iso(t.personal_italy_release_date),
        "current_segment_number": int(t.current_segment_number or 1),
        "segment_start_page": int(t.segment_start_page or 0),
        "segment_start_minutes": int(t.segment_start_minutes or 0),
        "prior_segments_unlogged_pages": int(t.prior_segments_unlogged_pages or 0),
        "prior_segments_unlogged_audio_minutes": int(t.prior_segments_unlogged_audio_minutes or 0),
        "started_at": _dt_iso(t.started_at),
        "started_rome_date": _date_iso(t.started_rome_date),
        "dropped_rome_date": _date_iso(t.dropped_rome_date),
        "dropped_unlogged_pages": int(t.dropped_unlogged_pages or 0),
        "dropped_unlogged_audio_minutes": int(t.dropped_unlogged_audio_minutes or 0),
        "obtained_at": _dt_iso(t.obtained_at),
        "added_at": _dt_iso(t.added_at),
        "updated_at": _dt_iso(t.updated_at),
    }


def _tracking_recency_key(t: UserBookTracking) -> datetime:
    dt = t.updated_at or t.added_at or datetime(1970, 1, 1, tzinfo=timezone.utc)
    return dt if dt.tzinfo is not None else dt.replace(tzinfo=timezone.utc)


def acquire_ordered_work_locks(db: Session, work_ids: Sequence[int]) -> ExitStack:
    """Acquisisce lock thread-safe + advisory lock PostgreSQL in ordine crescente (anti-deadlock)."""
    stack = ExitStack()
    ordered = sorted({int(w) for w in work_ids})
    for wid in ordered:
        stack.enter_context(_admin_book_work_locks.acquire(wid))
    bind = db.get_bind()
    if bind is not None and bind.dialect.name == "postgresql":
        for wid in ordered:
            db.execute(text("SELECT pg_advisory_xact_lock(hashtext(:k))"), {"k": f"vita_admin_work:{wid}"})
    return stack


def build_work_brief(db: Session, work: BookWork) -> AdminBookWorkBrief:
    ed_cnt = db.scalar(select(func.count(BookEdition.id)).where(BookEdition.work_id == work.id)) or 0
    return AdminBookWorkBrief(
        id=work.id,
        canonical_title=work.canonical_title,
        authors=[str(a) for a in (work.authors or [])],
        first_published_year=work.first_published_year,
        italy_release_date=work.italy_release_date,
        merged_into_work_id=work.merged_into_work_id,
        editions_count=int(ed_cnt),
    )


def _validate_merge_pair(db: Session, source_work_id: int, target_work_id: int) -> Tuple[BookWork, BookWork]:
    if source_work_id == target_work_id:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail="Non puoi unire un'Opera con se stessa.",
        )
    src = db.get(BookWork, source_work_id)
    tgt = db.get(BookWork, target_work_id)
    if src is None or tgt is None:
        raise HTTPException(status_code=404, detail="Opera sorgente o destinazione non trovata.")
    if src.merged_into_work_id is not None:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=f"L'Opera #{source_work_id} è già stata unita nell'Opera #{src.merged_into_work_id}.",
        )
    if tgt.merged_into_work_id is not None:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=f"L'Opera di destinazione #{target_work_id} è già stata unita in #{tgt.merged_into_work_id}.",
        )
    # Verifica anti-ciclo su eventuale catena già presente
    cur_id = tgt.merged_into_work_id
    seen: Set[int] = {tgt.id}
    while cur_id is not None:
        if cur_id == src.id or cur_id in seen:
            raise HTTPException(status_code=409, detail="Collegamento circolare non consentito.")
        seen.add(cur_id)
        nxt = db.get(BookWork, cur_id)
        cur_id = nxt.merged_into_work_id if nxt else None
    return src, tgt


def compute_merge_impact_counts(db: Session, source_work_id: int, target_work_id: int) -> AdminBookImpactCounts:
    src_tr = list(db.execute(select(UserBookTracking).where(UserBookTracking.work_id == source_work_id)).scalars().all())
    tgt_tr = list(db.execute(select(UserBookTracking).where(UserBookTracking.work_id == target_work_id)).scalars().all())
    src_users = {t.user_id for t in src_tr}
    tgt_users = {t.user_id for t in tgt_tr}
    overlap = src_users & tgt_users
    tgt_by_user = {t.user_id: t for t in tgt_tr}
    active_conflicts = sum(
        1
        for t in src_tr
        if t.user_id in tgt_by_user and t.status == "reading" and tgt_by_user[t.user_id].status == "reading"
    )
    return AdminBookImpactCounts(
        editions_count=int(db.scalar(select(func.count(BookEdition.id)).where(BookEdition.work_id == source_work_id)) or 0),
        users_affected=len(src_users),
        overlapping_users=len(overlap),
        active_reading_conflicts=active_conflicts,
        logs_count=int(db.scalar(select(func.count(UserBookLog.id)).where(UserBookLog.work_id == source_work_id)) or 0),
        sessions_count=int(db.scalar(select(func.count(UserBookReadingSession.id)).where(UserBookReadingSession.work_id == source_work_id)) or 0),
        abandoned_attempts_count=int(db.scalar(select(func.count(BookAbandonedAttempt.id)).where(BookAbandonedAttempt.work_id == source_work_id)) or 0),
        quotes_count=int(db.scalar(select(func.count(BookQuote.id)).where(BookQuote.work_id == source_work_id)) or 0),
        list_items_count=int(db.scalar(select(func.count(MediaListItem.id)).where(MediaListItem.book_work_id == source_work_id)) or 0),
        ownerships_count=int(db.scalar(select(func.count(UserMediaOwnership.id)).where(UserMediaOwnership.media_type == "book", UserMediaOwnership.book_work_id == source_work_id)) or 0),
        sagas_count=int(db.scalar(select(func.count(BookWorkSaga.id)).where(BookWorkSaga.work_id == source_work_id)) or 0),
    )


def preview_merge_works(db: Session, source_work_id: int, target_work_id: int) -> AdminBookMergePreviewResponse:
    """Anteprima in sola lettura con SOLI conteggi (mai testi personali o nomi liste private)."""
    src, tgt = _validate_merge_pair(db, source_work_id, target_work_id)
    return AdminBookMergePreviewResponse(
        source_work=build_work_brief(db, src),
        target_work=build_work_brief(db, tgt),
        counts=compute_merge_impact_counts(db, source_work_id, target_work_id),
    )


def _max_user_cycle_on_work(db: Session, user_id: int, work_id: int) -> int:
    m1 = db.scalar(select(func.max(UserBookTracking.current_cycle_number)).where(UserBookTracking.user_id == user_id, UserBookTracking.work_id == work_id)) or 0
    m2 = db.scalar(select(func.max(UserBookLog.cycle_number)).where(UserBookLog.user_id == user_id, UserBookLog.work_id == work_id)) or 0
    m3 = db.scalar(select(func.max(UserBookReadingSession.cycle_number)).where(UserBookReadingSession.user_id == user_id, UserBookReadingSession.work_id == work_id)) or 0
    m4 = db.scalar(select(func.max(BookAbandonedAttempt.cycle_number)).where(BookAbandonedAttempt.user_id == user_id, BookAbandonedAttempt.work_id == work_id)) or 0
    return int(max(m1, m2, m3, m4))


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
        # Verifica idempotenza sotto doppio tocco / 2 Admin contemporanei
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

        src, tgt = _validate_merge_pair(db, source_work_id, target_work_id)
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
            src_editions = list(db.execute(select(BookEdition).where(BookEdition.work_id == source_work_id)).scalars().all())
            for ed in src_editions:
                snapshot["moved_edition_ids"].append(ed.id)
                ed.work_id = target_work_id

            # 2. Calcola offset cicli per gli utenti presenti su entrambe le Opere
            src_logs = list(db.execute(select(UserBookLog).where(UserBookLog.work_id == source_work_id)).scalars().all())
            src_sessions = list(db.execute(select(UserBookReadingSession).where(UserBookReadingSession.work_id == source_work_id)).scalars().all())
            src_abandoned = list(db.execute(select(BookAbandonedAttempt).where(BookAbandonedAttempt.work_id == source_work_id)).scalars().all())
            src_trackings = list(db.execute(select(UserBookTracking).where(UserBookTracking.work_id == source_work_id)).scalars().all())
            tgt_trackings = list(db.execute(select(UserBookTracking).where(UserBookTracking.work_id == target_work_id)).scalars().all())
            tgt_tracking_by_user = {t.user_id: t for t in tgt_trackings}

            involved_users = (
                {t.user_id for t in src_trackings}
                | {l.user_id for l in src_logs}
                | {s.user_id for s in src_sessions}
                | {a.user_id for a in src_abandoned}
            )
            user_cycle_offsets: Dict[int, int] = {}
            for uid in involved_users:
                max_tgt = _max_user_cycle_on_work(db, uid, target_work_id)
                user_cycle_offsets[uid] = max_tgt if max_tgt > 0 else 0

            # 3. Sposta log, sessioni e tentativi abbandonati (MAI eliminare nulla!)
            for log in src_logs:
                old_c = int(log.cycle_number or 1)
                off = user_cycle_offsets.get(log.user_id, 0)
                snapshot["moved_logs"].append({"id": log.id, "user_id": log.user_id, "old_cycle": old_c})
                log.work_id = target_work_id
                log.cycle_number = old_c + off

            for sess in src_sessions:
                old_c = int(sess.cycle_number or 1)
                off = user_cycle_offsets.get(sess.user_id, 0)
                snapshot["moved_sessions"].append({"id": sess.id, "user_id": sess.user_id, "old_cycle": old_c})
                sess.work_id = target_work_id
                sess.cycle_number = old_c + off

            for ab in src_abandoned:
                old_c = int(ab.cycle_number or 1)
                off = user_cycle_offsets.get(ab.user_id, 0)
                snapshot["moved_abandoned"].append({"id": ab.id, "user_id": ab.user_id, "old_cycle": old_c})
                ab.work_id = target_work_id
                ab.cycle_number = old_c + off

            # 4. Gestisci UserBookTracking (sposta se unico, oppure tieni il più recente e archivia l'altro nel ledger)
            for st in src_trackings:
                tt = tgt_tracking_by_user.get(st.user_id)
                off = user_cycle_offsets.get(st.user_id, 0)
                if tt is None:
                    snapshot["moved_tracking_ids"].append({"id": st.id, "user_id": st.user_id, "old_cycle": int(st.current_cycle_number or 1)})
                    st.work_id = target_work_id
                    st.current_cycle_number = int(st.current_cycle_number or 1) + off
                else:
                    src_snap = serialize_tracking_technical(st)
                    tgt_snap = serialize_tracking_technical(tt)
                    src_wins = _tracking_recency_key(st) > _tracking_recency_key(tt)
                    if src_wins:
                        tt.edition_id = st.edition_id
                        tt.status = st.status
                        tt.preferred_format = st.preferred_format
                        tt.is_rereading = st.is_rereading
                        tt.current_cycle_number = int(st.current_cycle_number or 1) + off
                        tt.progress_unit = st.progress_unit
                        tt.current_page = st.current_page
                        tt.progress_percent = st.progress_percent
                        tt.current_minutes = st.current_minutes
                        tt.total_pages_override = st.total_pages_override
                        tt.total_minutes_override = st.total_minutes_override
                        tt.personal_italy_release_date = st.personal_italy_release_date
                        tt.current_segment_number = st.current_segment_number
                        tt.segment_start_page = st.segment_start_page
                        tt.segment_start_minutes = st.segment_start_minutes
                        tt.prior_segments_unlogged_pages = st.prior_segments_unlogged_pages
                        tt.prior_segments_unlogged_audio_minutes = st.prior_segments_unlogged_audio_minutes
                        tt.started_at = st.started_at
                        tt.started_rome_date = st.started_rome_date
                        tt.dropped_rome_date = st.dropped_rome_date
                        tt.dropped_unlogged_pages = st.dropped_unlogged_pages
                        tt.dropped_unlogged_audio_minutes = st.dropped_unlogged_audio_minutes
                        tt.obtained_at = st.obtained_at
                        tt.updated_at = st.updated_at
                    snapshot["merged_trackings"].append(
                        {
                            "user_id": st.user_id,
                            "target_tracking_id": tt.id,
                            "source_won": src_wins,
                            "source_state": src_snap,
                            "target_before": tgt_snap,
                            "target_post_merge_sig": [
                                tt.edition_id,
                                tt.status,
                                int(tt.current_cycle_number or 1),
                                int(tt.current_page or 0),
                                float(tt.progress_percent or 0.0),
                                int(tt.current_minutes or 0),
                            ],
                        }
                    )
                    db.delete(st)

            # Hook per test atomico (errore simulato a metà -> rollback completo)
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
                        {"list_id": li.list_id, "sort_order": li.sort_order, "added_at": _dt_iso(li.added_at)}
                    )
                    db.delete(li)
                else:
                    snapshot["moved_list_item_ids"].append(li.id)
                    li.book_work_id = target_work_id
                    tgt_list_ids.add(li.list_id)

            # 7. Possessi "Ce l'ho" (combina senza violare UNIQUE su user_id + work + format)
            tgt_own_map: Dict[Tuple[int, str], UserMediaOwnership] = {
                (o.user_id, o.owned_format): o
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
                key = (own.user_id, own.owned_format)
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
                            "obtained_at": _dt_iso(own.obtained_at),
                            "created_at": _dt_iso(own.created_at),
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
