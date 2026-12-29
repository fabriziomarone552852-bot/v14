"""
Servizio Liste Personali Miste (Serie TV, Film, Libri `BookWork`) — v15.10.0 Blocco 4C-2C.

Regole e garanzie:
- I Libri usano `book_work_id` (seguendo i redirect delle Opere unite), insieme a Film e Serie TV,
  senza doppioni e senza richiedere che il libro sia già in libreria (stessa regola dei Film).
- Doppio tocco sicuro anche concorrente su PostgreSQL 17 (`pg_advisory_xact_lock` + `SAVEPOINT`).
- Copertine `BookWork` risolte in 1 sola query batch `O(1)` (`resolve_book_cover`, mai salvate da Google).
- Riordino (`PATCH /items/{id}` e `POST /reorder`), rimozione, visibilità, copia ed esportazione:
  le liste `private` di altri utenti sono sempre inaccessibili (`404`/`403`) e mai esportabili.
"""
from __future__ import annotations

from typing import Dict, List, Optional, Sequence, Set
import zlib

from fastapi import HTTPException
from sqlalchemy import desc, select, text
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session, selectinload

from backend.domains.trackers import repository
from backend.domains.trackers.book_cover_utils import resolve_book_cover
from backend.domains.trackers.book_sessions_cursor_service import resolve_canonical_work_sync
from backend.domains.trackers.book_work_models import BookEdition
from backend.domains.trackers.models import MediaList, MediaListItem
from backend.domains.trackers.schemas import (
    BookSimpleResponse,
    MediaListItemResponse,
    MediaListResponse,
    TMDBMovieSimpleResponse,
    TMDBSeriesSimpleResponse,
)
from backend.domains.users.models import User


def load_book_covers_map(db: Session, items: Sequence[MediaListItem]) -> Dict[int, Optional[str]]:
    """Risolve in 1 query batch `O(1)` le copertine delle Opere presenti nelle liste."""
    work_ids: Set[int] = {
        int(it.book_work_id) for it in items if it.book_work_id is not None and it.book_work is not None
    }
    if not work_ids:
        return {}
    ed_by_work: Dict[int, BookEdition] = {}
    for ed in db.execute(
        select(BookEdition)
        .where(BookEdition.work_id.in_(work_ids))
        .order_by(desc(BookEdition.is_default_italian), BookEdition.id.asc())
    ).scalars().all():
        if ed.work_id not in ed_by_work:
            ed_by_work[ed.work_id] = ed

    covers: Dict[int, Optional[str]] = {}
    for it in items:
        if it.book_work_id is None or it.book_work is None or it.book_work_id in covers:
            continue
        w = it.book_work
        ed = ed_by_work.get(w.id)
        cov, _ = resolve_book_cover(
            edition_cover_url=ed.cover_url if ed else None,
            edition_cover_source=ed.cover_source if ed else None,
            edition_openlibrary_cover_id=ed.openlibrary_cover_id if ed else None,
            edition_openlibrary_edition_key=ed.openlibrary_edition_key if ed else None,
            work_default_cover_url=w.default_cover_url,
            work_cover_source=w.cover_source,
            edition_google_books_id=ed.google_books_id if ed else None,
        )
        covers[w.id] = cov
    return covers


def build_media_list_item_response(
    item: MediaListItem,
    *,
    book_covers: Optional[Dict[int, Optional[str]]] = None,
) -> MediaListItemResponse:
    series_resp = None
    if item.series:
        series_resp = TMDBSeriesSimpleResponse(
            tmdb_id=item.series.tmdb_id,
            title=item.series.title,
            poster_path=item.series.poster_path,
            first_air_date=item.series.first_air_date,
            genres=item.series.genres,
        )

    movie_resp = None
    if item.movie:
        movie_resp = TMDBMovieSimpleResponse(
            tmdb_id=item.movie.tmdb_id,
            title=item.movie.title,
            poster_path=item.movie.poster_path,
            backdrop_path=item.movie.backdrop_path,
            release_date=item.movie.release_date,
            genres=item.movie.genres,
        )

    book_resp = None
    if item.book_work is not None:
        w = item.book_work
        cov = book_covers.get(w.id) if book_covers is not None else w.default_cover_url
        genres_str = ", ".join(str(g) for g in (w.genres or []) if str(g).strip()) or None
        book_resp = BookSimpleResponse(
            id=w.id,
            work_id=w.id,
            title=w.canonical_title,
            poster_path=cov,
            cover_url=cov,
            authors_text=w.authors_text,
            published_year=w.first_published_year,
            genres=genres_str,
        )
    elif item.book is not None:
        book_resp = BookSimpleResponse(
            id=item.book.id,
            work_id=None,
            title=item.book.title,
            poster_path=item.book.cover_url,
            cover_url=item.book.cover_url,
            authors_text=item.book.authors_text,
            published_year=item.book.published_year,
            genres=item.book.genres,
        )

    eff_type = item.media_type or (
        "book"
        if (item.book_work_id is not None or item.book_id is not None)
        else ("movie" if item.movie_tmdb_id else "tv")
    )
    return MediaListItemResponse(
        id=item.id,
        list_id=item.list_id,
        series_tmdb_id=item.series_tmdb_id,
        movie_tmdb_id=item.movie_tmdb_id,
        book_id=item.book_id,
        book_work_id=item.book_work_id,
        media_type=eff_type,
        sort_order=item.sort_order,
        added_at=item.added_at,
        series=series_resp,
        movie=movie_resp,
        book=book_resp,
    )


