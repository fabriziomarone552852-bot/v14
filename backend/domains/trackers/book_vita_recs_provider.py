"""
Motore di Vita predefinito per i Consigliati Libri (v15.10.0 Blocco 3).

Ordine rigoroso:
1. Volumi della stessa saga non letti, partendo dal prossimo (supporto `1.5` e più saghe per libro;
   dentro la saga vince SEMPRE l'ordine dei volumi). Motivo: `"Prossimo della saga"`.
2. Stesso autore (a parità di motivo precedono i libri `"Da leggere"` in libreria). Motivo: `"Stesso autore"`.
3. Generi simili (a parità di motivo precedono i libri `"Da leggere"` in libreria). Motivo: `"Genere simile"`.

Garanzie:
- ZERO chiamate Big Book API;
- ZERO scritture nelle tabelle Libri;
- Query SQL costanti `O(1)` sul catalogo locale (6 query fisse);
- Arricchimento facoltativo tramite Apple Books IT / Google Books / Open Library (rispettando le loro cache);
  se le fonti esterne non rispondono, usa il catalogo locale e non restituisce mai 500.
"""
from __future__ import annotations

from decimal import Decimal
from typing import Dict, List, Optional, Sequence, Set, Tuple

from backend.core.concurrency import run_with_db_in_thread
from backend.domains.trackers import book_providers
from backend.domains.trackers.book_recs_provider_base import (
    BookRecommendationContext,
    BookWorkRecommendationItem,
    BookWorkRecommendationsResponse,
    CatalogEligibilitySnapshot,
    REASON_NEXT_IN_SAGA,
    REASON_SAME_AUTHOR,
    REASON_SIMILAR_GENRE,
    build_local_work_rec_item,
    find_local_work_by_meta,
    format_saga_position,
    load_catalog_and_user_eligibility_sync,
    normalize_authors_set,
    normalize_genres_set,
)
from backend.domains.trackers.book_schemas import BookSearchResult
from backend.domains.trackers.book_text_utils import extract_primary_author_norm, normalize_book_text
from backend.domains.trackers.book_work_models import BookWork


def _collect_saga_recommendations(
    snap: CatalogEligibilitySnapshot,
    seen_work_ids: Set[int],
    limit: int,
) -> List[BookWorkRecommendationItem]:
    open_work = snap.canonical_open_work
    open_links = snap.saga_links_by_canonical_work.get(open_work.id, [])
    if not open_links:
        return []

    # Ordina le saghe in modo deterministico (saga_id ASC)
    sorted_open_links = sorted(open_links, key=lambda sl: (sl.saga_id, sl.position if sl.position is not None else Decimal("9999")))
    out: List[BookWorkRecommendationItem] = []

    for cur_link in sorted_open_links:
        saga = snap.sagas_by_id.get(cur_link.saga_id)
        saga_name = saga.name if saga else None
        cur_pos = Decimal(cur_link.position) if cur_link.position is not None else None

        # Deduplica eventuali link sulla stessa Opera canonica dentro la stessa saga
        best_by_cid: Dict[int, Decimal] = {}
        link_by_cid: Dict[int, object] = {}
        for cid, sl in snap.saga_links_by_saga.get(cur_link.saga_id, []):
            pos_val = Decimal(sl.position) if sl.position is not None else Decimal("999999")
            if cid not in best_by_cid or pos_val < best_by_cid[cid]:
                best_by_cid[cid] = pos_val
                link_by_cid[cid] = sl

        def _saga_order_key(item: Tuple[int, Decimal]) -> Tuple[int, Decimal, int]:
            cid_k, pos_val = item
            is_unpositioned = pos_val >= Decimal("999999")
            if is_unpositioned:
                return (2, pos_val, cid_k)
            if cur_pos is not None:
                # Prima i volumi successivi (pos > cur_pos) partendo dal prossimo, poi eventuali precedenti mancanti
                bucket = 0 if pos_val > cur_pos else 1
                return (bucket, pos_val, cid_k)
            return (0, pos_val, cid_k)

        ordered_entries = sorted(best_by_cid.items(), key=_saga_order_key)
        for cid, _ in ordered_entries:
            if len(out) >= limit:
                return out
            if cid in seen_work_ids:
                continue
            work = snap.active_works_by_id.get(cid)
            if work is None:
                continue
            eligible, user_tr = snap.evaluate_work_eligibility(cid)
            if not eligible:
                continue
            sl_obj = link_by_cid[cid]
            seen_work_ids.add(cid)
            out.append(
                build_local_work_rec_item(
                    work,
                    snap,
                    reason_code="next_in_saga",
                    reason_label=REASON_NEXT_IN_SAGA,
                    user_tracking=user_tr,
                    saga_name=saga_name,
                    saga_position=format_saga_position(sl_obj),  # type: ignore[arg-type]
                )
            )
    return out


