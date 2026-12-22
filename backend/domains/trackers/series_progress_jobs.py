"""
Job di coerenza, pulizia orfani e backfill per `user_series_progress` (`v15.9.11`):
- Schedulato alle `04:15 Europe/Rome` (dopo i backup delle `03:00` e `03:30`);
- Protetto da `pg_try_advisory_lock(20261512, 1)` + lock di processo;
- Invocabile anche manualmente da CLI (`backfill_series_progress`) o da Admin UI.
"""
from __future__ import annotations

import logging
import threading
from dataclasses import dataclass
from datetime import date, datetime, timedelta, timezone
from typing import Any, List, Optional

from sqlalchemy import Connection, delete, exists, select, text
from sqlalchemy.orm import Session

from backend.domains.trackers.models import UserSeriesTracking
from backend.domains.trackers.progress_models import (
    SeriesProgressCheckRun,
    SeriesProgressMismatchLog,
    UserSeriesProgress,
    UserSeriesProgressDirty,
)
from backend.domains.trackers.series_progress import ROME_TZ, ensure_utc_datetime
from backend.domains.trackers.series_progress_reader import _query_stored_rows_for_user
from backend.domains.trackers.series_progress_store import (
    StoredProgressRow,
    batch_compute_stored_rows,
    upsert_stored_progress_rows,
)

logger = logging.getLogger(__name__)

NIGHTLY_CHECK_ADVISORY_KEY: tuple[int, int] = (20261512, 1)
MISMATCH_RETENTION_DAYS = 30
_job_mutex = threading.Lock()
_last_nightly_day: date | None = None


@dataclass(frozen=True)
class ConsistencyCheckResult:
    run_id: int
    trigger_source: str
    started_at: datetime
    finished_at: datetime
    checked_users: int
    checked_series: int
    reconciled_or_populated: int
    mismatches_fixed: int
    orphans_cleaned: int
    details_sample: List[dict[str, Any]]


def _compare_stored_rows(existing: StoredProgressRow, expected: StoredProgressRow) -> dict[str, Any]:
    diffs: dict[str, Any] = {}
    scalar_fields = (
        "regular_episodes_total",
        "regular_episodes_watched",
        "watched_minutes",
        "first_unwatched_ep_id",
        "first_unwatched_air_date",
        "next_rewatch_ep_id",
        "rewatch_remaining_in_cycle",
        "regular_max_air_date",
        "regular_undated_count",
    )
    for fname in scalar_fields:
        ev, xv = getattr(existing, fname), getattr(expected, fname)
        if ev != xv:
            diffs[fname] = {"stored": str(ev) if isinstance(ev, date) else ev, "expected": str(xv) if isinstance(xv, date) else xv}

    lw_old = ensure_utc_datetime(existing.last_watched_at)
    lw_new = ensure_utc_datetime(expected.last_watched_at)
    if lw_old != lw_new:
        diffs["last_watched_at"] = {
            "stored": lw_old.isoformat() if lw_old else None,
            "expected": lw_new.isoformat() if lw_new else None,
        }

    p_old = sorted(existing.episode_platforms)
    p_new = sorted(expected.episode_platforms)
    if p_old != p_new:
        diffs["episode_platforms"] = {"stored": p_old, "expected": p_new}

    return diffs


def _db_clock_utc(conn: Connection) -> datetime:
    if conn.dialect.name == "postgresql":
        ts = ensure_utc_datetime(conn.execute(text("SELECT clock_timestamp()")).scalar_one())
        assert ts is not None
        return ts
    return datetime.now(timezone.utc)


def _clean_global_orphans_and_old_logs(conn: Connection, cutoff_utc: datetime) -> int:
    has_tracking_prog = exists(
        select(1).where(
            UserSeriesTracking.user_id == UserSeriesProgress.user_id,
            UserSeriesTracking.series_tmdb_id == UserSeriesProgress.series_tmdb_id,
        )
    )
    del_prog = conn.execute(delete(UserSeriesProgress).where(~has_tracking_prog)).rowcount or 0

    has_tracking_dirty = exists(
        select(1).where(
            UserSeriesTracking.user_id == UserSeriesProgressDirty.user_id,
            UserSeriesTracking.series_tmdb_id == UserSeriesProgressDirty.series_tmdb_id,
        )
    )
    del_dirty = (
        conn.execute(
            delete(UserSeriesProgressDirty).where(
                UserSeriesProgressDirty.marked_at <= cutoff_utc,
                ~has_tracking_dirty,
            )
        ).rowcount
        or 0
    )

    min_rome_day = cutoff_utc.astimezone(ROME_TZ).date() - timedelta(days=MISMATCH_RETENTION_DAYS)
    conn.execute(
        delete(SeriesProgressMismatchLog).where(SeriesProgressMismatchLog.rome_day < min_rome_day)
    )
    return int(del_prog + del_dirty)


