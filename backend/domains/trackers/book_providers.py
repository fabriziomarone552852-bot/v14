"""
Orchestratore asincrono resiliente per le 3 fonti di ricerca libri (v15.10.0 Parte 1):
- Client HTTP keep-alive condiviso per event loop (chiuso pulitamente in `shutdown_book_providers`).
- Avvio parallelo reale delle 3 fonti con budget morbido di `2.5s`:
  * allo scadere di `2.5s`, se ci sono già risultati da almeno una fonte risponde subito indicando le fonti mancanti;
  * se non c'è ancora alcun risultato, attende fino al timeout normale (`7.5s`) o al primo risultato pronto.
- Le fonti lente cacheabili (Apple Books IT / Open Library, MAI Google non cacheabile) possono completare
  la cache in sottofondo senza sessioni DB aperte, con limite massimo di attività (`MAX_BG_CACHE_TASKS = 8`)
  e cancellazione pulita allo spegnimento del server (`shutdown_book_providers`).
"""
from __future__ import annotations

import asyncio
from collections import deque
from dataclasses import dataclass, field
import logging
import time
from typing import Any, Deque, Dict, List, Optional, Set, Tuple
from weakref import WeakKeyDictionary

import httpx

from backend.core.external_cache import clear_external_ram_cache, get_or_fetch_cached
from backend.core.settings import get_settings
from backend.domains.trackers.book_external_mappers import (
    map_apple_ebook,
    map_open_library_doc,
)
from backend.domains.trackers.book_google_provider import (
    GOOGLE_BOOKS_URL,
    GOOGLE_CACHE_NAMESPACE,
    GOOGLE_DEFAULT_COOLDOWN_SECONDS,
    fetch_google_books_volumes,
)
from backend.domains.trackers.book_schemas import BookSearchResult
from backend.domains.trackers.book_text_utils import (
    normalize_book_text,
    sanitize_secret_from_text,
)

logger = logging.getLogger(__name__)

APPLE_ITUNES_SEARCH_URL = "https://itunes.apple.com/search"
APPLE_ITUNES_LOOKUP_URL = "https://itunes.apple.com/lookup"
OPEN_LIBRARY_SEARCH_URL = "https://openlibrary.org/search.json"
OPEN_LIBRARY_FIELDS = (
    "key,title,subtitle,author_name,first_publish_year,isbn,cover_i,"
    "cover_edition_key,edition_key,publisher,number_of_pages_median,language,subject,ratings_average"
)
VITA_BOOK_USER_AGENT = "VitaApp/1.0 (personal-book-tracker; self-hosted)"

PROVIDER_HTTP_TIMEOUT = httpx.Timeout(connect=3.5, read=6.0, write=4.0, pool=4.0)
PROVIDER_SOFT_BUDGET_SECONDS = 2.5
PROVIDER_OVERALL_TIMEOUT_SECONDS = 7.5
MAX_BG_CACHE_TASKS = 8
_BG_CACHEABLE_PROVIDERS = frozenset({"apple_books", "open_library"})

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


class _SlidingWindowRateLimiter:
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


_apple_rate_limiter = _SlidingWindowRateLimiter(APPLE_RATE_LIMIT_MAX_CALLS, APPLE_RATE_LIMIT_WINDOW_SECONDS)
_ol_rate_limiter = _SlidingWindowRateLimiter(OL_RATE_LIMIT_MAX_CALLS, OL_RATE_LIMIT_WINDOW_SECONDS)
_provider_cooldown_until: Dict[str, float] = {
    "apple_books": 0.0,
    "google_books": 0.0,
    "open_library": 0.0,
}

# Client HTTP keep-alive condiviso per event loop + registro limitato task cache in sottofondo
_shared_clients: WeakKeyDictionary[asyncio.AbstractEventLoop, httpx.AsyncClient] = WeakKeyDictionary()
_bg_cache_tasks: WeakKeyDictionary[asyncio.AbstractEventLoop, Set[asyncio.Task[Any]]] = WeakKeyDictionary()


def _get_shared_http_client() -> httpx.AsyncClient:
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


def _get_bg_tasks_set() -> Set[asyncio.Task[Any]]:
    loop = asyncio.get_running_loop()
    tasks = _bg_cache_tasks.get(loop)
    if tasks is None:
        tasks = set()
        _bg_cache_tasks[loop] = tasks
    return tasks


def active_background_cache_tasks_count() -> int:
    try:
        return len(_get_bg_tasks_set())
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


@dataclass
class MultiProviderSearchResult:
    results_by_provider: Dict[str, List[BookSearchResult]] = field(default_factory=dict)
    sources_status: Dict[str, str] = field(default_factory=dict)
    unavailable_sources: List[str] = field(default_factory=list)
    timings_ms: Dict[str, float] = field(default_factory=dict)


