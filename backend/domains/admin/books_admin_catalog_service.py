"""
Servizi Admin Libri per catalogo, correzione Opere/Edizioni e conteggi panoramica (Blocco 7C).
Garanzie:
- ZERO testi personali, nomi utente, recensioni o liste di altri utenti (solo metadati catalogo + conteggi).
- Ogni campo modificato o svuotato dall'Admin entra in `admin_locked_fields`, così l'arricchimento
  automatico non lo sovrascrive mai.
- ISBN controllato: in caso di conflitto con un'altra edizione restituisce `409 ISBN_CONFLICT`
  con `conflicting_work_id` e titolo per proporre l'unione (mai errore 500).
- Le scelte personali degli utenti (`custom_poster_path`, `total_pages_override`, `edition_id`)
  e le letture/sessioni passate non vengono mai toccate.
"""
from __future__ import annotations

from datetime import datetime, timezone
from typing import Dict, List, Optional, Sequence

from fastapi import HTTPException, status
from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session

from backend.domains.admin.books_admin_catalog_schemas import (
    AdminBookEditionItem,
    AdminBookEditionUpdateRequest,
    AdminBookSagaLinkBrief,
    AdminBooksOverviewCountsResponse,
    AdminBookWorkDetailItem,
    AdminBookWorksPageResponse,
    AdminBookWorkUpdateRequest,
)
from backend.domains.admin.books_admin_service import _decode_id_cursor, _encode_id_cursor
from backend.domains.trackers.book_author_identity import canonicalize_authors_list
from backend.domains.trackers.book_genre_taxonomy import normalize_genres_string
from backend.domains.trackers.book_models import UserBookLog, UserBookTracking
from backend.domains.trackers.book_saga_full_helpers import format_ordinal_label
from backend.domains.trackers.book_saga_models import BookSaga, BookWorkMergeProposal, BookWorkSaga
from backend.domains.trackers.book_text_utils import (
    extract_primary_author_norm,
    normalize_book_text,
    parse_isbn_query,
)
from backend.domains.trackers.book_work_models import BookEdition, BookWork


def get_admin_books_overview_counts(db: Session) -> AdminBooksOverviewCountsResponse:
    """Conteggi O(1) per il badge Admin (proposte in attesa, opere attive, saghe)."""
    pending = int(
        db.scalar(
            select(func.count(BookWorkMergeProposal.id)).where(
                BookWorkMergeProposal.status == "pending"
            )
        )
        or 0
    )
    works = int(
        db.scalar(select(func.count(BookWork.id)).where(BookWork.merged_into_work_id.is_(None)))
        or 0
    )
    sagas = int(db.scalar(select(func.count(BookSaga.id))) or 0)
    return AdminBooksOverviewCountsResponse(
        pending_proposals_count=pending,
        works_count=works,
        sagas_count=sagas,
    )


