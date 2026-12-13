"""
External HTTP providers for Book Recommendations:
1. Primary: Big Book API (`GET /search-books` + `GET /{id}/similar`).
2. Fallback: Google Books API (same author + same genre/subject).
"""
from __future__ import annotations

import logging
import re
import unicodedata
from typing import Any, Dict, List, Optional, Sequence

import httpx

from backend.domains.trackers import book_external_client as ext_client
from backend.domains.trackers.book_models import BookCatalog
from backend.domains.trackers.book_schemas import BookRecommendationItem, BookSearchResult

logger = logging.getLogger(__name__)

BIG_BOOK_SEARCH_URL = "https://api.bigbookapi.com/search-books"
BIG_BOOK_SIMILAR_URL = "https://api.bigbookapi.com/{big_book_id}/similar"


class BigBookQuotaError(Exception):
    """Raised when Big Book API returns HTTP 402 (daily quota exhausted)."""


def norm_text(value: Optional[str]) -> str:
    if not value:
        return ""
    decomposed = unicodedata.normalize("NFKD", value)
    ascii_only = "".join(ch for ch in decomposed if not unicodedata.combining(ch))
    return re.sub(r"[^a-z0-9]", "", ascii_only.lower())


def clean_cover_url(url: Optional[str]) -> Optional[str]:
    if not url or not isinstance(url, str):
        return None
    cleaned = url.strip()
    if not cleaned:
        return None
    if cleaned.startswith("http://"):
        cleaned = "https://" + cleaned[7:]
    return cleaned


def titles_overlap(a: str, b: str) -> bool:
    na, nb = norm_text(a), norm_text(b)
    if not na or not nb:
        return False
    return na == nb or (len(na) >= 4 and na in nb) or (len(nb) >= 4 and nb in na)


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


def _search_result_to_rec(r: BookSearchResult) -> BookRecommendationItem:
    prefix = "gb" if r.source == "google_books" else "ol"
    return BookRecommendationItem(
        id=f"{prefix}:{r.external_id}",
        google_books_id=r.google_books_id,
        open_library_key=r.open_library_key,
        isbn_10=r.isbn_10,
        isbn_13=r.isbn_13,
        title=r.title,
        subtitle=r.subtitle,
        authors=r.authors,
        overview=r.overview,
        publisher=r.publisher,
        published_date=r.published_date,
        published_year=r.published_year,
        page_count=r.page_count,
        language=r.language,
        genres=r.genres,
        cover_url=r.cover_url,
        average_rating=r.average_rating,
        source=r.source,
        existing_book_id=r.existing_book_id,
    )


async def fetch_google_books_fallback(
    book: BookCatalog,
    limit: int = 12,
) -> List[BookRecommendationItem]:
    authors = [str(a).strip() for a in (book.authors or []) if str(a).strip()]
    genres = [g.strip() for g in (book.genres or "").split(",") if g.strip()]

    candidates_author: List[BookSearchResult] = []
    candidates_genre: List[BookSearchResult] = []

    if authors:
        try:
            res = await ext_client.search_external_books(
                query=f'inauthor:"{authors[0]}"', page=1, page_size=10, lang="it"
            )
            candidates_author = res.results
        except Exception as exc:
            logger.warning("[BookRecs] Author fallback search failed: %s", exc)

    if genres:
        primary_genre = genres[0].split("/")[0].strip()
        if primary_genre:
            try:
                res = await ext_client.search_external_books(
                    query=f'subject:"{primary_genre}"', page=1, page_size=14, lang="it"
                )
                candidates_genre = res.results
            except Exception as exc:
                logger.warning("[BookRecs] Genre fallback search failed: %s", exc)

    if not candidates_author and not candidates_genre and book.title:
        try:
            res = await ext_client.search_external_books(
                query=book.title, page=1, page_size=12, lang="it"
            )
            candidates_genre = res.results
        except Exception as exc:
            logger.warning("[BookRecs] Title fallback search failed: %s", exc)

    def _filter_and_sort(raw_list: Sequence[BookSearchResult]) -> List[BookSearchResult]:
        valid = [
            r
            for r in raw_list
            if not is_same_book(
                book,
                title=r.title,
                google_books_id=r.google_books_id,
                isbn_13=r.isbn_13,
            )
        ]
        return sorted(
            valid,
            key=lambda r: (
                0 if r.cover_url else 1,
                0 if (r.language or "").lower().startswith("it") else 1,
                -(r.average_rating or 0.0),
            ),
        )

    sorted_author = _filter_and_sort(candidates_author)
    sorted_genre = _filter_and_sort(candidates_genre)

    merged: List[BookRecommendationItem] = []
    seen_titles: set[str] = set()

    def _add_from(pool: Sequence[BookSearchResult], max_take: int) -> None:
        taken = 0
        for r in pool:
            if len(merged) >= limit or taken >= max_take:
                break
            norm_t = norm_text(r.title)
            if not norm_t or norm_t in seen_titles:
                continue
            seen_titles.add(norm_t)
            merged.append(_search_result_to_rec(r))
            taken += 1

    _add_from(sorted_author, 4)
    _add_from(sorted_genre, limit - len(merged))
    if len(merged) < limit:
        _add_from(sorted_author, limit - len(merged))

    return merged
