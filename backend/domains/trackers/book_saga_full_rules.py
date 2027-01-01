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
