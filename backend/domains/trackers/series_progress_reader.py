"""
Lettore `O(1)` da `user_series_progress`, confronto `shadow` a `now_utc` condiviso
e fallback automatico anti-500 in modalita' `table` (`v15.9.11`).
"""
from __future__ import annotations

import logging
from datetime import date, datetime, timedelta, timezone
from typing import Dict, List, Optional, Sequence, Tuple

from sqlalchemy import Connection, select
from sqlalchemy.orm import Session

from backend.domains.trackers.progress_models import UserSeriesProgress
from backend.domains.trackers.series_progress import (
    ROME_TZ,
    UPCOMING_ONLY_SERIES_STATUSES,
    DiaryPlacement,
    DiarySectionType,
    SeriesMetaInput,
    SeriesProgressResult,
    WatchStatsMap,
    ensure_utc_datetime,
    load_progress_and_watch_counts_for_metas,
)
from backend.domains.trackers.series_progress_diagnostics import (
    compare_progress_maps,
    record_diagnostic_event,
    should_emit_daily_log_warning,
)
from backend.domains.trackers.series_progress_store import (
    StoredProgressRow,
    get_series_progress_mode,
    has_dirty_progress_rows,
    reconcile_user_series_progress,
)

__all__ = [
    "compare_progress_maps",
    "load_progress_for_metas_configured",
    "load_progress_from_table",
]

logger = logging.getLogger(__name__)


def _derive_fast_path_progress(
    meta: SeriesMetaInput,
    row: StoredProgressRow,
    *,
    effective_now: datetime,
    today_rome: date,
    thirty_days_ago: datetime,
    include_platforms: bool = True,
) -> SeriesProgressResult:
    """
    Calcolo `O(1)` in RAM quando tutti gli episodi regolari sono gia' andati in onda
    (`regular_episodes_total == 0` oppure `regular_undated_count == 0 and regular_max_air_date <= today_rome`).
    """
    reg_total = row.regular_episodes_total
    reg_watched = row.regular_episodes_watched
    latest_watched = ensure_utc_datetime(row.last_watched_at)

    if meta.tracking_status == "dropped":
        status = "dropped"
    elif reg_watched == 0:
        status = "to_watch"
    elif reg_total > 0 and reg_watched >= reg_total:
        status = "watched"
    else:
        status = "watching"

    diary: Optional[DiaryPlacement] = None
    if meta.tracking_status != "dropped" and reg_total > 0:
        added_utc = ensure_utc_datetime(meta.added_at) or effective_now
        updated_utc = ensure_utc_datetime(meta.updated_at) or added_utc

        if reg_watched == 0 and not meta.is_rewatching:
            if row.first_unwatched_ep_id is not None:
                diary = DiaryPlacement(
                    section="unstarted",
                    episode_id=row.first_unwatched_ep_id,
                    remaining_after=reg_total - 1,
                    last_activity_at=added_utc,
                    is_new_release=False,
                )
        elif meta.is_rewatching:
            if row.next_rewatch_ep_id is not None:
                activity_at = latest_watched or updated_utc
                sec: DiarySectionType = "next" if activity_at >= thirty_days_ago else "on_hold"
                diary = DiaryPlacement(
                    section=sec,
                    episode_id=row.next_rewatch_ep_id,
                    remaining_after=row.rewatch_remaining_in_cycle - 1,
                    last_activity_at=activity_at,
                    is_new_release=False,
                )
        elif row.first_unwatched_ep_id is not None:
            rem_unw = reg_total - reg_watched
            next_air = row.first_unwatched_air_date
            if latest_watched is not None and next_air is not None and next_air <= today_rome:
                ep_air_dt = datetime(next_air.year, next_air.month, next_air.day, tzinfo=ROME_TZ).astimezone(timezone.utc)
                watched_recent = latest_watched >= thirty_days_ago
                release_recent = ep_air_dt >= thirty_days_ago
                diary = DiaryPlacement(
                    section="next" if (watched_recent or release_recent) else "on_hold",
                    episode_id=row.first_unwatched_ep_id,
                    remaining_after=rem_unw - 1,
                    last_activity_at=latest_watched if watched_recent else ep_air_dt,
                    is_new_release=(not watched_recent and release_recent),
                )
            elif latest_watched is not None:
                diary = DiaryPlacement(
                    section="next" if latest_watched >= thirty_days_ago else "on_hold",
                    episode_id=row.first_unwatched_ep_id,
                    remaining_after=rem_unw - 1,
                    last_activity_at=latest_watched,
                    is_new_release=False,
                )
            else:
                diary = DiaryPlacement(
                    section="on_hold",
                    episode_id=row.first_unwatched_ep_id,
                    remaining_after=rem_unw - 1,
                    last_activity_at=datetime.fromtimestamp(0, tz=timezone.utc),
                    is_new_release=False,
                )

    return SeriesProgressResult(
        status=status,
        episodes_total=reg_total,
        episodes_aired=reg_total,
        episodes_watched=reg_watched,
        watched_minutes=row.watched_minutes,
        last_watched_at=latest_watched,
        next_episode_id=row.first_unwatched_ep_id,
        diary=diary,
        episode_platforms=list(row.episode_platforms) if include_platforms else [],
    )


