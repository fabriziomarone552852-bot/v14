"""
Servizi transazionali per transizioni di stato e metadati personali del tracking (4B-D):
- Modifica stato (eccetto `read`), formato, totali personali e date
- Pausa / Ripresa / Abbandono
- "Riprendi" vs "Ricomincia da capo" (cristallizza `BookAbandonedAttempt`)
- "Avvia rilettura" (nuovo ciclo da zero lasciando intatte le letture precedenti)
"""
from __future__ import annotations

from datetime import date, datetime, timezone
from typing import Optional

from fastapi import HTTPException, status
from sqlalchemy.orm import Session

from backend.domains.trackers.book_models import UserBookTracking
from backend.domains.trackers.book_progress_helpers import (
    acquire_user_work_lock,
    compute_current_segment_unlogged,
    compute_percent_from_position,
    ensure_not_future_rome_date,
    load_edition_for_work,
    load_tracking_for_update,
    max_existing_cycle_number,
    resolve_effective_format_and_totals,
    sum_cycle_logged,
    sum_segment_logged,
    today_rome,
)
from backend.domains.trackers.book_progress_schemas import (
    BookMutationResponse,
    BookRestartOrRereadRequest,
    BookTrackingPatchRequest,
)
from backend.domains.trackers.book_read_schemas import BookAbandonedAttemptItem
from backend.domains.trackers.book_sessions_cursor_service import resolve_canonical_work_sync
from backend.domains.trackers.book_stats_calendar_service import build_book_stats_delta_dict
from backend.domains.trackers.book_summary_service import get_user_book_summary_item_sync
from backend.domains.trackers.book_work_models import BookAbandonedAttempt


def _apply_status_transition(
    db: Session,
    *,
    tracking: UserBookTracking,
    target_status: str,
    eff_fmt: str,
    started_rome_date: Optional[date],
    dropped_rome_date: Optional[date],
    ref_now: datetime,
) -> None:
    cur = tracking.status
    if target_status == "read":
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="Per segnare un libro come letto usa l'azione 'L'ho letto' così viene registrata la lettura.",
        )

    if cur == "read":
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Il libro è già segnato come letto. Usa 'Avvia rilettura' per rileggerlo oppure modifica/elimina la lettura.",
        )

    if target_status == "reading":
        if cur == "to_read":
            tracking.status = "reading"
            tracking.started_rome_date = started_rome_date or tracking.started_rome_date or today_rome(ref_now)
            tracking.started_at = tracking.started_at or ref_now
            return
        if cur == "on_hold":
            tracking.status = "reading"
            return
        if cur == "dropped":
            tracking.status = "reading"
            tracking.dropped_rome_date = None
            tracking.dropped_unlogged_pages = 0
            tracking.dropped_unlogged_audio_minutes = 0
            return

    if target_status == "on_hold":
        if cur != "reading":
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="Puoi mettere in pausa solo un libro attualmente in lettura.",
            )
        tracking.status = "on_hold"
        return

    if target_status == "dropped":
        if cur not in ("reading", "on_hold"):
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="Puoi abbandonare solo un libro in lettura o in pausa.",
            )
        drop_d = dropped_rome_date or today_rome(ref_now)
        ensure_not_future_rome_date(drop_d, "La data di abbandono", now_utc=ref_now)
        if tracking.started_rome_date and drop_d < tracking.started_rome_date:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                detail="La data di abbandono non può essere precedente alla data di inizio.",
            )
        _, _, _, last_sess_d = sum_cycle_logged(
            db,
            user_id=tracking.user_id,
            work_id=int(tracking.work_id or 0),
            cycle_number=int(tracking.current_cycle_number or 1),
        )
        if last_sess_d and drop_d < last_sess_d:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                detail="La data di abbandono non può essere precedente all'ultima sessione registrata.",
            )
        logged_seg_p, logged_seg_m = sum_segment_logged(
            db,
            user_id=tracking.user_id,
            work_id=int(tracking.work_id or 0),
            cycle_number=int(tracking.current_cycle_number or 1),
            segment_number=int(tracking.current_segment_number or 1),
        )
        unlogged_p, unlogged_m = compute_current_segment_unlogged(
            tracking,
            effective_format=eff_fmt,
            logged_seg_pages=logged_seg_p,
            logged_seg_mins=logged_seg_m,
        )
        tracking.status = "dropped"
        tracking.dropped_rome_date = drop_d
        tracking.dropped_unlogged_pages = int(tracking.prior_segments_unlogged_pages or 0) + unlogged_p
        tracking.dropped_unlogged_audio_minutes = int(tracking.prior_segments_unlogged_audio_minutes or 0) + unlogged_m
        return

    if target_status == "to_read":
        cnt_sess, _, _, _ = sum_cycle_logged(
            db,
            user_id=tracking.user_id,
            work_id=int(tracking.work_id or 0),
            cycle_number=int(tracking.current_cycle_number or 1),
        )
        if cnt_sess > 0 or int(tracking.current_page or 0) > 0 or int(tracking.current_minutes or 0) > 0 or float(tracking.progress_percent or 0) > 0:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="Non puoi riportare 'Da leggere' un libro con progressi o sessioni nel ciclo attivo: usa 'In pausa' o 'Abbandona'.",
            )
        tracking.status = "to_read"
        tracking.started_rome_date = None
        tracking.started_at = None
        return

    raise HTTPException(
        status_code=status.HTTP_409_CONFLICT,
        detail=f"Passaggio di stato non consentito ({cur} -> {target_status}).",
    )


