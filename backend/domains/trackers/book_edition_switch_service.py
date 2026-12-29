"""
Anteprima e conferma del cambio edizione a tratti (`segment_number`) — v15.10.0 Blocco 4B-B.
"""
from __future__ import annotations

from datetime import datetime, timezone
from typing import Optional

from fastapi import HTTPException, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from backend.domains.trackers.book_models import UserBookTracking
from backend.domains.trackers.book_progress_helpers import (
    acquire_user_work_lock,
    compute_current_segment_unlogged,
    compute_percent_from_position,
    load_edition_for_work,
    load_tracking_for_update,
    resolve_effective_format_and_totals,
    sum_segment_logged,
)
from backend.domains.trackers.book_progress_schemas import (
    BookEditionSwitchConfirmRequest,
    BookEditionSwitchPreviewResponse,
    BookMutationResponse,
)
from backend.domains.trackers.book_sessions_cursor_service import resolve_canonical_work_sync
from backend.domains.trackers.book_stats_calendar_service import build_book_stats_delta_dict
from backend.domains.trackers.book_summary_service import get_user_book_summary_item_sync


def preview_edition_switch_sync(
    db: Session,
    *,
    user_id: int,
    work_id: int,
    to_edition_id: int,
) -> BookEditionSwitchPreviewResponse:
    """Anteprima cambio edizione: mantiene la percentuale attuale e propone la nuova pagina o minuto."""
    work, redirected_from = resolve_canonical_work_sync(db, work_id)
    cid = work.id
    tracking = db.execute(
        select(UserBookTracking).where(UserBookTracking.user_id == user_id, UserBookTracking.work_id == cid)
    ).scalar_one_or_none()
    if tracking is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Libro non presente nella tua libreria.")

    from_ed = load_edition_for_work(db, work_id=cid, edition_id=tracking.edition_id) if tracking.edition_id else None
    to_ed = load_edition_for_work(db, work_id=cid, edition_id=to_edition_id)
    assert to_ed is not None

    from_fmt, _, _ = resolve_effective_format_and_totals(tracking, from_ed)
    to_fmt = to_ed.format if to_ed.format in ("paper", "ebook", "audiobook") else "paper"
    cur_pct = round(float(tracking.progress_percent or 0.0), 2)

    proposed_page: Optional[int] = None
    proposed_mins: Optional[int] = None
    if to_fmt == "audiobook":
        if to_ed.audio_duration_minutes and to_ed.audio_duration_minutes > 0:
            proposed_mins = max(0, min(to_ed.audio_duration_minutes, int(round((cur_pct / 100.0) * to_ed.audio_duration_minutes))))
    elif to_ed.page_count and to_ed.page_count > 0:
        proposed_page = max(0, min(to_ed.page_count, int(round((cur_pct / 100.0) * to_ed.page_count))))

    return BookEditionSwitchPreviewResponse(
        work_id=cid,
        redirected_from_work_id=redirected_from,
        from_edition_id=tracking.edition_id,
        to_edition_id=to_ed.id,
        from_format=from_fmt,  # type: ignore[arg-type]
        to_format=to_fmt,  # type: ignore[arg-type]
        current_percent=cur_pct,
        current_page=int(tracking.current_page or 0),
        current_minutes=int(tracking.current_minutes or 0),
        proposed_page=proposed_page,
        proposed_minutes=proposed_mins,
        target_total_pages=to_ed.page_count,
        target_total_minutes=to_ed.audio_duration_minutes,
    )


