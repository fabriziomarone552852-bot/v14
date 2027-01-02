"""
Servizio `O(1)` per la scheda Statistiche Libri "Autori e saghe"
(`GET /trackers/books/stats/authors-sagas`, Blocco 7C-TER Parte 2).

Query SQL Core costanti (`O(1)`), ZERO chiamate HTTP esterne, nessuna migrazione DB,
riuso completo delle regole generali su autori, volumi principali, racconti e correzioni Admin.
"""
from __future__ import annotations

from datetime import date
import re
from typing import Any, Dict, List, Optional, Tuple

from sqlalchemy import or_, select
from sqlalchemy.orm import Session

from backend.core.external_cache_models import ExternalServiceCache
from backend.core.external_cache_store import make_storage_key
from backend.domains.trackers.book_author_identity import canonicalize_authors_list
from backend.domains.trackers.book_models import (
    BookAbandonedAttempt,
    UserBookLog,
    UserBookTracking,
)
from backend.domains.trackers.book_saga_full_db import (
    build_db_only_saga_item,
    match_user_book_for_saga,
)
from backend.domains.trackers.book_saga_full_helpers import (
    SAGA_ENRICH_CACHE_NS,
    SAGA_VOLUMES_CACHE_NS,
    format_ordinal_label,
)
from backend.domains.trackers.book_saga_full_rules import (
    apply_admin_saga_overrides,
    compute_saga_main_progress,
)
from backend.domains.trackers.book_saga_full_service import _build_full_saga_from_wikidata
from backend.domains.trackers.book_saga_models import BookSaga, BookWorkSaga
from backend.domains.trackers.book_stats_authors_helpers import (
    build_top_authors,
    collect_saga_suggestion_cache_keys,
    load_cached_author_photos,
    log_in_period,
    log_sort_date,
    normalize_authors_sagas_dates,
    parse_cache_payload_json,
    resolve_saga_qid_from_cached_suggestions,
)
from backend.domains.trackers.book_stats_authors_sagas_schemas import (
    BookAuthorsSagasStatsResponse,
    BookSagaStatItem,
)
from backend.domains.trackers.book_stats_dashboard_queries import (
    resolve_stats_row_cover,
    work_ids_filter_clause,
)
from backend.domains.trackers.book_text_utils import normalize_book_text
from backend.domains.trackers.book_work_models import BookEdition, BookWork

_QID_RE = re.compile(r"(Q\d+)$")


