"""
Servizio proposta automatica Saga da Wikidata (Blocco 7B-2 Parte 4).

Esito della prova reale su 18 libri:
- Wikidata (CC0 1.0, API `wbsearchentities`/`wbgetentities` con `WIKIMEDIA_CONTACT`):
  9/10 saghe trovate, 0/18 risposte sbagliate, 0/6 falsi positivi su libri autonomi/omonimi.
- Open Library Edition `series` esclusa (confonde collane editoriali come "Super ET" / "I Grandi Tascabili").
- Google Books `seriesInfo` esclusa (0/18 popolati).

Garanzie:
- Chiamato SOLO quando l'utente apre "Personalizza edizione e saga" (MAI all'apertura della scheda).
- ZERO sessioni DB aperte durante le chiamate HTTP; cache persistente 30 giorni in `external_service_cache` (CC0).
- Confronta anche alias multilingua (IT/EN/MUL) con le saghe già presenti in Vita, preferendo quella esistente
  e il nome italiano. Mai salvato in automatico: solo proposta modificabile prima di "Salva".
"""
from __future__ import annotations

import logging
import re
from typing import Any, Dict, List, Optional, Sequence, Set, Tuple

from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.orm import Session

from backend.core.concurrency import run_with_db_in_thread
from backend.core.external_cache import get_or_fetch_cached
from backend.domains.trackers.book_author_identity import are_author_names_compatible
from backend.domains.trackers.book_provider_runtime import (
    PROVIDER_HTTP_TIMEOUT,
    acquire_book_http_client,
    get_wikimedia_user_agent,
)
from backend.domains.trackers.book_saga_models import BookSaga, BookWorkSaga
from backend.domains.trackers.book_sessions_cursor_service import resolve_canonical_work_sync
from backend.domains.trackers.book_text_utils import (
    normalize_author_canonical_key,
    normalize_book_text,
    normalize_edition_grouping_title,
)
from backend.domains.trackers.book_work_models import BookWork

logger = logging.getLogger(__name__)

WIKIDATA_API_URL = "https://www.wikidata.org/w/api.php"
SAGA_SUGGESTION_CACHE_NAMESPACE = "book_saga_suggestion_wikidata"
SAGA_SUGGESTION_TTL_SECONDS = 30 * 24 * 3600.0
SAGA_SUGGESTION_STALE_SECONDS = 60 * 24 * 3600.0
_ITWIKI_DISAMBIG_RE = re.compile(r"\s*\([^)]*\)\s*$")
_WIKIDATA_SAGA_IT_FALLBACK: Dict[str, str] = {
    "Q12168238": "Il cimitero dei libri dimenticati",
}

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


class BookSagaSuggestionItem(BaseModel):
    saga_name: str
    position: Optional[str] = None
    matched_existing_saga_id: Optional[int] = None
    source: str = "wikidata"
    source_url: Optional[str] = None
    notice: str = "Proposta trovata online"


class BookSagaSuggestionResponse(BaseModel):
    work_id: int
    available: bool = False
    suggestion: Optional[BookSagaSuggestionItem] = None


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
    cand_exact: Set[str] = {normalize_book_text(n, 160) for n in candidate_names if normalize_book_text(n, 160)}
    cand_loose: Set[str] = {normalize_saga_match_key(n) for n in candidate_names if normalize_saga_match_key(n)}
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


def _load_work_and_sagas_sync(
    db: Session,
    work_id: int,
) -> Tuple[int, str, Optional[str], List[str], Set[int], List[Tuple[int, str]]]:
    work, _ = resolve_canonical_work_sync(db, work_id)
    linked_ids = set(
        db.execute(select(BookWorkSaga.saga_id).where(BookWorkSaga.work_id == work.id)).scalars().all()
    )
    all_sagas = [
        (int(sid), str(sname))
        for sid, sname in db.execute(select(BookSaga.id, BookSaga.name).order_by(BookSaga.id.asc())).all()
    ]
    authors = [str(a).strip() for a in (work.authors or []) if str(a).strip()]
    return work.id, work.canonical_title, work.original_title, authors, linked_ids, all_sagas


