"""
Servizio di riepilogo leggero 1:1 per la libreria Libri (`GET /trackers/books/summary`, Blocco 4A).

Garanzie `PERFORMANCE_GUIDE.md`:
- ESATTAMENTE 4 query SQL fisse `O(1)` (identiche con 0, 3, 25 o 500 libri), zero `OFFSET`, zero N+1.
- Proiezione SOLO scalare: MAI trama (`overview`), note, recensioni, `private_notes`, commenti,
  citazioni o elenco sessioni.
- Copertine Google derivate a runtime da `google_books_id` (mai salvate in DB).
- Target prestazionale: `< 120 ms` server e `< 180 KB` GZip su 500 libri.
"""
from __future__ import annotations

from datetime import date
from decimal import Decimal
from functools import lru_cache
from typing import Dict, List, Optional, Tuple

from sqlalchemy import bindparam, case, desc, func, select
from sqlalchemy.orm import Session

from backend.domains.trackers.book_author_identity import canonicalize_authors_list
from backend.domains.trackers.book_cover_utils import resolve_book_cover
from backend.domains.trackers.book_genre_taxonomy import normalize_genres_string
from backend.domains.trackers.book_models import UserBookLog, UserBookTracking
from backend.domains.trackers.book_read_schemas import BookSummaryItem, BookSummarySagaBrief
from backend.domains.trackers.book_saga_models import BookSaga, BookWorkSaga
from backend.domains.trackers.book_work_models import BookEdition, BookWork
from backend.domains.trackers.media_ownership_models import UserMediaOwnership


@lru_cache(maxsize=1024)
def _cached_authors_from_text(authors_text: Optional[str]) -> Tuple[str, ...]:
    if not authors_text:
        return ()
    return tuple(canonicalize_authors_list(part.strip() for part in authors_text.split(",") if part.strip()))


def _resolve_summary_authors(authors_text: Optional[str], authors_raw: Optional[list]) -> List[str]:
    if authors_text:
        return list(_cached_authors_from_text(authors_text))
    if not authors_raw:
        return []
    return canonicalize_authors_list(str(a) for a in authors_raw if str(a).strip())


def _format_position(pos: Optional[Decimal], label: Optional[str]) -> Optional[str]:
    if label and label.strip():
        return label.strip()
    if pos is None:
        return None
    val = format(Decimal(pos).normalize(), "f")
    return val.rstrip("0").rstrip(".") if "." in val else val