def run_series_progress_consistency_check(
    db: Session,
    *,
    trigger_source: str = "nightly",
) -> Optional[ConsistencyCheckResult]:
    """
    Esegue pulizia orfani globale, popolamento righe mancanti/dirty e verifica/riparazione
    delle righe non-dirty per tutti gli utenti. Restituisce `None` se un altro controllo
    e' gia' in esecuzione (advisory lock occupato).
    """
    if not _job_mutex.acquire(blocking=False):
        return None

    is_pg = db.connection().dialect.name == "postgresql"
    pg_locked = False
    try:
        if is_pg:
            ns, key = NIGHTLY_CHECK_ADVISORY_KEY
            pg_locked = bool(
                db.connection()
                .execute(text("SELECT pg_try_advisory_lock(:ns, :k)"), {"ns": ns, "k": key})
                .scalar_one()
            )
            if not pg_locked:
                return None

        started_at = _db_clock_utc(db.connection())
        orphans_cleaned = _clean_global_orphans_and_old_logs(db.connection(), started_at)
        db.commit()

        user_ids = [
            int(uid)
            for uid in db.connection()
            .execute(select(UserSeriesTracking.user_id).distinct().order_by(UserSeriesTracking.user_id.asc()))
            .scalars()
            .all()
        ]

        checked_series = 0
        reconciled_count = 0
        mismatches_fixed = 0
        details_sample: List[dict[str, Any]] = []

        for uid in user_ids:
            conn = db.connection()
            user_cutoff = _db_clock_utc(conn)
            sids = [
                int(s)
                for s in conn.execute(
                    select(UserSeriesTracking.series_tmdb_id).where(UserSeriesTracking.user_id == uid)
                )
                .scalars()
                .all()
            ]
            if not sids:
                continue

            dirty_set = {
                int(s)
                for s in conn.execute(
                    select(UserSeriesProgressDirty.series_tmdb_id).where(UserSeriesProgressDirty.user_id == uid)
                )
                .scalars()
                .all()
            }
            stored_map = _query_stored_rows_for_user(conn, uid, user_cutoff)
            expected_map = batch_compute_stored_rows(conn, uid, sids, computed_at=user_cutoff)

            rows_to_upsert: List[StoredProgressRow] = []
            for sid in sids:
                checked_series += 1
                exp_row = expected_map[sid]
                cur_row = stored_map.get(sid)
                if cur_row is None or sid in dirty_set:
                    reconciled_count += 1
                    rows_to_upsert.append(exp_row)
                else:
                    row_diffs = _compare_stored_rows(cur_row, exp_row)
                    if row_diffs:
                        mismatches_fixed += 1
                        rows_to_upsert.append(exp_row)
                        if len(details_sample) < 10:
                            details_sample.append({"user_id": uid, "series_tmdb_id": sid, "diffs": row_diffs})

            if rows_to_upsert:
                upsert_stored_progress_rows(conn, rows_to_upsert)

            if dirty_set:
                conn.execute(
                    delete(UserSeriesProgressDirty).where(
                        UserSeriesProgressDirty.user_id == uid,
                        UserSeriesProgressDirty.marked_at <= user_cutoff,
                    )
                )
            db.commit()

        finished_at = _db_clock_utc(db.connection())
        run_row = SeriesProgressCheckRun(
            started_at=started_at,
            finished_at=finished_at,
            trigger_source=trigger_source[:20],
            checked_users=len(user_ids),
            checked_series=checked_series,
            mismatches_fixed=mismatches_fixed,
            orphans_cleaned=orphans_cleaned,
            details_sample=details_sample,
        )
        db.add(run_row)
        db.commit()
        db.refresh(run_row)

        return ConsistencyCheckResult(
            run_id=int(run_row.id),
            trigger_source=run_row.trigger_source,
            started_at=started_at,
            finished_at=finished_at,
            checked_users=len(user_ids),
            checked_series=checked_series,
            reconciled_or_populated=reconciled_count,
            mismatches_fixed=mismatches_fixed,
            orphans_cleaned=orphans_cleaned,
            details_sample=details_sample,
        )
    finally:
        if is_pg and pg_locked:
            try:
                ns, key = NIGHTLY_CHECK_ADVISORY_KEY
                db.connection().execute(text("SELECT pg_advisory_unlock(:ns, :k)"), {"ns": ns, "k": key})
                db.commit()
            except Exception:
                db.rollback()
        _job_mutex.release()


def reset_nightly_progress_gate_for_tests() -> None:
    global _last_nightly_day
    _last_nightly_day = None


def maybe_run_nightly_series_progress_check(
    db: Session,
    *,
    now_utc: Optional[datetime] = None,
) -> Optional[ConsistencyCheckResult]:
    """
    Esegue il controllo notturno una sola volta al giorno nella finestra `04:15 - 04:24 Europe/Rome`
    (dopo il backup giornaliero delle `03:00` e quello domenicale delle `03:30`).
    """
    global _last_nightly_day
    cur_utc = ensure_utc_datetime(now_utc) or datetime.now(timezone.utc)
    now_rome = cur_utc.astimezone(ROME_TZ)

    if not (now_rome.hour == 4 and 15 <= now_rome.minute < 25):
        return None

    today_rome = now_rome.date()
    if _last_nightly_day == today_rome:
        return None

    rome_day_start_utc = datetime(
        today_rome.year, today_rome.month, today_rome.day, 0, 0, 0, tzinfo=ROME_TZ
    ).astimezone(timezone.utc)
    already_ran = (
        db.connection()
        .execute(
            select(SeriesProgressCheckRun.id)
            .where(
                SeriesProgressCheckRun.trigger_source == "nightly",
                SeriesProgressCheckRun.started_at >= rome_day_start_utc,
            )
            .limit(1)
        )
        .first()
    )
    if already_ran is not None:
        _last_nightly_day = today_rome
        return None

    res = run_series_progress_consistency_check(db, trigger_source="nightly")
    if res is not None:
        _last_nightly_day = today_rome
        logger.info(
            "[SeriesProgress][NIGHTLY] Controllo 04:15 completato: utenti=%d, serie=%d, discrepanze_corrette=%d, orfani_rimossi=%d",
            res.checked_users,
            res.checked_series,
            res.mismatches_fixed,
            res.orphans_cleaned,
        )
    return res
