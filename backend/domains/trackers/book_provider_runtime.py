"""
Runtime condiviso per i provider esterni Libri (v15.10.0):
- Client HTTP keep-alive per event loop con chiusura pulita (`shutdown_book_providers`);
- Registro limitato delle task di riscaldamento cache in sottofondo (`MAX_BG_CACHE_TASKS = 8`,
  SOLO per fonti cacheabili Apple Books / Open Library, mai Google);
- Rate limiter sliding-window e cooldown 403/429 per fonte.
"""
from __future__ import annotations

import asyncio
from collections import deque
from contextlib import asynccontextmanager
import logging
import time
from typing import Any, AsyncIterator, Deque, Dict, Optional, Set
from weakref import WeakKeyDictionary, WeakSet

import httpx

from backend.core.external_cache import clear_external_ram_cache
from backend.core.settings import get_settings
from backend.domains.trackers.book_google_provider import GOOGLE_CACHE_NAMESPACE

logger = logging.getLogger(__name__)
VITA_BOOK_USER_AGENT = "VitaApp/15.10 (personal-book-tracker; self-hosted)"


def get_wikimedia_contact() -> str:
    """Restituisce il contatto Wikimedia configurato in `WIKIMEDIA_CONTACT` (mai loggare il valore)."""
    settings = get_settings()
    if settings.wikimedia_contact is None:
        return ""
    return settings.wikimedia_contact.get_secret_value().strip()


def get_wikimedia_user_agent() -> Optional[str]:
    """
    Restituisce lo User-Agent conforme alla Wikimedia User-Agent policy se `WIKIMEDIA_CONTACT`
    è configurato, altrimenti `None` (così evitiamo chiamate destinate a `403`).
    """
    contact = get_wikimedia_contact()
    if not contact:
        return None
    return f"VitaApp/15.10 ({contact})"
PROVIDER_HTTP_TIMEOUT = httpx.Timeout(connect=3.5, read=6.0, write=4.0, pool=4.0)
PROVIDER_SOFT_BUDGET_SECONDS = 2.5
PROVIDER_OVERALL_TIMEOUT_SECONDS = 7.5
MAX_BG_CACHE_TASKS = 8
BG_CACHEABLE_PROVIDERS = frozenset({"apple_books", "open_library"})

APPLE_CACHE_NAMESPACE = "books_search_apple"
APPLE_CACHE_TTL_SECONDS = 12 * 3600.0
APPLE_CACHE_STALE_SECONDS = 48 * 3600.0
APPLE_RATE_LIMIT_MAX_CALLS = 20
APPLE_RATE_LIMIT_WINDOW_SECONDS = 60.0
APPLE_DEFAULT_COOLDOWN_SECONDS = 60.0

OL_CACHE_NAMESPACE = "books_search_ol"
OL_CACHE_TTL_SECONDS = 7 * 24 * 3600.0
OL_CACHE_STALE_SECONDS = 30 * 24 * 3600.0
OL_RATE_LIMIT_MAX_CALLS = 3
OL_RATE_LIMIT_WINDOW_SECONDS = 1.0
OL_DEFAULT_COOLDOWN_SECONDS = 60.0


class ProviderRateLimitedError(RuntimeError):
    """Sollevata quando una fonte è in pausa per rate-limit locale o 403/429."""


class ProviderMalformedResponseError(RuntimeError):
    """Sollevata quando una fonte restituisce JSON non valido o struttura inattesa."""


class SlidingWindowRateLimiter:
    def __init__(self, max_calls: int, window_seconds: float) -> None:
        self.max_calls = max_calls
        self.window_seconds = window_seconds
        self._timestamps: Deque[float] = deque()

    def try_acquire(self, now_mono: Optional[float] = None) -> bool:
        t = now_mono if now_mono is not None else time.monotonic()
        cutoff = t - self.window_seconds
        while self._timestamps and self._timestamps[0] <= cutoff:
            self._timestamps.popleft()
        if len(self._timestamps) >= self.max_calls:
            return False
        self._timestamps.append(t)
        return True

    def reset(self) -> None:
        self._timestamps.clear()


