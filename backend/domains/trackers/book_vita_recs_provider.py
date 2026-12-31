"""
Motore di Vita predefinito per i Consigliati Libri (v15.10.0 Blocco 3 + Parte 1 Punto 2).

Varietà (su 6 posti): max 2 saga, max 3 stesso autore, il resto per genere (riempimento se
una categoria non basta), mantenendo sempre l'ordine finale `saga -> autore -> genere`.
Arricchimento esterno (max 2 chiamate per fonte) delegato a `book_vita_recs_external.py`.
"""
from __future__ import annotations

from decimal import Decimal
from typing import Dict, List, Optional, Sequence, Set, Tuple

from backend.core.concurrency import run_with_db_in_thread
from backend.domains.trackers.book_genre_taxonomy import (
    ParsedBookGenres,
    format_shared_genres_reason,
    parse_book_genres,
    score_shared_genres,
)
from backend.domains.trackers.book_recs_provider_base import (
    BookRecommendationContext,
    BookWorkRecommendationItem,
    BookWorkRecommendationsResponse,
    CatalogEligibilitySnapshot,
    REASON_NEXT_IN_SAGA,
    REASON_SAME_AUTHOR,
    build_local_work_rec_item,
    format_saga_position,
    load_catalog_and_user_eligibility_sync,
    normalize_authors_set,
)
from backend.domains.trackers.book_vita_recs_external import (
    ScoredGenreItem,
    fetch_external_recommendation_candidates,
)
from backend.domains.trackers.book_work_models import BookWork

VARIETY_MAX_SAGA = 2
VARIETY_MAX_AUTHOR = 3


def _collect_saga_pool(
    snap: CatalogEligibilitySnapshot,
    exclude_work_ids: Set[int],
) -> List[BookWorkRecommendationItem]:
    open_work = snap.canonical_open_work
    open_links = snap.saga_links_by_canonical_work.get(open_work.id, [])
    if not open_links:
        return []

    sorted_open_links = sorted(
        open_links,
        key=lambda sl: (sl.saga_id, sl.position if sl.position is not None else Decimal("9999")),
    )
    out: List[BookWorkRecommendationItem] = []
    seen_local: Set[int] = set(exclude_work_ids)

    for cur_link in sorted_open_links:
        saga = snap.sagas_by_id.get(cur_link.saga_id)
        saga_name = saga.name if saga else None
        cur_pos = Decimal(cur_link.position) if cur_link.position is not None else None

        best_by_cid: Dict[int, Decimal] = {}
        link_by_cid: Dict[int, object] = {}
        for cid, sl in snap.saga_links_by_saga.get(cur_link.saga_id, []):
            pos_val = Decimal(sl.position) if sl.position is not None else Decimal("999999")
            if cid not in best_by_cid or pos_val < best_by_cid[cid]:
                best_by_cid[cid] = pos_val
                link_by_cid[cid] = sl

        def _saga_order_key(entry: Tuple[int, Decimal]) -> Tuple[int, Decimal, int]:
            cid_k, pos_val = entry
            if pos_val >= Decimal("999999"):
                return (2, pos_val, cid_k)
            if cur_pos is not None:
                return (0 if pos_val > cur_pos else 1, pos_val, cid_k)
            return (0, pos_val, cid_k)

        for cid, _ in sorted(best_by_cid.items(), key=_saga_order_key):
            if cid in seen_local:
                continue
            work = snap.active_works_by_id.get(cid)
            if work is None:
                continue
            eligible, user_tr = snap.evaluate_work_eligibility(cid)
            if not eligible:
                continue
            seen_local.add(cid)
            out.append(
                build_local_work_rec_item(
                    work,
                    snap,
                    reason_code="next_in_saga",
                    reason_label=REASON_NEXT_IN_SAGA,
                    user_tracking=user_tr,
                    saga_name=saga_name,
                    saga_position=format_saga_position(link_by_cid[cid]),  # type: ignore[arg-type]
                )
            )
    return out


def _collect_author_pool(
    snap: CatalogEligibilitySnapshot,
    exclude_work_ids: Set[int],
) -> List[BookWorkRecommendationItem]:
    open_authors = normalize_authors_set(snap.canonical_open_work.authors or [])
    if not open_authors:
        return []

    rows: List[Tuple[int, str, int, BookWork, Optional[object]]] = []
    for cid, work in snap.active_works_by_id.items():
        if cid in exclude_work_ids:
            continue
        eligible, user_tr = snap.evaluate_work_eligibility(cid)
        if not eligible:
            continue
        if open_authors & normalize_authors_set(work.authors or []):
            rows.append((0 if user_tr is not None else 1, work.normalized_title, work.id, work, user_tr))

    rows.sort(key=lambda r: (r[0], r[1], r[2]))
    return [
        build_local_work_rec_item(
            work,
            snap,
            reason_code="same_author",
            reason_label=REASON_SAME_AUTHOR,
            user_tracking=user_tr,  # type: ignore[arg-type]
        )
        for _, _, _, work, user_tr in rows
    ]


