"""
Fetcher Wikidata & Wikipedia IT per il profilo della Scheda Autore Libri (Blocco 7B-2 Parte 5).

Fonti e licenze:
- Wikidata (CC0 1.0, User-Agent da `WIKIMEDIA_CONTACT`): identità QID, foto Commons (`P18`),
  nascita (`P569`), morte (`P570`), luogo (`P19`), link Wikipedia IT (`sitelinks.itwiki`),
  Open Library Author ID (`P648`).
- Wikipedia IT REST summary (CC BY-SA 4.0): biografia in italiano + link alla voce.
- Le opere esterne (Apple Books IT + Open Library) vivono in `book_author_works_external.py`.

Disambiguazione omonimi:
- Se `book_title`/`book_original_title` è fornito, tenta PRIMA di identificare l'autore tramite
  l'Opera aperta (`P50` su Wikidata).
- Se si cerca solo per nome e risultano 2+ autori umani distinti con lo stesso nome senza conferma
  dal libro aperto, restituisce `identity_certain=False` senza foto né biografia (mai dati altrui).
"""
from __future__ import annotations

import asyncio
from typing import Any, Dict, List, Optional, Tuple
from urllib.parse import quote

from backend.domains.trackers.book_author_works_external import (
    extract_claim_entity_ids,
    extract_claim_string,
    extract_claim_time,
    fetch_external_author_works,
    format_wikidata_time_it,
)
from backend.domains.trackers.book_provider_runtime import (
    PROVIDER_HTTP_TIMEOUT,
    acquire_book_http_client,
    get_wikimedia_user_agent,
)
from backend.domains.trackers.book_text_utils import normalize_author_canonical_key

__all__ = [
    "fetch_external_author_works",
    "fetch_wikidata_and_wikipedia_author",
    "format_wikidata_time_it",
]

WIKIDATA_API_URL = "https://www.wikidata.org/w/api.php"
WIKIPEDIA_IT_SUMMARY_URL = "https://it.wikipedia.org/api/rest_v1/page/summary/{title}"

# Occupazioni letterarie/intellettuali su Wikidata (P106) per distinguere scrittori da omonimi sportivi/politici
_LITERARY_OCCUPATION_QIDS = frozenset(
    {
        "Q36180",    # writer
        "Q6625963",  # novelist
        "Q49757",    # poet
        "Q482980",   # author
        "Q214917",   # playwright
        "Q11774202", # essayist
        "Q4964182",  # philosopher
        "Q201788",   # historian
        "Q1930187",  # journalist
        "Q18814623", # autobiographer
        "Q4853732",  # children's writer
        "Q18844224", # science fiction writer
        "Q333634",   # translator
        "Q1622272",  # university teacher
        "Q901",      # scientist
        "Q169470",   # physicist
        "Q102854",   # literary critic
    }
)


async def _resolve_author_qid_from_book(
    client: Any,
    ua: str,
    *,
    author_key: str,
    book_title: Optional[str],
    book_original_title: Optional[str],
) -> Optional[str]:
    """Identifica con certezza il QID dell'autore partendo dal libro aperto (`P50`)."""
    terms = [t for t in (book_title, book_original_title) if t and t.strip()]
    if not terms:
        return None
    work_qids: List[str] = []
    for idx, term in enumerate(terms[:2]):
        lang = "it" if idx == 0 else "en"
        r = await client.get(
            WIKIDATA_API_URL,
            params={"action": "wbsearchentities", "search": term, "language": lang, "limit": 5, "format": "json"},
            headers={"User-Agent": ua},
            timeout=PROVIDER_HTTP_TIMEOUT,
        )
        if r.status_code != 200:
            continue
        for hit in r.json().get("search") or []:
            qid = hit.get("id")
            if qid and qid not in work_qids:
                work_qids.append(qid)
    if not work_qids:
        return None

    r_w = await client.get(
        WIKIDATA_API_URL,
        params={
            "action": "wbgetentities",
            "ids": "|".join(work_qids[:8]),
            "props": "claims",
            "format": "json",
        },
        headers={"User-Agent": ua},
        timeout=PROVIDER_HTTP_TIMEOUT,
    )
    if r_w.status_code != 200:
        return None
    author_qids: List[str] = []
    for qid in work_qids[:8]:
        ent = (r_w.json().get("entities") or {}).get(qid) or {}
        for aq in extract_claim_entity_ids(ent.get("claims") or {}, "P50"):
            if aq not in author_qids:
                author_qids.append(aq)
    if not author_qids:
        return None

    r_a = await client.get(
        WIKIDATA_API_URL,
        params={
            "action": "wbgetentities",
            "ids": "|".join(author_qids[:12]),
            "props": "labels|aliases",
            "languages": "it|mul|en",
            "format": "json",
        },
        headers={"User-Agent": ua},
        timeout=PROVIDER_HTTP_TIMEOUT,
    )
    if r_a.status_code != 200:
        return None
    ents = r_a.json().get("entities") or {}
    surname = author_key.split()[-1] if author_key else ""
    for aq in author_qids[:12]:
        aent = ents.get(aq) or {}
        all_names: List[str] = [
            str(v.get("value") or "") for v in (aent.get("labels") or {}).values()
        ]
        for al_list in (aent.get("aliases") or {}).values():
            all_names.extend(str(al.get("value") or "") for al in al_list)
        for nm in all_names:
            ck = normalize_author_canonical_key(nm, 160)
            if ck == author_key or (surname and len(surname) >= 3 and surname in ck.split()):
                return aq
    return None


