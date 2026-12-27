"""Policy e validazione permessi per il dominio Notifications/Interactions."""
from __future__ import annotations

from dataclasses import dataclass
from typing import List, Optional, Sequence

from fastapi import HTTPException, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from backend.domains.notifications import schemas
from backend.domains.notifications.models import Interaction
from backend.domains.social.permissions import (
    are_accepted_friends,
    assert_accepted_friends,
    get_accepted_friend_ids,
)
from backend.domains.users.models import User

REVIEW_COMMENT_TYPES = frozenset(
    {
        "SERIES_REVIEW_COMMENT",
        "EPISODE_REVIEW_COMMENT",
        "SEASON_REVIEW_COMMENT",
        "MOVIE_REVIEW_COMMENT",
        "BOOK_REVIEW_COMMENT",
    }
)

REVIEW_MENTION_TYPES = frozenset(
    {
        "SERIES_REVIEW_MENTION",
        "EPISODE_REVIEW_MENTION",
        "SEASON_REVIEW_MENTION",
        "MOVIE_REVIEW_MENTION",
        "BOOK_REVIEW_MENTION",
    }
)

# Allowlist stretta dei tipi che i client possono inviare tramite POST /interactions
# (verificata su v15.9.15, v15.9.17 e v15.9.18).
USER_CREATABLE_INTERACTION_TYPES = frozenset({"EPHEMERAL_MSG", *REVIEW_COMMENT_TYPES})

_SYSTEM_ONLY_DETAIL = "Questo tipo di notifica è riservato al sistema."


@dataclass(frozen=True)
class ReviewContext:
    owner_id: int
    visibility: str


def resolve_review_context(
    db: Session,
    interaction_type: str,
    reference_id: Optional[int],
) -> Optional[ReviewContext]:
    """Risolve proprietario e visibilità del log recensione associato a un commento."""
    if reference_id is None:
        return None

    if interaction_type == "SERIES_REVIEW_COMMENT":
        from backend.domains.trackers.models import UserSeriesLog

        row = db.execute(
            select(UserSeriesLog.user_id, UserSeriesLog.review_visibility).where(
                UserSeriesLog.id == reference_id
            )
        ).first()
    elif interaction_type == "EPISODE_REVIEW_COMMENT":
        from backend.domains.trackers.models import UserEpisodeLog

        row = db.execute(
            select(UserEpisodeLog.user_id, UserEpisodeLog.review_visibility).where(
                UserEpisodeLog.id == reference_id
            )
        ).first()
    elif interaction_type == "SEASON_REVIEW_COMMENT":
        from backend.domains.trackers.models import UserSeasonLog

        row = db.execute(
            select(UserSeasonLog.user_id, UserSeasonLog.review_visibility).where(
                UserSeasonLog.id == reference_id
            )
        ).first()
    elif interaction_type == "MOVIE_REVIEW_COMMENT":
        from backend.domains.trackers.models import UserMovieLog

        row = db.execute(
            select(UserMovieLog.user_id, UserMovieLog.review_visibility).where(
                UserMovieLog.id == reference_id
            )
        ).first()
    elif interaction_type == "BOOK_REVIEW_COMMENT":
        from backend.domains.trackers.book_models import UserBookLog

        row = db.execute(
            select(UserBookLog.user_id, UserBookLog.review_visibility).where(
                UserBookLog.id == reference_id
            )
        ).first()
    else:
        return None

    if not row:
        return None

    owner_id, visibility = row
    return ReviewContext(
        owner_id=int(owner_id),
        visibility=(visibility or "friends_only").strip().lower(),
    )


def _assert_active_user_exists(db: Session, user_id: int, detail: str = "Destinatario non trovato.") -> None:
    exists = db.execute(
        select(User.id).where(User.id == user_id, User.deleted_at.is_(None))
    ).first()
    if exists is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=detail)


