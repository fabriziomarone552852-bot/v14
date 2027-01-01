"""
Fetcher esterni isolati per l'incrocio fonti Libri (Blocco 7B-2 Parte 3):
- Open Library Edition JSON (`/isbn/{isbn}.json`)
- Wikidata SPARQL leggero (con `WIKIMEDIA_CONTACT`, solo anno prima pubblicazione e titolo originale)
- Ricerca 3 fonti (`book_providers.search_three_providers`) in parallelo senza sessioni DB aperte.
"""
from __future__ import annotations

import asyncio
import re
from typing import Any, Dict, List, Optional

from sqlalchemy.orm import Session

from backend.domains.trackers import book_providers
from backend.domains.trackers.book_enrichment_rules import EnrichmentCandidate, WorkSnapshot
from backend.domains.trackers.book_enrichment_types import clean_title_for_external_lookup
from backend.domains.trackers.book_provider_runtime import (
    PROVIDER_HTTP_TIMEOUT,
    VITA_BOOK_USER_AGENT,
    acquire_book_http_client,
    get_wikimedia_user_agent,
)
from backend.domains.trackers.book_schemas import BookSearchResult
from backend.domains.trackers.book_text_utils import parse_year

_OL_WORK_KEY_RE = re.compile(r"(OL\d+W)")
_OL_EDITION_KEY_RE = re.compile(r"(OL\d+M)")


def search_result_to_candidate(item: BookSearchResult) -> EnrichmentCandidate:
    return EnrichmentCandidate(
        source=item.source,
        source_url=item.source_url,
        title=item.title,
        # Solo Wikidata P1476 fornisce con certezza il titolo originale dell'Opera (mai un titolo localizzato di edizione)
        original_title=None,
        authors=tuple(item.authors or ()),
        overview=None if item.source == "google_books" else item.overview,
        genres=item.genres,
        first_published_year=item.published_year if item.source == "open_library" else None,
        published_year=item.published_year,
        publisher=item.publisher,
        page_count=item.page_count,
        language=item.language,
        format=item.format,
        isbn_10=item.isbn_10,
        isbn_13=item.isbn_13,
        apple_track_id=item.apple_track_id,
        google_books_id=item.google_books_id,
        openlibrary_work_id=item.openlibrary_work_id,
        openlibrary_edition_key=item.openlibrary_edition_key,
        openlibrary_cover_id=item.openlibrary_cover_id,
        cover_url=None if item.source == "google_books" else item.cover_url,
    )


