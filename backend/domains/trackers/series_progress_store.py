"""
Store SQL batch, UPSERT idempotente e riconciliazione concorrente
(`pg_try_advisory_xact_lock` + `lock_timeout=3s`) per `user_series_progress` (`v15.9.11`).
"""
from __future__ import annotations

from collections import defaultdict
from datetime import datetime, timezone
from typing import Dict, List, Sequence

from sqlalchemy import Connection, delete, func, select, text
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.dialects.sqlite import insert as sqlite_insert
from sqlalchemy.exc import OperationalError
from sqlalchemy.orm import Session

from backend.domains.trackers.models import (
    TMDBEpisode,
    UserEpisodeLog,
    UserSeriesTracking,
    UserTVPlatform,
)
from backend.domains.trackers.progress_models import (
    UserSeriesProgress,
    UserSeriesProgressDirty,
)
from backend.domains.trackers.series_progress_calc import (
    RawEpisodeTuple,
    WatchStatsMap,
    ensure_utc_datetime,
)
from backend.domains.trackers.series_progress_row_calc import (
    CONFIG_KEY_FALLBACK_COUNT,
    CONFIG_KEY_PROGRESS_MODE,
    RECONCILE_ADVISORY_NAMESPACE,
    VALID_PROGRESS_MODES,
    ReconcileOutcome,
    SeriesProgressMode,
    StoredProgressRow,
    compute_stored_row_from_raw_tuples,
    get_series_progress_mode,
    invalidate_series_progress_mode_cache,
    set_series_progress_mode,
)

__all__ = [
    "CONFIG_KEY_FALLBACK_COUNT",
    "CONFIG_KEY_PROGRESS_MODE",
    "RECONCILE_ADVISORY_NAMESPACE",
    "VALID_PROGRESS_MODES",
    "ReconcileOutcome",
    "SeriesProgressMode",
    "StoredProgressRow",
    "batch_compute_stored_rows",
    "compute_stored_row_from_raw_tuples",
    "get_series_progress_mode",
    "has_dirty_progress_rows",
    "invalidate_series_progress_mode_cache",
    "reconcile_user_series_progress",
    "set_series_progress_mode",
    "upsert_stored_progress_rows",
]

_BATCH_CHUNK_SIZE = 400


def has_dirty_progress_rows(conn: Connection, user_id: int) -> bool:
    row = conn.execute(
        select(UserSeriesProgressDirty.series_tmdb_id)
        .where(UserSeriesProgressDirty.user_id == user_id)
        .limit(1)
    ).first()
    return row is not None


def batch_compute_stored_rows(
    conn: Connection,
    user_id: int,
    series_ids: Sequence[int],
    *,
    computed_at: datetime,
) -> Dict[int, StoredProgressRow]:
    if not series_ids:
        return {}

    chunks = (
        [series_ids[i : i + _BATCH_CHUNK_SIZE] for i in range(0, len(series_ids), _BATCH_CHUNK_SIZE)]
        if conn.dialect.name == "sqlite" and len(series_ids) > _BATCH_CHUNK_SIZE
        else [series_ids]
    )

    raw_eps_by_series: Dict[int, List[RawEpisodeTuple]] = defaultdict(list)
    has_eps = False
    for chunk in chunks:
        ep_rows = conn.execute(
            select(
                TMDBEpisode.id,
                TMDBEpisode.series_tmdb_id,
                TMDBEpisode.season_number,
                TMDBEpisode.episode_number,
                TMDBEpisode.air_date,
                TMDBEpisode.runtime,
            ).where(TMDBEpisode.series_tmdb_id.in_(chunk))
        ).all()
        if ep_rows:
            has_eps = True
        for eid, sid, sea, epn, air_dt, rt in ep_rows:
            raw_eps_by_series[int(sid)].append((int(eid), int(sea), int(epn), air_dt, rt))

    watch_stats_by_ep: WatchStatsMap = {}
    platforms_by_series: Dict[int, List[str]] = defaultdict(list)
    if has_eps:
        if len(series_ids) <= 100:
            for chunk in chunks:
                agg_rows = conn.execute(
                    select(UserEpisodeLog.episode_id, func.count(), func.max(UserEpisodeLog.watched_at))
                    .join(TMDBEpisode, TMDBEpisode.id == UserEpisodeLog.episode_id)
                    .where(UserEpisodeLog.user_id == user_id, TMDBEpisode.series_tmdb_id.in_(chunk))
                    .group_by(UserEpisodeLog.episode_id)
                ).all()
                for eid, cnt, mw in agg_rows:
                    watch_stats_by_ep[int(eid)] = (int(cnt or 0), ensure_utc_datetime(mw))
        else:
            agg_rows = conn.execute(
                select(UserEpisodeLog.episode_id, func.count(), func.max(UserEpisodeLog.watched_at))
                .where(UserEpisodeLog.user_id == user_id)
                .group_by(UserEpisodeLog.episode_id)
            ).all()
            for eid, cnt, mw in agg_rows:
                watch_stats_by_ep[int(eid)] = (int(cnt or 0), ensure_utc_datetime(mw))

        for chunk in chunks:
            plat_rows = conn.execute(
                select(TMDBEpisode.series_tmdb_id, UserTVPlatform.name)
                .join(UserEpisodeLog, UserEpisodeLog.episode_id == TMDBEpisode.id)
                .join(UserTVPlatform, UserTVPlatform.id == UserEpisodeLog.viewing_platform_id)
                .where(UserEpisodeLog.user_id == user_id, TMDBEpisode.series_tmdb_id.in_(chunk))
                .distinct()
            ).all()
            for sid, pname in plat_rows:
                if pname:
                    platforms_by_series[int(sid)].append(str(pname))

    return {
        int(sid): compute_stored_row_from_raw_tuples(
            user_id=user_id,
            series_tmdb_id=int(sid),
            raw_eps=raw_eps_by_series.get(int(sid), ()),
            watch_stats_by_ep=watch_stats_by_ep,
            episode_platforms=platforms_by_series.get(int(sid), ()),
            computed_at=computed_at,
        )
        for sid in series_ids
    }


