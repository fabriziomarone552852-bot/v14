"""
Verifica PostgreSQL 17 (`test-smart`) per `v15.9.16` (`deps.py` & `concurrency.py`):
- Punto 3/6 (Serie TV + `user_series_progress`): spunta episodio, modifica log e rimozione spunta
  con verifica `0` dirty residui, `0` discrepanze di coerenza e `0` discrepanze shadow.
- Punto 4 (`BackgroundTasks`): verifica che i job in background partano dopo la chiusura della
  sessione della richiesta aprendo sessioni proprie senza `DetachedInstanceError` / connessioni perse.
- Punto 5 (Rollback & Pool): un errore a metà di una scrittura (`db.add` + `db.flush` + eccezione
  prima di `db.commit()`) annulla la transazione su PostgreSQL e restituisce la connessione pulita
  al `QueuePool` (`checkedout() == 0`), sia in `Depends(get_db)` sia in `run_with_db_in_thread`.
"""
from __future__ import annotations

import asyncio
from datetime import datetime, timezone
from typing import Any

from fastapi import APIRouter, Depends
import httpx
from sqlalchemy import delete, func, select
from sqlalchemy.orm import Session

import backend.core.database as core_db
from backend.core.concurrency import run_with_db_in_thread
from backend.core.deps import create_access_token, get_current_app_user, get_db
from backend.core.models import import_all_models

import_all_models()

from backend.domains.tasks.models import Task
from backend.domains.trackers.models import (
    TMDBEpisode,
    TMDBSeries,
    UserEpisodeLog,
    UserSeriesTracking,
)
from backend.domains.trackers.progress_models import (
    SeriesProgressMismatchLog,
    UserSeriesProgressDirty,
)
from backend.domains.trackers.runtime_backfill_guard import reset_runtime_backfill_guard_state
from backend.domains.trackers.series_progress import (
    SeriesMetaInput,
    load_progress_and_watch_counts_for_metas,
)
from backend.domains.trackers.series_progress_diagnostics import compare_progress_maps
from backend.domains.trackers.series_progress_jobs import _compare_stored_rows
from backend.domains.trackers.series_progress_reader import (
    _query_stored_rows_for_user,
    load_progress_from_table,
)
from backend.domains.trackers.series_progress_store import batch_compute_stored_rows
from backend.domains.users.models import User
from backend.main import app
from backend.scripts.stress_env_guard import assert_test_smart_only
from backend.tests.test_pg17_double_tap_v15_9_16 import require_pg17_test_smart

_ROLLBACK_TASK_TITLE = "[ROLLBACK_MID_WRITE_15_9_16]"
_TEST_EP_NOTES = ("Test spunta v15.9.16", "Test modifica v15.9.16")


def _cleanup_mew_test_logs(db: Session, fap_id: int, mew_ep_id: int) -> None:
    db.execute(
        delete(UserEpisodeLog).where(
            UserEpisodeLog.user_id == fap_id,
            UserEpisodeLog.episode_id == mew_ep_id,
            UserEpisodeLog.notes.in_(_TEST_EP_NOTES),
        )
    )
    tr_mew = db.scalar(
        select(UserSeriesTracking).where(
            UserSeriesTracking.user_id == fap_id,
            UserSeriesTracking.series_tmdb_id == 46345,
        )
    )
    if tr_mew is not None and tr_mew.status != "to_watch":
        tr_mew.status = "to_watch"
    db.commit()


