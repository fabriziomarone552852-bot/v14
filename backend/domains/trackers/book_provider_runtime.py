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
import time
from typing import Any, Deque, Dict, Optional, Set
from weakref import WeakKeyDictionary

import httpx

from backend.core.external_cache import clear_external_ram_cache
from backend.domains.trackers.book_google_provider import GOOGLE_CACHE_NAMESPACE

VITA_BOOK_USER_AGENT = "VitaApp/1.0 (personal-book-tracker; self-hosted)"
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

_shared_clients: WeakKeyDictionary[asyncio.AbstractEventLoop, httpx.AsyncClient] = WeakKeyDictionary()
_bg_cache_tasks: WeakKeyDictionary[asyncio.AbstractEventLoop, Set[asyncio.Task[Any]]] = WeakKeyDictionary()


def get_shared_http_client() -> httpx.AsyncClient:
    loop = asyncio.get_running_loop()
    client = _shared_clients.get(loop)
    if client is None or client.is_closed:
        client = httpx.AsyncClient(
            timeout=PROVIDER_HTTP_TIMEOUT,
            headers={"User-Agent": VITA_BOOK_USER_AGENT},
            limits=httpx.Limits(max_connections=20, max_keepalive_connections=10, keepalive_expiry=45.0),
        )
        _shared_clients[loop] = client
    return client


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
    """Chiude pulitamente tutte le task cache in sottofondo e il client HTTP condiviso."""
    try:
        loop = asyncio.get_running_loop()
    except RuntimeError:
        return
    bg = _bg_cache_tasks.pop(loop, None)
    if bg:
        for t in list(bg):
            if not t.done():
                t.cancel()
        await asyncio.gather(*bg, return_exceptions=True)
    client = _shared_clients.pop(loop, None)
    if client is not None and not client.is_closed:
        await client.aclose()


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
