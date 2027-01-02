"""
Regole generali pure per classificazione date future segnaposto e autori principali delle saghe Libri.
Nessuna eccezione per singole saghe, libri o autori.
"""
from __future__ import annotations

from datetime import date, datetime
from typing import Any, Dict, List, Optional, Sequence, Tuple

from backend.domains.trackers.book_author_identity import are_author_names_compatible


def classify_future_date(
    pub_date_raw: Optional[str],
    pub_year: Optional[int],
    today_rome: date,
) -> Tuple[bool, bool]:
    """
    Ritorna `(has_future_date, is_placeholder_future)` con regola generale senza eccezioni:
    - Date future lontane (>= +2 anni al 1° gennaio o senza giorno preciso, oppure > +3 anni) sono
      considerate date segnaposto (es. `2030-01-01` per libri annunciati da anni): si mostra
      `"In uscita"` senza visualizzare un anno finto.
    """
    cur_yr = today_rome.year
    has_future = False
    is_exact_day = bool(
        pub_date_raw and len(pub_date_raw) == 10 and not pub_date_raw.endswith("-00-00")
    )
    if is_exact_day and pub_date_raw:
        try:
            has_future = datetime.strptime(pub_date_raw, "%Y-%m-%d").date() > today_rome
        except ValueError:
            has_future = bool(pub_year and pub_year > cur_yr)
    elif pub_year is not None:
        has_future = pub_year > cur_yr

    if not has_future:
        return False, False
    is_placeholder = bool(
        (
            pub_year is not None
            and pub_year >= cur_yr + 2
            and (not is_exact_day or (pub_date_raw or "").endswith("-01-01"))
        )
        or (pub_year is not None and pub_year > cur_yr + 3)
    )
    return True, is_placeholder


def collect_core_saga_authors(
    raw_volumes: Sequence[Dict[str, Any]],
    author_hint: Optional[str],
) -> List[str]:
    """Raccoglie gli autori principali della saga (supporta saghe multi-autore e continuazioni)."""
    core: List[str] = []
    if author_hint:
        core.append(author_hint)
    counts: Dict[str, Tuple[str, int]] = {}
    for v in raw_volumes:
        ord_val = v.get("ord")
        is_numbered_main = (
            ord_val is not None
            and float(ord_val) >= 1.0
            and float(ord_val).is_integer()
            and not v.get("is_story_collection")
        )
        v_auths = list(v.get("authors") or ([v["author"]] if v.get("author") else []))
        for a in v_auths:
            key = a.casefold()
            prev = counts.get(key)
            counts[key] = (a, (prev[1] if prev else 0) + (3 if is_numbered_main else 1))
    for _, (disp, weight) in sorted(counts.items(), key=lambda kv: kv[1][1], reverse=True):
        if weight >= 2 and not any(are_author_names_compatible(disp, c) for c in core):
            core.append(disp)
    return core


def normalize_admin_saga_overrides(raw: Any) -> Dict[str, Any]:
    """Normalizza `book_sagas.admin_overrides` in un dizionario deterministico e sicuro."""
    if not isinstance(raw, dict):
        return {
            "hidden_keys": [],
            "hidden_qids": [],
            "position_overrides": {},
            "added_volumes": [],
        }
    hidden_keys = [str(x).strip() for x in (raw.get("hidden_keys") or []) if str(x).strip()]
    hidden_qids = [str(x).strip() for x in (raw.get("hidden_qids") or []) if str(x).strip()]
    pos_raw = raw.get("position_overrides")
    pos_overrides: Dict[str, Optional[str]] = {}
    if isinstance(pos_raw, dict):
        for k, v in pos_raw.items():
            ck = str(k).strip()
            if ck:
                pos_overrides[ck] = str(v).strip() if v is not None and str(v).strip() else None
    added: List[Dict[str, Any]] = []
    for item in (raw.get("added_volumes") or []):
        if isinstance(item, dict) and str(item.get("title") or "").strip():
            added.append(
                {
                    "key": str(item.get("key") or f"manual:{len(added)+1}"),
                    "work_id": item.get("work_id"),
                    "title": str(item["title"]).strip(),
                    "authors": [str(a).strip() for a in (item.get("authors") or []) if str(a).strip()],
                    "position": str(item["position"]).strip() if item.get("position") else None,
                    "published_year": item.get("published_year"),
                }
            )
    return {
        "hidden_keys": sorted(set(hidden_keys)),
        "hidden_qids": sorted(set(hidden_qids)),
        "position_overrides": pos_overrides,
        "added_volumes": added,
    }


def _parse_sort_position(pos: Optional[str]) -> Tuple[int, float]:
    if not pos:
        return (1, 9999.0)
    try:
        return (0, float(str(pos).strip().replace(",", ".")))
    except ValueError:
        return (1, 9999.0)


def is_side_saga_volume(vol: Any) -> bool:
    """True per racconti, prologhi o numeri intermedi/frazionari (`< 1` o decimali come `0.5`, `1.5`)."""
    if getattr(vol, "is_novella_or_prologue", False):
        return True
    pos = getattr(vol, "position", None)
    if pos:
        try:
            pos_val = float(str(pos).strip().replace(",", "."))
            if pos_val < 1.0 or not pos_val.is_integer():
                return True
        except ValueError:
            pass
    return False


