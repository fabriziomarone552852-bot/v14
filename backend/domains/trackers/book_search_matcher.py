"""
Matching in sola lettura sul catalogo locale Vita (`book_works` + `book_editions`) e
raggruppamento SOLO VISIVO:
- Stesso `ISBN-13` = UN SOLO gruppo anche se i titoli differiscono tra fonti;
- Per titolo e autori mostrati del gruppo scarta segnaposto ("Titulo", "Autor", vuoti, ecc.)
  preferendo la fonte più completa (e Vita se già presente);
- Stesso `(titolo normalizzato, autore principale)` senza ISBN = raggruppamento solo visivo,
  con eventuale Opera "Già presente in Vita" sempre per prima;
- Omonimi con autore diverso restano separati;
- Tutto in puro Python (`SQL_ASCII`-safe, zero `ILIKE`/`LOWER` in SQL).
"""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Dict, List, Optional, Sequence, Set, Tuple

from sqlalchemy import or_, select
from sqlalchemy.orm import Session

from backend.domains.trackers.book_cover_utils import resolve_book_cover
from backend.domains.trackers.book_schemas import BookSearchResult
from backend.domains.trackers.book_text_utils import (
    extract_primary_author_norm,
    normalize_book_text,
    visual_group_key,
)
from backend.domains.trackers.book_work_models import BookEdition, BookWork
from backend.domains.trackers.book_work_schemas import BookCandidateWorkSummary

IN_VITA_BADGE = "Già presente in Vita"

_PLACEHOLDER_TITLES = frozenset(
    {
        "",
        "titulo",
        "title",
        "untitled",
        "senza titolo",
        "unknown",
        "unknown title",
        "n a",
        "none",
        "null",
        "book",
        "libro",
        "test",
    }
)
_PLACEHOLDER_AUTHORS = frozenset(
    {
        "",
        "autor",
        "author",
        "unknown",
        "unknown author",
        "autore sconosciuto",
        "anonimo",
        "anonymous",
        "n a",
        "none",
        "null",
        "aa vv",
    }
)


def is_placeholder_title(title: Optional[str]) -> bool:
    return normalize_book_text(title, 100) in _PLACEHOLDER_TITLES


def is_placeholder_author(author: Optional[str]) -> bool:
    return normalize_book_text(author, 100) in _PLACEHOLDER_AUTHORS


def _clean_authors_non_placeholder(authors: Sequence[str]) -> List[str]:
    return [a.strip() for a in authors if a and a.strip() and not is_placeholder_author(a)]


def _metadata_completeness_score(item: BookSearchResult) -> int:
    score = 0
    if not is_placeholder_title(item.title):
        score += 100
    clean_auths = _clean_authors_non_placeholder(item.authors)
    if clean_auths:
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


def _pick_group_display_meta(members: Sequence[BookSearchResult]) -> Tuple[str, List[str]]:
    ranked = sorted(members, key=_metadata_completeness_score, reverse=True)
    display_title = next(
        (m.title.strip() for m in ranked if m.title and not is_placeholder_title(m.title)),
        ranked[0].title.strip() if ranked else "",
    )
    display_authors: List[str] = []
    for m in ranked:
        cleaned = _clean_authors_non_placeholder(m.authors)
        if cleaned:
            display_authors = cleaned
            break
    return display_title, display_authors


@dataclass
class LocalMatchSnapshot:
    local_results: List[BookSearchResult] = field(default_factory=list)
    by_isbn13: Dict[str, Tuple[int, int]] = field(default_factory=dict)
    by_google_id: Dict[str, Tuple[int, int]] = field(default_factory=dict)
    by_apple_id: Dict[str, Tuple[int, int]] = field(default_factory=dict)
    by_ol_edition: Dict[str, Tuple[int, int]] = field(default_factory=dict)
    by_ol_work: Dict[str, int] = field(default_factory=dict)
    works_by_group_key: Dict[str, List[BookSearchResult]] = field(default_factory=dict)
    candidates_by_group_key: Dict[str, List[BookCandidateWorkSummary]] = field(default_factory=dict)