def _hydrate_works_details(
    db: Session,
    works: Sequence[BookWork],
) -> List[AdminBookWorkDetailItem]:
    """Idrata in O(1) (4 query fisse) edizioni, saghe e conteggi aggregati utenti/letture."""
    if not works:
        return []
    wids = [w.id for w in works]

    editions = list(
        db.execute(
            select(BookEdition)
            .where(BookEdition.work_id.in_(wids))
            .order_by(BookEdition.work_id.asc(), BookEdition.id.asc())
        ).scalars().all()
    )
    eds_by_work: Dict[int, List[BookEdition]] = {wid: [] for wid in wids}
    for ed in editions:
        eds_by_work.setdefault(ed.work_id, []).append(ed)

    # Conteggi aggregati per Opera (zero dati personali)
    work_users = {
        int(wid): int(cnt)
        for wid, cnt in db.execute(
            select(UserBookTracking.work_id, func.count(func.distinct(UserBookTracking.user_id)))
            .where(UserBookTracking.work_id.in_(wids))
            .group_by(UserBookTracking.work_id)
        ).all()
    }
    work_logs = {
        int(wid): int(cnt)
        for wid, cnt in db.execute(
            select(UserBookLog.work_id, func.count(UserBookLog.id))
            .where(UserBookLog.work_id.in_(wids))
            .group_by(UserBookLog.work_id)
        ).all()
    }
    ed_ids = [e.id for e in editions]
    ed_users: Dict[int, int] = {}
    ed_logs: Dict[int, int] = {}
    if ed_ids:
        ed_users = {
            int(eid): int(cnt)
            for eid, cnt in db.execute(
                select(UserBookTracking.edition_id, func.count(func.distinct(UserBookTracking.user_id)))
                .where(UserBookTracking.edition_id.in_(ed_ids))
                .group_by(UserBookTracking.edition_id)
            ).all()
            if eid is not None
        }
        ed_logs = {
            int(eid): int(cnt)
            for eid, cnt in db.execute(
                select(UserBookLog.edition_id, func.count(UserBookLog.id))
                .where(UserBookLog.edition_id.in_(ed_ids))
                .group_by(UserBookLog.edition_id)
            ).all()
            if eid is not None
        }

    sagas_by_work: Dict[int, List[AdminBookSagaLinkBrief]] = {wid: [] for wid in wids}
    for link, saga in db.execute(
        select(BookWorkSaga, BookSaga)
        .join(BookSaga, BookSaga.id == BookWorkSaga.saga_id)
        .where(BookWorkSaga.work_id.in_(wids))
        .order_by(BookSaga.name.asc())
    ).all():
        pos_str = link.position_label or (
            format_ordinal_label(float(link.position)) if link.position is not None else None
        )
        sagas_by_work.setdefault(link.work_id, []).append(
            AdminBookSagaLinkBrief(saga_id=saga.id, saga_name=saga.name, position=pos_str)
        )

    out: List[AdminBookWorkDetailItem] = []
    for w in works:
        w_eds = eds_by_work.get(w.id, [])
        out.append(
            AdminBookWorkDetailItem(
                id=w.id,
                canonical_title=w.canonical_title,
                original_title=w.original_title,
                authors=list(w.authors or []),
                overview=w.overview,
                overview_source=w.overview_source,
                genres=w.genres,
                first_published_year=w.first_published_year,
                italy_release_date=w.italy_release_date,
                default_cover_url=w.default_cover_url,
                cover_source=w.cover_source,
                merged_into_work_id=w.merged_into_work_id,
                saga_auto_link_blocked=bool(w.saga_auto_link_blocked),
                admin_locked_fields=list(w.admin_locked_fields or []),
                editions_count=len(w_eds),
                users_count=work_users.get(w.id, 0),
                logs_count=work_logs.get(w.id, 0),
                sagas=sagas_by_work.get(w.id, []),
                editions=[
                    AdminBookEditionItem(
                        id=e.id,
                        work_id=e.work_id,
                        title=e.title,
                        subtitle=e.subtitle,
                        publisher=e.publisher,
                        published_year=e.published_year,
                        language=e.language,
                        format=e.format or "paper",
                        binding_detail=e.binding_detail,
                        page_count=e.page_count,
                        audio_duration_minutes=e.audio_duration_minutes,
                        isbn_10=e.isbn_10,
                        isbn_13=e.isbn_13,
                        cover_url=e.cover_url,
                        cover_source=e.cover_source,
                        source=e.source or "manual",
                        is_default_italian=bool(e.is_default_italian),
                        admin_locked_fields=list(e.admin_locked_fields or []),
                        users_count=ed_users.get(e.id, 0),
                        logs_count=ed_logs.get(e.id, 0),
                    )
                    for e in w_eds
                ],
            )
        )
    return out