def upsert_stored_progress_rows(conn: Connection, rows: Sequence[StoredProgressRow]) -> None:
    if not rows:
        return
    insert_fn = pg_insert if conn.dialect.name == "postgresql" else sqlite_insert

    for i in range(0, len(rows), _BATCH_CHUNK_SIZE):
        batch = rows[i : i + _BATCH_CHUNK_SIZE]
        payload = [
            {
                "user_id": r.user_id,
                "series_tmdb_id": r.series_tmdb_id,
                "regular_episodes_total": r.regular_episodes_total,
                "regular_episodes_watched": r.regular_episodes_watched,
                "watched_minutes": r.watched_minutes,
                "last_watched_at": r.last_watched_at,
                "first_unwatched_ep_id": r.first_unwatched_ep_id,
                "first_unwatched_air_date": r.first_unwatched_air_date,
                "next_rewatch_ep_id": r.next_rewatch_ep_id,
                "rewatch_remaining_in_cycle": r.rewatch_remaining_in_cycle,
                "regular_max_air_date": r.regular_max_air_date,
                "regular_undated_count": r.regular_undated_count,
                "episode_platforms": r.episode_platforms,
                "computed_at": r.computed_at,
            }
            for r in batch
        ]
        stmt = insert_fn(UserSeriesProgress).values(payload)
        update_cols = {
            col_name: getattr(stmt.excluded, col_name)
            for col_name in payload[0].keys()
            if col_name not in ("user_id", "series_tmdb_id")
        }
        conn.execute(
            stmt.on_conflict_do_update(
                index_elements=["user_id", "series_tmdb_id"],
                set_=update_cols,
            )
        )


def _find_missing_or_dirty_series_ids(conn: Connection, user_id: int) -> List[int]:
    rows = conn.execute(
        select(UserSeriesTracking.series_tmdb_id)
        .outerjoin(
            UserSeriesProgress,
            (UserSeriesProgress.user_id == UserSeriesTracking.user_id)
            & (UserSeriesProgress.series_tmdb_id == UserSeriesTracking.series_tmdb_id),
        )
        .outerjoin(
            UserSeriesProgressDirty,
            (UserSeriesProgressDirty.user_id == UserSeriesTracking.user_id)
            & (UserSeriesProgressDirty.series_tmdb_id == UserSeriesTracking.series_tmdb_id),
        )
        .where(
            UserSeriesTracking.user_id == user_id,
            (UserSeriesProgress.series_tmdb_id.is_(None))
            | (UserSeriesProgressDirty.series_tmdb_id.is_not(None)),
        )
    ).scalars().all()
    return [int(sid) for sid in rows]


