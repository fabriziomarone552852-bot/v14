"""
Database repository for the Book Tracker domain.
"""
from __future__ import annotations

from typing import Dict, List, Optional, Sequence, Tuple

from sqlalchemy import desc, func, or_, select
from sqlalchemy.orm import Session, joinedload

from backend.domains.notifications.models import Interaction
from backend.domains.social.models import Friendship
from backend.domains.trackers.book_models import (
    BookCatalog,
    BookQuote,
    UserBookLog,
    UserBookReadingSession,
    UserBookTracking,
)
from backend.domains.trackers.review_tag_service import get_tags_map_for_book_logs
from backend.domains.users.models import User


# --- BookCatalog ---

def get_book_catalog(db: Session, book_id: int) -> Optional[BookCatalog]:
    return db.get(BookCatalog, book_id)


def find_existing_catalog_book(
    db: Session,
    *,
    google_books_id: Optional[str] = None,
    open_library_key: Optional[str] = None,
    isbn_13: Optional[str] = None,
    isbn_10: Optional[str] = None,
    cover_url: Optional[str] = None,
    title: Optional[str] = None,
) -> Optional[BookCatalog]:
    if google_books_id:
        found = db.execute(
            select(BookCatalog).where(BookCatalog.google_books_id == google_books_id)
        ).scalar_one_or_none()
        if found:
            return found
    if isbn_13:
        found = db.execute(
            select(BookCatalog).where(BookCatalog.isbn_13 == isbn_13)
        ).scalars().first()
        if found:
            return found
    if isbn_10:
        found = db.execute(
            select(BookCatalog).where(BookCatalog.isbn_10 == isbn_10)
        ).scalars().first()
        if found:
            return found
    if open_library_key:
        found = db.execute(
            select(BookCatalog).where(BookCatalog.open_library_key == open_library_key)
        ).scalars().first()
        if found:
            return found
    if cover_url and cover_url.strip():
        found = db.execute(
            select(BookCatalog).where(BookCatalog.cover_url == cover_url.strip())
        ).scalars().first()
        if found:
            return found
    if title and title.strip():
        found = db.execute(
            select(BookCatalog).where(func.lower(BookCatalog.title) == title.strip().lower())
        ).scalars().first()
        if found:
            return found
    return None


def find_catalog_ids_by_covers(
    db: Session,
    cover_urls: Sequence[str],
) -> Dict[str, int]:
    clean_urls = list({u.strip() for u in cover_urls if u and u.strip()})
    if not clean_urls:
        return {}
    rows = db.execute(
        select(BookCatalog.cover_url, BookCatalog.id).where(
            BookCatalog.cover_url.in_(clean_urls)
        )
    ).all()
    return {url: bid for url, bid in rows if url}


def find_catalog_ids_by_open_library_keys(
    db: Session,
    ol_keys: Sequence[str],
) -> Dict[str, int]:
    clean_keys = list({k.strip() for k in ol_keys if k and k.strip()})
    if not clean_keys:
        return {}
    rows = db.execute(
        select(BookCatalog.open_library_key, BookCatalog.id).where(
            BookCatalog.open_library_key.in_(clean_keys)
        )
    ).all()
    return {k: bid for k, bid in rows if k}


def find_catalog_ids_by_titles(
    db: Session,
    titles: Sequence[str],
) -> Dict[str, int]:
    lower_titles = list({t.strip().lower() for t in titles if t and t.strip()})
    if not lower_titles:
        return {}
    rows = db.execute(
        select(func.lower(BookCatalog.title), BookCatalog.id).where(
            func.lower(BookCatalog.title).in_(lower_titles)
        )
    ).all()
    return {t_low: bid for t_low, bid in rows if t_low}