def _resolve_active_work(work: BookWork, works_by_id: Dict[int, BookWork]) -> BookWork:
    seen: Set[int] = set()
    cur = work
    while cur.merged_into_work_id is not None and cur.id not in seen:
        seen.add(cur.id)
        nxt = works_by_id.get(cur.merged_into_work_id)
        if nxt is None:
            break
        cur = nxt
    return cur


def _pick_representative_edition(editions: Sequence[BookEdition]) -> Optional[BookEdition]:
    if not editions:
        return None
    for ed in editions:
        if ed.is_default_italian:
            return ed
    for ed in editions:
        if (ed.language or "").lower().startswith("it"):
            return ed
    return editions[0]


def work_to_local_search_result(work: BookWork, editions: Sequence[BookEdition]) -> BookSearchResult:
    rep = _pick_representative_edition(editions)
    cover_url, cover_src = resolve_book_cover(
        edition_cover_url=rep.cover_url if rep else None,
        edition_cover_source=rep.cover_source if rep else None,
        edition_openlibrary_cover_id=rep.openlibrary_cover_id if rep else None,
        edition_openlibrary_edition_key=rep.openlibrary_edition_key if rep else None,
        work_default_cover_url=work.default_cover_url,
        work_cover_source=work.cover_source,
        edition_google_books_id=rep.google_books_id if rep else None,
    )
    authors = [str(a) for a in (work.authors or []) if str(a).strip()]
    return BookSearchResult(
        external_id=f"vita:work:{work.id}",
        apple_track_id=rep.apple_track_id if rep else None,
        google_books_id=rep.google_books_id if rep else None,
        open_library_key=f"/works/{work.openlibrary_work_id}" if work.openlibrary_work_id else None,
        openlibrary_work_id=work.openlibrary_work_id,
        openlibrary_edition_key=rep.openlibrary_edition_key if rep else None,
        openlibrary_cover_id=rep.openlibrary_cover_id if rep else None,
        isbn_10=rep.isbn_10 if rep else None,
        isbn_13=rep.isbn_13 if rep else None,
        source="vita_catalog",
        source_url=rep.source_url if rep else None,
        format=rep.format if rep else "paper",
        title=work.canonical_title,
        subtitle=work.subtitle,
        authors=authors,
        overview=work.overview,
        overview_source=work.overview_source,
        publisher=rep.publisher if rep else None,
        published_date=rep.published_date if rep else (str(work.first_published_year) if work.first_published_year else None),
        italy_release_date=work.italy_release_date,
        published_year=work.first_published_year or (rep.published_year if rep else None),
        page_count=rep.page_count if rep else None,
        language=rep.language if rep else "it",
        genres=work.genres,
        cover_url=cover_url if cover_src != "google_books_runtime" else None,
        cover_source=cover_src,
        runtime_cover_url=cover_url,
        average_rating=work.average_rating,
        existing_work_id=work.id,
        existing_edition_id=rep.id if rep else None,
        already_in_vita=True,
        in_vita_badge=IN_VITA_BADGE,
        match_kind="local_catalog",
        visual_group_key=visual_group_key(work.canonical_title, authors),
    )