def assert_zero_series_progress_discrepancies(uid: int) -> None:
    now_utc = datetime.now(timezone.utc)
    with core_db.SessionLocal() as db:
        conn = db.connection()
        dirty_cnt = int(
            conn.execute(
                select(func.count())
                .select_from(UserSeriesProgressDirty)
                .where(UserSeriesProgressDirty.user_id == uid)
            ).scalar_one()
        )
        assert dirty_cnt == 0, f"Dirty residui per user {uid}: {dirty_cnt}"

        trk_rows = conn.execute(
            select(
                UserSeriesTracking.series_tmdb_id,
                TMDBSeries.tmdb_status,
                TMDBSeries.first_air_date,
                UserSeriesTracking.status,
                UserSeriesTracking.is_rewatching,
                UserSeriesTracking.added_at,
                UserSeriesTracking.updated_at,
            )
            .join(TMDBSeries, TMDBSeries.tmdb_id == UserSeriesTracking.series_tmdb_id)
            .where(UserSeriesTracking.user_id == uid)
        ).all()
        sids = [int(r[0]) for r in trk_rows]
        stored_map = _query_stored_rows_for_user(conn, uid, now_utc)
        expected_map = batch_compute_stored_rows(conn, uid, sids, computed_at=now_utc)
        assert set(stored_map.keys()) == set(sids)
        for sid in sids:
            assert not _compare_stored_rows(stored_map[sid], expected_map[sid]), f"Mismatch serie {sid}"

        metas = [
            SeriesMetaInput(
                tmdb_id=int(r[0]),
                tmdb_status=r[1],
                first_air_date=r[2],
                tracking_status=str(r[3]),
                is_rewatching=bool(r[4]),
                added_at=r[5],
                updated_at=r[6],
            )
            for r in trk_rows
        ]
        for inc_plat in (True, False):
            leg_map, _ = load_progress_and_watch_counts_for_metas(
                db, uid, metas, now_utc=now_utc, include_platforms=inc_plat
            )
            tbl_map = load_progress_from_table(
                db,
                uid,
                metas,
                effective_now=now_utc,
                include_platforms=inc_plat,
                is_full_library=True,
            )
            assert compare_progress_maps(leg_map, tbl_map, compare_platforms=inc_plat) == {}


