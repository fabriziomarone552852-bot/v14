"""
Arricchimento esterno limitato (max 2 chiamate per fonte: 1 autore + 1 generi combinati)
per il Motore di Vita Consigliati Libri (v15.10.0).
MAI Big Book API, ZERO scritture nelle tabelle Libri.
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import List, Optional, Set, Tuple

from backend.domains.trackers import book_providers
from backend.domains.trackers.book_genre_taxonomy import (
    ParsedBookGenres,
    format_shared_genres_reason,
    parse_book_genres,
    score_shared_genres,
)
from backend.domains.trackers.book_recs_provider_base import (
    BookWorkRecommendationItem,
    CatalogEligibilitySnapshot,
    REASON_SAME_AUTHOR,
    find_local_work_by_meta,
    normalize_authors_set,
)
from backend.domains.trackers.book_schemas import BookSearchResult
from backend.domains.trackers.book_text_utils import (
    core_title_without_articles,
    extract_primary_author_norm,
    normalize_book_text,
    normalize_edition_grouping_title,
)


@dataclass
class ScoredGenreItem:
    item: BookWorkRecommendationItem
    specific_count: int
    generic_count: int
    in_lib_priority: int
    specificity_sum: int
    stable_tie_key: Tuple[str, str]
    italian_priority: int = 1
    source_ratings_count: int = 0


def external_result_to_rec_item(
    ext: BookSearchResult,
    *,
    reason_code: str,
    reason_label: str,
) -> BookWorkRecommendationItem:
    prim_a = ext.authors[0] if ext.authors else ""
    cover_url = ext.runtime_cover_url or ext.cover_url
    return BookWorkRecommendationItem(
        item_key=f"ext:{ext.source}:{ext.external_id}",
        title=ext.title,
        authors=list(ext.authors),
        published_year=ext.published_year,
        genres=ext.genres,
        isbn_13=ext.isbn_13,
        cover_url=cover_url,
        cover_source=ext.cover_source or ("google_books_runtime" if ext.source == "google_books" and cover_url else ext.source),
        language=ext.language,
        format=ext.format,
        page_count=ext.page_count,
        reason_code=reason_code,
        reason_label=reason_label,
        source=ext.source,
        source_url=ext.source_url,
        in_user_library=False,
        user_status=None,
        in_library_badge=None,
        show_add_button=True,
        open_work_id=None,
        edition_id=None,
        action_mode="open_preview",
        search_query=f"{ext.title} {prim_a}".strip(),
    )


def is_same_book_as_open_work(
    snap: CatalogEligibilitySnapshot,
    *,
    title: Optional[str],
    authors: List[str],
    isbn_13: Optional[str] = None,
    openlibrary_work_id: Optional[str] = None,
    apple_track_id: Optional[str] = None,
    google_books_id: Optional[str] = None,
    openlibrary_edition_key: Optional[str] = None,
) -> bool:
    """
    Esclude traduzioni e altre edizioni del libro aperto (es. `'The Hobbit'` su `'Lo Hobbit'`):
    confronta prima gli identificativi Opera/Edizione, poi titolo canonico, titolo originale,
    titoli delle edizioni e nucleo senza articoli multilingua a parità di autore.
    """
    open_work = snap.canonical_open_work
    open_editions = snap.editions_by_canonical_work.get(open_work.id, [])

    if openlibrary_work_id and open_work.openlibrary_work_id:
        if openlibrary_work_id.strip() == open_work.openlibrary_work_id.strip():
            return True
    for ed in open_editions:
        if isbn_13 and ed.isbn_13 and isbn_13 == ed.isbn_13:
            return True
        if apple_track_id and ed.apple_track_id and apple_track_id == ed.apple_track_id:
            return True
        if google_books_id and ed.google_books_id and google_books_id == ed.google_books_id:
            return True
        if openlibrary_edition_key and ed.openlibrary_edition_key and openlibrary_edition_key == ed.openlibrary_edition_key:
            return True

    cand_norm = normalize_book_text(title, 300)
    cand_grouped = normalize_edition_grouping_title(title, 200)
    cand_core = core_title_without_articles(title, 200)
    if not cand_norm:
        return False

    open_norm_titles: Set[str] = set()
    open_grouped_titles: Set[str] = set()
    open_core_titles: Set[str] = set()
    for raw_t in [open_work.canonical_title, open_work.original_title, *(e.title for e in open_editions)]:
        if raw_t and raw_t.strip():
            nt = normalize_book_text(raw_t, 300)
            gt = normalize_edition_grouping_title(raw_t, 200)
            ct = core_title_without_articles(raw_t, 200)
            if nt:
                open_norm_titles.add(nt)
            if gt:
                open_grouped_titles.add(gt)
            if ct:
                open_core_titles.add(ct)

    if cand_norm in open_norm_titles or (cand_grouped and cand_grouped in open_grouped_titles):
        return True

    open_authors = normalize_authors_set(open_work.authors or [])
    cand_authors = normalize_authors_set(authors or [])
    same_author = bool(open_authors and cand_authors and (open_authors & cand_authors))
    if same_author and cand_core and cand_core in open_core_titles:
        return True
    return False


async def fetch_external_recommendation_candidates(
    snap: CatalogEligibilitySnapshot,
    open_genres: ParsedBookGenres,
    *,
    need_author: bool,
    need_genre: bool,
    use_persistent_db: bool,
    cache_db: Optional[object],
) -> Tuple[List[BookWorkRecommendationItem], List[ScoredGenreItem]]:
    """Al massimo 2 chiamate esterne per fonte per apertura (1 autore + 1 generi combinati)."""
    open_work = snap.canonical_open_work
    open_authors = normalize_authors_set(open_work.authors or [])
    primary_author = next((str(a).strip() for a in (open_work.authors or []) if str(a).strip()), None)
    open_norm_title = open_work.normalized_title

    ext_author_items: List[BookWorkRecommendationItem] = []
    ext_genre_entries: List[ScoredGenreItem] = []
    seen_ext_sigs: Set[str] = set()

    async def _run_ext_query(q_text: str) -> List[BookSearchResult]:
        try:
            multi = await book_providers.search_three_providers(
                query=q_text,
                page=1,
                page_size=15,
                lang=None,
                use_persistent_db=use_persistent_db,
                cache_db=cache_db,
                soft_budget_seconds=2.0,
                provider_timeout_seconds=4.5,
            )
        except Exception:
            return []
        ordered: List[BookSearchResult] = []
        for pname in ("apple_books", "google_books", "open_library"):
            ordered.extend(multi.results_by_provider.get(pname, []))
        ordered.sort(
            key=lambda r: (
                0 if (r.language or "").lower().startswith("it") else 1,
                -(int(r.source_ratings_count or 0)),
            )
        )
        return ordered

    if need_author and primary_author and open_authors:
        author_candidates_raw: List[Tuple[int, BookWorkRecommendationItem]] = []
        for ext in await _run_ext_query(primary_author):
            norm_t = normalize_book_text(ext.title, 300)
            if not norm_t:
                continue
            if is_same_book_as_open_work(
                snap,
                title=ext.title,
                authors=ext.authors,
                isbn_13=ext.isbn_13,
                openlibrary_work_id=ext.openlibrary_work_id,
                apple_track_id=ext.apple_track_id,
                google_books_id=ext.google_books_id,
                openlibrary_edition_key=ext.openlibrary_edition_key,
            ):
                continue
            if not (open_authors & normalize_authors_set(ext.authors)):
                continue
            if find_local_work_by_meta(snap, isbn_13=ext.isbn_13, title=ext.title, authors=ext.authors) is not None:
                continue
            core_t = core_title_without_articles(ext.title, 200) or norm_t
            sig = f"olw:{ext.openlibrary_work_id}" if ext.openlibrary_work_id else f"core:{core_t}|{extract_primary_author_norm(ext.authors, 120) or ''}"
            if sig in seen_ext_sigs:
                continue
            seen_ext_sigs.add(sig)
            # Se non c'è certezza su eventuali traduzioni straniere dello stesso autore,
            # preferiamo prima le opere con titolo/edizione italiana.
            is_it = 0 if (ext.language or "").lower().startswith("it") else 1
            author_candidates_raw.append(
                (
                    is_it,
                    external_result_to_rec_item(ext, reason_code="same_author", reason_label=REASON_SAME_AUTHOR),
                )
            )
        author_candidates_raw.sort(key=lambda pair: pair[0])
        ext_author_items.extend(item for _, item in author_candidates_raw)

    if need_genre and open_genres.has_any():
        top_keys = sorted(
            open_genres.specific_keys or open_genres.generic_keys,
            key=lambda k: (-open_genres.specificity_by_key.get(k, 50), k),
        )[:3]
        genre_query = " ".join(open_genres.labels_by_key.get(k, k) for k in top_keys)
        for ext in await _run_ext_query(genre_query):
            norm_t = normalize_book_text(ext.title, 300)
            if not norm_t:
                continue
            if is_same_book_as_open_work(
                snap,
                title=ext.title,
                authors=ext.authors,
                isbn_13=ext.isbn_13,
                openlibrary_work_id=ext.openlibrary_work_id,
                apple_track_id=ext.apple_track_id,
                google_books_id=ext.google_books_id,
                openlibrary_edition_key=ext.openlibrary_edition_key,
            ):
                continue
            if open_authors and (open_authors & normalize_authors_set(ext.authors)):
                continue
            if find_local_work_by_meta(snap, isbn_13=ext.isbn_13, title=ext.title, authors=ext.authors) is not None:
                continue
            core_t = core_title_without_articles(ext.title, 200) or norm_t
            sig = f"olw:{ext.openlibrary_work_id}" if ext.openlibrary_work_id else f"core:{core_t}|{extract_primary_author_norm(ext.authors, 120) or ''}"
            if sig in seen_ext_sigs:
                continue
            seen_ext_sigs.add(sig)
            cand_g = parse_book_genres(ext.genres)
            spec_cnt, gen_cnt, spec_sum, labels = score_shared_genres(open_genres, cand_g)
            if spec_cnt == 0 and gen_cnt == 0:
                continue
            item = external_result_to_rec_item(
                ext, reason_code="similar_genre", reason_label=format_shared_genres_reason(labels)
            )
            ext_genre_entries.append(
                ScoredGenreItem(
                    item=item,
                    specific_count=spec_cnt,
                    generic_count=gen_cnt,
                    in_lib_priority=1,
                    specificity_sum=spec_sum,
                    italian_priority=0 if (ext.language or "").lower().startswith("it") else 1,
                    source_ratings_count=int(ext.source_ratings_count or 0),
                    stable_tie_key=(norm_t, item.item_key),
                )
            )

    return ext_author_items, ext_genre_entries
