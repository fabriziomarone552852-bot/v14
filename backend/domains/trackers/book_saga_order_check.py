"""
Verifica dell'ordine di pubblicazione per le saghe Wikidata (Blocco 7B-3 Parte 2).

Problema reale risolto:
Wikidata spesso usa l'ordine cronologico interno alla storia per `P1545` (es. "Fondazione"
di Asimov ha `P1545 = 3` pur essendo uscito nel 1951 prima dei prequel 1988/1993).
Questa verifica confronta `(P1545, P577)` del libro con gli altri volumi della stessa saga:
se l'ordine numerico contraddice le date di pubblicazione, il numero viene scartato e
l'abbinamento NON viene collegato automaticamente.
"""
from __future__ import annotations

import logging
import re
from typing import Any, Dict, List, Optional, Sequence, Tuple

import httpx

from backend.domains.trackers.book_provider_runtime import PROVIDER_HTTP_TIMEOUT
from backend.domains.trackers.book_text_utils import normalize_book_text

logger = logging.getLogger(__name__)

WIKIDATA_SPARQL_URL = "https://query.wikidata.org/sparql"
_YEAR_RE = re.compile(r"([+-]?\d{4})")
_QID_RE = re.compile(r"(Q\d+)$")
_SAGA_PREFIX_RE = re.compile(
    r"^(?:la\s+serie\s+(?:di|del|della|dei|degli|delle)\s+|"
    r"serie\s+(?:di|del|della|dei|degli|delle)\s+|"
    r"la\s+saga\s+(?:di|del|della|dei|degli|delle)\s+|"
    r"saga\s+(?:di|del|della|dei|degli|delle)\s+|"
    r"il\s+ciclo\s+(?:di|del|della|dei|degli|delle)\s+|"
    r"ciclo\s+(?:di|del|della|dei|degli|delle)\s+|"
    r"the\s+|il\s+|lo\s+|la\s+|i\s+|gli\s+|le\s+)",
    re.IGNORECASE,
)


def normalize_saga_match_key(raw: Optional[str]) -> str:
    """Chiave normalizzata tollerante a prefissi ('Ciclo di Dune' == 'Dune') e articoli."""
    norm = normalize_book_text(raw, 160)
    if not norm:
        return ""
    stripped = _SAGA_PREFIX_RE.sub("", norm).strip()
    return stripped or norm


def match_existing_saga_in_vita(
    candidate_names: Sequence[str],
    existing_sagas: Sequence[Tuple[int, str]],
) -> Optional[Tuple[int, str]]:
    """Trova una saga già esistente in Vita confrontando tutti gli alias IT/EN/MUL di Wikidata."""
    cand_exact = {normalize_book_text(n, 160) for n in candidate_names if normalize_book_text(n, 160)}
    cand_loose = {normalize_saga_match_key(n) for n in candidate_names if normalize_saga_match_key(n)}
    if not cand_exact and not cand_loose:
        return None
    for sid, sname in existing_sagas:
        if normalize_book_text(sname, 160) in cand_exact:
            return sid, sname
    for sid, sname in existing_sagas:
        loose = normalize_saga_match_key(sname)
        if loose and len(loose) >= 4 and loose in cand_loose:
            return sid, sname
    return None


def parse_ordinal_number(raw: Optional[str]) -> Optional[float]:
    if raw is None:
        return None
    s = str(raw).strip().replace(",", ".")
    if not s:
        return None
    try:
        val = float(s)
    except ValueError:
        return None
    return val if val >= 0 else None


def extract_wikidata_pub_year_from_claims(claims: Optional[Dict[str, Any]]) -> Optional[int]:
    """Estrae l'anno di prima pubblicazione più antico dai claim `P577` di un'entità Wikidata."""
    if not isinstance(claims, dict):
        return None
    years: List[int] = []
    for st in claims.get("P577") or []:
        dv = ((st.get("mainsnak") or {}).get("datavalue") or {}).get("value")
        if isinstance(dv, dict):
            t_str = str(dv.get("time") or "")
            m = _YEAR_RE.search(t_str)
            if m:
                try:
                    yr = int(m.group(1))
                    if 1000 <= yr <= 2100:
                        years.append(yr)
                except ValueError:
                    pass
    return min(years) if years else None