apple_rate_limiter = SlidingWindowRateLimiter(APPLE_RATE_LIMIT_MAX_CALLS, APPLE_RATE_LIMIT_WINDOW_SECONDS)
ol_rate_limiter = SlidingWindowRateLimiter(OL_RATE_LIMIT_MAX_CALLS, OL_RATE_LIMIT_WINDOW_SECONDS)
provider_cooldown_until: Dict[str, float] = {
    "apple_books": 0.0,
    "google_books": 0.0,
    "open_library": 0.0,
}

_managed_loops: WeakSet[asyncio.AbstractEventLoop] = WeakSet()
_primary_managed_loop: Optional[asyncio.AbstractEventLoop] = None
_shared_clients: WeakKeyDictionary[asyncio.AbstractEventLoop, httpx.AsyncClient] = WeakKeyDictionary()
_bg_cache_tasks: WeakKeyDictionary[asyncio.AbstractEventLoop, Set[asyncio.Task[Any]]] = WeakKeyDictionary()


def _create_book_http_client() -> httpx.AsyncClient:
    return httpx.AsyncClient(
        timeout=PROVIDER_HTTP_TIMEOUT,
        headers={"User-Agent": VITA_BOOK_USER_AGENT},
        limits=httpx.Limits(max_connections=20, max_keepalive_connections=10, keepalive_expiry=45.0),
    )


def _sweep_closed_loops() -> None:
    """Rimuove dal registro eventuali loop già chiusi (difesa contro riferimenti residui)."""
    for loop in list(_shared_clients.keys()):
        if loop.is_closed():
            _shared_clients.pop(loop, None)
    for loop in list(_bg_cache_tasks.keys()):
        if loop.is_closed():
            _bg_cache_tasks.pop(loop, None)


def startup_book_providers() -> Optional[httpx.AsyncClient]:
    """
    Registra l'event loop corrente come gestito dal `lifespan` e prepara il client HTTP condiviso.
    Idempotente: chiamarlo due volte sullo stesso loop riusa lo stesso client senza aprirne un secondo.
    """
    global _primary_managed_loop
    _sweep_closed_loops()
    try:
        loop = asyncio.get_running_loop()
    except RuntimeError:
        return None
    _managed_loops.add(loop)
    _primary_managed_loop = loop
    client = _shared_clients.get(loop)
    if client is None or client.is_closed:
        client = _create_book_http_client()
        _shared_clients[loop] = client
    return client


def get_managed_event_loop() -> Optional[asyncio.AbstractEventLoop]:
    """Restituisce l'event loop gestito dal `lifespan` se attivo e aperto, altrimenti `None`."""
    loop = _primary_managed_loop
    if loop is None or loop.is_closed() or loop not in _managed_loops:
        return None
    return loop


def is_book_provider_loop_managed() -> bool:
    try:
        return asyncio.get_running_loop() in _managed_loops
    except RuntimeError:
        return False


def get_shared_http_client() -> Optional[httpx.AsyncClient]:
    """Restituisce il client HTTP condiviso SOLO se il loop corrente è gestito dal `lifespan`."""
    try:
        loop = asyncio.get_running_loop()
    except RuntimeError:
        return None
    if loop not in _managed_loops:
        return None
    client = _shared_clients.get(loop)
    if client is None or client.is_closed:
        client = _create_book_http_client()
        _shared_clients[loop] = client
    return client


@asynccontextmanager
async def acquire_book_http_client() -> AsyncIterator[httpx.AsyncClient]:
    """
    Restituisce il client HTTP per i provider Libri:
    - Nel loop gestito dal `lifespan` (produzione/Uvicorn): riusa il client keep-alive condiviso
      chiuso allo spegnimento da `shutdown_book_providers()`.
    - Fuori dal `lifespan` (test, `ASGITransport`, script, `asyncio.run`): apre un client locale
      che viene SEMPRE chiuso all'uscita, anche in caso di errore, timeout o cancellazione.
    """
    shared = get_shared_http_client()
    if shared is not None:
        yield shared
        return
    async with _create_book_http_client() as local_client:
        yield local_client


def get_bg_tasks_set() -> Set[asyncio.Task[Any]]:
    loop = asyncio.get_running_loop()
    tasks = _bg_cache_tasks.get(loop)
    if tasks is None:
        tasks = set()
        _bg_cache_tasks[loop] = tasks
    return tasks


def active_background_cache_tasks_count() -> int:
    try:
        return len(get_bg_tasks_set())
    except RuntimeError:
        return 0


