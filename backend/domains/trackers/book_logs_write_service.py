"""
Servizi transazionali per "L'ho letto" e modifica delle letture finite (`UserBookLog`) — v15.10.0 Blocco 4B.
Ricalcolo residuo ed eliminazione delegati (e re-esportati) da `book_logs_manage_service.py`.
"""
from __future__ import annotations

from datetime import date, datetime, time, timezone
from typing import Optional, Tuple

from fastapi import HTTPException, status
from sqlalchemy import desc, func, select, update
from sqlalchemy.orm import Session

from backend.domains.trackers import review_tag_service
from backend.domains.trackers.book_logs_manage_service import (
    delete_book_log_sync,
    preview_delete_book_log_sync,
    recalculate_book_log_residual_sync,
)
from backend.domains.trackers.book_models import UserBookLog, UserBookReadingSession
from backend.domains.trackers.book_progress_helpers import (
    ROME_TZ,
    acquire_user_work_lock,
    build_log_detail_item,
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
    BookLogUpdateRequest,
    BookMutationResponse,
    BookReadCompleteRequest,
)
from backend.domains.trackers.book_sessions_cursor_service import resolve_canonical_work_sync
from backend.domains.trackers.book_stats_calendar_service import build_book_stats_delta_dict
from backend.domains.trackers.book_summary_service import get_user_book_summary_item_sync

__all__ = [
    "complete_book_read_sync",
    "delete_book_log_sync",
    "preview_delete_book_log_sync",
    "recalculate_book_log_residual_sync",
    "update_book_log_sync",
]


def _resolve_completion_dates(
    *,
    precision: str,
    finished_rome_date: Optional[date],
    finished_at: Optional[datetime],
    finished_year: Optional[int],
    started_rome_date: Optional[date],
    explicit_start_provided: bool,
    last_session_rome_date: Optional[date],
    ref_now: datetime,
) -> Tuple[Optional[date], Optional[int], Optional[datetime], Optional[date]]:
    """Valida e risolve `(finished_rome_date, finished_year, finished_at_utc, started_rome_date)`."""
    today = today_rome(ref_now)

    if precision == "unknown":
        if explicit_start_provided and started_rome_date is not None:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                detail="La data di inizio è consentita solo quando la data di fine è completa (giorno/mese/anno).",
            )
        return None, None, None, None

    if precision == "year":
        if explicit_start_provided and started_rome_date is not None:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                detail="La data di inizio è consentita solo quando la data di fine è completa (giorno/mese/anno).",
            )
        if finished_year is None:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                detail="Indica l'anno di completamento quando scegli la precisione 'solo anno'.",
            )
        if finished_year > today.year:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                detail="L'anno di completamento non può essere nel futuro.",
            )
        if last_session_rome_date is not None and finished_year < last_session_rome_date.year:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                detail=f"L'anno di fine ({finished_year}) non può essere precedente all'ultima sessione registrata ({last_session_rome_date.isoformat()}).",
            )
        return None, int(finished_year), None, None

    if finished_at is not None and finished_rome_date is None:
        fin_utc = finished_at.astimezone(timezone.utc) if finished_at.tzinfo else finished_at.replace(tzinfo=timezone.utc)
        fin_d = fin_utc.astimezone(ROME_TZ).date()
    elif finished_rome_date is not None:
        fin_d = finished_rome_date
        fin_utc = datetime.combine(fin_d, time(12, 0, 0), tzinfo=ROME_TZ).astimezone(timezone.utc)
    else:
        fin_utc, fin_d = ref_now, today

    ensure_not_future_rome_date(fin_d, "La data di fine", now_utc=ref_now)
    if started_rome_date is not None:
        ensure_not_future_rome_date(started_rome_date, "La data di inizio", now_utc=ref_now)
        if fin_d < started_rome_date:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                detail=f"La data di fine ({fin_d.isoformat()}) non può essere precedente alla data di inizio ({started_rome_date.isoformat()}).",
            )
    if last_session_rome_date is not None and fin_d < last_session_rome_date:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail=f"La data di fine ({fin_d.isoformat()}) non può essere precedente all'ultima sessione registrata ({last_session_rome_date.isoformat()}).",
        )
    return fin_d, fin_d.year, fin_utc, started_rome_date


