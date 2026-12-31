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
from typing import Dict, List, Optional, Tuple

from sqlalchemy import desc, func, select
from sqlalchemy.orm import Session

from backend.domains.trackers.book_cover_utils import resolve_book_cover
from backend.domains.trackers.book_genre_taxonomy import normalize_genres_string
from backend.domains.trackers.book_models import UserBookLog, UserBookTracking
from backend.domains.trackers.book_read_schemas import BookSummaryItem, BookSummarySagaBrief
from backend.domains.trackers.book_saga_models import BookSaga, BookWorkSaga
from backend.domains.trackers.book_work_models import BookEdition, BookWork
from backend.domains.trackers.media_ownership_models import UserMediaOwnership


def _format_position(pos: Optional[Decimal], label: Optional[str]) -> Optional[str]:
    if label and label.strip():
        return label.strip()
    if pos is None:
        return None
    val = format(Decimal(pos).normalize(), "f")
    return val.rstrip("0").rstrip(".") if "." in val else val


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
    tracking_filters = [
        UserBookTracking.user_id == user_id,
        UserBookTracking.work_id.is_not(None),
    ]
    if work_id is not None:
        tracking_filters.append(UserBookTracking.work_id == work_id)

    # Query 1: Tracking utente + campi leggeri Opera + campi leggeri Edizione scelta
    base_rows = db.execute(
        select(
            UserBookTracking.id,
            UserBookTracking.work_id,
            UserBookTracking.edition_id,
            UserBookTracking.status,
            UserBookTracking.is_rereading,
            UserBookTracking.current_cycle_number,
            UserBookTracking.preferred_format,
            UserBookTracking.progress_unit,
            UserBookTracking.current_page,
            UserBookTracking.progress_percent,
            UserBookTracking.current_minutes,
            UserBookTracking.total_pages_override,
            UserBookTracking.total_minutes_override,
            UserBookTracking.personal_italy_release_date,
            UserBookTracking.started_rome_date,
            UserBookTracking.obtained_at,
            UserBookTracking.custom_poster_path,
            UserBookTracking.added_at,
            UserBookTracking.updated_at,
            BookWork.canonical_title,
            BookWork.authors,
            BookWork.genres,
            BookWork.first_published_year,
            BookWork.italy_release_date,
            BookWork.default_cover_url,
            BookWork.cover_source,
            BookEdition.format,
            BookEdition.language,
            BookEdition.page_count,
            BookEdition.audio_duration_minutes,
            BookEdition.cover_url,
            BookEdition.cover_source,
            BookEdition.openlibrary_cover_id,
            BookEdition.openlibrary_edition_key,
            BookEdition.google_books_id,
        )
        .join(BookWork, BookWork.id == UserBookTracking.work_id)
        .outerjoin(BookEdition, BookEdition.id == UserBookTracking.edition_id)
        .where(*tracking_filters)
        .order_by(desc(UserBookTracking.updated_at), desc(UserBookTracking.id))
    ).all()

    if work_id is not None and not base_rows:
        return []

    log_filters = [UserBookLog.user_id == user_id, UserBookLog.work_id.is_not(None)]
    own_filters = [
        UserMediaOwnership.user_id == user_id,
        UserMediaOwnership.media_type == "book",
        UserMediaOwnership.book_work_id.is_not(None),
    ]
    saga_join_cond = (UserBookTracking.work_id == BookWorkSaga.work_id) & (UserBookTracking.user_id == user_id)
    if work_id is not None:
        log_filters.append(UserBookLog.work_id == work_id)
        own_filters.append(UserMediaOwnership.book_work_id == work_id)

    # Query 2: Aggregato SQL letture utente (read_count, ultima data fine e voto più recente)
    ranked_logs_sq = (
        select(
            UserBookLog.work_id.label("work_id"),
            UserBookLog.rating.label("rating"),
            UserBookLog.finished_rome_date.label("finished_rome_date"),
            func.row_number()
            .over(
                partition_by=UserBookLog.work_id,
                order_by=(desc(UserBookLog.finished_rome_date), desc(UserBookLog.id)),
            )
            .label("rn"),
        )
        .where(*log_filters)
        .subquery()
    )
    log_agg_rows = db.execute(
        select(
            ranked_logs_sq.c.work_id,
            func.count().label("read_count"),
            func.max(ranked_logs_sq.c.finished_rome_date).label("last_finished_rome_date"),
            func.max(ranked_logs_sq.c.rating).filter(ranked_logs_sq.c.rn == 1).label("latest_rating"),
        ).group_by(ranked_logs_sq.c.work_id)
    ).all()
    log_stats_by_work: Dict[int, Tuple[int, Optional[date], Optional[float]]] = {
        int(wid): (int(cnt or 0), last_fin, float(rat) if rat is not None else None)
        for wid, cnt, last_fin, rat in log_agg_rows
        if wid is not None
    }

    # Query 3: Formati posseduti "Ce l'ho" dell'utente
    own_rows = db.execute(
        select(UserMediaOwnership.book_work_id, UserMediaOwnership.owned_format).where(*own_filters)
    ).all()
    owned_by_work: Dict[int, List[str]] = {}
    for wid, fmt in own_rows:
        if wid is not None and fmt:
            bucket = owned_by_work.setdefault(int(wid), [])
            if fmt not in bucket:
                bucket.append(str(fmt))

    # Query 4: Saghe brevi per i soli libri tracciati dall'utente
    saga_stmt = (
        select(
            BookWorkSaga.work_id,
            BookSaga.id,
            BookSaga.name,
            BookWorkSaga.position,
            BookWorkSaga.position_label,
        )
        .join(BookSaga, BookSaga.id == BookWorkSaga.saga_id)
        .join(UserBookTracking, saga_join_cond)
        .order_by(BookSaga.id.asc(), BookWorkSaga.position.asc())
    )
    if work_id is not None:
        saga_stmt = saga_stmt.where(BookWorkSaga.work_id == work_id)
    saga_rows = db.execute(saga_stmt).all()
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
            authors_raw,
            genres,
            first_pub_year,
            work_it_date,
            work_def_cover,
            work_cover_src,
            ed_format,
            ed_lang,
            ed_pages,
            ed_mins,
            ed_cover_url,
            ed_cover_src,
            ed_ol_cov_id,
            ed_ol_key,
            ed_gb_id,
        ) = row

        wid = int(work_id)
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
        read_cnt, last_fin_rd, latest_rating = log_stats_by_work.get(wid, (0, None, None))
        owned_fmts = sorted(owned_by_work.get(wid, []))
        eff_pages = pages_ov if pages_ov and pages_ov > 0 else (ed_pages if ed_pages and ed_pages > 0 else None)
        eff_mins = mins_ov if mins_ov and mins_ov > 0 else (ed_mins if ed_mins and ed_mins > 0 else None)

        items.append(
            BookSummaryItem.model_construct(
                tracking_id=int(tr_id),
                work_id=wid,
                edition_id=int(edition_id) if edition_id is not None else None,
                title=str(canonical_title),
                authors=[str(a) for a in (authors_raw or []) if str(a).strip()],
                genres=normalize_genres_string(genres),
                cover_url=cover_url,
                cover_source=cover_src,
                status=str(tr_status),
                is_rereading=bool(is_rereading),
                current_cycle_number=int(cycle_num or 1),
                preferred_format=pref_fmt,
                edition_format=ed_format,
                edition_language=ed_lang,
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
