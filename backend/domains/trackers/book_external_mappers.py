"""
Pure response mappers for external book providers:
- Google Books volume -> BookSearchResult
- Apple Books IT ebook -> BookSearchResult
- Open Library search doc -> BookSearchResult
"""
from __future__ import annotations

import html
import re
from typing import Any, Dict, List, Optional, Tuple

from backend.domains.trackers.book_enrichment_client import (
    clean_google_books_cover_url,
    parse_iso_date,
    parse_year,
    upgrade_apple_artwork_url,
)
from backend.domains.trackers.book_schemas import BookSearchResult

OPEN_LIBRARY_COVER_ID = "https://covers.openlibrary.org/b/id/{cover_id}-L.jpg"
_ISBN_RE = re.compile(r"^[0-9Xx\- ]{10,17}$")
_HTML_TAG_RE = re.compile(r"<[^>]+>")
_HTML_BR_RE = re.compile(r"<br\s*/?>|</p>", re.IGNORECASE)
_APPLE_IGNORED_GENRES = {"libri", "books", "ebook", "ebooks"}


def clean_isbn(raw: str) -> str:
    return re.sub(r"[^0-9Xx]", "", raw).upper()


def is_isbn_query(query: str) -> Optional[str]:
    stripped = query.strip()
    if not _ISBN_RE.match(stripped):
        return None
    cleaned = clean_isbn(stripped)
    return cleaned if len(cleaned) in (10, 13) else None


def strip_html(raw: Optional[str]) -> Optional[str]:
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
        val = clean_isbn(str(ident.get("identifier") or ""))
        if id_type == "ISBN_13" and len(val) == 13:
            isbn_13 = val
        elif id_type == "ISBN_10" and len(val) == 10:
            isbn_10 = val
    return isbn_10, isbn_13


def _extract_isbn13_from_apple_artwork(raw_art: Optional[str]) -> Optional[str]:
    """Apple Books artwork URLs frequently embed the book's ISBN-13 in the filename."""
    if not isinstance(raw_art, str):
        return None
    match = re.search(r"(97[89]\d{10})(?:[._/-]|$)", raw_art)
    return match.group(1) if match else None


def map_google_volume(item: Dict[str, Any]) -> Optional[BookSearchResult]:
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
        overview=strip_html(vol.get("description")),
        publisher=(vol.get("publisher") or "").strip() or None,
        published_date=str(published_date)[:20] if published_date else None,
        published_year=parse_year(published_date),
        page_count=int(vol["pageCount"]) if isinstance(vol.get("pageCount"), int) and vol["pageCount"] > 0 else None,
        language=(vol.get("language") or "").strip()[:16] or None,
        genres=genres[:255] if genres else None,
        cover_url=clean_google_books_cover_url(raw_cover),
        average_rating=float(vol["averageRating"]) if vol.get("averageRating") is not None else None,
    )


def map_apple_ebook(item: Dict[str, Any]) -> Optional[BookSearchResult]:
    title = str(item.get("trackName") or "").strip()
    track_id = item.get("trackId")
    if not title or not track_id:
        return None

    artist = str(item.get("artistName") or "").strip()
    authors = [artist] if artist else []
    raw_genres = [
        str(g).strip()
        for g in (item.get("genres") or [])
        if str(g).strip() and str(g).strip().lower() not in _APPLE_IGNORED_GENRES
    ]
    genres = ", ".join(raw_genres[:4])[:255] if raw_genres else None
    rel_raw = item.get("releaseDate")
    rel_dt = parse_iso_date(rel_raw)
    published_date = rel_dt.isoformat() if rel_dt else (str(rel_raw)[:10] if rel_raw else None)
    raw_art = item.get("artworkUrl100") or item.get("artworkUrl60")
    isbn_13 = _extract_isbn13_from_apple_artwork(raw_art)

    return BookSearchResult(
        external_id=f"apple:{track_id}",
        isbn_13=isbn_13,
        source="apple_books",
        title=title,
        authors=authors,
        overview=strip_html(item.get("description")),
        published_date=published_date,
        italy_release_date=rel_dt,
        published_year=rel_dt.year if rel_dt else parse_year(published_date),
        language="it",
        genres=genres,
        cover_url=upgrade_apple_artwork_url(raw_art),
        average_rating=float(item["averageUserRating"]) if item.get("averageUserRating") is not None else None,
    )


def map_open_library_doc(doc: Dict[str, Any]) -> Optional[BookSearchResult]:
    title = (doc.get("title") or "").strip()
    key = (doc.get("key") or "").strip()
    if not title or not key:
        return None

    isbns = [str(x) for x in (doc.get("isbn") or [])]
    isbn_13 = next((clean_isbn(x) for x in isbns if len(clean_isbn(x)) == 13), None)
    isbn_10 = next((clean_isbn(x) for x in isbns if len(clean_isbn(x)) == 10), None)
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