def patch_book_tracking_sync(
    db: Session,
    *,
    user_id: int,
    work_id: int,
    payload: BookTrackingPatchRequest,
    now_utc: Optional[datetime] = None,
) -> BookMutationResponse:
    """Gestisce modifiche stato (eccetto 'read'), formati, totali personali, date e personalizzazioni."""
    ref_now = now_utc or datetime.now(timezone.utc)
    work, redirected_from = resolve_canonical_work_sync(db, work_id)
    cid = work.id

    acquire_user_work_lock(db, user_id=user_id, work_id=cid)
    tracking = load_tracking_for_update(db, user_id=user_id, work_id=cid)
    fields = payload.model_fields_set

    if "started_rome_date" in fields:
        ensure_not_future_rome_date(payload.started_rome_date, "La data di inizio", now_utc=ref_now)
    if "dropped_rome_date" in fields:
        ensure_not_future_rome_date(payload.dropped_rome_date, "La data di abbandono", now_utc=ref_now)

    if "edition_id" in fields and payload.edition_id is not None:
        ed = load_edition_for_work(db, work_id=cid, edition_id=payload.edition_id)
        tracking.edition_id = ed.id if ed else None

    if "preferred_format" in fields and payload.preferred_format is not None:
        tracking.preferred_format = payload.preferred_format
    if "total_pages_override" in fields:
        tracking.total_pages_override = payload.total_pages_override
    if "total_minutes_override" in fields:
        tracking.total_minutes_override = payload.total_minutes_override
    if "personal_italy_release_date" in fields:
        tracking.personal_italy_release_date = payload.personal_italy_release_date
    if "custom_poster_path" in fields:
        tracking.custom_poster_path = payload.custom_poster_path
    if "custom_backdrop_path" in fields:
        tracking.custom_backdrop_path = payload.custom_backdrop_path

    edition = load_edition_for_work(db, work_id=cid, edition_id=tracking.edition_id) if tracking.edition_id else None
    eff_fmt, eff_pages, eff_mins = resolve_effective_format_and_totals(tracking, edition)

    if "started_rome_date" in fields:
        tracking.started_rome_date = payload.started_rome_date

    # Ricalcola percentuale se cambiano i totali personali (senza toccare le sessioni passate né le letture!)
    if ("total_pages_override" in fields or "total_minutes_override" in fields) and tracking.status in ("reading", "on_hold"):
        if eff_fmt == "audiobook" and eff_mins:
            tracking.progress_percent = compute_percent_from_position(int(tracking.current_minutes or 0), eff_mins)
        elif eff_fmt != "audiobook" and eff_pages:
            if tracking.progress_unit == "percent" and int(tracking.current_page or 0) == 0 and float(tracking.progress_percent or 0) > 0:
                tracking.current_page = max(0, min(eff_pages, int(round((float(tracking.progress_percent) / 100.0) * eff_pages))))
            else:
                tracking.progress_percent = compute_percent_from_position(int(tracking.current_page or 0), eff_pages)

    if "status" in fields and payload.status is not None and payload.status != tracking.status:
        _apply_status_transition(
            db,
            tracking=tracking,
            target_status=payload.status,
            eff_fmt=eff_fmt,
            started_rome_date=payload.started_rome_date,
            dropped_rome_date=payload.dropped_rome_date,
            ref_now=ref_now,
        )

    tracking.updated_at = ref_now
    db.commit()

    return BookMutationResponse(
        work_id=cid,
        redirected_from_work_id=redirected_from,
        summary_item=get_user_book_summary_item_sync(db, user_id=user_id, work_id=cid),
        stats_delta=build_book_stats_delta_dict(db, user_id=user_id, now_utc=ref_now),
        changed=True,
    )


