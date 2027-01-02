"""
Servizio di lettura `O(1)` per Saghe Libri N:M (`GET /sagas-summary` e `GET /sagas/{saga_id}`) — Blocco 4C-1.
Le mutazioni (creazione, collegamento, modifica/scollegamento/eliminazione Admin) sono in
`book_saga_mutations.py` (e re-esportate qui per un unico punto di import).
"""
from __future__ import annotations

from decimal import Decimal
from typing import Dict, List, Optional, Sequence, Set, Tuple

from fastapi import HTTPException, status
from sqlalchemy import desc, func, select
from sqlalchemy.orm import Session

from backend.domains.trackers.book_cover_utils import resolve_book_cover
from backend.domains.trackers.book_models import UserBookLog, UserBookTracking
from backend.domains.trackers.book_saga_models import BookSaga, BookWorkSaga
from backend.domains.trackers.book_social_schemas import (
    BookSagaNextVolumeInfo,
    BookSagaSummaryItem,
    BookSagaWorkItem,
)
from backend.domains.trackers.book_work_models import BookEdition, BookWork
from backend.domains.trackers.media_ownership_models import UserMediaOwnership


def _format_pos(pos: Optional[Decimal], label: Optional[str]) -> Optional[str]:
    if label and label.strip():
        return label.strip()
    if pos is None:
        return None
    val = format(Decimal(pos).normalize(), "f")
    return val.rstrip("0").rstrip(".") if "." in val else val