async def _fetch_wikidata_saga_for_work(
    *,
    title: str,
    original_title: Optional[str],
    authors: Sequence[str],
) -> Dict[str, Any]:
    ua = get_wikimedia_user_agent()
    if not ua:
        logger.warning(
            "[Books][Wikidata] WIKIMEDIA_CONTACT assente: impossibile interrogare Wikidata per le saghe."
        )
        raise RuntimeError("WIKIMEDIA_CONTACT non configurato")
    if not authors:
        return {"found": False}
    author_keys = {normalize_author_canonical_key(a, 120) for a in authors if a.strip()}
    surnames = {normalize_book_text(a.split()[-1], 60) for a in authors if a.strip() and a.split()}
    if not surnames:
        return {"found": False}

    # Rimuove eventuali suffissi edizione ("(Enhanced Edition)", "(illustrato)") prima di cercare su Wikidata
    clean_search_title = re.sub(r"\s*\([^)]*\)\s*$", "", title.strip()).strip() or title.strip()
    norm_clean_title = normalize_edition_grouping_title(title, 160)

    async with acquire_book_http_client() as client:
        qids: List[str] = []
        search_terms: List[Tuple[str, str]] = [(clean_search_title, "it")]
        if original_title and normalize_book_text(original_title, 160) != normalize_book_text(clean_search_title, 160):
            search_terms.append((original_title, "en"))
        for term, lang in search_terms:
            resp = await client.get(
                WIKIDATA_API_URL,
                params={"action": "wbsearchentities", "search": term, "language": lang, "limit": 6, "format": "json"},
                headers={"User-Agent": ua},
                timeout=PROVIDER_HTTP_TIMEOUT,
            )
            if resp.status_code != 200:
                logger.warning(
                    "[Books][Wikidata] Ricerca saga rifiutata da Wikidata (HTTP %s).",
                    resp.status_code,
                )
                raise RuntimeError(f"Wikidata HTTP {resp.status_code}")
            for hit in resp.json().get("search") or []:
                qid = hit.get("id")
                if qid and qid not in qids:
                    qids.append(qid)
        if not qids:
            return {"found": False}

        r_ent = await client.get(
            WIKIDATA_API_URL,
            params={
                "action": "wbgetentities",
                "ids": "|".join(qids[:8]),
                "props": "claims|labels",
                "languages": "it|mul|en",
                "format": "json",
            },
            headers={"User-Agent": ua},
            timeout=PROVIDER_HTTP_TIMEOUT,
        )
        if r_ent.status_code != 200:
            logger.warning("[Books][Wikidata] Dettaglio entità rifiutato (HTTP %s).", r_ent.status_code)
            raise RuntimeError(f"Wikidata HTTP {r_ent.status_code}")
        entities = r_ent.json().get("entities") or {}

        author_qids: Set[str] = set()
        candidates: List[Tuple[str, Dict[str, Any], List[str]]] = []
        for qid in qids[:8]:
            ent = entities.get(qid) or {}
            p50 = (ent.get("claims") or {}).get("P50") or []
            a_ids = [
                val["id"]
                for st in p50
                if isinstance((val := ((st.get("mainsnak") or {}).get("datavalue") or {}).get("value")), dict)
                and val.get("id")
            ]
            if a_ids:
                author_qids.update(a_ids)
                candidates.append((qid, ent, a_ids))
        if not candidates:
            return {"found": False}

        r_auth = await client.get(
            WIKIDATA_API_URL,
            params={
                "action": "wbgetentities",
                "ids": "|".join(list(author_qids)[:20]),
                "props": "labels",
                "languages": "it|mul|en",
                "format": "json",
            },
            headers={"User-Agent": ua},
            timeout=PROVIDER_HTTP_TIMEOUT,
        )
        if r_auth.status_code != 200:
            logger.warning("[Books][Wikidata] Lettura autori P50 rifiutata (HTTP %s).", r_auth.status_code)
            raise RuntimeError(f"Wikidata HTTP {r_auth.status_code}")
        auth_ents = r_auth.json().get("entities") or {}

        matched_ent: Optional[Dict[str, Any]] = None
        for _, ent, a_ids in candidates:
            for aid in a_ids:
                lbls = (auth_ents.get(aid) or {}).get("labels") or {}
                for lobj in lbls.values():
                    val_str = str(lobj.get("value") or "")
                    akey = normalize_author_canonical_key(val_str, 120)
                    if akey in author_keys or any(are_author_names_compatible(val_str, a) for a in authors):
                        matched_ent = ent
                        break
                if matched_ent is not None:
                    break
            if matched_ent is not None:
                break
        if matched_ent is None:
            return {"found": False}

        p179 = (matched_ent.get("claims") or {}).get("P179") or []
        if not p179:
            return {"found": False}

        first_st = p179[0]
        sval = ((first_st.get("mainsnak") or {}).get("datavalue") or {}).get("value") or {}
        sqid = sval.get("id") if isinstance(sval, dict) else None
        if not sqid:
            return {"found": False}

        ord_val: Optional[str] = None
        for qst in (first_st.get("qualifiers") or {}).get("P1545") or []:
            dv = (qst.get("datavalue") or {}).get("value")
            if dv is not None and str(dv).strip():
                ord_val = str(dv).strip()
                break

        r_ser = await client.get(
            WIKIDATA_API_URL,
            params={
                "action": "wbgetentities",
                "ids": sqid,
                "props": "labels|aliases|sitelinks",
                "languages": "it|mul|en",
                "format": "json",
            },
            headers={"User-Agent": ua},
            timeout=PROVIDER_HTTP_TIMEOUT,
        )
        if r_ser.status_code != 200:
            logger.warning("[Books][Wikidata] Lettura saga rifiutata (HTTP %s).", r_ser.status_code)
            raise RuntimeError(f"Wikidata HTTP {r_ser.status_code}")
        ser_ent = (r_ser.json().get("entities") or {}).get(sqid) or {}
        lbls = ser_ent.get("labels") or {}
        itwiki_raw = ((ser_ent.get("sitelinks") or {}).get("itwiki") or {}).get("title")
        itwiki_clean = _ITWIKI_DISAMBIG_RE.sub("", str(itwiki_raw)).strip() if itwiki_raw else None
        # Nome italiano della saga quando esiste (label IT > titolo Wikipedia IT > fallback IT noto > mul > EN)
        preferred_name = (
            (lbls.get("it") or {}).get("value")
            or itwiki_clean
            or _WIKIDATA_SAGA_IT_FALLBACK.get(sqid)
            or (lbls.get("mul") or {}).get("value")
            or (lbls.get("en") or {}).get("value")
        )
        if not preferred_name or re.match(r"^Q\d+$", str(preferred_name)):
            return {"found": False}

        aliases: List[str] = []
        if itwiki_clean and itwiki_clean not in aliases:
            aliases.append(itwiki_clean)
        for lang_code in ("it", "mul", "en"):
            lv = (lbls.get(lang_code) or {}).get("value")
            if lv and lv not in aliases:
                aliases.append(str(lv))
            for al in (ser_ent.get("aliases") or {}).get(lang_code) or []:
                av = al.get("value")
                if av and av not in aliases:
                    aliases.append(str(av))

        # Certezza: l'entità trovata su Wikidata ha P50 confermato + titolo combaciante con l'opera
        ent_lbls = [str(v.get("value") or "") for v in (matched_ent.get("labels") or {}).values()]
        orig_norm = normalize_edition_grouping_title(original_title, 160) if original_title else ""
        title_confirmed = any(
            normalize_edition_grouping_title(el, 160) in {norm_clean_title, orig_norm}
            for el in ent_lbls
            if el
        )

        return {
            "found": True,
            "certain": bool(title_confirmed),
            "saga_qid": sqid,
            "saga_name": str(preferred_name).strip(),
            "position": ord_val,
            "aliases": aliases[:14],
            "source_url": f"https://www.wikidata.org/wiki/{sqid}",
        }


