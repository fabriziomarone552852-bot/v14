"""
Matching in sola lettura sul catalogo locale Vita (`book_works` + `book_editions`) e
raggruppamento SOLO VISIVO delegato a `book_search_grouping.py` (`SQL_ASCII`-safe).
"""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Dict, List, Optional, Sequence, Set, Tuple

from sqlalchemy import or_, select
from sqlalchemy.orm import Session

from backend.domains.trackers.book_author_identity import canonicalize_authors_list
from backend.domains.trackers.book_cover_utils import resolve_book_cover
from backend.domains.trackers.book_schemas import BookSearchResult
from backend.domains.trackers.book_search_grouping import (
    IN_VITA_BADGE,
    build_visual_groups_payload,
    is_placeholder_author,
    is_placeholder_title,
    merge_search_completion_groups,
)
from backend.domains.trackers.book_text_utils import (
    extract_primary_author_norm,
    normalize_book_text,
    visual_group_key,
)
from backend.domains.trackers.book_work_models import BookEdition, BookWork
from backend.domains.trackers.book_work_schemas import BookCandidateWorkSummary

__all__ = [
    "IN_VITA_BADGE",
    "LocalMatchSnapshot",
    "apply_local_matches_and_build_groups",
    "is_placeholder_author",
    "is_placeholder_title",
    "lookup_local_catalog_sync",
    "merge_search_completion_groups",
    "work_to_local_search_result",
]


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


def _pick_fallback_italian_cover(
    editions: Sequence[BookEdition],
    exclude_id: Optional[int],
) -> Tuple[Optional[str], Optional[str]]:
    for ed in editions:
        if exclude_id is not None and ed.id == exclude_id:
            continue
        if (ed.language or "").lower().startswith("it") and ed.cover_url and ed.cover_source in ("apple_books", "open_library", "manual"):
            return ed.cover_url, ed.cover_source
    return None, None


def work_to_local_search_result(work: BookWork, editions: Sequence[BookEdition]) -> BookSearchResult:
    rep = _pick_representative_edition(editions)
    fb_it_url, fb_it_src = _pick_fallback_italian_cover(editions, rep.id if rep else None)
    cover_url, cover_src = resolve_book_cover(
        edition_cover_url=rep.cover_url if rep else None,
        edition_cover_source=rep.cover_source if rep else None,
        edition_openlibrary_cover_id=rep.openlibrary_cover_id if rep else None,
        edition_openlibrary_edition_key=rep.openlibrary_edition_key if rep else None,
        work_default_cover_url=work.default_cover_url,
        work_cover_source=work.cover_source,
        edition_google_books_id=rep.google_books_id if rep else None,
        fallback_italian_cover_url=fb_it_url,
        fallback_italian_cover_source=fb_it_src,
    )
    authors = canonicalize_authors_list(str(a) for a in (work.authors or []) if str(a).strip())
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

    local_hit_work_ids: Set[int] = set(matched_work_ids) if isbn_13 else set()
    sig_q_tokens = [tok for tok in q_tokens if len(tok) >= 3] or q_tokens
    for w in active_works:
        haystack = f"{w.normalized_title} {normalize_book_text(w.authors_text or '', 300)}".strip()
        hay_words = set(haystack.split())
        matches_query = bool(not isbn_13 and q_tokens and (norm_q in haystack or all(tok in haystack for tok in q_tokens)))
        matches_sig_word = bool(
            not sig_q_tokens or any(tok in hay_words or f" {tok}" in f" {haystack}" for tok in sig_q_tokens)
        )
        if matches_query:
            local_hit_work_ids.add(w.id)
        elif w.id in matched_work_ids and matches_sig_word:
            local_hit_work_ids.add(w.id)
        else:
            w_key = visual_group_key(w.canonical_title, [str(a) for a in (w.authors or []) if str(a).strip()])
            if w.primary_author_norm and w_key in ext_group_keys and matches_sig_word:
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
        if w.primary_author_norm or local_item.authors:
            gkey = local_item.visual_group_key or visual_group_key(w.canonical_title, local_item.authors)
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
    limit: Optional[int] = None,
) -> Tuple[List[BookSearchResult], List[Dict[str, object]]]:
    """Annota i risultati esterni con il catalogo Vita e delega il raggruppamento visivo."""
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

    return build_visual_groups_payload(
        snap.local_results,
        annotated_external,
        snap.works_by_group_key,
        limit=limit,
    )
