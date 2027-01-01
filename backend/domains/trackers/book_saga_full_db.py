"""
Accesso DB in sola lettura (O(1)) per la Saga completa Libri (Blocco 7B-3-BIS Punto 3).
Eseguito sempre in thread separato con sessione breve, mai durante chiamate HTTP esterne.
"""
from __future__ import annotations

from typing import Any, Dict, List, Optional, Sequence

from sqlalchemy import select

from backend.core.database import SessionLocal
from backend.domains.trackers.book_author_identity import canonicalize_authors_list
from backend.domains.trackers.book_cover_utils import resolve_book_cover
from backend.domains.trackers.book_models import (
    BookAbandonedAttempt,
    UserBookLog,
    UserBookTracking,
)
from backend.domains.trackers.book_saga_full_helpers import format_ordinal_label
from backend.domains.trackers.book_saga_models import BookSaga, BookWorkSaga
from backend.domains.trackers.book_text_utils import (
    extract_primary_author_norm,
    normalize_edition_grouping_title,
)
from backend.domains.trackers.book_work_models import BookEdition, BookWork


def load_saga_db_context_sync(
    *,
    user_id: int,
    work_id: Optional[int],
    title: Optional[str],
    author: Optional[str],
    original_title: Optional[str],
) -> Dict[str, Any]:
    """Legge in O(1) il contesto DB (Opera corrente, saghe già collegate e libreria utente)."""
    with SessionLocal() as db:
        cur_work: Optional[BookWork] = None
        if work_id and work_id > 0:
            cur_work = db.get(BookWork, work_id)
            seen: set[int] = set()
            while cur_work and cur_work.merged_into_work_id and cur_work.id not in seen:
                seen.add(cur_work.id)
                cur_work = db.get(BookWork, cur_work.merged_into_work_id)

        eff_title = (cur_work.canonical_title if cur_work else None) or (title or "").strip()
        eff_orig = (
            (cur_work.original_title if cur_work else None)
            or (original_title or "").strip()
            or None
        )
        eff_authors = (
            canonicalize_authors_list(cur_work.authors or [])
            if cur_work and cur_work.authors
            else ([author.strip()] if author and author.strip() else [])
        )

        # Saghe DB collegate all'Opera corrente
        linked_sagas: List[Dict[str, Any]] = []
        if cur_work is not None:
            saga_rows = db.execute(
                select(BookSaga)
                .join(BookWorkSaga, BookWorkSaga.saga_id == BookSaga.id)
                .where(BookWorkSaga.work_id == cur_work.id)
                .order_by(BookSaga.id.asc())
            ).scalars().all()
            if saga_rows:
                sids = [s.id for s in saga_rows]
                ws_rows = db.execute(
                    select(BookWorkSaga, BookWork)
                    .join(BookWork, BookWork.id == BookWorkSaga.work_id)
                    .where(
                        BookWorkSaga.saga_id.in_(sids),
                        BookWork.merged_into_work_id.is_(None),
                    )
                    .order_by(
                        BookWorkSaga.position.asc().nullslast(),
                        BookWork.first_published_year.asc().nullslast(),
                        BookWork.id.asc(),
                    )
                ).all()
                wids_in_sagas = [w.id for _, w in ws_rows]
                eds_by_w: Dict[int, BookEdition] = {}
                if wids_in_sagas:
                    for ed in db.execute(
                        select(BookEdition).where(BookEdition.work_id.in_(wids_in_sagas))
                    ).scalars().all():
                        prev = eds_by_w.get(ed.work_id)
                        if prev is None or (ed.is_default_italian and not prev.is_default_italian):
                            eds_by_w[ed.work_id] = ed
                by_saga: Dict[int, List[Dict[str, Any]]] = {sid: [] for sid in sids}
                for link, w in ws_rows:
                    ed = eds_by_w.get(w.id)
                    cov, cov_src = resolve_book_cover(
                        edition_cover_url=ed.cover_url if ed else None,
                        edition_cover_source=ed.cover_source if ed else None,
                        edition_openlibrary_cover_id=ed.openlibrary_cover_id if ed else None,
                        edition_openlibrary_edition_key=ed.openlibrary_edition_key if ed else None,
                        work_default_cover_url=w.default_cover_url,
                        work_cover_source=w.cover_source,
                        edition_google_books_id=ed.google_books_id if ed else None,
                    )
                    by_saga[link.saga_id].append(
                        {
                            "work_id": w.id,
                            "title": w.canonical_title,
                            "original_title": w.original_title,
                            "authors": canonicalize_authors_list(w.authors or []),
                            "position": link.position_label
                            or (
                                format_ordinal_label(float(link.position))
                                if link.position is not None
                                else None
                            ),
                            "published_year": w.first_published_year,
                            "cover_url": cov,
                            "cover_source": cov_src,
                            "isbn_13": ed.isbn_13 if ed else None,
                        }
                    )
                for s in saga_rows:
                    linked_sagas.append(
                        {
                            "saga_id": s.id,
                            "name": s.name,
                            "db_volumes": by_saga.get(s.id, []),
                        }
                    )

        # Libreria utente (per abbinare i volumi già in libreria anche con altra edizione)
        tr_rows = db.execute(
            select(UserBookTracking, BookWork)
            .join(BookWork, BookWork.id == UserBookTracking.work_id)
            .where(UserBookTracking.user_id == user_id, UserBookTracking.work_id.is_not(None))
        ).all()
        read_wids = set(
            db.execute(
                select(UserBookLog.work_id).where(
                    UserBookLog.user_id == user_id, UserBookLog.work_id.is_not(None)
                )
            ).scalars().all()
        )
        abandoned_wids = set(
            db.execute(
                select(BookAbandonedAttempt.work_id).where(BookAbandonedAttempt.user_id == user_id)
            ).scalars().all()
        )
        tr_ed_ids = [t.edition_id for t, _ in tr_rows if t.edition_id]
        tr_eds: Dict[int, BookEdition] = {}
        if tr_ed_ids:
            for ed in db.execute(
                select(BookEdition).where(BookEdition.id.in_(tr_ed_ids))
            ).scalars().all():
                tr_eds[ed.id] = ed

        user_books: List[Dict[str, Any]] = []
        for tr, w in tr_rows:
            ed = tr_eds.get(tr.edition_id) if tr.edition_id else None
            cov, cov_src = resolve_book_cover(
                custom_poster_path=tr.custom_poster_path,
                edition_cover_url=ed.cover_url if ed else None,
                edition_cover_source=ed.cover_source if ed else None,
                edition_openlibrary_cover_id=ed.openlibrary_cover_id if ed else None,
                edition_openlibrary_edition_key=ed.openlibrary_edition_key if ed else None,
                work_default_cover_url=w.default_cover_url,
                work_cover_source=w.cover_source,
                edition_google_books_id=ed.google_books_id if ed else None,
            )
            user_books.append(
                {
                    "work_id": w.id,
                    "title": w.canonical_title,
                    "original_title": w.original_title,
                    "authors": canonicalize_authors_list(w.authors or []),
                    "status": tr.status,
                    "is_read": tr.status == "read" or w.id in read_wids,
                    "is_reading": tr.status == "reading",
                    "is_abandoned": tr.status == "dropped" or w.id in abandoned_wids,
                    "cover_url": cov,
                    "cover_source": cov_src,
                    "isbn_13": ed.isbn_13 if ed else None,
                }
            )

        return {
            "canonical_work_id": cur_work.id if cur_work else None,
            "title": eff_title,
            "original_title": eff_orig,
            "authors": eff_authors,
            "linked_sagas": linked_sagas,
            "user_books": user_books,
        }


