"""
Orchestratore asincrono resiliente per le 3 fonti di ricerca libri (v15.10.0 Parte 1):
- Apple Books IT, Google Books (header `X-Goog-Api-Key`, cache solo da header HTTP) e Open Library.
- Avvio parallelo reale con soft budget (`2.5s`) e completamento selettivo delle fonti `pending`.
- Runtime HTTP keep-alive, rate-limit, cooldown e task cache in `book_provider_runtime.py`.
"""
from __future__ import annotations

import asyncio
from dataclasses import dataclass, field
import logging
import time
from typing import Any, Dict, List, Optional, Sequence, Set, Tuple

from backend.core.external_cache import get_or_fetch_cached
from backend.core.settings import get_settings
from backend.domains.trackers.book_external_mappers import map_apple_ebook, map_open_library_doc
from backend.domains.trackers.book_google_provider import (
    GOOGLE_BOOKS_URL,
    GOOGLE_CACHE_NAMESPACE,
    GOOGLE_DEFAULT_COOLDOWN_SECONDS,
    fetch_google_books_volumes,
)
from backend.domains.trackers.book_provider_runtime import (
    APPLE_CACHE_NAMESPACE,
    APPLE_CACHE_STALE_SECONDS,
    APPLE_CACHE_TTL_SECONDS,
    APPLE_DEFAULT_COOLDOWN_SECONDS,
    APPLE_RATE_LIMIT_MAX_CALLS,
    APPLE_RATE_LIMIT_WINDOW_SECONDS,
    MAX_BG_CACHE_TASKS,
    OL_CACHE_NAMESPACE,
    OL_CACHE_STALE_SECONDS,
    OL_CACHE_TTL_SECONDS,
    OL_DEFAULT_COOLDOWN_SECONDS,
    OL_RATE_LIMIT_MAX_CALLS,
    OL_RATE_LIMIT_WINDOW_SECONDS,
    PROVIDER_HTTP_TIMEOUT,
    PROVIDER_OVERALL_TIMEOUT_SECONDS,
    PROVIDER_SOFT_BUDGET_SECONDS,
    VITA_BOOK_USER_AGENT,
    ProviderMalformedResponseError,
    ProviderRateLimitedError,
    acquire_book_http_client,
    active_background_cache_tasks_count,
    adopt_background_cache_task,
    apple_rate_limiter as _apple_rate_limiter,
    get_shared_http_client as _get_shared_http_client,
    is_in_cooldown as _is_in_cooldown,
    ol_rate_limiter as _ol_rate_limiter,
    parse_json_dict as _parse_json_dict,
    provider_cooldown_until as _provider_cooldown_until,
    reset_provider_state_for_tests,
    retry_after_seconds as _retry_after_seconds,
    set_cooldown as _set_cooldown,
    shutdown_book_providers,
    startup_book_providers,
)
from backend.domains.trackers.book_schemas import BookSearchResult
from backend.domains.trackers.book_text_utils import normalize_book_text, sanitize_secret_from_text

logger = logging.getLogger(__name__)

APPLE_ITUNES_SEARCH_URL = "https://itunes.apple.com/search"
APPLE_ITUNES_LOOKUP_URL = "https://itunes.apple.com/lookup"
OPEN_LIBRARY_SEARCH_URL = "https://openlibrary.org/search.json"
OPEN_LIBRARY_FIELDS = (
    "key,title,subtitle,author_name,first_publish_year,isbn,cover_i,"
    "cover_edition_key,edition_key,publisher,number_of_pages_median,language,subject,ratings_average,ratings_count"
)
VALID_SEARCH_PROVIDERS: Tuple[str, ...] = ("apple_books", "google_books", "open_library")


