"""
Confronto `shadow` su snapshot unico `REPEATABLE READ READ ONLY` (`v15.9.19` Blocco 1.2):
- rilascia la connessione della richiesta `db` prima di aprire `snap_conn` (picco <= 1 connessione/richiesta);
- usa `SET TRANSACTION ISOLATION LEVEL REPEATABLE READ, READ ONLY` locale alla transazione
  (zero round-trip di reset sulla connessione del pool);
- legge `legacy`, `user_series_progress` e `user_series_progress_dirty` dallo STESSO istante MVCC;
- una riga `dirty` ANTERIORE alla riconciliazione (`marked_at <= reconcile_cutoff`) e' SEMPRE un errore reale;
- solo le serie modificate DOPO la riconciliazione (`marked_at > reconcile_cutoff`) ricevono 1 retry
  e, se ancora in raffica, vengono saltate incrementando il contatore persistente `shadow_skipped`.
"""
from __future__ import annotations

import logging
from datetime import date, datetime, timedelta, timezone
from typing import Any, Callable, Dict, List, Optional, Sequence, Tuple

from sqlalchemy import Connection, select, text
from sqlalchemy.orm import Session

from backend.domains.trackers.progress_models import UserSeriesProgressDirty
from backend.domains.trackers.series_progress import (
    ROME_TZ,
    UPCOMING_ONLY_SERIES_STATUSES,
    SeriesMetaInput,
    SeriesProgressResult,
    WatchStatsMap,
    ensure_utc_datetime,
)
from backend.domains.trackers.series_progress_diagnostics import (
    compare_progress_maps,
    record_diagnostic_event,
    record_shadow_skipped_event,
    should_emit_daily_log_warning,
)
from backend.domains.trackers.series_progress_store import (
    StoredProgressRow,
    has_dirty_progress_rows,
)

logger = logging.getLogger(__name__)


def _query_dirty_marked_at_by_series(conn: Connection, user_id: int) -> Dict[int, datetime]:
    rows = conn.execute(
        select(
            UserSeriesProgressDirty.series_tmdb_id,
            UserSeriesProgressDirty.marked_at,
        ).where(UserSeriesProgressDirty.user_id == user_id)
    ).all()
    out: Dict[int, datetime] = {}
    for sid, marked_at in rows:
        ts = ensure_utc_datetime(marked_at)
        if ts is not None:
            out[int(sid)] = ts
    return out


def _get_cutoff_and_dirty_flag(conn: Connection, user_id: int) -> Tuple[datetime, bool]:
    """Singola query leggera: legge `CLOCK_TIMESTAMP()` del DB + presenza righe `dirty` in 1 round-trip."""
    if conn.dialect.name == "postgresql":
        row = conn.execute(
            text(
                "SELECT CLOCK_TIMESTAMP(), "
                "EXISTS(SELECT 1 FROM user_series_progress_dirty WHERE user_id = :uid)"
            ),
            {"uid": user_id},
        ).one()
        cutoff = ensure_utc_datetime(row[0]) or datetime.now(timezone.utc)
        return cutoff, bool(row[1])
    return datetime.now(timezone.utc), has_dirty_progress_rows(conn, user_id)


def _prepare_reconcile_and_release_pool(
    db: Session,
    user_id: int,
    *,
    lock_timeout_ms: int,
    force_reconcile: bool,
    reconcile_fn: Callable[..., Any],
) -> Tuple[datetime, bool, bool]:
    """
    Cattura `reconcile_cutoff` dall'orologio PostgreSQL e riconcilia eventuali righe `dirty`
    PRIMA dello snapshot; poi rilascia la connessione di `db` al pool su PostgreSQL
    (quando non in savepoint nidificato) cosi' la richiesta detiene al massimo 1 connessione alla volta.
    """
    conn = db.connection()
    is_pg = conn.dialect.name == "postgresql"
    can_release_pg = is_pg and not db.in_nested_transaction()

    reconcile_cutoff, has_dirty = _get_cutoff_and_dirty_flag(conn, user_id)
    did_reconcile = False
    if force_reconcile or has_dirty:
        reconcile_fn(db, user_id, lock_timeout_ms=lock_timeout_ms)
        did_reconcile = True

    if can_release_pg:
        # `reconcile_fn` ha gia' committato le proprie scritture; rollback chiude solo la transazione
        # di lettura su `db` e restituisce subito la connessione al QueuePool.
        db.rollback()

    return reconcile_cutoff, can_release_pg, did_reconcile


