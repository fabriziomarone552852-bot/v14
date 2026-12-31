"""
Mapper puri per le risposte dei 3 provider esterni di ricerca libri:
- Google Books volume -> BookSearchResult (ZERO trama/copertina/voto persistibili; solo URL runtime)
- Apple Books IT ebook -> BookSearchResult (`apple_track_id`, `trackViewUrl`, copertina HD, trama IT)
- Open Library doc -> BookSearchResult (solo Cover ID o OLID + `?default=false`, MAI `/b/isbn/`)
"""
from __future__ import annotations

import html
import re
from typing import Any, Dict, List, Optional, Tuple

from backend.domains.trackers.book_author_identity import canonicalize_authors_list
from backend.domains.trackers.book_cover_utils import (
    build_google_runtime_cover_url,
    build_openlibrary_cover_url,
    is_known_placeholder_cover_url,
    upgrade_apple_artwork_url,
)
from backend.domains.trackers.book_genre_taxonomy import (
    extract_open_library_genres,
    normalize_genres_string,
)
from backend.domains.trackers.book_schemas import BookSearchResult
from backend.domains.trackers.book_text_utils import (
    normalize_isbn_pair,
    parse_isbn_query,
    parse_iso_date,
    parse_year,
    validate_isbn10,
    validate_isbn13,
    visual_group_key,
)

_HTML_TAG_RE = re.compile(r"<[^>]+>")
_HTML_BR_RE = re.compile(r"<br\s*/?>|</p>", re.IGNORECASE)
_APPLE_IGNORED_GENRES = {"libri", "books", "ebook", "ebooks"}
_OL_WORK_KEY_RE = re.compile(r"(OL\d+W)")
_OL_EDITION_KEY_RE = re.compile(r"(OL\d+M)")


def is_isbn_query(query: str) -> Optional[str]:
    """Compatibilità helper: restituisce l'ISBN-13 normalizzato se la query è un ISBN valido."""
    parsed = parse_isbn_query(query)
    return parsed.isbn_13 if parsed.valid else None


def strip_html(raw: Optional[str]) -> Optional[str]:
    if not raw or not isinstance(raw, str):
        return None
    text = _HTML_BR_RE.sub("\n", raw)
    text = _HTML_TAG_RE.sub("", text)
    text = html.unescape(text)
    text = re.sub(r"\n{3,}", "\n\n", text).strip()
    return text or None


def _extract_google_isbns(identifiers: Any) -> Tuple[Optional[str], Optional[str]]:
    if not isinstance(identifiers, list):
        return None, None
    raw_10: Optional[str] = None
    raw_13: Optional[str] = None
    for ident in identifiers:
        if not isinstance(ident, dict):
            continue
        id_type = str(ident.get("type") or "").upper()
        val = str(ident.get("identifier") or "")
        if id_type == "ISBN_13" and raw_13 is None:
            raw_13 = validate_isbn13(val)
        elif id_type == "ISBN_10" and raw_10 is None:
            raw_10 = validate_isbn10(val)
    return normalize_isbn_pair(raw_13, raw_10)


def _extract_isbn13_from_apple_artwork(raw_art: Optional[str]) -> Optional[str]:
    """Le URL artwork Apple Books a volte incorporano l'ISBN-13 nel nome file: validiamo la cifra finale."""
    if not isinstance(raw_art, str):
        return None
    match = re.search(r"(97[89]\d{10})(?:[._/-]|$)", raw_art)
    return validate_isbn13(match.group(1)) if match else None


