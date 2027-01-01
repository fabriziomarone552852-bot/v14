"""
Servizio Saga completa Libri (Blocco 7B-3-BIS / 7B-4-BIS):
- Solo regole generali valide per tutte le saghe (ZERO eccezioni, QID o elenchi per singole saghe/libri/autori).
- Volumi principali numerati oppure romanzi degli autori principali (supporto multi-autore);
  racconti e libri collegati dopo, solo con edizione italiana confermata.
- Date future segnaposto (es. `2030-01-01`) -> `is_unreleased=True` con `published_year=None` ("In uscita" senza data).
- Elenco identico da qualunque volume lo si apra; libro aperto sempre riconosciuto con spunta e `is_current=True`.
"""
from __future__ import annotations

import asyncio
from datetime import datetime
from typing import Any, Dict, List, Optional, Sequence, Tuple
from zoneinfo import ZoneInfo

from backend.domains.trackers.book_author_identity import (
    are_author_names_compatible,
    canonicalize_authors_list,
)
from backend.domains.trackers.book_enrichment_types import (
    clean_title_for_external_lookup,
    extract_title_lookup_variants,
)
from backend.domains.trackers.book_saga_full_db import (
    load_saga_db_context_sync,
    match_user_book_for_saga,
)
from backend.domains.trackers.book_saga_full_helpers import (
    clean_saga_display_title,
    fetch_batch_saga_covers_it,
    fetch_wikidata_saga_volumes_raw,
    format_ordinal_label,
    is_excluded_saga_volume_title,
    match_candidate_for_volume,
)
from backend.domains.trackers.book_saga_full_rules import (
    classify_future_date as _classify_future_date,
    collect_core_saga_authors as _collect_core_saga_authors,
)
from backend.domains.trackers.book_saga_full_schemas import (
    BookSagaFullItem,
    BookSagaFullResponse,
    BookSagaFullVolumeItem,
)
from backend.domains.trackers.book_saga_order_check import normalize_saga_match_key
from backend.domains.trackers.book_saga_suggestion_service import (
    fetch_or_cached_wikidata_saga_payload,
)
from backend.domains.trackers.book_text_utils import normalize_edition_grouping_title

ROME_TZ = ZoneInfo("Europe/Rome")


def _norm_clean(t: Optional[str]) -> str:
    if not t:
        return ""
    return normalize_edition_grouping_title(clean_title_for_external_lookup(t) or t, 160)