async def fetch_ol_edition_by_isbn(isbn_13: str) -> Optional[EnrichmentCandidate]:
    url = f"https://openlibrary.org/isbn/{isbn_13}.json"
    data: Optional[Dict[str, Any]] = None
    try:
        async with acquire_book_http_client() as client:
            resp = await client.get(url, headers={"User-Agent": VITA_BOOK_USER_AGENT}, timeout=PROVIDER_HTTP_TIMEOUT)
            if resp.status_code == 200:
                parsed = resp.json()
                if isinstance(parsed, dict):
                    data = parsed
            # Fallback Open Library Books API (stesso ISBN esatto) se `/isbn/{isbn}.json` manca o non ha pagine
            if data is None or not isinstance(data.get("number_of_pages"), int):
                bib_resp = await client.get(
                    "https://openlibrary.org/api/books",
                    params={"bibkeys": f"ISBN:{isbn_13}", "format": "json", "jscmd": "data"},
                    headers={"User-Agent": VITA_BOOK_USER_AGENT},
                    timeout=PROVIDER_HTTP_TIMEOUT,
                )
                if bib_resp.status_code == 200:
                    bib_json = bib_resp.json()
                    bib_entry = bib_json.get(f"ISBN:{isbn_13}") if isinstance(bib_json, dict) else None
                    if isinstance(bib_entry, dict):
                        if data is None:
                            data = {
                                "title": bib_entry.get("title"),
                                "number_of_pages": bib_entry.get("number_of_pages"),
                                "publish_date": bib_entry.get("publish_date"),
                                "publishers": [
                                    p.get("name")
                                    for p in (bib_entry.get("publishers") or [])
                                    if isinstance(p, dict) and p.get("name")
                                ],
                                "key": bib_entry.get("key"),
                            }
                        elif isinstance(bib_entry.get("number_of_pages"), int) and bib_entry["number_of_pages"] > 0:
                            data["number_of_pages"] = bib_entry["number_of_pages"]
        if data is None:
            return None
    except Exception:
        return None

    pubs = data.get("publishers")
    publisher = str(pubs[0]).strip() if isinstance(pubs, list) and pubs else None
    raw_pages = data.get("number_of_pages")
    pages = int(raw_pages) if isinstance(raw_pages, int) and raw_pages > 0 else None
    pub_year = parse_year(str(data.get("publish_date") or ""))
    key_m = _OL_EDITION_KEY_RE.search(str(data.get("key") or ""))
    ed_key = key_m.group(1) if key_m else None
    works = data.get("works") if isinstance(data.get("works"), list) else []
    w_key = None
    if works and isinstance(works[0], dict):
        wm = _OL_WORK_KEY_RE.search(str(works[0].get("key") or ""))
        w_key = wm.group(1) if wm else None
    covers = data.get("covers") if isinstance(data.get("covers"), list) else []
    cover_id = int(covers[0]) if covers and isinstance(covers[0], int) and covers[0] > 0 else None
    return EnrichmentCandidate(
        source="open_library",
        source_url=f"https://openlibrary.org/books/{ed_key}" if ed_key else f"https://openlibrary.org/isbn/{isbn_13}",
        title=str(data.get("title") or "").strip() or None,
        publisher=publisher,
        published_year=pub_year,
        page_count=pages,
        isbn_13=isbn_13,
        openlibrary_work_id=w_key,
        openlibrary_edition_key=ed_key,
        openlibrary_cover_id=cover_id,
    )


async def fetch_wikidata_work_basics(
    *,
    title: str,
    author: Optional[str],
    isbn_13: Optional[str],
) -> Optional[EnrichmentCandidate]:
    ua = get_wikimedia_user_agent()
    if not ua:
        return None
    q_label = title.replace('"', '\\"').strip()
    if not q_label:
        return None
    # Rimuove eventuali suffissi descrittivi di edizione (". Illustrato dall'autore", "(Enhanced Edition)") per il match @it
    clean_label = re.sub(
        r"(?:\s*\((?:illustrato|enhanced edition|edizione\s+[^)]+|ediz\.[^)]*)\)|\.\s*(?:illustrato|illustrazioni|ediz\.|edizione)[^.]*)$",
        "",
        q_label,
        flags=re.IGNORECASE,
    ).strip() or q_label

    queries_to_try: List[str] = []
    if isbn_13:
        dashed = f"{isbn_13[:3]}-{isbn_13[3:5]}-{isbn_13[5:9]}-{isbn_13[9:12]}-{isbn_13[12:]}"
        queries_to_try.append(
            "SELECT ?work ?origTitle ?pubDate WHERE { "
            f"{{ ?ed wdt:P212 '{isbn_13}' }} UNION {{ ?ed wdt:P212 '{dashed}' }} . "
            "OPTIONAL { ?ed wdt:P629 ?w } BIND(COALESCE(?w, ?ed) AS ?work) "
            "OPTIONAL { ?work wdt:P1476 ?origTitle } "
            "OPTIONAL { ?work wdt:P577 ?pubDate } "
            "} LIMIT 1"
        )
    queries_to_try.append(
        "SELECT ?work ?origTitle ?pubDate ?authorLabel WHERE { "
        f'?work rdfs:label "{clean_label}"@it . '
        "?work wdt:P50 ?author . "
        "OPTIONAL { ?work wdt:P1476 ?origTitle } "
        "OPTIONAL { ?work wdt:P577 ?pubDate } "
        'SERVICE wikibase:label { bd:serviceParam wikibase:language "it,en". } '
        "} LIMIT 3"
    )
    bindings: List[Dict[str, Any]] = []
    try:
        async with acquire_book_http_client() as client:
            for sparql in queries_to_try:
                resp = await client.get(
                    "https://query.wikidata.org/sparql",
                    params={"format": "json", "query": sparql},
                    headers={"User-Agent": ua, "Accept": "application/sparql-results+json"},
                    timeout=PROVIDER_HTTP_TIMEOUT,
                )
                if resp.status_code != 200:
                    continue
                found = (resp.json().get("results") or {}).get("bindings") or []
                if found:
                    bindings = found
                    break
        if not bindings:
            return None
    except Exception:
        return None

    row = bindings[0]
    work_uri = (row.get("work") or {}).get("value")
    orig_title = (row.get("origTitle") or {}).get("value")
    pub_raw = (row.get("pubDate") or {}).get("value")
    pub_year = parse_year(str(pub_raw or ""))
    a_lbl = (row.get("authorLabel") or {}).get("value")
    authors = (str(a_lbl),) if a_lbl else ((author,) if author else ())
    return EnrichmentCandidate(
        source="wikidata",
        source_url=str(work_uri) if work_uri else "https://www.wikidata.org",
        title=title,
        original_title=str(orig_title).strip() if orig_title else None,
        authors=authors,
        first_published_year=pub_year,
        isbn_13=isbn_13,
    )