def map_google_volume(item: Any) -> Optional[BookSearchResult]:
    """
    Mappa un volume Google Books rispettando i ToS §5e:
    - NON popola `overview`, `cover_url` persistibile né `average_rating`.
    - Deriva `runtime_cover_url` dal solo `google_books_id` per visualizzazione live sul dispositivo.
    """
    if not isinstance(item, dict):
        return None
    vol = item.get("volumeInfo")
    if not isinstance(vol, dict):
        return None
    title = str(vol.get("title") or "").strip()
    gb_id = str(item.get("id") or "").strip()
    if not title or not gb_id:
        return None

    isbn_10, isbn_13 = _extract_google_isbns(vol.get("industryIdentifiers"))
    categories = vol.get("categories") if isinstance(vol.get("categories"), list) else []
    raw_genres_g = ", ".join(str(c).strip() for c in categories if str(c).strip()) or None
    genres = normalize_genres_string(raw_genres_g) if raw_genres_g else None
    published_date = vol.get("publishedDate")
    raw_authors = vol.get("authors") if isinstance(vol.get("authors"), list) else []
    authors = canonicalize_authors_list(str(a).strip() for a in raw_authors if str(a).strip())

    # Usa la copertina Google SOLO se la fonte dichiara effettivamente `imageLinks` validi (o `hasCover` booleano)
    image_links = vol.get("imageLinks")
    has_google_cover = bool(vol.get("hasCover") is True) or (
        isinstance(image_links, dict)
        and any(
            isinstance(v, str)
            and v.strip().startswith(("http://", "https://"))
            and not is_known_placeholder_cover_url(v)
            for v in image_links.values()
        )
    )
    runtime_cover = build_google_runtime_cover_url(gb_id) if has_google_cover else None

    sale_info = item.get("saleInfo") if isinstance(item.get("saleInfo"), dict) else {}
    fmt = "ebook" if sale_info.get("isEbook") is True else "paper"
    raw_page_count = vol.get("pageCount")
    page_count = int(raw_page_count) if isinstance(raw_page_count, int) and raw_page_count > 0 else None
    source_url = (
        str(vol.get("canonicalVolumeLink") or vol.get("infoLink") or "").strip()[:500]
        or f"https://books.google.com/books?id={gb_id}"
    )

    return BookSearchResult(
        external_id=gb_id,
        google_books_id=gb_id,
        isbn_10=isbn_10,
        isbn_13=isbn_13,
        source="google_books",
        source_url=source_url,
        format=fmt,
        title=title,
        subtitle=str(vol.get("subtitle") or "").strip() or None,
        authors=authors,
        overview=None,
        overview_source=None,
        publisher=str(vol.get("publisher") or "").strip() or None,
        published_date=str(published_date)[:32] if published_date else None,
        published_year=parse_year(published_date),
        page_count=page_count,
        language=str(vol.get("language") or "").strip()[:16] or None,
        genres=genres[:255] if genres else None,
        cover_url=None,
        cover_source="google_books_runtime" if has_google_cover else "google_books_no_cover",
        runtime_cover_url=runtime_cover,
        average_rating=None,
        source_ratings_count=(
            int(vol["ratingsCount"])
            if isinstance(vol.get("ratingsCount"), int) and vol["ratingsCount"] > 0
            else None
        ),
        visual_group_key=visual_group_key(title, authors),
    )


def map_apple_ebook(item: Any) -> Optional[BookSearchResult]:
    if not isinstance(item, dict):
        return None
    title = str(item.get("trackName") or "").strip()
    track_id = item.get("trackId")
    if not title or track_id is None:
        return None

    track_id_str = str(track_id).strip()
    artist = str(item.get("artistName") or "").strip()
    raw_apple_authors = [part.strip() for part in re.split(r"\s*&\s*|\s*,\s*", artist) if part.strip()] if artist else []
    authors = canonicalize_authors_list(raw_apple_authors)
    raw_genres_list = item.get("genres") if isinstance(item.get("genres"), list) else []
    raw_genres = [
        str(g).strip()
        for g in raw_genres_list
        if str(g).strip() and str(g).strip().lower() not in _APPLE_IGNORED_GENRES
    ]
    raw_genres_a = ", ".join(raw_genres[:6])[:255] if raw_genres else None
    genres = normalize_genres_string(raw_genres_a) if raw_genres_a else None
    rel_raw = item.get("releaseDate")
    rel_dt = parse_iso_date(rel_raw)
    published_date = rel_dt.isoformat() if rel_dt else (str(rel_raw)[:10] if rel_raw else None)
    raw_art = item.get("artworkUrl100") or item.get("artworkUrl60")
    hd_cover = upgrade_apple_artwork_url(raw_art)
    isbn_13 = _extract_isbn13_from_apple_artwork(raw_art)
    overview = strip_html(item.get("description"))
    source_url = str(item.get("trackViewUrl") or "").strip()[:500] or None

    raw_rating = item.get("averageUserRating")
    avg_rating = float(raw_rating) if isinstance(raw_rating, (int, float)) else None

    return BookSearchResult(
        external_id=f"apple:{track_id_str}",
        apple_track_id=track_id_str,
        isbn_13=isbn_13,
        source="apple_books",
        source_url=source_url,
        format="ebook",
        title=title,
        authors=authors,
        overview=overview,
        overview_source="apple_books" if overview else None,
        published_date=published_date,
        italy_release_date=rel_dt,
        published_year=rel_dt.year if rel_dt else parse_year(published_date),
        language="it",
        genres=genres,
        cover_url=hd_cover,
        cover_source="apple_books" if hd_cover else None,
        runtime_cover_url=hd_cover,
        average_rating=avg_rating,
        source_ratings_count=(
            int(item["userRatingCount"])
            if isinstance(item.get("userRatingCount"), int) and item["userRatingCount"] > 0
            else None
        ),
        visual_group_key=visual_group_key(title, authors),
    )


