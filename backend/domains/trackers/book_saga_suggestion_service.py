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
from backend.domains.trackers.book_enrichment_types import (
    clean_title_for_external_lookup,
    extract_title_lookup_variants,
    is_boxset_or_collection_title,
    is_comic_or_adaptation_title,
)
from backend.domains.trackers.book_provider_runtime import (
    PROVIDER_HTTP_TIMEOUT,
    acquire_book_http_client,
    get_wikimedia_user_agent,
)
from backend.domains.trackers.book_saga_models import BookSaga, BookWorkSaga
from backend.domains.trackers.book_saga_order_check import (
    extract_wikidata_pub_year_from_claims,
    fetch_wikidata_saga_publication_order_check,
    match_existing_saga_in_vita,
    normalize_saga_match_key,
)
from backend.domains.trackers.book_sessions_cursor_service import resolve_canonical_work_sync
from backend.domains.trackers.book_text_utils import (
    normalize_author_canonical_key,
    normalize_book_text,
    normalize_edition_grouping_title,
)
from backend.domains.trackers.book_work_models import BookWork

logger = logging.getLogger(__name__)

WIKIDATA_API_URL = "https://www.wikidata.org/w/api.php"
SAGA_SUGGESTION_CACHE_NAMESPACE = "book_saga_suggestion_wikidata_v4"
SAGA_SUGGESTION_TTL_SECONDS = 30 * 24 * 3600.0
SAGA_SUGGESTION_STALE_SECONDS = 60 * 24 * 3600.0
_ITWIKI_DISAMBIG_RE = re.compile(r"\s*\([^)]*\)\s*$")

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

    if is_boxset_or_collection_title(title) or is_comic_or_adaptation_title(title):
        return {"found": False}

    # Varianti pulite: titolo ripulito da suffissi + eventuale titolo dopo "<Saga> - 1. <Titolo>" + titolo originale
    title_variants = extract_title_lookup_variants(title, original_title)
    if not title_variants:
        return {"found": False}
    target_norms = {normalize_edition_grouping_title(v, 160) for v in title_variants if normalize_edition_grouping_title(v, 160)}

    async with acquire_book_http_client() as client:
        qids: List[str] = []
        search_terms: List[Tuple[str, str]] = []
        for idx_v, tv in enumerate(title_variants[:3]):
            lang = "en" if (original_title and normalize_book_text(tv, 160) == normalize_book_text(original_title, 160) and idx_v > 0) else "it"
            search_terms.append((tv, lang))
        for term, lang in search_terms:
            resp = await client.get(
                WIKIDATA_API_URL,
                params={"action": "wbsearchentities", "search": term, "language": lang, "limit": 10, "format": "json"},
                headers={"User-Agent": ua},
                timeout=PROVIDER_HTTP_TIMEOUT,
            )
            if resp.status_code != 200:
                logger.warning("[Books][Wikidata] Ricerca saga rifiutata da Wikidata (HTTP %s).", resp.status_code)
                raise RuntimeError(f"Wikidata HTTP {resp.status_code}")
            for hit in resp.json().get("search") or []:
                qid = hit.get("id")
                if qid and qid not in qids:
                    qids.append(qid)
        # Fallback generale full-text su Wikidata quando la label inizia con il nome della collana
        # (wbsearchentities cerca solo per prefisso, mentre list=search trova anche sottotitoli/varianti)
        if not qids:
            for term in title_variants[:2]:
                r_ft = await client.get(
                    WIKIDATA_API_URL,
                    params={"action": "query", "list": "search", "srsearch": term, "srnamespace": 0, "srlimit": 8, "format": "json"},
                    headers={"User-Agent": ua},
                    timeout=PROVIDER_HTTP_TIMEOUT,
                )
                if r_ft.status_code == 200:
                    for hit in ((r_ft.json().get("query") or {}).get("search") or []):
                        qid = hit.get("title")
                        if isinstance(qid, str) and re.match(r"^Q\d+$", qid) and qid not in qids:
                            qids.append(qid)
                if qids:
                    break
        if not qids:
            return {"found": False}

        r_ent = await client.get(
            WIKIDATA_API_URL,
            params={"action": "wbgetentities", "ids": "|".join(qids[:12]), "props": "claims|labels|aliases|sitelinks", "languages": "it|mul|en", "format": "json"},
            headers={"User-Agent": ua}, timeout=PROVIDER_HTTP_TIMEOUT,
        )
        if r_ent.status_code != 200:
            raise RuntimeError(f"Wikidata HTTP {r_ent.status_code}")
        entities = r_ent.json().get("entities") or {}

        author_qids: Set[str] = set()
        candidates: List[Tuple[str, Dict[str, Any], List[str]]] = []
        for qid in qids[:12]:
            ent = entities.get(qid) or {}
            a_ids = [
                val["id"] for st in ((ent.get("claims") or {}).get("P50") or [])
                if isinstance((val := ((st.get("mainsnak") or {}).get("datavalue") or {}).get("value")), dict) and val.get("id")
            ]
            if a_ids:
                author_qids.update(a_ids)
                candidates.append((qid, ent, a_ids))
        if not candidates:
            return {"found": False}

        r_auth = await client.get(
            WIKIDATA_API_URL,
            params={"action": "wbgetentities", "ids": "|".join(list(author_qids)[:20]), "props": "labels", "languages": "it|mul|en", "format": "json"},
            headers={"User-Agent": ua}, timeout=PROVIDER_HTTP_TIMEOUT,
        )
        if r_auth.status_code != 200:
            raise RuntimeError(f"Wikidata HTTP {r_auth.status_code}")
        auth_ents = r_auth.json().get("entities") or {}

        matched_ent: Optional[Dict[str, Any]] = None
        matched_qid: Optional[str] = None
        fallback_ent: Optional[Dict[str, Any]] = None
        fallback_qid: Optional[str] = None
        for qid, ent, a_ids in candidates:
            author_ok = False
            for aid in a_ids:
                lbls = (auth_ents.get(aid) or {}).get("labels") or {}
                for lobj in lbls.values():
                    val_str = str(lobj.get("value") or "")
                    akey = normalize_author_canonical_key(val_str, 120)
                    if akey in author_keys or any(are_author_names_compatible(val_str, a) for a in authors):
                        author_ok = True
                        break
                if author_ok:
                    break
            if not author_ok:
                continue
            if fallback_ent is None:
                fallback_ent = ent
                fallback_qid = qid
            if (ent.get("claims") or {}).get("P179"):
                matched_ent = ent
                matched_qid = qid
                break
        if matched_ent is None:
            matched_ent = fallback_ent
            matched_qid = fallback_qid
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
        it_aliases = [
            str(al.get("value") or "").strip()
            for al in ((ser_ent.get("aliases") or {}).get("it") or [])
            if str(al.get("value") or "").strip()
        ]
        # Nome italiano della saga con regola generale: label IT > titolo Wikipedia IT > alias IT > mul > EN
        preferred_name = (
            (lbls.get("it") or {}).get("value")
            or itwiki_clean
            or (it_aliases[0] if it_aliases else None)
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

        # Verifica coerenza ordine di pubblicazione (es. "Fondazione": P1545=3 è cronologia interna, non pubblicazione!)
        book_pub_year = extract_wikidata_pub_year_from_claims(matched_ent.get("claims"))
        order_consistent = await fetch_wikidata_saga_publication_order_check(
            client,
            ua=ua,
            saga_qid=sqid,
            book_qid=matched_qid,
            cur_pos=ord_val,
            book_pub_year=book_pub_year,
        )
        effective_pos = ord_val if order_consistent else None

        # Certezza: l'entità trovata su Wikidata ha P50 confermato + titolo combaciante (label/alias/itwiki) + ordine coerente
        ent_names: List[str] = [
            _ITWIKI_DISAMBIG_RE.sub("", str(v.get("value") or "")).strip()
            for v in (matched_ent.get("labels") or {}).values()
        ]
        for lang_al in (matched_ent.get("aliases") or {}).values():
            for al in lang_al or []:
                if al.get("value"):
                    ent_names.append(_ITWIKI_DISAMBIG_RE.sub("", str(al["value"])).strip())
        for sl_key in ("itwiki", "enwiki"):
            sl_t = ((matched_ent.get("sitelinks") or {}).get(sl_key) or {}).get("title")
            if sl_t:
                ent_names.append(_ITWIKI_DISAMBIG_RE.sub("", str(sl_t)).strip())
        ent_variants = {
            normalize_edition_grouping_title(ev, 160)
            for el in ent_names
            if el
            for ev in extract_title_lookup_variants(el)
            if normalize_edition_grouping_title(ev, 160)
        }
        title_confirmed = bool(target_norms & ent_variants)

        return {
            "found": True,
            "certain": bool(title_confirmed and order_consistent),
            "order_consistent": bool(order_consistent),
            "saga_qid": sqid,
            "saga_name": str(preferred_name).strip(),
            "position": effective_pos,
            "aliases": aliases[:14],
            "source_url": f"https://www.wikidata.org/wiki/{sqid}",
        }


async def fetch_or_cached_wikidata_saga_payload(
    *,
    title: str,
    original_title: Optional[str],
    authors: Sequence[str],
    db: Optional[Session] = None,
    use_persistent_db: bool = True,
) -> Optional[Dict[str, Any]]:
    """Ritorna il payload Wikidata saga (da cache 30gg o fetch live, mai eccezioni verso chiamante)."""
    if not authors:
        return {"found": False}
    clean_t = clean_title_for_external_lookup(title) or title
    raw_key = f"w:{normalize_edition_grouping_title(clean_t, 120)}|{normalize_author_canonical_key(authors[0], 80)}"
    try:
        cached = await get_or_fetch_cached(
            namespace=SAGA_SUGGESTION_CACHE_NAMESPACE,
            raw_key=raw_key,
            ttl_seconds=SAGA_SUGGESTION_TTL_SECONDS,
            max_stale_age_seconds=SAGA_SUGGESTION_STALE_SECONDS,
            fetcher=lambda: _fetch_wikidata_saga_for_work(
                title=clean_t, original_title=original_title, authors=authors
            ),
            db=db,
            use_persistent_db=use_persistent_db,
            max_entries=200,
            unavailable_detail="Wikidata temporaneamente non disponibile.",
        )
        return cached.payload if isinstance(cached.payload, dict) else None
    except Exception:
        # None indica errore transitorio (rete/timeout/HTTP): il chiamante non brucerà il throttle di 30gg
        return None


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

    payload = await fetch_or_cached_wikidata_saga_payload(
        title=title, original_title=orig_title, authors=authors, db=db, use_persistent_db=use_persistent_db
    )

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

    order_ok = bool(payload.get("order_consistent", True))
    raw_pos = payload.get("position") if order_ok else None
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
            notice=(
                "Proposta trovata online"
                if order_ok
                else "Proposta trovata online (verifica il numero del volume)"
            ),
        ),
    )
