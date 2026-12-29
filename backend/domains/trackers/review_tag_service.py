"""
Shared helper service for Media Review Tags (TV Series & Movies).
Associates UserCategory entries (genre=CategoryGenre.MEDIA_TAG) with
UserSeriesLog and UserMovieLog records (explicitly excluding episode/season logs).
"""
from __future__ import annotations

from typing import Any, Dict, List, Optional, Sequence

from fastapi import HTTPException, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from backend.domains.categories.models import CategoryGenre, UserCategory
from backend.domains.trackers.models import TrackerReviewTag


def _dedupe_preserve_order(ids: Sequence[int]) -> List[int]:
    seen = set()
    ordered: List[int] = []
    for item_id in ids:
        if item_id not in seen:
            seen.add(item_id)
            ordered.append(item_id)
    return ordered


def validate_media_tag_ids(
    db: Session,
    user_id: int,
    tag_ids: Sequence[int],
) -> List[int]:
    """
    Deduplica preservando l'ordine e verifica che tutti i tag appartengano
    all'utente con genre == CategoryGenre.MEDIA_TAG (6).
    """
    unique_ids = _dedupe_preserve_order(tag_ids)
    if not unique_ids:
        return []

    valid_categories = list(
        db.execute(
            select(UserCategory).where(
                UserCategory.id.in_(unique_ids),
                UserCategory.user_id == user_id,
                UserCategory.genre == CategoryGenre.MEDIA_TAG,
            )
        )
        .scalars()
        .all()
    )
    valid_ids = {cat.id for cat in valid_categories}
    if len(valid_ids) != len(unique_ids):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Uno o più tag media selezionati non sono validi.",
        )
    return unique_ids


def sync_review_tags(
    db: Session,
    user_id: int,
    tag_ids: Sequence[int],
    *,
    series_log_id: Optional[int] = None,
    movie_log_id: Optional[int] = None,
    book_log_id: Optional[int] = None,
    commit: bool = True,
) -> None:
    """
    Sincronizza i tag associati a una recensione Serie TV, Film o Libro.
    Valida proprietà e genre=MEDIA_TAG (6) prima di salvare.
    """
    provided = [x is not None for x in (series_log_id, movie_log_id, book_log_id)]
    if sum(provided) != 1:
        raise ValueError("Specificare esattamente uno tra series_log_id, movie_log_id e book_log_id.")

    unique_ids = validate_media_tag_ids(db, user_id, tag_ids)

    if series_log_id is not None:
        target_col = TrackerReviewTag.series_log_id
        target_val = series_log_id
    elif movie_log_id is not None:
        target_col = TrackerReviewTag.movie_log_id
        target_val = movie_log_id
    else:
        target_col = TrackerReviewTag.book_log_id
        target_val = book_log_id

    existing_links = list(
        db.execute(select(TrackerReviewTag).where(target_col == target_val))
        .scalars()
        .all()
    )
    existing_by_cat = {link.category_id: link for link in existing_links}
    desired_set = set(unique_ids)

    for cat_id, link in existing_by_cat.items():
        if cat_id not in desired_set:
            db.delete(link)

    for cat_id in unique_ids:
        if cat_id not in existing_by_cat:
            db.add(
                TrackerReviewTag(
                    user_id=user_id,
                    category_id=cat_id,
                    series_log_id=series_log_id,
                    movie_log_id=movie_log_id,
                    book_log_id=book_log_id,
                )
            )

    if commit:
        db.commit()
    else:
        db.flush()


def _get_tags_map(
    db: Session,
    target_col: Any,
    log_ids: Sequence[int],
) -> Dict[int, List[Dict[str, Any]]]:
    clean_ids = [lid for lid in _dedupe_preserve_order(log_ids) if lid > 0]
    if not clean_ids:
        return {}

    stmt = (
        select(target_col, UserCategory)
        .join(UserCategory, UserCategory.id == TrackerReviewTag.category_id)
        .where(
            target_col.in_(clean_ids),
            UserCategory.genre == CategoryGenre.MEDIA_TAG,
        )
        .order_by(TrackerReviewTag.id.asc())
    )
    rows = db.execute(stmt).all()

    tags_map: Dict[int, List[Dict[str, Any]]] = {}
    for target_id, category in rows:
        if target_id is None:
            continue
        tags_map.setdefault(int(target_id), []).append(
            {
                "id": category.id,
                "category_name": category.category_name,
                "colore": category.colore,
            }
        )
    return tags_map


def get_tags_map_for_series_logs(
    db: Session,
    series_log_ids: Sequence[int],
) -> Dict[int, List[Dict[str, Any]]]:
    """Carica in batch i tag media per una lista di log Serie TV."""
    return _get_tags_map(db, TrackerReviewTag.series_log_id, series_log_ids)


def get_tags_map_for_movie_logs(
    db: Session,
    movie_log_ids: Sequence[int],
) -> Dict[int, List[Dict[str, Any]]]:
    """Carica in batch i tag media per una lista di log Film."""
    return _get_tags_map(db, TrackerReviewTag.movie_log_id, movie_log_ids)


def get_tags_map_for_book_logs(
    db: Session,
    book_log_ids: Sequence[int],
) -> Dict[int, List[Dict[str, Any]]]:
    """Carica in batch i tag media per una lista di log Libri."""
    return _get_tags_map(db, TrackerReviewTag.book_log_id, book_log_ids)