# Query Core pre-costruite a livello di modulo (0 ms di costruzione/compilazione per richiesta su 500 libri)
_UID_PARAM = bindparam("uid")
_SUMMARY_BASE_ALL_STMT = (
    select(
        UserBookTracking.__table__.c.id,
        UserBookTracking.__table__.c.work_id,
        UserBookTracking.__table__.c.edition_id,
        UserBookTracking.__table__.c.status,
        UserBookTracking.__table__.c.is_rereading,
        UserBookTracking.__table__.c.current_cycle_number,
        UserBookTracking.__table__.c.preferred_format,
        UserBookTracking.__table__.c.progress_unit,
        UserBookTracking.__table__.c.current_page,
        UserBookTracking.__table__.c.progress_percent,
        UserBookTracking.__table__.c.current_minutes,
        UserBookTracking.__table__.c.total_pages_override,
        UserBookTracking.__table__.c.total_minutes_override,
        UserBookTracking.__table__.c.personal_italy_release_date,
        UserBookTracking.__table__.c.started_rome_date,
        UserBookTracking.__table__.c.obtained_at,
        UserBookTracking.__table__.c.custom_poster_path,
        UserBookTracking.__table__.c.added_at,
        UserBookTracking.__table__.c.updated_at,
        BookWork.__table__.c.canonical_title,
        BookWork.__table__.c.authors_text,
        case((BookWork.__table__.c.authors_text.is_(None), BookWork.__table__.c.authors), else_=None).label("authors_fallback"),
        BookWork.__table__.c.genres,
        BookWork.__table__.c.first_published_year,
        BookWork.__table__.c.italy_release_date,
        BookWork.__table__.c.default_cover_url,
        BookWork.__table__.c.cover_source,
        BookWork.__table__.c.openlibrary_work_id,
        BookEdition.__table__.c.format,
        BookEdition.__table__.c.language,
        BookEdition.__table__.c.page_count,
        BookEdition.__table__.c.audio_duration_minutes,
        BookEdition.__table__.c.cover_url,
        BookEdition.__table__.c.cover_source,
        BookEdition.__table__.c.openlibrary_cover_id,
        BookEdition.__table__.c.openlibrary_edition_key,
        BookEdition.__table__.c.google_books_id,
        BookEdition.__table__.c.isbn_13,
        BookEdition.__table__.c.apple_track_id,
    )
    .join(BookWork.__table__, BookWork.__table__.c.id == UserBookTracking.__table__.c.work_id)
    .outerjoin(BookEdition.__table__, BookEdition.__table__.c.id == UserBookTracking.__table__.c.edition_id)
    .where(UserBookTracking.__table__.c.user_id == _UID_PARAM, UserBookTracking.__table__.c.work_id.is_not(None))
    .order_by(desc(UserBookTracking.__table__.c.updated_at), desc(UserBookTracking.__table__.c.id))
)
_RANKED_LOGS_ALL_SQ = (
    select(
        UserBookLog.__table__.c.work_id.label("work_id"),
        UserBookLog.__table__.c.rating.label("rating"),
        UserBookLog.__table__.c.finished_rome_date.label("finished_rome_date"),
        func.row_number()
        .over(
            partition_by=UserBookLog.__table__.c.work_id,
            order_by=(desc(UserBookLog.__table__.c.finished_rome_date), desc(UserBookLog.__table__.c.id)),
        )
        .label("rn"),
    )
    .where(UserBookLog.__table__.c.user_id == _UID_PARAM, UserBookLog.__table__.c.work_id.is_not(None))
    .subquery()
)
_SUMMARY_LOGS_ALL_STMT = select(
    _RANKED_LOGS_ALL_SQ.c.work_id,
    func.count().label("read_count"),
    func.max(_RANKED_LOGS_ALL_SQ.c.finished_rome_date).label("last_finished_rome_date"),
    func.max(_RANKED_LOGS_ALL_SQ.c.rating).filter(_RANKED_LOGS_ALL_SQ.c.rn == 1).label("latest_rating"),
).group_by(_RANKED_LOGS_ALL_SQ.c.work_id)
_SUMMARY_OWN_ALL_STMT = select(
    UserMediaOwnership.__table__.c.book_work_id,
    UserMediaOwnership.__table__.c.owned_format,
).where(
    UserMediaOwnership.__table__.c.user_id == _UID_PARAM,
    UserMediaOwnership.__table__.c.media_type == "book",
    UserMediaOwnership.__table__.c.book_work_id.is_not(None),
)
_SUMMARY_SAGAS_ALL_STMT = (
    select(
        BookWorkSaga.__table__.c.work_id,
        BookSaga.__table__.c.id,
        BookSaga.__table__.c.name,
        BookWorkSaga.__table__.c.position,
        BookWorkSaga.__table__.c.position_label,
    )
    .join(BookSaga.__table__, BookSaga.__table__.c.id == BookWorkSaga.__table__.c.saga_id)
    .join(
        UserBookTracking.__table__,
        (UserBookTracking.__table__.c.work_id == BookWorkSaga.__table__.c.work_id)
        & (UserBookTracking.__table__.c.user_id == _UID_PARAM),
    )
    .order_by(BookSaga.__table__.c.id.asc(), BookWorkSaga.__table__.c.position.asc())
)