def complete_book_read_sync(
    db: Session,
    *,
    user_id: int,
    work_id: int,
    payload: BookReadCompleteRequest,
    now_utc: Optional[datetime] = None,
) -> BookMutationResponse:
    """Azione 'L'ho letto': unica via per lo stato `read`, idempotente sul doppio tocco, con calcolo residuo a tratti."""
    ref_now = now_utc or datetime.now(timezone.utc)
    work, redirected_from = resolve_canonical_work_sync(db, work_id)
    cid = work.id

    acquire_user_work_lock(db, user_id=user_id, work_id=cid)
    tracking = load_tracking_for_update(db, user_id=user_id, work_id=cid)

    if payload.idempotency_key:
        existing_key_log = db.execute(
            select(UserBookLog).where(
                UserBookLog.user_id == user_id,
                UserBookLog.work_id == cid,
                UserBookLog.import_external_key == payload.idempotency_key,
            )
        ).scalar_one_or_none()
        if existing_key_log is not None:
            return BookMutationResponse(
                work_id=cid,
                redirected_from_work_id=redirected_from,
                summary_item=get_user_book_summary_item_sync(db, user_id=user_id, work_id=cid),
                log=build_log_detail_item(db, existing_key_log),
                stats_delta=build_book_stats_delta_dict(db, user_id=user_id, now_utc=ref_now),
                changed=False,
                idempotent_replay=True,
            )

    if tracking.status == "dropped":
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Questo libro è abbandonato. Scegli 'Riprendi' o 'Ricomincia da capo' prima di segnarlo come letto.",
        )

    cur_cycle = int(tracking.current_cycle_number or 1)
    if tracking.status == "read" and not payload.as_reread:
        existing_log = db.execute(
            select(UserBookLog)
            .where(UserBookLog.user_id == user_id, UserBookLog.work_id == cid, UserBookLog.cycle_number == cur_cycle)
            .order_by(desc(UserBookLog.id))
        ).scalars().first()
        if existing_log is not None:
            return BookMutationResponse(
                work_id=cid,
                redirected_from_work_id=redirected_from,
                summary_item=get_user_book_summary_item_sync(db, user_id=user_id, work_id=cid),
                log=build_log_detail_item(db, existing_log),
                stats_delta=build_book_stats_delta_dict(db, user_id=user_id, now_utc=ref_now),
                changed=False,
                idempotent_replay=True,
            )

    direct_reread = tracking.status == "read" and payload.as_reread
    if direct_reread:
        cycle_num = max_existing_cycle_number(db, user_id=user_id, work_id=cid, current_cycle=cur_cycle) + 1
        seg_num, seg_start_p, seg_start_m, prior_p, prior_m, default_start_d = 1, 0, 0, 0, 0, None
    else:
        cycle_num = cur_cycle
        seg_num = int(tracking.current_segment_number or 1)
        seg_start_p = int(tracking.segment_start_page or 0)
        seg_start_m = int(tracking.segment_start_minutes or 0)
        prior_p = int(tracking.prior_segments_unlogged_pages or 0)
        prior_m = int(tracking.prior_segments_unlogged_audio_minutes or 0)
        default_start_d = tracking.started_rome_date

    chosen_ed_id = payload.edition_id if payload.edition_id is not None else tracking.edition_id
    edition = load_edition_for_work(db, work_id=cid, edition_id=chosen_ed_id) if chosen_ed_id else None
    eff_fmt, eff_pages, eff_mins = resolve_effective_format_and_totals(tracking, edition)
    if payload.reading_format is not None:
        eff_fmt = payload.reading_format
    elif payload.edition_id is not None and edition is not None and edition.format:
        eff_fmt = edition.format

    sess_count, _, _, last_sess_d = sum_cycle_logged(db, user_id=user_id, work_id=cid, cycle_number=cycle_num)
    first_sess_d = (
        db.execute(
            select(func.min(UserBookReadingSession.session_rome_date)).where(
                UserBookReadingSession.user_id == user_id,
                UserBookReadingSession.work_id == cid,
                UserBookReadingSession.cycle_number == cycle_num,
            )
        ).scalar_one_or_none()
        if (sess_count > 0 and not direct_reread)
        else None
    )
    if default_start_d is None and first_sess_d is not None:
        default_start_d = first_sess_d
    logged_seg_p, logged_seg_m = (
        (0, 0)
        if direct_reread
        else sum_segment_logged(db, user_id=user_id, work_id=cid, cycle_number=cycle_num, segment_number=seg_num)
    )

    explicit_start = "started_rome_date" in payload.model_fields_set and payload.started_rome_date is not None
    candidate_start = payload.started_rome_date if explicit_start else (default_start_d if payload.finished_date_precision == "day" else None)

    fin_d, fin_year, fin_utc, resolved_start_d = _resolve_completion_dates(
        precision=payload.finished_date_precision,
        finished_rome_date=payload.finished_rome_date,
        finished_at=payload.finished_at,
        finished_year=payload.finished_year,
        started_rome_date=candidate_start,
        explicit_start_provided=explicit_start,
        last_session_rome_date=last_sess_d,
        ref_now=ref_now,
    )

    missing_total_pages, missing_total_minutes = False, False
    if eff_fmt == "audiobook":
        if eff_mins is not None:
            cur_res_m = max(0, eff_mins - seg_start_m - logged_seg_m)
        else:
            missing_total_minutes = True
            known_m = 0 if direct_reread else max(0, int(tracking.current_minutes or 0) - seg_start_m)
            cur_res_m = max(0, known_m - logged_seg_m)
        residual_audio_mins, residual_pages = prior_m + cur_res_m, prior_p
    else:
        if eff_pages is not None:
            cur_res_p = max(0, eff_pages - seg_start_p - logged_seg_p)
        else:
            missing_total_pages = True
            known_p = 0 if direct_reread else max(0, int(tracking.current_page or 0) - seg_start_p)
            cur_res_p = max(0, known_p - logged_seg_p)
        residual_pages, residual_audio_mins = prior_p + cur_res_p, prior_m

    new_log = UserBookLog(
        user_id=user_id,
        work_id=cid,
        edition_id=chosen_ed_id,
        cycle_number=cycle_num,
        reading_format=eff_fmt,
        rating=payload.rating,
        notes=payload.notes,
        review_visibility=payload.review_visibility,
        started_at=tracking.started_at if not direct_reread else None,
        started_rome_date=resolved_start_d,
        finished_at=fin_utc,
        finished_date_precision=payload.finished_date_precision,
        finished_rome_date=fin_d,
        finished_year=fin_year,
        has_reading_sessions=(sess_count > 0),
        residual_pages=residual_pages,
        residual_audio_minutes=residual_audio_mins,
        import_external_key=payload.idempotency_key,
    )
    db.add(new_log)
    db.flush()

    if payload.tag_ids is not None:
        review_tag_service.sync_review_tags(
            db, user_id, payload.tag_ids, book_log_id=new_log.id, commit=False
        )

    if sess_count > 0:
        db.execute(
            update(UserBookReadingSession)
            .where(
                UserBookReadingSession.user_id == user_id,
                UserBookReadingSession.work_id == cid,
                UserBookReadingSession.cycle_number == cycle_num,
            )
            .values(reading_log_id=new_log.id)
        )

    tracking.status = "read"
    tracking.is_rereading = False
    tracking.current_cycle_number = cycle_num
    tracking.edition_id = chosen_ed_id
    tracking.preferred_format = eff_fmt
    tracking.progress_percent = 100.0
    if eff_fmt == "audiobook" and eff_mins is not None:
        tracking.current_minutes = eff_mins
    elif eff_fmt != "audiobook" and eff_pages is not None:
        tracking.current_page = eff_pages
    tracking.dropped_rome_date = None
    tracking.dropped_unlogged_pages = 0
    tracking.dropped_unlogged_audio_minutes = 0
    tracking.updated_at = ref_now

    db.commit()
    db.refresh(new_log)

    return BookMutationResponse(
        work_id=cid,
        redirected_from_work_id=redirected_from,
        summary_item=get_user_book_summary_item_sync(db, user_id=user_id, work_id=cid),
        log=build_log_detail_item(db, new_log),
        stats_delta=build_book_stats_delta_dict(db, user_id=user_id, now_utc=ref_now),
        changed=True,
        missing_total_pages=missing_total_pages,
        missing_total_minutes=missing_total_minutes,
    )


