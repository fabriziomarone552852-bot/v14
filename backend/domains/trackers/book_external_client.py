"""
External Book Catalog Search Client:
Hybrid resilient 3-tier search cascade:
- Italian text queries: Apple Books IT primary (HD covers, Italian titles/trame/genres, no API key)
  with automatic Google Books supplementation when < 6 results, and Open Library fallback.
- ISBN queries (or non-IT): Google Books primary (with 5-min HTTP 429 cooldown) -> Open Library -> Apple Books IT.
Re-exports `enrich_book_on_save` and date/cover helpers from `book_enrichment_client.py`.
"""
from __future__ import annotations

import logging
import re
import time
from typing import Any, Dict, List, Optional

import httpx

from backend.core.settings import get_settings
from backend.domains.trackers.book_enrichment_client import (
    APPLE_ITUNES_LOOKUP,
    APPLE_ITUNES_SEARCH,
    USER_AGENT_HEADERS,
    clean_google_books_cover_url,
    enrich_book_on_save,
    parse_iso_date as _parse_iso_date,
    parse_year as _parse_year,
)
from backend.domains.trackers.book_external_mappers import (
    is_isbn_query as _is_isbn_query,
    map_apple_ebook as _map_apple_ebook,
    map_google_volume as _map_google_volume,
    map_open_library_doc as _map_open_library_doc,
)
from backend.domains.trackers.book_schemas import BookPaginatedSearch, BookSearchResult

logger = logging.getLogger(__name__)

GOOGLE_BOOKS_BASE = "https://www.googleapis.com/books/v1/volumes"
OPEN_LIBRARY_SEARCH = "https://openlibrary.org/search.json"
OPEN_LIBRARY_FIELDS = (
    "key,title,subtitle,author_name,first_publish_year,isbn,cover_i,"
    "publisher,number_of_pages_median,language,subject,ratings_average"
)

# Circuit-breakers: temporary cooldowns on rate-limit responses
_GOOGLE_COOLDOWN_SECONDS = 300.0
_google_books_cooldown_until: float = 0.0
_APPLE_COOLDOWN_SECONDS = 60.0
_apple_books_cooldown_until: float = 0.0

__all__ = [
    "GOOGLE_BOOKS_BASE",
    "clean_google_books_cover_url",
    "enrich_book_on_save",
    "search_google_books",
    "search_apple_books_it",
    "search_open_library",
    "search_external_books",
    "_map_google_volume",
    "_parse_year",
    "_parse_iso_date",
]