def build_sagas_summary_for_ids(
    db: Session,
    *,
    user_id: int,
    sagas: Sequence[BookSaga],
) -> List[BookSagaSummaryItem]:
    """Costruisce i riepiloghi completi di N saghe in ESATTAMENTE 5 query batch aggiuntive (`O(1)`)."""
    if not sagas:
        return []
    saga_ids = [s.id for s in sagas]

    link_rows = db.execute(
        select(BookWorkSaga, BookWork)
        .join(BookWork, BookWork.id == BookWorkSaga.work_id)
        .where(BookWorkSaga.saga_id.in_(saga_ids), BookWork.merged_into_work_id.is_(None))
    ).all()

    links_by_saga: Dict[int, List[Tuple[BookWorkSaga, BookWork]]] = {sid: [] for sid in saga_ids}
    all_work_ids: Set[int] = set()
    for link, work in link_rows:
        links_by_saga.setdefault(link.saga_id, []).append((link, work))
        all_work_ids.add(work.id)

    work_id_list = sorted(all_work_ids)

    trackings_by_work: Dict[int, UserBookTracking] = {}
    if work_id_list:
        for tr in db.execute(
            select(UserBookTracking).where(
                UserBookTracking.user_id == user_id,
                UserBookTracking.work_id.in_(work_id_list),
            )
        ).scalars().all():
            if tr.work_id is not None:
                trackings_by_work[tr.work_id] = tr

    reads_by_work: Dict[int, int] = {}
    if work_id_list:
        for wid, cnt in db.execute(
            select(UserBookLog.work_id, func.count(UserBookLog.id))
            .where(UserBookLog.user_id == user_id, UserBookLog.work_id.in_(work_id_list))
            .group_by(UserBookLog.work_id)
        ).all():
            if wid is not None:
                reads_by_work[int(wid)] = int(cnt or 0)

    owned_by_work: Dict[int, List[str]] = {}
    if work_id_list:
        for wid, fmt in db.execute(
            select(UserMediaOwnership.book_work_id, UserMediaOwnership.owned_format).where(
                UserMediaOwnership.user_id == user_id,
                UserMediaOwnership.media_type == "book",
                UserMediaOwnership.book_work_id.in_(work_id_list),
            )
        ).all():
            if wid is not None and fmt:
                bucket = owned_by_work.setdefault(int(wid), [])
                if fmt not in bucket:
                    bucket.append(str(fmt))

    editions_by_work: Dict[int, List[BookEdition]] = {}
    if work_id_list:
        for ed in db.execute(
            select(BookEdition)
            .where(BookEdition.work_id.in_(work_id_list))
            .order_by(desc(BookEdition.is_default_italian), BookEdition.id.asc())
        ).scalars().all():
            editions_by_work.setdefault(ed.work_id, []).append(ed)

    out: List[BookSagaSummaryItem] = []
    for saga in sagas:
        sorted_pairs = sorted(
            links_by_saga.get(saga.id, []),
            key=lambda pair: (
                pair[0].position is None,
                Decimal(pair[0].position) if pair[0].position is not None else Decimal("999999"),
                pair[1].normalized_title,
                pair[1].id,
            ),
        )

        work_items: List[BookSagaWorkItem] = []
        abandoned_vols: List[BookSagaNextVolumeInfo] = []
        next_vol: Optional[BookSagaNextVolumeInfo] = None
        next_readable_vol: Optional[BookSagaNextVolumeInfo] = None
        present_ints: Set[int] = set()
        read_ints: Set[int] = set()
        read_cnt, reading_cnt, abandoned_cnt, owned_cnt = 0, 0, 0, 0

        for link, work in sorted_pairs:
            tr = trackings_by_work.get(work.id)
            in_lib = tr is not None
            u_status = tr.status if tr is not None else None
            is_read = bool(in_lib and (u_status == "read" or reads_by_work.get(work.id, 0) > 0))
            is_reading = bool(in_lib and u_status in ("reading", "on_hold"))
            is_abandoned = bool(in_lib and u_status == "dropped")
            owned_fmts = sorted(owned_by_work.get(work.id, [])) if in_lib else []
            is_owned = bool(owned_fmts or (tr is not None and tr.obtained_at is not None))

            if is_read:
                read_cnt += 1
            if is_reading:
                reading_cnt += 1
            if is_abandoned:
                abandoned_cnt += 1
            if is_owned:
                owned_cnt += 1

            pos_dec = Decimal(link.position) if link.position is not None else None
            if pos_dec is not None and pos_dec >= 1 and pos_dec == Decimal(int(pos_dec)):
                p_int = int(pos_dec)
                present_ints.add(p_int)
                if is_read:
                    read_ints.add(p_int)

            eds = editions_by_work.get(work.id, [])
            chosen_ed = next((e for e in eds if tr and e.id == tr.edition_id), eds[0] if eds else None)
            cov_url, _ = resolve_book_cover(
                custom_poster_path=tr.custom_poster_path if tr else None,
                edition_cover_url=chosen_ed.cover_url if chosen_ed else None,
                edition_cover_source=chosen_ed.cover_source if chosen_ed else None,
                edition_openlibrary_cover_id=chosen_ed.openlibrary_cover_id if chosen_ed else None,
                edition_openlibrary_edition_key=chosen_ed.openlibrary_edition_key if chosen_ed else None,
                work_default_cover_url=work.default_cover_url,
                work_cover_source=work.cover_source,
                edition_google_books_id=chosen_ed.google_books_id if chosen_ed else None,
            )
            pos_str = _format_pos(pos_dec, link.position_label)
            work_items.append(
                BookSagaWorkItem(
                    work_id=work.id,
                    canonical_title=work.canonical_title,
                    authors=[str(a) for a in (work.authors or []) if str(a).strip()],
                    cover_url=cov_url,
                    position=pos_str,
                    position_numeric=float(pos_dec) if pos_dec is not None else None,
                    position_label=link.position_label,
                    in_user_library=in_lib,
                    user_status=u_status,
                    is_read=is_read,
                    is_reading=is_reading,
                    is_abandoned=is_abandoned,
                    owned_formats=owned_fmts,
                    is_obtained=is_owned,
                )
            )

            if is_abandoned:
                abandoned_vols.append(
                    BookSagaNextVolumeInfo(
                        work_id=work.id,
                        canonical_title=work.canonical_title,
                        position=pos_str,
                        user_status=u_status,
                        status_label="Abbandonato",
                        display_label=f"Abbandonato: {pos_str}" if pos_str else "Abbandonato",
                        is_reading=False,
                        is_abandoned=True,
                    )
                )

            if next_vol is None and not is_read:
                lbl = "In lettura" if is_reading else ("Abbandonato" if is_abandoned else ("Da leggere" if in_lib else "Non in libreria"))
                if is_abandoned:
                    disp = f"Abbandonato: {pos_str}" if pos_str else "Abbandonato"
                elif is_reading:
                    disp = f"In lettura: {pos_str}" if pos_str else "In lettura"
                else:
                    disp = f"Prossimo: {pos_str}" if pos_str else lbl
                next_vol = BookSagaNextVolumeInfo(
                    work_id=work.id,
                    canonical_title=work.canonical_title,
                    position=pos_str,
                    user_status=u_status,
                    status_label=lbl,
                    display_label=disp,
                    is_reading=is_reading,
                    is_abandoned=is_abandoned,
                )
            elif (
                next_vol is not None
                and next_vol.is_abandoned
                and next_readable_vol is None
                and not is_read
                and not is_abandoned
            ):
                lbl = "In lettura" if is_reading else ("Da leggere" if in_lib else "Non in libreria")
                next_readable_vol = BookSagaNextVolumeInfo(
                    work_id=work.id,
                    canonical_title=work.canonical_title,
                    position=pos_str,
                    user_status=u_status,
                    status_label=lbl,
                    display_label=f"Prossimo possibile: {pos_str}" if pos_str else "Prossimo possibile",
                    is_reading=is_reading,
                    is_abandoned=False,
                )

        upper = max(max(present_ints, default=0), int(saga.total_planned_volumes or 0))
        missing_vols = [n for n in range(1, upper + 1) if n not in present_ints]

        is_complete: Optional[bool] = None
        if saga.total_planned_volumes is not None and saga.total_planned_volumes > 0:
            planned_range = set(range(1, int(saga.total_planned_volumes) + 1))
            is_complete = bool(not missing_vols and planned_range.issubset(read_ints) and next_vol is None)

        out.append(
            BookSagaSummaryItem(
                saga_id=saga.id,
                name=saga.name,
                description=saga.description,
                total_planned_volumes=saga.total_planned_volumes,
                known_works_count=len(work_items),
                read_count=read_cnt,
                reading_count=reading_cnt,
                abandoned_count=abandoned_cnt,
                owned_count=owned_cnt,
                is_complete=is_complete,
                next_volume=next_vol,
                next_readable_volume=next_readable_vol,
                abandoned_volumes=abandoned_vols,
                missing_volumes=missing_vols,
                works=work_items,
            )
        )
    return out


