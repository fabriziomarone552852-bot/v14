"""Repository database per il dominio Quotes."""
from __future__ import annotations

from datetime import date, datetime, timezone
from typing import List, Optional

from sqlalchemy import delete
from sqlalchemy.orm import Session

from backend.domains.quotes.models import DailyQuoteSelection, UserQuote


def list_user_quotes(db: Session, user_id: int) -> List[UserQuote]:
    return (
        db.query(UserQuote)
        .filter(UserQuote.user_id == user_id)
        .order_by(UserQuote.created_at.desc(), UserQuote.id.desc())
        .all()
    )


def get_user_quote_by_id(
    db: Session, user_id: int, quote_id: int
) -> Optional[UserQuote]:
    return (
        db.query(UserQuote)
        .filter(UserQuote.id == quote_id, UserQuote.user_id == user_id)
        .first()
    )


def create_user_quote(
    db: Session,
    user_id: int,
    text: str,
    author: Optional[str],
) -> UserQuote:
    record = UserQuote(
        user_id=user_id,
        text=text,
        author=author,
        created_at=datetime.now(timezone.utc),
    )
    db.add(record)
    db.flush()
    return record


def get_selection_for_date(
    db: Session, scope_key: str, quote_date: date
) -> Optional[DailyQuoteSelection]:
    return (
        db.query(DailyQuoteSelection)
        .filter(
            DailyQuoteSelection.scope_key == scope_key,
            DailyQuoteSelection.quote_date == quote_date,
        )
        .first()
    )


def list_selections_for_scope(
    db: Session, scope_key: str
) -> List[DailyQuoteSelection]:
    return (
        db.query(DailyQuoteSelection)
        .filter(DailyQuoteSelection.scope_key == scope_key)
        .order_by(DailyQuoteSelection.quote_date.desc(), DailyQuoteSelection.id.desc())
        .all()
    )


def count_selections_for_scope(db: Session, scope_key: str) -> int:
    return (
        db.query(DailyQuoteSelection)
        .filter(DailyQuoteSelection.scope_key == scope_key)
        .count()
    )


def clear_selections_for_scope(db: Session, scope_key: str) -> None:
    db.execute(
        delete(DailyQuoteSelection).where(DailyQuoteSelection.scope_key == scope_key)
    )


def delete_selections_for_personal_quote(
    db: Session, user_id: int, quote_id: int
) -> None:
    scope_key = f"user:{user_id}"
    db.execute(
        delete(DailyQuoteSelection).where(
            DailyQuoteSelection.scope_key == scope_key,
            DailyQuoteSelection.quote_source == "personal",
            DailyQuoteSelection.quote_ref_id == str(quote_id),
        )
    )


def update_selections_for_personal_quote(
    db: Session,
    user_id: int,
    quote_id: int,
    quote_text: str,
    quote_author: str,
) -> None:
    scope_key = f"user:{user_id}"
    rows = (
        db.query(DailyQuoteSelection)
        .filter(
            DailyQuoteSelection.scope_key == scope_key,
            DailyQuoteSelection.quote_source == "personal",
            DailyQuoteSelection.quote_ref_id == str(quote_id),
        )
        .all()
    )
    for row in rows:
        row.quote_text = quote_text
        row.quote_author = quote_author
