"""
Provider Google Books dedicato (v15.10.0 Blocco 2A / Parte 1) conforme ai ToS §5e e anti-leak chiave API:
- Funziona anche SENZA `GOOGLE_BOOKS_API_KEY`.
- Se configurata, passa la chiave SOLO nell'header `X-Goog-Api-Key` (MAI nell'URL, log, errori o cache).
- Cache SOLO secondo gli header HTTP `Cache-Control` / `Expires` (0 cache su `no-store`/`no-cache`, 0 stale).
- Vero single-flight in-flight coalescing + client HTTP keep-alive condiviso.
- Nessuna trama, copertina o voto medio Google salvati in cache o DB.
"""
from __future__ import annotations

import asyncio
from datetime import datetime
from typing import Any, AsyncContextManager, Callable, Dict, List, Optional
from weakref import WeakKeyDictionary

import httpx

from backend.core.concurrency import run_with_db_in_thread
from backend.core.external_cache import (
    CachedPayload,
    get_ram_entry,
    make_storage_key,
    now_utc,
    read_db_cache_entry_sync,
    set_ram_entry,
    write_db_cache_entry_sync,
)
from backend.core.settings import get_settings
from backend.domains.trackers.book_cover_utils import parse_http_cache_ttl_seconds
from backend.domains.trackers.book_external_mappers import map_google_volume
from backend.domains.trackers.book_schemas import BookSearchResult
from backend.domains.trackers.book_text_utils import (
    normalize_book_text,
    sanitize_secret_from_text,
)

GOOGLE_BOOKS_URL = "https://www.googleapis.com/books/v1/volumes"
GOOGLE_CACHE_NAMESPACE = "books_search_google"
GOOGLE_DEFAULT_COOLDOWN_SECONDS = 300.0
_google_in_flight: WeakKeyDictionary[
    asyncio.AbstractEventLoop, Dict[str, asyncio.Task[List[Dict[str, Any]]]]
] = WeakKeyDictionary()


def _get_in_flight_map() -> Dict[str, asyncio.Task[List[Dict[str, Any]]]]:
    loop = asyncio.get_running_loop()
    mapping = _google_in_flight.get(loop)
    if mapping is None:
        mapping = {}
        _google_in_flight[loop] = mapping
    return mapping


def _read_valid_google_envelope(
    entry: Optional[CachedPayload],
    ref_now: datetime,
) -> Optional[List[Dict[str, Any]]]:
    """Restituisce i risultati Google SOLO se non ancora scaduti (zero stale serving)."""
    if entry is None or not isinstance(entry.payload, dict):
        return None
    exp_epoch = entry.payload.get("expires_at_epoch")
    items = entry.payload.get("items")
    if not isinstance(exp_epoch, (int, float)) or not isinstance(items, list):
        return None
    if ref_now.timestamp() >= float(exp_epoch):
        return None
    return [it for it in items if isinstance(it, dict)]


def _sanitize_google_items_for_cache(raw_items: List[Any]) -> List[Dict[str, Any]]:
    """Mantiene in cache SOLO metadati bibliografici consentiti (mai chiavi, trame, copertine o voti)."""
    clean_items: List[Dict[str, Any]] = []
    for it in raw_items:
        if not isinstance(it, dict):
            continue
        vol = it.get("volumeInfo")
        if not isinstance(vol, dict):
            continue
        image_links = vol.get("imageLinks")
        has_cover = isinstance(image_links, dict) and any(
            isinstance(v, str) and v.strip().startswith(("http://", "https://"))
            for v in image_links.values()
        )
        clean_items.append(
            {
                "id": it.get("id"),
                "volumeInfo": {
                    "title": vol.get("title"),
                    "subtitle": vol.get("subtitle"),
                    "authors": vol.get("authors"),
                    "publisher": vol.get("publisher"),
                    "publishedDate": vol.get("publishedDate"),
                    "pageCount": vol.get("pageCount"),
                    "categories": vol.get("categories"),
                    "language": vol.get("language"),
                    "industryIdentifiers": vol.get("industryIdentifiers"),
                    "infoLink": vol.get("infoLink"),
                    "canonicalVolumeLink": vol.get("canonicalVolumeLink"),
                    "hasCover": has_cover,
                },
                "saleInfo": {"isEbook": bool((it.get("saleInfo") or {}).get("isEbook"))},
            }
        )
    return clean_items


