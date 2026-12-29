"""
Azioni condivise sulle Liste Personali Miste: riordino, copia ed esportazione (v15.10.0 Blocco 4C-2C).
Le liste `private` di altri utenti sono sempre inaccessibili (`404`) e mai esportabili.
"""
from __future__ import annotations

from datetime import datetime, timezone
from typing import List, Optional, Set

from fastapi import HTTPException, status
from sqlalchemy import select
from sqlalchemy.orm import Session, selectinload

from backend.domains.social.permissions import are_accepted_friends
from backend.domains.trackers import repository
from backend.domains.trackers.book_sessions_cursor_service import resolve_canonical_work_sync
from backend.domains.trackers.media_lists_service import (
    build_media_list_item_response,
    build_media_list_response,
    load_book_covers_map,
)
from backend.domains.trackers.models import MediaList, MediaListItem
from backend.domains.trackers.schemas import (
    MediaListCopyRequest,
    MediaListExportItem,
    MediaListExportResponse,
    MediaListItemResponse,
    MediaListItemUpdate,
    MediaListReorderRequest,
    MediaListResponse,
)
from backend.domains.users.models import User


def update_media_list_item_order_sync(
    db: Session,
    *,
    current_user: User,
    list_id: int,
    item_id: int,
    payload: MediaListItemUpdate,
) -> MediaListItemResponse:
    lst = repository.get_media_list(db, list_id, current_user.id)
    if not lst:
        raise HTTPException(status_code=404, detail="Lista non trovata")
    item = next((x for x in lst.items if x.id == item_id), None)
    if item is None:
        raise HTTPException(status_code=404, detail="Elemento non trovato")
    if payload.sort_order is not None:
        item.sort_order = int(payload.sort_order)
        lst.updated_at = datetime.now(timezone.utc)
        db.commit()
        db.refresh(item)
    covers = load_book_covers_map(db, [item])
    return build_media_list_item_response(item, book_covers=covers)


def reorder_media_list_items_sync(
    db: Session,
    *,
    current_user: User,
    list_id: int,
    payload: MediaListReorderRequest,
) -> MediaListResponse:
    lst = repository.get_media_list(db, list_id, current_user.id)
    if not lst:
        raise HTTPException(status_code=404, detail="Lista non trovata")
    by_id = {x.id: x for x in lst.items}
    order_pos = 0
    seen: Set[int] = set()
    for iid in payload.item_ids:
        if iid in by_id and iid not in seen:
            by_id[iid].sort_order = order_pos
            seen.add(iid)
            order_pos += 1
    for it in sorted(lst.items, key=lambda x: (x.sort_order, x.id)):
        if it.id not in seen:
            it.sort_order = order_pos
            order_pos += 1
    lst.updated_at = datetime.now(timezone.utc)
    db.commit()
    lst = repository.get_media_list(db, list_id, current_user.id)
    assert lst is not None
    return build_media_list_response(db, lst)


def _load_authorized_readable_list(db: Session, current_user: User, list_id: int) -> MediaList:
    """Carica una lista solo se dell'utente o se lista non privata di un amico accettato."""
    lst = db.execute(
        select(MediaList)
        .where(MediaList.id == list_id)
        .options(
            selectinload(MediaList.items).selectinload(MediaListItem.series),
            selectinload(MediaList.items).selectinload(MediaListItem.movie),
            selectinload(MediaList.items).selectinload(MediaListItem.book),
            selectinload(MediaList.items).selectinload(MediaListItem.book_work),
        )
    ).scalar_one_or_none()
    if lst is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Lista non trovata")
    if lst.user_id == current_user.id:
        return lst
    vis = (lst.visibility or "private").strip().lower()
    if vis == "private":
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Lista non trovata")
    if not are_accepted_friends(db, current_user.id, lst.user_id):
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Lista non trovata")
    return lst