def _collect_same_author_recommendations(
    snap: CatalogEligibilitySnapshot,
    seen_work_ids: Set[int],
    limit: int,
) -> List[BookWorkRecommendationItem]:
    open_authors = normalize_authors_set(snap.canonical_open_work.authors or [])
    if not open_authors:
        return []

    candidates: List[Tuple[int, str, BookWork, Optional[object]]] = []
    for cid, work in snap.active_works_by_id.items():
        if cid in seen_work_ids:
            continue
        eligible, user_tr = snap.evaluate_work_eligibility(cid)
        if not eligible:
            continue
        if open_authors & normalize_authors_set(work.authors or []):
            # A parità di motivo precedono i libri "Da leggere" già in libreria
            in_lib_priority = 0 if user_tr is not None else 1
            candidates.append((in_lib_priority, work.normalized_title, work, user_tr))

    candidates.sort(key=lambda row: (row[0], row[1], row[2].id))
    out: List[BookWorkRecommendationItem] = []
    for _, _, work, user_tr in candidates:
        if len(out) >= limit:
            break
        seen_work_ids.add(work.id)
        out.append(
            build_local_work_rec_item(
                work,
                snap,
                reason_code="same_author",
                reason_label=REASON_SAME_AUTHOR,
                user_tracking=user_tr,  # type: ignore[arg-type]
            )
        )
    return out


def _collect_similar_genre_recommendations(
    snap: CatalogEligibilitySnapshot,
    seen_work_ids: Set[int],
    limit: int,
) -> List[BookWorkRecommendationItem]:
    open_genres = normalize_genres_set(snap.canonical_open_work.genres)
    if not open_genres:
        return []

    candidates: List[Tuple[int, int, str, BookWork, Optional[object]]] = []
    for cid, work in snap.active_works_by_id.items():
        if cid in seen_work_ids:
            continue
        eligible, user_tr = snap.evaluate_work_eligibility(cid)
        if not eligible:
            continue
        overlap = len(open_genres & normalize_genres_set(work.genres))
        if overlap > 0:
            in_lib_priority = 0 if user_tr is not None else 1
            candidates.append((in_lib_priority, -overlap, work.normalized_title, work, user_tr))

    candidates.sort(key=lambda row: (row[0], row[1], row[2], row[3].id))
    out: List[BookWorkRecommendationItem] = []
    for _, _, _, work, user_tr in candidates:
        if len(out) >= limit:
            break
        seen_work_ids.add(work.id)
        out.append(
            build_local_work_rec_item(
                work,
                snap,
                reason_code="similar_genre",
                reason_label=REASON_SIMILAR_GENRE,
                user_tracking=user_tr,  # type: ignore[arg-type]
            )
        )
    return out