def test_pg17_mid_write_rollback_background_tasks_and_series_progress_coherence() -> None:
    require_pg17_test_smart()

    with core_db.SessionLocal() as db:
        assert_test_smart_only(db)
        db.execute(delete(Task).where(Task.titolo == _ROLLBACK_TASK_TITLE))
        db.commit()
        fap = db.execute(select(User).where(User.username == "fap_distro")).scalar_one()
        dana = db.execute(select(User).where(User.username == "dana.darc")).scalar_one()
        fap_id, dana_id = fap.id, dana.id
        fap_token = create_access_token({"sub": fap.username, "scope": "app"})
        dana_token = create_access_token({"sub": dana.username, "scope": "app"})
        mew_ep_id = int(
            db.execute(
                select(TMDBEpisode.id).where(
                    TMDBEpisode.series_tmdb_id == 46345,
                    TMDBEpisode.season_number == 1,
                    TMDBEpisode.episode_number == 1,
                )
            ).scalar_one()
        )
        _cleanup_mew_test_logs(db, fap_id, mew_ep_id)
        mismatch_before = int(
            db.scalar(select(func.count()).select_from(SeriesProgressMismatchLog)) or 0
        )

    probe_router = APIRouter()

    @probe_router.post("/__test_v15_9_16_mid_write_fail")
    def _mid_write_fail_sync(
        db: Session = Depends(get_db),
        current_user: User = Depends(get_current_app_user),
    ) -> dict[str, Any]:
        t = Task(user_id=current_user.id, titolo=_ROLLBACK_TASK_TITLE)
        db.add(t)
        db.flush()
        assert t.id is not None
        raise RuntimeError("Simulazione errore a metà scrittura prima del commit")

    app.include_router(probe_router)
    created_ep_log_id: int | None = None

    try:
        async def _scenario() -> None:
            nonlocal created_ep_log_id
            transport = httpx.ASGITransport(app=app, raise_app_exceptions=False)
            async with httpx.AsyncClient(
                transport=transport, base_url="http://testserver", timeout=30.0
            ) as client:
                fap_hdrs = {"Authorization": f"Bearer {fap_token}"}
                dana_hdrs = {"Authorization": f"Bearer {dana_token}"}

                # 1) PUNTO 5: Errore a metà scrittura (Depends(get_db) + run_with_db_in_thread)
                r_fail = await client.post("/__test_v15_9_16_mid_write_fail", headers=fap_hdrs)
                assert r_fail.status_code == 500

                def _failing_thread_write(db_t: Session) -> None:
                    t2 = Task(user_id=fap_id, titolo=_ROLLBACK_TASK_TITLE)
                    db_t.add(t2)
                    db_t.flush()
                    assert t2.id is not None
                    raise RuntimeError("Errore a metà scrittura in run_with_db_in_thread")

                try:
                    await run_with_db_in_thread(_failing_thread_write)
                    raise AssertionError("Doveva sollevare RuntimeError")
                except RuntimeError:
                    pass

                assert core_db.engine.pool.checkedout() == 0
                with core_db.SessionLocal() as db_chk:
                    leaked_cnt = db_chk.scalar(
                        select(func.count()).select_from(Task).where(Task.titolo == _ROLLBACK_TASK_TITLE)
                    )
                    assert leaked_cnt == 0

                # Richiesta successiva sullo stesso pool deve funzionare senza InFailedSqlTransaction
                assert (await client.get("/tasks", headers=fap_hdrs)).status_code == 200
                assert core_db.engine.pool.checkedout() == 0

                # 2) PUNTO 4: BackgroundTasks dopo chiusura sessione HTTP (senza chiamate TMDB live esterne)
                from unittest.mock import patch as _patch

                reset_runtime_backfill_guard_state()
                with _patch(
                    "backend.domains.trackers.runtime_backfill_guard.backfill_series_episode_runtimes_nonblocking",
                    return_value=[],
                ):
                    r_fs = await client.get("/trackers/series/full-stats", headers=fap_hdrs)
                    assert r_fs.status_code == 200

                # 3) PUNTO 3 & 6: Serie TV spunta -> modifica -> rimozione + 0 discrepanze user_series_progress
                r_ep_add = await client.post(
                    f"/trackers/episodes/{mew_ep_id}/logs",
                    headers=fap_hdrs,
                    json={"rating": 8, "notes": "Test spunta v15.9.16"},
                )
                assert r_ep_add.status_code == 201, r_ep_add.text
                created_ep_log_id = r_ep_add.json()["logs"][-1]["id"]

                assert (await client.get("/trackers/series/summary", headers=fap_hdrs)).status_code == 200
                assert (await client.get("/trackers/diary/next", headers=fap_hdrs)).status_code == 200
                assert_zero_series_progress_discrepancies(fap_id)

                r_ep_upd = await client.patch(
                    f"/trackers/episodes/logs/{created_ep_log_id}",
                    headers=fap_hdrs,
                    json={"rating": 9, "notes": "Test modifica v15.9.16"},
                )
                assert r_ep_upd.status_code == 200, r_ep_upd.text
                assert (await client.get("/trackers/series/summary", headers=fap_hdrs)).status_code == 200
                assert_zero_series_progress_discrepancies(fap_id)

                r_ep_del = await client.delete(
                    f"/trackers/episodes/logs/{created_ep_log_id}", headers=fap_hdrs
                )
                assert r_ep_del.status_code == 200, r_ep_del.text
                created_ep_log_id = None

                assert (await client.get("/trackers/series/summary", headers=fap_hdrs)).status_code == 200
                assert (await client.get("/trackers/diary/next", headers=fap_hdrs)).status_code == 200
                assert (await client.get("/trackers/series/summary", headers=dana_hdrs)).status_code == 200
                assert_zero_series_progress_discrepancies(fap_id)
                assert_zero_series_progress_discrepancies(dana_id)

        asyncio.run(_scenario())

        assert core_db.engine.pool.checkedout() == 0
        with core_db.SessionLocal() as db:
            mismatch_after = int(
                db.scalar(select(func.count()).select_from(SeriesProgressMismatchLog)) or 0
            )
            assert mismatch_after == mismatch_before
            tr_mew = db.scalar(
                select(UserSeriesTracking).where(
                    UserSeriesTracking.user_id == fap_id,
                    UserSeriesTracking.series_tmdb_id == 46345,
                )
            )
            if tr_mew is not None and tr_mew.status != "to_watch":
                tr_mew.status = "to_watch"
                db.commit()
    finally:
        app.router.routes = [
            rt
            for rt in app.router.routes
            if getattr(rt, "path", None) != "/__test_v15_9_16_mid_write_fail"
        ]
        if created_ep_log_id is not None:
            with core_db.SessionLocal() as db:
                db.execute(delete(UserEpisodeLog).where(UserEpisodeLog.id == created_ep_log_id))
                db.commit()
        with core_db.SessionLocal() as db:
            _cleanup_mew_test_logs(db, fap_id, mew_ep_id)
            db.execute(delete(Task).where(Task.titolo == _ROLLBACK_TASK_TITLE))
            db.commit()
