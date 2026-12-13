"""
External Book Catalog Search Client:
3-tier resilient search cascade:
1. Google Books API (with automatic 5-minute cooldown circuit-breaker on HTTP 429)
2. Apple Books IT iTunes Search API (fast, Italian titles/synopses/HD covers, no API key)
3. Optimized Open Library API (lean `fields` projection + descriptive `User-Agent`)
Re-exports `enrich_book_on_save` and date/cover helpers from `book_enrichment_client.py`.
"""
from __future__ import annotations

import html
import logging
import re
import time
from typing import Any, Dict, List, Optional, Tuple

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
    upgrade_apple_artwork_url,
)
from backend.domains.trackers.book_schemas import BookPaginatedSearch, BookSearchResult

logger = logging.getLogger(__name__)

GOOGLE_BOOKS_BASE = "https://www.googleapis.com/books/v1/volumes"
OPEN_LIBRARY_SEARCH = "https://openlibrary.org/search.json"
OPEN_LIBRARY_COVER_ID = "https://covers.openlibrary.org/b/id/{cover_id}-L.jpg"
OPEN_LIBRARY_FIELDS = (
    "key,title,subtitle,author_name,first_publish_year,isbn,cover_i,"
    "publisher,number_of_pages_median,language,subject,ratings_average"
)

_ISBN_RE = re.compile(r"^[0-9Xx\- ]{10,17}$")
_HTML_TAG_RE = re.compile(r"<[^>]+>")
_HTML_BR_RE = re.compile(r"<br\s*/?>|</p>", re.IGNORECASE)

# Circuit-breaker: skip Google Books for 5 minutes after receiving HTTP 429
_GOOGLE_COOLDOWN_SECONDS = 300.0
_google_books_cooldown_until: float = 0.0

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


def _clean_isbn(raw: str) -> str:
    return re.sub(r"[^0-9Xx]", "", raw).upper()


def _is_isbn_query(query: str) -> Optional[str]:
    stripped = query.strip()
    if not _ISBN_RE.match(stripped):
        return None
    cleaned = _clean_isbn(stripped)
    return cleaned if len(cleaned) in (10, 13) else None


def _strip_html(raw: Optional[str]) -> Optional[str]:
    if not raw or not isinstance(raw, str):
        return None
    text = _HTML_BR_RE.sub("\n", raw)
    text = _HTML_TAG_RE.sub("", text)
    text = html.unescape(text)
    text = re.sub(r"\n{3,}", "\n\n", text).strip()
    return text or None


def _extract_google_isbns(identifiers: List[Dict[str, Any]]) -> Tuple[Optional[str], Optional[str]]:
    isbn_10: Optional[str] = None
    isbn_13: Optional[str] = None
    for ident in identifiers or []:
        id_type = str(ident.get("type") or "").upper()
        val = _clean_isbn(str(ident.get("identifier") or ""))
        if id_type == "ISBN_13" and len(val) == 13:
            isbn_13 = val
        elif id_type == "ISBN_10" and len(val) == 10:
            isbn_10 = val
    return isbn_10, isbn_13


def _map_google_volume(item: Dict[str, Any]) -> Optional[BookSearchResult]:
    vol = item.get("volumeInfo") or {}
    title = (vol.get("title") or "").strip()
    gb_id = item.get("id")
    if not title or not gb_id:
        return None

    isbn_10, isbn_13 = _extract_google_isbns(vol.get("industryIdentifiers") or [])
    image_links = vol.get("imageLinks") or {}
    raw_cover = (
        image_links.get("extraLarge")
        or image_links.get("large")
        or image_links.get("medium")
        or image_links.get("thumbnail")
        or image_links.get("smallThumbnail")
    )
    categories = vol.get("categories") or []
    genres = ", ".join(str(c).strip() for c in categories if str(c).strip()) or None
    published_date = vol.get("publishedDate")
    authors = [str(a).strip() for a in (vol.get("authors") or []) if str(a).strip()]

    return BookSearchResult(
        external_id=str(gb_id),
        google_books_id=str(gb_id),
        isbn_10=isbn_10,
        isbn_13=isbn_13,
        source="google_books",
        title=title,
        subtitle=(vol.get("subtitle") or "").strip() or None,
        authors=authors,
        overview=_strip_html(vol.get("description")),
        publisher=(vol.get("publisher") or "").strip() or None,
        published_date=str(published_date)[:20] if published_date else None,
        published_year=_parse_year(published_date),
        page_count=int(vol["pageCount"]) if isinstance(vol.get("pageCount"), int) and vol["pageCount"] > 0 else None,
        language=(vol.get("language") or "").strip()[:16] or None,
        genres=genres[:255] if genres else None,
        cover_url=clean_google_books_cover_url(raw_cover),
        average_rating=float(vol["averageRating"]) if vol.get("averageRating") is not None else None,
    )


def _extract_isbn13_from_apple_artwork(raw_art: Optional[str]) -> Optional[str]:
    """Apple Books artwork URLs frequently embed the book's ISBN-13 in the filename."""
    if not isinstance(raw_art, str):
        return None
    match = re.search(r"(97[89]\d{10})(?:[._/-]|$)", raw_art)
    return match.group(1) if match else None