def reset_provider_state_for_tests() -> None:
    """Ripristina rate limiter, cooldown e RAM cache dei provider libri (solo test)."""
    _apple_rate_limiter.reset()
    _ol_rate_limiter.reset()
    for key in _provider_cooldown_until:
        _provider_cooldown_until[key] = 0.0
    clear_external_ram_cache(APPLE_CACHE_NAMESPACE)
    clear_external_ram_cache(GOOGLE_CACHE_NAMESPACE)
    clear_external_ram_cache(OL_CACHE_NAMESPACE)


def _retry_after_seconds(headers: httpx.Headers, default_seconds: float) -> float:
    raw = headers.get("retry-after")
    if raw and raw.strip().isdigit():
        return float(min(300, max(int(default_seconds), int(raw.strip()))))
    return default_seconds


def _is_in_cooldown(provider: str) -> bool:
    return time.monotonic() < _provider_cooldown_until.get(provider, 0.0)


def _set_cooldown(provider: str, seconds: float) -> None:
    _provider_cooldown_until[provider] = max(
        _provider_cooldown_until.get(provider, 0.0),
        time.monotonic() + seconds,
    )


def _parse_json_dict(resp: httpx.Response, provider: str) -> Dict[str, Any]:
    try:
        data = resp.json()
    except Exception as exc:
        raise ProviderMalformedResponseError(f"{provider}: risposta JSON malformata") from exc
    if not isinstance(data, dict):
        raise ProviderMalformedResponseError(f"{provider}: struttura JSON inattesa")
    return data


async def fetch_apple_books_results(
    *,
    query: str,
    isbn_13: Optional[str],
    page: int = 1,
    page_size: int = 20,
    use_persistent_db: bool = True,
    cache_db: Optional[Any] = None,
) -> List[BookSearchResult]:
    cache_key = f"isbn:{isbn_13}" if isbn_13 else f"q:{normalize_book_text(query, 120)}:p{page}"

    async def _fetcher() -> List[Dict[str, Any]]:
        if _is_in_cooldown("apple_books"):
            raise ProviderRateLimitedError("Apple Books IT in pausa temporanea dopo 403/429")
        if not _apple_rate_limiter.try_acquire():
            raise ProviderRateLimitedError("Limite globale Apple Books IT (~20 req/min) raggiunto")

        client = _get_shared_http_client()
        if isbn_13:
            resp = await client.get(APPLE_ITUNES_LOOKUP_URL, params={"isbn": isbn_13, "country": "it"})
        else:
            fetch_limit = min(40, page * page_size + page_size)
            resp = await client.get(
                APPLE_ITUNES_SEARCH_URL,
                params={
                    "term": query.strip(),
                    "country": "it",
                    "media": "ebook",
                    "entity": "ebook",
                    "limit": fetch_limit,
                },
            )
        if resp.status_code in (403, 429):
            _set_cooldown("apple_books", _retry_after_seconds(resp.headers, APPLE_DEFAULT_COOLDOWN_SECONDS))
            raise ProviderRateLimitedError(f"Apple Books IT HTTP {resp.status_code}")
        resp.raise_for_status()
        data = _parse_json_dict(resp, "apple_books")
        raw_items = data.get("results")
        if raw_items is None:
            return []
        if not isinstance(raw_items, list):
            raise ProviderMalformedResponseError("apple_books: campo results non è una lista")
        return [item for item in raw_items if isinstance(item, dict)]

    cached = await get_or_fetch_cached(
        namespace=APPLE_CACHE_NAMESPACE,
        raw_key=cache_key,
        ttl_seconds=APPLE_CACHE_TTL_SECONDS,
        max_stale_age_seconds=APPLE_CACHE_STALE_SECONDS,
        fetcher=_fetcher,
        db=cache_db,
        use_persistent_db=use_persistent_db,
        max_entries=120,
        unavailable_detail="Apple Books IT temporaneamente non disponibile.",
    )
    raw_list = cached.payload if isinstance(cached.payload, list) else []
    mapped = [r for item in raw_list if (r := map_apple_ebook(item)) is not None]
    start = max(0, (page - 1) * page_size)
    return mapped[start : start + page_size] if not isbn_13 else mapped[:page_size]


