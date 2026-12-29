"""
Servizi transazionali per modifica ed eliminazione sessioni di lettura (`UserBookReadingSession`)
con ricalcolo esatto dei residui e segnalazione `position_mismatch` — Blocco 4B-E.
Anteprima e rimozione libro dalla libreria delegate (e re-esportate) da `book_remove_service.py`.
"""
from __future__ import annotations

from datetime import datetime, timezone
from typing import Optional, Tuple

from fastapi import HTTPException, status
from sqlalchemy import desc, select
from sqlalchemy.orm import Session

from backend.domains.trackers.book_models import (
    UserBookLog,
    UserBookReadingSession,
    UserBookTracking,
)
from backend.domains.trackers.book_progress_helpers import (
    acquire_user_work_lock,
    build_log_detail_item,
    build_session_page_item,
    compute_current_segment_unlogged,
    load_edition_for_work,
    resolve_effective_format_and_totals,
    resolve_rome_session_timestamp,
    sum_cycle_logged,
    sum_segment_logged,
)
from backend.domains.trackers.book_progress_schemas import (
    BookMutationResponse,
    BookSessionUpdateRequest,
)
from backend.domains.trackers.book_remove_service import (
    preview_remove_book_sync,
    remove_book_from_library_sync,
)
from backend.domains.trackers.book_stats_calendar_service import build_book_stats_delta_dict
from backend.domains.trackers.book_summary_service import get_user_book_summary_item_sync
from backend.domains.trackers.book_work_models import BookAbandonedAttempt

__all__ = [
    "delete_book_session_sync",
    "preview_remove_book_sync",
    "remove_book_from_library_sync",
    "update_book_session_sync",
]


