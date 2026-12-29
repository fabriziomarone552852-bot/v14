"""Service del dominio Interactions — logica di business, privacy e messaggistica."""
from __future__ import annotations

import re
from datetime import datetime, timedelta, timezone
import zlib
from typing import List, Optional

from fastapi import HTTPException, status
from sqlalchemy import select, text
from sqlalchemy.orm import Session

from backend.domains.notifications import policy
from backend.domains.notifications import push_service
from backend.domains.notifications import repository as repo
from backend.domains.notifications import schemas
from backend.domains.notifications.broadcast_push_service import (
    create_broadcast,
    deactivate_broadcast,
    delete_broadcast,
    get_active_broadcast,
    get_push_status,
    list_broadcasts,
    register_push_token,
    send_test_push,
    unregister_push_token,
)
from backend.domains.notifications.hydration import (
    hydrate_interaction as _hydrate_interaction,
    hydrate_interactions_batch,
)
from backend.domains.notifications.models import Interaction
from backend.domains.users.models import User

_NOT_FOUND = "Elemento non trovato."

# Se 0, i messaggi effimeri si autodistruggono istantaneamente alla prima lettura del destinatario.
EPHEMERAL_TTL_HOURS = 0

__all__ = [
    "EPHEMERAL_TTL_HOURS",
    "_hydrate_interaction",
    "list_interactions",
    "create_system_interaction",
    "create_interaction",
    "read_interaction",
    "delete_interaction",
    "delete_review_comment",
    "get_active_broadcast",
    "list_broadcasts",
    "create_broadcast",
    "deactivate_broadcast",
    "delete_broadcast",
    "register_push_token",
    "unregister_push_token",
    "get_push_status",
    "send_test_push",
]


def list_interactions(
    db: Session,
    current_user: User,
    unread_only: bool = False,
    limit: Optional[int] = None,
    before_id: Optional[int] = None,
) -> List[schemas.InteractionResponse]:
    if before_id is None:
        try:
            from backend.domains.time_capsules.service import deliver_due_capsules_for_user

            deliver_due_capsules_for_user(db, current_user.id)
        except Exception:
            db.rollback()

    interactions = repo.list_for_user(
        db,
        current_user.id,
        unread_only=unread_only,
        limit=limit,
        before_id=before_id,
    )
    return hydrate_interactions_batch(db, interactions, viewer_user_id=current_user.id)


def create_system_interaction(
    db: Session,
    *,
    interaction_type: str,
    recipient_id: int,
    content: str,
    author_id: Optional[int] = None,
    reference_id: Optional[int] = None,
    send_push: bool = True,
) -> Interaction:
    """Helper interno (non esposto via HTTP) per notifiche generate dal server."""
    now_utc = datetime.now(timezone.utc)
    interaction = Interaction(
        interaction_type=interaction_type,
        author_id=author_id,
        recipient_id=recipient_id,
        reference_id=reference_id,
        content=content,
        created_at=now_utc,
        read_at=None,
    )
    result = repo.add(db, interaction)

    if send_push:
        try:
            hydrated = _hydrate_interaction(db, result, viewer_user_id=recipient_id)
            push_service.notify_interaction_async(db, hydrated)
        except Exception:
            pass

    return result