def map_open_library_doc(doc: Any) -> Optional[BookSearchResult]:
    if not isinstance(doc, dict):
        return None
    title = str(doc.get("title") or "").strip()
    raw_key = str(doc.get("key") or "").strip()
    if not title or not raw_key:
        return None

    work_match = _OL_WORK_KEY_RE.search(raw_key)
    ol_work_id = work_match.group(1) if work_match else None

    raw_ed_key = str(doc.get("cover_edition_key") or "").strip()
    if not raw_ed_key and isinstance(doc.get("edition_key"), list) and doc["edition_key"]:
        raw_ed_key = str(doc["edition_key"][0] or "").strip()
    ed_match = _OL_EDITION_KEY_RE.search(raw_ed_key)
    ol_edition_key = ed_match.group(1) if ed_match else None

    raw_isbns = doc.get("isbn") if isinstance(doc.get("isbn"), list) else []
    valid_13 = next((v for x in raw_isbns if (v := validate_isbn13(str(x))) is not None), None)
    valid_10 = next((v for x in raw_isbns if (v := validate_isbn10(str(x))) is not None), None)
    isbn_10, isbn_13 = normalize_isbn_pair(valid_13, valid_10)

    raw_cover_i = doc.get("cover_i")
    cover_id = int(raw_cover_i) if isinstance(raw_cover_i, int) and raw_cover_i > 0 else None
    cover_url = build_openlibrary_cover_url(cover_id=cover_id, edition_key=ol_edition_key)

    raw_authors = doc.get("author_name") if isinstance(doc.get("author_name"), list) else []
    authors = canonicalize_authors_list(str(a).strip() for a in raw_authors if str(a).strip())
    raw_subjects = doc.get("subject") if isinstance(doc.get("subject"), list) else []
    cleaned_ol_genres = extract_open_library_genres([str(s) for s in raw_subjects if s])
    raw_pubs = doc.get("publisher") if isinstance(doc.get("publisher"), list) else []
    publishers = [str(p).strip() for p in raw_pubs if str(p).strip()]
    first_year = doc.get("first_publish_year")
    pages = doc.get("number_of_pages_median")
    langs = doc.get("language") if isinstance(doc.get("language"), list) else []

    source_url = (
        f"https://openlibrary.org/works/{ol_work_id}"
        if ol_work_id
        else (f"https://openlibrary.org/books/{ol_edition_key}" if ol_edition_key else "https://openlibrary.org")
    )
    raw_rating = doc.get("ratings_average")
    avg_rating = float(raw_rating) if isinstance(raw_rating, (int, float)) else None

    return BookSearchResult(
        external_id=raw_key,
        open_library_key=raw_key,
        openlibrary_work_id=ol_work_id,
        openlibrary_edition_key=ol_edition_key,
        openlibrary_cover_id=cover_id,
        isbn_10=isbn_10,
        isbn_13=isbn_13,
        source="open_library",
        source_url=source_url,
        format="paper",
        title=title,
        subtitle=str(doc.get("subtitle") or "").strip() or None,
        authors=authors,
        overview=None,
        overview_source=None,
        publisher=publishers[0][:255] if publishers else None,
        published_date=str(first_year) if isinstance(first_year, int) else None,
        published_year=int(first_year) if isinstance(first_year, int) else None,
        page_count=int(pages) if isinstance(pages, int) and pages > 0 else None,
        language=str(langs[0])[:16] if langs else None,
        genres=cleaned_ol_genres,
        cover_url=cover_url,
        cover_source="open_library" if cover_url else None,
        runtime_cover_url=cover_url,
        average_rating=avg_rating,
        source_ratings_count=(
            int(doc["ratings_count"])
            if isinstance(doc.get("ratings_count"), int) and doc["ratings_count"] > 0
            else None
        ),
        visual_group_key=visual_group_key(title, authors),
    )