def _rank_genre_entries(entries: Sequence[ScoredGenreItem]) -> List[BookWorkRecommendationItem]:
    specific = [e for e in entries if e.specific_count > 0]
    generic = [e for e in entries if e.specific_count == 0 and e.generic_count > 0]
    specific.sort(
        key=lambda e: (
            -e.specific_count,
            e.in_lib_priority,
            -e.specificity_sum,
            e.italian_priority,
            -e.source_ratings_count,
            e.stable_tie_key,
        )
    )
    generic.sort(
        key=lambda e: (
            -e.generic_count,
            e.in_lib_priority,
            -e.specificity_sum,
            e.italian_priority,
            -e.source_ratings_count,
            e.stable_tie_key,
        )
    )
    return [e.item for e in specific] + [e.item for e in generic]


def _collect_local_genre_entries(
    snap: CatalogEligibilitySnapshot,
    open_genres: ParsedBookGenres,
    exclude_work_ids: Set[int],
) -> List[ScoredGenreItem]:
    if not open_genres.has_any():
        return []

    scored: List[ScoredGenreItem] = []
    for cid, work in snap.active_works_by_id.items():
        if cid in exclude_work_ids:
            continue
        eligible, user_tr = snap.evaluate_work_eligibility(cid)
        if not eligible:
            continue
        cand_g = parse_book_genres(work.genres)
        spec_cnt, gen_cnt, spec_sum, labels = score_shared_genres(open_genres, cand_g)
        if spec_cnt == 0 and gen_cnt == 0:
            continue
        item = build_local_work_rec_item(
            work,
            snap,
            reason_code="similar_genre",
            reason_label=format_shared_genres_reason(labels),
            user_tracking=user_tr,
        )
        scored.append(
            ScoredGenreItem(
                item=item,
                specific_count=spec_cnt,
                generic_count=gen_cnt,
                in_lib_priority=0 if user_tr is not None else 1,
                specificity_sum=spec_sum,
                italian_priority=0 if (item.language or "").lower().startswith("it") else 1,
                source_ratings_count=0,
                stable_tie_key=(work.normalized_title, f"{work.id:010d}"),
            )
        )
    return scored


def _assemble_with_variety(
    saga_pool: Sequence[BookWorkRecommendationItem],
    author_pool: Sequence[BookWorkRecommendationItem],
    genre_pool: Sequence[BookWorkRecommendationItem],
    *,
    limit: int,
) -> List[BookWorkRecommendationItem]:
    picked_saga = list(saga_pool[: min(VARIETY_MAX_SAGA, limit)])
    rem_saga = list(saga_pool[len(picked_saga) :])

    rem_after_saga = max(0, limit - len(picked_saga))
    picked_author = list(author_pool[: min(VARIETY_MAX_AUTHOR, rem_after_saga)])
    rem_author = list(author_pool[len(picked_author) :])

    rem_for_genre = max(0, limit - len(picked_saga) - len(picked_author))
    picked_genre = list(genre_pool[:rem_for_genre])
    rem_genre = list(genre_pool[len(picked_genre) :])

    free_slots = max(0, limit - len(picked_saga) - len(picked_author) - len(picked_genre))
    if free_slots > 0 and rem_saga:
        add_s = rem_saga[:free_slots]
        picked_saga.extend(add_s)
        free_slots -= len(add_s)
    if free_slots > 0 and rem_author:
        add_a = rem_author[:free_slots]
        picked_author.extend(add_a)
        free_slots -= len(add_a)
    if free_slots > 0 and rem_genre:
        picked_genre.extend(rem_genre[:free_slots])

    return (picked_saga + picked_author + picked_genre)[:limit]