@dataclass
class MultiProviderSearchResult:
    results_by_provider: Dict[str, List[BookSearchResult]] = field(default_factory=dict)
    sources_status: Dict[str, str] = field(default_factory=dict)
    unavailable_sources: List[str] = field(default_factory=list)
    timings_ms: Dict[str, float] = field(default_factory=dict)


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

        async with acquire_book_http_client() as client:
            if isbn_13:
                resp = await client.get(APPLE_ITUNES_LOOKUP_URL, params={"isbn": isbn_13, "country": "it"})
            else:
                resp = await client.get(
                    APPLE_ITUNES_SEARCH_URL,
                    params={
                        "term": query.strip(),
                        "country": "it",
                        "media": "ebook",
                        "entity": "ebook",
                        "limit": min(40, page * page_size + page_size),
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

        async with acquire_book_http_client() as client:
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
        http_client_cm=acquire_book_http_client,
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
        logger.warning("[BookProviders] Fonte '%s' non disponibile: %s", provider, sanitize_secret_from_text(str(exc), api_key))
        return provider, [], "unavailable", dt


def _record_done_tasks(
    done: Set[asyncio.Task[Tuple[str, List[BookSearchResult], str, float]]],
    out: MultiProviderSearchResult,
) -> bool:
    got_result = False
    for t in done:
        pname, items, st, dt_ms = t.result()
        out.results_by_provider[pname] = items
        out.sources_status[pname] = st
        out.timings_ms[pname] = round(dt_ms, 1)
        if items:
            got_result = True
        if st != "ok":
            out.unavailable_sources.append(pname)
    return got_result


async def search_selected_providers(
    *,
    providers: Sequence[str],
    query: str,
    isbn_13: Optional[str] = None,
    page: int = 1,
    page_size: int = 20,
    lang: Optional[str] = "it",
    use_persistent_db: bool = True,
    cache_db: Optional[Any] = None,
    soft_budget_seconds: Optional[float] = None,
    provider_timeout_seconds: float = PROVIDER_OVERALL_TIMEOUT_SECONDS,
    allow_background_warmup: bool = True,
) -> MultiProviderSearchResult:
    """Avvia in parallelo SOLO le fonti indicate in `providers` (MAI Big Book)."""
    selected = [p for p in dict.fromkeys(providers) if p in VALID_SEARCH_PROVIDERS]
    out = MultiProviderSearchResult()
    if not selected:
        return out

    t_start = time.monotonic()
    hard_deadline = t_start + provider_timeout_seconds
    use_soft_budget = soft_budget_seconds is not None and soft_budget_seconds < provider_timeout_seconds
    soft_deadline = min(hard_deadline, t_start + max(0.05, soft_budget_seconds)) if use_soft_budget else hard_deadline

    def _build_coro(pname: str) -> Any:
        if pname == "apple_books":
            return fetch_apple_books_results(
                query=query, isbn_13=isbn_13, page=page, page_size=page_size,
                use_persistent_db=use_persistent_db, cache_db=cache_db,
            )
        if pname == "google_books":
            return fetch_google_books_results(
                query=query, isbn_13=isbn_13, page=page, page_size=page_size, lang=lang,
                use_persistent_db=use_persistent_db, cache_db=cache_db,
            )
        return fetch_open_library_results(
            query=query, isbn_13=isbn_13, page=page, page_size=page_size,
            use_persistent_db=use_persistent_db, cache_db=cache_db,
        )

    task_map: Dict[asyncio.Task[Tuple[str, List[BookSearchResult], str, float]], str] = {
        asyncio.create_task(_run_provider_with_timing(pname, _build_coro(pname), provider_timeout_seconds)): pname
        for pname in selected
    }
    pending = set(task_map.keys())
    has_any_result = False

    try:
        while pending:
            rem_soft = soft_deadline - time.monotonic()
            if rem_soft <= 0:
                break
            done, pending = await asyncio.wait(pending, timeout=rem_soft, return_when=asyncio.FIRST_COMPLETED)
            has_any_result = _record_done_tasks(done, out) or has_any_result

        while pending and not has_any_result:
            rem_hard = hard_deadline - time.monotonic()
            if rem_hard <= 0:
                break
            done, pending = await asyncio.wait(pending, timeout=rem_hard, return_when=asyncio.FIRST_COMPLETED)
            has_any_result = _record_done_tasks(done, out) or has_any_result
    except asyncio.CancelledError:
        for t in pending:
            if not t.done():
                t.cancel()
        raise

    now_mono = time.monotonic()
    elapsed_ms = round((now_mono - t_start) * 1000.0, 1)
    hit_hard_deadline = now_mono >= (hard_deadline - 0.005)
    for t in pending:
        pname = task_map[t]
        out.results_by_provider[pname] = []
        is_pending = use_soft_budget and has_any_result and not hit_hard_deadline
        out.sources_status[pname] = "pending" if is_pending else "timeout"
        out.timings_ms[pname] = elapsed_ms
        out.unavailable_sources.append(pname)
        if is_pending and allow_background_warmup and cache_db is None:
            adopt_background_cache_task(pname, t)
        else:
            t.cancel()

    return out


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
    """Avvia le 3 fonti in parallelo (Apple Books IT, Google Books, Open Library; MAI Big Book)."""
    return await search_selected_providers(
        providers=VALID_SEARCH_PROVIDERS,
        query=query,
        isbn_13=isbn_13,
        page=page,
        page_size=page_size,
        lang=lang,
        use_persistent_db=use_persistent_db,
        cache_db=cache_db,
        soft_budget_seconds=soft_budget_seconds,
        provider_timeout_seconds=provider_timeout_seconds,
        allow_background_warmup=True,
    )
