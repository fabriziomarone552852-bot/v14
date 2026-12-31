"""
Fetcher esterni delle opere di un autore (Apple Books IT + Open Library) e parser date/claim Wikidata
(Blocco 7B-2 Parte 5). Zero sessioni DB aperte durante le chiamate HTTP; MAI contenuti Google salvati.
"""
from __future__ import annotations

import asyncio
import re
from typing import Any, Dict, List, Optional

from backend.domains.trackers import book_providers
from backend.domains.trackers.book_author_identity import are_author_names_compatible
from backend.domains.trackers.book_cover_utils import build_openlibrary_cover_url
from backend.domains.trackers.book_provider_runtime import (
    PROVIDER_HTTP_TIMEOUT,
    VITA_BOOK_USER_AGENT,
    acquire_book_http_client,
)
from backend.domains.trackers.book_text_utils import (
    normalize_author_canonical_key,
    parse_year,
)

OPEN_LIBRARY_AUTHOR_WORKS_URL = "https://openlibrary.org/authors/{olid}/works.json"

_MONTHS_IT = (
    "", "gennaio", "febbraio", "marzo", "aprile", "maggio", "giugno",
    "luglio", "agosto", "settembre", "ottobre", "novembre", "dicembre",
)


def format_wikidata_time_it(raw_time: Optional[str], precision: Optional[int] = None) -> Optional[str]:
    """Formatta una data Wikidata (inclusi anni antichi/a.C. come Omero) in italiano leggibile."""
    if not raw_time or not isinstance(raw_time, str):
        return None
    m = re.match(r"^([+-])(\d+)-(\d{2})-(\d{2})", raw_time.strip())
    if not m:
        return None
    sign, y_str, mo_str, d_str = m.groups()
    year = int(y_str)
    if year == 0:
        return None
    if sign == "-":
        return f"{year} a.C."
    month = int(mo_str)
    day = int(d_str)
    prec = precision if isinstance(precision, int) else 11
    if prec <= 7:
        century = (year - 1) // 100 + 1
        return f"Secolo {century}"
    if prec <= 9 or month == 0 or day == 0:
        return str(year)
    if prec == 10 or day == 0:
        return f"{_MONTHS_IT[month]} {year}" if 1 <= month <= 12 else str(year)
    if 1 <= month <= 12:
        return f"{day} {_MONTHS_IT[month]} {year}"
    return str(year)


def extract_claim_entity_ids(claims: Dict[str, Any], prop: str) -> List[str]:
    out: List[str] = []
    for st in claims.get(prop) or []:
        val = ((st.get("mainsnak") or {}).get("datavalue") or {}).get("value")
        if isinstance(val, dict) and val.get("id"):
            out.append(str(val["id"]))
    return out


def extract_claim_string(claims: Dict[str, Any], prop: str) -> Optional[str]:
    for st in claims.get(prop) or []:
        val = ((st.get("mainsnak") or {}).get("datavalue") or {}).get("value")
        if isinstance(val, str) and val.strip():
            return val.strip()
    return None


def extract_claim_time(claims: Dict[str, Any], prop: str) -> Optional[str]:
    for st in claims.get(prop) or []:
        val = ((st.get("mainsnak") or {}).get("datavalue") or {}).get("value")
        if isinstance(val, dict) and val.get("time"):
            formatted = format_wikidata_time_it(val.get("time"), val.get("precision"))
            if formatted:
                return formatted
    return None


