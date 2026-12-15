"""Idratazione batch (zero N+1) per notifiche/interazioni e avvisi broadcast."""
from __future__ import annotations

import re
from typing import Dict, List, Sequence, Set, Tuple

from sqlalchemy import select
from sqlalchemy.orm import Session

from backend.domains.notifications import schemas
from backend.domains.notifications.models import Interaction, SystemBroadcast
from backend.domains.users.models import User

_SERIES_TYPES = {
    "SERIES_REVIEW_COMMENT",
    "SERIES_REVIEW_COMMENT_THREAD",
    "SERIES_REVIEW_MENTION",
}
_EPISODE_TYPES = {
    "EPISODE_REVIEW_COMMENT",
    "EPISODE_REVIEW_COMMENT_THREAD",
    "EPISODE_REVIEW_MENTION",
}
_SEASON_TYPES = {
    "SEASON_REVIEW_COMMENT",
    "SEASON_REVIEW_COMMENT_THREAD",
    "SEASON_REVIEW_MENTION",
}
_MOVIE_TYPES = {
    "MOVIE_REVIEW_COMMENT",
    "MOVIE_REVIEW_COMMENT_THREAD",
    "MOVIE_REVIEW_MENTION",
}
_BOOK_TYPES = {
    "BOOK_REVIEW_COMMENT",
    "BOOK_REVIEW_COMMENT_THREAD",
    "BOOK_REVIEW_MENTION",
}
_DATE_RE = re.compile(r"(\d{2})/(\d{2})/(\d{4})")