def create_interaction(
    db: Session,
    current_user: User,
    payload: schemas.InteractionCreate,
) -> schemas.InteractionResponse:
    review_ctx = policy.validate_user_interaction_create(db, current_user, payload)
    effective_recipient_id = payload.recipient_id
    if effective_recipient_id is None and review_ctx is not None:
        effective_recipient_id = review_ctx.owner_id

    now_utc = datetime.now(timezone.utc)
    if payload.interaction_type == "BOOK_REVIEW_COMMENT" and payload.reference_id is not None:
        # Lock leggero + guardia doppio tocco su PG17/SQLite: evita commenti e notifiche doppie
        if db.bind is not None and db.bind.dialect.name == "postgresql":
            k1 = zlib.crc32(f"book_comment:{current_user.id}".encode("utf-8")) & 0x7FFFFFFF
            k2 = int(payload.reference_id) & 0x7FFFFFFF
            db.execute(text("SELECT pg_advisory_xact_lock(:k1, :k2)"), {"k1": k1, "k2": k2})
        recent_cutoff = now_utc - timedelta(seconds=10)
        dup_comment = (
            db.execute(
                select(Interaction)
                .where(
                    Interaction.interaction_type == "BOOK_REVIEW_COMMENT",
                    Interaction.author_id == current_user.id,
                    Interaction.reference_id == payload.reference_id,
                    Interaction.content == payload.content,
                    Interaction.created_at >= recent_cutoff,
                )
                .order_by(Interaction.id.desc())
                .limit(1)
            )
            .scalars()
            .first()
        )
        if dup_comment is not None:
            return _hydrate_interaction(db, dup_comment, viewer_user_id=current_user.id)

    interaction = Interaction(
        interaction_type=payload.interaction_type,
        author_id=current_user.id,
        recipient_id=effective_recipient_id,
        reference_id=payload.reference_id,
        content=payload.content,
        created_at=now_utc,
        read_at=None,
    )
    result = repo.add(db, interaction)

    if effective_recipient_id is not None and effective_recipient_id != current_user.id:
        try:
            hydrated_for_recipient = _hydrate_interaction(
                db, result, viewer_user_id=effective_recipient_id
            )
            push_service.notify_interaction_async(db, hydrated_for_recipient)
        except Exception:
            pass

    if payload.interaction_type in policy.REVIEW_COMMENT_TYPES and review_ctx is not None:
        notified_user_ids = {current_user.id}
        if effective_recipient_id is not None:
            notified_user_ids.add(effective_recipient_id)

        mentioned_usernames = list(set(re.findall(r"@([\w.-]+)", payload.content)))
        if mentioned_usernames:
            mentioned_users = (
                db.query(User)
                .filter(User.username.in_(mentioned_usernames), User.deleted_at.is_(None))
                .all()
            )
            authorized_mentions = policy.filter_authorized_mention_recipients(
                db=db,
                current_user=current_user,
                review_ctx=review_ctx,
                mentioned_users=mentioned_users,
                direct_recipient_id=effective_recipient_id,
            )

            mention_type = payload.interaction_type.replace("_COMMENT", "_MENTION")
            created_mentions: List[Interaction] = []

            for user in authorized_mentions:
                notified_user_ids.add(user.id)
                mention_int = Interaction(
                    interaction_type=mention_type,
                    author_id=current_user.id,
                    recipient_id=user.id,
                    reference_id=payload.reference_id,
                    parent_interaction_id=result.id,
                    content="Ti ha menzionato in un commento",
                    created_at=now_utc,
                    read_at=None,
                )
                db.add(mention_int)
                created_mentions.append(mention_int)

            if created_mentions:
                db.commit()
                for mention_obj in created_mentions:
                    try:
                        db.refresh(mention_obj)
                        hydrated_mention = _hydrate_interaction(
                            db, mention_obj, viewer_user_id=mention_obj.recipient_id
                        )
                        push_service.notify_interaction_async(db, hydrated_mention)
                    except Exception:
                        pass

        # Notifica agli altri partecipanti del thread Libri solo se possono ancora vedere la recensione
        if payload.interaction_type == "BOOK_REVIEW_COMMENT" and review_ctx.visibility != "private":
            from backend.domains.social.permissions import get_accepted_friend_ids

            prior_author_ids = [
                int(uid)
                for uid in db.execute(
                    select(Interaction.author_id)
                    .where(
                        Interaction.interaction_type == "BOOK_REVIEW_COMMENT",
                        Interaction.reference_id == payload.reference_id,
                        Interaction.author_id.is_not(None),
                        Interaction.id != result.id,
                    )
                    .distinct()
                ).scalars().all()
                if uid is not None and int(uid) not in notified_user_ids
            ]
            if prior_author_ids:
                active_ids = set(
                    db.execute(
                        select(User.id).where(User.id.in_(prior_author_ids), User.deleted_at.is_(None))
                    ).scalars().all()
                )
                owner_friends = get_accepted_friend_ids(db, review_ctx.owner_id, list(active_ids))
                thread_recipients = [
                    uid for uid in prior_author_ids
                    if uid in active_ids and (uid == review_ctx.owner_id or uid in owner_friends)
                ]
                created_thread_notifs: List[Interaction] = []
                for uid in thread_recipients:
                    tn = Interaction(
                        interaction_type="BOOK_REVIEW_COMMENT_THREAD",
                        author_id=current_user.id,
                        recipient_id=uid,
                        reference_id=payload.reference_id,
                        parent_interaction_id=result.id,
                        content="Ha risposto a un commento sulla recensione",
                        created_at=now_utc,
                        read_at=None,
                    )
                    db.add(tn)
                    created_thread_notifs.append(tn)
                if created_thread_notifs:
                    db.commit()
                    for tn in created_thread_notifs:
                        try:
                            db.refresh(tn)
                            hydrated_tn = _hydrate_interaction(db, tn, viewer_user_id=tn.recipient_id)
                            push_service.notify_interaction_async(db, hydrated_tn)
                        except Exception:
                            pass

    return _hydrate_interaction(db, result, viewer_user_id=current_user.id)


