"""
Raggruppamento SOLO VISIVO della ricerca Libri e fusione stabile con `/search/complete` (v15.10.0).

Garanzie:
- Chiave di gruppo stabile (`group_key`) tra `/search` e `/search/complete`:
  `visual_group_key(title, authors)` per titoli validi, oppure `isbn13:<isbn>` solo per titoli segnaposto.
- Stesso `ISBN-13` = UN SOLO gruppo anche con titoli diversi tra fonti; ogni gruppo espone `isbn_13s`.
- Scarta segnaposto ("Titulo", "Autor", vuoti) preferendo la fonte più completa e Vita per prima.
- `merge_search_completion_groups`: unisce i risultati di `/search/complete` ai gruppi già mostrati
  senza MAI far sparire o spostare nessun gruppo già renderizzato (nemmeno quando un nuovo risultato
  collega per ISBN-13 due gruppi già mostrati a schermo!).
"""
from __future__ import annotations

from copy import deepcopy
from typing import Any, Dict, List, Optional, Sequence, Set, Tuple

from backend.domains.trackers.book_author_identity import (
    are_author_names_compatible,
    canonicalize_authors_list,
    pick_preferred_author_display,
)
from backend.domains.trackers.book_schemas import BookSearchResult
from backend.domains.trackers.book_text_utils import (
    extract_primary_author_norm,
    normalize_book_text,
    normalize_edition_grouping_title,
    visual_group_key,
)

IN_VITA_BADGE = "Già presente in Vita"

_PLACEHOLDER_TITLES = frozenset(
    {"", "titulo", "title", "untitled", "senza titolo", "unknown", "unknown title", "n a", "none", "null", "book", "libro", "test"}
)
_PLACEHOLDER_AUTHORS = frozenset(
    {"", "autor", "author", "unknown", "unknown author", "autore sconosciuto", "anonimo", "anonymous", "n a", "none", "null", "aa vv"}
)


def is_placeholder_title(title: Optional[str]) -> bool:
    return normalize_book_text(title, 100) in _PLACEHOLDER_TITLES


def is_placeholder_author(author: Optional[str]) -> bool:
    return normalize_book_text(author, 100) in _PLACEHOLDER_AUTHORS


def clean_authors_non_placeholder(authors: Sequence[str]) -> List[str]:
    raw = [a.strip() for a in authors if a and a.strip() and not is_placeholder_author(a)]
    return canonicalize_authors_list(raw)


def _is_edition_decorated_title(title: str) -> bool:
    norm_full = normalize_book_text(title, 200)
    norm_clean = normalize_edition_grouping_title(title, 200)
    return bool(norm_clean and norm_full != norm_clean)


def metadata_completeness_score(item: BookSearchResult) -> int:
    score = 0
    if not is_placeholder_title(item.title):
        score += 100
    if clean_authors_non_placeholder(item.authors):
        score += 30
    if item.source == "vita_catalog":
        score += 40
    if item.overview:
        score += 15
    if item.publisher:
        score += 10
    if item.page_count and item.page_count > 0:
        score += 10
    if item.runtime_cover_url or item.cover_url:
        score += 10
    if (item.language or "").lower().startswith("it"):
        score += 5
    return score


def pick_group_display_meta(members: Sequence[BookSearchResult]) -> Tuple[str, List[str]]:
    ranked = sorted(
        members,
        key=lambda m: (
            0 if _is_edition_decorated_title(m.title or "") else 1,
            metadata_completeness_score(m),
        ),
        reverse=True,
    )
    display_title = next(
        (m.title.strip() for m in ranked if m.title and not is_placeholder_title(m.title)),
        ranked[0].title.strip() if ranked else "",
    )
    all_authors: List[str] = []
    for m in ranked:
        cleaned = clean_authors_non_placeholder(m.authors)
        if cleaned:
            if not all_authors:
                all_authors = list(cleaned)
            else:
                primary = pick_preferred_author_display([all_authors[0], cleaned[0]])
                if primary:
                    all_authors[0] = primary
    return display_title, canonicalize_authors_list(all_authors)


def stable_item_group_key(item: BookSearchResult) -> str:
    """Chiave di gruppo deterministica condivisa fra `/search` e `/search/complete`."""
    if item.isbn_13 and is_placeholder_title(item.title):
        return f"isbn13:{item.isbn_13}"
    return visual_group_key(item.title, item.authors)


