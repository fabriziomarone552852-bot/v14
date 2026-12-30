"""
Test d'integrazione reale su PostgreSQL 17 (`test-smart`) per `v15.9.19` Blocco 1.2:
Confronto `shadow` su snapshot unico `REPEATABLE READ READ ONLY`:
1. Scrittura concorrente durante il confronto `shadow` -> ZERO falsi positivi in `series_progress_mismatch_log`.
2. Bug reale (`watched_minutes - 1`) -> SEMPRE catturato e loggato come differenza reale.
3. Precisazione 2: riga `dirty` ANTERIORE alla riconciliazione (`marked_at <= reconcile_cutoff`) ->
   registrata come differenza reale, MAI saltata.
4. Raffica continua DOPO la riconciliazione -> 1 retry poi salto della sola serie interessata,
   contatore persistente `shadow_skipped_total` / `shadow_skipped_last_7d` esposto nella card Admin.
5. Precisazione 3: sessione della richiesta resta in `READ COMMITTED`, picco <= 1 connessione
   simultanea per singola chiamata `shadow`, e prova di carico 100 richieste concorrenti in `shadow`.
"""
from __future__ import annotations

import asyncio
from collections import Counter
from datetime import datetime, timedelta, timezone
import time
from typing import Any
from unittest.mock import patch

import httpx
import pytest
from sqlalchemy import delete, event, select, text

import backend.core.database as core_db
from backend.core.deps import create_access_token
from backend.core.models import import_all_models

import_all_models()

from backend.domains.admin.series_progress_router import build_admin_series_progress_status
from backend.domains.config.models import Config
from backend.domains.trackers.models import TMDBEpisode, TMDBSeries, UserEpisodeLog, UserSeriesTracking
from backend.domains.trackers.progress_models import (
    SeriesProgressMismatchLog,
    UserSeriesProgress,
    UserSeriesProgressDirty,
)
from backend.domains.trackers.series_progress import SeriesMetaInput, load_progress_and_watch_counts_for_metas
from backend.domains.trackers.series_progress_reader import load_progress_for_metas_configured
from backend.domains.trackers.series_progress_store import (
    ReconcileOutcome,
    get_series_progress_mode,
    reconcile_user_series_progress,
    set_series_progress_mode,
)
from backend.domains.users.models import User
from backend.main import app
from backend.tests.pg17_load_guard import require_pg17_load_process
from backend.tests.test_pg17_double_tap_v15_9_16 import require_pg17_test_smart

CONFIG_KEY_SHADOW_SKIPPED = "series_progress_shadow_skipped"


def _pick_sample_user_and_meta(db) -> tuple[int, list[SeriesMetaInput], int, int]:
    """Trova `fap_distro` e una serie seguita con almeno 1 episodio regolare per i test su `test-smart`."""
    user = db.execute(select(User).where(User.username == "fap_distro")).scalar_one()
    rows = db.execute(
        select(UserSeriesTracking, TMDBSeries)
        .join(TMDBSeries, TMDBSeries.tmdb_id == UserSeriesTracking.series_tmdb_id)
        .where(UserSeriesTracking.user_id == user.id)
        .limit(15)
    ).all()
    assert rows, "fap_distro deve avere almeno una serie seguita su test-smart"

    metas: list[SeriesMetaInput] = []
    target_sid: int | None = None
    target_ep_id: int | None = None

    for trk, ser in rows:
        metas.append(
            SeriesMetaInput(
                tmdb_id=int(ser.tmdb_id),
                tmdb_status=ser.tmdb_status,
                first_air_date=ser.first_air_date,
                tracking_status=trk.status,
                is_rewatching=bool(trk.is_rewatching),
                added_at=trk.added_at,
                updated_at=trk.updated_at,
            )
        )
        if target_ep_id is None:
            ep = db.execute(
                select(TMDBEpisode)
                .where(
                    TMDBEpisode.series_tmdb_id == ser.tmdb_id,
                    TMDBEpisode.season_number > 0,
                )
                .order_by(TMDBEpisode.season_number.asc(), TMDBEpisode.episode_number.asc())
                .limit(1)
            ).scalar_one_or_none()
            if ep is not None:
                target_sid = int(ser.tmdb_id)
                target_ep_id = int(ep.id)

    assert target_sid is not None and target_ep_id is not None
    return int(user.id), metas, target_sid, target_ep_id