async def fetch_open_library_results(
    *,
    query: str,
    isbn_13: Optional[str],
    page: int = 1,
    page_size: int = 20,
    use_persistent_db: bool = True,
    cache_db: Optional[Any] = None,
) -> List[BookSearchResult]:
    cache_key = f"isbn:{isbn_13}" if isbn_13 else f"q:{normalize_book_text(query, 120)}:p{page}"

    async def _fetcher() -> List[Dict[str, Any]]:
        if _is_in_cooldown("open_library"):
            raise ProviderRateLimitedError("Open Library in pausa temporanea dopo 403/429")
        if not _ol_rate_limiter.try_acquire():
            raise ProviderRateLimitedError("Limite Open Library (3 req/s) raggiunto")

        params: Dict[str, Any] = {
            "page": page,
            "limit": min(page_size, 25),
            "fields": OPEN_LIBRARY_FIELDS,
        }
        if isbn_13:
            params["isbn"] = isbn_13
        else:
            params["q"] = query.strip()

        client = _get_shared_http_client()
        resp = await client.get(OPEN_LIBRARY_SEARCH_URL, params=params)
        if resp.status_code in (403, 429):
            _set_cooldown("open_library", _retry_after_seconds(resp.headers, OL_DEFAULT_COOLDOWN_SECONDS))
            raise ProviderRateLimitedError(f"Open Library HTTP {resp.status_code}")
        resp.raise_for_status()
        data = _parse_json_dict(resp, "open_library")
        docs = data.get("docs")
        if docs is None:
            return []
        if not isinstance(docs, list):
            raise ProviderMalformedResponseError("open_library: campo docs non è una lista")
        return [d for d in docs if isinstance(d, dict)]

    cached = await get_or_fetch_cached(
        namespace=OL_CACHE_NAMESPACE,
        raw_key=cache_key,
        ttl_seconds=OL_CACHE_TTL_SECONDS,
        max_stale_age_seconds=OL_CACHE_STALE_SECONDS,
        fetcher=_fetcher,
        db=cache_db,
        use_persistent_db=use_persistent_db,
        max_entries=120,
        unavailable_detail="Open Library temporaneamente non disponibile.",
    )
    raw_docs = cached.payload if isinstance(cached.payload, list) else []
    return [r for doc in raw_docs if (r := map_open_library_doc(doc)) is not None]


async def fetch_google_books_results(
    *,
    query: str,
    isbn_13: Optional[str],
    page: int = 1,
    page_size: int = 20,
    lang: Optional[str] = "it",
    use_persistent_db: bool = True,
    cache_db: Optional[Any] = None,
) -> List[BookSearchResult]:
    return await fetch_google_books_volumes(
        query=query,
        isbn_13=isbn_13,
        page=page,
        page_size=page_size,
        lang=lang,
        use_persistent_db=use_persistent_db,
        cache_db=cache_db,
        user_agent=VITA_BOOK_USER_AGENT,
        http_timeout=PROVIDER_HTTP_TIMEOUT,
        http_client_getter=_get_shared_http_client,
        is_in_cooldown=_is_in_cooldown,
        set_cooldown=_set_cooldown,
        retry_after_fn=_retry_after_seconds,
        parse_json_dict=_parse_json_dict,
        rate_limit_exc_cls=ProviderRateLimitedError,
        malformed_exc_cls=ProviderMalformedResponseError,
        settings_getter=get_settings,
    )


async def _run_provider_with_timing(
    provider: str,
    coro: Any,
    timeout_seconds: float,
) -> Tuple[str, List[BookSearchResult], str, float]:
    t0 = time.perf_counter()
    try:
        items = await asyncio.wait_for(coro, timeout=timeout_seconds)
        return provider, items, "ok", (time.perf_counter() - t0) * 1000.0
    except asyncio.TimeoutError:
        dt = (time.perf_counter() - t0) * 1000.0
        logger.warning("[BookProviders] Timeout su fonte '%s' (> %.1fs).", provider, timeout_seconds)
        return provider, [], "timeout", dt
    except asyncio.CancelledError:
        raise
    except Exception as exc:
        dt = (time.perf_counter() - t0) * 1000.0
        if isinstance(exc, ProviderRateLimitedError) or isinstance(exc.__cause__, ProviderRateLimitedError):
            logger.warning("[BookProviders] Rate-limit/cooldown su '%s': %s", provider, exc.__cause__ or exc)
            return provider, [], "rate_limited", dt
        settings = get_settings()
        api_key = settings.google_books_api_key.get_secret_value() if settings.google_books_api_key else ""
        safe_reason = sanitize_secret_from_text(str(exc), api_key)
        logger.warning("[BookProviders] Fonte '%s' non disponibile: %s", provider, safe_reason)
        return provider, [], "unavailable", dt


def _adopt_background_cache_task(provider: str, task: asyncio.Task[Any]) -> None:
    """
    Lascia completare in sottofondo SOLO le fonti i cui termini consentono cache (`apple_books`,
    `open_library`), rispettando il tetto `MAX_BG_CACHE_TASKS` e senza mai trattenere sessioni DB.
    """
    if provider not in _BG_CACHEABLE_PROVIDERS:
        task.cancel()
        return
    bg = _get_bg_tasks_set()
    if len(bg) >= MAX_BG_CACHE_TASKS:
        task.cancel()
        return
    bg.add(task)

    def _on_done(t: asyncio.Task[Any]) -> None:
        bg.discard(t)
        if not t.cancelled():
            _ = t.exception()  # evita warning "Task exception was never retrieved"

    task.add_done_callback(_on_done)