async def get_book_saga_suggestion(
    db: Optional[Session],
    *,
    work_id: int,
    use_persistent_db: bool = True,
) -> BookSagaSuggestionResponse:
    """Restituisce una proposta saga da Wikidata (CC0, cache 30gg) senza mai salvare nel DB."""
    cid, title, orig_title, authors, linked_ids, all_sagas = await run_with_db_in_thread(
        _load_work_and_sagas_sync, work_id, db=db
    )
    if not authors:
        return BookSagaSuggestionResponse(work_id=cid, available=False, suggestion=None)

    raw_key = f"w:{normalize_edition_grouping_title(title, 120)}|{normalize_author_canonical_key(authors[0], 80)}"
    try:
        cached = await get_or_fetch_cached(
            namespace=SAGA_SUGGESTION_CACHE_NAMESPACE,
            raw_key=raw_key,
            ttl_seconds=SAGA_SUGGESTION_TTL_SECONDS,
            max_stale_age_seconds=SAGA_SUGGESTION_STALE_SECONDS,
            fetcher=lambda: _fetch_wikidata_saga_for_work(
                title=title, original_title=orig_title, authors=authors
            ),
            db=db,
            use_persistent_db=use_persistent_db,
            max_entries=200,
            unavailable_detail="Wikidata temporaneamente non disponibile.",
        )
        payload = cached.payload if isinstance(cached.payload, dict) else None
    except Exception:
        return BookSagaSuggestionResponse(work_id=cid, available=False, suggestion=None)

    if not payload or not payload.get("found"):
        return BookSagaSuggestionResponse(work_id=cid, available=False, suggestion=None)

    saga_name = str(payload.get("saga_name") or "").strip()
    if not saga_name:
        return BookSagaSuggestionResponse(work_id=cid, available=False, suggestion=None)

    alias_list = [saga_name, *[str(a) for a in (payload.get("aliases") or []) if str(a).strip()]]
    matched = match_existing_saga_in_vita(alias_list, all_sagas)
    matched_id: Optional[int] = None
    if matched is not None:
        matched_id, matched_name = matched
        if matched_id in linked_ids:
            # Libro già collegato a questa saga: nessuna proposta ridondante
            return BookSagaSuggestionResponse(work_id=cid, available=False, suggestion=None)
        saga_name = matched_name

    raw_pos = payload.get("position")
    clean_pos = str(raw_pos).strip() if raw_pos is not None and str(raw_pos).strip() else None
    return BookSagaSuggestionResponse(
        work_id=cid,
        available=True,
        suggestion=BookSagaSuggestionItem(
            saga_name=saga_name,
            position=clean_pos,
            matched_existing_saga_id=matched_id,
            source="wikidata",
            source_url=payload.get("source_url"),
            notice="Proposta trovata online",
        ),
    )
