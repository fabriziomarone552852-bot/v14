"""Caricatore batch condiviso per i commenti delle recensioni nei Trackers (zero N+1)."""
from __future__ import annotations

from collections import defaultdict
from typing import Dict, List, Sequence

from sqlalchemy import select
from sqlalchemy.orm import Session

from backend.domains.notifications.models import Interaction
from backend.domains.users.models import User


def load_review_comments_map(
    db: Session,
    interaction_type: str,
    reference_ids: Sequence[int],
    *,
    stringify_ids_and_dates: bool = False,
) -> Dict[int, List[dict]]:
    """Carica in 1 sola query tutti i commenti per una lista di log recensione."""
    unique_ids = [rid for rid in set(reference_ids) if rid is not None]
    if not unique_ids:
        return {}

    stmt = (
        select(Interaction, User)
        .join(User, User.id == Interaction.author_id)
        .where(
            Interaction.interaction_type == interaction_type,
            Interaction.reference_id.in_(unique_ids),
        )
        .order_by(Interaction.created_at.asc())
    )

    comments_map: Dict[int, List[dict]] = defaultdict(list)
    for c_int, c_user in db.execute(stmt).all():
        if c_int.reference_id is None:
            continue
        if stringify_ids_and_dates:
            comments_map[c_int.reference_id].append(
                {
                    "id": str(c_int.id),
                    "author_id": str(c_user.id),
                    "author_name": c_user.username,
                    "author_avatar": c_user.profile_picture_url,
                    "text": c_int.content,
                    "created_at": c_int.created_at.isoformat() if c_int.created_at else "",
                }
            )
        else:
            comments_map[c_int.reference_id].append(
                {
                    "id": c_int.id,
                    "author_id": c_user.id,
                    "author_name": c_user.username,
                    "author_avatar": c_user.profile_picture_url,
                    "text": c_int.content,
                    "created_at": c_int.created_at,
                }
            )
    return comments_map