async def _execute_google_fetch_single_flight(
    *,
    raw_key: str,
    storage_key: str,
    query: str,
    isbn_13: Optional[str],
    page: int,
    page_size: int,
    lang: Optional[str],
    use_persistent_db: bool,
    cache_db: Optional[Any],
    user_agent: str,
    http_timeout: httpx.Timeout,
    http_client_cm: Optional[Callable[[], AsyncContextManager[httpx.AsyncClient]]],
    is_in_cooldown: Callable[[str], bool],
    set_cooldown: Callable[[str, float], None],
    retry_after_fn: Callable[[httpx.Headers, float], float],
    parse_json_dict: Callable[[httpx.Response, str], Dict[str, Any]],
    rate_limit_exc_cls: type[Exception],
    malformed_exc_cls: type[Exception],
    settings_getter: Callable[[], Any],
) -> List[Dict[str, Any]]:
    ref_now = now_utc()
    ram_items = _read_valid_google_envelope(get_ram_entry(storage_key), ref_now)
    if ram_items is not None:
        return ram_items

    if use_persistent_db:
        db_hit = await run_with_db_in_thread(
            read_db_cache_entry_sync, GOOGLE_CACHE_NAMESPACE, raw_key, db=cache_db
        )
        db_items = _read_valid_google_envelope(db_hit, ref_now)
        if db_items is not None and db_hit is not None:
            set_ram_entry(storage_key, db_hit)
            return db_items

    if is_in_cooldown("google_books"):
        raise rate_limit_exc_cls("Google Books API in pausa temporanea dopo 403/429")

    settings = settings_getter()
    api_key = settings.google_books_api_key.get_secret_value().strip() if settings.google_books_api_key else ""
    req_headers: Dict[str, str] = {"User-Agent": user_agent}
    if api_key:
        req_headers["X-Goog-Api-Key"] = api_key

    params: Dict[str, Any] = {
        "q": f"isbn:{isbn_13}" if isbn_13 else query.strip(),
        "startIndex": max(0, (page - 1) * page_size),
        "maxResults": min(page_size, 25),
        "printType": "books",
    }
    if lang and not isbn_13:
        params["langRestrict"] = lang

    async def _do_http(client: httpx.AsyncClient) -> tuple[httpx.Response, List[Any]]:
        resp = await client.get(GOOGLE_BOOKS_URL, params=params, headers=req_headers)
        if resp.status_code in (403, 429):
            set_cooldown("google_books", retry_after_fn(resp.headers, GOOGLE_DEFAULT_COOLDOWN_SECONDS))
            raise rate_limit_exc_cls(f"Google Books HTTP {resp.status_code}")
        resp.raise_for_status()
        data = parse_json_dict(resp, "google_books")
        items = data.get("items") or []
        if not isinstance(items, list):
            raise malformed_exc_cls("google_books: campo items non è una lista")

        if not items and lang and not isbn_13:
            params.pop("langRestrict", None)
            resp = await client.get(GOOGLE_BOOKS_URL, params=params, headers=req_headers)
            if resp.status_code in (403, 429):
                set_cooldown(
                    "google_books",
                    retry_after_fn(resp.headers, GOOGLE_DEFAULT_COOLDOWN_SECONDS),
                )
                raise rate_limit_exc_cls(f"Google Books HTTP {resp.status_code}")
            resp.raise_for_status()
            data = parse_json_dict(resp, "google_books")
            items = data.get("items") or []
            if not isinstance(items, list):
                raise malformed_exc_cls("google_books: campo items non è una lista")
        return resp, items

    try:
        if http_client_cm is not None:
            async with http_client_cm() as client:
                resp, raw_items = await _do_http(client)
        else:
            async with httpx.AsyncClient(timeout=http_timeout, headers=req_headers) as client:
                resp, raw_items = await _do_http(client)
    except (rate_limit_exc_cls, malformed_exc_cls):
        raise
    except Exception as exc:
        safe_msg = sanitize_secret_from_text(str(exc), api_key)
        raise RuntimeError(f"Google Books non raggiungibile: {safe_msg}") from None

    clean_items = _sanitize_google_items_for_cache(raw_items)
    fetch_now = now_utc()
    header_ttl = parse_http_cache_ttl_seconds(resp.headers, fetch_now)
    if header_ttl is not None and header_ttl > 0:
        envelope = {
            "expires_at_epoch": fetch_now.timestamp() + header_ttl,
            "items": clean_items,
        }
        if use_persistent_db:
            await run_with_db_in_thread(
                write_db_cache_entry_sync,
                GOOGLE_CACHE_NAMESPACE,
                raw_key,
                envelope,
                cached_at=fetch_now,
                max_entries=100,
                commit=True,
                db=cache_db,
            )
        else:
            set_ram_entry(
                storage_key,
                CachedPayload(payload=envelope, cached_at=fetch_now, from_cache=True, stale=False),
            )
    return clean_items