def _find_compatible_group_key(
    entry: BookSearchResult,
    grouped_items: Dict[str, List[BookSearchResult]],
    title_index: Dict[str, List[str]],
) -> Optional[str]:
    """Trova un gruppo già aperto con lo stesso titolo pulito e un autore compatibile (es. Tolkien completo vs iniziali)."""
    t_norm = normalize_edition_grouping_title(entry.title, max_bytes=200)
    if not t_norm or is_placeholder_title(entry.title):
        return None
    entry_authors = clean_authors_non_placeholder(entry.authors)
    if not entry_authors:
        return None
    for cand_gk in title_index.get(t_norm, ()):
        members = grouped_items.get(cand_gk) or []
        for m in members:
            m_authors = clean_authors_non_placeholder(m.authors)
            if m_authors and are_author_names_compatible(entry_authors[0], m_authors[0]):
                return cand_gk
    return None


def _edition_preferred_rank(item: BookSearchResult) -> Tuple[int, int, int, int, int, int, int]:
    """Ordine coerente con `pickPreferredEdition`: IT carta con pagine > IT eBook con pagine > IT altre > esteri."""
    is_it = 1 if (item.language or "").strip().lower().startswith("it") else 0
    fmt = (item.format or "").strip().lower()
    has_pages = item.page_count is not None and item.page_count > 0
    if has_pages and fmt == "paper":
        format_pages_tier = 3
    elif has_pages and fmt == "ebook":
        format_pages_tier = 2
    elif has_pages:
        format_pages_tier = 1
    else:
        format_pages_tier = 0
    has_pub = 1 if (item.publisher and item.publisher.strip()) else 0
    has_isbn = 1 if (item.isbn_13 or item.isbn_10) else 0
    is_paper = 1 if fmt == "paper" else 0
    has_cover = 1 if (item.cover_url or item.runtime_cover_url) else 0
    is_vita = 1 if item.source == "vita_catalog" else 0
    return (is_it, format_pages_tier, has_pub, has_isbn, is_paper, has_cover, is_vita)


def _propagate_same_isbn_edition_fields(members: Sequence[BookSearchResult]) -> None:
    """
    Completa `page_count`, `publisher` e `published_year` SOLO fra record con lo STESSO ISBN-13 esatto
    nello stesso gruppo (mai copiando pagine o dati da un'edizione diversa).
    """
    by_isbn: Dict[str, List[BookSearchResult]] = {}
    for m in members:
        if m.isbn_13:
            by_isbn.setdefault(m.isbn_13, []).append(m)
    for bucket in by_isbn.values():
        if len(bucket) < 2:
            continue
        best_pages = next((m.page_count for m in bucket if m.page_count and m.page_count > 0), None)
        best_pub = next((m.publisher for m in bucket if m.publisher and m.publisher.strip()), None)
        best_year = next((m.published_year for m in bucket if m.published_year), None)
        for m in bucket:
            if (not m.page_count or m.page_count <= 0) and best_pages and (m.format or "").lower() != "audiobook":
                m.page_count = best_pages
            if not (m.publisher and m.publisher.strip()) and best_pub:
                m.publisher = best_pub
            if not m.published_year and best_year:
                m.published_year = best_year


def _enrich_local_member_from_siblings(ordered_members: Sequence[BookSearchResult]) -> None:
    """
    Un'Opera nel catalogo comune (non nella libreria personale) unita a edizioni online nello stesso gruppo
    non deve mai avere dati peggiori delle fonti esterne (copertina, trama, generi, pagine, editore, anno).
    """
    if len(ordered_members) < 2:
        return
    best_cover = next(
        (
            (m.cover_url or m.runtime_cover_url, m.cover_source)
            for m in ordered_members
            if m.source != "vita_catalog" and (m.cover_url or m.runtime_cover_url)
        ),
        (None, None),
    )
    best_overview = next(
        ((m.overview, m.overview_source) for m in ordered_members if m.overview and m.source != "google_books"),
        (None, None),
    )
    best_genres = next((m.genres for m in ordered_members if m.genres), None)
    for m in ordered_members:
        if m.source != "vita_catalog":
            continue
        if not (m.cover_url or m.runtime_cover_url) and best_cover[0]:
            m.runtime_cover_url = best_cover[0]
            if best_cover[1] and best_cover[1] not in ("google_books_runtime", "google_books_no_cover"):
                m.cover_url = best_cover[0]
                m.cover_source = best_cover[1]
        if not m.overview and best_overview[0]:
            m.overview = best_overview[0]
            m.overview_source = best_overview[1]
        if not m.genres and best_genres:
            m.genres = best_genres


