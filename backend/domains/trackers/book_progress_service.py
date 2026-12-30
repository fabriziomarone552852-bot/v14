"""
Servizio transazionale per aggiornamento progresso assoluto (pagine, percentuale, minuti) — 4B-A.
Cambio edizione a tratti delegato (e re-esportato) da `book_edition_switch_service.py`.
"""
from __future__ import annotations

from datetime import date, datetime, timezone
from typing import Optional

from fastapi import HTTPException, status
from sqlalchemy import desc, select
from sqlalchemy.orm import Session

from backend.domains.trackers.book_edition_switch_service import (
    confirm_edition_switch_sync,
    preview_edition_switch_sync,
)
from backend.domains.trackers.book_models import UserBookReadingSession
from backend.domains.trackers.book_progress_helpers import (
    acquire_user_work_lock,
    assert_no_stale_offline_progress_conflict,
    build_session_page_item,
    compute_percent_from_position,
    ensure_not_future_rome_date,
    load_edition_for_work,
    load_tracking_for_update,
    resolve_effective_format_and_totals,
    resolve_rome_session_timestamp,
    segment_logged_high_water,
    validate_non_negative_int_position,
    validate_percent,
)
from backend.domains.trackers.book_progress_schemas import (
    BookMutationResponse,
    BookProgressUpdateRequest,
    BookSessionCorrectionSuggestion,
)
from backend.domains.trackers.book_sessions_cursor_service import resolve_canonical_work_sync
from backend.domains.trackers.book_stats_calendar_service import build_book_stats_delta_dict
from backend.domains.trackers.book_summary_service import get_user_book_summary_item_sync

__all__ = [
    "confirm_edition_switch_sync",
    "preview_edition_switch_sync",
    "update_book_progress_sync",
]


def _assert_unit_allowed_for_format(effective_format: str, unit: str) -> None:
    if effective_format == "audiobook" and unit == "pages":
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="Per gli audiolibri puoi registrare solo minuti o percentuale, mai pagine.",
        )
    if effective_format != "audiobook" and unit == "minutes":
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="I minuti sono validi solo per gli audiolibri.",
        )
    if effective_format == "paper" and unit == "percent":
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="Per i libri cartacei inserisci la pagina raggiunta.",
        )


