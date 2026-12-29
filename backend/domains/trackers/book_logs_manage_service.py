"""
Servizi transazionali per ricalcolo esplicito residuo, anteprima ed eliminazione delle letture finite
(`UserBookLog`) — v15.10.0 Blocco 4B (Sezioni C ed E).
"""
from __future__ import annotations

from datetime import datetime, timezone
from typing import Optional

from fastapi import HTTPException, status
from sqlalchemy import desc, func, select, update
from sqlalchemy.orm import Session

from backend.domains.trackers.book_models import (
    UserBookLog,
    UserBookReadingSession,
    UserBookTracking,
)
from backend.domains.trackers.book_progress_helpers import (
    acquire_user_work_lock,
    build_log_detail_item,
    compute_percent_from_position,
    load_edition_for_work,
    resolve_effective_format_and_totals,
    sum_cycle_logged,
)
from backend.domains.trackers.book_progress_schemas import (
    BookLogDeletePreviewResponse,
    BookLogRecalculateRequest,
    BookMutationResponse,
)
from backend.domains.trackers.book_stats_calendar_service import build_book_stats_delta_dict
from backend.domains.trackers.book_summary_service import get_user_book_summary_item_sync


def recalculate_book_log_residual_sync(
    db: Session,
    *,
    user_id: int,
    log_id: int,
    payload: BookLogRecalculateRequest,
    now_utc: Optional[datetime] = None,
) -> BookMutationResponse:
    """Azione esplicita di ricalcolo residuo su una lettura finita dopo aggiunta del totale pagine/minuti."""
    ref_now = now_utc or datetime.now(timezone.utc)
    log = db.execute(select(UserBookLog).where(UserBookLog.id == log_id)).scalar_one_or_none()
    if log is None or log.work_id is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Lettura non trovata.")
    if log.user_id != user_id:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Non puoi modificare le letture di un altro utente.")

    cid = int(log.work_id)
    acquire_user_work_lock(db, user_id=user_id, work_id=cid)
    tracking = db.execute(
        select(UserBookTracking).where(UserBookTracking.user_id == user_id, UserBookTracking.work_id == cid)
    ).scalar_one_or_none()
    edition = load_edition_for_work(db, work_id=cid, edition_id=log.edition_id) if log.edition_id else None

    sess_cnt, logged_p, logged_m, _ = sum_cycle_logged(
        db, user_id=user_id, work_id=cid, cycle_number=int(log.cycle_number or 1)
    )
    fmt = log.reading_format or (edition.format if edition else "paper") or "paper"

    if fmt == "audiobook":
        target_m = payload.total_minutes or (tracking.total_minutes_override if tracking else None) or (edition.audio_duration_minutes if edition else None)
        if not target_m or target_m <= 0:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                detail="Indica una durata totale in minuti per ricalcolare il residuo dell'audiolibro.",
            )
        log.residual_audio_minutes = max(0, int(target_m) - logged_m)
    else:
        target_p = payload.total_pages or (tracking.total_pages_override if tracking else None) or (edition.page_count if edition else None)
        if not target_p or target_p <= 0:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                detail="Indica un totale pagine (o imposta il tuo totale personale) per ricalcolare il residuo.",
            )
        log.residual_pages = max(0, int(target_p) - logged_p)

    log.has_reading_sessions = sess_cnt > 0
    log.updated_at = ref_now
    db.commit()
    db.refresh(log)

    return BookMutationResponse(
        work_id=cid,
        summary_item=get_user_book_summary_item_sync(db, user_id=user_id, work_id=cid),
        log=build_log_detail_item(db, log),
        stats_delta=build_book_stats_delta_dict(db, user_id=user_id, now_utc=ref_now),
        changed=True,
    )


