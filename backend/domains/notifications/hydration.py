"""Idratazione batch (zero N+1) autorizzata per notifiche/interazioni e avvisi broadcast."""
from __future__ import annotations

import re
from typing import Dict, List, Optional, Sequence, Set

from sqlalchemy import select
from sqlalchemy.orm import Session

from backend.domains.notifications import schemas
from backend.domains.notifications.hydration_loaders import (
    HydrationContextMaps,
    load_authors_map,
    load_review_contexts,
    load_shopping_and_agenda_contexts,
)
from backend.domains.notifications.models import Interaction, SystemBroadcast
from backend.domains.users.models import User

_SERIES_TYPES = {"SERIES_REVIEW_COMMENT", "SERIES_REVIEW_COMMENT_THREAD", "SERIES_REVIEW_MENTION"}
_EPISODE_TYPES = {"EPISODE_REVIEW_COMMENT", "EPISODE_REVIEW_COMMENT_THREAD", "EPISODE_REVIEW_MENTION"}
_SEASON_TYPES = {"SEASON_REVIEW_COMMENT", "SEASON_REVIEW_COMMENT_THREAD", "SEASON_REVIEW_MENTION"}
_MOVIE_TYPES = {"MOVIE_REVIEW_COMMENT", "MOVIE_REVIEW_COMMENT_THREAD", "MOVIE_REVIEW_MENTION"}
_BOOK_TYPES = {"BOOK_REVIEW_COMMENT", "BOOK_REVIEW_COMMENT_THREAD", "BOOK_REVIEW_MENTION"}
_DATE_RE = re.compile(r"(\d{2})/(\d{2})/(\d{4})")


def _can_view_review_context(
    owner_id: int,
    visibility: Optional[str],
    viewer_id: Optional[int],
) -> bool:
    if viewer_id is None:
        return False
    if owner_id == viewer_id:
        return True
    return (visibility or "friends_only").strip().lower() != "private"