def _build_full_saga_from_wikidata(
    *,
    saga_id: Optional[int],
    saga_qid: str,
    saga_name: str,
    source_url: Optional[str],
    raw_volumes: Sequence[Dict[str, Any]],
    order_consistent: bool,
    enrich_candidates: Sequence[Dict[str, Any]],
    db_volumes: Sequence[Dict[str, Any]],
    user_books: Sequence[Dict[str, Any]],
    current_work_id: Optional[int],
    current_title: str,
    current_original_title: Optional[str] = None,
    author_hint: Optional[str],
) -> BookSagaFullItem:
    today_rome = datetime.now(ROME_TZ).date()
    current_year = today_rome.year
    cur_norms = {
        normalize_edition_grouping_title(v, 160)
        for v in extract_title_lookup_variants(current_title, current_original_title)
        if normalize_edition_grouping_title(v, 160)
    }
    cur_user_book = (
        next((ub for ub in user_books if ub["work_id"] == current_work_id), None)
        if current_work_id
        else None
    )
    volumes: List[BookSagaFullVolumeItem] = []
    seen_work_ids: set[int] = set()
    seen_title_keys: set[str] = set()

    core_authors = _collect_core_saga_authors(raw_volumes, author_hint)
    numbered_main_count = sum(
        1
        for v in raw_volumes
        if v.get("ord") is not None
        and float(v["ord"]) >= 1.0
        and float(v["ord"]).is_integer()
        and not v.get("is_story_collection")
    )

    def _sort_key(v: Dict[str, Any]) -> Tuple[int, float, int, str]:
        ord_val = v.get("ord")
        yr = v.get("pub_year") or 9999
        lbl = str(v.get("it_label") or v.get("en_label") or "")
        is_side = bool(v.get("is_story_collection")) or (
            ord_val is not None and (ord_val < 1.0 or not float(ord_val).is_integer())
        ) or (numbered_main_count >= 2 and ord_val is None)
        if not is_side:
            if order_consistent and ord_val is not None:
                return (0, float(ord_val), yr, lbl.lower())
            return (0, float(yr), yr, lbl.lower())
        return (1, float(yr), yr, lbl.lower())

    for v in sorted(raw_volumes, key=_sort_key):
        it_label = clean_saga_display_title(v.get("it_label")) or None
        en_label = clean_saga_display_title(v.get("en_label")) or None
        ord_val = v.get("ord")
        pub_year = v.get("pub_year")
        pub_date_raw = v.get("pub_date")
        vol_authors = list(v.get("authors") or ([v["author"]] if v.get("author") else []))
        vol_author = vol_authors[0] if vol_authors else None
        is_story_col = bool(v.get("is_story_collection"))
        is_novel_flag = v.get("is_novel")  # None nei mock vecchi, bool nei dati Wikidata live
        is_novella = is_story_col or (ord_val is not None and (ord_val < 1.0 or not float(ord_val).is_integer()))
        is_unnumbered_side = numbered_main_count >= 2 and ord_val is None

        # Escludi opere di autori chiaramente estranei agli autori principali della saga
        if core_authors and vol_authors:
            if not any(are_author_names_compatible(va, ca) for va in vol_authors for ca in core_authors):
                continue
        if is_unnumbered_side and core_authors and not vol_authors:
            continue

        cand = match_candidate_for_volume(
            it_label=it_label,
            en_label=en_label,
            author_hint=vol_author or author_hint,
            candidates=enrich_candidates,
        )
        cand_is_it = bool(cand and str(cand.get("language") or "").lower().startswith("it"))

        target_norms = {n for n in (_norm_clean(it_label), _norm_clean(en_label), _norm_clean(cand.get("title") if cand else None)) if n}
        db_match = next(
            (dv for dv in db_volumes if (_norm_clean(dv.get("title")) in target_norms or _norm_clean(dv.get("original_title")) in target_norms)),
            None,
        )

        has_future_date, is_placeholder_future = _classify_future_date(pub_date_raw, pub_year, today_rome)

        # In una saga numerata: voci non numerate che non sono romanzi/racconti (es. guide/volumi accessori) vanno scartate
        if is_unnumbered_side and is_novel_flag is False and not is_story_col and not db_match and not has_future_date:
            continue
        # Racconti/prologhi/collegati secondari inclusi SOLO con edizione italiana reale (o volume futuro noto IT)
        if (is_novella or is_unnumbered_side) and not (
            cand_is_it or db_match or (is_story_col and it_label) or (has_future_date and it_label)
        ):
            continue
        # Serie senza numerazione: nel dubbio scarta voci prive sia di anno sia di edizione IT confermata
        if numbered_main_count < 2 and pub_year is None and not cand_is_it and not db_match:
            continue
        # Senza etichetta IT né edizione IT, ammessi solo volumi principali numerati
        if not it_label and not cand_is_it and not db_match and (ord_val is None or is_novella):
            continue

        has_distinct_it_label = bool(it_label and (not en_label or it_label.casefold() != en_label.casefold()))
        cand_clean_title = clean_saga_display_title(cand.get("title")) if cand else ""
        display_title = (
            (it_label if has_distinct_it_label else None)
            or (cand_clean_title if cand_is_it and cand_clean_title else None)
            or it_label
            or cand_clean_title
            or en_label
            or ""
        ).strip()
        if not display_title or is_excluded_saga_volume_title(display_title):
            continue

        ub_match = match_user_book_for_saga(
            user_books,
            work_id=db_match["work_id"] if db_match else None,
            it_title=display_title,
            en_title=en_label,
            author_hint=vol_author or author_hint,
            isbn_13=cand.get("isbn_13") if cand else None,
            apple_track_id=cand.get("apple_track_id") if cand else None,
            openlibrary_work_id=cand.get("openlibrary_work_id") if cand else None,
        )
        resolved_wid = (ub_match["work_id"] if ub_match else None) or (db_match["work_id"] if db_match else None)
        t_key = _norm_clean(display_title)
        if (resolved_wid and resolved_wid in seen_work_ids) or (t_key and t_key in seen_title_keys):
            continue
        if resolved_wid:
            seen_work_ids.add(resolved_wid)
        if t_key:
            seen_title_keys.add(t_key)

        authors_list = (
            (ub_match.get("authors") if ub_match else None)
            or (db_match.get("authors") if db_match else None)
            or (cand.get("authors") if cand else None)
            or canonicalize_authors_list(vol_authors or ([author_hint] if author_hint else []))
        )
        cover_url = (
            (ub_match.get("cover_url") if ub_match else None)
            or (db_match.get("cover_url") if db_match else None)
            or (cand.get("cover_url") if cand else None)
        )
        cover_src = (
            (ub_match.get("cover_source") if ub_match else None)
            or (db_match.get("cover_source") if db_match else None)
            or (cand.get("cover_source") if cand else None)
        )
        vol_norms = {
            normalize_edition_grouping_title(ev, 160)
            for raw_l in (display_title, en_label, it_label)
            if raw_l
            for ev in extract_title_lookup_variants(raw_l)
            if normalize_edition_grouping_title(ev, 160)
        }
        is_current = bool(
            (current_work_id and resolved_wid == current_work_id)
            or (cur_norms and (cur_norms & vol_norms))
        )
        if is_current and ub_match is None and cur_user_book is not None:
            ub_match = cur_user_book
            resolved_wid = cur_user_book["work_id"]
            if resolved_wid:
                seen_work_ids.add(resolved_wid)
            cover_url = cur_user_book.get("cover_url") or cover_url
            cover_src = cur_user_book.get("cover_source") or cover_src
        is_unreleased = bool(has_future_date and not cand and not db_match and not ub_match)
        # Date future segnaposto (es. 2030-01-01): mostra "In uscita" SENZA mostrare un anno finto
        display_pub_year = None if (is_unreleased and is_placeholder_future) else pub_year
        pos_label = format_ordinal_label(ord_val) if (order_consistent and ord_val is not None) else None

        volumes.append(
            BookSagaFullVolumeItem(
                item_key=f"wd:{v['qid']}", wikidata_qid=v["qid"], work_id=resolved_wid,
                title=display_title, original_title=en_label if en_label and en_label != display_title else None,
                authors=list(authors_list or []), position=pos_label, published_year=display_pub_year,
                is_unreleased=is_unreleased, is_novella_or_prologue=is_novella,
                cover_url=cover_url, cover_source=cover_src,
                isbn_13=(ub_match.get("isbn_13") if ub_match else None) or (cand.get("isbn_13") if cand else None),
                apple_track_id=(ub_match.get("apple_track_id") if ub_match else None) or (cand.get("apple_track_id") if cand else None),
                openlibrary_work_id=(ub_match.get("openlibrary_work_id") if ub_match else None) or (cand.get("openlibrary_work_id") if cand else None),
                source=str(cand.get("source") or "wikidata") if cand else "wikidata",
                source_url=(cand.get("source_url") if cand else None) or f"https://www.wikidata.org/wiki/{v['qid']}",
                in_user_library=bool(ub_match), user_status=ub_match["status"] if ub_match else None,
                is_read=bool(ub_match and ub_match["is_read"]),
                is_reading=bool(ub_match and ub_match["is_reading"]),
                is_abandoned=bool(ub_match and ub_match["is_abandoned"]),
                is_current=is_current,
            )
        )

    for dv in db_volumes:
        wid = dv["work_id"]
        t_key = _norm_clean(dv.get("title"))
        if wid in seen_work_ids or (t_key and t_key in seen_title_keys):
            continue
        ub_match = match_user_book_for_saga(
            user_books, work_id=wid, it_title=dv.get("title"), en_title=dv.get("original_title"), author_hint=author_hint,
        )
        volumes.append(
            BookSagaFullVolumeItem(
                item_key=f"work:{wid}", work_id=wid, title=dv["title"], original_title=dv.get("original_title"),
                authors=list(dv.get("authors") or []), position=dv.get("position") if order_consistent else None,
                published_year=dv.get("published_year"),
                is_unreleased=bool(dv.get("published_year") and dv["published_year"] > current_year and not ub_match),
                cover_url=(ub_match.get("cover_url") if ub_match else None) or dv.get("cover_url"),
                cover_source=(ub_match.get("cover_source") if ub_match else None) or dv.get("cover_source"),
                isbn_13=dv.get("isbn_13"), source="vita_catalog", in_user_library=bool(ub_match),
                user_status=ub_match["status"] if ub_match else None,
                is_read=bool(ub_match and ub_match["is_read"]),
                is_reading=bool(ub_match and ub_match["is_reading"]),
                is_abandoned=bool(ub_match and ub_match["is_abandoned"]),
                is_current=bool(current_work_id and wid == current_work_id),
            )
        )

    return BookSagaFullItem(
        saga_id=saga_id, saga_qid=saga_qid, name=saga_name, source_url=source_url,
        order_is_uncertain=not order_consistent, source_unavailable=False,
        total_volumes=len(volumes), read_count=sum(1 for v in volumes if v.is_read),
        in_library_count=sum(1 for v in volumes if v.in_user_library), volumes=volumes,
    )


