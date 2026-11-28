"""Quotes domain SQLAlchemy models."""
from __future__ import annotations

from datetime import date, datetime, timezone
from typing import Optional

from sqlalchemy import (
    Date,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.orm import Mapped, mapped_column

from backend.core.database import Base


class UserQuote(Base):
    """Citazione personale salvata da un singolo utente (visibile solo a lui)."""

    __tablename__ = "user_quotes"

    __table_args__ = (
        Index("ix_user_quotes_user_created", "user_id", "created_at"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    user_id: Mapped[int] = mapped_column(
        Integer,
        ForeignKey("users.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    text: Mapped[str] = mapped_column(Text, nullable=False)
    author: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        default=lambda: datetime.now(timezone.utc),
    )
    updated_at: Mapped[Optional[datetime]] = mapped_column(
        DateTime(timezone=True),
        nullable=True,
    )


class DailyQuoteSelection(Base):
    """Storico giornaliero delle citazioni estratte per sincronizzare dispositivi e utenti."""

    __tablename__ = "daily_quote_selections"

    __table_args__ = (
        UniqueConstraint(
            "scope_key",
            "quote_date",
            name="uq_daily_quote_selections_scope_date",
        ),
        Index(
            "ix_daily_quote_selections_scope_ref",
            "scope_key",
            "quote_source",
            "quote_ref_id",
        ),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    scope_key: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    quote_date: Mapped[date] = mapped_column(Date, nullable=False, index=True)
    quote_source: Mapped[str] = mapped_column(String(16), nullable=False)
    quote_ref_id: Mapped[str] = mapped_column(String(64), nullable=False)
    quote_text: Mapped[str] = mapped_column(Text, nullable=False)
    quote_author: Mapped[str] = mapped_column(Text, nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        default=lambda: datetime.now(timezone.utc),
    )
