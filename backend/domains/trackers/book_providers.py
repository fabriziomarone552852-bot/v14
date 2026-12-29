"""
Orchestratore asincrono resiliente per le 3 fonti di ricerca libri (v15.10.0 Blocco 2A):
- Apple Books IT (`itunes.apple.com`): ~20 req/min globali, cooldown 403/429, cache 12h/48h.
- Google Books (delegato a `book_google_provider.py`): `X-Goog-Api-Key`, cache solo da header HTTP.
- Open Library (`openlibrary.org/search.json`): `User-Agent` dedicato, <= 3 req/s, cache 7gg/30gg.
Big Book API non viene MAI chiamata dalla ricerca. Zero sessioni DB aperte durante HTTP.
"""
from __future__ import annotations

import asyncio
from collections import deque
from dataclasses import dataclass, field
import logging
import time
from typing import Any, Deque, Dict, List, Optional, Tuple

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

PROVIDER_HTTP_TIMEOUT = httpx.Timeout(connect=4.0, read=6.0, write=4.0, pool=4.0)
PROVIDER_OVERALL_TIMEOUT_SECONDS = 7.5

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
    """Rate limiter globale in-process a finestra scorrevole (non bloccante)."""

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


@dataclass
class MultiProviderSearchResult:
    results_by_provider: Dict[str, List[BookSearchResult]] = field(default_factory=dict)
    sources_status: Dict[str, str] = field(default_factory=dict)
    unavailable_sources: List[str] = field(default_factory=list)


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

        async with httpx.AsyncClient(
            timeout=PROVIDER_HTTP_TIMEOUT,
            headers={"User-Agent": VITA_BOOK_USER_AGENT},
        ) as client:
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

        async with httpx.AsyncClient(
            timeout=PROVIDER_HTTP_TIMEOUT,
            headers={"User-Agent": VITA_BOOK_USER_AGENT},
        ) as client:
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
        is_in_cooldown=_is_in_cooldown,
        set_cooldown=_set_cooldown,
        retry_after_fn=_retry_after_seconds,
        parse_json_dict=_parse_json_dict,
        rate_limit_exc_cls=ProviderRateLimitedError,
        malformed_exc_cls=ProviderMalformedResponseError,
        settings_getter=get_settings,
    )


async def _run_provider_isolated(
    provider: str,
    coro: Any,
    timeout_seconds: float,
) -> Tuple[str, List[BookSearchResult], str]:
    try:
        items = await asyncio.wait_for(coro, timeout=timeout_seconds)
        return provider, items, "ok"
    except asyncio.TimeoutError:
        logger.warning("[BookProviders] Timeout su fonte '%s' (> %.1fs).", provider, timeout_seconds)
        return provider, [], "timeout"
    except Exception as exc:
        if isinstance(exc, ProviderRateLimitedError) or isinstance(exc.__cause__, ProviderRateLimitedError):
            logger.warning("[BookProviders] Rate-limit/cooldown su '%s': %s", provider, exc.__cause__ or exc)
            return provider, [], "rate_limited"
        settings = get_settings()
        api_key = settings.google_books_api_key.get_secret_value() if settings.google_books_api_key else ""
        safe_reason = sanitize_secret_from_text(str(exc), api_key)
        logger.warning("[BookProviders] Fonte '%s' non disponibile: %s", provider, safe_reason)
        return provider, [], "unavailable"


async def search_three_providers(
    *,
    query: str,
    isbn_13: Optional[str] = None,
    page: int = 1,
    page_size: int = 20,
    lang: Optional[str] = "it",
    use_persistent_db: bool = True,
    cache_db: Optional[Any] = None,
    provider_timeout_seconds: float = PROVIDER_OVERALL_TIMEOUT_SECONDS,
) -> MultiProviderSearchResult:
    """Esegue in parallelo Apple Books IT, Google Books e Open Library (MAI Big Book)."""
    outcomes = await asyncio.gather(
        _run_provider_isolated(
            "apple_books",
            fetch_apple_books_results(
                query=query, isbn_13=isbn_13, page=page, page_size=page_size,
                use_persistent_db=use_persistent_db, cache_db=cache_db,
            ),
            provider_timeout_seconds,
        ),
        _run_provider_isolated(
            "google_books",
            fetch_google_books_results(
                query=query, isbn_13=isbn_13, page=page, page_size=page_size, lang=lang,
                use_persistent_db=use_persistent_db, cache_db=cache_db,
            ),
            provider_timeout_seconds,
        ),
        _run_provider_isolated(
            "open_library",
            fetch_open_library_results(
                query=query, isbn_13=isbn_13, page=page, page_size=page_size,
                use_persistent_db=use_persistent_db, cache_db=cache_db,
            ),
            provider_timeout_seconds,
        ),
    )
    out = MultiProviderSearchResult()
    for provider, items, status_label in outcomes:
        out.results_by_provider[provider] = items
        out.sources_status[provider] = status_label
        if status_label != "ok":
            out.unavailable_sources.append(provider)
    return out