def lookup_local_catalog_sync(
    db: Session,
    *,
    query: str,
    isbn_13: Optional[str],
    external_items: Sequence[BookSearchResult],
) -> LocalMatchSnapshot:
    snap = LocalMatchSnapshot()
    all_works = list(db.execute(select(BookWork)).scalars().all())
    if not all_works:
        return snap

    works_by_id: Dict[int, BookWork] = {w.id: w for w in all_works}
    active_works = [w for w in all_works if w.merged_into_work_id is None]

    ext_isbns = {it.isbn_13 for it in external_items if it.isbn_13}
    if isbn_13:
        ext_isbns.add(isbn_13)
    ext_gb = {it.google_books_id for it in external_items if it.google_books_id}
    ext_apple = {it.apple_track_id for it in external_items if it.apple_track_id}
    ext_ol_ed = {it.openlibrary_edition_key for it in external_items if it.openlibrary_edition_key}
    ext_ol_work = {it.openlibrary_work_id for it in external_items if it.openlibrary_work_id}

    ed_filters = []
    if ext_isbns:
        ed_filters.append(BookEdition.isbn_13.in_(ext_isbns))
    if ext_gb:
        ed_filters.append(BookEdition.google_books_id.in_(ext_gb))
    if ext_apple:
        ed_filters.append(BookEdition.apple_track_id.in_(ext_apple))
    if ext_ol_ed:
        ed_filters.append(BookEdition.openlibrary_edition_key.in_(ext_ol_ed))

    matched_editions: List[BookEdition] = (
        list(db.execute(select(BookEdition).where(or_(*ed_filters))).scalars().all())
        if ed_filters
        else []
    )
    matched_work_ids: Set[int] = set()
    for ed in matched_editions:
        parent = works_by_id.get(ed.work_id)
        if parent is None:
            continue
        active = _resolve_active_work(parent, works_by_id)
        matched_work_ids.add(active.id)
        if ed.isbn_13:
            snap.by_isbn13[ed.isbn_13] = (active.id, ed.id)
        if ed.google_books_id:
            snap.by_google_id[ed.google_books_id] = (active.id, ed.id)
        if ed.apple_track_id:
            snap.by_apple_id[ed.apple_track_id] = (active.id, ed.id)
        if ed.openlibrary_edition_key:
            snap.by_ol_edition[ed.openlibrary_edition_key] = (active.id, ed.id)

    for w in active_works:
        if w.openlibrary_work_id and w.openlibrary_work_id in ext_ol_work:
            snap.by_ol_work[w.openlibrary_work_id] = w.id
            matched_work_ids.add(w.id)

    norm_q = normalize_book_text(query, 200)
    q_tokens = [tok for tok in norm_q.split() if len(tok) >= 2] if norm_q else []
    ext_group_keys = {
        visual_group_key(it.title, it.authors)
        for it in external_items
        if it.title and not is_placeholder_title(it.title) and extract_primary_author_norm(it.authors)
    }

    local_hit_work_ids: Set[int] = set(matched_work_ids)
    for w in active_works:
        w_key = f"{w.normalized_title}|{w.primary_author_norm or ''}"
        if w.primary_author_norm and w_key in ext_group_keys:
            local_hit_work_ids.add(w.id)
        if not isbn_13 and q_tokens:
            haystack = f"{w.normalized_title} {normalize_book_text(w.authors_text or '', 300)}".strip()
            if norm_q in haystack or all(tok in haystack for tok in q_tokens):
                local_hit_work_ids.add(w.id)

    if not local_hit_work_ids:
        return snap

    editions_by_work: Dict[int, List[BookEdition]] = {}
    for ed in db.execute(select(BookEdition).where(BookEdition.work_id.in_(local_hit_work_ids))).scalars().all():
        editions_by_work.setdefault(ed.work_id, []).append(ed)

    for wid in sorted(local_hit_work_ids):
        w = works_by_id.get(wid)
        if w is None or w.merged_into_work_id is not None:
            continue
        eds = editions_by_work.get(w.id, [])
        local_item = work_to_local_search_result(w, eds)
        snap.local_results.append(local_item)
        if w.primary_author_norm:
            gkey = f"{w.normalized_title}|{w.primary_author_norm}"
            snap.works_by_group_key.setdefault(gkey, []).append(local_item)
            snap.candidates_by_group_key.setdefault(gkey, []).append(
                BookCandidateWorkSummary(
                    work_id=w.id,
                    canonical_title=w.canonical_title,
                    authors=local_item.authors,
                    first_published_year=w.first_published_year,
                    cover_url=local_item.runtime_cover_url,
                    editions_count=len(eds),
                )
            )
    return snap