def update_book_log_sync(
    db: Session,
    *,
    user_id: int,
    log_id: int,
    payload: BookLogUpdateRequest,
    now_utc: Optional[datetime] = None,
) -> BookMutationResponse:
    """Modifica una lettura finita (date, precisione, voto, recensione, visibilità)."""
    ref_now = now_utc or datetime.now(timezone.utc)
    log = db.execute(select(UserBookLog).where(UserBookLog.id == log_id)).scalar_one_or_none()
    if log is None or log.work_id is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Lettura non trovata.")
    if log.user_id != user_id:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Non puoi modificare le letture di un altro utente.")

    cid = int(log.work_id)
    acquire_user_work_lock(db, user_id=user_id, work_id=cid)
    fields = payload.model_fields_set

    if "edition_id" in fields:
        if payload.edition_id is not None:
            ed = load_edition_for_work(db, work_id=cid, edition_id=payload.edition_id)
            log.edition_id = ed.id if ed else None
            if ed is not None and "reading_format" not in fields and ed.format in ("paper", "ebook", "audiobook"):
                log.reading_format = ed.format
        else:
            log.edition_id = None
    if "reading_format" in fields and payload.reading_format is not None:
        log.reading_format = payload.reading_format
    if "rating" in fields:
        log.rating = payload.rating
    if "notes" in fields:
        log.notes = payload.notes
    if "review_visibility" in fields and payload.review_visibility is not None:
        log.review_visibility = payload.review_visibility

    if fields & {"finished_date_precision", "finished_rome_date", "finished_year", "started_rome_date"}:
        new_prec = payload.finished_date_precision or log.finished_date_precision or "day"
        _, _, _, last_sess_d = sum_cycle_logged(db, user_id=user_id, work_id=cid, cycle_number=int(log.cycle_number or 1))
        explicit_start = "started_rome_date" in fields and payload.started_rome_date is not None
        new_start = payload.started_rome_date if "started_rome_date" in fields else (log.started_rome_date if new_prec == "day" else None)
        new_fin_d = payload.finished_rome_date if "finished_rome_date" in fields else log.finished_rome_date
        new_fin_y = payload.finished_year if "finished_year" in fields else log.finished_year

        fin_d, fin_y, fin_utc, res_start = _resolve_completion_dates(
            precision=new_prec,
            finished_rome_date=new_fin_d,
            finished_at=None,
            finished_year=new_fin_y,
            started_rome_date=new_start,
            explicit_start_provided=explicit_start,
            last_session_rome_date=last_sess_d,
            ref_now=ref_now,
        )
        log.finished_date_precision = new_prec
        log.finished_rome_date = fin_d
        log.finished_year = fin_y
        log.finished_at = fin_utc
        log.started_rome_date = res_start

    if "tag_ids" in fields and payload.tag_ids is not None:
        review_tag_service.sync_review_tags(
            db, user_id, payload.tag_ids, book_log_id=log.id, commit=False
        )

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