def _clean_user_orphans(conn: Connection, user_id: int, read_cutoff: datetime) -> int:
    tracked_subq = select(UserSeriesTracking.series_tmdb_id).where(UserSeriesTracking.user_id == user_id)
    del_prog = conn.execute(
        delete(UserSeriesProgress).where(
            UserSeriesProgress.user_id == user_id,
            UserSeriesProgress.series_tmdb_id.not_in(tracked_subq),
        )
    ).rowcount or 0
    del_dirty = conn.execute(
        delete(UserSeriesProgressDirty).where(
            UserSeriesProgressDirty.user_id == user_id,
            UserSeriesProgressDirty.marked_at <= read_cutoff,
            UserSeriesProgressDirty.series_tmdb_id.not_in(tracked_subq),
        )
    ).rowcount or 0
    return int(del_prog + del_dirty)


def reconcile_user_series_progress(
    db: Session,
    user_id: int,
    *,
    lock_timeout_ms: int = 3000,
) -> ReconcileOutcome:
    """
    Riconcilia le sole serie mancanti/dirty e pulisce eventuali orfani di serie rimosse.
    Su PostgreSQL coordina chiamate parallele (`/series/summary` + `/diary/next`) tramite
    `pg_try_advisory_xact_lock(20261511, user_id)` e attesa `shared` con `lock_timeout = 3s`.
    Se il `lock_timeout` scade, NON fallisce e NON cancella i dirty: segnala al lettore di
    calcolare in RAM le sole serie mancanti/dirty della richiesta corrente.
    """
    conn = db.connection()
    is_pg = conn.dialect.name == "postgresql"

    if is_pg:
        got_exclusive = bool(
            conn.execute(
                text("SELECT pg_try_advisory_xact_lock(:ns, :uid)"),
                {"ns": RECONCILE_ADVISORY_NAMESPACE, "uid": user_id},
            ).scalar_one()
        )
        if not got_exclusive:
            sp = conn.begin_nested()
            try:
                conn.exec_driver_sql(f"SET LOCAL lock_timeout = '{max(1, int(lock_timeout_ms))}ms'")
                conn.execute(
                    text("SELECT pg_advisory_xact_lock_shared(:ns, :uid)"),
                    {"ns": RECONCILE_ADVISORY_NAMESPACE, "uid": user_id},
                )
                sp.commit()
            except OperationalError:
                sp.rollback()
                pending = _find_missing_or_dirty_series_ids(conn, user_id)
                return ReconcileOutcome(0, 0, True, pending)

            remaining = _find_missing_or_dirty_series_ids(conn, user_id)
            if not remaining and not has_dirty_progress_rows(conn, user_id):
                return ReconcileOutcome(0, 0, False, [])

            got_retry = bool(
                conn.execute(
                    text("SELECT pg_try_advisory_xact_lock(:ns, :uid)"),
                    {"ns": RECONCILE_ADVISORY_NAMESPACE, "uid": user_id},
                ).scalar_one()
            )
            if not got_retry:
                return ReconcileOutcome(0, 0, True, remaining)

    read_cutoff = (
        ensure_utc_datetime(conn.execute(text("SELECT clock_timestamp()")).scalar_one())
        if is_pg
        else datetime.now(timezone.utc)
    )
    assert read_cutoff is not None

    orphans = _clean_user_orphans(conn, user_id, read_cutoff)
    to_recompute = _find_missing_or_dirty_series_ids(conn, user_id)
    if not to_recompute:
        if orphans > 0:
            db.commit()
        return ReconcileOutcome(0, orphans, False, [])

    computed_map = batch_compute_stored_rows(conn, user_id, to_recompute, computed_at=read_cutoff)
    upsert_stored_progress_rows(conn, list(computed_map.values()))

    for i in range(0, len(to_recompute), _BATCH_CHUNK_SIZE):
        chunk = to_recompute[i : i + _BATCH_CHUNK_SIZE]
        conn.execute(
            delete(UserSeriesProgressDirty).where(
                UserSeriesProgressDirty.user_id == user_id,
                UserSeriesProgressDirty.series_tmdb_id.in_(chunk),
                UserSeriesProgressDirty.marked_at <= read_cutoff,
            )
        )

    db.commit()
    return ReconcileOutcome(len(to_recompute), orphans, False, [])
