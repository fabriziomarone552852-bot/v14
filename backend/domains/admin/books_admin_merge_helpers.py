"""
Helper di lock, validazione, anteprima conteggi e serializzazione tecnica
per le operazioni Admin di unione/separazione Opere Libri (v15.10.0 Blocco 2B).
"""
from __future__ import annotations

from contextlib import ExitStack
from datetime import date, datetime, timezone
from typing import Any, Dict, Optional, Sequence, Set, Tuple

from fastapi import HTTPException, status
from sqlalchemy import func, select, text
from sqlalchemy.orm import Session

from backend.core.concurrency import KeyedThreadLocks
from backend.domains.admin.books_admin_schemas import (
    AdminBookImpactCounts,
    AdminBookMergePreviewResponse,
    AdminBookWorkBrief,
)
from backend.domains.trackers.book_models import (
    BookQuote,
    UserBookLog,
    UserBookReadingSession,
    UserBookTracking,
)
from backend.domains.trackers.book_saga_models import BookWorkSaga
from backend.domains.trackers.book_work_models import (
    BookAbandonedAttempt,
    BookEdition,
    BookWork,
)
from backend.domains.trackers.media_ownership_models import UserMediaOwnership
from backend.domains.trackers.models import MediaListItem

_admin_book_work_locks: KeyedThreadLocks[int] = KeyedThreadLocks()


def dt_iso(val: Optional[datetime]) -> Optional[str]:
    return val.isoformat() if val is not None else None


def date_iso(val: Optional[date]) -> Optional[str]:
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
        "personal_italy_release_date": date_iso(t.personal_italy_release_date),
        "current_segment_number": int(t.current_segment_number or 1),
        "segment_start_page": int(t.segment_start_page or 0),
        "segment_start_minutes": int(t.segment_start_minutes or 0),
        "prior_segments_unlogged_pages": int(t.prior_segments_unlogged_pages or 0),
        "prior_segments_unlogged_audio_minutes": int(t.prior_segments_unlogged_audio_minutes or 0),
        "started_at": dt_iso(t.started_at),
        "started_rome_date": date_iso(t.started_rome_date),
        "dropped_rome_date": date_iso(t.dropped_rome_date),
        "dropped_unlogged_pages": int(t.dropped_unlogged_pages or 0),
        "dropped_unlogged_audio_minutes": int(t.dropped_unlogged_audio_minutes or 0),
        "obtained_at": dt_iso(t.obtained_at),
        "added_at": dt_iso(t.added_at),
        "updated_at": dt_iso(t.updated_at),
    }


def copy_tracking_fields_from_source(
    tt: UserBookTracking,
    st: UserBookTracking,
    *,
    cycle_offset: int,
) -> None:
    """Copia lo stato tecnico dal tracking sorgente più recente su quello destinazione."""
    tt.edition_id = st.edition_id
    tt.status = st.status
    tt.preferred_format = st.preferred_format
    tt.is_rereading = st.is_rereading
    tt.current_cycle_number = int(st.current_cycle_number or 1) + cycle_offset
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


def tracking_recency_key(t: UserBookTracking) -> datetime:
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


def validate_merge_pair(db: Session, source_work_id: int, target_work_id: int) -> Tuple[BookWork, BookWork]:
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
    src, tgt = validate_merge_pair(db, source_work_id, target_work_id)
    return AdminBookMergePreviewResponse(
        source_work=build_work_brief(db, src),
        target_work=build_work_brief(db, tgt),
        counts=compute_merge_impact_counts(db, source_work_id, target_work_id),
    )


def max_user_cycle_on_work(db: Session, user_id: int, work_id: int) -> int:
    m1 = db.scalar(select(func.max(UserBookTracking.current_cycle_number)).where(UserBookTracking.user_id == user_id, UserBookTracking.work_id == work_id)) or 0
    m2 = db.scalar(select(func.max(UserBookLog.cycle_number)).where(UserBookLog.user_id == user_id, UserBookLog.work_id == work_id)) or 0
    m3 = db.scalar(select(func.max(UserBookReadingSession.cycle_number)).where(UserBookReadingSession.user_id == user_id, UserBookReadingSession.work_id == work_id)) or 0
    m4 = db.scalar(select(func.max(BookAbandonedAttempt.cycle_number)).where(BookAbandonedAttempt.user_id == user_id, BookAbandonedAttempt.work_id == work_id)) or 0
    return int(max(m1, m2, m3, m4))