def _query_stored_rows_for_user(
    conn: Connection,
    user_id: int,
    effective_now: datetime,
) -> Dict[int, StoredProgressRow]:
    rows = conn.execute(
        select(
            UserSeriesProgress.user_id,
            UserSeriesProgress.series_tmdb_id,
            UserSeriesProgress.regular_episodes_total,
            UserSeriesProgress.regular_episodes_watched,
            UserSeriesProgress.watched_minutes,
            UserSeriesProgress.last_watched_at,
            UserSeriesProgress.first_unwatched_ep_id,
            UserSeriesProgress.first_unwatched_air_date,
            UserSeriesProgress.next_rewatch_ep_id,
            UserSeriesProgress.rewatch_remaining_in_cycle,
            UserSeriesProgress.regular_max_air_date,
            UserSeriesProgress.regular_undated_count,
            UserSeriesProgress.episode_platforms,
            UserSeriesProgress.computed_at,
        ).where(UserSeriesProgress.user_id == user_id)
    ).all()
    out: Dict[int, StoredProgressRow] = {}
    for r in rows:
        sid = int(r[1])
        out[sid] = StoredProgressRow(
            user_id=int(r[0]),
            series_tmdb_id=sid,
            regular_episodes_total=int(r[2] or 0),
            regular_episodes_watched=int(r[3] or 0),
            watched_minutes=int(r[4] or 0),
            last_watched_at=ensure_utc_datetime(r[5]),
            first_unwatched_ep_id=int(r[6]) if r[6] is not None else None,
            first_unwatched_air_date=r[7],
            next_rewatch_ep_id=int(r[8]) if r[8] is not None else None,
            rewatch_remaining_in_cycle=int(r[9] or 0),
            regular_max_air_date=r[10],
            regular_undated_count=int(r[11] or 0),
            episode_platforms=[str(p) for p in (r[12] or [])],
            computed_at=ensure_utc_datetime(r[13]) or effective_now,
        )
    return out


def load_progress_from_table(
    db: Session,
    user_id: int,
    metas: Sequence[SeriesMetaInput],
    *,
    effective_now: datetime,
    include_platforms: bool = True,
    lock_timeout_ms: int = 3000,
    is_full_library: bool = True,
) -> Dict[int, SeriesProgressResult]:
    conn = db.connection()
    if not metas:
        if has_dirty_progress_rows(conn, user_id):
            reconcile_user_series_progress(db, user_id, lock_timeout_ms=lock_timeout_ms)
        return {}

    tracked_sids = {m.tmdb_id for m in metas}
    unreconciled_set: set[int] = set()

    if has_dirty_progress_rows(conn, user_id):
        outcome = reconcile_user_series_progress(db, user_id, lock_timeout_ms=lock_timeout_ms)
        unreconciled_set = set(outcome.unreconciled_series_ids)
        conn = db.connection()
        stored_by_sid = _query_stored_rows_for_user(conn, user_id, effective_now)
    else:
        stored_by_sid = _query_stored_rows_for_user(conn, user_id, effective_now)
        has_missing = any(sid not in stored_by_sid for sid in tracked_sids)
        has_orphans = is_full_library and any(sid not in tracked_sids for sid in stored_by_sid)
        if has_missing or has_orphans:
            outcome = reconcile_user_series_progress(db, user_id, lock_timeout_ms=lock_timeout_ms)
            unreconciled_set = set(outcome.unreconciled_series_ids)
            conn = db.connection()
            stored_by_sid = _query_stored_rows_for_user(conn, user_id, effective_now)

    today_rome = effective_now.astimezone(ROME_TZ).date()
    thirty_days_ago = effective_now - timedelta(days=30)

    out_map: Dict[int, SeriesProgressResult] = {}
    fallback_metas: List[SeriesMetaInput] = []

    for meta in metas:
        sid = meta.tmdb_id
        row = stored_by_sid.get(sid)
        if row is None or sid in unreconciled_set:
            fallback_metas.append(meta)
            continue

        undated_avail = not (
            meta.first_air_date is not None and meta.first_air_date > today_rome
        ) and ((meta.tmdb_status or "").strip().lower() not in UPCOMING_ONLY_SERIES_STATUSES)
        is_all_aired = row.regular_episodes_total == 0 or (
            (row.regular_max_air_date is None or row.regular_max_air_date <= today_rome)
            and (row.regular_undated_count == 0 or undated_avail)
        )
        if is_all_aired:
            out_map[sid] = _derive_fast_path_progress(
                meta,
                row,
                effective_now=effective_now,
                today_rome=today_rome,
                thirty_days_ago=thirty_days_ago,
                include_platforms=include_platforms,
            )
        else:
            fallback_metas.append(meta)

    if fallback_metas:
        need_plat_query = include_platforms and any(
            (m.tmdb_id not in stored_by_sid) or (m.tmdb_id in unreconciled_set)
            for m in fallback_metas
        )
        fb_map, _ = load_progress_and_watch_counts_for_metas(
            db, user_id, fallback_metas, now_utc=effective_now, include_platforms=need_plat_query
        )
        for m in fallback_metas:
            res = fb_map.get(m.tmdb_id)
            if res is not None:
                if not need_plat_query and include_platforms and m.tmdb_id in stored_by_sid:
                    res.episode_platforms = list(stored_by_sid[m.tmdb_id].episode_platforms)
                out_map[m.tmdb_id] = res

    return out_map