def preview_delete_book_log_sync(db: Session, *, user_id: int, log_id: int) -> BookLogDeletePreviewResponse:
    """Anteprima eliminazione lettura: indica se riapre in lettura o quante sessioni verrebbero eliminate."""
    log = db.execute(select(UserBookLog).where(UserBookLog.id == log_id)).scalar_one_or_none()
    if log is None or log.work_id is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Lettura non trovata.")
    if log.user_id != user_id:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Non puoi visualizzare o eliminare letture di un altro utente.")

    cid = int(log.work_id)
    tracking = db.execute(
        select(UserBookTracking).where(UserBookTracking.user_id == user_id, UserBookTracking.work_id == cid)
    ).scalar_one_or_none()
    is_current = bool(
        tracking is not None
        and tracking.status == "read"
        and int(tracking.current_cycle_number or 1) == int(log.cycle_number or 1)
    )
    sess_cnt, _, _, _ = sum_cycle_logged(db, user_id=user_id, work_id=cid, cycle_number=int(log.cycle_number or 1))
    other_logs_cnt = int(
        db.execute(
            select(func.count(UserBookLog.id)).where(
                UserBookLog.user_id == user_id,
                UserBookLog.work_id == cid,
                UserBookLog.id != log.id,
            )
        ).scalar_one()
        or 0
    )
    resulting_status: Optional[str] = None
    will_reopen = False
    if is_current:
        if sess_cnt > 0:
            resulting_status = "reading"
            will_reopen = True
        elif other_logs_cnt == 0:
            resulting_status = "to_read"
        else:
            resulting_status = "read"

    return BookLogDeletePreviewResponse(
        log_id=log.id,
        work_id=cid,
        cycle_number=int(log.cycle_number or 1),
        is_current_cycle=is_current,
        will_reopen_to_reading=will_reopen,
        resulting_status=resulting_status,  # type: ignore[arg-type]
        sessions_to_delete_count=0 if is_current else sess_cnt,
        requires_confirmation=not is_current,
    )