def copy_media_list_sync(
    db: Session,
    *,
    current_user: User,
    list_id: int,
    payload: Optional[MediaListCopyRequest] = None,
) -> MediaListResponse:
    """Copia una propria lista (o lista condivisa di un amico accettato) senza doppioni."""
    src = _load_authorized_readable_list(db, current_user, list_id)
    new_name = (
        payload.name.strip() if (payload and payload.name and payload.name.strip()) else f"{src.name} (Copia)"
    )[:150]
    new_vis = payload.visibility if (payload and payload.visibility) else "private"
    dst = MediaList(
        user_id=current_user.id,
        name=new_name,
        description=src.description,
        visibility=new_vis,
    )
    db.add(dst)
    db.flush()

    seen_tv: Set[int] = set()
    seen_movie: Set[int] = set()
    seen_work: Set[int] = set()
    seen_legacy_book: Set[int] = set()
    for idx, it in enumerate(sorted(src.items, key=lambda x: (x.sort_order, x.id))):
        if it.media_type == "tv" and it.series_tmdb_id is not None:
            if it.series_tmdb_id in seen_tv:
                continue
            seen_tv.add(it.series_tmdb_id)
            db.add(MediaListItem(list_id=dst.id, media_type="tv", series_tmdb_id=it.series_tmdb_id, sort_order=idx))
        elif it.media_type == "movie" and it.movie_tmdb_id is not None:
            if it.movie_tmdb_id in seen_movie:
                continue
            seen_movie.add(it.movie_tmdb_id)
            db.add(MediaListItem(list_id=dst.id, media_type="movie", movie_tmdb_id=it.movie_tmdb_id, sort_order=idx))
        elif it.book_work_id is not None:
            cw, _ = resolve_canonical_work_sync(db, it.book_work_id)
            if cw.id in seen_work:
                continue
            seen_work.add(cw.id)
            db.add(MediaListItem(list_id=dst.id, media_type="book", book_work_id=cw.id, sort_order=idx))
        elif it.book_id is not None:
            if it.book_id in seen_legacy_book:
                continue
            seen_legacy_book.add(it.book_id)
            db.add(MediaListItem(list_id=dst.id, media_type="book", book_id=it.book_id, sort_order=idx))

    db.commit()
    reloaded = repository.get_media_list(db, dst.id, current_user.id)
    assert reloaded is not None
    return build_media_list_response(db, reloaded)


def export_media_list_sync(
    db: Session,
    *,
    current_user: User,
    list_id: int,
) -> MediaListExportResponse:
    """Esporta una lista (propria o condivisa di un amico accettato) senza dati personali privati."""
    lst = _load_authorized_readable_list(db, current_user, list_id)
    built = build_media_list_response(db, lst)
    export_items: List[MediaListExportItem] = []
    for it in built.items:
        if it.media_type == "tv" and it.series is not None:
            export_items.append(
                MediaListExportItem(
                    media_type="tv",
                    title=it.series.title,
                    series_tmdb_id=it.series.tmdb_id,
                    year=it.series.first_air_date.isoformat()[:4] if it.series.first_air_date else None,
                    sort_order=it.sort_order,
                )
            )
        elif it.media_type == "movie" and it.movie is not None:
            export_items.append(
                MediaListExportItem(
                    media_type="movie",
                    title=it.movie.title,
                    movie_tmdb_id=it.movie.tmdb_id,
                    year=it.movie.release_date.isoformat()[:4] if it.movie.release_date else None,
                    sort_order=it.sort_order,
                )
            )
        elif it.media_type == "book" and it.book is not None:
            export_items.append(
                MediaListExportItem(
                    media_type="book",
                    title=it.book.title,
                    book_work_id=it.book_work_id,
                    authors=it.book.authors_text,
                    year=str(it.book.published_year) if it.book.published_year else None,
                    sort_order=it.sort_order,
                )
            )
    return MediaListExportResponse(
        list_id=lst.id,
        name=lst.name,
        description=lst.description,
        visibility=lst.visibility,
        exported_at=datetime.now(timezone.utc),
        items=export_items,
    )