def _build_table_map_in_snapshot(
    snap_sess: Session,
    snap_conn: Connection,
    user_id: int,
    metas: Sequence[SeriesMetaInput],
    *,
    effective_now: datetime,
    include_platforms: bool,
    query_stored_rows_fn: Callable[[Connection, int, datetime], Dict[int, StoredProgressRow]],
    derive_fast_path_fn: Callable[..., SeriesProgressResult],
    load_legacy_fn: Callable[..., Tuple[Dict[int, SeriesProgressResult], WatchStatsMap]],
) -> Tuple[Dict[int, SeriesProgressResult], Dict[int, datetime], bool]:
    """
    Legge `user_series_progress` e `user_series_progress_dirty` dentro lo STESSO snapshot
    della lettura `legacy`. Non maschera mai righe mancanti o bloccate con fallback silenziosi:
    solo le serie con episodi futuri non ancora andati in onda (`not is_all_aired`) usano il
    percorso di calcolo episodi (coerente col design `v15.9.11`).
    """
    stored_by_sid = query_stored_rows_fn(snap_conn, user_id, effective_now)
    dirty_by_sid = _query_dirty_marked_at_by_series(snap_conn, user_id)

    today_rome = effective_now.astimezone(ROME_TZ).date()
    thirty_days_ago = effective_now - timedelta(days=30)

    out_map: Dict[int, SeriesProgressResult] = {}
    partial_air_metas: List[SeriesMetaInput] = []
    has_missing_rows = False

    for meta in metas:
        sid = meta.tmdb_id
        row = stored_by_sid.get(sid)
        if row is None:
            has_missing_rows = True
            continue

        undated_avail = not (
            meta.first_air_date is not None and meta.first_air_date > today_rome
        ) and ((meta.tmdb_status or "").strip().lower() not in UPCOMING_ONLY_SERIES_STATUSES)
        is_all_aired = row.regular_episodes_total == 0 or (
            (row.regular_max_air_date is None or row.regular_max_air_date <= today_rome)
            and (row.regular_undated_count == 0 or undated_avail)
        )
        if is_all_aired:
            out_map[sid] = derive_fast_path_fn(
                meta,
                row,
                effective_now=effective_now,
                today_rome=today_rome,
                thirty_days_ago=thirty_days_ago,
                include_platforms=include_platforms,
            )
        else:
            partial_air_metas.append(meta)

    if partial_air_metas:
        fb_map, _ = load_legacy_fn(
            snap_sess,
            user_id,
            partial_air_metas,
            now_utc=effective_now,
            include_platforms=False,
        )
        for m in partial_air_metas:
            res = fb_map.get(m.tmdb_id)
            if res is not None:
                if include_platforms and m.tmdb_id in stored_by_sid:
                    res.episode_platforms = list(stored_by_sid[m.tmdb_id].episode_platforms)
                out_map[m.tmdb_id] = res

    return out_map, dirty_by_sid, has_missing_rows


