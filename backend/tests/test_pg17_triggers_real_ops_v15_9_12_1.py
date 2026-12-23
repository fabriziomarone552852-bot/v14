"""
PostgreSQL 17 (`test-smart`) end-to-end integration tests comparing `v15.9.11` vs `v15.9.12.1`
PL/pgSQL dirty-marking triggers on the 3 real multi-row application operations:
1. "Segna tutta la serie come vista" (`service.mark_all_episodes_watched`, >= 2 missing episodes);
2. Bingers CSV import (`process_bingers_import`, >= 2 new watches of the same series);
3. Rename (`PATCH /platforms/{id}`) and Delete (`DELETE /platforms/{id}` -> `ON DELETE SET NULL`)
   of a custom `UserTVPlatform` assigned to >= 2 episode logs of the same series.

Proves on real PG17 (`test-smart`, rolled back cleanly with `v15.9.12.1` triggers restored):
- With `v15.9.11` triggers: all 3 operations FAIL with `CardinalityViolation` (`cannot affect row a second time`).
- With `v15.9.12.1` triggers: all 3 operations SUCCEED and mark `(user_id, series_tmdb_id)` in
  `user_series_progress_dirty`.
"""
from __future__ import annotations

import asyncio
import io
import os
from datetime import date, datetime, timezone
from pathlib import Path
from typing import Iterator, List, Tuple

import pytest
from dotenv import dotenv_values
from fastapi import UploadFile
from sqlalchemy import create_engine, delete, select
from sqlalchemy.exc import ProgrammingError
from sqlalchemy.orm import Session

from backend.core.models import import_all_models

import_all_models()

from backend.domains.trackers import service as trackers_service
from backend.domains.trackers.bingers_sync import process_bingers_import
from backend.domains.trackers.models import (
    TMDBEpisode,
    TMDBSeries,
    UserEpisodeLog,
    UserSeriesTracking,
    UserTVPlatform,
)
from backend.domains.trackers.progress_models import UserSeriesProgressDirty
from backend.domains.trackers.progress_triggers_ddl import (
    _postgresql_ddl_statements,
    install_progress_dirty_triggers,
)
from backend.domains.users.models import User
from backend.scripts.stress_env_guard import assert_test_smart_only

_ENV_TEST_PATH = Path(__file__).resolve().parents[1] / ".env.test"
_TEST_SERIES_ID = 999_777_001


def _v15_9_11_buggy_postgresql_ddl() -> List[str]:
    """Reconstruct the exact v15.9.11 PL/pgSQL statements (`clock_timestamp()` inside `SELECT DISTINCT`)."""
    out: List[str] = []
    for stmt in _postgresql_ddl_statements():
        s = stmt.replace(
            "        DECLARE\n            v_now timestamptz := clock_timestamp();\n        BEGIN",
            "        BEGIN",
        ).replace(
            "SELECT DISTINCT pairs.uid, pairs.sid, v_now",
            "SELECT DISTINCT pairs.uid, pairs.sid, clock_timestamp()",
        )
        out.append(s)
    return out


@pytest.fixture()
def pg17_sandbox_session() -> Iterator[Tuple[Session, User, int, List[int]]]:
    cfg = dotenv_values(_ENV_TEST_PATH) if _ENV_TEST_PATH.exists() else {}
    url = os.environ.get("TEST_SMART_DATABASE_URL") or cfg.get("DATABASE_URL")
    if not url or not str(url).startswith("postgresql"):
        pytest.skip("PostgreSQL 17 test-smart non configurato")

    eng = create_engine(str(url), pool_pre_ping=True)
    conn = eng.connect()
    outer_tx = conn.begin()
    db = Session(bind=conn)
    # Route service-level db.commit() calls into db.flush() so everything stays inside outer_tx
    db.commit = db.flush  # type: ignore[method-assign]
    try:
        assert_test_smart_only(db)
        user = db.execute(select(User).where(User.username == "fap_distro")).scalar_one()

        db.add(
            TMDBSeries(
                tmdb_id=_TEST_SERIES_ID,
                title="PG17 Trigger Integration Series",
                tmdb_status="Ended",
                total_seasons=1,
                total_episodes=3,
                last_sync_at=datetime.now(timezone.utc),
            )
        )
        db.flush()
        db.add(
            UserSeriesTracking(
                user_id=user.id,
                series_tmdb_id=_TEST_SERIES_ID,
                status="to_watch",
            )
        )
        eps = [
            TMDBEpisode(
                series_tmdb_id=_TEST_SERIES_ID,
                season_number=1,
                episode_number=idx,
                title=f"Episodio Reale {idx}",
                overview="Trama reale",
                air_date=date(2024, 1, idx),
                runtime=30,
            )
            for idx in (1, 2, 3)
        ]
        db.add_all(eps)
        db.flush()
        ep_ids = [int(e.id) for e in eps]

        yield db, user, _TEST_SERIES_ID, ep_ids
    finally:
        outer_tx.rollback()
        with eng.begin() as restore_conn:
            install_progress_dirty_triggers(restore_conn)
        db.close()
        conn.close()
        eng.dispose()


