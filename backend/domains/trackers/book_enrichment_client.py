"""
Single-save Book Enrichment Client:
Called ONCE when a book is saved to the local catalog:
1. Open Library HD Cover check via ISBN (`?default=false` HEAD request)
2. Open Library bibliographic metadata fallback (publisher, isbn_13, isbn_10, page_count) when missing
3. Apple Books iTunes Search API (`country=it`) for `italy_release_date` and HD cover fallback
4. Cleaned Google Books / existing cover URL fallback
Stores only text URLs (never binary blobs).
"""
from __future__ import annotations

import re
from dataclasses import dataclass
from datetime import date, datetime
from typing import Any, Dict, List, Optional, Tuple

import httpx

OPEN_LIBRARY_COVER_ISBN = "https://covers.openlibrary.org/b/isbn/{isbn}-L.jpg?default=false"
OPEN_LIBRARY_ISBN_JSON = "https://openlibrary.org/isbn/{isbn}.json"
OPEN_LIBRARY_SEARCH = "https://openlibrary.org/search.json"
APPLE_ITUNES_SEARCH = "https://itunes.apple.com/search"
APPLE_ITUNES_LOOKUP = "https://itunes.apple.com/lookup"
USER_AGENT_HEADERS = {"User-Agent": "VitaApp/1.0 (personal-book-tracker)"}


@dataclass
class BookEnrichmentResult:
    cover_url: Optional[str]
    italy_release_date: Optional[date]
    publisher: Optional[str] = None
    isbn_13: Optional[str] = None
    isbn_10: Optional[str] = None
    page_count: Optional[int] = None


def parse_year(date_str: Optional[str]) -> Optional[int]:
    if not date_str:
        return None
    match = re.search(r"(\d{4})", str(date_str))
    if not match:
        return None
    year = int(match.group(1))
    return year if 1000 <= year <= 2100 else None


def parse_iso_date(raw: Optional[str]) -> Optional[date]:
    if not raw:
        return None
    text = str(raw).strip()
    try:
        if "T" in text:
            return datetime.fromisoformat(text.replace("Z", "+00:00")).date()
        if len(text) == 10 and text[4] == "-" and text[7] == "-":
            return date.fromisoformat(text)
    except ValueError:
        return None
    return None


def clean_google_books_cover_url(url: Optional[str]) -> Optional[str]:
    """Upgrades Google Books cover thumbnail to HTTPS and removes curled page edge."""
    if not url:
        return None
    cleaned = url.strip().replace("http://", "https://")
    cleaned = cleaned.replace("&edge=curl", "").replace("edge=curl&", "")
    if "zoom=5" in cleaned:
        cleaned = cleaned.replace("zoom=5", "zoom=1")
    return cleaned


def upgrade_apple_artwork_url(raw_art: Optional[str]) -> Optional[str]:
    if not isinstance(raw_art, str) or not raw_art.startswith("http"):
        return None
    return re.sub(r"\d+x\d+bb", "600x600bb", raw_art.replace("http://", "https://"))


def _clean_isbn(raw: str) -> str:
    return re.sub(r"[^0-9Xx]", "", raw).upper()


async def _check_open_library_hd_cover(
    client: httpx.AsyncClient,
    isbn_13: Optional[str],
    isbn_10: Optional[str],
) -> Optional[str]:
    for isbn in (isbn_13, isbn_10):
        if not isbn:
            continue
        url = OPEN_LIBRARY_COVER_ISBN.format(isbn=isbn)
        try:
            resp = await client.head(url, follow_redirects=True)
            if resp.status_code == 200:
                content_type = resp.headers.get("content-type", "")
                if "image" in content_type.lower():
                    return url
        except Exception:
            continue
    return None


