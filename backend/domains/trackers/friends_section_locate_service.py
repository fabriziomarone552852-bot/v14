"""
Risoluzione sicura `locate-log/{log_id}` per deep-link da notifiche commenti (Blocco 7B-3 Parte 4).

Garanzie:
- Ritorna amico + voce esatta solo se il log appartiene a un amico accettato e non è privato
  (o appartiene all'utente collegato stesso).
- Se la recensione è stata eliminata, è diventata privata, il titolo è stato rimosso o l'amicizia
  è terminata, risponde sempre `200` con `accessible=False` e un messaggio chiaro (zero leak, zero 500).
- Numero di query costante `O(1)` (<= 5 query).
"""
from __future__ import annotations

from typing import Optional

from sqlalchemy import select
from sqlalchemy.orm import Session

from backend.domains.trackers.comments_loader import load_review_comments_map
from backend.domains.trackers.friends_section_queries import (
    _get_adapter,
    is_accepted_active_friend_sync,
    load_tracked_friends_sync,
    resolve_target_sync,
)
from backend.domains.trackers.friends_section_schemas import (
    FriendLogLocateResponse,
    FriendsMediaType,
)
from backend.domains.trackers.friends_section_service import _serialize_log_entry
from backend.domains.trackers.models import UserTVPlatform


def locate_friend_log_sync(
    db: Session,
    *,
    current_user_id: int,
    media_type: FriendsMediaType,
    target_id: int,
    log_id: int,
) -> FriendLogLocateResponse:
    canonical_id, _, ep_series_id = resolve_target_sync(db, media_type, target_id)
    if canonical_id is None:
        return FriendLogLocateResponse(
            found=False,
            accessible=False,
            message="Questa recensione non è più disponibile.",
        )

    adapter = _get_adapter(media_type)
    model = adapter.log_model
    log = db.execute(
        select(model).where(model.id == log_id, adapter.target_col == canonical_id).limit(1)
    ).scalar_one_or_none()

    if log is None:
        return FriendLogLocateResponse(
            found=False,
            accessible=False,
            message="Questa recensione non è più disponibile.",
        )

    owner_id = int(log.user_id)
    if owner_id == current_user_id:
        return FriendLogLocateResponse(found=True, accessible=True, is_mine=True)

    friend_user = is_accepted_active_friend_sync(db, current_user_id, owner_id)
    if friend_user is None:
        return FriendLogLocateResponse(
            found=True,
            accessible=False,
            message="Non hai più accesso a questa recensione.",
        )

    tracked = load_tracked_friends_sync(
        db,
        media_type=media_type,
        target_id=canonical_id,
        friend_ids=[owner_id],
        limit=1,
        episode_series_tmdb_id=ep_series_id,
    )
    if not tracked:
        return FriendLogLocateResponse(
            found=True,
            accessible=False,
            message="Questa recensione non è più disponibile.",
        )

    vis = (getattr(log, "review_visibility", None) or "friends_only").strip().lower()
    if vis == "private":
        return FriendLogLocateResponse(
            found=True,
            accessible=False,
            friend_id=friend_user.id,
            friend_name=friend_user.username,
            friend_avatar=friend_user.profile_picture_url,
            message="Questa recensione è ora privata e non è più consultabile.",
        )

    plat_name: Optional[str] = None
    if adapter.has_platform:
        plat_id = getattr(log, "viewing_platform_id", None)
        if plat_id is not None:
            plat = db.get(UserTVPlatform, plat_id)
            plat_name = plat.name if plat is not None else None

    tags_map = adapter.tags_loader(db, [log.id]) if adapter.tags_loader else {}
    comments_map = load_review_comments_map(
        db, adapter.comment_type, [log.id], stringify_ids_and_dates=True
    )
    entry = _serialize_log_entry(
        media_type=media_type,
        log=log,
        platform_name=plat_name,
        tags_map=tags_map,
        comments_map=comments_map,
    )
    return FriendLogLocateResponse(
        found=True,
        accessible=True,
        is_mine=False,
        friend_id=friend_user.id,
        friend_name=friend_user.username,
        friend_avatar=friend_user.profile_picture_url,
        log=entry,
    )