def compute_saga_main_progress(
    volumes: Sequence[Any],
    *,
    has_reliable_source: bool,
    planned_total: Optional[int] = None,
) -> Dict[str, Any]:
    """
    Unica regola sul server per totale e avanzamento principale di una saga, condivisa tra
    scheda Libro (`/sagas/full`) e Statistiche (`/stats/authors-sagas`):
    - Conta solo i volumi principali già usciti (esclusi racconti/prologhi/decimali e volumi futuri).
    - Il totale è affidabile (`total_reliable=True`) se la saga ha un elenco noto da fonte
      (`has_reliable_source=True` con almeno un volume principale uscito) oppure un `planned_total > 0`.
    - Se l'elenco è solo locale senza fonte affidabile né totale noto: `total_reliable=False` ("N letti").
    """
    released_main = [
        v for v in volumes if not is_side_saga_volume(v) and not getattr(v, "is_unreleased", False)
    ]
    read_main = [v for v in released_main if getattr(v, "is_read", False)]
    read_count = len(read_main)

    total_reliable = False
    total_main: Optional[int] = None
    if has_reliable_source and len(released_main) > 0:
        total_reliable = True
        total_main = len(released_main)
    elif planned_total is not None and int(planned_total) > 0:
        total_reliable = True
        total_main = max(int(planned_total), len(released_main))

    is_completed = bool(total_reliable and total_main is not None and read_count >= total_main)
    percentage = (
        round(min(100.0, (read_count / total_main) * 100.0), 1)
        if (total_reliable and total_main)
        else None
    )
    next_vol = next(
        (v for v in released_main if not getattr(v, "is_read", False) and not getattr(v, "is_abandoned", False)),
        None,
    ) or next((v for v in released_main if not getattr(v, "is_read", False)), None)

    return {
        "released_main": released_main,
        "read_main": read_main,
        "read_count": read_count,
        "total_volumes": total_main,
        "total_reliable": total_reliable,
        "is_completed": is_completed,
        "percentage": percentage,
        "next_volume": next_vol,
    }


def apply_admin_saga_overrides(
    saga_item: Any,
    raw_overrides: Any,
    *,
    user_books: Sequence[Dict[str, Any]],
    current_work_id: Optional[int],
    match_user_book_fn: Any,
) -> Any:
    """
    Applica le correzioni manuali Admin (`hidden_keys`/`hidden_qids`, `position_overrides`,
    `added_volumes`) come ultimo passo deterministico su una saga (Wikidata o manuale).
    """
    from backend.domains.trackers.book_saga_full_schemas import BookSagaFullVolumeItem

    ov = normalize_admin_saga_overrides(raw_overrides)
    if not any(ov.values()):
        return saga_item

    hidden_keys = set(ov["hidden_keys"])
    hidden_qids = set(ov["hidden_qids"])
    pos_map: Dict[str, Optional[str]] = ov["position_overrides"]

    kept: List[Any] = []
    seen_keys: set[str] = set()
    for vol in saga_item.volumes:
        ikey = vol.item_key
        wkey = f"work:{vol.work_id}" if vol.work_id else None
        if ikey in hidden_keys or (vol.wikidata_qid and vol.wikidata_qid in hidden_qids):
            continue
        if wkey and wkey in hidden_keys:
            continue
        if ikey in pos_map:
            vol.position = pos_map[ikey]
        elif wkey and wkey in pos_map:
            vol.position = pos_map[wkey]
        kept.append(vol)
        seen_keys.add(ikey)
        if wkey:
            seen_keys.add(wkey)

    for av in ov["added_volumes"]:
        akey = str(av["key"])
        if akey in hidden_keys or akey in seen_keys:
            continue
        wid = av.get("work_id")
        if wid and f"work:{wid}" in seen_keys:
            continue
        ub = match_user_book_fn(
            user_books,
            work_id=wid,
            it_title=av["title"],
            en_title=None,
            author_hint=(av["authors"][0] if av["authors"] else None),
        )
        eff_pos = pos_map[akey] if akey in pos_map else av.get("position")
        kept.append(
            BookSagaFullVolumeItem(
                item_key=akey,
                work_id=ub["work_id"] if ub else wid,
                title=av["title"],
                authors=list(av["authors"]),
                position=eff_pos,
                published_year=av.get("published_year"),
                cover_url=ub.get("cover_url") if ub else None,
                cover_source=ub.get("cover_source") if ub else None,
                source="manual_admin",
                in_user_library=bool(ub),
                user_status=ub["status"] if ub else None,
                is_read=bool(ub and ub["is_read"]),
                is_reading=bool(ub and ub["is_reading"]),
                is_abandoned=bool(ub and ub["is_abandoned"]),
                is_current=bool(current_work_id and (wid == current_work_id or (ub and ub["work_id"] == current_work_id))),
            )
        )
        seen_keys.add(akey)

    if pos_map or ov["added_volumes"]:
        kept.sort(key=lambda v: (*_parse_sort_position(v.position), v.published_year or 9999, v.title.casefold()))

    saga_item.volumes = kept
    has_src = bool(getattr(saga_item, "total_reliable", False) or getattr(saga_item, "saga_qid", None))
    prog = compute_saga_main_progress(kept, has_reliable_source=has_src)
    saga_item.total_reliable = prog["total_reliable"]
    saga_item.total_volumes = prog["total_volumes"] if prog["total_reliable"] else len(prog["released_main"])
    saga_item.read_count = prog["read_count"]
    saga_item.in_library_count = sum(1 for v in kept if v.in_user_library)
    return saga_item