async def _fetch_open_library_bibliographic_metadata(
    client: httpx.AsyncClient,
    title: str,
    authors: List[str],
    isbn_13: Optional[str],
    isbn_10: Optional[str],
) -> Tuple[Optional[str], Optional[str], Optional[str], Optional[int]]:
    """
    Lightweight Open Library lookup (called ONLY on save when publisher/ISBN/pages are missing):
    1. Exact edition lookup via `/isbn/{isbn}.json` (returns exact Italian publisher & pages!)
    2. Fallback search via `search.json` by title + author.
    """
    found_pub: Optional[str] = None
    found_isbn13: Optional[str] = None
    found_isbn10: Optional[str] = None
    found_pages: Optional[int] = None

    # 1. Exact edition lookup by ISBN (accurate Italian publisher & exact page count)
    for isbn in (isbn_13, isbn_10):
        if not isbn:
            continue
        try:
            resp = await client.get(
                OPEN_LIBRARY_ISBN_JSON.format(isbn=isbn),
                follow_redirects=True,
            )
            if resp.status_code == 200:
                ed = resp.json()
                pubs = [str(p).strip() for p in (ed.get("publishers") or []) if str(p).strip()]
                if pubs:
                    found_pub = pubs[0][:255]
                ed_i13 = [_clean_isbn(str(x)) for x in (ed.get("isbn_13") or [])]
                ed_i10 = [_clean_isbn(str(x)) for x in (ed.get("isbn_10") or [])]
                found_isbn13 = next((x for x in ed_i13 if len(x) == 13), found_isbn13)
                found_isbn10 = next((x for x in ed_i10 if len(x) == 10), found_isbn10)
                ed_pages = ed.get("number_of_pages")
                if isinstance(ed_pages, int) and ed_pages > 0:
                    found_pages = ed_pages
                if found_pub and found_pages:
                    return found_pub, found_isbn13, found_isbn10, found_pages
                break
        except Exception:
            continue

    # 2. Fallback via Open Library search.json for any still-missing fields
    fields = "isbn,publisher,number_of_pages_median"
    queries: List[Dict[str, Any]] = []
    if isbn_13 and not found_pub:
        queries.append({"isbn": isbn_13, "fields": fields, "limit": 2})
    if title:
        q_params: Dict[str, Any] = {"title": title.strip(), "fields": fields, "limit": 3}
        if authors:
            q_params["author"] = authors[0].strip()
        queries.append(q_params)

    for params in queries:
        try:
            resp = await client.get(OPEN_LIBRARY_SEARCH, params=params)
            if resp.status_code != 200:
                continue
            docs = resp.json().get("docs") or []
            if not docs:
                continue
            doc = docs[0]
            publishers = [str(p).strip() for p in (doc.get("publisher") or []) if str(p).strip()]
            raw_isbns = [_clean_isbn(str(x)) for x in (doc.get("isbn") or [])]
            if not found_pub and publishers:
                found_pub = publishers[0][:255]
            if not found_isbn13:
                found_isbn13 = next((x for x in raw_isbns if len(x) == 13), None)
            if not found_isbn10:
                found_isbn10 = next((x for x in raw_isbns if len(x) == 10), None)
            if not found_pages:
                pages = doc.get("number_of_pages_median")
                if isinstance(pages, int) and pages > 0:
                    found_pages = pages
            if found_pub or found_isbn13 or found_isbn10 or found_pages:
                return found_pub, found_isbn13, found_isbn10, found_pages
        except Exception:
            continue
    return found_pub, found_isbn13, found_isbn10, found_pages