async def fetch_enrichment_candidates_with_status(
    work: WorkSnapshot,
    *,
    use_persistent_db: bool = True,
    cache_db: Optional[Session] = None,
) -> tuple[List[EnrichmentCandidate], bool]:
    """
    Raccoglie candidati dalle fonti esterne SENZA sessioni DB aperte (parallelo con timeout).
    Restituisce `(candidates, had_provider_error)` così i fallimenti di rete/timeout non bruciano il throttle 30gg.
    """
    candidates: List[EnrichmentCandidate] = []
    had_provider_error = False
    primary_author = work.authors[0] if work.authors else None
    isbns = sorted({e.isbn_13 for e in work.editions if e.isbn_13})
    clean_title = clean_title_for_external_lookup(work.canonical_title) or work.canonical_title

    tasks: List[Any] = []
    for isbn in isbns[:2]:
        tasks.append(
            book_providers.search_three_providers(
                query=isbn,
                page=1,
                page_size=10,
                lang=None,
                use_persistent_db=use_persistent_db,
                cache_db=cache_db,
                soft_budget_seconds=3.5,
                provider_timeout_seconds=5.5,
            )
        )
        tasks.append(fetch_ol_edition_by_isbn(isbn))

    q_text = f"{clean_title} {primary_author or ''}".strip()
    if q_text:
        tasks.append(
            book_providers.search_three_providers(
                query=q_text,
                page=1,
                page_size=10,
                lang="it",
                use_persistent_db=use_persistent_db,
                cache_db=cache_db,
                soft_budget_seconds=3.5,
                provider_timeout_seconds=5.5,
            )
        )

    edition_years = {e.published_year for e in work.editions if e.published_year is not None}
    if work.first_published_year is None or work.first_published_year in edition_years or not work.original_title:
        tasks.append(
            fetch_wikidata_work_basics(
                title=clean_title,
                author=primary_author,
                isbn_13=isbns[0] if isbns else None,
            )
        )

    results = await asyncio.gather(*tasks, return_exceptions=True)
    for res in results:
        if isinstance(res, Exception):
            had_provider_error = True
            continue
        if res is None:
            continue
        if isinstance(res, EnrichmentCandidate):
            candidates.append(res)
        elif hasattr(res, "results_by_provider"):
            statuses = getattr(res, "sources_status", None) or getattr(res, "provider_statuses", None) or {}
            unavail = getattr(res, "unavailable_sources", None) or []
            if unavail or any(st in ("unavailable", "pending", "error", "timeout") for st in statuses.values()):
                had_provider_error = True
            for items in res.results_by_provider.values():
                for it in items:
                    candidates.append(search_result_to_candidate(it))
    return candidates, had_provider_error


async def fetch_enrichment_candidates_for_work(
    work: WorkSnapshot,
    *,
    use_persistent_db: bool = True,
    cache_db: Optional[Session] = None,
) -> List[EnrichmentCandidate]:
    """Raccoglie candidati dalle fonti esterne SENZA sessioni DB aperte (parallelo con timeout)."""
    candidates, _ = await fetch_enrichment_candidates_with_status(
        work, use_persistent_db=use_persistent_db, cache_db=cache_db
    )
    return candidates
