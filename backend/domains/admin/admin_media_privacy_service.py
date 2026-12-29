"""Mascheramento privacy ('***') e guardie in scrittura per Liste Media private e Citazioni Admin."""
from __future__ import annotations

from datetime import datetime, timezone
from typing import List, Optional

from fastapi import HTTPException, status
from sqlalchemy import and_, case, func, literal
from sqlalchemy.orm import Session, selectinload

from backend.domains.admin.data_grid_privacy import MASKED_TEXT, can_viewer_read_owner_text
from backend.domains.trackers.models import (
    BookQuote,
    MediaList,
    MediaListItem,
    MovieQuote,
    TMDBEpisode,
    TVQuote,
)


def _is_media_list_masked(ml: MediaList, viewer_user_id: int) -> bool:
    return (
        not can_viewer_read_owner_text(viewer_user_id, ml.user_id)
        and ml.visibility == "private"
    )


def list_admin_media_lists_masked(
    db: Session,
    *,
    viewer_user_id: int,
    q: Optional[str] = None,
) -> List[dict]:
    """Elenca liste media mascherando nome/descrizione delle liste private altrui con ordinamento anti-deduzione."""
    sort_name = case(
        (
            and_(MediaList.user_id != viewer_user_id, MediaList.visibility == "private"),
            literal(MASKED_TEXT),
        ),
        else_=func.lower(func.coalesce(MediaList.name, "")),
    )
    lists = (
        db.query(MediaList)
        .options(selectinload(MediaList.user))
        .order_by(sort_name.asc(), MediaList.id.asc())
        .all()
    )
    items_counts = dict(
        db.query(MediaListItem.list_id, func.count(MediaListItem.id))
        .group_by(MediaListItem.list_id)
        .all()
    )
    trimmed_q = (q or "").strip().lower()
    results: List[dict] = []
    for ml in lists:
        masked = _is_media_list_masked(ml, viewer_user_id)
        username = ml.user.username if ml.user else f"User #{ml.user_id}"
        if trimmed_q:
            match_text = (not masked) and (
                trimmed_q in (ml.name or "").lower()
                or trimmed_q in (ml.description or "").lower()
            )
            match_meta = trimmed_q in username.lower() or str(ml.id) == trimmed_q
            if not (match_text or match_meta):
                continue
        results.append(
            {
                "id": ml.id,
                "user_id": ml.user_id,
                "username": username,
                "name": MASKED_TEXT if masked else ml.name,
                "description": (
                    (MASKED_TEXT if ml.description else None) if masked else ml.description
                ),
                "visibility": ml.visibility,
                "items_count": items_counts.get(ml.id, 0),
                "created_at": ml.created_at,
                "updated_at": ml.updated_at,
                "is_text_masked": masked,
            }
        )
    return results


def update_admin_media_list_masked(
    db: Session,
    *,
    list_id: int,
    payload,
    viewer_user_id: int,
) -> dict:
    """Aggiorna una lista media da Admin bloccando modifiche su liste private altrui (anche visibilità)."""
    ml = (
        db.query(MediaList)
        .options(selectinload(MediaList.user))
        .filter(MediaList.id == list_id)
        .first()
    )
    if not ml:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Lista multimediale non trovata",
        )

    masked = _is_media_list_masked(ml, viewer_user_id)
    fields_set = set(payload.model_fields_set)
    if masked and fields_set.intersection({"name", "description", "visibility"}):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Non puoi modificare nome, descrizione o visibilità di liste private di altri utenti.",
        )

    update_data = payload.model_dump(exclude_unset=True)
    if not masked:
        if "name" in update_data and update_data["name"] is not None:
            val = update_data["name"].strip()
            if not val:
                raise HTTPException(status_code=400, detail="Il nome lista non può essere vuoto")
            ml.name = val
        if "description" in update_data:
            ml.description = update_data["description"].strip() if update_data["description"] else None
        if "visibility" in update_data and update_data["visibility"] is not None:
            ml.visibility = update_data["visibility"]

    ml.updated_at = datetime.now(timezone.utc)
    db.commit()
    db.refresh(ml)
    items_count = db.query(func.count(MediaListItem.id)).filter(MediaListItem.list_id == ml.id).scalar() or 0
    return {
        "id": ml.id,
        "user_id": ml.user_id,
        "username": ml.user.username if ml.user else f"User #{ml.user_id}",
        "name": MASKED_TEXT if masked else ml.name,
        "description": (MASKED_TEXT if ml.description else None) if masked else ml.description,
        "visibility": ml.visibility,
        "items_count": items_count,
        "created_at": ml.created_at,
        "updated_at": ml.updated_at,
        "is_text_masked": masked,
    }


