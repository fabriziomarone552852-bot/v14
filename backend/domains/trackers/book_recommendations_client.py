"""
External HTTP providers for Book Recommendations:
1. Primary (catalog books only): Big Book API (`GET /search-books` + `GET /{id}/similar`).
2. Fallback & Pre-add Preview: Genre-overlap cascade (`book_genre_recs.py`), zero Big Book quota usage.
"""
from __future__ import annotations

import logging
from typing import Any, Dict, List, Optional

import httpx

from backend.domains.trackers.book_genre_recs import (
    fetch_genre_cascade_recommendations,
    norm_text,
    titles_overlap,
)
from backend.domains.trackers.book_models import BookCatalog
from backend.domains.trackers.book_schemas import BookRecommendationItem

logger = logging.getLogger(__name__)

BIG_BOOK_SEARCH_URL = "https://api.bigbookapi.com/search-books"
BIG_BOOK_SIMILAR_URL = "https://api.bigbookapi.com/{big_book_id}/similar"

__all__ = [
    "BigBookQuotaError",
    "norm_text",
    "titles_overlap",
    "clean_cover_url",
    "is_same_book",
    "fetch_big_book_recommendations",
    "fetch_genre_fallback_recommendations",
]


class BigBookQuotaError(Exception):
    """Raised when Big Book API returns HTTP 402 (daily quota exhausted)."""


def clean_cover_url(url: Optional[str]) -> Optional[str]:
    if not url or not isinstance(url, str):
        return None
    cleaned = url.strip()
    if not cleaned:
        return None
    if cleaned.startswith("http://"):
        cleaned = "https://" + cleaned[7:]
    return cleaned


def is_same_book(
    book: BookCatalog,
    *,
    title: str,
    google_books_id: Optional[str] = None,
    isbn_13: Optional[str] = None,
    big_book_id: Optional[int] = None,
) -> bool:
    if big_book_id and book.big_book_id and big_book_id == book.big_book_id:
        return True
    if google_books_id and book.google_books_id and google_books_id == book.google_books_id:
        return True
    if isbn_13 and book.isbn_13 and isbn_13 == book.isbn_13:
        return True
    if norm_text(title) and norm_text(title) == norm_text(book.title):
        return True
    if book.original_title and norm_text(title) == norm_text(book.original_title):
        return True
    return False


def _flatten_big_book_search(data: Dict[str, Any]) -> List[Dict[str, Any]]:
    raw_books = data.get("books") or []
    flat: List[Dict[str, Any]] = []
    for entry in raw_books:
        if isinstance(entry, list):
            flat.extend(item for item in entry if isinstance(item, dict))
        elif isinstance(entry, dict):
            flat.append(entry)
    return flat


async def _resolve_big_book_id(
    client: httpx.AsyncClient,
    api_key: str,
    book: BookCatalog,
) -> Optional[int]:
    if book.big_book_id:
        return book.big_book_id

    headers = {"x-api-key": api_key}

    # 1. Exact ISBN-13 lookup
    if book.isbn_13:
        resp = await client.get(
            BIG_BOOK_SEARCH_URL,
            params={"isbn": book.isbn_13, "number": 1},
            headers=headers,
        )
        if resp.status_code == 402:
            raise BigBookQuotaError("Big Book API daily quota exceeded")
        if resp.status_code == 200:
            candidates = _flatten_big_book_search(resp.json())
            if candidates and candidates[0].get("id"):
                return int(candidates[0]["id"])

    # 2. Title + first author (and original_title fallback)
    authors = [str(a).strip() for a in (book.authors or []) if str(a).strip()]
    first_author = authors[0] if authors else ""
    queries: List[str] = []
    if book.title:
        queries.append(f"{book.title} {first_author}".strip())
    if book.original_title and norm_text(book.original_title) != norm_text(book.title):
        queries.append(f"{book.original_title} {first_author}".strip())

    for q in queries:
        resp = await client.get(
            BIG_BOOK_SEARCH_URL,
            params={"query": q, "number": 3},
            headers=headers,
        )
        if resp.status_code == 402:
            raise BigBookQuotaError("Big Book API daily quota exceeded")
        if resp.status_code != 200:
            continue
        candidates = _flatten_big_book_search(resp.json())
        if not candidates:
            continue
        for cand in candidates:
            cand_title = str(cand.get("title") or "")
            if titles_overlap(book.title, cand_title) or (
                book.original_title and titles_overlap(book.original_title, cand_title)
            ):
                if cand.get("id"):
                    return int(cand["id"])
        if first_author and candidates[0].get("id"):
            return int(candidates[0]["id"])

    return None


async def fetch_big_book_recommendations(
    api_key: str,
    book: BookCatalog,
    limit: int = 12,
) -> tuple[Optional[int], List[BookRecommendationItem]]:
    async with httpx.AsyncClient(timeout=8.0) as client:
        bb_id = await _resolve_big_book_id(client, api_key, book)
        if not bb_id:
            return None, []

        resp = await client.get(
            BIG_BOOK_SIMILAR_URL.format(big_book_id=bb_id),
            params={"number": limit + 4},
            headers={"x-api-key": api_key},
        )
        if resp.status_code == 402:
            raise BigBookQuotaError("Big Book API daily quota exceeded")
        resp.raise_for_status()
        data = resp.json()

    raw_similar = data.get("similar_books") or []
    seen_titles: set[str] = set()
    items: List[BookRecommendationItem] = []

    for entry in raw_similar:
        if not isinstance(entry, dict):
            continue
        title = str(entry.get("title") or "").strip()
        raw_id = entry.get("id")
        if not title or raw_id is None:
            continue
        rec_bb_id = int(raw_id)
        if is_same_book(book, title=title, big_book_id=rec_bb_id):
            continue
        norm_t = norm_text(title)
        if norm_t in seen_titles:
            continue
        seen_titles.add(norm_t)

        items.append(
            BookRecommendationItem(
                id=f"bb:{rec_bb_id}",
                big_book_id=rec_bb_id,
                title=title,
                subtitle=(str(entry.get("subtitle")).strip() if entry.get("subtitle") else None),
                cover_url=clean_cover_url(entry.get("image")),
                source="big_book_api",
            )
        )
        if len(items) >= limit:
            break

    return bb_id, items


async def fetch_genre_fallback_recommendations(
    book: BookCatalog,
    limit: int = 12,
) -> List[BookRecommendationItem]:
    authors = [str(a).strip() for a in (book.authors or []) if str(a).strip()]
    return await fetch_genre_cascade_recommendations(
        title=book.title,
        genres_raw=book.genres,
        authors=authors,
        original_title=book.original_title,
        google_books_id=book.google_books_id,
        isbn_13=book.isbn_13,
        limit=limit,
    )