def _cleanup_test_diagnostics(db, user_id: int, sids: list[int], saved_skipped_val: str | None) -> None:
    db.execute(
        delete(SeriesProgressMismatchLog).where(
            SeriesProgressMismatchLog.user_id == user_id,
            SeriesProgressMismatchLog.series_tmdb_id.in_(sids),
        )
    )
    cfg = db.get(Config, CONFIG_KEY_SHADOW_SKIPPED)
    if saved_skipped_val is None:
        if cfg is not None:
            db.delete(cfg)
    else:
        if cfg is None:
            db.add(Config(key=CONFIG_KEY_SHADOW_SKIPPED, value=saved_skipped_val))
        else:
            cfg.value = saved_skipped_val
    db.commit()


def test_pg17_shadow_repeatable_read_no_false_positive_and_real_bug_caught() -> None:
    require_pg17_test_smart()

    with core_db.SessionLocal() as setup_db:
        orig_mode = get_series_progress_mode(setup_db, bypass_cache=True)
        saved_skipped_cfg = setup_db.get(Config, CONFIG_KEY_SHADOW_SKIPPED)
        saved_skipped_val = saved_skipped_cfg.value if saved_skipped_cfg else None
        user_id, metas, target_sid, target_ep_id = _pick_sample_user_and_meta(setup_db)
        all_sids = [m.tmdb_id for m in metas]
        set_series_progress_mode(setup_db, "shadow")
        reconcile_user_series_progress(setup_db, user_id)
        setup_db.execute(
            delete(SeriesProgressMismatchLog).where(
                SeriesProgressMismatchLog.user_id == user_id,
                SeriesProgressMismatchLog.series_tmdb_id.in_(all_sids),
            )
        )
        setup_db.commit()

    inserted_log_id: int | None = None
    try:
        # 1) Scrittura concorrente committata ESATTAMENTE tra la lettura legacy e la lettura table:
        #    con snapshot unico REPEATABLE READ READ ONLY, entrambe leggono lo stesso istante -> 0 falsi positivi!
        real_legacy_fn = load_progress_and_watch_counts_for_metas
        injected_once = False

        def _legacy_with_concurrent_commit(*args: Any, **kwargs: Any) -> Any:
            nonlocal injected_once, inserted_log_id
            result = real_legacy_fn(*args, **kwargs)
            if not injected_once:
                injected_once = True
                with core_db.SessionLocal() as writer_db:
                    log = UserEpisodeLog(
                        user_id=user_id,
                        episode_id=target_ep_id,
                        watched_at=datetime.now(timezone.utc),
                    )
                    writer_db.add(log)
                    writer_db.commit()
                    inserted_log_id = int(log.id)
            return result

        with core_db.SessionLocal() as req_db:
            with patch(
                "backend.domains.trackers.series_progress_reader.load_progress_and_watch_counts_for_metas",
                side_effect=_legacy_with_concurrent_commit,
            ):
                load_progress_for_metas_configured(
                    req_db,
                    user_id,
                    metas,
                    endpoint_name="test_shadow_rr",
                    is_full_library=False,
                )
            # La sessione della richiesta NON deve mai cambiare isolamento
            iso = req_db.execute(text("SHOW transaction_isolation")).scalar_one()
            assert str(iso).lower() == "read committed"

        assert injected_once and inserted_log_id is not None

        # Precisazione 3: su una chiamata shadow pulita (senza writer_db in-process),
        # la richiesta rilascia la propria connessione prima di aprire lo snapshot -> picco <= 1!
        active_checked_out = 0
        peak_checked_out = 0

        def _on_checkout(_dbapi_conn: object, _conn_rec: object, _conn_proxy: object) -> None:
            nonlocal active_checked_out, peak_checked_out
            active_checked_out += 1
            if active_checked_out > peak_checked_out:
                peak_checked_out = active_checked_out

        def _on_checkin(_dbapi_conn: object, _conn_rec: object) -> None:
            nonlocal active_checked_out
            active_checked_out -= 1

        event.listen(core_db.engine, "checkout", _on_checkout)
        event.listen(core_db.engine, "checkin", _on_checkin)
        try:
            with core_db.SessionLocal() as pool_req_db:
                load_progress_for_metas_configured(
                    pool_req_db,
                    user_id,
                    metas,
                    endpoint_name="test_shadow_pool_peak",
                    is_full_library=False,
                )
        finally:
            event.remove(core_db.engine, "checkout", _on_checkout)
            event.remove(core_db.engine, "checkin", _on_checkin)

        assert peak_checked_out <= 1, f"Atteso picco <= 1 connessione simultanea, osservato {peak_checked_out}"
        assert active_checked_out == 0

        with core_db.SessionLocal() as check_db:
            mismatches = check_db.execute(
                select(SeriesProgressMismatchLog).where(
                    SeriesProgressMismatchLog.user_id == user_id,
                    SeriesProgressMismatchLog.series_tmdb_id.in_(all_sids),
                )
            ).scalars().all()
            assert len(mismatches) == 0, f"Falso positivo registrato con scrittura concorrente: {mismatches}"

            # 2) Bug reale (watched_minutes - 1) DEVE continuare a essere catturato!
            reconcile_user_series_progress(check_db, user_id)
            prog_row = check_db.execute(
                select(UserSeriesProgress).where(
                    UserSeriesProgress.user_id == user_id,
                    UserSeriesProgress.series_tmdb_id == target_sid,
                )
            ).scalar_one()
            orig_minutes = int(prog_row.watched_minutes or 0)
            prog_row.watched_minutes = orig_minutes + 7
            check_db.commit()

        with core_db.SessionLocal() as bug_db:
            load_progress_for_metas_configured(
                bug_db,
                user_id,
                metas,
                endpoint_name="test_shadow_bug",
                is_full_library=False,
            )

        with core_db.SessionLocal() as verify_bug_db:
            bug_rows = verify_bug_db.execute(
                select(SeriesProgressMismatchLog).where(
                    SeriesProgressMismatchLog.user_id == user_id,
                    SeriesProgressMismatchLog.series_tmdb_id == target_sid,
                )
            ).scalars().all()
            assert len(bug_rows) == 1, "Un bug reale (watched_minutes alterato) deve sempre essere loggato!"
            assert "watched_minutes" in (bug_rows[0].diff_sample or {}).get("fields", {})
    finally:
        with core_db.SessionLocal() as clean_db:
            if inserted_log_id is not None:
                clean_db.execute(delete(UserEpisodeLog).where(UserEpisodeLog.id == inserted_log_id))
            clean_db.merge(UserSeriesProgressDirty(user_id=user_id, series_tmdb_id=target_sid))
            clean_db.commit()
            reconcile_user_series_progress(clean_db, user_id)
            _cleanup_test_diagnostics(clean_db, user_id, all_sids, saved_skipped_val)
            set_series_progress_mode(clean_db, orig_mode)