def apply_local_matches_and_build_groups(
    external_ordered: Sequence[BookSearchResult],
    snap: LocalMatchSnapshot,
    *,
    limit: int,
) -> Tuple[List[BookSearchResult], List[Dict[str, object]]]:
    """
    - Stesso `ISBN-13` -> UN SOLO gruppo anche se i titoli differiscono tra fonti;
    - Titolo/autori mostrati del gruppo -> fonte più completa (scartando segnaposto come "Titulo");
    - Stesso `(titolo, autore)` senza ISBN -> raggruppamento solo visivo con Vita per prima.
    """
    annotated_external: List[BookSearchResult] = []
    seen_external_ids: Set[Tuple[str, str]] = set()

    for item in external_ordered:
        dedup_key = (item.source, item.external_id)
        if dedup_key in seen_external_ids:
            continue
        seen_external_ids.add(dedup_key)

        gkey = item.visual_group_key or visual_group_key(item.title, item.authors)
        item.visual_group_key = gkey

        exact_pair: Optional[Tuple[int, Optional[int]]] = None
        if item.isbn_13 and item.isbn_13 in snap.by_isbn13:
            exact_pair = snap.by_isbn13[item.isbn_13]
        elif item.google_books_id and item.google_books_id in snap.by_google_id:
            exact_pair = snap.by_google_id[item.google_books_id]
        elif item.apple_track_id and item.apple_track_id in snap.by_apple_id:
            exact_pair = snap.by_apple_id[item.apple_track_id]
        elif item.openlibrary_edition_key and item.openlibrary_edition_key in snap.by_ol_edition:
            exact_pair = snap.by_ol_edition[item.openlibrary_edition_key]
        elif item.openlibrary_work_id and item.openlibrary_work_id in snap.by_ol_work:
            exact_pair = (snap.by_ol_work[item.openlibrary_work_id], None)

        if exact_pair is not None:
            item.existing_work_id = exact_pair[0]
            item.existing_edition_id = exact_pair[1]
            item.already_in_vita = True
            item.in_vita_badge = IN_VITA_BADGE
            item.match_kind = "exact_id"
        elif gkey in snap.works_by_group_key and extract_primary_author_norm(item.authors):
            cand = snap.works_by_group_key[gkey][0]
            item.candidate_existing_work_id = cand.existing_work_id
            item.candidate_existing_work_title = cand.title
            item.already_in_vita = False
            item.match_kind = "same_title_author_candidate"

        annotated_external.append(item)

    group_order: List[str] = []
    grouped_items: Dict[str, List[BookSearchResult]] = {}
    isbn_to_group_key: Dict[str, str] = {}

    def _add_to_group(entry: BookSearchResult) -> None:
        ta_key = entry.visual_group_key or visual_group_key(entry.title, entry.authors)
        # Se un altro item ha già lo stesso ISBN-13, unisci SEMPRE nello stesso gruppo visivo
        if entry.isbn_13 and entry.isbn_13 in isbn_to_group_key:
            target_key = isbn_to_group_key[entry.isbn_13]
        elif entry.isbn_13 and is_placeholder_title(entry.title):
            target_key = f"isbn13:{entry.isbn_13}"
        else:
            target_key = ta_key

        if target_key not in grouped_items:
            group_order.append(target_key)
            grouped_items[target_key] = []
        entry.visual_group_key = target_key
        grouped_items[target_key].append(entry)
        if entry.isbn_13:
            isbn_to_group_key[entry.isbn_13] = target_key

    for local_item in snap.local_results:
        _add_to_group(local_item)
    for ext_item in annotated_external:
        ta_key = ext_item.visual_group_key or visual_group_key(ext_item.title, ext_item.authors)
        if ta_key in snap.works_by_group_key and ta_key not in grouped_items:
            for local_item in snap.works_by_group_key[ta_key]:
                _add_to_group(local_item)
        _add_to_group(ext_item)

    flat_results: List[BookSearchResult] = []
    groups_payload: List[Dict[str, object]] = []
    for gk in group_order:
        members = grouped_items[gk]
        display_title, display_authors = _pick_group_display_meta(members)
        # Ordina i membri: Vita sempre per prima, poi per completezza metadati (scartando "Titulo" in coda)
        ordered_members = sorted(
            members,
            key=lambda m: (1 if m.source == "vita_catalog" else 0, _metadata_completeness_score(m)),
            reverse=True,
        )
        vita_work_id = next((m.existing_work_id for m in ordered_members if m.source == "vita_catalog"), None)
        if vita_work_id is None:
            vita_work_id = next((m.existing_work_id for m in ordered_members if m.existing_work_id is not None), None)
        groups_payload.append(
            {
                "group_key": gk,
                "display_title": display_title,
                "display_authors": display_authors,
                "existing_vita_work_id": vita_work_id,
                "in_vita_badge": IN_VITA_BADGE if vita_work_id is not None else None,
                "items": [m.model_dump() for m in ordered_members],
            }
        )
        for m in ordered_members:
            if len(flat_results) < limit:
                flat_results.append(m)

    return flat_results, groups_payload
