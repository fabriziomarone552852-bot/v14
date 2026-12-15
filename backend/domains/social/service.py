"""
Social domain service.
"""
from sqlalchemy.orm import Session, joinedload
from sqlalchemy import or_, and_
from fastapi import HTTPException, status
from datetime import datetime, timezone

from backend.domains.social.models import Friendship
from backend.domains.users.models import User
from backend.domains.social.schemas import FriendshipResponse, FriendStatusResponse
from backend.domains.users.schemas import UserPublicResponse

def send_friend_request(db: Session, requester_id: int, addressee_id: int) -> Friendship:
    if requester_id == addressee_id:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Non puoi inviare una richiesta di amicizia a te stesso."
        )

    # Check if target exists
    target = db.query(User).filter(User.id == addressee_id, User.deleted_at.is_(None)).first()
    if not target:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Utente non trovato."
        )

    # Check existing relationship
    existing = db.query(Friendship).filter(
        or_(
            and_(Friendship.requester_id == requester_id, Friendship.addressee_id == addressee_id),
            and_(Friendship.requester_id == addressee_id, Friendship.addressee_id == requester_id)
        )
    ).first()

    if existing:
        if existing.status == "accepted":
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Siete già amici."
            )
        elif existing.status == "blocked":
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Non puoi inviare la richiesta a questo utente."
            )
        else:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Esiste già una richiesta in sospeso."
            )

    new_friendship = Friendship(
        requester_id=requester_id,
        addressee_id=addressee_id,
        status="pending"
    )
    db.add(new_friendship)
    db.commit()
    db.refresh(new_friendship)

    try:
        from backend.domains.notifications import push_service
        requester = db.query(User).filter(User.id == requester_id).first()
        requester_name = requester.username if requester else "Un utente"
        push_service.notify_users_async(
            db,
            [addressee_id],
            title="🤝 Nuova richiesta di amicizia",
            body=f"{requester_name} vuole aggiungerti agli amici su Vita.",
            channel_id=push_service.CHANNEL_SOCIAL,
            data={
                "interaction_type": "FRIEND_REQUEST",
                "open_notifications_sheet": "true",
                "notifications_tab": "notifiche",
            },
        )
    except Exception:
        pass

    return new_friendship

def accept_friend_request(db: Session, user_id: int, requester_id: int) -> Friendship:
    friendship = db.query(Friendship).filter(
        Friendship.requester_id == requester_id,
        Friendship.addressee_id == user_id,
        Friendship.status == "pending"
    ).first()

    if not friendship:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Richiesta di amicizia non trovata o già gestita."
        )

    friendship.status = "accepted"
    db.commit()
    db.refresh(friendship)

    try:
        from backend.domains.notifications import push_service
        accepter = db.query(User).filter(User.id == user_id).first()
        accepter_name = accepter.username if accepter else "Un utente"
        push_service.notify_users_async(
            db,
            [requester_id],
            title="🤝 Richiesta di amicizia accettata",
            body=f"{accepter_name} ha accettato la tua richiesta di amicizia!",
            channel_id=push_service.CHANNEL_SOCIAL,
            data={
                "interaction_type": "FRIEND_ACCEPTED",
                "route": "/settings/social",
            },
        )
    except Exception:
        pass

    return friendship

def remove_friendship(db: Session, user_id: int, other_user_id: int) -> None:
    friendship = db.query(Friendship).filter(
        or_(
            and_(Friendship.requester_id == user_id, Friendship.addressee_id == other_user_id),
            and_(Friendship.requester_id == other_user_id, Friendship.addressee_id == user_id)
        )
    ).first()

    if not friendship:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Relazione non trovata."
        )

    db.delete(friendship)
    db.commit()

def _friendship_user_loaders():
    return (
        joinedload(Friendship.requester),
        joinedload(Friendship.addressee),
    )


def get_friends(db: Session, user_id: int) -> list[Friendship]:
    return (
        db.query(Friendship)
        .options(*_friendship_user_loaders())
        .filter(
            or_(
                Friendship.requester_id == user_id,
                Friendship.addressee_id == user_id
            ),
            Friendship.status == "accepted"
        )
        .all()
    )

def get_pending_requests(db: Session, user_id: int) -> list[Friendship]:
    return (
        db.query(Friendship)
        .options(*_friendship_user_loaders())
        .filter(
            Friendship.addressee_id == user_id,
            Friendship.status == "pending"
        )
        .all()
    )

def get_sent_requests(db: Session, user_id: int) -> list[Friendship]:
    return (
        db.query(Friendship)
        .options(*_friendship_user_loaders())
        .filter(
            Friendship.requester_id == user_id,
            Friendship.status == "pending"
        )
        .all()
    )

def search_users(db: Session, current_user_id: int, query: str) -> list[FriendStatusResponse]:
    if len(query) < 2:
        return []

    users = db.query(User).filter(
        User.username.ilike(query),
        User.id != current_user_id,
        User.deleted_at.is_(None)
    ).limit(20).all()

    if not users:
        return []

    found_user_ids = [u.id for u in users]
    relations = db.query(Friendship).filter(
        or_(
            and_(
                Friendship.requester_id == current_user_id,
                Friendship.addressee_id.in_(found_user_ids),
            ),
            and_(
                Friendship.requester_id.in_(found_user_ids),
                Friendship.addressee_id == current_user_id,
            ),
        )
    ).all()

    rel_by_other_id: dict[int, Friendship] = {}
    for rel in relations:
        other_id = (
            rel.addressee_id
            if rel.requester_id == current_user_id
            else rel.requester_id
        )
        rel_by_other_id[other_id] = rel

    results = []
    for u in users:
        rel = rel_by_other_id.get(u.id)

        status_str = "none"
        if rel:
            if rel.status == "accepted":
                status_str = "accepted"
            elif rel.status == "blocked":
                status_str = "blocked"
            elif rel.status == "pending":
                if rel.requester_id == current_user_id:
                    status_str = "pending_sent"
                else:
                    status_str = "pending_received"

        if status_str != "blocked":
            results.append(
                FriendStatusResponse(
                    user=UserPublicResponse.model_validate(u),
                    status=status_str
                )
            )

    return results