async def get_full_sagas_for_book(
    *,
    user_id: int,
    work_id: Optional[int] = None,
    title: Optional[str] = None,
    author: Optional[str] = None,
    original_title: Optional[str] = None,
) -> BookSagaFullResponse:
    """Restituisce tutte le saghe complete (DB + Wikidata/Apple/OL) identiche da qualunque volume."""
    ctx = await asyncio.to_thread(
        load_saga_db_context_sync,
        user_id=user_id, work_id=work_id, title=title, author=author, original_title=original_title,
    )
    eff_title = ctx["title"]
    eff_orig = ctx["original_title"]
    eff_authors: List[str] = ctx["authors"]
    author_hint = eff_authors[0] if eff_authors else None
    linked_sagas: List[Dict[str, Any]] = ctx["linked_sagas"]
    user_books: List[Dict[str, Any]] = ctx["user_books"]
    canonical_wid: Optional[int] = ctx["canonical_work_id"]

    wd_payload: Optional[Dict[str, Any]] = None
    source_unavailable = False
    if eff_title:
        wd_payload = await fetch_or_cached_wikidata_saga_payload(
            title=eff_title, original_title=eff_orig, authors=eff_authors, db=None, use_persistent_db=False,
        )
    # Se il libro è già collegato in DB a una saga ma la sua singola ricerca Wikidata non l'ha risolta,
    # risolviamo il `saga_qid` da un altro volume della stessa saga DB così l'elenco resta identico da ogni volume!
    if (not wd_payload or not wd_payload.get("saga_qid")) and linked_sagas:
        for ls in linked_sagas:
            for dv in (ls.get("db_volumes") or [])[:3]:
                if canonical_wid and dv.get("work_id") == canonical_wid:
                    continue
                sib_p = await fetch_or_cached_wikidata_saga_payload(
                    title=dv["title"], original_title=dv.get("original_title"),
                    authors=dv.get("authors") or eff_authors, db=None, use_persistent_db=False,
                )
                if sib_p and sib_p.get("found") and sib_p.get("saga_qid"):
                    wd_payload = sib_p
                    break
            if wd_payload and wd_payload.get("saga_qid"):
                break

    result_sagas: List[BookSagaFullItem] = []
    matched_db_saga_ids: set[int] = set()

    if wd_payload and wd_payload.get("found") and wd_payload.get("saga_qid"):
        saga_qid = str(wd_payload["saga_qid"])
        saga_name = str(wd_payload.get("saga_name") or "").strip()
        aliases = [str(a) for a in (wd_payload.get("aliases") or []) if str(a).strip()]
        aliases_norm = {normalize_saga_match_key(n) for n in [saga_name, *aliases] if normalize_saga_match_key(n)}

        linked_match = next(
            (s for s in linked_sagas if normalize_saga_match_key(s["name"]) in aliases_norm),
            linked_sagas[0] if len(linked_sagas) == 1 else None,
        )
        if linked_match:
            matched_db_saga_ids.add(int(linked_match["saga_id"]))

        raw_vols, wd_down = await fetch_wikidata_saga_volumes_raw(saga_qid, db=None, use_persistent_db=True)
        if wd_down or raw_vols is None:
            source_unavailable = True
        elif len(raw_vols) >= 2:
            order_consistent = all(bool(v.get("order_consistent", True)) for v in raw_vols) and bool(
                wd_payload.get("order_consistent", True)
            )
            canonical_core = _collect_core_saga_authors(raw_vols, None)
            batch_author = canonical_core[0] if canonical_core else author_hint
            enrich_items = await fetch_batch_saga_covers_it(
                saga_name, batch_author, db=None, use_persistent_db=True,
            )
            full_item = _build_full_saga_from_wikidata(
                saga_id=int(linked_match["saga_id"]) if linked_match else None,
                saga_qid=saga_qid,
                saga_name=(linked_match["name"] if linked_match else saga_name) or saga_name,
                source_url=wd_payload.get("source_url"),
                raw_volumes=raw_vols,
                order_consistent=order_consistent,
                enrich_candidates=enrich_items,
                db_volumes=linked_match["db_volumes"] if linked_match else [],
                user_books=user_books,
                current_work_id=canonical_wid,
                current_title=eff_title,
                current_original_title=eff_orig,
                author_hint=author_hint,
            )
            if len(full_item.volumes) >= 2:
                result_sagas.append(full_item)

    for ls in linked_sagas:
        sid = int(ls["saga_id"])
        if sid in matched_db_saga_ids and not source_unavailable:
            continue
        db_vols = ls["db_volumes"]
        if len(db_vols) < 2 and not source_unavailable:
            continue
        items = []
        for dv in db_vols:
            ub = match_user_book_for_saga(
                user_books, work_id=dv["work_id"], it_title=dv["title"],
                en_title=dv.get("original_title"), author_hint=author_hint,
            )
            items.append(
                BookSagaFullVolumeItem(
                    item_key=f"work:{dv['work_id']}", work_id=dv["work_id"], title=dv["title"],
                    original_title=dv.get("original_title"), authors=list(dv.get("authors") or []),
                    position=dv.get("position"), published_year=dv.get("published_year"),
                    cover_url=(ub.get("cover_url") if ub else None) or dv.get("cover_url"),
                    cover_source=(ub.get("cover_source") if ub else None) or dv.get("cover_source"),
                    isbn_13=dv.get("isbn_13"), source="vita_catalog", in_user_library=bool(ub),
                    user_status=ub["status"] if ub else None,
                    is_read=bool(ub and ub["is_read"]), is_reading=bool(ub and ub["is_reading"]),
                    is_abandoned=bool(ub and ub["is_abandoned"]),
                    is_current=bool(canonical_wid and dv["work_id"] == canonical_wid),
                )
            )
        if items:
            result_sagas.append(
                BookSagaFullItem(
                    saga_id=sid, name=ls["name"], source_unavailable=source_unavailable,
                    total_volumes=len(items), read_count=sum(1 for x in items if x.is_read),
                    in_library_count=sum(1 for x in items if x.in_user_library), volumes=items,
                )
            )

    return BookSagaFullResponse(sagas=result_sagas, source_unavailable=source_unavailable)
