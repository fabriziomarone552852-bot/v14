"""
Helper di fetch e filtraggio per la Saga completa Libri (Blocco 7B-3-BIS Punto 3):
- Elenco volumi da Wikidata (`P179` + `P1545` + `P577` + etichette IT/EN), filtrando cofanetti,
  raccolte, film, videogiochi, guide e adattamenti non-libro.
- Prologo/novelle (`< 1` o decimali come `0.5`, `1.5`) inclusi SOLO se confermati con edizione italiana.
- Ordine incerto (es. *Fondazione*): ordinati per anno di pubblicazione senza numeri di volume.
- Arricchimento titoli italiani e copertine in batch (1 chiamata Apple Books IT + 1 fallback Open Library
  per saga, mai N chiamate per volume), nel pieno rispetto dei termini e con cache `external_service_cache`.
"""
from __future__ import annotations

import logging
import re
from typing import Any, Dict, List, Optional, Sequence, Tuple

from backend.core.external_cache import get_or_fetch_cached
from backend.domains.trackers.book_author_identity import canonicalize_authors_list
from backend.domains.trackers.book_cover_utils import is_known_placeholder_cover_url
from backend.domains.trackers.book_provider_runtime import (
    PROVIDER_HTTP_TIMEOUT,
    VITA_BOOK_USER_AGENT,
    acquire_book_http_client,
    get_wikimedia_user_agent,
)
from backend.domains.trackers.book_providers import (
    fetch_apple_books_results,
    fetch_open_library_results,
)
from backend.domains.trackers.book_saga_order_check import (
    WIKIDATA_SPARQL_URL,
    is_saga_position_consistent_with_publication_order,
    parse_ordinal_number,
)
from backend.domains.trackers.book_text_utils import (
    extract_primary_author_norm,
    normalize_book_text,
    normalize_edition_grouping_title,
)

logger = logging.getLogger(__name__)

SAGA_VOLUMES_CACHE_NS = "book_saga_full_volumes_v4"
SAGA_ENRICH_CACHE_NS = "book_saga_full_enrich_v2"
SAGA_CACHE_TTL_S = 30 * 86400
SAGA_STALE_TTL_S = 90 * 86400

_QID_RE = re.compile(r"(Q\d+)$")
# Solo tipi Wikidata generali (film, serie TV, videogiochi, musica, fumetti/manga, enciclopedie, guide,
# edizioni/traduzioni, personaggi, giochi da tavolo, serie-contenitori): ZERO QID di singole saghe o libri.
_HARD_EXCLUDE_INSTANCE_QIDS = frozenset({
    "Q11424", "Q24869", "Q506240", "Q5398426", "Q21191270", "Q7889", "Q482994",
    "Q2188189", "Q25379", "Q1406224", "Q20540385", "Q105420",
    "Q277759", "Q1667921", "Q21198342", "Q14406742", "Q95074", "Q15632617",
    "Q212085", "Q3331189", "Q17537576", "Q115669441", "Q13417250", "Q16010345",
    "Q725377", "Q8274", "Q1004", "Q13136", "Q5292", "Q131569", "Q131436", "Q27561",
})
_NOVEL_QIDS = frozenset({"Q8261", "Q12132683", "Q12132681", "Q21198342"})
_STORY_COLLECTION_QIDS = frozenset({"Q1279564", "Q49084", "Q149537", "Q1261026"})
# Solo parole generiche di raccolte/racconti (ZERO titoli specifici di singole saghe o autori)
_STORY_COLLECTION_TITLE_RE = re.compile(
    r"\b(racconti|i\s+racconti|storie\s+brevi|novelle|short\s+stories|story\s+collection|tales\s+of|stories\s+of)\b",
    re.IGNORECASE,
)
_EXCLUDE_INSTANCE_QIDS = _HARD_EXCLUDE_INSTANCE_QIDS | frozenset({"Q747381"})
_BOOK_INSTANCE_QIDS = frozenset({
    "Q7725634", "Q8261", "Q149537", "Q49084", "Q47461344",
    "Q571", "Q12132683", "Q12132681", "Q8253", "Q17518461", "Q1279564",
})
# Solo categorie generiche di cofanetti, adattamenti, guide ed estratti (ZERO nomi di libri o saghe)
_EXCLUDED_TITLE_RE = re.compile(
    r"\b(box\s*set|cofanetto|omnibus|complete\s+(?:series|collection|trilogy|set|works)|"
    r"ciclo\s+completo|saga\s+completa|serie\s+completa|raccolta\s+completa|"
    r"trilog[iy]a?\b|quadrilog[iy]a?|pentalog[iy]a?|tetralog[iy]a?|anthology|antologia|integrale|"
    r"companion|guida\s+(?:ufficiale|completa|illustrata)|guide\s+to|encyclop|enciclopedia|handbook|almanac|almanacco|"
    r"coloring\s+book|libro\s+da\s+colorare|soundtrack|colonna\s+sonora|screenplay|sceneggiatura|"
    r"romanzo\s+a\s+fumetti|a\s+fumetti|graphic\s+novel|manga|comic\s+book|"
    r"making\s+of|art\s+of|film\s+tie-in|deluxe\s+collection|cookbook|ricettario|quiz\s+book|"
    r"volumes?\s+\d+\s*[-–]\s*\d+|libri\s+\d+\s*[-–]\s*\d+|books?\s+\d+\s*[-–]\s*\d+|vol\.?\s*\d+\s*[-–]\s*\d+)\b",
    re.IGNORECASE,
)
_NOISY_TITLE_SUFFIX_RE = re.compile(
    r"\s*\((?:enhanced\s+edition|romanzo|libro|novella|special\s+edition|illustrated\s+edition|edizione\s+illustrata)\)\s*$",
    re.IGNORECASE,
)