def find_catalog_ids_for_external_keys(
    db: Session,
    google_ids: Sequence[str],
    isbn_13s: Sequence[str],
) -> Tuple[Dict[str, int], Dict[str, int]]:
    gb_map: Dict[str, int] = {}
    isbn_map: Dict[str, int] = {}
    clean_gb = [g for g in google_ids if g]
    clean_isbn = [i for i in isbn_13s if i]
    if clean_gb:
        rows = db.execute(
            select(BookCatalog.google_books_id, BookCatalog.id).where(
                BookCatalog.google_books_id.in_(clean_gb)
            )
        ).all()
        for gb_id, bid in rows:
            if gb_id:
                gb_map[gb_id] = bid
    if clean_isbn:
        rows = db.execute(
            select(BookCatalog.isbn_13, BookCatalog.id).where(
                BookCatalog.isbn_13.in_(clean_isbn)
            )
        ).all()
        for isbn, bid in rows:
            if isbn:
                isbn_map[isbn] = bid
    return gb_map, isbn_map


def create_book_catalog(db: Session, book: BookCatalog) -> BookCatalog:
    db.add(book)
    db.commit()
    db.refresh(book)
    return book


# --- UserBookTracking ---

def list_user_book_trackings(db: Session, user_id: int) -> Sequence[UserBookTracking]:
    stmt = (
        select(UserBookTracking)
        .options(joinedload(UserBookTracking.book))
        .where(UserBookTracking.user_id == user_id)
        .order_by(desc(UserBookTracking.updated_at), desc(UserBookTracking.added_at))
    )
    return db.execute(stmt).scalars().all()


def get_user_book_tracking(db: Session, user_id: int, book_id: int) -> Optional[UserBookTracking]:
    stmt = (
        select(UserBookTracking)
        .options(joinedload(UserBookTracking.book))
        .where(
            UserBookTracking.user_id == user_id,
            UserBookTracking.book_id == book_id,
        )
    )
    return db.execute(stmt).scalar_one_or_none()


def save_user_book_tracking(db: Session, tracking: UserBookTracking) -> UserBookTracking:
    db.add(tracking)
    db.commit()
    db.refresh(tracking)
    return tracking


def delete_user_book_tracking(db: Session, tracking: UserBookTracking) -> None:
    db.delete(tracking)
    db.commit()


# --- UserBookLog ---

def get_user_logs_for_book(db: Session, user_id: int, book_id: int) -> Sequence[UserBookLog]:
    stmt = (
        select(UserBookLog)
        .where(UserBookLog.user_id == user_id, UserBookLog.book_id == book_id)
        .order_by(desc(UserBookLog.finished_at), desc(UserBookLog.created_at))
    )
    return db.execute(stmt).scalars().all()


def get_all_user_book_logs(db: Session, user_id: int) -> Sequence[UserBookLog]:
    stmt = (
        select(UserBookLog)
        .options(joinedload(UserBookLog.book))
        .where(UserBookLog.user_id == user_id)
        .order_by(desc(UserBookLog.finished_at), desc(UserBookLog.created_at))
    )
    return db.execute(stmt).scalars().all()


def get_book_log_by_id(db: Session, log_id: int) -> Optional[UserBookLog]:
    return db.get(UserBookLog, log_id)


def save_book_log(db: Session, log: UserBookLog) -> UserBookLog:
    db.add(log)
    db.commit()
    db.refresh(log)
    return log


def delete_book_log(db: Session, log: UserBookLog) -> None:
    db.delete(log)
    db.commit()


# --- UserBookReadingSession ---

def get_user_sessions_for_book(db: Session, user_id: int, book_id: int) -> Sequence[UserBookReadingSession]:
    stmt = (
        select(UserBookReadingSession)
        .where(
            UserBookReadingSession.user_id == user_id,
            UserBookReadingSession.book_id == book_id,
        )
        .order_by(desc(UserBookReadingSession.session_date), desc(UserBookReadingSession.id))
    )
    return db.execute(stmt).scalars().all()


def get_all_user_reading_sessions(db: Session, user_id: int) -> Sequence[UserBookReadingSession]:
    stmt = (
        select(UserBookReadingSession)
        .options(joinedload(UserBookReadingSession.book))
        .where(UserBookReadingSession.user_id == user_id)
        .order_by(desc(UserBookReadingSession.session_date), desc(UserBookReadingSession.id))
    )
    return db.execute(stmt).scalars().all()


def get_reading_session_by_id(db: Session, session_id: int) -> Optional[UserBookReadingSession]:
    return db.get(UserBookReadingSession, session_id)


