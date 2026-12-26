"""
Infrastruttura centralizzata di concorrenza, threadpool dedicati, gate asincroni
per le sessioni DB e lock per chiave ref-counted (`v15.9.16`, `TECH-011`).

Garanzie architetturali sull'unico worker Uvicorn (`--workers 1`):
1. Nessun lock per chiave (`KeyedThreadLocks` / `KeyedAsyncLocks`) può MAI essere
   rimosso dal registro mentre è detenuto o mentre altri thread/task sono in attesa
   (`active_refs > 0`); a riposo (`active_refs == 0`) la voce viene rimossa subito (`0` leak).
2. I semafori asincroni sono indicizzati per event loop (`WeakKeyDictionary`), così
   funzionano sia sul loop Uvicorn di produzione sia attraverso loop multipli nei test.
3. `db.close()`, autenticazione, blocchi DB in `async def`, calcolo CPU (Pillow/log) e
   `/health` usano pool/gate dedicati così da non saturare mai `QueuePool` né bloccare
   l'event loop o `/health` anche sotto raffiche di 100+ richieste contemporanee.
"""
from __future__ import annotations

import asyncio
import functools
import threading
from collections.abc import AsyncIterator, Callable, Hashable, Iterator
from concurrent.futures import ThreadPoolExecutor
from contextlib import asynccontextmanager, contextmanager
from dataclasses import dataclass
from typing import Generic, TypeVar
from weakref import WeakKeyDictionary

from sqlalchemy.orm import Session

import backend.core.database as core_db
from backend.core.settings import get_settings

K = TypeVar("K", bound=Hashable)
R = TypeVar("R")

_settings = get_settings()

# Executor dedicati (separati dal CapacityLimiter di default di Starlette/AnyIO):
# - _db_cleanup_executor: chiude le Session di Depends(get_db) senza mai accodarsi dietro nuovi endpoint
# - _auth_executor: risolve l'utente autenticato in ~1-2 ms e rilascia subito la connessione
# - _async_db_executor: esegue i blocchi DB brevi delle route async def (Film, Libri, Cinema, BootGuard)
# - _cpu_executor: esegue compressione immagini Pillow WebP e scritture log su disco (0 connessioni DB)
# - _health_executor: garantisce /health sempre istantaneo anche durante raffiche da 100+ richieste
_db_cleanup_executor = ThreadPoolExecutor(max_workers=8, thread_name_prefix="vita-db-close")
_auth_executor = ThreadPoolExecutor(
    max_workers=_settings.max_concurrent_auth_db_lookups,
    thread_name_prefix="vita-auth-db",
)
_async_db_executor = ThreadPoolExecutor(
    max_workers=_settings.max_concurrent_async_db_ops,
    thread_name_prefix="vita-async-db",
)
_cpu_executor = ThreadPoolExecutor(max_workers=4, thread_name_prefix="vita-cpu-io")
_health_executor = ThreadPoolExecutor(max_workers=4, thread_name_prefix="vita-health")

_request_db_semaphores: WeakKeyDictionary[asyncio.AbstractEventLoop, asyncio.Semaphore] = (
    WeakKeyDictionary()
)
_legacy_async_db_semaphores: WeakKeyDictionary[asyncio.AbstractEventLoop, asyncio.Semaphore] = (
    WeakKeyDictionary()
)
_async_db_semaphores: WeakKeyDictionary[asyncio.AbstractEventLoop, asyncio.Semaphore] = (
    WeakKeyDictionary()
)
_auth_db_semaphores: WeakKeyDictionary[asyncio.AbstractEventLoop, asyncio.Semaphore] = (
    WeakKeyDictionary()
)


def _get_loop_semaphore(
    store: WeakKeyDictionary[asyncio.AbstractEventLoop, asyncio.Semaphore],
    limit: int,
) -> asyncio.Semaphore:
    loop = asyncio.get_running_loop()
    sem = store.get(loop)
    if sem is None:
        sem = asyncio.Semaphore(limit)
        store[loop] = sem
    return sem