async def search_three_providers(
    *,
    query: str,
    isbn_13: Optional[str] = None,
    page: int = 1,
    page_size: int = 20,
    lang: Optional[str] = "it",
    use_persistent_db: bool = True,
    cache_db: Optional[Any] = None,
    soft_budget_seconds: float = PROVIDER_SOFT_BUDGET_SECONDS,
    provider_timeout_seconds: float = PROVIDER_OVERALL_TIMEOUT_SECONDS,
) -> MultiProviderSearchResult:
    """
    Avvia le 3 fonti davvero in parallelo (MAI Big Book):
    - se entro `soft_budget_seconds` (~2.5s) c'è già almeno 1 risultato pronto, risponde subito
      segnalando le fonti ancora lente (lasciando scaldare la cache in sottofondo per Apple/OL);
    - se allo scadere di `soft_budget_seconds` non c'è ancora alcun risultato, continua ad attendere
      fino al primo risultato pronto o fino al timeout normale (`provider_timeout_seconds`).
    """
    t_start = time.monotonic()
    hard_deadline = t_start + provider_timeout_seconds
    soft_deadline = min(hard_deadline, t_start + max(0.05, soft_budget_seconds))

    task_map: Dict[asyncio.Task[Tuple[str, List[BookSearchResult], str, float]], str] = {
        asyncio.create_task(
            _run_provider_with_timing(
                "apple_books",
                fetch_apple_books_results(
                    query=query, isbn_13=isbn_13, page=page, page_size=page_size,
                    use_persistent_db=use_persistent_db, cache_db=cache_db,
                ),
                provider_timeout_seconds,
            )
        ): "apple_books",
        asyncio.create_task(
            _run_provider_with_timing(
                "google_books",
                fetch_google_books_results(
                    query=query, isbn_13=isbn_13, page=page, page_size=page_size, lang=lang,
                    use_persistent_db=use_persistent_db, cache_db=cache_db,
                ),
                provider_timeout_seconds,
            )
        ): "google_books",
        asyncio.create_task(
            _run_provider_with_timing(
                "open_library",
                fetch_open_library_results(
                    query=query, isbn_13=isbn_13, page=page, page_size=page_size,
                    use_persistent_db=use_persistent_db, cache_db=cache_db,
                ),
                provider_timeout_seconds,
            )
        ): "open_library",
    }

    out = MultiProviderSearchResult()
    pending: Set[asyncio.Task[Tuple[str, List[BookSearchResult], str, float]]] = set(task_map.keys())
    has_any_result = False

    # Fase 1: attendi fino al soft budget (2.5s) raccogliendo tutte le fonti che completano in tempo
    while pending:
        rem_soft = soft_deadline - time.monotonic()
        if rem_soft <= 0:
            break
        done, pending = await asyncio.wait(pending, timeout=rem_soft, return_when=asyncio.FIRST_COMPLETED)
        for t in done:
            pname, items, st, dt_ms = t.result()
            out.results_by_provider[pname] = items
            out.sources_status[pname] = st
            out.timings_ms[pname] = round(dt_ms, 1)
            if items:
                has_any_result = True
            if st != "ok":
                out.unavailable_sources.append(pname)

    # Fase 2: se a 2.5s non abbiamo ancora NESSUN risultato, aspetta fino al primo risultato o hard timeout
    while pending and not has_any_result:
        rem_hard = hard_deadline - time.monotonic()
        if rem_hard <= 0:
            break
        done, pending = await asyncio.wait(pending, timeout=rem_hard, return_when=asyncio.FIRST_COMPLETED)
        for t in done:
            pname, items, st, dt_ms = t.result()
            out.results_by_provider[pname] = items
            out.sources_status[pname] = st
            out.timings_ms[pname] = round(dt_ms, 1)
            if items:
                has_any_result = True
            if st != "ok":
                out.unavailable_sources.append(pname)

    # Fonti ancora in corso dopo aver già risposto: 'pending' se siamo al soft budget, 'timeout' se oltre hard_deadline
    now_mono = time.monotonic()
    elapsed_ms = round((now_mono - t_start) * 1000.0, 1)
    hit_hard_deadline = now_mono >= (hard_deadline - 0.005)
    for t in pending:
        pname = task_map[t]
        out.results_by_provider[pname] = []
        out.sources_status[pname] = "timeout" if hit_hard_deadline else ("pending" if has_any_result else "timeout")
        out.timings_ms[pname] = elapsed_ms
        out.unavailable_sources.append(pname)
        if has_any_result and not hit_hard_deadline and use_persistent_db and cache_db is None:
            _adopt_background_cache_task(pname, t)
        else:
            t.cancel()

    return out