def clean_saga_display_title(raw: Optional[str]) -> str:
    """Rimuove disambiguazioni editoriali/Wikipedia rumorose come `(Enhanced Edition)` o `(romanzo)`."""
    if not raw:
        return ""
    cleaned = _NOISY_TITLE_SUFFIX_RE.sub("", str(raw).strip()).strip()
    return cleaned or str(raw).strip()


def is_excluded_saga_volume_title(title: Optional[str]) -> bool:
    if not title or not title.strip():
        return True
    return bool(_EXCLUDED_TITLE_RE.search(title))


def format_ordinal_label(val: Optional[float]) -> Optional[str]:
    if val is None:
        return None
    if float(val).is_integer():
        return str(int(val))
    return f"{val:g}"


def _parse_qid(uri: Optional[str]) -> Optional[str]:
    if not uri:
        return None
    m = _QID_RE.search(str(uri))
    return m.group(1) if m else None


async def fetch_wikidata_saga_volumes_raw(
    saga_qid: str,
    *,
    db: Any = None,
    use_persistent_db: bool = True,
) -> Tuple[Optional[List[Dict[str, Any]]], bool]:
    """
    Scarica l'elenco completo dei volumi di una saga `saga_qid` da Wikidata SPARQL.
    Ritorna `(volumes_list, source_unavailable)`.
    """
    if not re.match(r"^Q\d+$", saga_qid or ""):
        return [], False

    async def _fetch_live() -> Dict[str, Any]:
        sparql = (
            "SELECT ?item ?itLabel ?enLabel ?ord (MIN(YEAR(?pubDate)) AS ?pubYear) "
            "(MIN(STR(?pubDate)) AS ?minPubDate) "
            "(GROUP_CONCAT(DISTINCT STR(?inst); separator='|') AS ?insts) "
            "(GROUP_CONCAT(DISTINCT ?authorLabel; separator='|') AS ?authorNames) WHERE { "
            "  ?item p:P179 ?stmt . "
            f"  ?stmt ps:P179 wd:{saga_qid} . "
            "  FILTER NOT EXISTS { ?item wdt:P629 ?origWork . } "
            "  OPTIONAL { ?stmt pq:P1545 ?ord . } "
            "  OPTIONAL { ?item wdt:P577 ?pubDate . } "
            "  OPTIONAL { ?item wdt:P31 ?inst . } "
            "  OPTIONAL { "
            "    ?item wdt:P50 ?author . "
            "    ?author rdfs:label ?authorLabel . FILTER(LANG(?authorLabel) = 'en' || LANG(?authorLabel) = 'it') "
            "  } "
            "  OPTIONAL { ?item rdfs:label ?itLabel . FILTER(LANG(?itLabel) = 'it') } "
            "  OPTIONAL { ?item rdfs:label ?enLabel . FILTER(LANG(?enLabel) = 'en') } "
            "} GROUP BY ?item ?itLabel ?enLabel ?ord LIMIT 100"
        )
        ua = get_wikimedia_user_agent() or VITA_BOOK_USER_AGENT
        async with acquire_book_http_client() as client:
            resp = await client.get(
                WIKIDATA_SPARQL_URL,
                params={"format": "json", "query": sparql},
                headers={"User-Agent": ua, "Accept": "application/sparql-results+json"},
                timeout=PROVIDER_HTTP_TIMEOUT,
            )
            if resp.status_code != 200:
                raise RuntimeError(f"Wikidata SPARQL HTTP {resp.status_code}")
            bindings = ((resp.json().get("results") or {}).get("bindings")) or []
        return _parse_wikidata_saga_bindings(bindings)

    try:
        cached = await get_or_fetch_cached(
            namespace=SAGA_VOLUMES_CACHE_NS,
            raw_key=f"qid:{saga_qid}",
            fetcher=_fetch_live,
            ttl_seconds=SAGA_CACHE_TTL_S,
            max_stale_age_seconds=SAGA_STALE_TTL_S,
            db=db,
            use_persistent_db=use_persistent_db,
        )
        payload = cached.payload if isinstance(cached.payload, dict) else {}
        return list(payload.get("volumes") or []), False
    except Exception as exc:
        logger.info("[Books][SagaFull] Wikidata non disponibile per %s: %s", saga_qid, exc)
        return None, True