def test_pg17_shadow_stale_dirty_is_error_and_concurrent_burst_is_skipped_and_counted() -> None:
    require_pg17_test_smart()

    with core_db.SessionLocal() as setup_db:
        orig_mode = get_series_progress_mode(setup_db, bypass_cache=True)
        saved_skipped_cfg = setup_db.get(Config, CONFIG_KEY_SHADOW_SKIPPED)
        saved_skipped_val = saved_skipped_cfg.value if saved_skipped_cfg else None
        user_id, metas, target_sid, _target_ep_id = _pick_sample_user_and_meta(setup_db)
        all_sids = [m.tmdb_id for m in metas]
        set_series_progress_mode(setup_db, "shadow")
        reconcile_user_series_progress(setup_db, user_id)
        _cleanup_test_diagnostics(setup_db, user_id, all_sids, None)

        status_before = build_admin_series_progress_status(setup_db)
        assert hasattr(status_before, "shadow_skipped_total")
        assert hasattr(status_before, "shadow_skipped_last_7d")
        skipped_before = status_before.shadow_skipped_total

    try:
        # 3) Precisazione 2: riga dirty ANTERIORE alla riconciliazione (orologio PG - 5 minuti)
        #    rimasta non riconciliata -> DEVE essere registrata come differenza reale, MAI saltata!
        with core_db.SessionLocal() as prep_db:
            stale_ts = prep_db.execute(text("SELECT CLOCK_TIMESTAMP() - INTERVAL '5 minutes'")).scalar_one()
            prog_row = prep_db.execute(
                select(UserSeriesProgress).where(
                    UserSeriesProgress.user_id == user_id,
                    UserSeriesProgress.series_tmdb_id == target_sid,
                )
            ).scalar_one()
            prog_row.watched_minutes = int(prog_row.watched_minutes or 0) + 11
            prep_db.merge(
                UserSeriesProgressDirty(
                    user_id=user_id,
                    series_tmdb_id=target_sid,
                    marked_at=stale_ts,
                )
            )
            prep_db.commit()

        def _noop_reconcile_unreconciled(db, uid, **kwargs):
            return ReconcileOutcome(
                recomputed_count=0,
                orphans_cleaned=0,
                lock_timed_out=True,
                unreconciled_series_ids=[target_sid],
            )

        with core_db.SessionLocal() as req_db:
            with patch(
                "backend.domains.trackers.series_progress_reader.reconcile_user_series_progress",
                side_effect=_noop_reconcile_unreconciled,
            ):
                load_progress_for_metas_configured(
                    req_db,
                    user_id,
                    metas,
                    endpoint_name="test_stale_dirty",
                    is_full_library=False,
                )

        with core_db.SessionLocal() as verify_stale_db:
            stale_mismatches = verify_stale_db.execute(
                select(SeriesProgressMismatchLog).where(
                    SeriesProgressMismatchLog.user_id == user_id,
                    SeriesProgressMismatchLog.series_tmdb_id == target_sid,
                )
            ).scalars().all()
            assert len(stale_mismatches) == 1, "Riga dirty ANTERIORE alla riconciliazione deve risultare errore reale!"
            status_after_stale = build_admin_series_progress_status(verify_stale_db)
            assert status_after_stale.shadow_skipped_total == skipped_before

            # Pulisci mismatch prima del caso 4
            verify_stale_db.execute(
                delete(SeriesProgressMismatchLog).where(
                    SeriesProgressMismatchLog.user_id == user_id,
                    SeriesProgressMismatchLog.series_tmdb_id == target_sid,
                )
            )
            verify_stale_db.commit()

        # 4) Raffica continua DOPO la riconciliazione: su entrambi i tentativi, un writer committa
        #    una riga dirty con marked_at > reconcile_cutoff DOPO reconcile -> viene saltata e contata!
        reconcile_calls = 0

        def _reconcile_followed_by_fresh_write(db, uid, **kwargs):
            nonlocal reconcile_calls
            reconcile_calls += 1
            with core_db.SessionLocal() as wdb:
                pr = wdb.execute(
                    select(UserSeriesProgress).where(
                        UserSeriesProgress.user_id == user_id,
                        UserSeriesProgress.series_tmdb_id == target_sid,
                    )
                ).scalar_one()
                pr.watched_minutes = int(pr.watched_minutes or 0) + 13
                future_ts = wdb.execute(text("SELECT CLOCK_TIMESTAMP() + INTERVAL '10 seconds'")).scalar_one()
                wdb.merge(
                    UserSeriesProgressDirty(
                        user_id=user_id,
                        series_tmdb_id=target_sid,
                        marked_at=future_ts,
                    )
                )
                wdb.commit()
            return ReconcileOutcome(
                recomputed_count=0,
                orphans_cleaned=0,
                lock_timed_out=False,
                unreconciled_series_ids=[],
            )

        with core_db.SessionLocal() as req_db:
            with patch(
                "backend.domains.trackers.series_progress_reader.reconcile_user_series_progress",
                side_effect=_reconcile_followed_by_fresh_write,
            ):
                load_progress_for_metas_configured(
                    req_db,
                    user_id,
                    metas,
                    endpoint_name="test_skip_burst",
                    is_full_library=False,
                )

        assert reconcile_calls >= 2, "Deve fare almeno 1 retry prima di saltare la serie in raffica"
        with core_db.SessionLocal() as verify_skip_db:
            burst_mismatches = verify_skip_db.execute(
                select(SeriesProgressMismatchLog).where(
                    SeriesProgressMismatchLog.user_id == user_id,
                    SeriesProgressMismatchLog.series_tmdb_id == target_sid,
                )
            ).scalars().all()
            assert len(burst_mismatches) == 0, "Confronto saltato per raffica concorrente non deve creare falsi mismatch"
            status_after_skip = build_admin_series_progress_status(verify_skip_db)
            assert status_after_skip.shadow_skipped_total == skipped_before + 1
            assert status_after_skip.shadow_skipped_last_7d >= 1
    finally:
        with core_db.SessionLocal() as clean_db:
            clean_db.merge(UserSeriesProgressDirty(user_id=user_id, series_tmdb_id=target_sid))
            clean_db.commit()
            reconcile_user_series_progress(clean_db, user_id)
            _cleanup_test_diagnostics(clean_db, user_id, all_sids, saved_skipped_val)
            set_series_progress_mode(clean_db, orig_mode)