def _reconcile_after_session_change(
    db: Session,
    *,
    user_id: int,
    work_id: int,
    cycle_number: int,
    segment_number: int,
    reading_log_id: Optional[int],
    old_pages_read: int,
    new_pages_read: int,
    old_audio_mins: int,
    new_audio_mins: int,
    old_cycle_logged_pages: int,
    old_cycle_logged_mins: int,
    ref_now: datetime,
) -> Tuple[Optional[UserBookLog], bool, Optional[str]]:
    """Ricalcola i residui collegati dopo una modifica/eliminazione sessione senza spostare la posizione attuale."""
    tracking = db.execute(
        select(UserBookTracking).where(UserBookTracking.user_id == user_id, UserBookTracking.work_id == work_id)
    ).scalar_one_or_none()

    if reading_log_id is not None:
        log = db.execute(
            select(UserBookLog).where(UserBookLog.id == reading_log_id, UserBookLog.user_id == user_id)
        ).scalar_one_or_none()
        if log is not None:
            sess_cnt, new_logged_p, new_logged_m, _ = sum_cycle_logged(
                db, user_id=user_id, work_id=work_id, cycle_number=cycle_number
            )
            edition = load_edition_for_work(db, work_id=work_id, edition_id=log.edition_id) if log.edition_id else None
            eff_pages = (
                (tracking.total_pages_override if tracking and tracking.edition_id == log.edition_id else None)
                or (edition.page_count if edition and edition.page_count and edition.page_count > 0 else None)
            )
            eff_mins = (
                (tracking.total_minutes_override if tracking and tracking.edition_id == log.edition_id else None)
                or (edition.audio_duration_minutes if edition and edition.audio_duration_minutes and edition.audio_duration_minutes > 0 else None)
            )
            fmt = log.reading_format or "paper"

            prior_total_p = old_cycle_logged_pages + int(log.residual_pages or 0)
            prior_total_m = old_cycle_logged_mins + int(log.residual_audio_minutes or 0)

            if fmt == "audiobook":
                if eff_mins is not None or (prior_total_m > 0 and int(log.residual_audio_minutes or 0) > 0):
                    target_m = prior_total_m if prior_total_m > 0 else int(eff_mins or 0)
                    log.residual_audio_minutes = max(0, target_m - new_logged_m)
                else:
                    log.residual_audio_minutes = max(0, int(log.residual_audio_minutes or 0) - max(0, new_audio_mins - old_audio_mins))
                if prior_total_p > 0:
                    log.residual_pages = max(0, prior_total_p - new_logged_p)
            else:
                if eff_pages is not None or (prior_total_p > 0 and int(log.residual_pages or 0) > 0):
                    target_p = prior_total_p if prior_total_p > 0 else int(eff_pages or 0)
                    log.residual_pages = max(0, target_p - new_logged_p)
                else:
                    log.residual_pages = max(0, int(log.residual_pages or 0) - max(0, new_pages_read - old_pages_read))
                if prior_total_m > 0:
                    log.residual_audio_minutes = max(0, prior_total_m - new_logged_m)

            log.has_reading_sessions = sess_cnt > 0
            log.updated_at = ref_now
            return log, False, None

    attempt = db.execute(
        select(BookAbandonedAttempt).where(
            BookAbandonedAttempt.user_id == user_id,
            BookAbandonedAttempt.work_id == work_id,
            BookAbandonedAttempt.cycle_number == cycle_number,
        )
    ).scalar_one_or_none()
    if attempt is not None:
        prior_att_p = old_cycle_logged_pages + int(attempt.unlogged_pages or 0)
        prior_att_m = old_cycle_logged_mins + int(attempt.unlogged_audio_minutes or 0)
        _, new_logged_p, new_logged_m, _ = sum_cycle_logged(
            db, user_id=user_id, work_id=work_id, cycle_number=cycle_number
        )
        attempt.unlogged_pages = max(0, prior_att_p - new_logged_p)
        attempt.unlogged_audio_minutes = max(0, prior_att_m - new_logged_m)
        return None, False, None

    if tracking is None or int(tracking.current_cycle_number or 1) != cycle_number:
        return None, False, None

    if segment_number < int(tracking.current_segment_number or 1):
        tracking.prior_segments_unlogged_pages = max(
            0, int(tracking.prior_segments_unlogged_pages or 0) + (old_pages_read - new_pages_read)
        )
        tracking.prior_segments_unlogged_audio_minutes = max(
            0, int(tracking.prior_segments_unlogged_audio_minutes or 0) + (old_audio_mins - new_audio_mins)
        )

    if tracking.status == "dropped":
        ed = load_edition_for_work(db, work_id=work_id, edition_id=tracking.edition_id) if tracking.edition_id else None
        eff_fmt, _, _ = resolve_effective_format_and_totals(tracking, ed)
        logged_seg_p, logged_seg_m = sum_segment_logged(
            db, user_id=user_id, work_id=work_id, cycle_number=cycle_number, segment_number=int(tracking.current_segment_number or 1)
        )
        unlogged_p, unlogged_m = compute_current_segment_unlogged(
            tracking, effective_format=eff_fmt, logged_seg_pages=logged_seg_p, logged_seg_mins=logged_seg_m
        )
        tracking.dropped_unlogged_pages = int(tracking.prior_segments_unlogged_pages or 0) + unlogged_p
        tracking.dropped_unlogged_audio_minutes = int(tracking.prior_segments_unlogged_audio_minutes or 0) + unlogged_m
        tracking.updated_at = ref_now
        return None, False, None

    mismatch, mismatch_detail = False, None
    if tracking.status in ("reading", "on_hold") and segment_number == int(tracking.current_segment_number or 1):
        latest_seg_sess = db.execute(
            select(UserBookReadingSession)
            .where(
                UserBookReadingSession.user_id == user_id,
                UserBookReadingSession.work_id == work_id,
                UserBookReadingSession.cycle_number == cycle_number,
                UserBookReadingSession.segment_number == segment_number,
            )
            .order_by(desc(UserBookReadingSession.session_date), desc(UserBookReadingSession.id))
        ).scalars().first()
        ed = load_edition_for_work(db, work_id=work_id, edition_id=tracking.edition_id) if tracking.edition_id else None
        eff_fmt, _, _ = resolve_effective_format_and_totals(tracking, ed)

        if eff_fmt == "audiobook":
            expected_m = latest_seg_sess.to_minutes if (latest_seg_sess and latest_seg_sess.to_minutes is not None) else int(tracking.segment_start_minutes or 0)
            if int(tracking.current_minutes or 0) != int(expected_m):
                mismatch = True
                mismatch_detail = (
                    f"La posizione attuale ({tracking.current_minutes} min) non coincide più con le sessioni "
                    f"(ultimo punto registrato: {expected_m} min). Puoi aggiornarla manualmente se vuoi."
                )
        else:
            expected_p = latest_seg_sess.to_page if (latest_seg_sess and latest_seg_sess.to_page is not None) else int(tracking.segment_start_page or 0)
            if int(tracking.current_page or 0) != int(expected_p):
                mismatch = True
                mismatch_detail = (
                    f"La posizione attuale (pag. {tracking.current_page}) non coincide più con le sessioni "
                    f"(ultimo punto registrato: pag. {expected_p}). Puoi aggiornarla manualmente se vuoi."
                )

    return None, mismatch, mismatch_detail


