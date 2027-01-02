"""
Modelli SQLAlchemy per il catalogo Libri `Opera + Edizioni` e tentativi abbandonati (`v15.10.0`).

Separazione strutturale:
- `BookWork` (`book_works`): l'Opera astratta condivisa fra utenti (voti amici, liste, saghe, citazioni).
- `BookEdition` (`book_editions`): le Edizioni concrete (lingua, formato, ISBN, pagine/durata, fonte).
- `BookAbandonedAttempt` (`book_abandoned_attempts`): tentativi abbandonati storicizzati su
  "Ricomincia da capo", completamente separati da `book_user_logs` così non contano mai
  come libri letti, riletture o recensioni.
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
    text,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from backend.core.database import Base

if TYPE_CHECKING:
    from backend.domains.users.models import User


class BookWork(Base):
    """Opera astratta condivisa (1 sola riga per libro, indipendente da edizione/lingua/formato)."""

    __tablename__ = "book_works"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)

    canonical_title: Mapped[str] = mapped_column(String(300), nullable=False, index=True)
    subtitle: Mapped[Optional[str]] = mapped_column(String(300), nullable=True)
    original_title: Mapped[Optional[str]] = mapped_column(String(300), nullable=True)
    normalized_title: Mapped[str] = mapped_column(String(300), nullable=False, index=True)

    authors: Mapped[list] = mapped_column(JSON, nullable=False, default=list)
    authors_text: Mapped[Optional[str]] = mapped_column(String(500), nullable=True)
    primary_author_norm: Mapped[Optional[str]] = mapped_column(String(200), nullable=True, index=True)

    # Trama salvabile SOLO da Apple Books, Open Library o inserimento manuale (MAI da Google Books)
    overview: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    overview_source: Mapped[Optional[str]] = mapped_column(String(32), nullable=True, index=True)

    genres: Mapped[Optional[str]] = mapped_column(String(255), nullable=True)
    first_published_year: Mapped[Optional[int]] = mapped_column(Integer, nullable=True, index=True)
    # Modificabile solo da Admin; gli utenti hanno `personal_italy_release_date` su tracking
    italy_release_date: Mapped[Optional[date]] = mapped_column(Date, nullable=True, index=True)

    # Solo URL testuale (MAI file binari, MAI URL/voto Google Books)
    default_cover_url: Mapped[Optional[str]] = mapped_column(String(500), nullable=True)
    cover_source: Mapped[Optional[str]] = mapped_column(String(32), nullable=True, index=True)
    average_rating: Mapped[Optional[float]] = mapped_column(Float, nullable=True)

    # ID esterni a livello Opera (big_book_id unico dato Big Book conservabile per i ToS)
    openlibrary_work_id: Mapped[Optional[str]] = mapped_column(String(64), nullable=True)
    big_book_id: Mapped[Optional[int]] = mapped_column(Integer, nullable=True, index=True)
    goodreads_work_id: Mapped[Optional[str]] = mapped_column(String(64), nullable=True, index=True)

    # Unione reversibile Admin (NULL = Opera attiva; self-FK gestita in 2-pass da backup_restore.py)
    merged_into_work_id: Mapped[Optional[int]] = mapped_column(
        Integer,
        ForeignKey("book_works.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )
    # Se True (impostato quando un Admin toglie/corregge una saga), il collegamento automatico resta bloccato
    saga_auto_link_blocked: Mapped[bool] = mapped_column(
        Boolean,
        nullable=False,
        default=False,
        server_default=text("false"),
    )
    # Campi corretti o svuotati dall'Admin: l'arricchimento automatico non li sovrascrive mai
    admin_locked_fields: Mapped[Optional[list]] = mapped_column(JSON, nullable=True)

    created_by_user_id: Mapped[Optional[int]] = mapped_column(
        Integer,
        ForeignKey("users.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )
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

    editions: Mapped[List["BookEdition"]] = relationship(
        "BookEdition",
        back_populates="work",
        cascade="all, delete-orphan",
    )
    created_by_user: Mapped[Optional["User"]] = relationship("User")

    __table_args__ = (
        Index("ix_book_works_norm_title_author", "normalized_title", "primary_author_norm"),
        Index(
            "uq_book_works_openlibrary_work_id",
            "openlibrary_work_id",
            unique=True,
            postgresql_where=text("openlibrary_work_id IS NOT NULL"),
            sqlite_where=text("openlibrary_work_id IS NOT NULL"),
        ),
    )

    def __repr__(self) -> str:
        return f"<BookWork id={self.id} title={self.canonical_title!r}>"


class BookEdition(Base):
    """Edizione concreta di un'Opera (lingua, formato, pagine/durata, ISBN, fonte e attribuzione)."""

    __tablename__ = "book_editions"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    work_id: Mapped[int] = mapped_column(
        Integer,
        ForeignKey("book_works.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )

    title: Mapped[str] = mapped_column(String(300), nullable=False)
    subtitle: Mapped[Optional[str]] = mapped_column(String(300), nullable=True)
    authors: Mapped[Optional[list]] = mapped_column(JSON, nullable=True)
    publisher: Mapped[Optional[str]] = mapped_column(String(255), nullable=True)
    published_date: Mapped[Optional[str]] = mapped_column(String(32), nullable=True)
    published_year: Mapped[Optional[int]] = mapped_column(Integer, nullable=True, index=True)
    language: Mapped[Optional[str]] = mapped_column(String(16), nullable=True)

    # 3 formati operativi: 'paper' | 'ebook' | 'audiobook'
    format: Mapped[str] = mapped_column(
        String(20), nullable=False, default="paper", server_default="paper"
    )
    # Dettaglio rilegatura facoltativo solo sulla scheda Edizione: 'paperback' | 'hardcover'
    binding_detail: Mapped[Optional[str]] = mapped_column(String(30), nullable=True)

    page_count: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    audio_duration_minutes: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)

    isbn_10: Mapped[Optional[str]] = mapped_column(String(20), nullable=True, index=True)
    isbn_13: Mapped[Optional[str]] = mapped_column(String(20), nullable=True)

    # Solo URL testuale da Open Library (Cover ID / OLID), Apple Books o manuale — MAI Google Books
    cover_url: Mapped[Optional[str]] = mapped_column(String(500), nullable=True)
    cover_source: Mapped[Optional[str]] = mapped_column(String(32), nullable=True, index=True)
    openlibrary_cover_id: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)

    # Fonte e link diretto per attribuzione ('apple_books' | 'google_books' | 'open_library' | 'manual' | ...)
    source: Mapped[str] = mapped_column(
        String(32), nullable=False, default="manual", server_default="manual"
    )
    source_url: Mapped[Optional[str]] = mapped_column(String(500), nullable=True)

    # Identificativi esterni univoci (con indici UNIQUE parziali per riuso deterministico anti-500)
    apple_track_id: Mapped[Optional[str]] = mapped_column(String(64), nullable=True)
    google_books_id: Mapped[Optional[str]] = mapped_column(String(64), nullable=True)
    openlibrary_edition_key: Mapped[Optional[str]] = mapped_column(String(64), nullable=True)
    goodreads_book_id: Mapped[Optional[str]] = mapped_column(String(64), nullable=True)
    storygraph_book_uid: Mapped[Optional[str]] = mapped_column(String(64), nullable=True)

    is_default_italian: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=False, server_default=text("false")
    )
    # Campi corretti o svuotati dall'Admin: l'arricchimento automatico non li sovrascrive mai
    admin_locked_fields: Mapped[Optional[list]] = mapped_column(JSON, nullable=True)
    created_by_user_id: Mapped[Optional[int]] = mapped_column(
        Integer,
        ForeignKey("users.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )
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

    work: Mapped["BookWork"] = relationship("BookWork", back_populates="editions")

    __table_args__ = (
        Index(
            "uq_book_editions_isbn_13",
            "isbn_13",
            unique=True,
            postgresql_where=text("isbn_13 IS NOT NULL"),
            sqlite_where=text("isbn_13 IS NOT NULL"),
        ),
        Index(
            "uq_book_editions_google_books_id",
            "google_books_id",
            unique=True,
            postgresql_where=text("google_books_id IS NOT NULL"),
            sqlite_where=text("google_books_id IS NOT NULL"),
        ),
        Index(
            "uq_book_editions_apple_track_id",
            "apple_track_id",
            unique=True,
            postgresql_where=text("apple_track_id IS NOT NULL"),
            sqlite_where=text("apple_track_id IS NOT NULL"),
        ),
        Index(
            "uq_book_editions_openlibrary_key",
            "openlibrary_edition_key",
            unique=True,
            postgresql_where=text("openlibrary_edition_key IS NOT NULL"),
            sqlite_where=text("openlibrary_edition_key IS NOT NULL"),
        ),
        Index(
            "uq_book_editions_goodreads_id",
            "goodreads_book_id",
            unique=True,
            postgresql_where=text("goodreads_book_id IS NOT NULL"),
            sqlite_where=text("goodreads_book_id IS NOT NULL"),
        ),
        Index(
            "uq_book_editions_storygraph_uid",
            "storygraph_book_uid",
            unique=True,
            postgresql_where=text("storygraph_book_uid IS NOT NULL"),
            sqlite_where=text("storygraph_book_uid IS NOT NULL"),
        ),
    )

    def __repr__(self) -> str:
        return f"<BookEdition id={self.id} work_id={self.work_id} format={self.format!r}>"


class BookAbandonedAttempt(Base):
    """
    Tentativo di lettura abbandonato e storicizzato quando l'utente sceglie "Ricomincia da capo".
    Separato da `book_user_logs` per garantire strutturalmente che un abbandono:
    - non conti mai come libro letto né come rilettura;
    - non compaia mai come recensione;
    - mantenga le proprie pagine/sessioni nelle statistiche storiche senza inquinare il nuovo ciclo.
    """

    __tablename__ = "book_abandoned_attempts"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    user_id: Mapped[int] = mapped_column(
        Integer,
        ForeignKey("users.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    work_id: Mapped[int] = mapped_column(
        Integer,
        ForeignKey("book_works.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    edition_id: Mapped[Optional[int]] = mapped_column(
        Integer,
        ForeignKey("book_editions.id", ondelete="SET NULL"),
        nullable=True,
    )
    cycle_number: Mapped[int] = mapped_column(Integer, nullable=False)
    reading_format: Mapped[str] = mapped_column(
        String(20), nullable=False, default="paper", server_default="paper"
    )
    started_rome_date: Mapped[Optional[date]] = mapped_column(Date, nullable=True)
    dropped_rome_date: Mapped[Optional[date]] = mapped_column(Date, nullable=True)
    stopped_page: Mapped[int] = mapped_column(Integer, nullable=False, default=0, server_default="0")
    stopped_percent: Mapped[float] = mapped_column(Float, nullable=False, default=0.0, server_default="0")
    stopped_minutes: Mapped[int] = mapped_column(Integer, nullable=False, default=0, server_default="0")
    unlogged_pages: Mapped[int] = mapped_column(Integer, nullable=False, default=0, server_default="0")
    unlogged_audio_minutes: Mapped[int] = mapped_column(Integer, nullable=False, default=0, server_default="0")
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        default=lambda: datetime.now(timezone.utc),
    )

    user: Mapped["User"] = relationship("User")
    work: Mapped["BookWork"] = relationship("BookWork")
    edition: Mapped[Optional["BookEdition"]] = relationship("BookEdition")

    __table_args__ = (
        UniqueConstraint("user_id", "work_id", "cycle_number", name="ux_book_abandoned_attempt_cycle"),
        Index("ix_book_abandoned_attempts_user_dropped", "user_id", "dropped_rome_date"),
    )

    def __repr__(self) -> str:
        return f"<BookAbandonedAttempt id={self.id} user={self.user_id} work={self.work_id} cycle={self.cycle_number}>"