def list_admin_media_quotes_masked(
    db: Session,
    *,
    viewer_user_id: int,
    q: Optional[str] = None,
) -> List[dict]:
    """Elenca citazioni TV/Film mascherando con '***' il testo delle citazioni altrui."""
    tv_quotes = (
        db.query(TVQuote)
        .options(
            selectinload(TVQuote.user),
            selectinload(TVQuote.tmdb_episode).selectinload(TMDBEpisode.series),
        )
        .order_by(TVQuote.created_at.desc(), TVQuote.id.desc())
        .all()
    )
    movie_quotes = (
        db.query(MovieQuote)
        .options(selectinload(MovieQuote.user), selectinload(MovieQuote.tmdb_movie))
        .order_by(MovieQuote.created_at.desc(), MovieQuote.id.desc())
        .all()
    )
    book_quotes = (
        db.query(BookQuote)
        .options(
            selectinload(BookQuote.user),
            selectinload(BookQuote.work),
            selectinload(BookQuote.book),
        )
        .order_by(BookQuote.created_at.desc(), BookQuote.id.desc())
        .all()
    )

    trimmed_q = (q or "").strip().lower()
    results: List[dict] = []

    for tq in tv_quotes:
        can_read = can_viewer_read_owner_text(viewer_user_id, tq.user_id)
        ep = tq.tmdb_episode
        s_title = ep.series.title if ep and ep.series else "Serie TV"
        ep_label = f"S{ep.season_number:02d}E{ep.episode_number:02d}" if ep else ""
        full_title = f"{s_title} ({ep_label})" if ep_label else s_title
        username = tq.user.username if tq.user else f"User #{tq.user_id}"
        if trimmed_q:
            match_text = can_read and trimmed_q in (tq.quote_text or "").lower()
            match_meta = (
                trimmed_q in full_title.lower()
                or trimmed_q in username.lower()
                or str(tq.id) == trimmed_q
            )
            if not (match_text or match_meta):
                continue
        results.append(
            {
                "id": tq.id,
                "user_id": tq.user_id,
                "username": username,
                "media_type": "tv",
                "media_title": full_title,
                "quote_text": tq.quote_text if can_read else MASKED_TEXT,
                "created_at": tq.created_at,
                "updated_at": tq.updated_at,
                "is_text_masked": not can_read,
            }
        )

    for mq in movie_quotes:
        can_read = can_viewer_read_owner_text(viewer_user_id, mq.user_id)
        m = mq.tmdb_movie
        m_title = m.title if m else f"Film #{mq.movie_tmdb_id}"
        username = mq.user.username if mq.user else f"User #{mq.user_id}"
        if trimmed_q:
            match_text = can_read and trimmed_q in (mq.quote_text or "").lower()
            match_meta = (
                trimmed_q in m_title.lower()
                or trimmed_q in username.lower()
                or str(mq.id) == trimmed_q
            )
            if not (match_text or match_meta):
                continue
        results.append(
            {
                "id": mq.id,
                "user_id": mq.user_id,
                "username": username,
                "media_type": "movie",
                "media_title": m_title,
                "quote_text": mq.quote_text if can_read else MASKED_TEXT,
                "created_at": mq.created_at,
                "updated_at": mq.updated_at,
                "is_text_masked": not can_read,
            }
        )

    for bq in book_quotes:
        can_read = can_viewer_read_owner_text(viewer_user_id, bq.user_id)
        b_title = (
            bq.work.canonical_title
            if bq.work is not None
            else (bq.book.title if bq.book is not None else f"Libro #{bq.work_id or bq.book_id or bq.id}")
        )
        username = bq.user.username if bq.user else f"User #{bq.user_id}"
        if trimmed_q:
            match_text = can_read and trimmed_q in (bq.quote_text or "").lower()
            match_meta = (
                trimmed_q in b_title.lower()
                or trimmed_q in username.lower()
                or str(bq.id) == trimmed_q
            )
            if not (match_text or match_meta):
                continue
        results.append(
            {
                "id": bq.id,
                "user_id": bq.user_id,
                "username": username,
                "media_type": "book",
                "media_title": b_title,
                "quote_text": bq.quote_text if can_read else MASKED_TEXT,
                "created_at": bq.created_at,
                "updated_at": bq.updated_at,
                "is_text_masked": not can_read,
            }
        )

    results.sort(key=lambda x: (x["created_at"], x["id"]), reverse=True)
    return results