async def shutdown_book_providers() -> None:
    """
    Spegnimento pulito e idempotente:
    1) Disconnette il loop dai gestiti (nessuna nuova associazione);
    2) Ferma e attende TUTTE le attività cache in sottofondo PRIMA di chiudere il client;
    3) Chiude il client HTTP condiviso (`aclose()`) e pulisce eventuali loop chiusi.
    """
    global _primary_managed_loop
    try:
        loop = asyncio.get_running_loop()
    except RuntimeError:
        _sweep_closed_loops()
        return

    _managed_loops.discard(loop)
    if _primary_managed_loop is loop:
        _primary_managed_loop = None

    # 1) Ferma e attende prima tutte le attività in sottofondo
    while True:
        bg = _bg_cache_tasks.pop(loop, None)
        if not bg:
            break
        for t in list(bg):
            if not t.done():
                t.cancel()
        await asyncio.gather(*bg, return_exceptions=True)

    # 2) Solo dopo che tutte le attività sono terminate, chiude il client condiviso
    client = _shared_clients.pop(loop, None)
    if client is not None and not client.is_closed:
        await client.aclose()

    _sweep_closed_loops()


def adopt_background_cache_task(provider: str, task: asyncio.Task[Any]) -> None:
    """Lascia completare in sottofondo SOLO fonti cacheabili (`apple_books`, `open_library`)."""
    if provider not in BG_CACHEABLE_PROVIDERS:
        task.cancel()
        return
    bg = get_bg_tasks_set()
    if len(bg) >= MAX_BG_CACHE_TASKS:
        task.cancel()
        return
    bg.add(task)

    def _on_done(t: asyncio.Task[Any]) -> None:
        bg.discard(t)
        if not t.cancelled():
            _ = t.exception()

    task.add_done_callback(_on_done)


def adopt_background_enrichment_task(task: asyncio.Task[Any]) -> None:
    """Registra un task di arricchimento Libri nel pool limitato chiuso allo spegnimento del server."""
    bg = get_bg_tasks_set()
    if len(bg) >= MAX_BG_CACHE_TASKS:
        task.cancel()
        return
    bg.add(task)

    def _on_done(t: asyncio.Task[Any]) -> None:
        bg.discard(t)
        if not t.cancelled():
            _ = t.exception()

    task.add_done_callback(_on_done)


def reset_provider_state_for_tests() -> None:
    """Ripristina rate limiter, cooldown e RAM cache dei provider libri (solo test)."""
    apple_rate_limiter.reset()
    ol_rate_limiter.reset()
    for key in provider_cooldown_until:
        provider_cooldown_until[key] = 0.0
    clear_external_ram_cache(APPLE_CACHE_NAMESPACE)
    clear_external_ram_cache(GOOGLE_CACHE_NAMESPACE)
    clear_external_ram_cache(OL_CACHE_NAMESPACE)


def retry_after_seconds(headers: httpx.Headers, default_seconds: float) -> float:
    raw = headers.get("retry-after")
    if raw and raw.strip().isdigit():
        return float(min(300, max(int(default_seconds), int(raw.strip()))))
    return default_seconds


def is_in_cooldown(provider: str) -> bool:
    return time.monotonic() < provider_cooldown_until.get(provider, 0.0)


def set_cooldown(provider: str, seconds: float) -> None:
    provider_cooldown_until[provider] = max(
        provider_cooldown_until.get(provider, 0.0),
        time.monotonic() + seconds,
    )


def parse_json_dict(resp: httpx.Response, provider: str) -> Dict[str, Any]:
    try:
        data = resp.json()
    except Exception as exc:
        raise ProviderMalformedResponseError(f"{provider}: risposta JSON malformata") from exc
    if not isinstance(data, dict):
        raise ProviderMalformedResponseError(f"{provider}: struttura JSON inattesa")
    return data


def log_wikimedia_contact_startup_warning() -> bool:
    """
    Verifica la presenza di `WIKIMEDIA_CONTACT` all'avvio del server senza MAI stamparne il valore.
    Restituisce True se configurato, False se mancante (registrando un WARNING chiaro nei log).
    """
    if get_wikimedia_user_agent():
        return True
    logger.warning(
        "[STARTUP][WARNING] WIKIMEDIA_CONTACT non configurato: "
        "saghe e profili autore Wikidata/Wikipedia saranno disattivati finché non viene impostato."
    )
    return False