def delete_book_log_sync(
    db: Session,
    *,
    user_id: int,
    log_id: int,
    confirm: bool = False,
    now_utc: Optional[datetime] = None,
) -> BookMutationResponse:
    """
    Elimina una lettura finita:
    - Ultima lettura del ciclo corrente -> torna 'In lettura' conservando tutte le sessioni del ciclo.
    - Lettura di un ciclo vecchio -> richiede `confirm=true` (altrimenti 409 con conteggio) ed elimina anche le sessioni di quel ciclo.
    """
    ref_now = now_utc or datetime.now(timezone.utc)
    log = db.execute(select(UserBookLog).where(UserBookLog.id == log_id)).scalar_one_or_none()
    if log is None or log.work_id is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Lettura non trovata.")
    if log.user_id != user_id:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Non puoi eliminare le letture di un altro utente.")

    cid = int(log.work_id)
    cycle_num = int(log.cycle_number or 1)
    acquire_user_work_lock(db, user_id=user_id, work_id=cid)
    tracking = db.execute(
        select(UserBookTracking).where(UserBookTracking.user_id == user_id, UserBookTracking.work_id == cid)
    ).scalar_one_or_none()

    is_current = bool(
        tracking is not None
        and tracking.status == "read"
        and int(tracking.current_cycle_number or 1) == cycle_num
    )
    sess_cnt, _, _, _ = sum_cycle_logged(db, user_id=user_id, work_id=cid, cycle_number=cycle_num)

    if not is_current and not confirm:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail={
                "code": "CONFIRMATION_REQUIRED",
                "message": (
                    f"Questa lettura appartiene a un ciclo precedente e ha {sess_cnt} sessioni collegate "
                    "che verranno eliminate insieme alla lettura. Conferma per procedere."
                ),
                "sessions_to_delete_count": sess_cnt,
            },
        )

    deleted_sessions = 0
    reopened_to_reading = False
    if is_current and tracking is not None:
        if sess_cnt > 0:
            db.execute(
                update(UserBookReadingSession)
                .where(
                    UserBookReadingSession.user_id == user_id,
                    UserBookReadingSession.work_id == cid,
                    UserBookReadingSession.cycle_number == cycle_num,
                )
                .values(reading_log_id=None)
            )
        db.delete(log)
        db.flush()

        prev_log = db.execute(
            select(UserBookLog)
            .where(UserBookLog.user_id == user_id, UserBookLog.work_id == cid)
            .order_by(desc(UserBookLog.cycle_number), desc(UserBookLog.id))
        ).scalars().first()
        edition = load_edition_for_work(db, work_id=cid, edition_id=tracking.edition_id) if tracking.edition_id else None
        eff_fmt, eff_pages, eff_mins = resolve_effective_format_and_totals(tracking, edition)

        if sess_cnt > 0:
            # Caso 1: ciclo corrente CON sessioni -> torna 'In lettura' con le sue sessioni
            last_seg_sess = db.execute(
                select(UserBookReadingSession)
                .where(
                    UserBookReadingSession.user_id == user_id,
                    UserBookReadingSession.work_id == cid,
                    UserBookReadingSession.cycle_number == cycle_num,
                    UserBookReadingSession.segment_number == int(tracking.current_segment_number or 1),
                )
                .order_by(desc(UserBookReadingSession.session_date), desc(UserBookReadingSession.id))
            ).scalars().first()
            if eff_fmt == "audiobook":
                restored_m = int(last_seg_sess.to_minutes) if (last_seg_sess and last_seg_sess.to_minutes is not None) else int(tracking.segment_start_minutes or 0)
                tracking.current_minutes = restored_m
                tracking.progress_percent = (
                    float(last_seg_sess.to_percent)
                    if (last_seg_sess and last_seg_sess.to_percent is not None and eff_mins is None)
                    else compute_percent_from_position(restored_m, eff_mins)
                )
            else:
                restored_p = int(last_seg_sess.to_page) if (last_seg_sess and last_seg_sess.to_page is not None) else int(tracking.segment_start_page or 0)
                tracking.current_page = restored_p
                tracking.progress_percent = (
                    float(last_seg_sess.to_percent)
                    if (last_seg_sess and last_seg_sess.to_percent is not None and eff_pages is None)
                    else compute_percent_from_position(restored_p, eff_pages)
                )
            tracking.status = "reading"
            tracking.is_rereading = prev_log is not None
            reopened_to_reading = True
        elif prev_log is None:
            # Caso 2: senza sessioni e senza letture precedenti -> torna 'Da leggere'
            tracking.status = "to_read"
            tracking.is_rereading = False
            tracking.current_page, tracking.current_minutes, tracking.progress_percent = 0, 0, 0.0
            tracking.current_segment_number, tracking.segment_start_page, tracking.segment_start_minutes = 1, 0, 0
            tracking.prior_segments_unlogged_pages, tracking.prior_segments_unlogged_audio_minutes = 0, 0
            tracking.started_rome_date, tracking.started_at = None, None
        else:
            # Caso 3: rilettura rapida senza sessioni con lettura precedente -> torna 'Letto' con la lettura precedente
            tracking.status = "read"
            tracking.is_rereading = False
            tracking.current_cycle_number = int(prev_log.cycle_number or 1)
            if prev_log.edition_id is not None:
                tracking.edition_id = prev_log.edition_id
            if prev_log.reading_format:
                tracking.preferred_format = prev_log.reading_format
            prev_ed = load_edition_for_work(db, work_id=cid, edition_id=tracking.edition_id) if tracking.edition_id else None
            p_fmt, p_pages, p_mins = resolve_effective_format_and_totals(tracking, prev_ed)
            tracking.progress_percent = 100.0
            if p_fmt == "audiobook" and p_mins is not None:
                tracking.current_minutes = p_mins
            elif p_fmt != "audiobook" and p_pages is not None:
                tracking.current_page = p_pages

        tracking.updated_at = ref_now
    else:
        cycle_sessions = list(
            db.execute(
                select(UserBookReadingSession).where(
                    UserBookReadingSession.user_id == user_id,
                    UserBookReadingSession.work_id == cid,
                    UserBookReadingSession.cycle_number == cycle_num,
                )
            ).scalars().all()
        )
        for s in cycle_sessions:
            db.delete(s)
        deleted_sessions = len(cycle_sessions)
        db.delete(log)
        db.flush()

        if tracking is not None and tracking.status in ("reading", "on_hold"):
            remaining_logs = db.execute(
                select(func.count(UserBookLog.id)).where(UserBookLog.user_id == user_id, UserBookLog.work_id == cid)
            ).scalar_one()
            tracking.is_rereading = int(remaining_logs or 0) > 0
            tracking.updated_at = ref_now

    db.commit()
    return BookMutationResponse(
        work_id=cid,
        summary_item=get_user_book_summary_item_sync(db, user_id=user_id, work_id=cid),
        stats_delta=build_book_stats_delta_dict(db, user_id=user_id, now_utc=ref_now),
        changed=True,
        reopened_to_reading=reopened_to_reading,
        deleted_sessions_count=deleted_sessions,
    )