def list_admin_book_works(
    db: Session,
    *,
    q: Optional[str] = None,
    cursor: Optional[str] = None,
    limit: int = 20,
) -> AdminBookWorksPageResponse:
    """Elenco a cursore del catalogo Opere Libri (solo Admin, O(1) query costanti)."""
    safe_limit = max(1, min(limit, 50))
    cursor_id = _decode_id_cursor(cursor)

    base_filter = [BookWork.merged_into_work_id.is_(None)]
    clean_q = (q or "").strip()
    if clean_q:
        norm_q = normalize_book_text(clean_q, 160)
        like_raw = f"%{clean_q}%"
        like_norm = f"%{norm_q}%" if norm_q else like_raw
        isbn_match_wids = select(BookEdition.work_id).where(
            or_(BookEdition.isbn_13.ilike(like_raw), BookEdition.isbn_10.ilike(like_raw))
        )
        base_filter.append(
            or_(
                BookWork.canonical_title.ilike(like_raw),
                BookWork.normalized_title.ilike(like_norm),
                BookWork.authors_text.ilike(like_raw),
                BookWork.primary_author_norm.ilike(like_norm),
                BookWork.id.in_(isbn_match_wids),
            )
        )

    total_count = int(db.scalar(select(func.count(BookWork.id)).where(*base_filter)) or 0)

    stmt = select(BookWork).where(*base_filter)
    if cursor_id is not None:
        stmt = stmt.where(BookWork.id < cursor_id)
    stmt = stmt.order_by(BookWork.id.desc()).limit(safe_limit + 1)

    rows = list(db.execute(stmt).scalars().all())
    has_more = len(rows) > safe_limit
    page_rows = rows[:safe_limit]
    items = _hydrate_works_details(db, page_rows)
    next_cursor = _encode_id_cursor(page_rows[-1].id) if (has_more and page_rows) else None

    return AdminBookWorksPageResponse(
        items=items,
        next_cursor=next_cursor,
        has_more=has_more,
        total_count=total_count,
    )


def get_admin_book_work_detail(db: Session, *, work_id: int) -> AdminBookWorkDetailItem:
    work = db.get(BookWork, work_id)
    if work is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Opera libro non trovata.")
    return _hydrate_works_details(db, [work])[0]


def _merge_locked_fields(existing: Optional[Sequence[str]], added: Sequence[str]) -> List[str]:
    merged = {str(x).strip() for x in (existing or []) if str(x).strip()}
    for f in added:
        if f.strip():
            merged.add(f.strip())
    return sorted(merged)


def update_admin_book_work(
    db: Session,
    *,
    work_id: int,
    payload: AdminBookWorkUpdateRequest,
) -> AdminBookWorkDetailItem:
    """Corregge i metadati catalogo di un'Opera bloccando ogni campo toccato (anche se svuotato)."""
    work = db.get(BookWork, work_id)
    if work is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Opera libro non trovata.")

    fields = set(payload.model_fields_set)
    if not fields:
        return get_admin_book_work_detail(db, work_id=work.id)

    if "canonical_title" in fields and payload.canonical_title:
        work.canonical_title = payload.canonical_title.strip()
        work.normalized_title = normalize_book_text(work.canonical_title, 280)
    if "original_title" in fields:
        work.original_title = (payload.original_title or "").strip() or None
    if "authors" in fields:
        cleaned_auths = canonicalize_authors_list([a.strip() for a in (payload.authors or []) if a.strip()])
        work.authors = cleaned_auths
        work.authors_text = ", ".join(cleaned_auths) if cleaned_auths else None
        work.primary_author_norm = extract_primary_author_norm(cleaned_auths)
    if "overview" in fields:
        val = (payload.overview or "").strip() or None
        work.overview = val
        work.overview_source = "manual" if val else None
    if "genres" in fields:
        raw_g = (payload.genres or "").strip()
        work.genres = normalize_genres_string(raw_g) if raw_g else None
    if "first_published_year" in fields:
        work.first_published_year = payload.first_published_year
    if "italy_release_date" in fields:
        work.italy_release_date = payload.italy_release_date
    if "default_cover_url" in fields:
        cov = (payload.default_cover_url or "").strip() or None
        work.default_cover_url = cov
        work.cover_source = "manual" if cov else None

    work.admin_locked_fields = _merge_locked_fields(work.admin_locked_fields, sorted(fields))
    work.updated_at = datetime.now(timezone.utc)
    db.commit()
    db.refresh(work)
    return get_admin_book_work_detail(db, work_id=work.id)