def load_progress_for_metas_configured(
    db: Session,
    user_id: int,
    metas: Sequence[SeriesMetaInput],
    *,
    endpoint_name: str,
    now_utc: Optional[datetime] = None,
    include_platforms: bool = True,
    lock_timeout_ms: int = 3000,
    is_full_library: bool = True,
) -> Tuple[Dict[int, SeriesProgressResult], Optional[WatchStatsMap]]:
    """
    Punto d'ingresso unificato per `/series/summary` e `/diary/next`:
    - `now_utc` unico condiviso in `shadow` (zero falsi positivi a mezzanotte);
    - in `table`, fallback automatico su `legacy` (`v15.9.10`) in caso di qualsiasi errore/timeout.
    """
    effective_now = ensure_utc_datetime(now_utc) or datetime.now(timezone.utc)
    rome_day = effective_now.astimezone(ROME_TZ).date()
    mode = get_series_progress_mode(db)

    if mode == "legacy":
        if not metas:
            return {}, {}
        return load_progress_and_watch_counts_for_metas(
            db, user_id, metas, now_utc=effective_now, include_platforms=include_platforms
        )

    if mode == "table":
        try:
            tbl_map = load_progress_from_table(
                db,
                user_id,
                metas,
                effective_now=effective_now,
                include_platforms=include_platforms,
                lock_timeout_ms=lock_timeout_ms,
                is_full_library=is_full_library,
            )
            return tbl_map, None
        except Exception as exc:
            db.rollback()
            sample_sid = metas[0].tmdb_id if metas else 0
            err_payload = {
                "kind": "table_fallback_error",
                "error_type": type(exc).__name__,
                "message": str(exc)[:300],
            }
            if sample_sid > 0:
                record_diagnostic_event(
                    db,
                    rome_day=rome_day,
                    user_id=user_id,
                    series_tmdb_id=sample_sid,
                    endpoint=f"{endpoint_name}_fallback",
                    sample=err_payload,
                    is_fallback_error=True,
                )
                if should_emit_daily_log_warning(rome_day, sample_sid):
                    logger.warning(
                        "[SeriesProgress][FALLBACK] Errore in modalita' table su %s (user=%s): %s -> servito legacy v15.9.10",
                        endpoint_name,
                        user_id,
                        err_payload,
                    )
            if not metas:
                return {}, {}
            return load_progress_and_watch_counts_for_metas(
                db, user_id, metas, now_utc=effective_now, include_platforms=include_platforms
            )

    # mode == "shadow" (default)
    legacy_map, legacy_ws = (
        load_progress_and_watch_counts_for_metas(
            db, user_id, metas, now_utc=effective_now, include_platforms=include_platforms
        )
        if metas
        else ({}, {})
    )
    try:
        table_map = load_progress_from_table(
            db,
            user_id,
            metas,
            effective_now=effective_now,
            include_platforms=include_platforms,
            lock_timeout_ms=lock_timeout_ms,
            is_full_library=is_full_library,
        )
        diffs = compare_progress_maps(legacy_map, table_map, compare_platforms=include_platforms)
        for sid, diff_fields in diffs.items():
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
    return legacy_map, legacy_ws