def _parse_wikidata_saga_bindings(bindings: Sequence[Dict[str, Any]]) -> Dict[str, Any]:
    by_qid: Dict[str, Dict[str, Any]] = {}
    for row in bindings:
        qid = _parse_qid((row.get("item") or {}).get("value"))
        if not qid:
            continue
        it_label = str((row.get("itLabel") or {}).get("value") or "").strip() or None
        en_label = str((row.get("enLabel") or {}).get("value") or "").strip() or None
        best_title = it_label or en_label
        if not best_title or is_excluded_saga_volume_title(best_title):
            continue
        if en_label and is_excluded_saga_volume_title(en_label):
            continue

        inst_raw = str((row.get("insts") or {}).get("value") or "")
        inst_qids = {_parse_qid(part) for part in inst_raw.split("|") if part}
        inst_qids.discard(None)
        if inst_qids & _HARD_EXCLUDE_INSTANCE_QIDS:
            continue
        if inst_qids & _EXCLUDE_INSTANCE_QIDS and not (inst_qids & _BOOK_INSTANCE_QIDS):
            continue

        is_novel = bool(inst_qids & {"Q8261", "Q12132683", "Q12132681"})
        is_story_collection = (
            (bool(inst_qids & _STORY_COLLECTION_QIDS) and not is_novel)
            or bool(_STORY_COLLECTION_TITLE_RE.search(best_title))
        )
        ord_num = parse_ordinal_number((row.get("ord") or {}).get("value"))
        raw_yr = (row.get("pubYear") or {}).get("value")
        raw_pub_date = str((row.get("minPubDate") or {}).get("value") or "").strip()[:10] or None
        pub_year: Optional[int] = None
        if raw_yr is not None:
            try:
                y = int(float(str(raw_yr)))
                if 1000 <= y <= 2100:
                    pub_year = y
            except (ValueError, TypeError):
                pass
        raw_authors_str = str((row.get("authorNames") or row.get("authorName") or {}).get("value") or "")
        authors_parsed = canonicalize_authors_list(
            [p.strip() for p in raw_authors_str.split("|") if p.strip()]
        )
        author_name = authors_parsed[0] if authors_parsed else None

        existing = by_qid.get(qid)
        if existing is None:
            by_qid[qid] = {
                "qid": qid,
                "it_label": it_label,
                "en_label": en_label,
                "is_novel": is_novel,
                "authors": authors_parsed,
                "ord": ord_num,
                "pub_year": pub_year,
                "pub_date": raw_pub_date,
                "author": author_name,
                "is_story_collection": is_story_collection,
            }
        else:
            if not existing["it_label"] and it_label:
                existing["it_label"] = it_label
            if not existing["en_label"] and en_label:
                existing["en_label"] = en_label
            if existing["ord"] is None and ord_num is not None:
                existing["ord"] = ord_num
            if pub_year is not None and (existing["pub_year"] is None or pub_year < existing["pub_year"]):
                existing["pub_year"] = pub_year
                existing["pub_date"] = raw_pub_date
            if not existing["author"] and author_name:
                existing["author"] = author_name
            if not is_story_collection:
                existing["is_story_collection"] = False

    raw_list = list(by_qid.values())
    # Calcola coerenza ordine di pubblicazione tra volumi principali (interi >= 1)
    siblings = [
        (float(v["ord"]), int(v["pub_year"]))
        for v in raw_list
        if v["ord"] is not None and v["pub_year"] is not None
    ]
    order_consistent = True
    for v in raw_list:
        ord_val = v["ord"]
        yr_val = v["pub_year"]
        if ord_val is None or yr_val is None:
            continue
        if ord_val >= 1.0 and float(ord_val).is_integer():
            others = [(o, y) for (o, y) in siblings if not (o == ord_val and y == yr_val)]
            if not is_saga_position_consistent_with_publication_order(str(ord_val), yr_val, others):
                order_consistent = False
                break

    for v in raw_list:
        v["order_consistent"] = order_consistent
    return {"volumes": raw_list, "order_consistent": order_consistent}