def hydrate_interactions_batch(
    db: Session,
    interactions: Sequence[Interaction],
    *,
    viewer_user_id: Optional[int] = None,
) -> List[schemas.InteractionResponse]:
    """Idrata una lista di notifiche in un numero costante di query batch, applicando i permessi."""
    if not interactions:
        return []

    author_ids: Set[int] = set()
    series_log_ids: Set[int] = set()
    episode_log_ids: Set[int] = set()
    season_log_ids: Set[int] = set()
    movie_log_ids: Set[int] = set()
    book_log_ids: Set[int] = set()
    book_viewer_ids: Set[int] = set()
    shopping_list_ids: Set[int] = set()
    shopping_viewer_ids: Set[int] = set()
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
            eff_viewer = viewer_user_id if viewer_user_id is not None else int_obj.recipient_id
            if eff_viewer is not None:
                book_viewer_ids.add(eff_viewer)
        elif itype == "SHOPPING_GROUP_NEW_LIST":
            shopping_list_ids.add(ref_id)
            eff_viewer = viewer_user_id if viewer_user_id is not None else int_obj.recipient_id
            if eff_viewer is not None:
                shopping_viewer_ids.add(eff_viewer)
        elif itype == "TASK_REMINDER":
            task_ids.add(ref_id)
        elif itype == "EVENT_REMINDER":
            event_ids.add(ref_id)

    ctx = HydrationContextMaps(authors=load_authors_map(db, author_ids))
    load_review_contexts(
        db,
        ctx,
        series_log_ids=series_log_ids,
        episode_log_ids=episode_log_ids,
        season_log_ids=season_log_ids,
        movie_log_ids=movie_log_ids,
        book_log_ids=book_log_ids,
        book_viewer_ids=book_viewer_ids,
    )
    load_shopping_and_agenda_contexts(
        db,
        ctx,
        shopping_list_ids=shopping_list_ids,
        shopping_viewer_ids=shopping_viewer_ids,
        task_ids=task_ids,
        event_ids=event_ids,
    )

    hydrated: List[schemas.InteractionResponse] = []
    for int_obj in interactions:
        int_dict = schemas.InteractionResponse.model_validate(int_obj).model_dump()
        if int_obj.author_id is not None and int_obj.author_id in ctx.authors:
            uname, avatar = ctx.authors[int_obj.author_id]
            int_dict["author_name"] = uname
            int_dict["author_avatar"] = avatar

        ref_id = int_obj.reference_id
        itype = int_obj.interaction_type
        eff_viewer = viewer_user_id if viewer_user_id is not None else int_obj.recipient_id

        if ref_id is not None and eff_viewer is not None:
            if itype in _SERIES_TYPES and ref_id in ctx.series:
                ctx_title, tmdb_id, owner_id, vis = ctx.series[ref_id]
                if _can_view_review_context(owner_id, vis, eff_viewer):
                    int_dict["context_title"] = ctx_title
                    int_dict["series_tmdb_id"] = tmdb_id
            elif itype in _EPISODE_TYPES and ref_id in ctx.episodes:
                ctx_title, tmdb_id, ep_id, owner_id, vis = ctx.episodes[ref_id]
                if _can_view_review_context(owner_id, vis, eff_viewer):
                    int_dict["context_title"] = ctx_title
                    int_dict["series_tmdb_id"] = tmdb_id
                    int_dict["episode_id"] = ep_id
            elif itype in _SEASON_TYPES and ref_id in ctx.seasons:
                ctx_title, tmdb_id, s_num, owner_id, vis = ctx.seasons[ref_id]
                if _can_view_review_context(owner_id, vis, eff_viewer):
                    int_dict["context_title"] = ctx_title
                    int_dict["series_tmdb_id"] = tmdb_id
                    int_dict["season_number"] = s_num
            elif itype in _MOVIE_TYPES and ref_id in ctx.movies:
                ctx_title, tmdb_id, owner_id, vis = ctx.movies[ref_id]
                if _can_view_review_context(owner_id, vis, eff_viewer):
                    int_dict["context_title"] = ctx_title
                    int_dict["movie_tmdb_id"] = tmdb_id
            elif itype in _BOOK_TYPES:
                if ref_id not in ctx.books:
                    int_dict["context_unavailable_reason"] = (
                        "Questa recensione o il libro non sono più disponibili."
                    )
                else:
                    ctx_title, bid, owner_id, vis, cov_url, is_work = ctx.books[ref_id]
                    can_view_book = owner_id == eff_viewer or (
                        _can_view_review_context(owner_id, vis, eff_viewer)
                        and (owner_id, eff_viewer) in ctx.accepted_friend_pairs
                    )
                    if can_view_book:
                        int_dict["context_title"] = ctx_title
                        int_dict["context_cover_url"] = cov_url
                        int_dict["book_id"] = bid
                        if is_work:
                            int_dict["book_work_id"] = bid
                    else:
                        int_dict["context_unavailable_reason"] = (
                            "Non hai più accesso a questa recensione."
                        )
            elif itype == "SHOPPING_GROUP_NEW_LIST":
                if ctx.shopping_single_viewer is not None and ref_id in ctx.shopping_single:
                    name, allowed = ctx.shopping_single[ref_id]
                    if allowed:
                        int_dict["context_title"] = name
                elif ref_id in ctx.shopping_multi:
                    name, list_oid, grp_id, grp_oid = ctx.shopping_multi[ref_id]
                    if (
                        list_oid == eff_viewer
                        or grp_oid == eff_viewer
                        or (grp_id is not None and (grp_id, eff_viewer) in ctx.shopping_memberships)
                    ):
                        int_dict["context_title"] = name
            elif itype == "TASK_REMINDER" and ref_id in ctx.tasks:
                titolo, scad_str, owner_id = ctx.tasks[ref_id]
                if owner_id == eff_viewer:
                    int_dict["context_title"] = titolo
                    if scad_str:
                        int_dict["target_date"] = scad_str
            elif itype == "EVENT_REMINDER" and ref_id in ctx.events:
                titolo, inizio_str, owner_id = ctx.events[ref_id]
                if owner_id == eff_viewer:
                    int_dict["context_title"] = titolo
                    date_match = _DATE_RE.search(int_obj.content or "")
                    if date_match:
                        day_s, mon_s, year_s = date_match.groups()
                        int_dict["target_date"] = f"{year_s}-{mon_s}-{day_s}"
                    elif inizio_str:
                        int_dict["target_date"] = inizio_str

        hydrated.append(schemas.InteractionResponse(**int_dict))

    return hydrated


def hydrate_interaction(
    db: Session,
    int_obj: Interaction,
    *,
    viewer_user_id: Optional[int] = None,
) -> schemas.InteractionResponse:
    """Idrata una singola notifica riusando il caricatore batch (DRY)."""
    return hydrate_interactions_batch(db, [int_obj], viewer_user_id=viewer_user_id)[0]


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
        rows = db.execute(select(User.id, User.username).where(User.id.in_(author_ids))).all()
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