def update_admin_media_quote_masked(
    db: Session,
    *,
    media_type: str,
    quote_id: int,
    payload,
    viewer_user_id: int,
) -> dict:
    """Aggiorna una citazione TV/Film da Admin bloccando modifiche alle citazioni altrui (403)."""
    if media_type == "tv":
        tq = (
            db.query(TVQuote)
            .options(
                selectinload(TVQuote.user),
                selectinload(TVQuote.tmdb_episode).selectinload(TMDBEpisode.series),
            )
            .filter(TVQuote.id == quote_id)
            .first()
        )
        if not tq:
            raise HTTPException(status_code=404, detail="Citazione TV non trovata")
        if not can_viewer_read_owner_text(viewer_user_id, tq.user_id):
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Non puoi modificare il testo delle citazioni personali di altri utenti.",
            )
        val = payload.quote_text.strip()
        if not val:
            raise HTTPException(status_code=400, detail="Il testo della citazione non può essere vuoto")
        tq.quote_text = val
        tq.updated_at = datetime.now(timezone.utc)
        db.commit()
        db.refresh(tq)
        ep = tq.tmdb_episode
        s_title = ep.series.title if ep and ep.series else "Serie TV"
        ep_label = f"S{ep.season_number:02d}E{ep.episode_number:02d}" if ep else ""
        return {
            "id": tq.id,
            "user_id": tq.user_id,
            "username": tq.user.username if tq.user else f"User #{tq.user_id}",
            "media_type": "tv",
            "media_title": f"{s_title} ({ep_label})" if ep_label else s_title,
            "quote_text": tq.quote_text,
            "created_at": tq.created_at,
            "updated_at": tq.updated_at,
            "is_text_masked": False,
        }

    if media_type == "movie":
        mq = (
            db.query(MovieQuote)
            .options(selectinload(MovieQuote.user), selectinload(MovieQuote.tmdb_movie))
            .filter(MovieQuote.id == quote_id)
            .first()
        )
        if not mq:
            raise HTTPException(status_code=404, detail="Citazione Film non trovata")
        if not can_viewer_read_owner_text(viewer_user_id, mq.user_id):
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Non puoi modificare il testo delle citazioni personali di altri utenti.",
            )
        val = payload.quote_text.strip()
        if not val:
            raise HTTPException(status_code=400, detail="Il testo della citazione non può essere vuoto")
        mq.quote_text = val
        mq.updated_at = datetime.now(timezone.utc)
        db.commit()
        db.refresh(mq)
        m = mq.tmdb_movie
        return {
            "id": mq.id,
            "user_id": mq.user_id,
            "username": mq.user.username if mq.user else f"User #{mq.user_id}",
            "media_type": "movie",
            "media_title": m.title if m else f"Film #{mq.movie_tmdb_id}",
            "quote_text": mq.quote_text,
            "created_at": mq.created_at,
            "updated_at": mq.updated_at,
            "is_text_masked": False,
        }

    if media_type == "book":
        bq = (
            db.query(BookQuote)
            .options(
                selectinload(BookQuote.user),
                selectinload(BookQuote.work),
                selectinload(BookQuote.book),
            )
            .filter(BookQuote.id == quote_id)
            .first()
        )
        if not bq:
            raise HTTPException(status_code=404, detail="Citazione Libro non trovata")
        if not can_viewer_read_owner_text(viewer_user_id, bq.user_id):
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Non puoi modificare il testo delle citazioni personali di altri utenti.",
            )
        val = payload.quote_text.strip()
        if not val:
            raise HTTPException(status_code=400, detail="Il testo della citazione non può essere vuoto")
        bq.quote_text = val
        bq.updated_at = datetime.now(timezone.utc)
        db.commit()
        db.refresh(bq)
        b_title = (
            bq.work.canonical_title
            if bq.work is not None
            else (bq.book.title if bq.book is not None else f"Libro #{bq.work_id or bq.book_id or bq.id}")
        )
        return {
            "id": bq.id,
            "user_id": bq.user_id,
            "username": bq.user.username if bq.user else f"User #{bq.user_id}",
            "media_type": "book",
            "media_title": b_title,
            "quote_text": bq.quote_text,
            "created_at": bq.created_at,
            "updated_at": bq.updated_at,
            "is_text_masked": False,
        }

    raise HTTPException(status_code=400, detail="media_type deve essere 'tv', 'movie' o 'book'")
