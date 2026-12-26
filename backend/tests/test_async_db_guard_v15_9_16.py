"""
Test statici e unitari per `v15.9.16` (`TECH-011`):
1. Guardia statica su tutte le `APIRoute` di `backend.main:app`:
   - `SERIES_SHADOW_TRIAL_ALLOWLIST` contiene esattamente le `9` route Serie TV invariate
     durante il periodo di prova `shadow` (`27-34` e `40` della Tabella A.1);
   - ZERO route `async def` fuori allowlist dipendono da `get_db` o ricevono `Session`
     (né direttamente né transitivamente attraverso `get_current_app_user`);
   - Analisi AST su `backend/`: ZERO funzioni `async def` fuori dai moduli Serie TV in
     prova aprono `SessionLocal()` o file `open(...)` direttamente sull'event loop.
2. Verifica `KeyedThreadLocks` e `KeyedAsyncLocks` (Requisito 3):
   - Un lock in uso o con waiter in coda (`active_refs > 0`) non viene MAI eliminato né
     sostituito con un'istanza diversa, anche in caso di `CancelledError` su un waiter;
   - A fine utilizzo (`active_refs == 0`) il registro torna a `0` chiavi (`0` memory leak).
3. Verifica `SQLQueryCounter` / `assert_constant_sql_queries` (Requisito A.4).
"""
from __future__ import annotations

import ast
import asyncio
import inspect
import pathlib
import threading
import time
from concurrent.futures import ThreadPoolExecutor

import pytest
from fastapi.dependencies.models import Dependant
from fastapi.routing import APIRoute
from sqlalchemy import Column, Integer, String, create_engine, select
from sqlalchemy.orm import DeclarativeBase, Session

from backend.core.concurrency import KeyedAsyncLocks, KeyedThreadLocks
from backend.core.deps import get_db
from backend.main import app
from backend.tests.sql_query_counter import assert_constant_sql_queries, count_sql_queries

# Le ESATTE 9 route Serie TV invariate per la regola A.5 (periodo di prova shadow in corso):
# Tabella A.1 righe #27, #28, #29, #30, #31, #32, #33, #34 e #40.
SERIES_SHADOW_TRIAL_ALLOWLIST: frozenset[tuple[str, str]] = frozenset(
    {
        ("POST", "/trackers/series"),  # #27 add_series
        ("POST", "/trackers/series/sync-providers"),  # #28 sync_series_providers
        ("POST", "/trackers/series/sync-credits"),  # #29 sync_series_credits
        ("GET", "/trackers/series/{tmdb_id}"),  # #30 get_series_detail
        ("POST", "/trackers/series/{tmdb_id}/seasons/{season_number}/logs"),  # #31 add_season_log
        ("POST", "/trackers/lists/{list_id}/items"),  # #32 add_item_to_list
        ("GET", "/trackers/series/{tmdb_id}/providers"),  # #33 get_series_providers
        ("GET", "/trackers/series/{tmdb_id}/preview"),  # #34 get_series_preview
        ("POST", "/trackers/sync/bingers/import"),  # #40 import_bingers_data
    }
)

# Moduli Serie TV invariati durante il periodo di prova shadow (A.5)
SERIES_SHADOW_TRIAL_MODULES: frozenset[str] = frozenset(
    {
        "backend/domains/trackers/service.py",
        "backend/domains/trackers/bingers_prefetch.py",
    }
)


def _dependant_uses_get_db_or_session(dependant: Dependant) -> bool:
    if dependant.call is get_db:
        return True
    if dependant.call is not None:
        sig = inspect.signature(dependant.call)
        for param in sig.parameters.values():
            ann = str(param.annotation)
            if "Session" in ann and param.default is not None:
                return True
    for sub in dependant.dependencies:
        if _dependant_uses_get_db_or_session(sub):
            return True
    return False