def build_visual_groups_payload(
    local_results: Sequence[BookSearchResult],
    annotated_external: Sequence[BookSearchResult],
    works_by_group_key: Dict[str, List[BookSearchResult]],
    *,
    limit: Optional[int] = None,
) -> Tuple[List[BookSearchResult], List[Dict[str, object]]]:
    """Costruisce gruppi visivi stabili con `isbn_13s` e `display_title`/`display_authors` puliti."""
    group_order: List[str] = []
    grouped_items: Dict[str, List[BookSearchResult]] = {}
    isbn_to_group_key: Dict[str, str] = {}
    title_index: Dict[str, List[str]] = {}

    def _add_to_group(entry: BookSearchResult) -> None:
        entry.authors = clean_authors_non_placeholder(entry.authors)
        base_key = stable_item_group_key(entry)
        if entry.isbn_13 and entry.isbn_13 in isbn_to_group_key:
            target_key = isbn_to_group_key[entry.isbn_13]
        elif base_key in grouped_items:
            target_key = base_key
        else:
            compat_key = _find_compatible_group_key(entry, grouped_items, title_index)
            target_key = compat_key or base_key

        if target_key not in grouped_items:
            group_order.append(target_key)
            grouped_items[target_key] = []
            t_norm = normalize_edition_grouping_title(entry.title, max_bytes=200)
            if t_norm:
                title_index.setdefault(t_norm, []).append(target_key)
        entry.visual_group_key = target_key
        grouped_items[target_key].append(entry)
        if entry.isbn_13:
            isbn_to_group_key[entry.isbn_13] = target_key

    for local_item in local_results:
        _add_to_group(local_item)
    for ext_item in annotated_external:
        ta_key = visual_group_key(ext_item.title, ext_item.authors)
        if ta_key in works_by_group_key and ta_key not in grouped_items:
            for local_item in works_by_group_key[ta_key]:
                _add_to_group(local_item)
        _add_to_group(ext_item)

    flat_results: List[BookSearchResult] = []
    groups_payload: List[Dict[str, object]] = []
    for gk in group_order:
        members = grouped_items[gk]
        _propagate_same_isbn_edition_fields(members)
        display_title, display_authors = pick_group_display_meta(members)
        ordered_members = sorted(
            members,
            key=lambda m: (_edition_preferred_rank(m), metadata_completeness_score(m)),
            reverse=True,
        )
        _enrich_local_member_from_siblings(ordered_members)
        vita_work_id = next((m.existing_work_id for m in ordered_members if m.source == "vita_catalog"), None)
        if vita_work_id is None:
            vita_work_id = next((m.existing_work_id for m in ordered_members if m.existing_work_id is not None), None)
        group_isbns = sorted({m.isbn_13 for m in ordered_members if m.isbn_13})
        groups_payload.append(
            {
                "group_key": gk,
                "display_title": display_title,
                "display_authors": display_authors,
                "isbn_13s": group_isbns,
                "existing_vita_work_id": vita_work_id,
                "in_vita_badge": IN_VITA_BADGE if vita_work_id is not None else None,
                "items": [m.model_dump() for m in ordered_members],
            }
        )
        for m in ordered_members:
            if limit is None or len(flat_results) < limit:
                flat_results.append(m)

    return flat_results, groups_payload