def _read_legacy_and_table_atomic(
    db: Session,
    user_id: int,
    metas: Sequence[SeriesMetaInput],
    *,
    effective_now: datetime,
    include_platforms: bool,
    use_pg_repeatable_read: bool,
    query_stored_rows_fn: Callable[[Connection, int, datetime], Dict[int, StoredProgressRow]],
    derive_fast_path_fn: Callable[..., SeriesProgressResult],
    load_legacy_fn: Callable[..., Tuple[Dict[int, SeriesProgressResult], WatchStatsMap]],
) -> Tuple[
    Dict[int, SeriesProgressResult],
    WatchStatsMap,
    Dict[int, SeriesProgressResult],
    Dict[int, datetime],
    bool,
]:
    if not use_pg_repeatable_read:
        legacy_map, legacy_ws = load_legacy_fn(
            db, user_id, metas, now_utc=effective_now, include_platforms=include_platforms
        )
        table_map, dirty_by_sid, has_missing = _build_table_map_in_snapshot(
            db,
            db.connection(),
            user_id,
            metas,
            effective_now=effective_now,
            include_platforms=include_platforms,
            query_stored_rows_fn=query_stored_rows_fn,
            derive_fast_path_fn=derive_fast_path_fn,
            load_legacy_fn=load_legacy_fn,
        )
        return legacy_map, legacy_ws, table_map, dirty_by_sid, has_missing

    bind = db.get_bind()
    with bind.connect() as snap_conn:
        # Isolamento locale alla sola transazione (nessuna alterazione di sessione ne' reset extra al checkin)
        snap_conn.execute(text("SET TRANSACTION ISOLATION LEVEL REPEATABLE READ, READ ONLY"))
        snap_sess = Session(bind=snap_conn, autoflush=False, expire_on_commit=False)
        try:
            legacy_map, legacy_ws = load_legacy_fn(
                snap_sess, user_id, metas, now_utc=effective_now, include_platforms=include_platforms
            )
            table_map, dirty_by_sid, has_missing = _build_table_map_in_snapshot(
                snap_sess,
                snap_conn,
                user_id,
                metas,
                effective_now=effective_now,
                include_platforms=include_platforms,
                query_stored_rows_fn=query_stored_rows_fn,
                derive_fast_path_fn=derive_fast_path_fn,
                load_legacy_fn=load_legacy_fn,
            )
            return legacy_map, legacy_ws, table_map, dirty_by_sid, has_missing
        finally:
            snap_sess.close()
            snap_conn.rollback()