def resume_book_sync(
    db: Session,
    *,
    user_id: int,
    work_id: int,
    now_utc: Optional[datetime] = None,
) -> BookMutationResponse:
    """'Riprendi': riporta in lettura da 'on_hold' o 'dropped' mantenendo stesso ciclo e stessa posizione."""
    ref_now = now_utc or datetime.now(timezone.utc)
    work, redirected_from = resolve_canonical_work_sync(db, work_id)
    cid = work.id

    acquire_user_work_lock(db, user_id=user_id, work_id=cid)
    tracking = load_tracking_for_update(db, user_id=user_id, work_id=cid)
    if tracking.status not in ("on_hold", "dropped"):
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Puoi riprendere solo un libro in pausa o abbandonato.",
        )

    tracking.status = "reading"
    tracking.dropped_rome_date = None
    tracking.dropped_unlogged_pages = 0
    tracking.dropped_unlogged_audio_minutes = 0
    tracking.updated_at = ref_now
    db.commit()

    return BookMutationResponse(
        work_id=cid,
        redirected_from_work_id=redirected_from,
        summary_item=get_user_book_summary_item_sync(db, user_id=user_id, work_id=cid),
        stats_delta=build_book_stats_delta_dict(db, user_id=user_id, now_utc=ref_now),
        changed=True,
    )


def _reset_cycle_progress(tracking: UserBookTracking, *, next_cycle: int, start_d: date, ref_now: datetime, is_rereading: Optional[bool] = None) -> None:
    tracking.status = "reading"
    if is_rereading is not None:
        tracking.is_rereading = is_rereading
    tracking.current_cycle_number = next_cycle
    tracking.current_page, tracking.progress_percent, tracking.current_minutes = 0, 0.0, 0
    tracking.current_segment_number, tracking.segment_start_page, tracking.segment_start_minutes = 1, 0, 0
    tracking.prior_segments_unlogged_pages, tracking.prior_segments_unlogged_audio_minutes = 0, 0
    tracking.dropped_rome_date, tracking.dropped_unlogged_pages, tracking.dropped_unlogged_audio_minutes = None, 0, 0
    tracking.started_rome_date, tracking.started_at, tracking.updated_at = start_d, ref_now, ref_now