def match_user_book_for_saga(
    user_books: Sequence[Dict[str, Any]],
    *,
    work_id: Optional[int],
    it_title: Optional[str],
    en_title: Optional[str],
    author_hint: Optional[str],
) -> Optional[Dict[str, Any]]:
    """Abbina un volume della saga a un libro nella libreria utente (anche se di edizione diversa)."""
    if work_id:
        for ub in user_books:
            if ub["work_id"] == work_id:
                return ub
    norms = {
        normalize_edition_grouping_title(t, 160)
        for t in (it_title, en_title)
        if t and normalize_edition_grouping_title(t, 160)
    }
    if not norms:
        return None


def load_sibling_sagas_for_authors_sync(
    db: Any,
    authors: Sequence[str],
) -> List[Dict[str, Any]]:
    """Trova saghe già riconosciute in Vita che contengono almeno un libro dello stesso autore compatibile."""
    from backend.domains.trackers.book_author_identity import are_author_names_compatible

    rows = db.execute(
        select(BookSaga.id, BookSaga.name, BookWork.canonical_title, BookWork.original_title, BookWork.authors)
        .join(BookWorkSaga, BookWorkSaga.saga_id == BookSaga.id)
        .join(BookWork, BookWork.id == BookWorkSaga.work_id)
        .where(BookWork.merged_into_work_id.is_(None))
        .order_by(BookSaga.id.asc(), BookWork.id.asc())
    ).all()
    seen_sagas: Dict[int, Dict[str, Any]] = {}
    for sid, sname, wtitle, worig, wauthors in rows:
        sid_i = int(sid)
        if sid_i in seen_sagas:
            continue
        wa_list = [str(a).strip() for a in (wauthors or []) if str(a).strip()]
        if any(are_author_names_compatible(a, wa) for a in authors for wa in wa_list):
            seen_sagas[sid_i] = {
                "saga_id": sid_i,
                "saga_name": str(sname),
                "sample_title": str(wtitle),
                "sample_original_title": str(worig) if worig else None,
                "sample_authors": wa_list,
            }
    return list(seen_sagas.values())
    author_sn = extract_primary_author_norm([author_hint]) if author_hint else ""
    for ub in user_books:
        ub_norms = {
            normalize_edition_grouping_title(t, 160)
            for t in (ub.get("title"), ub.get("original_title"))
            if t and normalize_edition_grouping_title(t, 160)
        }
        if norms & ub_norms:
            if not author_sn:
                return ub
            ub_sn = extract_primary_author_norm(ub.get("authors") or [])
            if not ub_sn or ub_sn == author_sn:
                return ub
    return None