async def fetch_batch_saga_covers_it(
    saga_name: str,
    author_hint: Optional[str],
    *,
    db: Any = None,
    use_persistent_db: bool = True,
) -> List[Dict[str, Any]]:
    """
    Scarica in 1 sola chiamata Apple Books IT (+ 1 fallback Open Library) le edizioni italiane della saga
    per abbinare copertine e titoli italiani ai volumi Wikidata (O(1) chiamate per saga!).
    """
    norm_q = normalize_book_text(f"{saga_name} {author_hint or ''}", 120)
    if not norm_q:
        return []

    async def _fetch_enrich() -> Dict[str, Any]:
        query = f"{saga_name} {author_hint}".strip() if author_hint else saga_name
        candidates: List[Dict[str, Any]] = []
        try:
            apple_res = await fetch_apple_books_results(
                query=query,
                isbn_13=None,
                page=1,
                page_size=40,
                use_persistent_db=use_persistent_db,
            )
            for r in apple_res:
                if is_excluded_saga_volume_title(r.title):
                    continue
                cov = r.cover_url or r.runtime_cover_url
                if cov and is_known_placeholder_cover_url(cov):
                    cov = None
                candidates.append(
                    {
                        "title": r.title,
                        "authors": canonicalize_authors_list(r.authors),
                        "language": r.language or "it",
                        "cover_url": cov,
                        "cover_source": r.cover_source or ("apple_books" if cov else None),
                        "isbn_13": r.isbn_13,
                        "apple_track_id": r.apple_track_id,
                        "openlibrary_work_id": None,
                        "source": "apple_books",
                        "source_url": r.source_url,
                    }
                )
        except Exception as exc:
            logger.debug("[Books][SagaFull] Apple Books batch skip per '%s': %s", saga_name, exc)

        if len(candidates) < 5:
            try:
                ol_res = await fetch_open_library_results(
                    query=query,
                    isbn_13=None,
                    page=1,
                    page_size=25,
                    use_persistent_db=use_persistent_db,
                )
                for r in ol_res:
                    if is_excluded_saga_volume_title(r.title):
                        continue
                    cov = r.cover_url or r.runtime_cover_url
                    if cov and is_known_placeholder_cover_url(cov):
                        cov = None
                    candidates.append(
                        {
                            "title": r.title,
                            "authors": canonicalize_authors_list(r.authors),
                            "language": r.language,
                            "cover_url": cov,
                            "cover_source": r.cover_source or ("open_library" if cov else None),
                            "isbn_13": r.isbn_13,
                            "apple_track_id": None,
                            "openlibrary_work_id": r.openlibrary_work_id,
                            "source": "open_library",
                            "source_url": r.source_url,
                        }
                    )
            except Exception as exc:
                logger.debug("[Books][SagaFull] Open Library batch skip per '%s': %s", saga_name, exc)
        return {"items": candidates}

    try:
        cached = await get_or_fetch_cached(
            namespace=SAGA_ENRICH_CACHE_NS,
            raw_key=f"enrich:{norm_q}",
            fetcher=_fetch_enrich,
            ttl_seconds=SAGA_CACHE_TTL_S,
            max_stale_age_seconds=SAGA_STALE_TTL_S,
            db=db,
            use_persistent_db=use_persistent_db,
        )
        payload = cached.payload if isinstance(cached.payload, dict) else {}
        return list(payload.get("items") or [])
    except Exception:
        return []


def match_candidate_for_volume(
    *, it_label: Optional[str], en_label: Optional[str], author_hint: Optional[str], candidates: Sequence[Dict[str, Any]],
) -> Optional[Dict[str, Any]]:
    """Abbina un candidato Apple/Open Library al volume Wikidata tramite titolo IT/EN normalizzato."""
    targets = list(dict.fromkeys(nt for raw in (it_label, en_label) if (nt := normalize_edition_grouping_title(raw, 160))))
    if not targets:
        return None
    author_surname = extract_primary_author_norm([author_hint]) if author_hint else ""
    best: Optional[Tuple[int, Dict[str, Any]]] = None
    for cand in candidates:
        c_norm = normalize_edition_grouping_title(str(cand.get("title") or ""), 160)
        if not c_norm:
            continue
        score = 0
        for idx, t in enumerate(targets):
            if c_norm == t:
                score = max(score, 100 - idx * 5)
            elif len(t) >= 6 and (c_norm.startswith(t + " ") or t.startswith(c_norm + " ")):
                score = max(score, 75 - idx * 5)
        if score == 0:
            continue
        if author_surname and extract_primary_author_norm(cand.get("authors") or []) == author_surname:
            score += 15
        if str(cand.get("language") or "").lower().startswith("it"):
            score += 20
        if cand.get("cover_url"):
            score += 10
        if best is None or score > best[0]:
            best = (score, cand)
    return best[1] if best else None