async def fetch_external_author_works(
    *,
    author_name: str,
    ol_author_id: Optional[str] = None,
    use_persistent_db: bool = True,
    cache_db: Optional[Any] = None,
) -> List[Dict[str, Any]]:
    """Raccoglie le opere dell'autore da Apple Books IT e Open Library (MAI Google salvato)."""
    author_key = normalize_author_canonical_key(author_name, 160)
    if not author_key:
        return []
    out: List[Dict[str, Any]] = []

    async def _from_apple() -> List[Dict[str, Any]]:
        try:
            items = await book_providers.fetch_apple_books_results(
                query=author_name,
                isbn_13=None,
                page=1,
                page_size=25,
                use_persistent_db=use_persistent_db,
                cache_db=cache_db,
            )
            matched: List[Dict[str, Any]] = []
            for it in items:
                if any(
                    normalize_author_canonical_key(a, 160) == author_key or are_author_names_compatible(a, author_name)
                    for a in it.authors
                ):
                    matched.append(
                        {
                            "title": it.title,
                            "subtitle": it.subtitle,
                            "authors": list(it.authors),
                            "published_year": it.published_year,
                            "cover_url": it.cover_url,
                            "language": it.language or "it",
                            "format": it.format or "ebook",
                            "isbn_13": it.isbn_13,
                            "apple_track_id": it.apple_track_id,
                            "openlibrary_work_id": None,
                            "source": "apple_books",
                            "source_url": it.source_url,
                            "overview": it.overview,
                            "genres": it.genres,
                        }
                    )
            return matched
        except Exception:
            return []

    async def _from_openlibrary() -> List[Dict[str, Any]]:
        try:
            if ol_author_id:
                url = OPEN_LIBRARY_AUTHOR_WORKS_URL.format(olid=ol_author_id)
                async with acquire_book_http_client() as client:
                    resp = await client.get(
                        url,
                        params={"limit": 100},
                        headers={"User-Agent": VITA_BOOK_USER_AGENT},
                        timeout=PROVIDER_HTTP_TIMEOUT,
                    )
                if resp.status_code == 200:
                    entries = resp.json().get("entries") or []
                    mapped: List[Dict[str, Any]] = []
                    for entry in entries:
                        if not isinstance(entry, dict):
                            continue
                        t = str(entry.get("title") or "").strip()
                        if not t:
                            continue
                        covers = entry.get("covers") if isinstance(entry.get("covers"), list) else []
                        cid = next((int(c) for c in covers if isinstance(c, int) and c > 0), None)
                        wk_m = re.search(r"(OL\d+W)", str(entry.get("key") or ""))
                        wk = wk_m.group(1) if wk_m else None
                        mapped.append(
                            {
                                "title": t,
                                "subtitle": str(entry.get("subtitle") or "").strip() or None,
                                "authors": [author_name],
                                "published_year": parse_year(str(entry.get("first_publish_date") or "")),
                                "cover_url": build_openlibrary_cover_url(cover_id=cid) if cid else None,
                                "language": None,
                                "format": "paper",
                                "isbn_13": None,
                                "apple_track_id": None,
                                "openlibrary_work_id": wk,
                                "openlibrary_cover_id": cid,
                                "source": "open_library",
                                "source_url": f"https://openlibrary.org/works/{wk}" if wk else "https://openlibrary.org",
                                "overview": None,
                                "genres": None,
                            }
                        )
                    return mapped

            ol_items = await book_providers.fetch_open_library_results(
                query=author_name,
                isbn_13=None,
                page=1,
                page_size=25,
                use_persistent_db=use_persistent_db,
                cache_db=cache_db,
            )
            matched_ol: List[Dict[str, Any]] = []
            for it in ol_items:
                if any(
                    normalize_author_canonical_key(a, 160) == author_key or are_author_names_compatible(a, author_name)
                    for a in it.authors
                ):
                    matched_ol.append(
                        {
                            "title": it.title,
                            "subtitle": it.subtitle,
                            "authors": list(it.authors),
                            "published_year": it.published_year,
                            "cover_url": it.cover_url,
                            "language": it.language,
                            "format": it.format or "paper",
                            "isbn_13": it.isbn_13,
                            "apple_track_id": None,
                            "openlibrary_work_id": it.openlibrary_work_id,
                            "openlibrary_cover_id": it.openlibrary_cover_id,
                            "source": "open_library",
                            "source_url": it.source_url,
                            "overview": None,
                            "genres": it.genres,
                        }
                    )
            return matched_ol
        except Exception:
            return []

    apple_list, ol_list = await asyncio.gather(_from_apple(), _from_openlibrary())
    out.extend(apple_list)
    out.extend(ol_list)
    return out