def update_book_session_sync(
    db: Session,
    *,
    user_id: int,
    session_id: int,
    payload: BookSessionUpdateRequest,
    now_utc: Optional[datetime] = None,
) -> BookMutationResponse:
    """Modifica una sessione di lettura esistente, ricalcola residui e segnala eventuale `position_mismatch`."""
    ref_now = now_utc or datetime.now(timezone.utc)
    sess = db.execute(select(UserBookReadingSession).where(UserBookReadingSession.id == session_id)).scalar_one_or_none()
    if sess is None or sess.work_id is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Sessione di lettura non trovata.")
    if sess.user_id != user_id:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Non puoi modificare le sessioni di un altro utente.")

    cid, cycle_num, seg_num = int(sess.work_id), int(sess.cycle_number or 1), int(sess.segment_number or 1)
    acquire_user_work_lock(db, user_id=user_id, work_id=cid)

    _, old_cycle_p, old_cycle_m, _ = sum_cycle_logged(db, user_id=user_id, work_id=cid, cycle_number=cycle_num)
    old_pages, old_mins = int(sess.pages_read or 0), int(sess.audio_minutes_delta or 0)
    fields = payload.model_fields_set

    if "session_date" in fields or "session_rome_date" in fields:
        dt_utc, rome_d, rome_h = resolve_rome_session_timestamp(
            session_date=payload.session_date, session_rome_date=payload.session_rome_date, now_utc=ref_now
        )
        if sess.reading_log_id is not None:
            linked_log = db.execute(select(UserBookLog).where(UserBookLog.id == sess.reading_log_id)).scalar_one_or_none()
            if linked_log and linked_log.finished_date_precision == "day" and linked_log.finished_rome_date and rome_d > linked_log.finished_rome_date:
                raise HTTPException(
                    status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                    detail="La data della sessione non può essere successiva alla data di fine della lettura collegata.",
                )
        sess.session_date, sess.session_rome_date, sess.session_rome_hour = dt_utc, rome_d, rome_h

    if sess.reading_format == "audiobook":
        if "pages_read" in fields and (payload.pages_read or 0) > 0:
            raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail="Una sessione di audiolibro non può avere pagine lette.")
        if "from_minutes" in fields:
            sess.from_minutes = payload.from_minutes
        if "to_minutes" in fields:
            sess.to_minutes = payload.to_minutes
        if "audio_minutes_delta" in fields and payload.audio_minutes_delta is not None:
            sess.audio_minutes_delta = int(payload.audio_minutes_delta)
        elif ("from_minutes" in fields or "to_minutes" in fields) and sess.from_minutes is not None and sess.to_minutes is not None:
            if sess.to_minutes < sess.from_minutes:
                raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail="Il minuto finale non può essere inferiore a quello iniziale.")
            sess.audio_minutes_delta = int(sess.to_minutes - sess.from_minutes)
    else:
        if "audio_minutes_delta" in fields and (payload.audio_minutes_delta or 0) > 0:
            raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail="I minuti audio sono validi solo per gli audiolibri.")
        if "from_page" in fields:
            sess.from_page = payload.from_page
        if "to_page" in fields:
            sess.to_page = payload.to_page
        if "pages_read" in fields and payload.pages_read is not None:
            sess.pages_read = int(payload.pages_read)
        elif ("from_page" in fields or "to_page" in fields) and sess.from_page is not None and sess.to_page is not None:
            if sess.to_page < sess.from_page:
                raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail="La pagina finale non può essere inferiore a quella iniziale.")
            sess.pages_read = int(sess.to_page - sess.from_page)

    if "from_percent" in fields:
        sess.from_percent = payload.from_percent
    if "to_percent" in fields:
        sess.to_percent = payload.to_percent
    if sess.from_percent is not None and sess.to_percent is not None:
        if sess.to_percent < sess.from_percent:
            raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail="La percentuale finale non può essere inferiore a quella iniziale.")
        sess.percent_delta = round(float(sess.to_percent - sess.from_percent), 2)

    if "duration_minutes" in fields:
        sess.duration_minutes = payload.duration_minutes
    if "note" in fields:
        sess.note = payload.note.strip() if payload.note and payload.note.strip() else None

    db.flush()
    updated_log, mismatch, mismatch_detail = _reconcile_after_session_change(
        db,
        user_id=user_id,
        work_id=cid,
        cycle_number=cycle_num,
        segment_number=seg_num,
        reading_log_id=sess.reading_log_id,
        old_pages_read=old_pages,
        new_pages_read=int(sess.pages_read or 0),
        old_audio_mins=old_mins,
        new_audio_mins=int(sess.audio_minutes_delta or 0),
        old_cycle_logged_pages=old_cycle_p,
        old_cycle_logged_mins=old_cycle_m,
        ref_now=ref_now,
    )
    db.commit()
    db.refresh(sess)

    return BookMutationResponse(
        work_id=cid,
        summary_item=get_user_book_summary_item_sync(db, user_id=user_id, work_id=cid),
        session=build_session_page_item(sess),
        log=build_log_detail_item(db, updated_log) if updated_log is not None else None,
        stats_delta=build_book_stats_delta_dict(db, user_id=user_id, now_utc=ref_now),
        changed=True,
        position_mismatch=mismatch,
        position_mismatch_detail=mismatch_detail,
    )