async def _fetch_apple_books_it_metadata(
    client: httpx.AsyncClient,
    title: str,
    authors: List[str],
    isbn_13: Optional[str],
    isbn_10: Optional[str],
) -> Tuple[Optional[date], Optional[str]]:
    candidates: List[Dict[str, Any]] = []

    for isbn in (isbn_13, isbn_10):
        if not isbn:
            continue
        try:
            resp = await client.get(APPLE_ITUNES_LOOKUP, params={"isbn": isbn, "country": "it"})
            if resp.status_code == 200:
                results = resp.json().get("results") or []
                if results:
                    candidates = results
                    break
        except Exception:
            continue

    if not candidates and title:
        term = f"{title} {authors[0]}".strip() if authors else title.strip()
        try:
            resp = await client.get(
                APPLE_ITUNES_SEARCH,
                params={"term": term, "country": "it", "media": "ebook", "entity": "ebook", "limit": 5},
            )
            if resp.status_code == 200:
                candidates = resp.json().get("results") or []
        except Exception:
            pass

    if not candidates:
        return None, None

    norm_target = re.sub(r"[^a-z0-9]", "", title.lower())
    chosen = candidates[0]
    for item in candidates:
        track_name = str(item.get("trackName") or "")
        norm_cand = re.sub(r"[^a-z0-9]", "", track_name.lower())
        if norm_target and (norm_target in norm_cand or norm_cand in norm_target):
            chosen = item
            break

    release_dt = parse_iso_date(chosen.get("releaseDate"))
    apple_hd_cover = upgrade_apple_artwork_url(
        chosen.get("artworkUrl100") or chosen.get("artworkUrl60")
    )
    return release_dt, apple_hd_cover


async def enrich_book_on_save(
    *,
    title: str,
    authors: List[str],
    isbn_13: Optional[str],
    isbn_10: Optional[str],
    google_cover_url: Optional[str],
    published_date: Optional[str],
    publisher: Optional[str] = None,
    page_count: Optional[int] = None,
) -> BookEnrichmentResult:
    """
    Runs ONCE when a book is saved to the catalog:
    - Fills missing publisher / ISBN / page_count via lightweight Open Library lookup
    - Cover cascade: Open Library HD (via ISBN) -> Apple Books IT HD -> existing/Google Books cleaned URL
    - Italian release date: Apple Books IT `releaseDate` -> fallback full ISO `published_date`
    """
    best_cover: Optional[str] = None
    italy_release_date: Optional[date] = parse_iso_date(published_date)
    final_publisher = publisher
    final_isbn_13 = isbn_13
    final_isbn_10 = isbn_10
    final_pages = page_count

    already_apple_hd = bool(google_cover_url and "mzstatic.com" in google_cover_url)

    async with httpx.AsyncClient(timeout=6.0, headers=USER_AGENT_HEADERS) as client:
        if not final_publisher or not final_isbn_13 or not final_pages:
            ol_pub, ol_isbn13, ol_isbn10, ol_pages = await _fetch_open_library_bibliographic_metadata(
                client=client,
                title=title,
                authors=authors,
                isbn_13=final_isbn_13,
                isbn_10=final_isbn_10,
            )
            if not final_publisher and ol_pub:
                final_publisher = ol_pub
            if not final_isbn_13 and ol_isbn13:
                final_isbn_13 = ol_isbn13
            if not final_isbn_10 and ol_isbn10:
                final_isbn_10 = ol_isbn10
            if not final_pages and ol_pages:
                final_pages = ol_pages

        ol_cover = await _check_open_library_hd_cover(client, final_isbn_13, final_isbn_10)
        if ol_cover:
            best_cover = ol_cover

        if not (already_apple_hd and italy_release_date is not None):
            apple_date, apple_cover = await _fetch_apple_books_it_metadata(
                client=client,
                title=title,
                authors=authors,
                isbn_13=final_isbn_13,
                isbn_10=final_isbn_10,
            )
            if apple_date is not None:
                italy_release_date = apple_date
            if not best_cover and apple_cover:
                best_cover = apple_cover

    if not best_cover:
        best_cover = clean_google_books_cover_url(google_cover_url)

    return BookEnrichmentResult(
        cover_url=best_cover,
        italy_release_date=italy_release_date,
        publisher=final_publisher,
        isbn_13=final_isbn_13,
        isbn_10=final_isbn_10,
        page_count=final_pages,
    )
