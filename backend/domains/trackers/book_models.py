"""
Database models for the Book Tracker domain.
Splits shared catalog metadata (`BookCatalog`) from user tracking, reading logs,
lightweight page/percent reading sessions, and saved book quotes.
"""
from __future__ import annotations

from datetime import date, datetime, timezone
from typing import TYPE_CHECKING, List, Optional

from sqlalchemy import (
    Boolean,
    Date,
    DateTime,
    Float,
    ForeignKey,
    Index,
    Integer,
    JSON,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from backend.core.database import Base

if TYPE_CHECKING:
    from backend.domains.trackers.models import TrackerReviewTag
    from backend.domains.users.models import User


class BookCatalog(Base):
    """Shared book catalog entry (Google Books, Open Library, or Manual)."""

    __tablename__ = "book_catalog"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)

    # External identifiers (nullable to support manual books and multiple sources)
    google_books_id: Mapped[Optional[str]] = mapped_column(String(64), nullable=True, unique=True, index=True)
    open_library_key: Mapped[Optional[str]] = mapped_column(String(64), nullable=True, index=True)
    isbn_10: Mapped[Optional[str]] = mapped_column(String(20), nullable=True, index=True)
    isbn_13: Mapped[Optional[str]] = mapped_column(String(20), nullable=True, index=True)
    source: Mapped[str] = mapped_column(String(30), nullable=False, default="google_books", server_default="google_books")

    # Bibliographic metadata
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

    # Only URL/text stored (never binary blobs)
    cover_url: Mapped[Optional[str]] = mapped_column(String(500), nullable=True)
    average_rating: Mapped[Optional[float]] = mapped_column(Float, nullable=True)

    # Saga / Series grouping
    series_name: Mapped[Optional[str]] = mapped_column(String(255), nullable=True, index=True)
    series_position: Mapped[Optional[float]] = mapped_column(Float, nullable=True)

    # Cached recommendations (Big Book API / Google Books fallback) — JSON of URLs & text only
    big_book_id: Mapped[Optional[int]] = mapped_column(Integer, nullable=True, index=True)
    cached_recommendations: Mapped[Optional[list]] = mapped_column(JSON, nullable=True)
    recommendations_provider: Mapped[Optional[str]] = mapped_column(String(32), nullable=True)
    recommendations_updated_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)

    # Optional creator reference for manually created books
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


class UserBookTracking(Base):
    """User-specific tracking state and current reading progress for a Book."""

    __tablename__ = "user_book_tracking"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)

    user_id: Mapped[int] = mapped_column(
        Integer,
        ForeignKey("users.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    book_id: Mapped[int] = mapped_column(
        Integer,
        ForeignKey("book_catalog.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )

    # 'to_read', 'reading', 'read', 'on_hold', 'dropped'
    status: Mapped[str] = mapped_column(String(50), nullable=False, default="to_read", index=True)

    # Progress tracking: native support for both pages and percent (audiobooks / books without page count)
    current_page: Mapped[int] = mapped_column(Integer, nullable=False, default=0, server_default="0")
    progress_percent: Mapped[float] = mapped_column(Float, nullable=False, default=0.0, server_default="0")
    progress_unit: Mapped[str] = mapped_column(String(16), nullable=False, default="pages", server_default="pages")
    total_pages_override: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)

    # Reading format: 'paperback' (Brossura), 'hardcover' (Copertina rigida), 'ebook', 'audiobook'
    preferred_format: Mapped[Optional[str]] = mapped_column(String(30), nullable=True)
    is_rereading: Mapped[bool] = mapped_column(Boolean, default=False, server_default="0", nullable=False)
    obtained_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)

    custom_poster_path: Mapped[Optional[str]] = mapped_column(String(255), nullable=True)
    custom_backdrop_path: Mapped[Optional[str]] = mapped_column(String(255), nullable=True)
    custom_title: Mapped[Optional[str]] = mapped_column(String(300), nullable=True)
    custom_authors: Mapped[Optional[list]] = mapped_column(JSON, nullable=True)
    custom_series_name: Mapped[Optional[str]] = mapped_column(String(255), nullable=True)
    custom_series_position: Mapped[Optional[float]] = mapped_column(Float, nullable=True)

    started_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    added_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        default=lambda: datetime.now(timezone.utc),
    )
    updated_at: Mapped[Optional[datetime]] = mapped_column(
        DateTime(timezone=True),
        nullable=True,
        onupdate=lambda: datetime.now(timezone.utc),
    )

    user: Mapped["User"] = relationship("User")
    book: Mapped["BookCatalog"] = relationship("BookCatalog", back_populates="user_trackings")

    __table_args__ = (
        UniqueConstraint("user_id", "book_id", name="ux_user_book_tracking"),
    )

    def __repr__(self) -> str:
        return f"<UserBookTracking id={self.id} user={self.user_id} book={self.book_id} status={self.status}>"