@pytest.mark.load_pg17
def test_pg17_100_concurrent_requests_in_shadow_mode_pool_safe() -> None:
    """Precisazione 3: 100 richieste contemporanee con modalita' `shadow` attiva e TMDB lento simulato."""
    require_pg17_load_process()
    require_pg17_test_smart()

    with core_db.SessionLocal() as db:
        orig_mode = get_series_progress_mode(db, bypass_cache=True)
        set_series_progress_mode(db, "shadow")
        u_fap = db.execute(select(User).where(User.username == "fap_distro")).scalar_one()
        u_dana = db.execute(select(User).where(User.username == "dana.darc")).scalar_one()
        reconcile_user_series_progress(db, int(u_fap.id))
        reconcile_user_series_progress(db, int(u_dana.id))
        tok_fap = create_access_token({"sub": u_fap.username, "scope": "app"})
        tok_dana = create_access_token({"sub": u_dana.username, "scope": "app"})

    active_checked_out = 0
    peak_checked_out = 0

    def _on_checkout(_dbapi_conn: object, _conn_rec: object, _conn_proxy: object) -> None:
        nonlocal active_checked_out, peak_checked_out
        active_checked_out += 1
        if active_checked_out > peak_checked_out:
            peak_checked_out = active_checked_out

    def _on_checkin(_dbapi_conn: object, _conn_rec: object) -> None:
        nonlocal active_checked_out
        active_checked_out -= 1

    event.listen(core_db.engine, "checkout", _on_checkout)
    event.listen(core_db.engine, "checkin", _on_checkin)

    class _FakeSlowResp:
        status_code = 200
        text = "{}"
        headers: dict[str, str] = {"content-type": "application/json"}

        def __init__(self, url_str: str) -> None:
            self._url_str = url_str

        def raise_for_status(self) -> None:
            return None

        def json(self) -> dict[str, Any]:
            if "/watch/providers" in self._url_str:
                return {"id": 999999991, "results": {"IT": {}}}
            return {"results": [], "items": [], "docs": [], "genres": []}

    real_async_get = httpx.AsyncClient.get

    async def _slow_external_get(self: Any, url: Any, *args: Any, **kwargs: Any) -> Any:
        u_str = str(url)
        if any(h in u_str for h in ("themoviedb.org", "googleapis.com", "itunes.apple.com", "openlibrary.org")):
            await asyncio.sleep(0.6)
            return _FakeSlowResp(u_str)
        return await real_async_get(self, url, *args, **kwargs)

    try:
        async def _execute_burst() -> tuple[float, list[tuple[str, int, float]]]:
            nonlocal peak_checked_out
            import anyio.to_thread

            anyio.to_thread.current_default_thread_limiter().total_tokens = (
                core_db.settings.threadpool_max_tokens
            )
            transport = httpx.ASGITransport(app=app, raise_app_exceptions=False)
            async with httpx.AsyncClient(
                transport=transport, base_url="http://testserver", timeout=25.0
            ) as client:
                await client.get("/health")
                peak_checked_out = active_checked_out
                h_fap = {"Authorization": f"Bearer {tok_fap}"}
                h_dana = {"Authorization": f"Bearer {tok_dana}"}

                async def _timed(
                    kind: str,
                    path: str,
                    hdrs: dict[str, str] | None = None,
                    delay: float = 0.0,
                ) -> tuple[str, int, float]:
                    if delay > 0:
                        await asyncio.sleep(delay)
                    t0 = time.perf_counter()
                    resp = await client.get(path, headers=hdrs)
                    return kind, resp.status_code, (time.perf_counter() - t0) * 1000.0

                tasks = []
                # 30 chiamate shadow reali (/series/summary + /diary/next)
                for i in range(15):
                    tasks.append(_timed("shadow_summary", "/trackers/series/summary", h_fap if i % 2 == 0 else h_dana))
                for i in range(15):
                    tasks.append(_timed("shadow_diary", "/trackers/diary/next", h_dana if i % 2 == 0 else h_fap))
                # 30 richieste async con TMDB lento
                for i in range(30):
                    tasks.append(_timed("tmdb_async", "/trackers/series/999999991/providers", h_fap if i % 2 == 0 else h_dana))
                # 30 richieste DB miste
                for _ in range(15):
                    tasks.append(_timed("sync_db", "/shopping/products", h_fap))
                for _ in range(15):
                    tasks.append(_timed("sync_db", "/tasks", h_dana))
                # 10 sonde /health
                for i in range(10):
                    tasks.append(_timed("health", "/health", None, delay=0.05 * (i + 1)))

                assert len(tasks) == 100
                t_start = time.perf_counter()
                with patch.object(httpx.AsyncClient, "get", new=_slow_external_get):
                    out = list(await asyncio.gather(*tasks))
                return time.perf_counter() - t_start, out

        wall_s, outcomes = asyncio.run(_execute_burst())
        max_pool_cap = core_db.settings.db_pool_size + core_db.settings.db_max_overflow
        print(
            f"\n[SHADOW_LOAD_100] wall={wall_s:.2f}s | peak_checked_out={peak_checked_out}/{max_pool_cap} "
            f"| active_after={active_checked_out}"
        )
        for cat in ("shadow_summary", "shadow_diary", "tmdb_async", "sync_db", "health"):
            cat_rows = [(code, dt) for kind, code, dt in outcomes if kind == cat]
            lats = sorted(dt for _, dt in cat_rows)
            codes = dict(Counter(code for code, _ in cat_rows))
            p50 = lats[len(lats) // 2]
            p95 = lats[min(len(lats) - 1, int(len(lats) * 0.95))]
            print(f"  - {cat:15s}: n={len(lats):2d} codes={codes} p50={p50:.1f}ms p95={p95:.1f}ms max={lats[-1]:.1f}ms")

        assert all(code == 200 for _, code, _ in outcomes), outcomes
        health_lats = [dt for kind, _, dt in outcomes if kind == "health"]
        assert max(health_lats) < 500.0, f"/health rallentato in shadow load: {health_lats}"
        assert peak_checked_out <= max_pool_cap
        assert active_checked_out == 0
    finally:
        event.remove(core_db.engine, "checkout", _on_checkout)
        event.remove(core_db.engine, "checkin", _on_checkin)
        with core_db.SessionLocal() as restore_db:
            set_series_progress_mode(restore_db, orig_mode)