def confirm_edition_switch_sync(
    db: Session,
    *,
    user_id: int,
    work_id: int,
    payload: BookEditionSwitchConfirmRequest,
    now_utc: Optional[datetime] = None,
) -> BookMutationResponse:
    """Conferma cambio edizione a tratti: congela l'unlogged del tratto precedente, mai tocca sessioni passate."""
    ref_now = now_utc or datetime.now(timezone.utc)
    work, redirected_from = resolve_canonical_work_sync(db, work_id)
    cid = work.id

    acquire_user_work_lock(db, user_id=user_id, work_id=cid)
    tracking = load_tracking_for_update(db, user_id=user_id, work_id=cid)
    if tracking.status == "read":
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Il libro è già segnato come letto. Avvia una rilettura o modifica l'edizione dalla lettura salvata.",
        )

    old_ed = load_edition_for_work(db, work_id=cid, edition_id=tracking.edition_id) if tracking.edition_id else None
    new_ed = load_edition_for_work(db, work_id=cid, edition_id=payload.to_edition_id)
    assert new_ed is not None

    old_fmt, _, _ = resolve_effective_format_and_totals(tracking, old_ed)
    new_fmt = payload.preferred_format or (new_ed.format if new_ed.format in ("paper", "ebook", "audiobook") else "paper")

    logged_seg_p, logged_seg_m = sum_segment_logged(
        db,
        user_id=user_id,
        work_id=cid,
        cycle_number=int(tracking.current_cycle_number or 1),
        segment_number=int(tracking.current_segment_number or 1),
    )
    unlogged_p, unlogged_m = compute_current_segment_unlogged(
        tracking, effective_format=old_fmt, logged_seg_pages=logged_seg_p, logged_seg_mins=logged_seg_m
    )
    tracking.prior_segments_unlogged_pages = int(tracking.prior_segments_unlogged_pages or 0) + unlogged_p
    tracking.prior_segments_unlogged_audio_minutes = int(tracking.prior_segments_unlogged_audio_minutes or 0) + unlogged_m

    tracking.edition_id = new_ed.id
    tracking.preferred_format = new_fmt
    tracking.total_pages_override = payload.total_pages_override
    tracking.total_minutes_override = payload.total_minutes_override
    tracking.current_segment_number = int(tracking.current_segment_number or 1) + 1

    eff_pages = payload.total_pages_override or (new_ed.page_count if new_ed.page_count and new_ed.page_count > 0 else None)
    eff_mins = payload.total_minutes_override or (
        new_ed.audio_duration_minutes if new_ed.audio_duration_minutes and new_ed.audio_duration_minutes > 0 else None
    )
    cur_pct = round(float(payload.new_percent if payload.new_percent is not None else (tracking.progress_percent or 0.0)), 2)

    if new_fmt == "audiobook":
        if payload.new_minutes is not None:
            if eff_mins is not None and payload.new_minutes > eff_mins:
                raise HTTPException(
                    status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                    detail=f"I minuti indicati ({payload.new_minutes}) superano la durata dell'audiolibro ({eff_mins}).",
                )
            start_m = int(payload.new_minutes)
            new_pct = compute_percent_from_position(start_m, eff_mins) if eff_mins else cur_pct
        elif eff_mins is not None:
            start_m = max(0, min(eff_mins, int(round((cur_pct / 100.0) * eff_mins))))
            new_pct = cur_pct
        else:
            start_m, new_pct = 0, cur_pct

        tracking.progress_unit = "minutes" if (eff_mins is not None or payload.new_minutes is not None) else "percent"
        tracking.segment_start_minutes, tracking.current_minutes = start_m, start_m
        tracking.segment_start_page, tracking.current_page = 0, 0
        tracking.progress_percent = new_pct
    else:
        if payload.new_page is not None:
            if eff_pages is not None and payload.new_page > eff_pages:
                raise HTTPException(
                    status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                    detail=f"La pagina indicata ({payload.new_page}) supera il totale dell'edizione ({eff_pages}).",
                )
            start_p = int(payload.new_page)
            new_pct = compute_percent_from_position(start_p, eff_pages) if eff_pages else cur_pct
        elif eff_pages is not None:
            start_p = max(0, min(eff_pages, int(round((cur_pct / 100.0) * eff_pages))))
            new_pct = cur_pct
        else:
            start_p, new_pct = 0, cur_pct

        tracking.progress_unit = "pages" if (new_fmt == "paper" or eff_pages is not None or payload.new_page is not None) else "percent"
        tracking.segment_start_page, tracking.current_page = start_p, start_p
        tracking.segment_start_minutes, tracking.current_minutes = 0, 0
        tracking.progress_percent = new_pct

    tracking.updated_at = ref_now
    db.commit()

    return BookMutationResponse(
        work_id=cid,
        redirected_from_work_id=redirected_from,
        summary_item=get_user_book_summary_item_sync(db, user_id=user_id, work_id=cid),
        stats_delta=build_book_stats_delta_dict(db, user_id=user_id, now_utc=ref_now),
        changed=True,
        missing_total_pages=(new_fmt != "audiobook" and eff_pages is None),
        missing_total_minutes=(new_fmt == "audiobook" and eff_mins is None),
    )