def build_media_list_response(
    db: Session,
    lst: MediaList,
    *,
    book_covers: Optional[Dict[int, Optional[str]]] = None,
) -> MediaListResponse:
    covers = book_covers if book_covers is not None else load_book_covers_map(db, lst.items)
    items = sorted(
        [build_media_list_item_response(i, book_covers=covers) for i in lst.items],
        key=lambda x: (x.sort_order, x.id),
    )
    return MediaListResponse(
        id=lst.id,
        user_id=lst.user_id,
        name=lst.name,
        description=lst.description,
        visibility=lst.visibility,
        created_at=lst.created_at,
        updated_at=lst.updated_at,
        items=items,
    )


def get_user_media_lists_sync(db: Session, current_user: User) -> List[MediaListResponse]:
    lists = repository.get_media_lists(db, current_user.id)
    all_items = [it for lst in lists for it in lst.items]
    covers = load_book_covers_map(db, all_items)
    return [build_media_list_response(db, lst, book_covers=covers) for lst in lists]


def get_media_list_sync(db: Session, current_user: User, list_id: int) -> MediaListResponse:
    lst = repository.get_media_list(db, list_id, current_user.id)
    if not lst:
        raise HTTPException(status_code=404, detail="Lista non trovata")
    return build_media_list_response(db, lst)


def _acquire_list_book_lock(db: Session, list_id: int, book_work_id: int) -> None:
    if db.bind is not None and db.bind.dialect.name == "postgresql":
        k1 = zlib.crc32(f"mlist:{list_id}".encode("utf-8")) & 0x7FFFFFFF
        k2 = int(book_work_id) & 0x7FFFFFFF
        db.execute(text("SELECT pg_advisory_xact_lock(:k1, :k2)"), {"k1": k1, "k2": k2})


def add_book_work_to_media_list_sync(
    db: Session,
    *,
    current_user: User,
    lst: MediaList,
    raw_work_id: int,
    sort_order: int = 0,
) -> MediaListItemResponse:
    """Aggiunge un libro (`book_work_id`) alla lista, idempotente su doppio tocco PG17/SQLite."""
    canonical_work, _ = resolve_canonical_work_sync(db, raw_work_id)
    cid = canonical_work.id

    _acquire_list_book_lock(db, lst.id, cid)
    existing = db.execute(
        select(MediaListItem)
        .options(selectinload(MediaListItem.book_work))
        .where(MediaListItem.list_id == lst.id, MediaListItem.book_work_id == cid)
    ).scalar_one_or_none()
    if existing is not None:
        covers = load_book_covers_map(db, [existing])
        return build_media_list_item_response(existing, book_covers=covers)

    item = MediaListItem(
        list_id=lst.id,
        series_tmdb_id=None,
        movie_tmdb_id=None,
        book_id=None,
        book_work_id=cid,
        media_type="book",
        sort_order=sort_order,
    )
    try:
        with db.begin_nested():
            db.add(item)
            db.flush()
    except IntegrityError:
        existing = db.execute(
            select(MediaListItem)
            .options(selectinload(MediaListItem.book_work))
            .where(MediaListItem.list_id == lst.id, MediaListItem.book_work_id == cid)
        ).scalar_one_or_none()
        if existing is not None:
            covers = load_book_covers_map(db, [existing])
            return build_media_list_item_response(existing, book_covers=covers)
        raise

    db.commit()
    reloaded = db.execute(
        select(MediaListItem)
        .options(selectinload(MediaListItem.book_work))
        .where(MediaListItem.id == item.id)
    ).scalar_one()
    covers = load_book_covers_map(db, [reloaded])
    return build_media_list_item_response(reloaded, book_covers=covers)


# Re-export azioni condivise da `media_lists_share_service.py`
from backend.domains.trackers.media_lists_share_service import (  # noqa: E402
    copy_media_list_sync,
    export_media_list_sync,
    reorder_media_list_items_sync,
    update_media_list_item_order_sync,
)

__all__ = [
    "add_book_work_to_media_list_sync",
    "build_media_list_item_response",
    "build_media_list_response",
    "copy_media_list_sync",
    "export_media_list_sync",
    "get_media_list_sync",
    "get_user_media_lists_sync",
    "load_book_covers_map",
    "reorder_media_list_items_sync",
    "update_media_list_item_order_sync",
]
