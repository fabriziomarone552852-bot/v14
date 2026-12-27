"""Helper condiviso per le verifiche di amicizia e blocco nel dominio Social."""
from __future__ import annotations

from typing import Iterable, Optional, Set

from fastapi import HTTPException, status
from sqlalchemy import and_, or_, select
from sqlalchemy.orm import Session

from backend.domains.social.models import Friendship


def are_accepted_friends(db: Session, user_a_id: int, user_b_id: int) -> bool:
    """Restituisce True solo se tra i due utenti esiste un'amicizia con stato 'accepted'."""
    if user_a_id == user_b_id:
        return False
    row = db.execute(
        select(Friendship.id).where(
            Friendship.status == "accepted",
            or_(
                and_(
                    Friendship.requester_id == user_a_id,
                    Friendship.addressee_id == user_b_id,
                ),
                and_(
                    Friendship.requester_id == user_b_id,
                    Friendship.addressee_id == user_a_id,
                ),
            ),
        )
    ).first()
    return row is not None


def get_accepted_friend_ids(
    db: Session,
    user_id: int,
    candidate_ids: Optional[Iterable[int]] = None,
) -> Set[int]:
    """Restituisce in una sola query O(1) gli ID degli amici accettati di `user_id`."""
    stmt = select(Friendship.requester_id, Friendship.addressee_id).where(
        Friendship.status == "accepted",
        or_(
            Friendship.requester_id == user_id,
            Friendship.addressee_id == user_id,
        ),
    )
    if candidate_ids is not None:
        candidates = {int(cid) for cid in candidate_ids if cid is not None and int(cid) != user_id}
        if not candidates:
            return set()
        stmt = stmt.where(
            or_(
                and_(
                    Friendship.requester_id == user_id,
                    Friendship.addressee_id.in_(candidates),
                ),
                and_(
                    Friendship.requester_id.in_(candidates),
                    Friendship.addressee_id == user_id,
                ),
            )
        )

    rows = db.execute(stmt).all()
    return {
        addressee_id if requester_id == user_id else requester_id
        for requester_id, addressee_id in rows
    }


def is_blocked_between(db: Session, user_a_id: int, user_b_id: int) -> bool:
    """Restituisce True se esiste una relazione in stato 'blocked' tra i due utenti."""
    if user_a_id == user_b_id:
        return False
    row = db.execute(
        select(Friendship.id).where(
            Friendship.status == "blocked",
            or_(
                and_(
                    Friendship.requester_id == user_a_id,
                    Friendship.addressee_id == user_b_id,
                ),
                and_(
                    Friendship.requester_id == user_b_id,
                    Friendship.addressee_id == user_a_id,
                ),
            ),
        )
    ).first()
    return row is not None


def assert_accepted_friends(
    db: Session,
    user_a_id: int,
    user_b_id: int,
    *,
    detail: str = "Puoi eseguire questa azione solo con i tuoi amici.",
) -> None:
    """Solleva 403 Forbidden se i due utenti non sono amici accettati."""
    if not are_accepted_friends(db, user_a_id, user_b_id):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail=detail,
        )