def _load_user_books_summary_rows(
    db: Session,
    *,
    user_id: int,
    work_id: Optional[int] = None,
) -> List[BookSummaryItem]:
    """
    Restituisce le righe leggere 1:1 della libreria utente (tutte o per un singolo `work_id`)
    in ESATTAMENTE 4 query SQL fisse `O(1)`.
    """
    # Query 1..4: Core pre-compilate (fast-path per tutta la libreria) o filtrate per singolo `work_id`
    conn = db.connection()
    if work_id is None:
        params = {"uid": user_id}
        base_rows = conn.execute(_SUMMARY_BASE_ALL_STMT, params).fetchall()
        log_agg_rows = conn.execute(_SUMMARY_LOGS_ALL_STMT, params).fetchall()
        own_rows = conn.execute(_SUMMARY_OWN_ALL_STMT, params).fetchall()
        saga_rows = conn.execute(_SUMMARY_SAGAS_ALL_STMT, params).fetchall()
    else:
        base_rows = conn.execute(
            _SUMMARY_BASE_ALL_STMT.where(UserBookTracking.__table__.c.work_id == work_id),
            {"uid": user_id},
        ).fetchall()
        if not base_rows:
            return []
        ranked_one_sq = (
            select(
                UserBookLog.__table__.c.work_id.label("work_id"),
                UserBookLog.__table__.c.rating.label("rating"),
                UserBookLog.__table__.c.finished_rome_date.label("finished_rome_date"),
                func.row_number()
                .over(
                    partition_by=UserBookLog.__table__.c.work_id,
                    order_by=(desc(UserBookLog.__table__.c.finished_rome_date), desc(UserBookLog.__table__.c.id)),
                )
                .label("rn"),
            )
            .where(UserBookLog.__table__.c.user_id == user_id, UserBookLog.__table__.c.work_id == work_id)
            .subquery()
        )
        log_agg_rows = conn.execute(
            select(
                ranked_one_sq.c.work_id,
                func.count().label("read_count"),
                func.max(ranked_one_sq.c.finished_rome_date).label("last_finished_rome_date"),
                func.max(ranked_one_sq.c.rating).filter(ranked_one_sq.c.rn == 1).label("latest_rating"),
            ).group_by(ranked_one_sq.c.work_id)
        ).fetchall()
        own_rows = conn.execute(
            _SUMMARY_OWN_ALL_STMT.where(UserMediaOwnership.__table__.c.book_work_id == work_id),
            {"uid": user_id},
        ).fetchall()
        saga_rows = conn.execute(
            _SUMMARY_SAGAS_ALL_STMT.where(BookWorkSaga.__table__.c.work_id == work_id),
            {"uid": user_id},
        ).fetchall()

    log_stats_by_work: Dict[int, Tuple[int, Optional[date], Optional[float]]] = {
        int(wid): (int(cnt or 0), last_fin, float(rat) if rat is not None else None)
        for wid, cnt, last_fin, rat in log_agg_rows
        if wid is not None
    }
    owned_by_work: Dict[int, List[str]] = {}
    for wid, fmt in own_rows:
        if wid is not None and fmt:
            bucket = owned_by_work.setdefault(int(wid), [])
            if fmt not in bucket:
                bucket.append(str(fmt))
    sagas_by_work: Dict[int, List[BookSummarySagaBrief]] = {}
    for wid, sid, sname, spos, slabel in saga_rows:
        sagas_by_work.setdefault(int(wid), []).append(
            BookSummarySagaBrief(
                saga_id=int(sid),
                saga_name=str(sname),
                position=_format_position(spos, slabel),
            )
        )

    items: List[BookSummaryItem] = []
    local_genres_cache: Dict[str, Optional[str]] = {}
    local_authors_cache: Dict[str, List[str]] = {}
    _construct = BookSummaryItem.model_construct
    _default_log = (0, None, None)
    for row in base_rows:
        (
            tr_id,
            work_id,
            edition_id,
            tr_status,
            is_rereading,
            cycle_num,
            pref_fmt,
            prog_unit,
            cur_page,
            prog_pct,
            cur_min,
            pages_ov,
            mins_ov,
            pers_it_date,
            started_rd,
            obtained_at,
            custom_poster,
            added_at,
            updated_at,
            canonical_title,
            authors_text,
            authors_raw,
            genres,
            first_pub_year,
            work_it_date,
            work_def_cover,
            work_cover_src,
            work_ol_id,
            ed_format,
            ed_lang,
            ed_pages,
            ed_mins,
            ed_cover_url,
            ed_cover_src,
            ed_ol_cov_id,
            ed_ol_key,
            ed_gb_id,
            ed_isbn_13,
            ed_apple_id,
        ) = row

        wid = int(work_id)
        if custom_poster or ed_cover_url or ed_ol_cov_id or ed_ol_key or work_def_cover:
            cover_url, cover_src = resolve_book_cover(
                custom_poster_path=custom_poster,
                edition_cover_url=ed_cover_url,
                edition_cover_source=ed_cover_src,
                edition_openlibrary_cover_id=ed_ol_cov_id,
                edition_openlibrary_edition_key=ed_ol_key,
                work_default_cover_url=work_def_cover,
                work_cover_source=work_cover_src,
                edition_google_books_id=ed_gb_id,
            )
        elif ed_gb_id and ed_cover_src != "google_books_no_cover":
            cover_url = f"https://books.google.com/books/content?id={ed_gb_id}&printsec=frontcover&img=1&zoom=1"
            cover_src = "google_books_runtime"
        else:
            cover_url, cover_src = None, None

        if authors_text:
            resolved_authors = local_authors_cache.get(authors_text)
            if resolved_authors is None:
                resolved_authors = list(_cached_authors_from_text(authors_text))
                local_authors_cache[authors_text] = resolved_authors
        else:
            resolved_authors = _resolve_summary_authors(None, authors_raw)

        if genres:
            if genres in local_genres_cache:
                resolved_genres = local_genres_cache[genres]
            else:
                resolved_genres = normalize_genres_string(genres)
                local_genres_cache[genres] = resolved_genres
        else:
            resolved_genres = None

        read_cnt, last_fin_rd, latest_rating = log_stats_by_work.get(wid, _default_log)
        raw_owned = owned_by_work.get(wid)
        owned_fmts = sorted(raw_owned) if raw_owned and len(raw_owned) > 1 else (raw_owned or [])
        eff_pages = pages_ov if pages_ov and pages_ov > 0 else (ed_pages if ed_pages and ed_pages > 0 else None)
        eff_mins = mins_ov if mins_ov and mins_ov > 0 else (ed_mins if ed_mins and ed_mins > 0 else None)

        items.append(
            _construct(
                tracking_id=int(tr_id),
                work_id=wid,
                edition_id=int(edition_id) if edition_id is not None else None,
                title=str(canonical_title),
                authors=resolved_authors,
                genres=resolved_genres,
                cover_url=cover_url,
                cover_source=cover_src,
                status=str(tr_status),
                is_rereading=bool(is_rereading),
                current_cycle_number=int(cycle_num or 1),
                preferred_format=pref_fmt,
                edition_format=ed_format,
                edition_language=ed_lang,
                isbn_13=ed_isbn_13,
                apple_track_id=ed_apple_id,
                google_books_id=ed_gb_id,
                openlibrary_edition_key=ed_ol_key,
                openlibrary_work_id=work_ol_id,
                progress_unit=str(prog_unit or "pages"),
                current_page=int(cur_page or 0),
                progress_percent=float(prog_pct or 0.0),
                current_minutes=int(cur_min or 0),
                effective_total_pages=eff_pages,
                effective_total_minutes=eff_mins,
                total_pages_override=pages_ov,
                total_minutes_override=mins_ov,
                my_rating=latest_rating,
                read_count=read_cnt,
                owned_formats=owned_fmts,
                is_obtained=bool(owned_fmts or obtained_at is not None),
                sagas=sagas_by_work.get(wid, []),
                first_published_year=first_pub_year,
                italy_release_date=work_it_date,
                personal_italy_release_date=pers_it_date,
                started_rome_date=started_rd,
                last_finished_rome_date=last_fin_rd,
                added_at=added_at,
                updated_at=updated_at,
            )
        )
    return items


def list_user_books_summary_sync(db: Session, *, user_id: int) -> List[BookSummaryItem]:
    """Restituisce una riga leggera 1:1 per ogni libro dell'utente in ESATTAMENTE 4 query SQL `O(1)`."""
    return _load_user_books_summary_rows(db, user_id=user_id, work_id=None)


def get_user_book_summary_item_sync(
    db: Session,
    *,
    user_id: int,
    work_id: int,
) -> Optional[BookSummaryItem]:
    """Restituisce la singola riga aggiornata `1:1` per le risposte canoniche delle mutazioni (0 GET lato client)."""
    rows = _load_user_books_summary_rows(db, user_id=user_id, work_id=work_id)
    return rows[0] if rows else None