def _effective_max_request_db_sessions() -> int:
    """
    Adatta automaticamente il gate `Depends(get_db)` se un ambiente locale/test configura
    un `DB_POOL_SIZE + DB_MAX_OVERFLOW` più piccolo dei default di produzione (es. 10+20=30),
    riservando sempre i margini per `async_db_ops` (8), `auth` (6), `health` (2) e `lifespan` (2).
    """
    pool_cap = _settings.db_pool_size + _settings.db_max_overflow
    reserved_non_request = (
        _settings.max_concurrent_async_db_ops
        + _settings.max_concurrent_auth_db_lookups
        + 6  # 4 health pool dedicato + 2 lifespan scheduler/backfill
    )
    safe_budget = max(4, pool_cap - reserved_non_request)
    return min(_settings.max_request_db_sessions, safe_budget)


def _effective_max_legacy_async_db_sessions() -> int:
    req_budget = _effective_max_request_db_sessions()
    return min(_settings.max_legacy_async_db_sessions, max(2, req_budget // 2))


def get_request_db_semaphore() -> asyncio.Semaphore:
    """Gate globale per tutte le richieste che usano `Depends(get_db)` (max 20, adattivo al pool)."""
    return _get_loop_semaphore(
        _request_db_semaphores,
        _effective_max_request_db_sessions(),
    )


def get_legacy_async_db_semaphore() -> asyncio.Semaphore:
    """Sotto-gate per le route `async def` legacy che tengono `Depends(get_db)` durante HTTP (max 10)."""
    return _get_loop_semaphore(
        _legacy_async_db_semaphores,
        _effective_max_legacy_async_db_sessions(),
    )


def get_async_db_semaphore() -> asyncio.Semaphore:
    """Gate per i blocchi DB brevi eseguiti tramite `run_with_db_in_thread` (max 8)."""
    return _get_loop_semaphore(
        _async_db_semaphores,
        _settings.max_concurrent_async_db_ops,
    )


def get_auth_db_semaphore() -> asyncio.Semaphore:
    """Gate per i lookup brevi dell'utente autenticato (max 6)."""
    return _get_loop_semaphore(
        _auth_db_semaphores,
        _settings.max_concurrent_auth_db_lookups,
    )


async def close_db_session_async(db: Session) -> None:
    """Chiude una Session SQLAlchemy su executor dedicato senza attendere AnyIO."""
    loop = asyncio.get_running_loop()
    await loop.run_in_executor(_db_cleanup_executor, db.close)


async def run_auth_db_in_thread(fn: Callable[..., R], *args: object, **kwargs: object) -> R:
    """Esegue un lookup autenticazione con sessione effimera su pool dedicato."""
    sem = get_auth_db_semaphore()
    loop = asyncio.get_running_loop()
    call = functools.partial(fn, *args, **kwargs)
    async with sem:
        return await loop.run_in_executor(_auth_executor, call)


async def run_db_in_thread(fn: Callable[..., R], *args: object, **kwargs: object) -> R:
    """Esegue una funzione DB sincrona su `_async_db_executor` sotto semaforo dedicato."""
    sem = get_async_db_semaphore()
    loop = asyncio.get_running_loop()
    call = functools.partial(fn, *args, **kwargs)
    async with sem:
        return await loop.run_in_executor(_async_db_executor, call)


async def run_with_db_in_thread(
    fn: Callable[..., R],
    *args: object,
    db: Session | None = None,
    **kwargs: object,
) -> R:
    """
    Se `db` è None (tutte le route HTTP `async def` convertite), apre una `SessionLocal()` dedicata
    dentro il worker thread, esegue `fn(session, *args, **kwargs)` e chiude subito la sessione nel `finally`.
    Se `db` è fornita esplicitamente:
    - su PostgreSQL (`psycopg` thread-safe): esegue `fn(db, *args, **kwargs)` nel worker thread;
    - su SQLite in-memory di test unitari (`SingletonThreadPool` / `check_same_thread=True`):
      esegue sul thread chiamante per non separare il database `:memory:` per-thread di SQLite.
    """
    if db is not None:
        bind = db.get_bind()
        if bind is not None and bind.dialect.name == "sqlite":
            return fn(db, *args, **kwargs)
        return await run_db_in_thread(fn, db, *args, **kwargs)

    def _runner() -> R:
        session = core_db.SessionLocal()
        try:
            return fn(session, *args, **kwargs)
        finally:
            session.close()

    return await run_db_in_thread(_runner)


async def run_cpu_in_thread(fn: Callable[..., R], *args: object, **kwargs: object) -> R:
    """Esegue lavoro CPU o I/O disco (es. Pillow WebP, scrittura file log) fuori dall'event loop."""
    loop = asyncio.get_running_loop()
    call = functools.partial(fn, *args, **kwargs)
    return await loop.run_in_executor(_cpu_executor, call)


async def run_health_in_thread(fn: Callable[..., R], *args: object, **kwargs: object) -> R:
    """Esegue il controllo `/health` su executor riservato immune da code applicative."""
    loop = asyncio.get_running_loop()
    call = functools.partial(fn, *args, **kwargs)
    return await loop.run_in_executor(_health_executor, call)


# ============================================================================
# LOCK PER CHIAVE CON REFERENCE COUNTING (MAI RIMOSSI MENTRE IN USO / ATTESI)
# ============================================================================


@dataclass
class _ThreadLockEntry:
    lock: threading.RLock
    active_refs: int = 0


class KeyedThreadLocks(Generic[K]):
    """
    Registro thread-safe di `threading.RLock` rientranti per chiave con reference counting esatto.
    - Rientrante sullo stesso thread (nessun auto-deadlock se servizio e repository acquisiscono la stessa chiave).
    - Mutua esclusione rigorosa tra thread diversi.
    - Una chiave viene eliminata dal dizionario SOLO quando `active_refs` torna a `0`
      (nessun thread detiene il lock e nessun thread è in attesa di acquisirlo).
    """

    def __init__(self) -> None:
        self._guard = threading.Lock()
        self._entries: dict[K, _ThreadLockEntry] = {}

    @property
    def active_keys_count(self) -> int:
        with self._guard:
            return len(self._entries)

    def get_ref_count(self, key: K) -> int:
        with self._guard:
            entry = self._entries.get(key)
            return entry.active_refs if entry is not None else 0

    @contextmanager
    def acquire(self, key: K) -> Iterator[None]:
        with self._guard:
            entry = self._entries.get(key)
            if entry is None:
                entry = _ThreadLockEntry(lock=threading.RLock(), active_refs=0)
                self._entries[key] = entry
            entry.active_refs += 1

        try:
            with entry.lock:
                yield
        finally:
            with self._guard:
                entry.active_refs -= 1
                if entry.active_refs == 0:
                    del self._entries[key]


@dataclass
class _AsyncLockEntry:
    lock: asyncio.Lock
    active_refs: int = 0


class KeyedAsyncLocks(Generic[K]):
    """
    Registro per-event-loop di `asyncio.Lock` per chiave con reference counting esatto.
    Garantisce che un lock detenuto o atteso da altre coroutine non venga MAI eliminato,
    gestendo in sicurezza anche `asyncio.CancelledError` sulle coroutine in coda.
    """

    def __init__(self) -> None:
        self._by_loop: WeakKeyDictionary[
            asyncio.AbstractEventLoop, dict[K, _AsyncLockEntry]
        ] = WeakKeyDictionary()

    def _loop_dict(self) -> dict[K, _AsyncLockEntry]:
        loop = asyncio.get_running_loop()
        mapping = self._by_loop.get(loop)
        if mapping is None:
            mapping = {}
            self._by_loop[loop] = mapping
        return mapping

    @property
    def active_keys_count(self) -> int:
        return len(self._loop_dict())

    def get_ref_count(self, key: K) -> int:
        entry = self._loop_dict().get(key)
        return entry.active_refs if entry is not None else 0

    @asynccontextmanager
    async def acquire(self, key: K) -> AsyncIterator[None]:
        mapping = self._loop_dict()
        entry = mapping.get(key)
        if entry is None:
            entry = _AsyncLockEntry(lock=asyncio.Lock(), active_refs=0)
            mapping[key] = entry
        entry.active_refs += 1
        acquired = False
        try:
            await entry.lock.acquire()
            acquired = True
            yield
        finally:
            if acquired:
                entry.lock.release()
            entry.active_refs -= 1
            if entry.active_refs == 0:
                mapping.pop(key, None)


class InProgressSet(Generic[K]):
    """Guardia atomica thread-safe per impedire esecuzioni duplicate concorrenti (sync/import)."""

    def __init__(self) -> None:
        self._guard = threading.Lock()
        self._active: set[K] = set()

    def try_claim(self, key: K) -> bool:
        with self._guard:
            if key in self._active:
                return False
            self._active.add(key)
            return True

    def release(self, key: K) -> None:
        with self._guard:
            self._active.discard(key)

    def is_active(self, key: K) -> bool:
        with self._guard:
            return key in self._active