async def fetch_wikidata_and_wikipedia_author(
    *,
    author_name: str,
    book_title: Optional[str] = None,
    book_original_title: Optional[str] = None,
) -> Dict[str, Any]:
    """
    Risolve il profilo autore con protezione anti-omonimi:
    restituisce `identity_certain: False` (senza foto/bio) se esistono più persone omonime
    e il libro aperto non consente di disambiguare con sicurezza.
    """
    ua = get_wikimedia_user_agent()
    if not ua:
        return {"identity_certain": False, "sources": []}
    author_key = normalize_author_canonical_key(author_name, 160)
    if not author_key:
        return {"identity_certain": False, "sources": []}

    try:
        async with acquire_book_http_client() as client:
            resolved_qid = await _resolve_author_qid_from_book(
                client,
                ua,
                author_key=author_key,
                book_title=book_title,
                book_original_title=book_original_title,
            )

            if not resolved_qid:
                r_s = await client.get(
                    WIKIDATA_API_URL,
                    params={
                        "action": "wbsearchentities",
                        "search": author_name.strip(),
                        "language": "it",
                        "limit": 8,
                        "format": "json",
                    },
                    headers={"User-Agent": ua},
                    timeout=PROVIDER_HTTP_TIMEOUT,
                )
                if r_s.status_code != 200:
                    return {"identity_certain": False, "sources": []}
                cand_qids = [h["id"] for h in (r_s.json().get("search") or []) if h.get("id")]
                if not cand_qids:
                    return {"identity_certain": False, "sources": []}

                r_e = await client.get(
                    WIKIDATA_API_URL,
                    params={
                        "action": "wbgetentities",
                        "ids": "|".join(cand_qids[:8]),
                        "props": "claims|labels|aliases",
                        "languages": "it|mul|en",
                        "format": "json",
                    },
                    headers={"User-Agent": ua},
                    timeout=PROVIDER_HTTP_TIMEOUT,
                )
                if r_e.status_code != 200:
                    return {"identity_certain": False, "sources": []}
                ents = r_e.json().get("entities") or {}

                exact_humans: List[Tuple[str, bool]] = []
                for qid in cand_qids[:8]:
                    ent = ents.get(qid) or {}
                    claims = ent.get("claims") or {}
                    p31 = set(extract_claim_entity_ids(claims, "P31"))
                    if "Q5" not in p31:
                        continue
                    all_lbls = [str(v.get("value") or "") for v in (ent.get("labels") or {}).values()]
                    for al_list in (ent.get("aliases") or {}).values():
                        all_lbls.extend(str(al.get("value") or "") for al in al_list)
                    if not any(normalize_author_canonical_key(lbl, 160) == author_key for lbl in all_lbls):
                        continue
                    p106 = set(extract_claim_entity_ids(claims, "P106"))
                    is_literary = bool(p106 & _LITERARY_OCCUPATION_QIDS)
                    exact_humans.append((qid, is_literary))

                literary_matches = [q for q, lit in exact_humans if lit]
                if len(literary_matches) == 1:
                    resolved_qid = literary_matches[0]
                else:
                    return {"identity_certain": False, "ambiguous": len(literary_matches) > 1, "sources": []}

            r_full = await client.get(
                WIKIDATA_API_URL,
                params={
                    "action": "wbgetentities",
                    "ids": resolved_qid,
                    "props": "claims|labels|descriptions|sitelinks",
                    "languages": "it|mul|en",
                    "format": "json",
                },
                headers={"User-Agent": ua},
                timeout=PROVIDER_HTTP_TIMEOUT,
            )
            if r_full.status_code != 200:
                return {"identity_certain": False, "sources": []}
            ent = (r_full.json().get("entities") or {}).get(resolved_qid) or {}
            claims = ent.get("claims") or {}
            lbls = ent.get("labels") or {}
            display_name = (
                (lbls.get("it") or {}).get("value")
                or (lbls.get("mul") or {}).get("value")
                or (lbls.get("en") or {}).get("value")
                or author_name
            )
            birth_date = extract_claim_time(claims, "P569")
            death_date = extract_claim_time(claims, "P570")
            ol_author_id = extract_claim_string(claims, "P648")
            p18_file = extract_claim_string(claims, "P18")
            photo_url: Optional[str] = None
            sources: List[Dict[str, Optional[str]]] = [
                {
                    "source": "wikidata",
                    "label": "Wikidata (CC0)",
                    "url": f"https://www.wikidata.org/wiki/{resolved_qid}",
                }
            ]
            if p18_file:
                encoded_file = quote(p18_file.replace(" ", "_"), safe="")
                photo_url = f"https://commons.wikimedia.org/wiki/Special:FilePath/{encoded_file}?width=320"
                sources.append(
                    {
                        "source": "wikimedia_commons",
                        "label": "Wikimedia Commons",
                        "url": f"https://commons.wikimedia.org/wiki/File:{encoded_file}",
                    }
                )
            elif ol_author_id:
                photo_url = f"https://covers.openlibrary.org/a/olid/{ol_author_id}-M.jpg?default=false"

            place_qids = extract_claim_entity_ids(claims, "P19")
            itwiki_title = ((ent.get("sitelinks") or {}).get("itwiki") or {}).get("title")

            async def _fetch_place() -> Optional[str]:
                if not place_qids:
                    return None
                rp = await client.get(
                    WIKIDATA_API_URL,
                    params={
                        "action": "wbgetentities",
                        "ids": place_qids[0],
                        "props": "labels",
                        "languages": "it|mul|en",
                        "format": "json",
                    },
                    headers={"User-Agent": ua},
                    timeout=PROVIDER_HTTP_TIMEOUT,
                )
                if rp.status_code != 200:
                    return None
                pl = ((rp.json().get("entities") or {}).get(place_qids[0]) or {}).get("labels") or {}
                return (pl.get("it") or pl.get("mul") or pl.get("en") or {}).get("value")

            async def _fetch_wiki_bio() -> Tuple[Optional[str], Optional[str]]:
                if not itwiki_title:
                    return None, None
                url = WIKIPEDIA_IT_SUMMARY_URL.format(title=quote(str(itwiki_title).replace(" ", "_"), safe=""))
                rw = await client.get(url, headers={"User-Agent": ua}, timeout=PROVIDER_HTTP_TIMEOUT)
                if rw.status_code != 200:
                    return None, None
                wd = rw.json()
                extract = str(wd.get("extract") or "").strip() or None
                page_url = ((wd.get("content_urls") or {}).get("desktop") or {}).get("page")
                return extract, page_url

            place_of_birth, (bio_it, wiki_url) = await asyncio.gather(_fetch_place(), _fetch_wiki_bio())
            if bio_it and wiki_url:
                sources.append(
                    {
                        "source": "wikipedia_it",
                        "label": "Wikipedia (IT · CC BY-SA)",
                        "url": str(wiki_url),
                    }
                )
            elif not bio_it:
                desc_it = ((ent.get("descriptions") or {}).get("it") or {}).get("value")
                bio_it = str(desc_it).strip() if desc_it else None

            return {
                "identity_certain": True,
                "wikidata_qid": resolved_qid,
                "display_name": str(display_name).strip(),
                "photo_url": photo_url,
                "birth_date": birth_date,
                "death_date": death_date,
                "place_of_birth": str(place_of_birth).strip() if place_of_birth else None,
                "biography": bio_it,
                "openlibrary_author_id": ol_author_id,
                "sources": sources,
            }
    except Exception:
        return {"identity_certain": False, "sources": []}