def validate_user_interaction_create(
    db: Session,
    current_user: User,
    payload: schemas.InteractionCreate,
) -> Optional[ReviewContext]:
    """Valida tipo, destinatario, amicizia e visibilità recensione per POST /interactions."""
    itype = (payload.interaction_type or "").strip()
    if itype not in USER_CREATABLE_INTERACTION_TYPES:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail=_SYSTEM_ONLY_DETAIL,
        )

    if itype == "EPHEMERAL_MSG":
        if payload.recipient_id is None:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Devi specificare un destinatario.",
            )
        if payload.recipient_id == current_user.id:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Non puoi inviare un messaggio a te stesso.",
            )
        _assert_active_user_exists(db, payload.recipient_id)
        assert_accepted_friends(
            db,
            current_user.id,
            payload.recipient_id,
            detail="Puoi inviare messaggi solo ai tuoi amici.",
        )
        return None

    # Commento a una recensione
    if payload.reference_id is None:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Riferimento alla recensione mancante.",
        )

    ctx = resolve_review_context(db, itype, payload.reference_id)
    if ctx is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Recensione non trovata.",
        )

    if current_user.id != ctx.owner_id:
        assert_accepted_friends(
            db,
            current_user.id,
            ctx.owner_id,
            detail="Puoi commentare solo le recensioni dei tuoi amici.",
        )
        if ctx.visibility == "private":
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Non puoi commentare una recensione privata.",
            )

    if payload.recipient_id is not None:
        _assert_active_user_exists(db, payload.recipient_id)
        if ctx.visibility == "private":
            if payload.recipient_id != ctx.owner_id:
                raise HTTPException(
                    status_code=status.HTTP_403_FORBIDDEN,
                    detail="Non puoi notificare altri utenti su una recensione privata.",
                )
        elif payload.recipient_id not in (ctx.owner_id, current_user.id):
            if not (
                are_accepted_friends(db, current_user.id, payload.recipient_id)
                and are_accepted_friends(db, ctx.owner_id, payload.recipient_id)
            ):
                raise HTTPException(
                    status_code=status.HTTP_403_FORBIDDEN,
                    detail="Destinatario non autorizzato per questa recensione.",
                )

    return ctx


def filter_authorized_mention_recipients(
    db: Session,
    current_user: User,
    review_ctx: ReviewContext,
    mentioned_users: Sequence[User],
    direct_recipient_id: Optional[int],
) -> List[User]:
    """Filtra gli utenti @menzionati: solo amici accettati autorizzati a vedere la recensione."""
    if review_ctx.visibility == "private":
        return []

    candidates = [
        u
        for u in mentioned_users
        if u.deleted_at is None
        and u.id != current_user.id
        and u.id != direct_recipient_id
    ]
    if not candidates:
        return []

    candidate_ids = [u.id for u in candidates]
    author_friends = get_accepted_friend_ids(db, current_user.id, candidate_ids)
    if not author_friends:
        return []

    if review_ctx.owner_id == current_user.id:
        owner_friends = author_friends
    else:
        owner_friends = get_accepted_friend_ids(db, review_ctx.owner_id, candidate_ids)

    return [
        u
        for u in candidates
        if u.id in author_friends
        and (u.id == review_ctx.owner_id or u.id in owner_friends)
    ]


def assert_can_delete_review_comment(
    db: Session,
    current_user: User,
    interaction: Optional[Interaction],
) -> None:
    """Consente l'eliminazione definitiva del commento solo all'autore o al proprietario della recensione."""
    if interaction is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Commento non trovato.",
        )

    if interaction.interaction_type not in REVIEW_COMMENT_TYPES:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Questa operazione è consentita solo sui commenti delle recensioni.",
        )

    if interaction.author_id == current_user.id:
        return

    ctx = resolve_review_context(db, interaction.interaction_type, interaction.reference_id)
    if ctx is not None and ctx.owner_id == current_user.id:
        return

    if (
        ctx is not None
        and ctx.visibility != "private"
        and are_accepted_friends(db, current_user.id, ctx.owner_id)
    ):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Puoi eliminare solo i tuoi commenti o quelli sulle tue recensioni.",
        )

    raise HTTPException(
        status_code=status.HTTP_404_NOT_FOUND,
        detail="Commento non trovato.",
    )