def get_book_authors_sagas_stats_sync(
    db: Session,
    *,
    user_id: int,
    start_date: Optional[date] = None,
    end_date: Optional[date] = None,
) -> BookAuthorsSagasStatsResponse:
    """Calcola "I tuoi autori" e "Le tue saghe" in query SQL Core `O(1)`, zero HTTP esterni."""
    period_active, f_start, f_end = normalize_authors_sagas_dates(start_date, end_date)
    conn = db.connection()

    tr_rows = conn.execute(
        select(
            UserBookTracking.work_id, UserBookTracking.status, UserBookTracking.custom_poster_path,
            BookWork.canonical_title, BookWork.original_title, BookWork.authors,
            BookWork.first_published_year, BookWork.default_cover_url, BookWork.cover_source,
            BookWork.openlibrary_work_id,
            BookEdition.cover_url, BookEdition.cover_source,
            BookEdition.openlibrary_cover_id, BookEdition.openlibrary_edition_key,
            BookEdition.google_books_id, BookEdition.isbn_13, BookEdition.apple_track_id,
        )
        .select_from(UserBookTracking)
        .join(BookWork, BookWork.id == UserBookTracking.work_id)
        .outerjoin(BookEdition, BookEdition.id == UserBookTracking.edition_id)
        .where(UserBookTracking.user_id == user_id, UserBookTracking.work_id.is_not(None))
    ).all()

    if not tr_rows:
        return BookAuthorsSagasStatsResponse(
            is_period_filtered=period_active, filter_start_date=f_start, filter_end_date=f_end
        )

    tracked_by_work: Dict[int, Dict[str, Any]] = {}
    for r in tr_rows:
        wid = int(r[0])
        tracked_by_work[wid] = {
            "work_id": wid,
            "status": str(r[1]),
            "title": str(r[3]),
            "original_title": r[4],
            "authors": canonicalize_authors_list(str(a) for a in (r[5] or []) if str(a).strip()),
            "published_year": r[6],
            "cover_url": resolve_stats_row_cover(r[2], r[10], r[11], r[12], r[13], r[14], r[7], r[8]),
            "cover_source": r[11] or r[8],
            "openlibrary_work_id": r[9],
            "isbn_13": r[15],
            "apple_track_id": r[16],
        }

    tracked_ids = list(tracked_by_work.keys())
    tracked_set = set(tracked_ids)
    wid_log = work_ids_filter_clause(conn, UserBookLog.work_id, tracked_ids)

    lg_rows = conn.execute(
        select(
            UserBookLog.id, UserBookLog.work_id, UserBookLog.finished_date_precision,
            UserBookLog.finished_rome_date, UserBookLog.finished_year,
        ).where(UserBookLog.user_id == user_id, UserBookLog.work_id.is_not(None), wid_log)
    ).all()
    abandoned_wids = {
        int(r[0])
        for r in conn.execute(
            select(BookAbandonedAttempt.work_id).where(BookAbandonedAttempt.user_id == user_id)
        ).all()
        if r[0] is not None
    }

    all_finish_by_work: Dict[int, Tuple[date, int]] = {}
    period_finish_by_work: Dict[int, Tuple[date, int]] = {}
    for log_id, raw_wid, raw_prec, fin_d, fin_yr in lg_rows:
        wid = int(raw_wid)
        if wid not in tracked_set:
            continue
        prec = (str(raw_prec or "day")).strip().lower()
        fy = int(fin_yr) if fin_yr is not None else None
        pair = (log_sort_date(prec, fin_d, fy), int(log_id))
        if wid not in all_finish_by_work or pair > all_finish_by_work[wid]:
            all_finish_by_work[wid] = pair
        if log_in_period(prec, fin_d, fy, f_start, f_end):
            if wid not in period_finish_by_work or pair > period_finish_by_work[wid]:
                period_finish_by_work[wid] = pair

    cached_photos = load_cached_author_photos(conn) if period_finish_by_work else {}
    total_distinct, authors_list = build_top_authors(
        period_finish_by_work=period_finish_by_work,
        tracked_by_work=tracked_by_work,
        cached_photos=cached_photos,
    )

    wid_saga = work_ids_filter_clause(conn, BookWorkSaga.work_id, tracked_ids)
    saga_subq = select(BookWorkSaga.saga_id).where(wid_saga).distinct()
    saga_rows = conn.execute(
        select(
            BookSaga.id, BookSaga.name, BookSaga.total_planned_volumes,
            BookSaga.external_saga_key, BookSaga.admin_overrides,
        ).where(BookSaga.id.in_(saga_subq))
    ).all()
    if not saga_rows:
        return BookAuthorsSagasStatsResponse(
            is_period_filtered=period_active, filter_start_date=f_start, filter_end_date=f_end,
            total_distinct_books_read=total_distinct, authors=authors_list,
        )

    user_saga_ids = [int(r[0]) for r in saga_rows]
    ws_rows = conn.execute(
        select(
            BookWorkSaga.saga_id, BookWorkSaga.work_id, BookWorkSaga.position, BookWorkSaga.position_label,
            BookWork.canonical_title, BookWork.original_title, BookWork.authors,
            BookWork.first_published_year, BookWork.default_cover_url, BookWork.cover_source,
            BookEdition.cover_url, BookEdition.cover_source,
            BookEdition.openlibrary_cover_id, BookEdition.openlibrary_edition_key,
            BookEdition.google_books_id, BookEdition.isbn_13, BookEdition.is_default_italian,
        )
        .select_from(BookWorkSaga)
        .join(BookWork, BookWork.id == BookWorkSaga.work_id)
        .outerjoin(BookEdition, BookEdition.work_id == BookWork.id)
        .where(BookWorkSaga.saga_id.in_(user_saga_ids), BookWork.merged_into_work_id.is_(None))
        .order_by(
            BookWorkSaga.position.asc().nullslast(),
            BookWork.first_published_year.asc().nullslast(),
            BookWork.id.asc(),
        )
    ).all()

    db_vols_by_saga: Dict[int, Dict[int, Dict[str, Any]]] = {sid: {} for sid in user_saga_ids}
    for r in ws_rows:
        sid, wid, is_def_it = int(r[0]), int(r[1]), bool(r[16])
        prev = db_vols_by_saga[sid].get(wid)
        if prev is not None and (prev["_is_def_it"] or not is_def_it):
            continue
        db_vols_by_saga[sid][wid] = {
            "_is_def_it": is_def_it,
            "work_id": wid,
            "title": str(r[4]),
            "original_title": r[5],
            "authors": canonicalize_authors_list(str(a) for a in (r[6] or []) if str(a).strip()),
            "position": r[3] or (format_ordinal_label(float(r[2])) if r[2] is not None else None),
            "published_year": r[7],
            "cover_url": resolve_stats_row_cover(None, r[10], r[11], r[12], r[13], r[14], r[8], r[9]),
            "cover_source": r[11] or r[9],
            "isbn_13": r[15],
        }

    cache_keys_needed: List[str] = []
    saga_qid_map: Dict[int, Optional[str]] = {}
    saga_sugg_keys_map: Dict[int, List[str]] = {}
    saga_enrich_key_map: Dict[int, str] = {}
    any_missing_qid = False
    for raw_sid, sname, _planned, ext_key, _ov in saga_rows:
        sid = int(raw_sid)
        m_qid = _QID_RE.search(str(ext_key or ""))
        qid = m_qid.group(1) if m_qid else None
        saga_qid_map[sid] = qid
        vols_for_hint = list(db_vols_by_saga.get(sid, {}).values())
        if qid:
            cache_keys_needed.append(make_storage_key(SAGA_VOLUMES_CACHE_NS, f"qid:{qid}"))
        else:
            any_missing_qid = True
            s_keys = collect_saga_suggestion_cache_keys(vols_for_hint)
            saga_sugg_keys_map[sid] = s_keys
            cache_keys_needed.extend(s_keys)
        a_hint = next((v["authors"][0] for v in vols_for_hint if v.get("authors")), None)
        norm_q = normalize_book_text(f"{sname} {a_hint or ''}", 120)
        if norm_q:
            ek = make_storage_key(SAGA_ENRICH_CACHE_NS, f"enrich:{norm_q}")
            saga_enrich_key_map[sid] = ek
            cache_keys_needed.append(ek)

    cache_by_key: Dict[str, Dict[str, Any]] = {}
    if cache_keys_needed or any_missing_qid:
        cache_cond = (
            or_(
                ExternalServiceCache.cache_key.in_(sorted(set(cache_keys_needed))),
                ExternalServiceCache.namespace == SAGA_VOLUMES_CACHE_NS,
            )
            if (any_missing_qid and cache_keys_needed)
            else (
                ExternalServiceCache.namespace == SAGA_VOLUMES_CACHE_NS
                if any_missing_qid
                else ExternalServiceCache.cache_key.in_(sorted(set(cache_keys_needed)))
            )
        )
        for ck, raw_p in conn.execute(
            select(ExternalServiceCache.cache_key, ExternalServiceCache.payload_json).where(cache_cond)
        ).all():
            cache_by_key[str(ck)] = parse_cache_payload_json(raw_p)

    user_books: List[Dict[str, Any]] = [
        {
            **meta,
            "is_read": (wid in all_finish_by_work or meta["status"] == "read"),
            "is_reading": meta["status"] == "reading",
            "is_abandoned": (meta["status"] == "dropped" or wid in abandoned_wids),
        }
        for wid, meta in tracked_by_work.items()
    ]

    in_progress: List[Tuple[date, int, BookSagaStatItem]] = []
    completed: List[Tuple[date, int, BookSagaStatItem]] = []

    for raw_sid, sname, planned_total, _ext_key, admin_ov in saga_rows:
        sid = int(raw_sid)
        db_vols = list(db_vols_by_saga.get(sid, {}).values())
        qid = saga_qid_map.get(sid) or resolve_saga_qid_from_cached_suggestions(
            saga_name=str(sname),
            suggestion_keys=saga_sugg_keys_map.get(sid, ()),
            cache_by_key=cache_by_key,
        )
        vol_payload = cache_by_key.get(make_storage_key(SAGA_VOLUMES_CACHE_NS, f"qid:{qid}")) if qid else None
        raw_wiki_vols = list(vol_payload.get("volumes") or []) if isinstance(vol_payload, dict) else []
        enrich_cands = list((cache_by_key.get(saga_enrich_key_map.get(sid, "")) or {}).get("items") or [])
        author_hint = next((v["authors"][0] for v in db_vols if v.get("authors")), None)

        if raw_wiki_vols:
            order_ok = bool(vol_payload.get("order_consistent", True)) if isinstance(vol_payload, dict) else True
            saga_item = _build_full_saga_from_wikidata(
                saga_id=sid, saga_qid=qid or "", saga_name=str(sname), source_url=None,
                raw_volumes=raw_wiki_vols, order_consistent=order_ok,
                enrich_candidates=enrich_cands, db_volumes=db_vols, user_books=user_books,
                current_work_id=None, current_title="", author_hint=author_hint,
            )
            has_reliable_source = True
        else:
            saga_item = build_db_only_saga_item(
                {"saga_id": sid, "name": str(sname), "total_planned_volumes": planned_total, "db_volumes": db_vols},
                user_books=user_books,
                canonical_wid=None,
                author_hint=author_hint,
                source_unavailable=False,
            )
            has_reliable_source = False

        if admin_ov:
            saga_item = apply_admin_saga_overrides(
                saga_item, admin_ov, user_books=user_books, current_work_id=None,
                match_user_book_fn=match_user_book_for_saga,
            )

        prog = compute_saga_main_progress(
            saga_item.volumes,
            has_reliable_source=has_reliable_source,
            planned_total=planned_total,
        )
        read_main = prog["read_main"]
        if not read_main:
            continue

        saga_work_ids = {v.work_id for v in saga_item.volumes if v.work_id is not None} | {
            int(v["work_id"]) for v in db_vols if v.get("work_id") is not None
        }
        if period_active and not any(wid in period_finish_by_work for wid in saga_work_ids):
            continue

        best_wid: Optional[int] = None
        best_pair: Tuple[date, int] = (date.min, -1)
        for wid in saga_work_ids:
            pair = all_finish_by_work.get(wid)
            if pair is not None and pair > best_pair:
                best_pair = pair
                best_wid = wid
        if best_wid is None:
            best_wid = next((v.work_id for v in read_main if v.work_id is not None), None)
        if best_wid is None:
            continue

        read_count = prog["read_count"]
        total_reliable = prog["total_reliable"]
        total_main = prog["total_volumes"]
        is_completed = prog["is_completed"]
        pct = prog["percentage"]
        next_vol = prog["next_volume"]
        cover_url = next((v.cover_url for v in saga_item.volumes if v.cover_url), None) or (
            tracked_by_work[best_wid].get("cover_url") if best_wid in tracked_by_work else None
        )

        item = BookSagaStatItem(
            saga_id=sid, name=str(sname), cover_url=cover_url, read_volumes=read_count,
            total_volumes=total_main, total_reliable=total_reliable, percentage=pct,
            is_completed=is_completed,
            next_volume_title=None if is_completed else (next_vol.title if next_vol else None),
            next_volume_position=None if is_completed else (next_vol.position if next_vol else None),
            last_read_work_id=best_wid,
            last_read_date=best_pair[0].isoformat() if best_pair[0] > date.min else None,
        )
        (completed if is_completed else in_progress).append((best_pair[0], best_pair[1], item))

    in_progress.sort(key=lambda e: (-e[0].toordinal(), -e[1], e[2].name.casefold()))
    completed.sort(key=lambda e: (-e[0].toordinal(), -e[1], e[2].name.casefold()))
    return BookAuthorsSagasStatsResponse(
        is_period_filtered=period_active, filter_start_date=f_start, filter_end_date=f_end,
        total_distinct_books_read=total_distinct, authors=authors_list,
        in_progress_sagas=[e[2] for e in in_progress],
        completed_sagas=[e[2] for e in completed],
    )