def delete_book_session_sync(
    db: Session,
    *,
    user_id: int,
    session_id: int,
    now_utc: Optional[datetime] = None,
) -> BookMutationResponse:
    """Elimina una sessione di lettura, ricalcola residui e segnala eventuale `position_mismatch`."""
    ref_now = now_utc or datetime.now(timezone.utc)
    sess = db.execute(select(UserBookReadingSession).where(UserBookReadingSession.id == session_id)).scalar_one_or_none()
    if sess is None or sess.work_id is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Sessione di lettura non trovata.")
    if sess.user_id != user_id:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Non puoi eliminare le sessioni di un altro utente.")

    cid, cycle_num, seg_num = int(sess.work_id), int(sess.cycle_number or 1), int(sess.segment_number or 1)
    linked_log_id = sess.reading_log_id
    old_pages, old_mins = int(sess.pages_read or 0), int(sess.audio_minutes_delta or 0)

    acquire_user_work_lock(db, user_id=user_id, work_id=cid)
    _, old_cycle_p, old_cycle_m, _ = sum_cycle_logged(db, user_id=user_id, work_id=cid, cycle_number=cycle_num)

    db.delete(sess)
    db.flush()

    updated_log, mismatch, mismatch_detail = _reconcile_after_session_change(
        db,
        user_id=user_id,
        work_id=cid,
        cycle_number=cycle_num,
        segment_number=seg_num,
        reading_log_id=linked_log_id,
        old_pages_read=old_pages,
        new_pages_read=0,
        old_audio_mins=old_mins,
        new_audio_mins=0,
        old_cycle_logged_pages=old_cycle_p,
        old_cycle_logged_mins=old_cycle_m,
        ref_now=ref_now,
    )
    db.commit()

    return BookMutationResponse(
        work_id=cid,
        summary_item=get_user_book_summary_item_sync(db, user_id=user_id, work_id=cid),
        log=build_log_detail_item(db, updated_log) if updated_log is not None else None,
        stats_delta=build_book_stats_delta_dict(db, user_id=user_id, now_utc=ref_now),
        changed=True,
        position_mismatch=mismatch,
        position_mismatch_detail=mismatch_detail,
        deleted_sessions_count=1,
    )