def merge_search_completion_groups(
    existing_groups: Sequence[Dict[str, Any]],
    completion_groups: Sequence[Dict[str, Any]],
) -> List[Dict[str, Any]]:
    """
    Contratto di fusione append-only fra `/search` e `/search/complete` (usato nei test e nei Blocchi 6/7A):
    - Nessun gruppo già mostrato sparisce mai né cambia posizione.
    - Se un gruppo/risultato in arrivo combacia per `group_key` o `isbn_13` con 1 gruppo esistente,
      i suoi nuovi elementi vengono aggiunti in coda a quel gruppo (deduplicati su `(source, external_id)`).
    - Se un nuovo risultato collega DUE (o più) gruppi già mostrati (es. `group_key` combacia con G1 e
      `isbn_13` combacia con G2), NESSUNO dei due sparisce né si sposta: il nuovo elemento entra nel
      primo gruppo mostrato in ordine visivo e i gruppi collegati vengono annotati in `linked_group_keys`.
    - Se non combacia con nessun gruppo esistente, viene accodato in fondo.
    """
    merged: List[Dict[str, Any]] = [deepcopy(g) for g in existing_groups]
    key_to_idx: Dict[str, int] = {}
    isbn_to_idx: Dict[str, int] = {}
    seen_items_by_idx: Dict[int, Set[Tuple[str, str]]] = {}

    for idx, g in enumerate(merged):
        gk = str(g.get("group_key") or "")
        if gk and gk not in key_to_idx:
            key_to_idx[gk] = idx
        isbns = list(g.get("isbn_13s") or [])
        items_list = list(g.get("items") or [])
        seen_set: Set[Tuple[str, str]] = set()
        for it in items_list:
            if isinstance(it, dict):
                seen_set.add((str(it.get("source") or ""), str(it.get("external_id") or "")))
                it_isbn = it.get("isbn_13")
                if it_isbn and str(it_isbn) not in isbns:
                    isbns.append(str(it_isbn))
        g["isbn_13s"] = sorted(set(isbns))
        seen_items_by_idx[idx] = seen_set
        for code in g["isbn_13s"]:
            isbn_to_idx.setdefault(code, idx)

    for comp_g in completion_groups:
        comp_items = [deepcopy(it) for it in (comp_g.get("items") or []) if isinstance(it, dict)]
        if not comp_items:
            continue
        comp_gk = str(comp_g.get("group_key") or "")
        comp_isbns = list(comp_g.get("isbn_13s") or [])
        for it in comp_items:
            if it.get("isbn_13") and str(it["isbn_13"]) not in comp_isbns:
                comp_isbns.append(str(it["isbn_13"]))

        matched_indices: List[int] = []
        if comp_gk and comp_gk in key_to_idx:
            matched_indices.append(key_to_idx[comp_gk])
        for code in comp_isbns:
            if code in isbn_to_idx and isbn_to_idx[code] not in matched_indices:
                matched_indices.append(isbn_to_idx[code])

        if matched_indices:
            matched_indices.sort()
            primary_idx = matched_indices[0]
            target_g = merged[primary_idx]
            target_seen = seen_items_by_idx[primary_idx]
            for it in comp_items:
                sig = (str(it.get("source") or ""), str(it.get("external_id") or ""))
                if sig in target_seen:
                    continue
                target_seen.add(sig)
                it["visual_group_key"] = target_g.get("group_key")
                target_g.setdefault("items", []).append(it)
            # Aggiorna display_title/authors solo se il gruppo esistente aveva un segnaposto
            if is_placeholder_title(str(target_g.get("display_title") or "")) and not is_placeholder_title(str(comp_g.get("display_title") or "")):
                target_g["display_title"] = comp_g["display_title"]
            if not target_g.get("display_authors") and comp_g.get("display_authors"):
                target_g["display_authors"] = list(comp_g["display_authors"])
            # Aggiorna isbn_13s senza spostare gruppi esistenti
            merged_isbns = sorted(set(target_g.get("isbn_13s") or []) | set(comp_isbns))
            target_g["isbn_13s"] = merged_isbns
            for code in merged_isbns:
                isbn_to_idx.setdefault(code, primary_idx)
            if len(matched_indices) > 1:
                linked_keys = [str(merged[i].get("group_key") or "") for i in matched_indices[1:] if merged[i].get("group_key")]
                prev_linked = list(target_g.get("linked_group_keys") or [])
                target_g["linked_group_keys"] = sorted(set(prev_linked) | set(linked_keys))
        else:
            new_g = deepcopy(comp_g)
            new_g["items"] = comp_items
            new_g["isbn_13s"] = sorted(set(comp_isbns))
            new_idx = len(merged)
            merged.append(new_g)
            if comp_gk and comp_gk not in key_to_idx:
                key_to_idx[comp_gk] = new_idx
            seen_items_by_idx[new_idx] = {
                (str(it.get("source") or ""), str(it.get("external_id") or ""))
                for it in comp_items
            }
            for code in new_g["isbn_13s"]:
                isbn_to_idx.setdefault(code, new_idx)

    return merged