def _map_apple_ebook(item: Dict[str, Any]) -> Optional[BookSearchResult]:
    title = str(item.get("trackName") or "").strip()
    track_id = item.get("trackId")
    if not title or not track_id:
        return None

    artist = str(item.get("artistName") or "").strip()
    authors = [artist] if artist else []
    raw_genres = [
        str(g).strip()
        for g in (item.get("genres") or [])
        if str(g).strip() and str(g).strip().lower() not in ("libri", "books", "ebook")
    ]
    genres = ", ".join(raw_genres[:4])[:255] if raw_genres else None
    rel_raw = item.get("releaseDate")
    rel_dt = _parse_iso_date(rel_raw)
    published_date = rel_dt.isoformat() if rel_dt else (str(rel_raw)[:10] if rel_raw else None)
    raw_art = item.get("artworkUrl100") or item.get("artworkUrl60")
    isbn_13 = _extract_isbn13_from_apple_artwork(raw_art)

    return BookSearchResult(
        external_id=f"apple:{track_id}",
        isbn_13=isbn_13,
        source="apple_books",
        title=title,
        authors=authors,
        overview=_strip_html(item.get("description")),
        published_date=published_date,
        published_year=rel_dt.year if rel_dt else _parse_year(published_date),
        language="it",
        genres=genres,
        cover_url=upgrade_apple_artwork_url(raw_art),
        average_rating=float(item["averageUserRating"]) if item.get("averageUserRating") is not None else None,
    )


def _map_open_library_doc(doc: Dict[str, Any]) -> Optional[BookSearchResult]:
    title = (doc.get("title") or "").strip()
    key = (doc.get("key") or "").strip()
    if not title or not key:
        return None

    isbns = [str(x) for x in (doc.get("isbn") or [])]
    isbn_13 = next((_clean_isbn(x) for x in isbns if len(_clean_isbn(x)) == 13), None)
    isbn_10 = next((_clean_isbn(x) for x in isbns if len(_clean_isbn(x)) == 10), None)
    cover_i = doc.get("cover_i")
    cover_url = OPEN_LIBRARY_COVER_ID.format(cover_id=cover_i) if cover_i else None

    authors = [str(a).strip() for a in (doc.get("author_name") or []) if str(a).strip()]
    subjects = [str(s).strip() for s in (doc.get("subject") or [])[:4] if str(s).strip()]
    publishers = [str(p).strip() for p in (doc.get("publisher") or []) if str(p).strip()]
    first_year = doc.get("first_publish_year")
    pages = doc.get("number_of_pages_median")
    langs = doc.get("language") or []

    return BookSearchResult(
        external_id=key,
        open_library_key=key,
        isbn_10=isbn_10,
        isbn_13=isbn_13,
        source="open_library",
        title=title,
        subtitle=(doc.get("subtitle") or "").strip() or None,
        authors=authors,
        overview=None,
        publisher=publishers[0][:255] if publishers else None,
        published_date=str(first_year) if first_year else None,
        published_year=int(first_year) if isinstance(first_year, int) else None,
        page_count=int(pages) if isinstance(pages, int) and pages > 0 else None,
        language=str(langs[0])[:16] if langs else None,
        genres=", ".join(subjects)[:255] if subjects else None,
        cover_url=cover_url,
        average_rating=float(doc["ratings_average"]) if doc.get("ratings_average") is not None else None,
    )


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
    if settings.google_books_api_key:
        params["key"] = settings.google_books_api_key.get_secret_value()

    async with httpx.AsyncClient(timeout=8.0, headers=USER_AGENT_HEADERS) as client:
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
    """Fast Italian book search via Apple Books iTunes API (free, no API key)."""
    cleaned_q = query.strip()
    if not cleaned_q:
        return BookPaginatedSearch(page=page, results=[], total_pages=0, total_results=0, provider="apple_books")

    # Strip Google Books operator syntax (e.g. inauthor:"...", subject:"...")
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


async def search_external_books(
    query: str,
    page: int = 1,
    page_size: int = 20,
    lang: Optional[str] = "it",
) -> BookPaginatedSearch:
    """Resilient 3-tier search: Google Books -> Apple Books IT -> Open Library."""
    try:
        result = await search_google_books(query=query, page=page, page_size=page_size, lang=lang)
        if result.results:
            return result
    except Exception as exc:
        logger.warning("[BookExternalClient] Google Books unavailable (%s), trying fallbacks.", exc)

    # Prefer Apple Books IT for fast Italian titles, covers, and descriptions
    if lang == "it":
        try:
            apple_res = await search_apple_books_it(query=query, page=page, page_size=page_size)
            if apple_res.results:
                return apple_res
        except Exception as exc:
            logger.warning("[BookExternalClient] Apple Books IT fallback failed (%s), trying Open Library.", exc)

    try:
        return await search_open_library(query=query, page=page, page_size=page_size)
    except Exception as exc:
        logger.warning("[BookExternalClient] Open Library fallback also failed: %s", exc)
        return BookPaginatedSearch(page=page, results=[], total_pages=0, total_results=0, provider="fallback_error")