def run_shadow_comparison(
    db: Session,
    user_id: int,
    metas: Sequence[SeriesMetaInput],
    *,
    endpoint_name: str,
    effective_now: datetime,
    rome_day: date,
    include_platforms: bool,
    lock_timeout_ms: int,
    is_full_library: bool,
    query_stored_rows_fn: Callable[[Connection, int, datetime], Dict[int, StoredProgressRow]],
    derive_fast_path_fn: Callable[..., SeriesProgressResult],
    load_legacy_fn: Callable[..., Tuple[Dict[int, SeriesProgressResult], WatchStatsMap]],
    reconcile_fn: Callable[..., Any],
) -> Tuple[Dict[int, SeriesProgressResult], WatchStatsMap]:
    if not metas:
        conn = db.connection()
        if has_dirty_progress_rows(conn, user_id):
            reconcile_fn(db, user_id, lock_timeout_ms=lock_timeout_ms)
        return {}, {}

    legacy_map: Dict[int, SeriesProgressResult] = {}
    legacy_ws: WatchStatsMap = {}

    try:
        reconcile_cutoff, use_pg_rr, did_reconcile = _prepare_reconcile_and_release_pool(
            db,
            user_id,
            lock_timeout_ms=lock_timeout_ms,
            force_reconcile=False,
            reconcile_fn=reconcile_fn,
        )

        legacy_map, legacy_ws, table_map, dirty_by_sid, has_missing = _read_legacy_and_table_atomic(
            db,
            user_id,
            metas,
            effective_now=effective_now,
            include_platforms=include_platforms,
            use_pg_repeatable_read=use_pg_rr,
            query_stored_rows_fn=query_stored_rows_fn,
            derive_fast_path_fn=derive_fast_path_fn,
            load_legacy_fn=load_legacy_fn,
        )

        # Caso raro (serie appena aggiunta / non ancora popolata senza dirty): riconcilia 1 volta e rileggi
        if has_missing and not did_reconcile:
            reconcile_cutoff, use_pg_rr, _ = _prepare_reconcile_and_release_pool(
                db,
                user_id,
                lock_timeout_ms=lock_timeout_ms,
                force_reconcile=True,
                reconcile_fn=reconcile_fn,
            )
            legacy_map, legacy_ws, table_map, dirty_by_sid, _ = _read_legacy_and_table_atomic(
                db,
                user_id,
                metas,
                effective_now=effective_now,
                include_platforms=include_platforms,
                use_pg_repeatable_read=use_pg_rr,
                query_stored_rows_fn=query_stored_rows_fn,
                derive_fast_path_fn=derive_fast_path_fn,
                load_legacy_fn=load_legacy_fn,
            )

        diffs = compare_progress_maps(legacy_map, table_map, compare_platforms=include_platforms)
        real_diffs: Dict[int, dict[str, Any]] = {}
        concurrent_dirty_sids: List[int] = []

        # Precisazione 2: qualsiasi riga dirty con marked_at <= reconcile_cutoff sopravvissuta alla
        # riconciliazione e' un errore reale (MAI saltata).
        for meta in metas:
            sid = meta.tmdb_id
            dirty_ts = dirty_by_sid.get(sid)
            if sid in diffs:
                if dirty_ts is not None and dirty_ts > reconcile_cutoff:
                    concurrent_dirty_sids.append(sid)
                else:
                    real_diffs[sid] = diffs[sid]
            elif dirty_ts is not None and dirty_ts <= reconcile_cutoff:
                real_diffs[sid] = {
                    "stale_dirty_row": {
                        "marked_at": dirty_ts.isoformat(),
                        "reconcile_cutoff": reconcile_cutoff.isoformat(),
                    }
                }

        skipped_sids: List[int] = []
        if concurrent_dirty_sids:
            retry_set = set(concurrent_dirty_sids)
            retry_metas = [m for m in metas if m.tmdb_id in retry_set]
            reconcile_cutoff_2, use_pg_rr_2, _ = _prepare_reconcile_and_release_pool(
                db,
                user_id,
                lock_timeout_ms=lock_timeout_ms,
                force_reconcile=True,
                reconcile_fn=reconcile_fn,
            )
            leg_2, _, tbl_2, dirty_2, _ = _read_legacy_and_table_atomic(
                db,
                user_id,
                retry_metas,
                effective_now=effective_now,
                include_platforms=include_platforms,
                use_pg_repeatable_read=use_pg_rr_2,
                query_stored_rows_fn=query_stored_rows_fn,
                derive_fast_path_fn=derive_fast_path_fn,
                load_legacy_fn=load_legacy_fn,
            )
            diffs_2 = compare_progress_maps(leg_2, tbl_2, compare_platforms=include_platforms)
            for sid in concurrent_dirty_sids:
                dirty_ts_2 = dirty_2.get(sid)
                if sid in diffs_2:
                    if dirty_ts_2 is not None and dirty_ts_2 > reconcile_cutoff_2:
                        skipped_sids.append(sid)
                    else:
                        real_diffs[sid] = diffs_2[sid]
                elif dirty_ts_2 is not None and dirty_ts_2 <= reconcile_cutoff_2:
                    real_diffs[sid] = {
                        "stale_dirty_row": {
                            "marked_at": dirty_ts_2.isoformat(),
                            "reconcile_cutoff": reconcile_cutoff_2.isoformat(),
                        }
                    }

        for sid, diff_fields in real_diffs.items():
            record_diagnostic_event(
                db,
                rome_day=rome_day,
                user_id=user_id,
                series_tmdb_id=sid,
                endpoint=endpoint_name,
                sample={"kind": "shadow_mismatch", "fields": diff_fields},
            )
            if should_emit_daily_log_warning(rome_day, sid):
                logger.warning(
                    "[SeriesProgress][SHADOW] Differenza rilevata (endpoint=%s, user=%s, series=%s): %s",
                    endpoint_name,
                    user_id,
                    sid,
                    diff_fields,
                )

        if skipped_sids:
            record_shadow_skipped_event(
                db,
                rome_day=rome_day,
                count=len(skipped_sids),
                endpoint=endpoint_name,
            )

        return legacy_map, legacy_ws
    except Exception as exc:
        db.rollback()
        sample_sid = metas[0].tmdb_id if metas else 0
        if sample_sid > 0:
            record_diagnostic_event(
                db,
                rome_day=rome_day,
                user_id=user_id,
                series_tmdb_id=sample_sid,
                endpoint=f"{endpoint_name}_shadow_err",
                sample={"kind": "shadow_error", "error_type": type(exc).__name__, "message": str(exc)[:300]},
                is_fallback_error=True,
            )
        if not legacy_map:
            return load_legacy_fn(
                db, user_id, metas, now_utc=effective_now, include_platforms=include_platforms
            )
        return legacy_map, legacy_ws