def save_reading_session(db: Session, session: UserBookReadingSession) -> UserBookReadingSession:
    db.add(session)
    db.commit()
    db.refresh(session)
    return session


def delete_reading_session(db: Session, session: UserBookReadingSession) -> None:
    db.delete(session)
    db.commit()


# --- BookQuote ---

def get_user_book_quotes(
    db: Session,
    user_id: int,
    book_id: Optional[int] = None,
) -> Sequence[BookQuote]:
    stmt = (
        select(BookQuote)
        .options(joinedload(BookQuote.book))
        .where(BookQuote.user_id == user_id)
    )
    if book_id is not None:
        stmt = stmt.where(BookQuote.book_id == book_id)
    stmt = stmt.order_by(desc(BookQuote.created_at))
    return db.execute(stmt).scalars().all()


def get_book_quote_by_id(db: Session, quote_id: int) -> Optional[BookQuote]:
    return db.get(BookQuote, quote_id)


def save_book_quote(db: Session, quote: BookQuote) -> BookQuote:
    db.add(quote)
    db.commit()
    db.refresh(quote)
    return quote


def delete_book_quote(db: Session, quote: BookQuote) -> None:
    db.delete(quote)
    db.commit()


# --- Comments & Friends Reviews ---

def get_comments_for_book_logs(db: Session, log_ids: Sequence[int]) -> Dict[int, List[dict]]:
    if not log_ids:
        return {}
    stmt = (
        select(Interaction, User)
        .join(User, User.id == Interaction.author_id)
        .where(
            Interaction.interaction_type == "BOOK_REVIEW_COMMENT",
            Interaction.reference_id.in_(list(log_ids)),
        )
        .order_by(Interaction.created_at.asc())
    )
    rows = db.execute(stmt).all()
    grouped: Dict[int, List[dict]] = {}
    for interaction, author in rows:
        if interaction.reference_id is None:
            continue
        grouped.setdefault(interaction.reference_id, []).append(
            {
                "id": interaction.id,
                "author_id": interaction.author_id,
                "author_name": author.username,
                "author_avatar": author.profile_picture_url,
                "content": interaction.content,
                "created_at": interaction.created_at.isoformat() if interaction.created_at else None,
            }
        )
    return grouped


def get_friends_book_logs(db: Session, current_user_id: int, book_id: int) -> List[dict]:
    friendships = db.execute(
        select(Friendship).where(
            Friendship.status == "accepted",
            or_(
                Friendship.requester_id == current_user_id,
                Friendship.addressee_id == current_user_id,
            ),
        )
    ).scalars().all()

    friend_ids = [
        f.addressee_id if f.requester_id == current_user_id else f.requester_id
        for f in friendships
    ]
    if not friend_ids:
        return []

    stmt = (
        select(UserBookLog, User, UserBookTracking)
        .join(User, User.id == UserBookLog.user_id)
        .outerjoin(
            UserBookTracking,
            (UserBookTracking.user_id == UserBookLog.user_id)
            & (UserBookTracking.book_id == UserBookLog.book_id),
        )
        .where(
            UserBookLog.book_id == book_id,
            UserBookLog.user_id.in_(friend_ids),
            UserBookLog.review_visibility.in_(["friends_only", "public", "group"]),
        )
        .order_by(desc(UserBookLog.finished_at), desc(UserBookLog.created_at))
    )
    rows = db.execute(stmt).all()
    log_ids = [log.id for log, _, _ in rows]
    comments_map = get_comments_for_book_logs(db, log_ids)
    tags_map = get_tags_map_for_book_logs(db, log_ids)

    results: List[dict] = []
    for log, friend, tracking in rows:
        results.append(
            {
                "id": log.id,
                "friend_id": friend.id,
                "friend_name": friend.username,
                "friend_avatar": friend.profile_picture_url,
                "status": tracking.status if tracking else "read",
                "rating": log.rating,
                "notes": log.notes,
                "review_visibility": log.review_visibility,
                "reading_format": log.reading_format,
                "finished_at": log.finished_at,
                "comments": comments_map.get(log.id, []),
                "tags": tags_map.get(log.id, []),
            }
        )
    return results
