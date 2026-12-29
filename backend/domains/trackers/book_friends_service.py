"""
Servizio recensioni degli amici sui Libri (`GET /trackers/books/{work_id}/friends-reviews`) — Blocco 4C-2A.

Garanzie di privacy e prestazioni (`O(1)` query costanti, indipendenti dal numero di amici):
- Solo amici con amicizia `accepted` e account attivo (`deleted_at IS NULL`); non amici e SuperUser
  non amici ottengono lista vuota.
- Vale sull'Opera canonica intera (tra edizioni diverse e seguendo i redirect di Opere unite).
- Segue Film e Serie TV: parte da `UserBookTracking`, quindi se un amico rimuove il libro dalla
  propria libreria non compare più nelle recensioni amici.
- Una sola scheda per amico (stato, voto, recensione e formato più recenti + `reads_count`).
- Recensione `private`: gli amici vedono SOLO `status`, `rating`, `format`, `reads_count` e date;
  MAI `notes`, `tags`, `comments` o il loro conteggio (`comments_count = 0`).
- `private_notes` non esiste nemmeno nello schema di risposta: impossibile inviarla a chiunque.
"""
from __future__ import annotations

from datetime import date, datetime
from typing import Dict, List, Optional

from sqlalchemy import desc, or_, select
from sqlalchemy.orm import Session

from backend.domains.social.models import Friendship
from backend.domains.trackers.book_models import UserBookLog, UserBookTracking
from backend.domains.trackers.book_sessions_cursor_service import resolve_canonical_work_sync
from backend.domains.trackers.book_social_schemas import (
    FriendBookReviewCommentItem,
    FriendBookReviewItem,
)
from backend.domains.trackers.comments_loader import load_review_comments_map
from backend.domains.trackers.review_tag_service import get_tags_map_for_book_logs
from backend.domains.trackers.schemas import TrackerReviewTagItem
from backend.domains.users.models import User


def get_friends_book_reviews_sync(
    db: Session,
    *,
    current_user_id: int,
    work_id: int,
    limit: int = 50,
) -> List[FriendBookReviewItem]:
    """Carica le recensioni degli amici accettati su un'Opera in al più 5 query fisse `O(1)`."""
    work, _ = resolve_canonical_work_sync(db, work_id)
    cid = work.id

    # Query 2: amici accettati dell'utente collegato
    friendships = db.execute(
        select(Friendship.requester_id, Friendship.addressee_id).where(
            or_(
                Friendship.requester_id == current_user_id,
                Friendship.addressee_id == current_user_id,
            ),
            Friendship.status == "accepted",
        )
    ).all()
    friend_ids = sorted(
        {
            int(addressee_id if requester_id == current_user_id else requester_id)
            for requester_id, addressee_id in friendships
            if (addressee_id if requester_id == current_user_id else requester_id) != current_user_id
        }
    )
    if not friend_ids:
        return []

    # Query 3: tracking degli amici attivi sull'Opera canonica (come Film e Serie TV: rimosso = assente)
    tracking_rows = db.execute(
        select(UserBookTracking, User)
        .join(User, User.id == UserBookTracking.user_id)
        .where(
            UserBookTracking.work_id == cid,
            UserBookTracking.user_id.in_(friend_ids),
            User.deleted_at.is_(None),
        )
        .order_by(desc(UserBookTracking.updated_at), desc(UserBookTracking.added_at), User.id.asc())
        .limit(max(1, min(int(limit), 200)))
    ).all()
    if not tracking_rows:
        return []

    tracked_friend_ids = [int(u.id) for _, u in tracking_rows]

    # Query 4: tutte le letture finite degli amici tracciati sull'Opera (raggruppate in Python -> 1 riga/amico)
    log_rows = list(
        db.execute(
            select(UserBookLog)
            .where(
                UserBookLog.work_id == cid,
                UserBookLog.user_id.in_(tracked_friend_ids),
            )
            .order_by(
                desc(UserBookLog.finished_rome_date),
                desc(UserBookLog.updated_at),
                desc(UserBookLog.id),
            )
        ).scalars().all()
    )

    latest_log_by_user: Dict[int, UserBookLog] = {}
    reads_count_by_user: Dict[int, int] = {}
    for lg in log_rows:
        uid = int(lg.user_id)
        reads_count_by_user[uid] = reads_count_by_user.get(uid, 0) + 1
        if uid not in latest_log_by_user:
            latest_log_by_user[uid] = lg

    # Query 5 & 6 (solo per recensioni NON private!)
    visible_log_ids = [
        int(lg.id)
        for lg in latest_log_by_user.values()
        if (lg.review_visibility or "friends_only").strip().lower() != "private"
    ]
    tags_map = get_tags_map_for_book_logs(db, visible_log_ids) if visible_log_ids else {}
    comments_map = (
        load_review_comments_map(
            db,
            "BOOK_REVIEW_COMMENT",
            visible_log_ids,
            stringify_ids_and_dates=True,
        )
        if visible_log_ids
        else {}
    )

    items: List[FriendBookReviewItem] = []
    for tracking, user in tracking_rows:
        uid = int(user.id)
        log = latest_log_by_user.get(uid)
        vis = (log.review_visibility or "friends_only").strip().lower() if log is not None else "friends_only"
        is_visible = bool(log is not None and vis != "private")

        raw_comments = comments_map.get(log.id, []) if (log is not None and is_visible) else []
        comment_models = [FriendBookReviewCommentItem(**c) for c in raw_comments]
        raw_tags = tags_map.get(log.id, []) if (log is not None and is_visible) else []
        tag_models = [TrackerReviewTagItem(**t) for t in raw_tags]

        updated_dt: Optional[datetime] = None
        if log is not None and log.updated_at is not None:
            updated_dt = log.updated_at
        elif tracking.updated_at is not None:
            updated_dt = tracking.updated_at
        else:
            updated_dt = tracking.added_at

        fin_date: Optional[date] = log.finished_rome_date if log is not None else None
        fmt = (log.reading_format if (log is not None and log.reading_format) else None) or tracking.preferred_format

        items.append(
            FriendBookReviewItem(
                id=int(log.id) if log is not None else -int(tracking.id),
                work_id=cid,
                friend_id=uid,
                friend_name=user.username,
                friend_avatar=user.profile_picture_url,
                status=tracking.status,
                format=fmt,
                reads_count=reads_count_by_user.get(uid, 0),
                rating=log.rating if log is not None else None,
                notes=log.notes if (log is not None and is_visible) else None,
                review_visibility=vis,
                finished_rome_date=fin_date,
                finished_year=log.finished_year if log is not None else None,
                updated_at=updated_dt.isoformat() if updated_dt is not None else "",
                comments=comment_models,
                comments_count=len(comment_models) if is_visible else 0,
                tags=tag_models,
            )
        )

    return items