def load_sibling_sagas_for_authors_sync(
    db: Any,
    authors: Sequence[str],
) -> List[Dict[str, Any]]:
    """Trova saghe già riconosciute in Vita che contengono almeno un libro dello stesso autore compatibile."""
    from backend.domains.trackers.book_author_identity import are_author_names_compatible

    rows = db.execute(
        select(BookSaga.id, BookSaga.name, BookWork.canonical_title, BookWork.original_title, BookWork.authors)
        .join(BookWorkSaga, BookWorkSaga.saga_id == BookSaga.id)
        .join(BookWork, BookWork.id == BookWorkSaga.work_id)
        .where(BookWork.merged_into_work_id.is_(None))
        .order_by(BookSaga.id.asc(), BookWork.id.asc())
    ).all()
    seen_sagas: Dict[int, Dict[str, Any]] = {}
    for sid, sname, wtitle, worig, wauthors in rows:
        sid_i = int(sid)
        if sid_i in seen_sagas:
            continue
        wa_list = [str(a).strip() for a in (wauthors or []) if str(a).strip()]
        if any(are_author_names_compatible(a, wa) for a in authors for wa in wa_list):
            seen_sagas[sid_i] = {
                "saga_id": sid_i,
                "saga_name": str(sname),
                "sample_title": str(wtitle),
                "sample_original_title": str(worig) if worig else None,
                "sample_authors": wa_list,
            }
    return list(seen_sagas.values())