def get_user_sagas_summary_sync(db: Session, *, user_id: int) -> List[BookSagaSummaryItem]:
    """Restituisce tutte le saghe presenti nella libreria dell'utente in query SQL fisse `O(1)`."""
    saga_ids_subq = (
        select(BookWorkSaga.saga_id)
        .join(
            UserBookTracking,
            (UserBookTracking.work_id == BookWorkSaga.work_id) & (UserBookTracking.user_id == user_id),
        )
        .distinct()
    )
    sagas = list(
        db.execute(
            select(BookSaga)
            .where(BookSaga.id.in_(saga_ids_subq))
            .order_by(BookSaga.normalized_name.asc(), BookSaga.id.asc())
        ).scalars().all()
    )
    return build_sagas_summary_for_ids(db, user_id=user_id, sagas=sagas)


def get_single_saga_summary_sync(db: Session, *, user_id: int, saga_id: int) -> BookSagaSummaryItem:
    saga = db.get(BookSaga, saga_id)
    if saga is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Saga non trovata.")
    return build_sagas_summary_for_ids(db, user_id=user_id, sagas=[saga])[0]


# Re-export mutazioni da `book_saga_mutations.py`
from backend.domains.trackers.book_saga_mutations import (  # noqa: E402
    create_book_saga_sync,
    delete_book_saga_admin_sync,
    link_work_to_saga_sync,
    preview_delete_book_saga_admin_sync,
    unlink_work_from_saga_admin_sync,
    update_book_saga_admin_sync,
)

__all__ = [
    "build_sagas_summary_for_ids",
    "create_book_saga_sync",
    "delete_book_saga_admin_sync",
    "get_single_saga_summary_sync",
    "get_user_sagas_summary_sync",
    "link_work_to_saga_sync",
    "preview_delete_book_saga_admin_sync",
    "unlink_work_from_saga_admin_sync",
    "update_book_saga_admin_sync",
]