def restart_book_after_drop_sync(
    db: Session,
    *,
    user_id: int,
    work_id: int,
    payload: BookRestartOrRereadRequest,
    now_utc: Optional[datetime] = None,
) -> BookMutationResponse:
    """'Ricomincia da capo' dopo abbandono: cristallizza `BookAbandonedAttempt` e apre un nuovo ciclo da 0."""
    ref_now = now_utc or datetime.now(timezone.utc)
    work, redirected_from = resolve_canonical_work_sync(db, work_id)
    cid = work.id

    acquire_user_work_lock(db, user_id=user_id, work_id=cid)
    tracking = load_tracking_for_update(db, user_id=user_id, work_id=cid)
    if tracking.status != "dropped":
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="'Ricomincia da capo' è disponibile solo per un libro abbandonato.",
        )

    start_d = payload.started_rome_date or today_rome(ref_now)
    ensure_not_future_rome_date(start_d, "La data di inizio", now_utc=ref_now)

    old_ed = load_edition_for_work(db, work_id=cid, edition_id=tracking.edition_id) if tracking.edition_id else None
    old_fmt, _, _ = resolve_effective_format_and_totals(tracking, old_ed)
    old_cycle = int(tracking.current_cycle_number or 1)

    attempt = BookAbandonedAttempt(
        user_id=user_id,
        work_id=cid,
        edition_id=tracking.edition_id,
        cycle_number=old_cycle,
        reading_format=old_fmt,
        started_rome_date=tracking.started_rome_date,
        dropped_rome_date=tracking.dropped_rome_date or today_rome(ref_now),
        stopped_page=int(tracking.current_page or 0),
        stopped_percent=float(tracking.progress_percent or 0.0),
        stopped_minutes=int(tracking.current_minutes or 0),
        unlogged_pages=int(tracking.dropped_unlogged_pages or 0),
        unlogged_audio_minutes=int(tracking.dropped_unlogged_audio_minutes or 0),
    )
    db.add(attempt)

    if payload.edition_id is not None:
        new_ed = load_edition_for_work(db, work_id=cid, edition_id=payload.edition_id)
        tracking.edition_id = new_ed.id if new_ed else tracking.edition_id
    if payload.preferred_format is not None:
        tracking.preferred_format = payload.preferred_format

    next_cycle = max_existing_cycle_number(db, user_id=user_id, work_id=cid, current_cycle=old_cycle) + 1
    _reset_cycle_progress(tracking, next_cycle=next_cycle, start_d=start_d, ref_now=ref_now)

    db.commit()
    db.refresh(attempt)

    return BookMutationResponse(
        work_id=cid,
        redirected_from_work_id=redirected_from,
        summary_item=get_user_book_summary_item_sync(db, user_id=user_id, work_id=cid),
        abandoned_attempt=BookAbandonedAttemptItem.model_validate(attempt),
        stats_delta=build_book_stats_delta_dict(db, user_id=user_id, now_utc=ref_now),
        changed=True,
    )


def start_reread_sync(
    db: Session,
    *,
    user_id: int,
    work_id: int,
    payload: BookRestartOrRereadRequest,
    now_utc: Optional[datetime] = None,
) -> BookMutationResponse:
    """'Avvia rilettura': nuovo ciclo da zero lasciando intatte tutte le letture precedenti."""
    ref_now = now_utc or datetime.now(timezone.utc)
    work, redirected_from = resolve_canonical_work_sync(db, work_id)
    cid = work.id

    acquire_user_work_lock(db, user_id=user_id, work_id=cid)
    tracking = load_tracking_for_update(db, user_id=user_id, work_id=cid)
    if tracking.status != "read":
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Puoi avviare una rilettura solo su un libro già letto.",
        )

    start_d = payload.started_rome_date or today_rome(ref_now)
    ensure_not_future_rome_date(start_d, "La data di inizio rilettura", now_utc=ref_now)

    if payload.edition_id is not None:
        new_ed = load_edition_for_work(db, work_id=cid, edition_id=payload.edition_id)
        tracking.edition_id = new_ed.id if new_ed else tracking.edition_id
    if payload.preferred_format is not None:
        tracking.preferred_format = payload.preferred_format

    next_cycle = max_existing_cycle_number(
        db, user_id=user_id, work_id=cid, current_cycle=int(tracking.current_cycle_number or 1)
    ) + 1
    _reset_cycle_progress(tracking, next_cycle=next_cycle, start_d=start_d, ref_now=ref_now, is_rereading=True)

    db.commit()
    return BookMutationResponse(
        work_id=cid,
        redirected_from_work_id=redirected_from,
        summary_item=get_user_book_summary_item_sync(db, user_id=user_id, work_id=cid),
        stats_delta=build_book_stats_delta_dict(db, user_id=user_id, now_utc=ref_now),
        changed=True,
    )