class VitaBookRecommendationProvider:
    """Motore predefinito di Vita: varietà (2 saga / 3 autore / resto genere) e punteggio generi."""

    provider_id = "vita"

    async def _recommend_from_snapshot(
        self,
        snap: CatalogEligibilitySnapshot,
        *,
        limit: int,
        include_external: bool,
        use_persistent_db: bool,
        cache_db: Optional[object],
        extra_exclude_ids: Optional[Set[int]] = None,
    ) -> BookWorkRecommendationsResponse:
        capped_limit = max(1, min(limit, 30))
        open_genres = parse_book_genres(snap.canonical_open_work.genres)
        used_work_ids: Set[int] = {snap.canonical_open_work.id}
        if extra_exclude_ids:
            used_work_ids.update(extra_exclude_ids)

        saga_pool = _collect_saga_pool(snap, used_work_ids)
        used_work_ids.update(r.open_work_id for r in saga_pool if r.open_work_id is not None)

        author_pool = _collect_author_pool(snap, used_work_ids)
        used_work_ids.update(r.open_work_id for r in author_pool if r.open_work_id is not None)

        genre_entries = _collect_local_genre_entries(snap, open_genres, used_work_ids)
        used_work_ids.update(e.item.open_work_id for e in genre_entries if e.item.open_work_id is not None)

        if include_external:
            need_author = len(author_pool) < VARIETY_MAX_AUTHOR
            min_genre_slots = max(
                1,
                capped_limit - min(len(saga_pool), VARIETY_MAX_SAGA) - min(len(author_pool), VARIETY_MAX_AUTHOR),
            )
            need_genre = len(genre_entries) < min_genre_slots
            if need_author or need_genre:
                ext_authors, ext_genres = await fetch_external_recommendation_candidates(
                    snap,
                    open_genres,
                    need_author=need_author,
                    need_genre=need_genre,
                    use_persistent_db=use_persistent_db,
                    cache_db=cache_db,
                )
                author_pool.extend(ext_authors)
                genre_entries.extend(ext_genres)

        genre_pool = _rank_genre_entries(genre_entries)
        recs = _assemble_with_variety(saga_pool, author_pool, genre_pool, limit=capped_limit)
        msg = None if recs else "Nessun libro consigliato disponibile al momento."
        return BookWorkRecommendationsResponse(
            work_id=snap.canonical_open_work.id,
            provider=self.provider_id,
            recommendations=recs,
            fallback_used=False,
            message=msg,
        )

    async def recommend(self, ctx: BookRecommendationContext) -> BookWorkRecommendationsResponse:
        from backend.domains.trackers.book_vita_recs_external import is_same_book_as_open_work

        snap = await run_with_db_in_thread(
            load_catalog_and_user_eligibility_sync,
            user_id=ctx.user_id,
            open_work_id=ctx.work_id,
            db=ctx.db,
        )
        same_local_ids = {
            cid
            for cid, w in snap.active_works_by_id.items()
            if cid != snap.canonical_open_work.id
            and is_same_book_as_open_work(
                snap,
                title=w.canonical_title,
                authors=[str(a) for a in (w.authors or [])],
                openlibrary_work_id=w.openlibrary_work_id,
            )
        }
        return await self._recommend_from_snapshot(
            snap,
            limit=ctx.limit,
            include_external=ctx.include_external,
            use_persistent_db=ctx.use_persistent_db,
            cache_db=ctx.db,
            extra_exclude_ids=same_local_ids,
        )

    async def recommend_for_preview(
        self,
        *,
        db: Optional[object],
        user_id: int,
        title: str,
        original_title: Optional[str],
        authors: Sequence[str],
        genres: Optional[str],
        openlibrary_work_id: Optional[str],
        limit: int = 6,
        include_external: bool = True,
        use_persistent_db: bool = True,
    ) -> BookWorkRecommendationsResponse:
        """Consigliati completi anche in anteprima prima dell'aggiunta (ZERO scritture DB)."""
        from backend.domains.trackers.book_author_identity import canonicalize_authors_list
        from backend.domains.trackers.book_genre_taxonomy import normalize_genres_string
        from backend.domains.trackers.book_text_utils import normalize_book_text
        from backend.domains.trackers.book_vita_recs_external import is_same_book_as_open_work

        clean_authors = canonicalize_authors_list(authors)
        synthetic = BookWork(
            id=0,
            canonical_title=title.strip(),
            original_title=original_title.strip() if original_title and original_title.strip() else None,
            normalized_title=normalize_book_text(title, 300),
            authors=clean_authors,
            authors_text=", ".join(clean_authors) if clean_authors else None,
            genres=normalize_genres_string(genres) if genres else None,
            openlibrary_work_id=openlibrary_work_id.strip() if openlibrary_work_id and openlibrary_work_id.strip() else None,
        )
        snap = await run_with_db_in_thread(
            load_catalog_and_user_eligibility_sync,
            user_id=user_id,
            open_work_id=0,
            synthetic_open_work=synthetic,
            db=db,
        )
        same_local_ids = {
            cid
            for cid, w in snap.active_works_by_id.items()
            if is_same_book_as_open_work(
                snap,
                title=w.canonical_title,
                authors=[str(a) for a in (w.authors or [])],
                openlibrary_work_id=w.openlibrary_work_id,
            )
        }
        return await self._recommend_from_snapshot(
            snap,
            limit=limit,
            include_external=include_external,
            use_persistent_db=use_persistent_db,
            cache_db=db,
            extra_exclude_ids=same_local_ids,
        )
