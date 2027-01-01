"""
Modello condiviso `UserMediaOwnership` ("Ce l'ho") per Libri e futuri tracker (`TRACKERS-051`).

In `v15.10.0` gestisce il possesso per formato dei Libri (`paper`, `ebook`, `audiobook`,
con più formati contemporanei e numero di copie) ed è già predisposto per estendersi
a Film (`movie_tmdb_id`), collocazione su scaffali (`location_label`) e prestiti
(`loaned_to`, `loaned_at`, `loan_notes`).
"""
from __future__ import annotations

from datetime import date, datetime, timezone
from typing import TYPE_CHECKING, Optional

from sqlalchemy import (
    Date,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
    text,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from backend.core.database import Base

if TYPE_CHECKING:
    from backend.domains.trackers.book_work_models import BookEdition, BookWork
    from backend.domains.trackers.models import TMDBMovie
    from backend.domains.users.models import User


class UserMediaOwnership(Base):
    """Possesso personale di un titolo per formato, già estendibile a Film, scaffali e prestiti."""

    __tablename__ = "user_media_ownerships"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    user_id: Mapped[int] = mapped_column(
        Integer,
        ForeignKey("users.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    # 'book' in v15.10.0; pronto per 'movie' in TRACKERS-051
    media_type: Mapped[str] = mapped_column(
        String(20), nullable=False, default="book", server_default="book", index=True
    )
    book_work_id: Mapped[Optional[int]] = mapped_column(
        Integer,
        ForeignKey("book_works.id", ondelete="CASCADE"),
        nullable=True,
        index=True,
    )
    book_edition_id: Mapped[Optional[int]] = mapped_column(
        Integer,
        ForeignKey("book_editions.id", ondelete="SET NULL"),
        nullable=True,
    )
    movie_tmdb_id: Mapped[Optional[int]] = mapped_column(
        Integer,
        ForeignKey("tmdb_movies.tmdb_id", ondelete="CASCADE"),
        nullable=True,
        index=True,
    )

    # Per i Libri: 'paper' | 'ebook' | 'audiobook'
    owned_format: Mapped[str] = mapped_column(String(30), nullable=False)
    copies_count: Mapped[int] = mapped_column(Integer, nullable=False, default=1, server_default="1")

    # Predisposizione TRACKERS-051 (scaffali / supporto digitale / prestiti)
    location_label: Mapped[Optional[str]] = mapped_column(String(120), nullable=True)
    loaned_to: Mapped[Optional[str]] = mapped_column(String(120), nullable=True)
    loaned_at: Mapped[Optional[date]] = mapped_column(Date, nullable=True)
    loan_notes: Mapped[Optional[str]] = mapped_column(Text, nullable=True)

    obtained_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        default=lambda: datetime.now(timezone.utc),
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        default=lambda: datetime.now(timezone.utc),
    )

    user: Mapped["User"] = relationship("User")
    book_work: Mapped[Optional["BookWork"]] = relationship("BookWork")
    book_edition: Mapped[Optional["BookEdition"]] = relationship("BookEdition")
    movie: Mapped[Optional["TMDBMovie"]] = relationship("TMDBMovie")

    __table_args__ = (
        Index(
            "uq_user_book_ownership_edition",
            "user_id",
            "book_work_id",
            "owned_format",
            "book_edition_id",
            unique=True,
            postgresql_where=text(
                "media_type = 'book' AND book_work_id IS NOT NULL AND book_edition_id IS NOT NULL"
            ),
            sqlite_where=text(
                "media_type = 'book' AND book_work_id IS NOT NULL AND book_edition_id IS NOT NULL"
            ),
        ),
        Index(
            "uq_user_book_ownership_no_edition",
            "user_id",
            "book_work_id",
            "owned_format",
            unique=True,
            postgresql_where=text(
                "media_type = 'book' AND book_work_id IS NOT NULL AND book_edition_id IS NULL"
            ),
            sqlite_where=text(
                "media_type = 'book' AND book_work_id IS NOT NULL AND book_edition_id IS NULL"
            ),
        ),
    )

    def __repr__(self) -> str:
        return (
            f"<UserMediaOwnership id={self.id} user={self.user_id} type={self.media_type!r} "
            f"work={self.book_work_id} fmt={self.owned_format!r}>"
        )