def read_interaction(
    db: Session,
    current_user: User,
    interaction_id: int,
) -> schemas.InteractionResponse:
    """Legge un'interazione (solo il destinatario), applicando burn-after-reading su EPHEMERAL_MSG."""
    interaction = repo.get_by_id(db, interaction_id)
    if not interaction:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=_NOT_FOUND)

    if interaction.recipient_id != current_user.id:
        if interaction.author_id == current_user.id:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Non puoi leggere o consumare una notifica destinata a un altro utente.",
            )
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=_NOT_FOUND)

    if interaction.dismissed_by_recipient_at is not None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=_NOT_FOUND)

    if interaction.read_at is None:
        interaction.read_at = datetime.now(timezone.utc)

        if interaction.interaction_type == "EPHEMERAL_MSG":
            if EPHEMERAL_TTL_HOURS == 0:
                content = interaction.content
                interaction_type = interaction.interaction_type
                created_at = interaction.created_at
                author_id = interaction.author_id
                read_at = interaction.read_at
                repo.delete(db, interaction)

                ephemeral_copy = Interaction(
                    id=interaction_id,
                    interaction_type=interaction_type,
                    author_id=author_id,
                    recipient_id=current_user.id,
                    content=content,
                    created_at=created_at,
                    read_at=read_at,
                )
                return _hydrate_interaction(db, ephemeral_copy, viewer_user_id=current_user.id)
            interaction = repo.save(db, interaction)
        else:
            interaction = repo.save(db, interaction)

    return _hydrate_interaction(db, interaction, viewer_user_id=current_user.id)


def delete_interaction(
    db: Session,
    current_user: User,
    interaction_id: int,
) -> None:
    """Rimuove una notifica dalla campanella/archivio del destinatario senza cancellare i commenti recensione."""
    interaction = repo.get_by_id(db, interaction_id)
    if not interaction:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=_NOT_FOUND)

    if interaction.recipient_id != current_user.id:
        if interaction.author_id == current_user.id:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Non puoi eliminare una notifica dalla casella del destinatario.",
            )
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=_NOT_FOUND)

    if interaction.interaction_type in policy.REVIEW_COMMENT_TYPES:
        now_utc = datetime.now(timezone.utc)
        interaction.dismissed_by_recipient_at = now_utc
        if interaction.read_at is None:
            interaction.read_at = now_utc
        repo.save(db, interaction)
        return

    repo.delete(db, interaction)


def delete_review_comment(
    db: Session,
    current_user: User,
    interaction_id: int,
) -> None:
    """Elimina definitivamente un commento sotto una recensione e le relative notifiche/menzioni."""
    interaction = repo.get_by_id(db, interaction_id)
    policy.assert_can_delete_review_comment(db, current_user, interaction)
    assert interaction is not None
    repo.delete_comment_and_mentions(db, interaction)
