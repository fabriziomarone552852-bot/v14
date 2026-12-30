"""
Helper condivisi puri e transazionali per progressi, tratti di cambio edizione, date `Europe/Rome`
e lock per `(user_id, work_id)` (v15.10.0 Blocco 4B).
"""
from __future__ import annotations

from datetime import date, datetime, time, timedelta, timezone
import hashlib
from typing import Dict, Optional, Tuple
from zoneinfo import ZoneInfo

from fastapi import HTTPException, status
from sqlalchemy import func, select, text
from sqlalchemy.orm import Session

from backend.domains.trackers.book_models import (
    UserBookLog,
    UserBookReadingSession,
    UserBookTracking,
)
from backend.domains.trackers.book_read_schemas import (
    BookLogDetailItem,
    BookSessionPageItem,
)
from backend.domains.trackers.book_work_models import BookAbandonedAttempt, BookEdition
from backend.domains.trackers.review_tag_service import get_tags_map_for_book_logs

ROME_TZ = ZoneInfo("Europe/Rome")
VALID_FORMATS = ("paper", "ebook", "audiobook")


def today_rome(now_utc: Optional[datetime] = None) -> date:
    ref = now_utc or datetime.now(timezone.utc)
    if ref.tzinfo is None:
        ref = ref.replace(tzinfo=timezone.utc)
    return ref.astimezone(ROME_TZ).date()


def ensure_not_future_rome_date(d: Optional[date], field_label: str, *, now_utc: Optional[datetime] = None) -> None:
    if d is None:
        return
    if d > today_rome(now_utc):
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail=f"{field_label} non può essere nel futuro.",
        )


def resolve_rome_session_timestamp(
    *,
    session_date: Optional[datetime],
    session_rome_date: Optional[date],
    now_utc: Optional[datetime] = None,
) -> Tuple[datetime, date, Optional[int]]:
    """
    Risolve `(session_date_utc, session_rome_date, session_rome_hour)` in `Europe/Rome`:
    - Se è fornita `session_date` (datetime): converte a `Europe/Rome` (gestisce 23:30 UTC e ora legale).
    - Se è fornita SOLO `session_rome_date` (date): `session_rome_hour` resta `None` e salva mezzogiorno Roma in UTC.
    - Se non è fornito nulla: usa l'istante corrente con ora Roma esatta.
    - Rifiuta sempre date future (`422`).
    """
    ref_now = now_utc or datetime.now(timezone.utc)
    if ref_now.tzinfo is None:
        ref_now = ref_now.replace(tzinfo=timezone.utc)

    if session_date is not None:
        dt_utc = (
            session_date.astimezone(timezone.utc)
            if session_date.tzinfo is not None
            else session_date.replace(tzinfo=timezone.utc)
        )
        dt_rome = dt_utc.astimezone(ROME_TZ)
        rome_d = dt_rome.date()
        ensure_not_future_rome_date(rome_d, "La data della sessione", now_utc=ref_now)
        return dt_utc, rome_d, dt_rome.hour

    if session_rome_date is not None:
        ensure_not_future_rome_date(session_rome_date, "La data della sessione", now_utc=ref_now)
        # Mezzogiorno `Europe/Rome` convertito in UTC: stabile sul cursore e immune a slittamenti di mezzanotte
        dt_utc = datetime.combine(session_rome_date, time(12, 0, 0), tzinfo=ROME_TZ).astimezone(timezone.utc)
        return dt_utc, session_rome_date, None

    dt_rome = ref_now.astimezone(ROME_TZ)
    return ref_now, dt_rome.date(), dt_rome.hour


def acquire_user_work_lock(db: Session, *, user_id: int, work_id: int) -> None:
    """
    Acquisisce un lock transazionale `pg_advisory_xact_lock` su `(user_id, work_id)` su PostgreSQL
    per serializzare doppi tocchi e due dispositivi contemporanei nella stessa transazione.
    """
    dialect = db.bind.dialect.name if db.bind is not None else ""
    if dialect != "postgresql":
        return
    digest = hashlib.blake2b(f"vita:book_user_work:{user_id}:{work_id}".encode("utf-8"), digest_size=8).digest()
    lock_key = int.from_bytes(digest, byteorder="big", signed=True)
    db.execute(text("SELECT pg_advisory_xact_lock(:k)"), {"k": lock_key})


def load_tracking_for_update(
    db: Session,
    *,
    user_id: int,
    work_id: int,
) -> UserBookTracking:
    """Carica il tracking dell'utente bloccando la riga (FOR UPDATE su PG) o solleva 404."""
    stmt = select(UserBookTracking).where(
        UserBookTracking.user_id == user_id,
        UserBookTracking.work_id == work_id,
    )
    dialect = db.bind.dialect.name if db.bind is not None else ""
    if dialect == "postgresql":
        stmt = stmt.with_for_update()
    tracking = db.execute(stmt).scalar_one_or_none()
    if tracking is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Libro non presente nella tua libreria.",
        )
    return tracking