def hydrate_interactions_batch(
    db: Session,
    interactions: Sequence[Interaction],
) -> List[schemas.InteractionResponse]:
    """Idrata una lista di notifiche in un numero costante di query batch."""
    if not interactions:
        return []

    author_ids: Set[int] = set()
    series_log_ids: Set[int] = set()
    episode_log_ids: Set[int] = set()
    season_log_ids: Set[int] = set()
    movie_log_ids: Set[int] = set()
    book_log_ids: Set[int] = set()
    shopping_list_ids: Set[int] = set()
    task_ids: Set[int] = set()
    event_ids: Set[int] = set()

    for int_obj in interactions:
        if int_obj.author_id is not None:
            author_ids.add(int_obj.author_id)
        ref_id = int_obj.reference_id
        if ref_id is None:
            continue
        itype = int_obj.interaction_type
        if itype in _SERIES_TYPES:
            series_log_ids.add(ref_id)
        elif itype in _EPISODE_TYPES:
            episode_log_ids.add(ref_id)
        elif itype in _SEASON_TYPES:
            season_log_ids.add(ref_id)
        elif itype in _MOVIE_TYPES:
            movie_log_ids.add(ref_id)
        elif itype in _BOOK_TYPES:
            book_log_ids.add(ref_id)
        elif itype == "SHOPPING_GROUP_NEW_LIST":
            shopping_list_ids.add(ref_id)
        elif itype == "TASK_REMINDER":
            task_ids.add(ref_id)
        elif itype == "EVENT_REMINDER":
            event_ids.add(ref_id)

    authors_map: Dict[int, Tuple[str, str | None]] = {}
    if author_ids:
        rows = db.execute(
            select(User.id, User.username, User.profile_picture_url).where(
                User.id.in_(author_ids)
            )
        ).all()
        authors_map = {uid: (uname, avatar) for uid, uname, avatar in rows}

    series_ctx: Dict[int, Tuple[str, int]] = {}
    if series_log_ids:
        from backend.domains.trackers.models import TMDBSeries, UserSeriesLog

        rows = db.execute(
            select(UserSeriesLog.id, TMDBSeries.title, TMDBSeries.tmdb_id)
            .join(TMDBSeries, TMDBSeries.tmdb_id == UserSeriesLog.series_tmdb_id)
            .where(UserSeriesLog.id.in_(series_log_ids))
        ).all()
        series_ctx = {lid: (title, tmdb_id) for lid, title, tmdb_id in rows}

    episode_ctx: Dict[int, Tuple[str, int, int]] = {}
    if episode_log_ids:
        from backend.domains.trackers.models import (
            TMDBEpisode,
            TMDBSeries,
            UserEpisodeLog,
        )

        rows = db.execute(
            select(
                UserEpisodeLog.id,
                UserEpisodeLog.episode_id,
                TMDBEpisode.season_number,
                TMDBEpisode.episode_number,
                TMDBSeries.title,
                TMDBSeries.tmdb_id,
            )
            .join(TMDBEpisode, TMDBEpisode.id == UserEpisodeLog.episode_id)
            .join(TMDBSeries, TMDBSeries.tmdb_id == TMDBEpisode.series_tmdb_id)
            .where(UserEpisodeLog.id.in_(episode_log_ids))
        ).all()
        for lid, ep_id, s_num, e_num, s_title, s_tmdb_id in rows:
            episode_ctx[lid] = (f"S{s_num}E{e_num} di {s_title}", s_tmdb_id, ep_id)

    season_ctx: Dict[int, Tuple[str, int, int]] = {}
    if season_log_ids:
        from backend.domains.trackers.models import TMDBSeries, UserSeasonLog

        rows = db.execute(
            select(
                UserSeasonLog.id,
                UserSeasonLog.season_number,
                TMDBSeries.title,
                TMDBSeries.tmdb_id,
            )
            .join(TMDBSeries, TMDBSeries.tmdb_id == UserSeasonLog.series_tmdb_id)
            .where(UserSeasonLog.id.in_(season_log_ids))
        ).all()
        for lid, s_num, s_title, s_tmdb_id in rows:
            s_label = "Episodi Speciali" if s_num == 0 else f"Stagione {s_num}"
            season_ctx[lid] = (f"{s_label} di {s_title}", s_tmdb_id, s_num)

    movie_ctx: Dict[int, Tuple[str, int]] = {}
    if movie_log_ids:
        from backend.domains.trackers.models import TMDBMovie, UserMovieLog

        rows = db.execute(
            select(UserMovieLog.id, TMDBMovie.title, TMDBMovie.tmdb_id)
            .join(TMDBMovie, TMDBMovie.tmdb_id == UserMovieLog.movie_tmdb_id)
            .where(UserMovieLog.id.in_(movie_log_ids))
        ).all()
        movie_ctx = {lid: (title, tmdb_id) for lid, title, tmdb_id in rows}

    book_ctx: Dict[int, Tuple[str, int]] = {}
    if book_log_ids:
        from backend.domains.trackers.book_models import BookCatalog, UserBookLog

        rows = db.execute(
            select(UserBookLog.id, BookCatalog.title, BookCatalog.id)
            .join(BookCatalog, BookCatalog.id == UserBookLog.book_id)
            .where(UserBookLog.id.in_(book_log_ids))
        ).all()
        book_ctx = {lid: (title, bid) for lid, title, bid in rows}

    shopping_ctx: Dict[int, str] = {}
    if shopping_list_ids:
        from backend.domains.shopping.models.lists import ShoppingList

        rows = db.execute(
            select(ShoppingList.id, ShoppingList.name).where(
                ShoppingList.id.in_(shopping_list_ids)
            )
        ).all()
        shopping_ctx = {sid: name for sid, name in rows}

    task_ctx: Dict[int, Tuple[str, str | None]] = {}
    if task_ids:
        from backend.domains.tasks.models import Task

        rows = db.execute(
            select(Task.id, Task.titolo, Task.data_scadenza).where(
                Task.id.in_(task_ids)
            )
        ).all()
        for tid, titolo, scad in rows:
            task_ctx[tid] = (titolo, scad.strftime("%Y-%m-%d") if scad else None)

    event_ctx: Dict[int, Tuple[str, str | None]] = {}
    if event_ids:
        from backend.domains.events.models import Event

        rows = db.execute(
            select(Event.id, Event.titolo, Event.data_inizio).where(
                Event.id.in_(event_ids)
            )
        ).all()
        for eid, titolo, inizio in rows:
            event_ctx[eid] = (titolo, inizio.strftime("%Y-%m-%d") if inizio else None)

    hydrated: List[schemas.InteractionResponse] = []
    for int_obj in interactions:
        int_dict = schemas.InteractionResponse.model_validate(int_obj).model_dump()
        if int_obj.author_id is not None and int_obj.author_id in authors_map:
            uname, avatar = authors_map[int_obj.author_id]
            int_dict["author_name"] = uname
            int_dict["author_avatar"] = avatar

        ref_id = int_obj.reference_id
        itype = int_obj.interaction_type
        if ref_id is not None:
            if itype in _SERIES_TYPES and ref_id in series_ctx:
                ctx_title, tmdb_id = series_ctx[ref_id]
                int_dict["context_title"] = ctx_title
                int_dict["series_tmdb_id"] = tmdb_id
            elif itype in _EPISODE_TYPES and ref_id in episode_ctx:
                ctx_title, tmdb_id, ep_id = episode_ctx[ref_id]
                int_dict["context_title"] = ctx_title
                int_dict["series_tmdb_id"] = tmdb_id
                int_dict["episode_id"] = ep_id
            elif itype in _SEASON_TYPES and ref_id in season_ctx:
                ctx_title, tmdb_id, s_num = season_ctx[ref_id]
                int_dict["context_title"] = ctx_title
                int_dict["series_tmdb_id"] = tmdb_id
                int_dict["season_number"] = s_num
            elif itype in _MOVIE_TYPES and ref_id in movie_ctx:
                ctx_title, tmdb_id = movie_ctx[ref_id]
                int_dict["context_title"] = ctx_title
                int_dict["movie_tmdb_id"] = tmdb_id
            elif itype in _BOOK_TYPES and ref_id in book_ctx:
                ctx_title, bid = book_ctx[ref_id]
                int_dict["context_title"] = ctx_title
                int_dict["book_id"] = bid
            elif itype == "SHOPPING_GROUP_NEW_LIST" and ref_id in shopping_ctx:
                int_dict["context_title"] = shopping_ctx[ref_id]
            elif itype == "TASK_REMINDER" and ref_id in task_ctx:
                titolo, scad_str = task_ctx[ref_id]
                int_dict["context_title"] = titolo
                if scad_str:
                    int_dict["target_date"] = scad_str
            elif itype == "EVENT_REMINDER" and ref_id in event_ctx:
                titolo, inizio_str = event_ctx[ref_id]
                int_dict["context_title"] = titolo
                date_match = _DATE_RE.search(int_obj.content or "")
                if date_match:
                    day_s, mon_s, year_s = date_match.groups()
                    int_dict["target_date"] = f"{year_s}-{mon_s}-{day_s}"
                elif inizio_str:
                    int_dict["target_date"] = inizio_str

        hydrated.append(schemas.InteractionResponse(**int_dict))

    return hydrated


def hydrate_interaction(db: Session, int_obj: Interaction) -> schemas.InteractionResponse:
    """Idrata una singola notifica riusando il caricatore batch (DRY)."""
    return hydrate_interactions_batch(db, [int_obj])[0]


def hydrate_broadcasts_batch(
    db: Session,
    broadcasts: Sequence[SystemBroadcast],
) -> List[schemas.SystemBroadcastResponse]:
    """Idrata una lista di avvisi broadcast in max 2 query totali."""
    if not broadcasts:
        return []

    author_ids = {b.created_by_id for b in broadcasts if b.created_by_id is not None}
    authors_map: Dict[int, str] = {}
    if author_ids:
        rows = db.execute(
            select(User.id, User.username).where(User.id.in_(author_ids))
        ).all()
        authors_map = {uid: uname for uid, uname in rows}

    return [
        schemas.SystemBroadcastResponse(
            id=b.id,
            title=b.title,
            message=b.message,
            level=b.level,
            show_popup=b.show_popup,
            is_active=b.is_active,
            created_at=b.created_at,
            expires_at=b.expires_at,
            created_by_id=b.created_by_id,
            created_by_name=authors_map.get(b.created_by_id) if b.created_by_id else None,
        )
        for b in broadcasts
    ]