def _clear_dirty(db: Session, user_id: int, series_id: int) -> None:
    db.execute(
        delete(UserSeriesProgressDirty).where(
            UserSeriesProgressDirty.user_id == user_id,
            UserSeriesProgressDirty.series_tmdb_id == series_id,
        )
    )
    db.flush()


def _is_marked_dirty(db: Session, user_id: int, series_id: int) -> bool:
    row = db.execute(
        select(UserSeriesProgressDirty).where(
            UserSeriesProgressDirty.user_id == user_id,
            UserSeriesProgressDirty.series_tmdb_id == series_id,
        )
    ).scalar_one_or_none()
    return row is not None


def test_pg17_op1_mark_all_episodes_watched_fails_v15_9_11_passes_v15_9_12_1(
    pg17_sandbox_session: Tuple[Session, User, int, List[int]],
) -> None:
    db, user, sid, _ep_ids = pg17_sandbox_session
    conn = db.connection()

    # A) v15.9.11 triggers -> MUST FAIL with CardinalityViolation
    for st in _v15_9_11_buggy_postgresql_ddl():
        conn.exec_driver_sql(st)

    sp = db.begin_nested()
    try:
        with pytest.raises(ProgrammingError, match="cannot affect row a second time"):
            trackers_service.mark_all_episodes_watched(db, user, sid, is_historic=False)
    finally:
        sp.rollback()
        db.expire_all()

    # B) v15.9.12.1 triggers -> MUST PASS and mark (user.id, sid) dirty
    install_progress_dirty_triggers(conn)
    _clear_dirty(db, user.id, sid)
    assert not _is_marked_dirty(db, user.id, sid)

    res = trackers_service.mark_all_episodes_watched(db, user, sid, is_historic=False)
    assert res == {"status": "success"}

    logs = (
        db.execute(
            select(UserEpisodeLog)
            .join(TMDBEpisode, TMDBEpisode.id == UserEpisodeLog.episode_id)
            .where(UserEpisodeLog.user_id == user.id, TMDBEpisode.series_tmdb_id == sid)
        )
        .scalars()
        .all()
    )
    tr = db.execute(
        select(UserSeriesTracking).where(
            UserSeriesTracking.user_id == user.id, UserSeriesTracking.series_tmdb_id == sid
        )
    ).scalar_one()
    assert len(logs) == 3
    assert tr.status == "watched"
    assert _is_marked_dirty(db, user.id, sid) is True