async def search_google_books(
    query: str,
    page: int = 1,
    page_size: int = 20,
    lang: Optional[str] = "it",
) -> BookPaginatedSearch:
    """Fast search via Google Books API with 429 cooldown circuit-breaker."""
    global _google_books_cooldown_until
    cleaned_q = query.strip()
    if not cleaned_q:
        return BookPaginatedSearch(page=page, results=[], total_pages=0, total_results=0, provider="google_books")

    if time.monotonic() < _google_books_cooldown_until:
        raise RuntimeError("Google Books API in cooldown after HTTP 429")

    isbn = _is_isbn_query(cleaned_q)
    q_param = f"isbn:{isbn}" if isbn else cleaned_q
    start_index = max(0, (page - 1) * page_size)

    params: Dict[str, Any] = {
        "q": q_param,
        "startIndex": start_index,
        "maxResults": min(page_size, 40),
        "printType": "books",
    }
    if lang and not isbn:
        params["langRestrict"] = lang

    settings = get_settings()
    req_headers = dict(USER_AGENT_HEADERS)
    if settings.google_books_api_key:
        req_headers["X-Goog-Api-Key"] = settings.google_books_api_key.get_secret_value()

    async with httpx.AsyncClient(timeout=8.0, headers=req_headers) as client:
        resp = await client.get(GOOGLE_BOOKS_BASE, params=params)
        if resp.status_code == 429:
            _google_books_cooldown_until = time.monotonic() + _GOOGLE_COOLDOWN_SECONDS
        resp.raise_for_status()
        data = resp.json()

        items = data.get("items") or []
        if not items and lang and not isbn:
            params.pop("langRestrict", None)
            resp = await client.get(GOOGLE_BOOKS_BASE, params=params)
            if resp.status_code == 429:
                _google_books_cooldown_until = time.monotonic() + _GOOGLE_COOLDOWN_SECONDS
            resp.raise_for_status()
            data = resp.json()
            items = data.get("items") or []

    mapped = [r for item in items if (r := _map_google_volume(item)) is not None]
    total_items = int(data.get("totalItems") or len(mapped))
    total_pages = max(1, min(15, (total_items + page_size - 1) // page_size)) if mapped else 0

    return BookPaginatedSearch(
        page=page,
        results=mapped,
        total_pages=total_pages,
        total_results=total_items,
        provider="google_books",
    )


async def search_apple_books_it(
    query: str,
    page: int = 1,
    page_size: int = 20,
) -> BookPaginatedSearch:
    """Fast Italian book search via Apple Books iTunes API (free, no API key) with 403/429 cooldown."""
    global _apple_books_cooldown_until
    cleaned_q = query.strip()
    if not cleaned_q:
        return BookPaginatedSearch(page=page, results=[], total_pages=0, total_results=0, provider="apple_books")

    if time.monotonic() < _apple_books_cooldown_until:
        raise RuntimeError("Apple Books API in cooldown after rate-limit")

    plain_q = re.sub(r'\b(?:inauthor|subject|intitle):', '', cleaned_q).replace('"', '').strip()
    isbn = _is_isbn_query(plain_q)

    async with httpx.AsyncClient(timeout=8.0, headers=USER_AGENT_HEADERS) as client:
        if isbn:
            resp = await client.get(APPLE_ITUNES_LOOKUP, params={"isbn": isbn, "country": "it"})
        else:
            fetch_limit = min(60, page * page_size + page_size)
            resp = await client.get(
                APPLE_ITUNES_SEARCH,
                params={"term": plain_q, "country": "it", "media": "ebook", "entity": "ebook", "limit": fetch_limit},
            )
        if resp.status_code in (403, 429):
            _apple_books_cooldown_until = time.monotonic() + _APPLE_COOLDOWN_SECONDS
        resp.raise_for_status()
        raw_results = resp.json().get("results") or []

    mapped_all = [r for item in raw_results if (r := _map_apple_ebook(item)) is not None]
    start = max(0, (page - 1) * page_size)
    page_slice = mapped_all[start : start + page_size]
    total_items = len(mapped_all)
    total_pages = max(1, (total_items + page_size - 1) // page_size) if page_slice else 0

    return BookPaginatedSearch(
        page=page,
        results=page_slice,
        total_pages=total_pages,
        total_results=total_items,
        provider="apple_books",
    )


async def search_open_library(
    query: str,
    page: int = 1,
    page_size: int = 20,
) -> BookPaginatedSearch:
    """Optimized Open Library search with lean field projection and User-Agent."""
    cleaned_q = query.strip()
    if not cleaned_q:
        return BookPaginatedSearch(page=page, results=[], total_pages=0, total_results=0, provider="open_library")

    plain_q = re.sub(r'\b(?:inauthor|subject|intitle):', '', cleaned_q).replace('"', '').strip()
    isbn = _is_isbn_query(plain_q)
    params: Dict[str, Any] = {
        "page": page,
        "limit": page_size,
        "fields": OPEN_LIBRARY_FIELDS,
    }
    if isbn:
        params["isbn"] = isbn
    else:
        params["q"] = plain_q

    async with httpx.AsyncClient(timeout=12.0, headers=USER_AGENT_HEADERS) as client:
        resp = await client.get(OPEN_LIBRARY_SEARCH, params=params)
        resp.raise_for_status()
        data = resp.json()

    docs = data.get("docs") or []
    mapped = [r for doc in docs if (r := _map_open_library_doc(doc)) is not None]
    total_items = int(data.get("numFound") or len(mapped))
    total_pages = max(1, min(15, (total_items + page_size - 1) // page_size)) if mapped else 0

    return BookPaginatedSearch(
        page=page,
        results=mapped,
        total_pages=total_pages,
        total_results=total_items,
        provider="open_library",
    )


def _merge_search_results(
    primary: List[BookSearchResult],
    secondary: List[BookSearchResult],
    limit: int,
) -> List[BookSearchResult]:
    merged: List[BookSearchResult] = list(primary)
    seen_titles = {re.sub(r"[^a-z0-9]", "", r.title.lower()) for r in primary if r.title}
    seen_isbns = {r.isbn_13 for r in primary if r.isbn_13}
    for item in secondary:
        if len(merged) >= limit:
            break
        norm_t = re.sub(r"[^a-z0-9]", "", item.title.lower())
        if (norm_t and norm_t in seen_titles) or (item.isbn_13 and item.isbn_13 in seen_isbns):
            continue
        if norm_t:
            seen_titles.add(norm_t)
        if item.isbn_13:
            seen_isbns.add(item.isbn_13)
        merged.append(item)
    return merged


async def _try_google_then_open_library(
    query: str,
    page: int,
    page_size: int,
    lang: Optional[str],
) -> Optional[BookPaginatedSearch]:
    try:
        gb_res = await search_google_books(query=query, page=page, page_size=page_size, lang=lang)
        if gb_res.results:
            return gb_res
    except Exception as exc:
        logger.warning("[BookExternalClient] Google Books unavailable (%s), trying Open Library.", exc)

    try:
        ol_res = await search_open_library(query=query, page=page, page_size=page_size)
        if ol_res.results:
            return ol_res
    except Exception as exc:
        logger.warning("[BookExternalClient] Open Library fallback failed: %s", exc)
    return None


async def search_external_books(
    query: str,
    page: int = 1,
    page_size: int = 20,
    lang: Optional[str] = "it",
) -> BookPaginatedSearch:
    """
    Hybrid resilient 3-tier search:
    - ISBN queries (or non-IT): Google Books -> Open Library -> Apple Books IT.
    - Italian text queries: Apple Books IT primary (HD covers, Italian titles/trame/genres).
      If Apple returns < 6 results on page 1 (or fails), supplements/falls back via Google Books -> Open Library.
    """
    is_isbn = _is_isbn_query(query) is not None

    if not is_isbn and lang == "it":
        apple_res: Optional[BookPaginatedSearch] = None
        try:
            apple_res = await search_apple_books_it(query=query, page=page, page_size=page_size)
        except Exception as exc:
            logger.warning("[BookExternalClient] Apple Books IT failed (%s), trying Google Books.", exc)

        if apple_res and apple_res.results:
            if page > 1 or len(apple_res.results) >= 6:
                return apple_res
            supp = await _try_google_then_open_library(query=query, page=1, page_size=page_size, lang=lang)
            if supp and supp.results:
                combined = _merge_search_results(apple_res.results, supp.results, page_size)
                return BookPaginatedSearch(
                    page=page,
                    results=combined,
                    total_pages=max(apple_res.total_pages, supp.total_pages),
                    total_results=max(len(combined), supp.total_results),
                    provider=f"apple_books+{supp.provider}",
                )
            return apple_res

        fallback = await _try_google_then_open_library(query=query, page=page, page_size=page_size, lang=lang)
        return fallback or BookPaginatedSearch(page=page, results=[], total_pages=0, total_results=0, provider="fallback_error")

    primary = await _try_google_then_open_library(query=query, page=page, page_size=page_size, lang=lang)
    if primary:
        return primary

    try:
        apple_res = await search_apple_books_it(query=query, page=page, page_size=page_size)
        if apple_res.results:
            return apple_res
    except Exception as exc:
        logger.warning("[BookExternalClient] Apple Books IT fallback failed: %s", exc)

    return BookPaginatedSearch(page=page, results=[], total_pages=0, total_results=0, provider="fallback_error")