def is_saga_position_consistent_with_publication_order(
    cur_pos: Optional[str],
    cur_pub_year: Optional[int],
    sibling_entries: Sequence[Tuple[float, int]],
) -> bool:
    """
    True se il numero del volume (`cur_pos`) è coerente con l'ordine di pubblicazione
    rispetto agli altri volumi della saga (`(other_pos, other_pub_year)`).
    Per i volumi principali (interi >= 1) ignora eventuali prologhi/novelle con numero < 1 o decimale
    (es. "0.5 prologo di Harry Potter" del 2008 non invalida il volume 1 del 1997) e raggruppa per
    numero prendendo l'anno di prima pubblicazione più antico.
    False se un volume principale con numero inferiore è uscito DOPO, o superiore è uscito PRIMA.
    """
    cur_num = parse_ordinal_number(cur_pos)
    if cur_num is None or cur_pub_year is None or not sibling_entries:
        return True
    cur_is_main = cur_num >= 1.0 and float(cur_num).is_integer()
    earliest_by_num: Dict[float, int] = {}
    for other_num, other_year in sibling_entries:
        if cur_is_main and (other_num < 1.0 or not float(other_num).is_integer()):
            continue
        prev_yr = earliest_by_num.get(other_num)
        if prev_yr is None or other_year < prev_yr:
            earliest_by_num[other_num] = other_year
    for other_num, other_year in earliest_by_num.items():
        if other_num < cur_num and other_year > cur_pub_year:
            return False
        if other_num > cur_num and other_year < cur_pub_year:
            return False
    return True


async def fetch_wikidata_saga_publication_order_check(
    client: httpx.AsyncClient,
    *,
    ua: str,
    saga_qid: str,
    book_qid: Optional[str],
    cur_pos: Optional[str],
    book_pub_year: Optional[int],
) -> bool:
    """
    Interroga Wikidata SPARQL sui volumi della saga `saga_qid` con `P1545` + `P577`
    e verifica che `cur_pos` segua l'ordine di pubblicazione.
    """
    if parse_ordinal_number(cur_pos) is None:
        return True
    if not re.match(r"^Q\d+$", saga_qid or ""):
        return True

    sparql = (
        "SELECT ?item ?ord (MIN(YEAR(?pubDate)) AS ?pubYear) WHERE { "
        "?item p:P179 ?stmt . "
        f"?stmt ps:P179 wd:{saga_qid} . "
        "?stmt pq:P1545 ?ord . "
        "?item wdt:P577 ?pubDate . "
        "} GROUP BY ?item ?ord LIMIT 50"
    )
    try:
        resp = await client.get(
            WIKIDATA_SPARQL_URL,
            params={"format": "json", "query": sparql},
            headers={"User-Agent": ua, "Accept": "application/sparql-results+json"},
            timeout=PROVIDER_HTTP_TIMEOUT,
        )
        if resp.status_code != 200:
            logger.debug("[Books][Wikidata] Check ordine saga %s HTTP %s", saga_qid, resp.status_code)
            return True
        bindings = ((resp.json().get("results") or {}).get("bindings")) or []
    except Exception as exc:
        logger.debug("[Books][Wikidata] Check ordine saga %s saltato: %s", saga_qid, exc)
        return True

    eff_book_year = book_pub_year
    siblings: List[Tuple[float, int]] = []
    for row in bindings:
        item_uri = str((row.get("item") or {}).get("value") or "")
        m = _QID_RE.search(item_uri)
        item_qid = m.group(1) if m else None
        ord_num = parse_ordinal_number((row.get("ord") or {}).get("value"))
        raw_yr = (row.get("pubYear") or {}).get("value")
        try:
            yr = int(float(str(raw_yr))) if raw_yr is not None else None
        except (ValueError, TypeError):
            yr = None
        if ord_num is None or yr is None or not (1000 <= yr <= 2100):
            continue
        if book_qid and item_qid == book_qid:
            if eff_book_year is None or yr < eff_book_year:
                eff_book_year = yr
            continue
        siblings.append((ord_num, yr))

    return is_saga_position_consistent_with_publication_order(cur_pos, eff_book_year, siblings)
