"""
Test Passo 1 (v15.10.0) — Ciclo di vita client HTTP per i provider Libri:
- In produzione (event loop gestito dal lifespan) il client keep-alive condiviso viene davvero riutilizzato;
- Fuori dal lifespan ogni client locale è sempre chiuso (successo, errore, timeout, cancellazione);
- Doppio avvio e doppio spegnimento sono idempotenti;
- Allo spegnimento le attività in sottofondo terminano PRIMA di `client.aclose()`;
- Audit statico: nessun file `book_*.py` (Big Book incluso) crea client `httpx` senza chiuderli.
"""
from __future__ import annotations

import ast
import asyncio
import gc
from pathlib import Path
from typing import Any, List
from unittest.mock import patch

import httpx

from backend.domains.trackers import book_provider_runtime as rt
from backend.domains.trackers import book_providers


def _count_open_httpx_clients() -> int:
    gc.collect()
    return sum(
        1
        for obj in gc.get_objects()
        if isinstance(obj, (httpx.Client, httpx.AsyncClient)) and not getattr(obj, "is_closed", True)
    )


def test_managed_lifespan_reuses_single_shared_client_and_closes_cleanly():
    """Nel loop gestito dal lifespan: 1 solo client riusato su più ricerche, doppio startup/shutdown idempotenti."""
    book_providers.reset_provider_state_for_tests()
    seen_client_ids: List[int] = []

    async def _fake_get(self: httpx.AsyncClient, url: Any, *args: Any, **kwargs: Any) -> httpx.Response:
        seen_client_ids.append(id(self))
        return httpx.Response(
            200,
            json={"results": [], "items": [], "docs": []},
            request=httpx.Request("GET", str(url)),
        )

    async def _run() -> None:
        c1 = rt.startup_book_providers()
        c2 = rt.startup_book_providers()  # doppio avvio -> stesso identico client
        assert c1 is not None and c1 is c2
        assert rt.is_book_provider_loop_managed() is True

        with patch.object(httpx.AsyncClient, "get", new=_fake_get):
            await book_providers.search_three_providers(query="eco uno", use_persistent_db=False)
            await book_providers.search_three_providers(query="eco due", use_persistent_db=False)
            await book_providers.search_three_providers(query="eco tre", use_persistent_db=False)

        assert len(seen_client_ids) >= 6
        assert set(seen_client_ids) == {id(c1)}, "Ogni ricerca nel lifespan deve riusare lo stesso client condiviso"
        assert c1.is_closed is False

        await rt.shutdown_book_providers()
        assert c1.is_closed is True
        assert rt.is_book_provider_loop_managed() is False
        assert rt.get_shared_http_client() is None

        # Doppio spegnimento -> idempotente, nessun errore
        await rt.shutdown_book_providers()
        assert len(rt._shared_clients) == 0

    asyncio.run(_run())
    assert len(rt._shared_clients) == 0
    assert _count_open_httpx_clients() == 0


def test_unmanaged_loop_always_closes_local_client_on_ok_error_timeout_and_cancel():
    """Fuori dal lifespan: client locale sempre chiuso su successo, errore, timeout e cancellazione."""
    created_clients: List[httpx.AsyncClient] = []
    orig_create = rt._create_book_http_client

    def _track_create() -> httpx.AsyncClient:
        c = orig_create()
        created_clients.append(c)
        return c

    async def _run() -> None:
        assert rt.is_book_provider_loop_managed() is False
        assert rt.get_shared_http_client() is None

        with patch.object(rt, "_create_book_http_client", side_effect=_track_create):
            # 1) Successo
            async with rt.acquire_book_http_client() as c_ok:
                assert c_ok.is_closed is False
            assert c_ok.is_closed is True

            # 2) Errore di rete
            try:
                async with rt.acquire_book_http_client() as c_err:
                    assert c_err.is_closed is False
                    raise httpx.ConnectError("rete assente")
            except httpx.ConnectError:
                pass
            assert c_err.is_closed is True

            # 3) Timeout
            try:
                async with rt.acquire_book_http_client() as c_to:
                    assert c_to.is_closed is False
                    raise httpx.ReadTimeout("timeout")
            except httpx.ReadTimeout:
                pass
            assert c_to.is_closed is True

            # 4) Richiesta annullata (`CancelledError`)
            entered = asyncio.Event()
            holder: List[httpx.AsyncClient] = []

            async def _cancellable() -> None:
                async with rt.acquire_book_http_client() as c_can:
                    holder.append(c_can)
                    entered.set()
                    await asyncio.sleep(30.0)

            task = asyncio.create_task(_cancellable())
            await entered.wait()
            task.cancel()
            try:
                await task
            except asyncio.CancelledError:
                pass
            assert len(holder) == 1 and holder[0].is_closed is True

    asyncio.run(_run())
    assert len(created_clients) == 4
    assert all(c.is_closed for c in created_clients)
    assert len(rt._shared_clients) == 0
    assert _count_open_httpx_clients() == 0


def test_shutdown_stops_background_tasks_before_closing_shared_client():
    """Allo spegnimento le attività cache in sottofondo terminano PRIMA di `client.aclose()`."""
    events: List[str] = []

    async def _run() -> None:
        client = rt.startup_book_providers()
        assert client is not None
        orig_aclose = client.aclose

        async def _traced_aclose() -> None:
            events.append("client_aclose")
            await orig_aclose()

        client.aclose = _traced_aclose  # type: ignore[method-assign]

        started = asyncio.Event()

        async def _bg_work() -> None:
            started.set()
            try:
                await asyncio.sleep(30.0)
            except asyncio.CancelledError:
                events.append("bg_cancelled")
                raise

        bg_task = asyncio.create_task(_bg_work())
        rt.adopt_background_cache_task("open_library", bg_task)
        await started.wait()
        assert rt.active_background_cache_tasks_count() == 1

        await rt.shutdown_book_providers()
        assert rt.active_background_cache_tasks_count() == 0
        assert client.is_closed is True

    asyncio.run(_run())
    assert events == ["bg_cancelled", "client_aclose"], f"Ordine spegnimento errato: {events}"
    assert len(rt._shared_clients) == 0


def test_static_audit_all_book_modules_close_httpx_clients():
    """Nessun modulo `book_*.py` (Big Book incluso) crea `httpx.AsyncClient` o `httpx.Client` fuori da `with`."""
    trackers_dir = Path(__file__).resolve().parents[1] / "domains" / "trackers"
    violations: List[str] = []

    for py_file in sorted(trackers_dir.glob("book_*.py")):
        tree = ast.parse(py_file.read_text(encoding="utf-8"), filename=str(py_file))
        parent_map = {child: parent for parent in ast.walk(tree) for child in ast.iter_child_nodes(parent)}

        for node in ast.walk(tree):
            if not isinstance(node, ast.Call):
                continue
            func = node.func
            is_httpx_client = (
                isinstance(func, ast.Attribute)
                and isinstance(func.value, ast.Name)
                and func.value.id == "httpx"
                and func.attr in ("AsyncClient", "Client")
            )
            if not is_httpx_client:
                continue
            if py_file.name == "book_provider_runtime.py":
                # Factory dedicata `_create_book_http_client()` usata solo da `acquire_book_http_client`/`startup_book_providers`
                continue
            parent = parent_map.get(node)
            if not isinstance(parent, ast.withitem):
                violations.append(f"{py_file.name}:{node.lineno}")

    assert violations == [], f"Client httpx non protetti da context manager: {violations}"
