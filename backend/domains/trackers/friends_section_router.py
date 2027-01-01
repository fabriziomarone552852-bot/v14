"""
Router unificato per la Sezione Amici (Blocco 4D — Film, Serie TV, Puntate e Libri).

Espone due rotte sincronizzate (worker threadpool) con formato unico:
- `GET /trackers/friends/{media_type}/{target_id}` (Livello 1: elenco amici + media riquadro AMICI)
- `GET /trackers/friends/{media_type}/{target_id}/{friend_id}` (Livello 2: dettaglio on-demand a cursore)
"""
from __future__ import annotations

from typing import Optional

from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from backend.core.deps import get_current_app_user, get_db
from backend.domains.trackers import friends_section_locate_service as locate_service
from backend.domains.trackers import friends_section_service as service
from backend.domains.trackers.friends_section_schemas import (
    FriendLogLocateResponse,
    FriendMediaDetailPageResponse,
    FriendsMediaType,
    FriendsSectionSummaryResponse,
)
from backend.domains.users.models import User

router = APIRouter(prefix="/trackers/friends", tags=["Trackers - Friends Section"])


@router.get("/{media_type}/{target_id}", response_model=FriendsSectionSummaryResponse)
def get_friends_media_summary(
    media_type: FriendsMediaType,
    target_id: int,
    limit: int = Query(50, ge=1, le=200),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_app_user),
):
    """Livello 1: elenco riassuntivo 1 riga/amico + media AMICI a peso uguale per amico."""
    return service.get_friends_section_summary_sync(
        db,
        current_user_id=current_user.id,
        media_type=media_type,
        target_id=target_id,
        limit=limit,
    )


@router.get(
    "/{media_type}/{target_id}/locate-log/{log_id}",
    response_model=FriendLogLocateResponse,
)
def locate_friend_media_log(
    media_type: FriendsMediaType,
    target_id: int,
    log_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_app_user),
):
    """Risolve in O(1) amico e recensione da un `log_id` di notifica (con messaggio chiaro se non più accessibile)."""
    return locate_service.locate_friend_log_sync(
        db,
        current_user_id=current_user.id,
        media_type=media_type,
        target_id=target_id,
        log_id=log_id,
    )


@router.get(
    "/{media_type}/{target_id}/{friend_id}",
    response_model=FriendMediaDetailPageResponse,
)
def get_friend_media_detail(
    media_type: FriendsMediaType,
    target_id: int,
    friend_id: int,
    cursor: Optional[str] = Query(None),
    limit: int = Query(20, ge=1, le=50),
    focus_log_id: Optional[int] = Query(None, ge=1),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_app_user),
):
    """Livello 2 on-demand: tutte le visioni/letture di un amico a pagine con cursore keyset (`0 OFFSET`)."""
    return service.get_friend_section_detail_sync(
        db,
        current_user_id=current_user.id,
        media_type=media_type,
        target_id=target_id,
        friend_id=friend_id,
        cursor=cursor,
        limit=limit,
        focus_log_id=focus_log_id,
    )