def _external_result_to_rec_item(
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


async def _supplement_from_external_sources(
    snap: CatalogEligibilitySnapshot,
    seen_work_ids: Set[int],
    seen_ext_keys: Set[str],
    *,
    needed: int,
    use_persistent_db: bool,
    cache_db: Optional[object],
) -> List[BookWorkRecommendationItem]:
    """Arricchisce i consigli da Apple Books IT / Google Books / Open Library (MAI Big Book, 0 scritture DB)."""
    if needed <= 0:
        return []
    open_work = snap.canonical_open_work
    open_authors = normalize_authors_set(open_work.authors or [])
    primary_author_display = next((str(a).strip() for a in (open_work.authors or []) if str(a).strip()), None)
    open_genres_raw = [g.strip() for g in (open_work.genres or "").split(",") if g.strip()]

    queries: List[Tuple[str, str, str]] = []
    if primary_author_display and open_authors:
        queries.append((primary_author_display, "same_author", REASON_SAME_AUTHOR))
    if open_genres_raw:
        queries.append((open_genres_raw[0], "similar_genre", REASON_SIMILAR_GENRE))

    out: List[BookWorkRecommendationItem] = []
    open_norm_title = open_work.normalized_title

    for q_text, r_code, r_label in queries:
        if len(out) >= needed:
            break
        try:
            multi = await book_providers.search_three_providers(
                query=q_text,
                page=1,
                page_size=12,
                lang="it",
                use_persistent_db=use_persistent_db,
                cache_db=cache_db,
                soft_budget_seconds=2.0,
                provider_timeout_seconds=4.5,
            )
        except Exception:
            continue

        # Preferenza edizioni italiane: Apple Books IT -> Google Books (it) -> Open Library
        ordered_ext: List[BookSearchResult] = []
        for pname in ("apple_books", "google_books", "open_library"):
            ordered_ext.extend(multi.results_by_provider.get(pname, []))
        ordered_ext.sort(key=lambda r: 0 if (r.language or "").lower().startswith("it") else 1)

        for ext in ordered_ext:
            if len(out) >= needed:
                break
            norm_t = normalize_book_text(ext.title, 300)
            if not norm_t or norm_t == open_norm_title:
                continue
            if r_code == "same_author" and not (open_authors & normalize_authors_set(ext.authors)):
                continue

            local_match = find_local_work_by_meta(
                snap, isbn_13=ext.isbn_13, title=ext.title, authors=ext.authors
            )
            if local_match is not None:
                if local_match.id in seen_work_ids:
                    continue
                eligible, user_tr = snap.evaluate_work_eligibility(local_match.id)
                seen_work_ids.add(local_match.id)
                if not eligible:
                    continue
                out.append(
                    build_local_work_rec_item(
                        local_match,
                        snap,
                        reason_code=r_code,
                        reason_label=r_label,
                        user_tracking=user_tr,
                    )
                )
                continue

            dedup_sig = f"isbn:{ext.isbn_13}" if ext.isbn_13 else f"ta:{norm_t}|{extract_primary_author_norm(ext.authors, 120) or ''}"
            if dedup_sig in seen_ext_keys:
                continue
            seen_ext_keys.add(dedup_sig)
            out.append(_external_result_to_rec_item(ext, reason_code=r_code, reason_label=r_label))

    return out


class VitaBookRecommendationProvider:
    """Motore predefinito di Vita: saga -> stesso autore -> generi simili (zero chiamate Big Book)."""

    provider_id = "vita"

    async def recommend(self, ctx: BookRecommendationContext) -> BookWorkRecommendationsResponse:
        snap = await run_with_db_in_thread(
            load_catalog_and_user_eligibility_sync,
            user_id=ctx.user_id,
            open_work_id=ctx.work_id,
            db=ctx.db,
        )
        limit = max(1, min(ctx.limit, 30))
        seen_work_ids: Set[int] = {snap.canonical_open_work.id}
        recs: List[BookWorkRecommendationItem] = []

        recs.extend(_collect_saga_recommendations(snap, seen_work_ids, limit - len(recs)))
        if len(recs) < limit:
            recs.extend(_collect_same_author_recommendations(snap, seen_work_ids, limit - len(recs)))
        if len(recs) < limit:
            recs.extend(_collect_similar_genre_recommendations(snap, seen_work_ids, limit - len(recs)))

        if ctx.include_external and len(recs) < min(limit, 6):
            seen_ext_keys: Set[str] = {
                f"ta:{normalize_book_text(r.title, 300)}|{extract_primary_author_norm(r.authors, 120) or ''}"
                for r in recs
            }
            for r in recs:
                if r.isbn_13:
                    seen_ext_keys.add(f"isbn:{r.isbn_13}")
            ext_items = await _supplement_from_external_sources(
                snap,
                seen_work_ids,
                seen_ext_keys,
                needed=limit - len(recs),
                use_persistent_db=ctx.use_persistent_db,
                cache_db=ctx.db,
            )
            recs.extend(ext_items)

        msg = None if recs else "Nessun libro consigliato disponibile al momento."
        return BookWorkRecommendationsResponse(
            work_id=snap.canonical_open_work.id,
            provider=self.provider_id,
            recommendations=recs[:limit],
            fallback_used=False,
            message=msg,
        )