def load_edition_for_work(
    db: Session,
    *,
    work_id: int,
    edition_id: Optional[int],
) -> Optional[BookEdition]:
    if edition_id is None:
        return None
    ed = db.execute(
        select(BookEdition).where(BookEdition.id == edition_id, BookEdition.work_id == work_id)
    ).scalar_one_or_none()
    if ed is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Edizione non trovata per questo libro.",
        )
    return ed


def resolve_effective_format_and_totals(
    tracking: UserBookTracking,
    edition: Optional[BookEdition],
) -> Tuple[str, Optional[int], Optional[int]]:
    fmt = tracking.preferred_format or (edition.format if edition else None) or "paper"
    if fmt not in VALID_FORMATS:
        fmt = "paper"
    eff_pages = (
        int(tracking.total_pages_override)
        if tracking.total_pages_override and tracking.total_pages_override > 0
        else (int(edition.page_count) if edition and edition.page_count and edition.page_count > 0 else None)
    )
    eff_mins = (
        int(tracking.total_minutes_override)
        if tracking.total_minutes_override and tracking.total_minutes_override > 0
        else (
            int(edition.audio_duration_minutes)
            if edition and edition.audio_duration_minutes and edition.audio_duration_minutes > 0
            else None
        )
    )
    return fmt, eff_pages, eff_mins


def sum_segment_logged(
    db: Session,
    *,
    user_id: int,
    work_id: int,
    cycle_number: int,
    segment_number: int,
) -> Tuple[int, int]:
    """Somma `(pages_read, audio_minutes_delta)` delle sessioni nel ciclo e tratto specificati."""
    row = db.execute(
        select(
            func.coalesce(func.sum(UserBookReadingSession.pages_read), 0),
            func.coalesce(func.sum(UserBookReadingSession.audio_minutes_delta), 0),
        ).where(
            UserBookReadingSession.user_id == user_id,
            UserBookReadingSession.work_id == work_id,
            UserBookReadingSession.cycle_number == cycle_number,
            UserBookReadingSession.segment_number == segment_number,
        )
    ).one()
    return int(row[0] or 0), int(row[1] or 0)


def segment_logged_high_water(
    db: Session,
    *,
    user_id: int,
    work_id: int,
    cycle_number: int,
    segment_number: int,
) -> Tuple[int, int, float]:
    """
    Restituisce il punto massimo già registrato in sessioni nel tratto corrente:
    `(max_to_page, max_to_minutes, max_to_percent)`.
    Evita doppi conteggi quando l'utente corregge indietro o due dispositivi inviano posizioni fuori ordine.
    """
    row = db.execute(
        select(
            func.coalesce(func.max(UserBookReadingSession.to_page), 0),
            func.coalesce(func.max(UserBookReadingSession.to_minutes), 0),
            func.coalesce(func.max(UserBookReadingSession.to_percent), 0.0),
        ).where(
            UserBookReadingSession.user_id == user_id,
            UserBookReadingSession.work_id == work_id,
            UserBookReadingSession.cycle_number == cycle_number,
            UserBookReadingSession.segment_number == segment_number,
        )
    ).one()
    return int(row[0] or 0), int(row[1] or 0), round(float(row[2] or 0.0), 2)


def sum_cycle_logged(
    db: Session,
    *,
    user_id: int,
    work_id: int,
    cycle_number: int,
) -> Tuple[int, int, int, Optional[date]]:
    """Restituisce `(count, pages_sum, audio_mins_sum, max_session_rome_date)` per un ciclo."""
    row = db.execute(
        select(
            func.count(UserBookReadingSession.id),
            func.coalesce(func.sum(UserBookReadingSession.pages_read), 0),
            func.coalesce(func.sum(UserBookReadingSession.audio_minutes_delta), 0),
            func.max(UserBookReadingSession.session_rome_date),
        ).where(
            UserBookReadingSession.user_id == user_id,
            UserBookReadingSession.work_id == work_id,
            UserBookReadingSession.cycle_number == cycle_number,
        )
    ).one()
    return int(row[0] or 0), int(row[1] or 0), int(row[2] or 0), row[3]


def compute_current_segment_unlogged(
    tracking: UserBookTracking,
    *,
    effective_format: str,
    logged_seg_pages: int,
    logged_seg_mins: int,
) -> Tuple[int, int]:
    """
    Calcola `(unlogged_pages, unlogged_audio_minutes)` nel tratto corrente fino alla posizione attuale.
    Usato su cambio edizione (chiusura tratto) e su abbandono.
    """
    if effective_format == "audiobook":
        delta_m = max(0, int(tracking.current_minutes or 0) - int(tracking.segment_start_minutes or 0))
        return 0, max(0, delta_m - int(logged_seg_mins))
    delta_p = max(0, int(tracking.current_page or 0) - int(tracking.segment_start_page or 0))
    return max(0, delta_p - int(logged_seg_pages)), 0


