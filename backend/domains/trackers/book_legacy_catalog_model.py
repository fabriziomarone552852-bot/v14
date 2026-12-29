"""
Modello SQLAlchemy legacy `BookCatalog` mantenuto intatto per compatibilità rollback
Expand/Contract verso `v15.9.20` (nessun dato viene salvato in questa tabella dalla `v15.10.0`).
"""
from __future__ import annotations

from datetime import date, datetime, timezone
from typing import TYPE_CHECKING, List, Optional

from sqlalchemy import Date, DateTime, Float, ForeignKey, Integer, JSON, String, Text
from sqlalchemy.orm import Mapped, mapped_column, relationship

from backend.core.database import Base

if TYPE_CHECKING:
    from backend.domains.trackers.book_models import (
        BookQuote,
        UserBookLog,
        UserBookReadingSession,
        UserBookTracking,
    )


class BookCatalog(Base):
    """Legacy shared book catalog table kept for Expand/Contract rollback compatibility."""

    __tablename__ = "book_catalog"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)

    google_books_id: Mapped[Optional[str]] = mapped_column(String(64), nullable=True, unique=True, index=True)
    open_library_key: Mapped[Optional[str]] = mapped_column(String(64), nullable=True, index=True)
    isbn_10: Mapped[Optional[str]] = mapped_column(String(20), nullable=True, index=True)
    isbn_13: Mapped[Optional[str]] = mapped_column(String(20), nullable=True, index=True)
    source: Mapped[str] = mapped_column(String(30), nullable=False, default="google_books", server_default="google_books")

    title: Mapped[str] = mapped_column(String(300), nullable=False, index=True)
    subtitle: Mapped[Optional[str]] = mapped_column(String(300), nullable=True)
    original_title: Mapped[Optional[str]] = mapped_column(String(300), nullable=True)
    authors: Mapped[Optional[list]] = mapped_column(JSON, nullable=True)
    authors_text: Mapped[Optional[str]] = mapped_column(String(500), nullable=True)
    overview: Mapped[Optional[str]] = mapped_column(Text, nullable=True)

    publisher: Mapped[Optional[str]] = mapped_column(String(255), nullable=True)
    published_date: Mapped[Optional[str]] = mapped_column(String(20), nullable=True)
    italy_release_date: Mapped[Optional[date]] = mapped_column(Date, nullable=True, index=True)
    published_year: Mapped[Optional[int]] = mapped_column(Integer, nullable=True, index=True)
    page_count: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    language: Mapped[Optional[str]] = mapped_column(String(16), nullable=True)
    genres: Mapped[Optional[str]] = mapped_column(String(255), nullable=True)

    cover_url: Mapped[Optional[str]] = mapped_column(String(500), nullable=True)
    average_rating: Mapped[Optional[float]] = mapped_column(Float, nullable=True)

    series_name: Mapped[Optional[str]] = mapped_column(String(255), nullable=True, index=True)
    series_position: Mapped[Optional[float]] = mapped_column(Float, nullable=True)

    big_book_id: Mapped[Optional[int]] = mapped_column(Integer, nullable=True, index=True)
    cached_recommendations: Mapped[Optional[list]] = mapped_column(JSON, nullable=True)
    recommendations_provider: Mapped[Optional[str]] = mapped_column(String(32), nullable=True)
    recommendations_updated_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)

    created_by_user_id: Mapped[Optional[int]] = mapped_column(
        Integer,
        ForeignKey("users.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )
    last_sync_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        default=lambda: datetime.now(timezone.utc),
    )

    user_trackings: Mapped[List["UserBookTracking"]] = relationship(
        "UserBookTracking",
        back_populates="book",
        cascade="all, delete-orphan",
    )
    logs: Mapped[List["UserBookLog"]] = relationship(
        "UserBookLog",
        back_populates="book",
        cascade="all, delete-orphan",
    )
    reading_sessions: Mapped[List["UserBookReadingSession"]] = relationship(
        "UserBookReadingSession",
        back_populates="book",
        cascade="all, delete-orphan",
    )
    quotes: Mapped[List["BookQuote"]] = relationship(
        "BookQuote",
        back_populates="book",
        cascade="all, delete-orphan",
    )

    def __repr__(self) -> str:
        return f"<BookCatalog id={self.id} title={self.title!r}>"