class UserBookLog(Base):
    """
    User reading logs and reviews for a Book (Diary pattern).
    Each row represents a complete read or reread session.
    """

    __tablename__ = "book_user_logs"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True, index=True)
    user_id: Mapped[int] = mapped_column(
        Integer,
        ForeignKey("users.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    book_id: Mapped[int] = mapped_column(
        Integer,
        ForeignKey("book_catalog.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )

    # DB rating scale 1..10 (0.5..5.0 stars * 2)
    rating: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    notes: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    review_visibility: Mapped[str] = mapped_column(String(50), nullable=False, default="friends_only")
    reading_format: Mapped[Optional[str]] = mapped_column(String(30), nullable=True)

    started_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    finished_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)

    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        default=lambda: datetime.now(timezone.utc),
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        default=lambda: datetime.now(timezone.utc),
        onupdate=lambda: datetime.now(timezone.utc),
    )

    user: Mapped["User"] = relationship("User")
    book: Mapped["BookCatalog"] = relationship("BookCatalog", back_populates="logs")
    tag_links: Mapped[List["TrackerReviewTag"]] = relationship(
        "TrackerReviewTag",
        back_populates="book_log",
        cascade="all, delete-orphan",
    )

    def __repr__(self) -> str:
        return f"<UserBookLog id={self.id} user={self.user_id} book={self.book_id}>"


class UserBookReadingSession(Base):
    """
    Lightweight reading progress session recorded whenever the user updates
    their current page or percent. Feeds the reading calendar, pages/day, and streak stats.
    """

    __tablename__ = "book_reading_sessions"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    user_id: Mapped[int] = mapped_column(
        Integer,
        ForeignKey("users.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    book_id: Mapped[int] = mapped_column(
        Integer,
        ForeignKey("book_catalog.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )

    session_date: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        default=lambda: datetime.now(timezone.utc),
        index=True,
    )
    from_page: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    to_page: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    pages_read: Mapped[int] = mapped_column(Integer, nullable=False, default=0, server_default="0")

    from_percent: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    to_percent: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    percent_delta: Mapped[Optional[float]] = mapped_column(Float, nullable=True)

    duration_minutes: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    note: Mapped[Optional[str]] = mapped_column(Text, nullable=True)

    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        default=lambda: datetime.now(timezone.utc),
    )

    user: Mapped["User"] = relationship("User")
    book: Mapped["BookCatalog"] = relationship("BookCatalog", back_populates="reading_sessions")

    __table_args__ = (
        Index("ix_book_reading_sessions_user_date", "user_id", "session_date"),
    )

    def __repr__(self) -> str:
        return f"<UserBookReadingSession id={self.id} user={self.user_id} book={self.book_id} pages={self.pages_read}>"


class BookQuote(Base):
    """Quotes from Books saved by the user, with optional page reference."""

    __tablename__ = "tracker_book_quotes"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    user_id: Mapped[int] = mapped_column(
        Integer,
        ForeignKey("users.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    book_id: Mapped[int] = mapped_column(
        Integer,
        ForeignKey("book_catalog.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )

    quote_text: Mapped[str] = mapped_column(Text, nullable=False)
    page_number: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)

    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        default=lambda: datetime.now(timezone.utc),
    )
    updated_at: Mapped[Optional[datetime]] = mapped_column(
        DateTime(timezone=True),
        nullable=True,
        onupdate=lambda: datetime.now(timezone.utc),
    )

    user: Mapped["User"] = relationship("User")
    book: Mapped["BookCatalog"] = relationship("BookCatalog", back_populates="quotes")

    def __repr__(self) -> str:
        return f"<BookQuote id={self.id} user_id={self.user_id} book_id={self.book_id}>"