def update_book_progress_sync(
    db: Session,
    *,
    user_id: int,
    work_id: int,
    payload: BookProgressUpdateRequest,
    now_utc: Optional[datetime] = None,
) -> BookMutationResponse:
    """Aggiorna la posizione assoluta raggiunta in una singola transazione con lock per utente e libro."""
    ref_now = now_utc or datetime.now(timezone.utc)
    work, redirected_from = resolve_canonical_work_sync(db, work_id)
    cid = work.id

    acquire_user_work_lock(db, user_id=user_id, work_id=cid)
    tracking = load_tracking_for_update(db, user_id=user_id, work_id=cid)

    assert_no_stale_offline_progress_conflict(
        tracking=tracking,
        work_id=cid,
        unit=payload.unit,
        value=payload.value,
        session_rome_date=payload.session_rome_date,
        client_base_updated_at=payload.client_base_updated_at,
        expected_cycle_number=payload.expected_cycle_number,
        allow_stale_override=payload.allow_stale_override,
    )

    if tracking.status == "read":
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Questo libro è già segnato come letto. Avvia una rilettura prima di registrare nuovi progressi.",
        )
    if tracking.status == "dropped":
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Questo libro è abbandonato. Scegli 'Riprendi' o 'Ricomincia da capo' prima di aggiornare il progresso.",
        )
    if tracking.status == "on_hold":
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Questo libro è in pausa. Riprendi la lettura prima di aggiornare il progresso.",
        )

    edition = load_edition_for_work(db, work_id=cid, edition_id=tracking.edition_id) if tracking.edition_id else None
    if payload.total_pages_override is not None:
        tracking.total_pages_override = payload.total_pages_override
    if payload.total_minutes_override is not None:
        tracking.total_minutes_override = payload.total_minutes_override

    eff_format, eff_pages, eff_mins = resolve_effective_format_and_totals(tracking, edition)
    _assert_unit_allowed_for_format(eff_format, payload.unit)

    sess_dt_utc, sess_rome_d, sess_rome_hour = resolve_rome_session_timestamp(
        session_date=payload.session_date,
        session_rome_date=payload.session_rome_date,
        now_utc=ref_now,
    )
    if payload.started_rome_date is not None:
        ensure_not_future_rome_date(payload.started_rome_date, "La data di inizio", now_utc=ref_now)
        if payload.started_rome_date > sess_rome_d:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                detail="La data di inizio non può essere successiva alla data della sessione.",
            )

    old_page = int(tracking.current_page or 0)
    old_mins = int(tracking.current_minutes or 0)
    old_pct = round(float(tracking.progress_percent or 0.0), 2)
    hw_page, hw_mins, hw_pct = segment_logged_high_water(
        db,
        user_id=user_id,
        work_id=cid,
        cycle_number=int(tracking.current_cycle_number or 1),
        segment_number=int(tracking.current_segment_number or 1),
    )
    eff_from_page = max(old_page, hw_page)
    eff_from_mins = max(old_mins, hw_mins)
    eff_from_pct = max(old_pct, hw_pct)

    new_page, new_mins, new_pct = old_page, old_mins, old_pct
    delta_pages, delta_mins, delta_pct = 0, 0, 0.0
    moved_forward, moved_backward, at_end = False, False, False

    if payload.unit == "pages":
        target_p = validate_non_negative_int_position(payload.value, "La pagina")
        if eff_pages is not None and target_p > eff_pages:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                detail=f"La pagina indicata ({target_p}) supera il totale del libro ({eff_pages} pagine).",
            )
        new_page = target_p
        new_pct = compute_percent_from_position(new_page, eff_pages)
        if new_page > old_page:
            moved_forward = True
            delta_pages = max(0, new_page - eff_from_page)
            delta_pct = round(max(0.0, new_pct - eff_from_pct), 2)
        elif new_page < old_page:
            moved_backward = True
        at_end = bool(eff_pages is not None and new_page >= eff_pages and eff_pages > 0)

    elif payload.unit == "minutes":
        target_m = validate_non_negative_int_position(payload.value, "I minuti")
        if eff_mins is not None and target_m > eff_mins:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                detail=f"I minuti indicati ({target_m}) superano la durata dell'audiolibro ({eff_mins} minuti).",
            )
        new_mins = target_m
        new_pct = compute_percent_from_position(new_mins, eff_mins)
        if new_mins > old_mins:
            moved_forward = True
            delta_mins = max(0, new_mins - eff_from_mins)
            delta_pct = round(max(0.0, new_pct - eff_from_pct), 2)
        elif new_mins < old_mins:
            moved_backward = True
        at_end = bool(eff_mins is not None and new_mins >= eff_mins and eff_mins > 0)

    else:
        new_pct = validate_percent(payload.value)
        if eff_format == "audiobook":
            if eff_mins is not None:
                new_mins = max(0, min(eff_mins, int(round((new_pct / 100.0) * eff_mins))))
                if new_pct > old_pct:
                    moved_forward = True
                    delta_mins = max(0, new_mins - eff_from_mins)
                    delta_pct = round(max(0.0, new_pct - eff_from_pct), 2)
                elif new_pct < old_pct:
                    moved_backward = True
            else:
                if new_pct > old_pct:
                    moved_forward = True
                    delta_pct = round(max(0.0, new_pct - eff_from_pct), 2)
                elif new_pct < old_pct:
                    moved_backward = True
        else:
            if eff_pages is not None:
                new_page = max(0, min(eff_pages, int(round((new_pct / 100.0) * eff_pages))))
                if new_pct > old_pct:
                    moved_forward = True
                    delta_pages = max(0, new_page - eff_from_page)
                    delta_pct = round(max(0.0, new_pct - eff_from_pct), 2)
                elif new_pct < old_pct:
                    moved_backward = True
            else:
                new_page = 0
                if new_pct > old_pct:
                    moved_forward = True
                    delta_pct = round(max(0.0, new_pct - eff_from_pct), 2)
                elif new_pct < old_pct:
                    moved_backward = True
        at_end = new_pct >= 100.0

    totals_changed = (payload.total_pages_override is not None) or (payload.total_minutes_override is not None)
    if not moved_forward and not moved_backward and not totals_changed:
        return BookMutationResponse(
            work_id=cid,
            redirected_from_work_id=redirected_from,
            summary_item=get_user_book_summary_item_sync(db, user_id=user_id, work_id=cid),
            stats_delta=build_book_stats_delta_dict(db, user_id=user_id, now_utc=ref_now),
            changed=False,
            suggest_mark_as_read=at_end,
            missing_total_pages=(eff_format != "audiobook" and eff_pages is None),
            missing_total_minutes=(eff_format == "audiobook" and eff_mins is None),
        )

    proposed_start: Optional[date] = None
    if tracking.status == "to_read" and (moved_forward or new_page > 0 or new_mins > 0 or new_pct > 0):
        tracking.status = "reading"
        tracking.started_rome_date = payload.started_rome_date or sess_rome_d
        tracking.started_at = ref_now
        proposed_start = tracking.started_rome_date
    elif payload.started_rome_date is not None:
        tracking.started_rome_date = payload.started_rome_date

    tracking.progress_unit = payload.unit
    tracking.current_page = new_page
    tracking.current_minutes = new_mins
    tracking.progress_percent = new_pct
    tracking.updated_at = ref_now

    created_session: Optional[UserBookReadingSession] = None
    has_real_session_delta = (delta_pages > 0) or (delta_mins > 0) or (delta_pct > 0.0)
    correction_only_applied = moved_backward or (moved_forward and (not payload.record_session or not has_real_session_delta))

    if moved_forward and payload.record_session and has_real_session_delta:
        has_pages_scale = eff_format != "audiobook" and (payload.unit == "pages" or eff_pages is not None)
        has_mins_scale = eff_format == "audiobook" and (payload.unit == "minutes" or eff_mins is not None)
        created_session = UserBookReadingSession(
            user_id=user_id,
            work_id=cid,
            edition_id=tracking.edition_id,
            cycle_number=int(tracking.current_cycle_number or 1),
            segment_number=int(tracking.current_segment_number or 1),
            reading_format=eff_format,
            input_unit=payload.unit,
            session_date=sess_dt_utc,
            session_rome_date=sess_rome_d,
            session_rome_hour=sess_rome_hour,
            from_page=eff_from_page if has_pages_scale else None,
            to_page=new_page if has_pages_scale else None,
            pages_read=delta_pages if eff_format != "audiobook" else 0,
            from_percent=eff_from_pct,
            to_percent=new_pct,
            percent_delta=delta_pct,
            from_minutes=eff_from_mins if has_mins_scale else None,
            to_minutes=new_mins if has_mins_scale else None,
            audio_minutes_delta=delta_mins if eff_format == "audiobook" else 0,
            duration_minutes=payload.duration_minutes,
            note=payload.note.strip() if payload.note and payload.note.strip() else None,
        )
        db.add(created_session)

    db.commit()
    if created_session is not None:
        db.refresh(created_session)

    # Se corretta all'indietro sotto le pagine/minuti/percentuale già registrati: proponi correzione dell'ultima sessione (MAI automatica!)
    below_logged = False
    suggestion: Optional[BookSessionCorrectionSuggestion] = None
    if moved_backward:
        cycle_num = int(tracking.current_cycle_number or 1)
        seg_num = int(tracking.current_segment_number or 1)
        if eff_format == "audiobook":
            below_logged = (eff_mins is not None and new_mins < hw_mins) or (eff_mins is None and new_pct < hw_pct)
        else:
            below_logged = (eff_pages is not None or payload.unit == "pages") and (new_page < hw_page) or (
                eff_pages is None and payload.unit == "percent" and new_pct < hw_pct
            )
        if below_logged:
            sess_stmt = (
                select(UserBookReadingSession)
                .where(
                    UserBookReadingSession.user_id == user_id,
                    UserBookReadingSession.work_id == cid,
                    UserBookReadingSession.cycle_number == cycle_num,
                    UserBookReadingSession.segment_number == seg_num,
                )
                .order_by(desc(UserBookReadingSession.session_date), desc(UserBookReadingSession.id))
            )
            if eff_format == "audiobook":
                if eff_mins is not None:
                    sess_stmt = sess_stmt.where(UserBookReadingSession.to_minutes > new_mins)
                else:
                    sess_stmt = sess_stmt.where(UserBookReadingSession.to_percent > new_pct)
            elif eff_pages is not None or payload.unit == "pages":
                sess_stmt = sess_stmt.where(UserBookReadingSession.to_page > new_page)
            else:
                sess_stmt = sess_stmt.where(UserBookReadingSession.to_percent > new_pct)

            last_involved = db.execute(sess_stmt).scalars().first()
            if last_involved is not None:
                prop_to_p = new_page if (eff_format != "audiobook" and (eff_pages is not None or payload.unit == "pages")) else None
                prop_p_read = max(0, new_page - int(last_involved.from_page or 0)) if prop_to_p is not None else None
                prop_to_m = new_mins if (eff_format == "audiobook" and eff_mins is not None) else None
                prop_m_delta = max(0, new_mins - int(last_involved.from_minutes or 0)) if prop_to_m is not None else None
                suggestion = BookSessionCorrectionSuggestion(
                    session_id=last_involved.id,
                    session_rome_date=last_involved.session_rome_date,
                    current_from_page=last_involved.from_page,
                    current_to_page=last_involved.to_page,
                    current_pages_read=int(last_involved.pages_read or 0),
                    proposed_to_page=prop_to_p,
                    proposed_pages_read=prop_p_read,
                    current_from_minutes=last_involved.from_minutes,
                    current_to_minutes=last_involved.to_minutes,
                    current_audio_minutes_delta=int(last_involved.audio_minutes_delta or 0),
                    proposed_to_minutes=prop_to_m,
                    proposed_audio_minutes_delta=prop_m_delta,
                    current_to_percent=last_involved.to_percent,
                    proposed_to_percent=new_pct,
                    message="La posizione è ora inferiore a quella già registrata nell'ultima sessione. Vuoi correggere anche la sessione?",
                )

    return BookMutationResponse(
        work_id=cid,
        redirected_from_work_id=redirected_from,
        summary_item=get_user_book_summary_item_sync(db, user_id=user_id, work_id=cid),
        session=build_session_page_item(created_session) if created_session is not None else None,
        stats_delta=build_book_stats_delta_dict(db, user_id=user_id, now_utc=ref_now),
        changed=True,
        suggest_mark_as_read=at_end,
        missing_total_pages=(eff_format != "audiobook" and eff_pages is None),
        missing_total_minutes=(eff_format == "audiobook" and eff_mins is None),
        proposed_started_rome_date=proposed_start,
        correction_only_applied=correction_only_applied,
        position_below_logged_sessions=below_logged,
        suggested_session_correction=suggestion,
    )