def test_pg17_op2_bingers_import_multiple_watches_fails_v15_9_11_passes_v15_9_12_1(
    pg17_sandbox_session: Tuple[Session, User, int, List[int]],
) -> None:
    db, user, sid, _ep_ids = pg17_sandbox_session
    conn = db.connection()

    watches_csv = (
        "type,title,tvdb_id,tmdb_id,season_number,episode_number,first_watched_at,last_watched_at,plays\n"
        f"episode,PG17 Series,12345,{sid},1,1,2026-10-01T20:00:00Z,2026-10-01T20:00:00Z,1\n"
        f"episode,PG17 Series,12345,{sid},1,2,2026-10-01T20:30:00Z,2026-10-01T20:30:00Z,1\n"
        f"episode,PG17 Series,12345,{sid},1,3,2026-10-01T21:00:00Z,2026-10-01T21:00:00Z,1\n"
    )

    # A) v15.9.11 triggers -> MUST FAIL with CardinalityViolation
    for st in _v15_9_11_buggy_postgresql_ddl():
        conn.exec_driver_sql(st)

    sp = db.begin_nested()
    try:
        up_fail = UploadFile(filename="watches.csv", file=io.BytesIO(watches_csv.encode("utf-8")))
        with pytest.raises(ProgrammingError, match="cannot affect row a second time"):
            asyncio.run(process_bingers_import(db, user, [up_fail]))
    finally:
        sp.rollback()
        db.expire_all()

    # B) v15.9.12.1 triggers -> MUST PASS and mark (user.id, sid) dirty
    install_progress_dirty_triggers(conn)
    _clear_dirty(db, user.id, sid)
    assert not _is_marked_dirty(db, user.id, sid)

    up_ok = UploadFile(filename="watches.csv", file=io.BytesIO(watches_csv.encode("utf-8")))
    report = asyncio.run(process_bingers_import(db, user, [up_ok]))
    assert report["success"] is True
    assert report["episodes_logged"] == 3
    assert report["skipped_unmatched_episodes_count"] == 0
    assert _is_marked_dirty(db, user.id, sid) is True


def test_pg17_op3_platform_rename_and_delete_cascade_fails_v15_9_11_passes_v15_9_12_1(
    pg17_sandbox_session: Tuple[Session, User, int, List[int]],
) -> None:
    db, user, sid, ep_ids = pg17_sandbox_session
    conn = db.connection()

    plat = UserTVPlatform(user_id=user.id, name="PiattaformaMultiEp")
    db.add(plat)
    db.flush()
    plat_id = int(plat.id)

    # Attach 3 single-episode logs of the SAME series to this platform (1-by-1, as via single taps)
    for eid in ep_ids:
        db.add(
            UserEpisodeLog(
                user_id=user.id,
                episode_id=eid,
                viewing_platform_id=plat_id,
                watched_at=datetime.now(timezone.utc),
            )
        )
        db.flush()

    # A) v15.9.11 triggers -> BOTH rename AND delete (ON DELETE SET NULL) MUST FAIL
    for st in _v15_9_11_buggy_postgresql_ddl():
        conn.exec_driver_sql(st)

    sp_ren = db.begin_nested()
    try:
        p_obj = db.get(UserTVPlatform, plat_id)
        assert p_obj is not None
        p_obj.name = "PiattaformaRinominataFail"
        with pytest.raises(ProgrammingError, match="cannot affect row a second time"):
            db.flush()
    finally:
        sp_ren.rollback()
        db.expire_all()

    sp_del = db.begin_nested()
    try:
        p_obj = db.get(UserTVPlatform, plat_id)
        assert p_obj is not None
        db.delete(p_obj)
        with pytest.raises(ProgrammingError, match="cannot affect row a second time"):
            db.flush()
    finally:
        sp_del.rollback()
        db.expire_all()

    # B) v15.9.12.1 triggers -> BOTH rename AND delete (ON DELETE SET NULL) MUST PASS and mark dirty
    install_progress_dirty_triggers(conn)

    # B.1 Rename
    _clear_dirty(db, user.id, sid)
    assert not _is_marked_dirty(db, user.id, sid)
    p_ok = db.get(UserTVPlatform, plat_id)
    assert p_ok is not None
    p_ok.name = "PiattaformaRinominataOK"
    db.flush()
    assert _is_marked_dirty(db, user.id, sid) is True

    # B.2 Delete (ON DELETE SET NULL cascade onto 3 tv_user_episode_logs rows)
    _clear_dirty(db, user.id, sid)
    assert not _is_marked_dirty(db, user.id, sid)
    db.delete(p_ok)
    db.flush()
    assert _is_marked_dirty(db, user.id, sid) is True

    remaining_logs = (
        db.execute(
            select(UserEpisodeLog).where(
                UserEpisodeLog.user_id == user.id,
                UserEpisodeLog.episode_id.in_(ep_ids),
            )
        )
        .scalars()
        .all()
    )
    assert len(remaining_logs) == 3
    assert all(lg.viewing_platform_id is None for lg in remaining_logs)
