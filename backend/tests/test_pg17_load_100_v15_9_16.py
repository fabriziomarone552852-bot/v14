"""
Test d'integrazione reale su PostgreSQL 17 (`test-smart`, utente `vita_test`) per `v15.9.16`:
Requisito 2 — Prova di carico da 100 richieste contemporanee miste su `test-smart`:
- 35 richieste alle route Serie TV in allowlist con TMDB lento simulato (`0.8 s`);
- 25 richieste async Film/Libri con HTTP esterno lento (`0.8 s`);
- 30 richieste DB sincrone (`/shopping/products`, `/tasks`, `/trackers/series/summary`);
- 10 sonde `GET /health` scaglionate durante il picco.
Verifica: ZERO `QueuePool limit`, ZERO `5xx`, `/health` sempre `200 OK` e rapido,
picco connessioni DB <= capienza `QueuePool` e `0` connessioni residue a fine raffica.
"""
from __future__ import annotations

import asyncio
from collections import Counter
import statistics
import time
from typing import Any
from unittest.mock import patch

import httpx
import pytest
from sqlalchemy import event, select, text

import backend.core.database as core_db
from backend.core.deps import create_access_token
from backend.core.models import import_all_models

import_all_models()

from backend.domains.users.models import User
from backend.main import app
from backend.tests.pg17_load_guard import require_pg17_load_process
from backend.tests.test_pg17_double_tap_v15_9_16 import require_pg17_test_smart


@pytest.mark.load_pg17
def test_pg17_100_concurrent_mixed_requests_with_slow_series_tmdb_and_fast_health() -> None:
    require_pg17_load_process()
    require_pg17_test_smart()

    with core_db.SessionLocal() as db:
        u_fap = db.execute(select(User).where(User.username == "fap_distro")).scalar_one()
        u_dana = db.execute(select(User).where(User.username == "dana.darc")).scalar_one()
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

    class _FakeSlowExternalResponse:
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
        if any(
            host in u_str
            for host in (
                "themoviedb.org",
                "googleapis.com",
                "itunes.apple.com",
                "openlibrary.org",
            )
        ):
            await asyncio.sleep(0.8)
            return _FakeSlowExternalResponse(u_str)
        return await real_async_get(self, url, *args, **kwargs)

    # Misura la latenza di rete base verso PostgreSQL (`SELECT 1` su connessione calda)
    # per rendere il budget di wall-time e `/health` indipendente dalla rete (LAN vs VPN/remota)
    # senza allentare la soglia in LAN (con RTT ~2ms -> budget 18.6s, piu' severo dei 20s fissi).
    with core_db.engine.connect() as ping_conn:
        ping_conn.execute(text("SELECT 1")).scalar()
        rtt_samples_s: list[float] = []
        for _ in range(5):
            t_ping = time.perf_counter()
            ping_conn.execute(text("SELECT 1")).scalar()
            rtt_samples_s.append(time.perf_counter() - t_ping)
    baseline_rtt_s = statistics.median(rtt_samples_s)
    baseline_rtt_ms = baseline_rtt_s * 1000.0
    wall_budget_s = 18.0 + min(30.0, baseline_rtt_s * 300.0)
    health_budget_ms = max(500.0, baseline_rtt_ms * 10.0)

    try:
        async def _execute_burst() -> tuple[float, list[tuple[str, int, float]]]:
            nonlocal peak_checked_out
            import anyio.to_thread

            anyio.to_thread.current_default_thread_limiter().total_tokens = (
                core_db.settings.threadpool_max_tokens
            )
            transport = httpx.ASGITransport(app=app, raise_app_exceptions=False)
            async with httpx.AsyncClient(
                transport=transport,
                base_url="http://testserver",
                timeout=max(25.0, wall_budget_s + 10.0),
            ) as client:
                await client.get("/health")
                await client.get(
                    "/shopping/config", headers={"Authorization": f"Bearer {tok_fap}"}
                )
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
                for i in range(35):
                    tasks.append(
                        _timed(
                            "serie_tv_async",
                            "/trackers/series/999999991/providers",
                            h_fap if i % 2 == 0 else h_dana,
                        )
                    )
                for _ in range(15):
                    tasks.append(
                        _timed("movie_async", "/trackers/movies/999999992/providers", h_fap)
                    )
                for _ in range(10):
                    tasks.append(
                        _timed("book_async", "/trackers/books/search?query=tolkien", h_dana)
                    )
                for _ in range(10):
                    tasks.append(_timed("sync_db", "/shopping/products", h_fap))
                for _ in range(10):
                    tasks.append(_timed("sync_db", "/tasks", h_dana))
                for _ in range(10):
                    tasks.append(_timed("sync_db", "/trackers/series/summary", h_dana))
                for i in range(10):
                    tasks.append(_timed("health", "/health", None, delay=0.05 * (i + 1)))

                assert len(tasks) == 100
                t_start = time.perf_counter()
                with patch.object(httpx.AsyncClient, "get", new=_slow_external_get):
                    out = list(await asyncio.gather(*tasks))
                return time.perf_counter() - t_start, out

        wall_s, outcomes = asyncio.run(_execute_burst())

        print(
            f"\n[LOAD_TEST_AFTER] wall={wall_s:.2f}s (budget={wall_budget_s:.2f}s, "
            f"baseline_rtt={baseline_rtt_ms:.1f}ms) | peak_checked_out={peak_checked_out}/"
            f"{core_db.settings.db_pool_size + core_db.settings.db_max_overflow} | active_after={active_checked_out}"
        )
        for cat in ("serie_tv_async", "movie_async", "book_async", "sync_db", "health"):
            cat_rows = [(code, dt) for kind, code, dt in outcomes if kind == cat]
            lats = sorted(dt for _, dt in cat_rows)
            codes = dict(Counter(code for code, _ in cat_rows))
            p50 = lats[len(lats) // 2]
            p95 = lats[min(len(lats) - 1, int(len(lats) * 0.95))]
            print(
                f"  - {cat:15s}: n={len(lats):2d} codes={codes} "
                f"min={lats[0]:.1f}ms p50={p50:.1f}ms p95={p95:.1f}ms max={lats[-1]:.1f}ms"
            )

        statuses = [code for _, code, _ in outcomes]
        assert all(code == 200 for code in statuses), outcomes

        health_lats = [dt for kind, _, dt in outcomes if kind == "health"]
        assert len(health_lats) == 10
        assert max(health_lats) < health_budget_ms, (
            f"/health rallentato sotto carico: {health_lats} "
            f"(budget={health_budget_ms:.1f}ms, rtt={baseline_rtt_ms:.1f}ms)"
        )

        max_pool_cap = core_db.settings.db_pool_size + core_db.settings.db_max_overflow
        assert peak_checked_out <= max_pool_cap
        assert active_checked_out == 0
        assert wall_s < wall_budget_s, (
            f"Raffica troppo lenta ({wall_s:.2f}s > budget {wall_budget_s:.2f}s, "
            f"baseline_rtt={baseline_rtt_ms:.1f}ms)"
        )
    finally:
        event.remove(core_db.engine, "checkout", _on_checkout)
        event.remove(core_db.engine, "checkin", _on_checkin)