def update_admin_book_edition(
    db: Session,
    *,
    edition_id: int,
    payload: AdminBookEditionUpdateRequest,
) -> AdminBookWorkDetailItem:
    """
    Corregge un'Edizione esistente:
    - Valida ISBN (10/13) e su conflitto risponde 409 con `conflicting_work_id` per proporre l'unione (mai 500).
    - Blocca in `admin_locked_fields` tutti i campi toccati (anche se svuotati).
    - Non modifica mai letture/sessioni passate né preferenze/copertine personali degli utenti.
    """
    ed = db.get(BookEdition, edition_id)
    if ed is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Edizione libro non trovata.")

    fields = set(payload.model_fields_set)
    if not fields:
        return get_admin_book_work_detail(db, work_id=ed.work_id)

    if "isbn_13" in fields or "isbn_10" in fields:
        raw_isbn = (payload.isbn_13 if "isbn_13" in fields else None) or (
            payload.isbn_10 if "isbn_10" in fields else None
        )
        raw_isbn = (raw_isbn or "").strip()
        if raw_isbn:
            info = parse_isbn_query(raw_isbn)
            if not info.valid or not info.isbn_13:
                raise HTTPException(
                    status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                    detail="ISBN non valido: controlla le cifre e il carattere di controllo.",
                )
            clash = db.execute(
                select(BookEdition).where(BookEdition.isbn_13 == info.isbn_13, BookEdition.id != ed.id)
            ).scalar_one_or_none()
            if clash is not None:
                clash_work = db.get(BookWork, clash.work_id)
                raise HTTPException(
                    status_code=status.HTTP_409_CONFLICT,
                    detail={
                        "code": "ISBN_CONFLICT",
                        "message": (
                            f"L'ISBN {info.isbn_13} appartiene già a un'altra edizione "
                            f"(\"{clash_work.canonical_title if clash_work else clash.title}\"). "
                            "Puoi unire i due libri invece di duplicare l'ISBN."
                        ),
                        "isbn_13": info.isbn_13,
                        "conflicting_edition_id": clash.id,
                        "conflicting_work_id": clash.work_id,
                        "conflicting_work_title": clash_work.canonical_title if clash_work else clash.title,
                        "same_work": clash.work_id == ed.work_id,
                    },
                )
            ed.isbn_13 = info.isbn_13
            ed.isbn_10 = info.isbn_10
        else:
            if "isbn_13" in fields:
                ed.isbn_13 = None
            if "isbn_10" in fields:
                ed.isbn_10 = None

    if "title" in fields and payload.title:
        ed.title = payload.title.strip()
    if "publisher" in fields:
        ed.publisher = (payload.publisher or "").strip() or None
    if "language" in fields:
        ed.language = (payload.language or "").strip().lower()[:16] or None
    if "format" in fields and payload.format:
        ed.format = payload.format
    if "binding_detail" in fields:
        ed.binding_detail = (payload.binding_detail or "").strip() or None
    if "page_count" in fields:
        ed.page_count = payload.page_count
    if "audio_duration_minutes" in fields:
        ed.audio_duration_minutes = payload.audio_duration_minutes
    if "published_year" in fields:
        ed.published_year = payload.published_year
    if "cover_url" in fields:
        cov = (payload.cover_url or "").strip() or None
        ed.cover_url = cov
        ed.cover_source = "manual" if cov else None

    ed.admin_locked_fields = _merge_locked_fields(ed.admin_locked_fields, sorted(fields))
    ed.updated_at = datetime.now(timezone.utc)
    db.commit()
    return get_admin_book_work_detail(db, work_id=ed.work_id)