async def fetch_google_books_volumes(
    *,
    query: str,
    isbn_13: Optional[str],
    page: int,
    page_size: int,
    lang: Optional[str],
    use_persistent_db: bool,
    cache_db: Optional[Any],
    user_agent: str,
    http_timeout: httpx.Timeout,
    http_client_cm: Optional[Callable[[], AsyncContextManager[httpx.AsyncClient]]] = None,
    is_in_cooldown: Callable[[str], bool],
    set_cooldown: Callable[[str, float], None],
    retry_after_fn: Callable[[httpx.Headers, float], float],
    parse_json_dict: Callable[[httpx.Response, str], Dict[str, Any]],
    rate_limit_exc_cls: type[Exception],
    malformed_exc_cls: type[Exception],
    settings_getter: Callable[[], Any] = get_settings,
) -> List[BookSearchResult]:
    """Esegue ricerca su Google Books con in-flight coalescing, `X-Goog-Api-Key` e cache da header HTTP."""
    lang_tag = (lang or "any").strip().lower()[:8]
    raw_key = f"isbn:{isbn_13}" if isbn_13 else f"q:{normalize_book_text(query, 110)}:l:{lang_tag}:p{page}"
    storage_key = make_storage_key(GOOGLE_CACHE_NAMESPACE, raw_key)

    ram_items = _read_valid_google_envelope(get_ram_entry(storage_key), now_utc())
    if ram_items is not None:
        return [r for it in ram_items if (r := map_google_volume(it)) is not None]

    in_flight = _get_in_flight_map()
    task = in_flight.get(storage_key)
    if task is None:
        task = asyncio.create_task(
            _execute_google_fetch_single_flight(
                raw_key=raw_key,
                storage_key=storage_key,
                query=query,
                isbn_13=isbn_13,
                page=page,
                page_size=page_size,
                lang=lang,
                use_persistent_db=use_persistent_db,
                cache_db=cache_db,
                user_agent=user_agent,
                http_timeout=http_timeout,
                http_client_cm=http_client_cm,
                is_in_cooldown=is_in_cooldown,
                set_cooldown=set_cooldown,
                retry_after_fn=retry_after_fn,
                parse_json_dict=parse_json_dict,
                rate_limit_exc_cls=rate_limit_exc_cls,
                malformed_exc_cls=malformed_exc_cls,
                settings_getter=settings_getter,
            )
        )
        in_flight[storage_key] = task
        task.add_done_callback(
            lambda t, m=in_flight, k=storage_key: m.pop(k, None) if m.get(k) is t else None
        )

    raw_items = await asyncio.shield(task)
    return [r for it in raw_items if (r := map_google_volume(it)) is not None]
