"""
Database models for user-facing Book Tracker records (`v15.10.0`):
- `UserBookTracking` (linked to `BookWork` + `BookEdition`, with segment & cycle support)
- `UserBookLog` (completed reads, rereads & reviews with `private_notes`)
- `UserBookReadingSession` (daily reading/listening sessions with original unit & cycle/segment)
- `BookQuote` (saved quotes linked to `BookWork`)
Re-exports `BookCatalog` (legacy Expand/Contract) and the new `v15.10.0` catalog/saga/ownership models.
"""
from __future__ import annotations

from datetime import date, datetime, timezone
from decimal import Decimal
from typing import TYPE_CHECKING, List, Optional
from zoneinfo import ZoneInfo

from sqlalchemy import (
    Boolean,
    Date,
    DateTime,
    Float,
    ForeignKey,
    Index,
    Integer,
    Numeric,
    SmallInteger,
    String,
    Text,
    UniqueConstraint,
    text,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from backend.core.database import Base
from backend.domains.trackers.book_legacy_catalog_model import BookCatalog
from backend.domains.trackers.book_saga_models import (
    BookSaga,
    BookWorkMergeLedger,
    BookWorkMergeProposal,
    BookWorkSaga,
)
from backend.domains.trackers.book_work_models import (
    BookAbandonedAttempt,
    BookEdition,
    BookWork,
)
from backend.domains.trackers.media_ownership_models import UserMediaOwnership

if TYPE_CHECKING:
    from backend.domains.trackers.models import TrackerReviewTag
    from backend.domains.users.models import User

_ROME_TZ = ZoneInfo("Europe/Rome")


def _today_rome() -> date:
    return datetime.now(_ROME_TZ).date()


class UserBookTracking(Base):
    """User-specific tracking state, active reading cycle/segment and progress for a BookWork."""

    __tablename__ = "user_book_tracking"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)

    user_id: Mapped[int] = mapped_column(
        Integer,
        ForeignKey("users.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    # Legacy nullable FK kept for rollback compatibility with v15.9.20
    book_id: Mapped[Optional[int]] = mapped_column(
        Integer,
        ForeignKey("book_catalog.id", ondelete="CASCADE"),
        nullable=True,
        index=True,
    )
    work_id: Mapped[Optional[int]] = mapped_column(
        Integer,
        ForeignKey("book_works.id", ondelete="CASCADE"),
        nullable=True,
        index=True,
    )
    edition_id: Mapped[Optional[int]] = mapped_column(
        Integer,
        ForeignKey("book_editions.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )

    # 'to_read', 'reading', 'read', 'on_hold', 'dropped'
    status: Mapped[str] = mapped_column(String(50), nullable=False, default="to_read", index=True)

    # Active reading cycle (increments on "Ricomincia da capo" or reread; stays unchanged on "Riprendi")
    current_cycle_number: Mapped[int] = mapped_column(
        Integer, nullable=False, default=1, server_default="1"
    )

    # Original progress unit & values ('pages' | 'percent' | 'minutes')
    current_page: Mapped[int] = mapped_column(Integer, nullable=False, default=0, server_default="0")
    progress_percent: Mapped[float] = mapped_column(Float, nullable=False, default=0.0, server_default="0")
    progress_unit: Mapped[str] = mapped_column(String(16), nullable=False, default="pages", server_default="pages")
    current_minutes: Mapped[int] = mapped_column(Integer, nullable=False, default=0, server_default="0")
    total_pages_override: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    total_minutes_override: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)

    # Mid-read edition switch segment model
    current_segment_number: Mapped[int] = mapped_column(
        Integer, nullable=False, default=1, server_default="1"
    )
    segment_start_page: Mapped[int] = mapped_column(Integer, nullable=False, default=0, server_default="0")
    segment_start_minutes: Mapped[int] = mapped_column(Integer, nullable=False, default=0, server_default="0")
    prior_segments_unlogged_pages: Mapped[int] = mapped_column(
        Integer, nullable=False, default=0, server_default="0"
    )
    prior_segments_unlogged_audio_minutes: Mapped[int] = mapped_column(
        Integer, nullable=False, default=0, server_default="0"
    )

    # Format: 'paper', 'ebook', 'audiobook'
    preferred_format: Mapped[Optional[str]] = mapped_column(String(30), nullable=True)
    is_rereading: Mapped[bool] = mapped_column(Boolean, default=False, server_default="0", nullable=False)
    obtained_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)

    # Personal release date override (does not modify shared BookWork.italy_release_date)
    personal_italy_release_date: Mapped[Optional[date]] = mapped_column(Date, nullable=True)

    custom_poster_path: Mapped[Optional[str]] = mapped_column(String(255), nullable=True)
    custom_backdrop_path: Mapped[Optional[str]] = mapped_column(String(255), nullable=True)
    custom_series_name: Mapped[Optional[str]] = mapped_column(String(255), nullable=True)
    custom_series_position: Mapped[Optional[float]] = mapped_column(Float, nullable=True)

    started_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    started_rome_date: Mapped[Optional[date]] = mapped_column(Date, nullable=True)
    dropped_rome_date: Mapped[Optional[date]] = mapped_column(Date, nullable=True)
    dropped_unlogged_pages: Mapped[int] = mapped_column(Integer, nullable=False, default=0, server_default="0")
    dropped_unlogged_audio_minutes: Mapped[int] = mapped_column(
        Integer, nullable=False, default=0, server_default="0"
    )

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
    book: Mapped[Optional["BookCatalog"]] = relationship("BookCatalog", back_populates="user_trackings")
    work: Mapped[Optional["BookWork"]] = relationship("BookWork")
    edition: Mapped[Optional["BookEdition"]] = relationship("BookEdition")

    __table_args__ = (
        UniqueConstraint("user_id", "book_id", name="ux_user_book_tracking"),
        UniqueConstraint("user_id", "work_id", name="ux_user_book_tracking_work"),
    )

    def __repr__(self) -> str:
        return (
            f"<UserBookTracking id={self.id} user={self.user_id} "
            f"work={self.work_id} status={self.status}>"
        )


class UserBookLog(Base):
    """Completed reading/rereading log & review (Diary pattern — never stores dropped attempts)."""

    __tablename__ = "book_user_logs"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True, index=True)
    user_id: Mapped[int] = mapped_column(
        Integer,
        ForeignKey("users.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    book_id: Mapped[Optional[int]] = mapped_column(
        Integer,
        ForeignKey("book_catalog.id", ondelete="CASCADE"),
        nullable=True,
        index=True,
    )
    work_id: Mapped[Optional[int]] = mapped_column(
        Integer,
        ForeignKey("book_works.id", ondelete="CASCADE"),
        nullable=True,
        index=True,
    )
    edition_id: Mapped[Optional[int]] = mapped_column(
        Integer,
        ForeignKey("book_editions.id", ondelete="SET NULL"),
        nullable=True,
    )
    cycle_number: Mapped[int] = mapped_column(Integer, nullable=False, default=1, server_default="1")

    # DB rating scale 1..10 (0.5..5.0 stars * 2)
    rating: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    notes: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    # Strictly owner-only: NEVER exposed to friends (even if review_visibility='public') or Admins
    private_notes: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    review_visibility: Mapped[str] = mapped_column(String(50), nullable=False, default="friends_only")
    reading_format: Mapped[Optional[str]] = mapped_column(String(30), nullable=True)

    started_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    started_rome_date: Mapped[Optional[date]] = mapped_column(Date, nullable=True)
    finished_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    # 'day' | 'year' | 'unknown'
    finished_date_precision: Mapped[str] = mapped_column(
        String(16), nullable=False, default="day", server_default="day"
    )
    finished_rome_date: Mapped[Optional[date]] = mapped_column(Date, nullable=True, index=True)
    finished_year: Mapped[Optional[int]] = mapped_column(Integer, nullable=True, index=True)

    has_reading_sessions: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=False, server_default=text("false")
    )
    residual_pages: Mapped[int] = mapped_column(Integer, nullable=False, default=0, server_default="0")
    residual_audio_minutes: Mapped[int] = mapped_column(
        Integer, nullable=False, default=0, server_default="0"
    )

    # Predisposizione import Goodreads / StoryGraph (v15.10.1)
    raw_imported_rating: Mapped[Optional[Decimal]] = mapped_column(Numeric(4, 2), nullable=True)
    import_source: Mapped[Optional[str]] = mapped_column(String(32), nullable=True)
    import_external_key: Mapped[Optional[str]] = mapped_column(String(120), nullable=True, index=True)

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
    book: Mapped[Optional["BookCatalog"]] = relationship("BookCatalog", back_populates="logs")
    work: Mapped[Optional["BookWork"]] = relationship("BookWork")
    edition: Mapped[Optional["BookEdition"]] = relationship("BookEdition")
    tag_links: Mapped[List["TrackerReviewTag"]] = relationship(
        "TrackerReviewTag",
        back_populates="book_log",
        cascade="all, delete-orphan",
    )

    def __repr__(self) -> str:
        return f"<UserBookLog id={self.id} user={self.user_id} work={self.work_id}>"


class UserBookReadingSession(Base):
    """Reading/listening progress session preserving original unit, edition snapshot, cycle & segment."""

    __tablename__ = "book_reading_sessions"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    user_id: Mapped[int] = mapped_column(
        Integer,
        ForeignKey("users.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    book_id: Mapped[Optional[int]] = mapped_column(
        Integer,
        ForeignKey("book_catalog.id", ondelete="CASCADE"),
        nullable=True,
        index=True,
    )
    work_id: Mapped[Optional[int]] = mapped_column(
        Integer,
        ForeignKey("book_works.id", ondelete="CASCADE"),
        nullable=True,
        index=True,
    )
    edition_id: Mapped[Optional[int]] = mapped_column(
        Integer,
        ForeignKey("book_editions.id", ondelete="SET NULL"),
        nullable=True,
    )
    reading_log_id: Mapped[Optional[int]] = mapped_column(
        Integer,
        ForeignKey("book_user_logs.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )

    cycle_number: Mapped[int] = mapped_column(Integer, nullable=False, default=1, server_default="1")
    segment_number: Mapped[int] = mapped_column(Integer, nullable=False, default=1, server_default="1")
    reading_format: Mapped[str] = mapped_column(
        String(20), nullable=False, default="paper", server_default="paper"
    )
    input_unit: Mapped[str] = mapped_column(
        String(16), nullable=False, default="pages", server_default="pages"
    )

    session_date: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        default=lambda: datetime.now(timezone.utc),
        index=True,
    )
    session_rome_date: Mapped[date] = mapped_column(
        Date,
        nullable=False,
        default=_today_rome,
        server_default=text("CURRENT_DATE"),
    )
    session_rome_hour: Mapped[Optional[int]] = mapped_column(SmallInteger, nullable=True)

    from_page: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    to_page: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    pages_read: Mapped[int] = mapped_column(Integer, nullable=False, default=0, server_default="0")

    from_percent: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    to_percent: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    percent_delta: Mapped[Optional[float]] = mapped_column(Float, nullable=True)

    from_minutes: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    to_minutes: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    audio_minutes_delta: Mapped[int] = mapped_column(Integer, nullable=False, default=0, server_default="0")
    duration_minutes: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    note: Mapped[Optional[str]] = mapped_column(Text, nullable=True)

    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        default=lambda: datetime.now(timezone.utc),
    )

    user: Mapped["User"] = relationship("User")
    book: Mapped[Optional["BookCatalog"]] = relationship("BookCatalog", back_populates="reading_sessions")
    work: Mapped[Optional["BookWork"]] = relationship("BookWork")
    edition: Mapped[Optional["BookEdition"]] = relationship("BookEdition")
    reading_log: Mapped[Optional["UserBookLog"]] = relationship("UserBookLog")

    __table_args__ = (
        Index("ix_book_reading_sessions_user_date", "user_id", "session_date"),
        Index("ix_book_reading_sessions_user_rome_date", "user_id", "session_rome_date"),
        Index("ix_book_reading_sessions_work_cycle", "user_id", "work_id", "cycle_number", "id"),
    )

    def __repr__(self) -> str:
        return (
            f"<UserBookReadingSession id={self.id} user={self.user_id} "
            f"work={self.work_id} cycle={self.cycle_number} pages={self.pages_read}>"
        )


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
    book_id: Mapped[Optional[int]] = mapped_column(
        Integer,
        ForeignKey("book_catalog.id", ondelete="CASCADE"),
        nullable=True,
        index=True,
    )
    work_id: Mapped[Optional[int]] = mapped_column(
        Integer,
        ForeignKey("book_works.id", ondelete="CASCADE"),
        nullable=True,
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
    book: Mapped[Optional["BookCatalog"]] = relationship("BookCatalog", back_populates="quotes")
    work: Mapped[Optional["BookWork"]] = relationship("BookWork")

    def __repr__(self) -> str:
        return f"<BookQuote id={self.id} user_id={self.user_id} work_id={self.work_id}>"


__all__ = [
    "BookAbandonedAttempt",
    "BookCatalog",
    "BookEdition",
    "BookQuote",
    "BookSaga",
    "BookWork",
    "BookWorkMergeLedger",
    "BookWorkMergeProposal",
    "BookWorkSaga",
    "UserBookLog",
    "UserBookReadingSession",
    "UserBookTracking",
    "UserMediaOwnership",
]