def test_exact_9_series_allowlist_and_zero_other_async_routes_with_db() -> None:
    assert len(SERIES_SHADOW_TRIAL_ALLOWLIST) == 9

    found_allowlisted: set[tuple[str, str]] = set()
    violations: list[str] = []

    for route in app.routes:
        if not isinstance(route, APIRoute):
            continue
        if not inspect.iscoroutinefunction(route.endpoint):
            continue

        uses_db = _dependant_uses_get_db_or_session(route.dependant)
        for method in sorted(route.methods or ()):
            if method in ("HEAD", "OPTIONS"):
                continue
            key = (method, route.path)
            if key in SERIES_SHADOW_TRIAL_ALLOWLIST:
                found_allowlisted.add(key)
                if not uses_db:
                    violations.append(
                        f"Route {key} non usa più get_db: rimuoverla da SERIES_SHADOW_TRIAL_ALLOWLIST!"
                    )
            elif uses_db:
                violations.append(
                    f"VIOLAZIONE TECH-011: route async {method} {route.path} ({route.endpoint.__name__}) "
                    "dipende da get_db / Session!"
                )

    assert found_allowlisted == SERIES_SHADOW_TRIAL_ALLOWLIST
    assert not violations, "\n".join(violations)


def test_ast_no_direct_sessionlocal_or_file_open_in_async_functions() -> None:
    backend_root = pathlib.Path(__file__).resolve().parents[1]
    repo_root = backend_root.parent
    violations: list[str] = []

    for py_file in sorted(backend_root.rglob("*.py")):
        if "tests" in py_file.parts or "alembic" in py_file.parts or "scripts" in py_file.parts:
            continue
        rel = py_file.relative_to(repo_root).as_posix()
        tree = ast.parse(py_file.read_text(encoding="utf-8"), filename=rel)

        for node in ast.walk(tree):
            if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)) and node.name == "get_db":
                if rel != "backend/core/deps.py":
                    violations.append(
                        f"{rel}:{node.lineno} definisce un get_db() locale duplicato invece di usare backend.core.deps.get_db"
                    )
            if not isinstance(node, ast.AsyncFunctionDef):
                continue
            # Ispeziona solo le chiamate dirette della coroutine (non funzioni sync annidate passate a to_thread)
            stack: list[ast.AST] = list(node.body)
            while stack:
                curr = stack.pop()
                if isinstance(curr, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
                    continue
                if isinstance(curr, ast.Call):
                    fn_src = ast.unparse(curr.func)
                    if fn_src in ("SessionLocal", "core_db.SessionLocal") and rel not in SERIES_SHADOW_TRIAL_MODULES:
                        # Ammesso solo se è l'oggetto di get_db stesso in backend/core/deps.py
                        if not (rel == "backend/core/deps.py" and node.name == "get_db"):
                            violations.append(
                                f"{rel}:{curr.lineno} async def {node.name} chiama {fn_src}() direttamente sull'event loop"
                            )
                    if fn_src == "open":
                        violations.append(
                            f"{rel}:{curr.lineno} async def {node.name} chiama open() sincrono sull'event loop"
                        )
                stack.extend(ast.iter_child_nodes(curr))

    assert not violations, "\n".join(violations)


def test_keyed_thread_locks_never_evict_in_use_lock() -> None:
    locks: KeyedThreadLocks[str] = KeyedThreadLocks()
    overlap_errors: list[str] = []
    in_critical_section = 0
    guard = threading.Lock()
    first_entered = threading.Event()
    release_first = threading.Event()

    def _holder() -> int:
        nonlocal in_critical_section
        with locks.acquire("shared-key"):
            entry_id = id(locks._entries["shared-key"].lock)
            with guard:
                in_critical_section += 1
                if in_critical_section > 1:
                    overlap_errors.append("Mutua esclusione violata!")
            first_entered.set()
            release_first.wait(timeout=3.0)
            with guard:
                in_critical_section -= 1
            return entry_id

    def _waiter() -> int:
        nonlocal in_critical_section
        first_entered.wait(timeout=3.0)
        with locks.acquire("shared-key"):
            entry_id = id(locks._entries["shared-key"].lock)
            with guard:
                in_critical_section += 1
                if in_critical_section > 1:
                    overlap_errors.append("Mutua esclusione violata dal waiter!")
            time.sleep(0.01)
            with guard:
                in_critical_section -= 1
            return entry_id

    with ThreadPoolExecutor(max_workers=12) as pool:
        f_holder = pool.submit(_holder)
        assert first_entered.wait(timeout=3.0)
        f_waiters = [pool.submit(_waiter) for _ in range(8)]
        # Attendi che i waiter siano registrati sul lock
        deadline = time.time() + 2.0
        while locks.get_ref_count("shared-key") < 9 and time.time() < deadline:
            time.sleep(0.005)
        assert locks.get_ref_count("shared-key") == 9
        # Anche usando e rilasciando altre 50 chiavi, "shared-key" NON viene mai toccata
        for idx in range(50):
            with locks.acquire(f"other-{idx}"):
                pass
        assert locks.get_ref_count("shared-key") == 9

        release_first.set()
        holder_lock_id = f_holder.result(timeout=5.0)
        waiter_lock_ids = [fw.result(timeout=5.0) for fw in f_waiters]

    assert not overlap_errors
    assert all(lid == holder_lock_id for lid in waiter_lock_ids)
    assert locks.active_keys_count == 0

    # Verifica rientranza sullo stesso thread (servizio + repository sulla stessa chiave)
    with locks.acquire("reentrant-key"):
        assert locks.get_ref_count("reentrant-key") == 1
        with locks.acquire("reentrant-key"):
            assert locks.get_ref_count("reentrant-key") == 2
        assert locks.get_ref_count("reentrant-key") == 1
    assert locks.active_keys_count == 0


def test_keyed_async_locks_never_evict_in_use_even_on_waiter_cancellation() -> None:
    async def _scenario() -> None:
        locks: KeyedAsyncLocks[str] = KeyedAsyncLocks()
        in_cs = 0
        overlap = False
        holder_ready = asyncio.Event()
        release_holder = asyncio.Event()
        observed_lock_ids: list[int] = []

        async def _holder() -> None:
            nonlocal in_cs, overlap
            async with locks.acquire("k"):
                observed_lock_ids.append(id(locks._loop_dict()["k"].lock))
                in_cs += 1
                if in_cs > 1:
                    overlap = True
                holder_ready.set()
                await release_holder.wait()
                in_cs -= 1

        async def _waiter() -> None:
            nonlocal in_cs, overlap
            async with locks.acquire("k"):
                observed_lock_ids.append(id(locks._loop_dict()["k"].lock))
                in_cs += 1
                if in_cs > 1:
                    overlap = True
                await asyncio.sleep(0.01)
                in_cs -= 1

        t_holder = asyncio.create_task(_holder())
        await holder_ready.wait()

        t_cancelled = asyncio.create_task(_waiter())
        t_survivor = asyncio.create_task(_waiter())
        await asyncio.sleep(0.02)
        assert locks.get_ref_count("k") == 3

        # Cancella il primo waiter mentre il lock è detenuto da t_holder
        t_cancelled.cancel()
        with pytest.raises(asyncio.CancelledError):
            await t_cancelled

        # Il lock di t_holder e t_survivor è ancora intatto (ref_count == 2)
        assert locks.get_ref_count("k") == 2
        release_holder.set()
        await asyncio.gather(t_holder, t_survivor)

        assert not overlap
        assert len(observed_lock_ids) == 2
        assert observed_lock_ids[0] == observed_lock_ids[1]
        assert locks.active_keys_count == 0

    asyncio.run(_scenario())


class _SampleBase(DeclarativeBase):
    pass


class _SampleRow(_SampleBase):
    __tablename__ = "sample_rows_qc"
    id = Column(Integer, primary_key=True)
    label = Column(String(50), nullable=False)


def test_sql_query_counter_detects_o1_and_n_plus_1() -> None:
    eng = create_engine("sqlite:///:memory:")
    _SampleBase.metadata.create_all(eng)
    with Session(eng) as s:
        s.add_all([_SampleRow(id=i, label=f"r{i}") for i in range(1, 21)])
        s.commit()

    def _o1_batch(limit_n: int) -> None:
        with Session(eng) as s:
            rows = s.execute(select(_SampleRow).limit(limit_n)).scalars().all()
            assert len(rows) == limit_n

    q_count = assert_constant_sql_queries(
        eng,
        lambda: _o1_batch(3),
        lambda: _o1_batch(15),
        max_queries=1,
    )
    assert q_count == 1

    def _n_plus_1(limit_n: int) -> None:
        with Session(eng) as s:
            ids = s.execute(select(_SampleRow.id).limit(limit_n)).scalars().all()
            for row_id in ids:
                s.execute(select(_SampleRow).where(_SampleRow.id == row_id)).first()

    with count_sql_queries(eng) as c5:
        _n_plus_1(5)
    assert c5.count == 6

    with pytest.raises(AssertionError, match="Violazione O\\(1\\)"):
        assert_constant_sql_queries(eng, lambda: _n_plus_1(2), lambda: _n_plus_1(8))