def max_existing_cycle_number(db: Session, *, user_id: int, work_id: int, current_cycle: int) -> int:
    """Trova il massimo numero di ciclo già usato su log, sessioni o tentativi abbandonati."""
    m_log = db.execute(
        select(func.coalesce(func.max(UserBookLog.cycle_number), 0)).where(
            UserBookLog.user_id == user_id, UserBookLog.work_id == work_id
        )
    ).scalar_one()
    m_sess = db.execute(
        select(func.coalesce(func.max(UserBookReadingSession.cycle_number), 0)).where(
            UserBookReadingSession.user_id == user_id, UserBookReadingSession.work_id == work_id
        )
    ).scalar_one()
    m_ab = db.execute(
        select(func.coalesce(func.max(BookAbandonedAttempt.cycle_number), 0)).where(
            BookAbandonedAttempt.user_id == user_id, BookAbandonedAttempt.work_id == work_id
        )
    ).scalar_one()
    return max(int(current_cycle or 1), int(m_log or 0), int(m_sess or 0), int(m_ab or 0))


def build_log_detail_item(db: Session, log: UserBookLog) -> BookLogDetailItem:
    tags_map = get_tags_map_for_book_logs(db, [log.id])
    return BookLogDetailItem(
        id=log.id,
        work_id=int(log.work_id or 0),
        edition_id=log.edition_id,
        cycle_number=int(log.cycle_number or 1),
        reading_format=log.reading_format,
        rating=log.rating,
        notes=log.notes,
        private_notes=log.private_notes,
        review_visibility=log.review_visibility or "friends_only",
        started_rome_date=log.started_rome_date,
        finished_rome_date=log.finished_rome_date,
        finished_year=log.finished_year,
        finished_date_precision=log.finished_date_precision or "day",
        has_reading_sessions=bool(log.has_reading_sessions),
        residual_pages=int(log.residual_pages or 0),
        residual_audio_minutes=int(log.residual_audio_minutes or 0),
        created_at=log.created_at,
        updated_at=log.updated_at,
        tags=tags_map.get(log.id, []),
    )


def build_session_page_item(sess: UserBookReadingSession) -> BookSessionPageItem:
    return BookSessionPageItem.model_validate(sess)


def validate_percent(value: float) -> float:
    if value < 0.0 or value > 100.0:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="La percentuale deve essere compresa tra 0 e 100.",
        )
    return round(float(value), 2)


def validate_non_negative_int_position(value: float, label: str) -> int:
    if value < 0:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail=f"{label} non può essere negativo.",
        )
    return int(round(value))


def compute_percent_from_position(pos: int, total: Optional[int]) -> float:
    if not total or total <= 0:
        return 0.0
    return round(max(0.0, min(100.0, (pos / total) * 100.0)), 2)


def assert_no_stale_offline_progress_conflict(
    *,
    tracking: UserBookTracking,
    work_id: int,
    unit: str,
    value: float,
    session_rome_date: Optional[date],
    client_base_updated_at: Optional[datetime],
    expected_cycle_number: Optional[int],
    allow_stale_override: bool,
) -> None:
    """Impedisce a un aggiornamento offline obsoleto di riportare indietro la posizione del server (HTTP 409)."""
    if allow_stale_override:
        return
    cycle_mismatch = (
        expected_cycle_number is not None
        and int(tracking.current_cycle_number or 1) != expected_cycle_number
    )
    server_newer = False
    server_updated_iso: Optional[str] = None
    if tracking.updated_at is not None:
        srv_dt = (
            tracking.updated_at
            if tracking.updated_at.tzinfo is not None
            else tracking.updated_at.replace(tzinfo=timezone.utc)
        )
        server_updated_iso = srv_dt.isoformat()
        if client_base_updated_at is not None:
            cli_dt = (
                client_base_updated_at
                if client_base_updated_at.tzinfo is not None
                else client_base_updated_at.replace(tzinfo=timezone.utc)
            )
            server_newer = srv_dt > (cli_dt + timedelta(seconds=1))

    if not (cycle_mismatch or server_newer):
        return

    srv_page = int(tracking.current_page or 0)
    srv_mins = int(tracking.current_minutes or 0)
    srv_pct = round(float(tracking.progress_percent or 0.0), 2)
    server_ahead_or_diverged = cycle_mismatch or tracking.status in ("read", "dropped", "on_hold")
    if not server_ahead_or_diverged:
        if unit == "pages":
            server_ahead_or_diverged = srv_page > int(round(value))
        elif unit == "minutes":
            server_ahead_or_diverged = srv_mins > int(round(value))
        else:
            server_ahead_or_diverged = srv_pct > round(float(value), 2)
    if server_ahead_or_diverged:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail={
                "code": "STALE_PROGRESS_CONFLICT",
                "work_id": work_id,
                "server_status": tracking.status,
                "server_cycle_number": int(tracking.current_cycle_number or 1),
                "server_page": srv_page,
                "server_minutes": srv_mins,
                "server_percent": srv_pct,
                "server_updated_at": server_updated_iso,
                "client_unit": unit,
                "client_value": value,
                "client_session_rome_date": session_rome_date.isoformat() if session_rome_date is not None else None,
                "message": (
                    "Sul server è già presente un avanzamento più recente (es. da un altro dispositivo). "
                    "Scegli se mantenere la posizione del server o applicare comunque l'aggiornamento offline."
                ),
            },
        )
