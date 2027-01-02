"""
Modelli SQLAlchemy per Saghe N:M Libri e Proposte/Registro Unioni-Separazioni Admin (`v15.10.0`).

- `BookSaga` / `BookWorkSaga`: più saghe per libro, posizioni decimali (`1.5`), aggiunta per tutti,
  modifica/eliminazione riservata agli Admin.
- `BookWorkMergeProposal`: proposte `Titolo + Autore` visibili solo in Admin.
- `BookWorkMergeLedger`: registro reversibile delle unioni/separazioni Admin; `reversal_snapshot`
  contiene solo ID interi e stati tecnici minimi (mai testi personali) e `performed_by_user_id`
  usa `ON DELETE SET NULL` per non bloccare mai `purge-user`.
"""
from __future__ import annotations

from datetime import datetime, timezone
from decimal import Decimal
from typing import TYPE_CHECKING, List, Optional

from sqlalchemy import (
    CheckConstraint,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    JSON,
    Numeric,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from backend.core.database import Base

if TYPE_CHECKING:
    from backend.domains.trackers.book_work_models import BookWork
    from backend.domains.users.models import User


class BookSaga(Base):
    """Saga o collana di libri (da fonti esterne o inserita manualmente)."""

    __tablename__ = "book_sagas"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    name: Mapped[str] = mapped_column(String(255), nullable=False)
    normalized_name: Mapped[str] = mapped_column(String(255), nullable=False, unique=True, index=True)
    description: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    total_planned_volumes: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    source: Mapped[str] = mapped_column(
        String(32), nullable=False, default="manual", server_default="manual"
    )
    external_saga_key: Mapped[Optional[str]] = mapped_column(String(120), nullable=True, index=True)
    # Correzioni manuali Admin sulla saga (volumi nascosti, numeri corretti, volumi aggiunti)
    admin_overrides: Mapped[Optional[dict]] = mapped_column(JSON, nullable=True)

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

    work_links: Mapped[List["BookWorkSaga"]] = relationship(
        "BookWorkSaga",
        back_populates="saga",
        cascade="all, delete-orphan",
    )

    def __repr__(self) -> str:
        return f"<BookSaga id={self.id} name={self.name!r}>"


class BookWorkSaga(Base):
    """Associazione N:M tra un'Opera e una Saga, con supporto a posizioni intermedie (`1.5`)."""

    __tablename__ = "book_work_sagas"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    saga_id: Mapped[int] = mapped_column(
        Integer,
        ForeignKey("book_sagas.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    work_id: Mapped[int] = mapped_column(
        Integer,
        ForeignKey("book_works.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    position: Mapped[Optional[Decimal]] = mapped_column(Numeric(6, 2), nullable=True)
    position_label: Mapped[Optional[str]] = mapped_column(String(32), nullable=True)

    created_by_user_id: Mapped[Optional[int]] = mapped_column(
        Integer,
        ForeignKey("users.id", ondelete="SET NULL"),
        nullable=True,
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        default=lambda: datetime.now(timezone.utc),
    )

    saga: Mapped["BookSaga"] = relationship("BookSaga", back_populates="work_links")
    work: Mapped["BookWork"] = relationship("BookWork")

    __table_args__ = (
        UniqueConstraint("saga_id", "work_id", name="ux_book_work_sagas_saga_work"),
        Index("ix_book_work_sagas_saga_pos", "saga_id", "position", "work_id"),
    )

    def __repr__(self) -> str:
        return f"<BookWorkSaga saga={self.saga_id} work={self.work_id} pos={self.position}>"


class BookWorkMergeProposal(Base):
    """Proposta di possibile unione fra due Opere (stesso Titolo + Autore), visibile solo in Admin."""

    __tablename__ = "book_work_merge_proposals"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    left_work_id: Mapped[int] = mapped_column(
        Integer,
        ForeignKey("book_works.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    right_work_id: Mapped[int] = mapped_column(
        Integer,
        ForeignKey("book_works.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    match_reason: Mapped[str] = mapped_column(String(64), nullable=False)
    status: Mapped[str] = mapped_column(
        String(20), nullable=False, default="pending", server_default="pending", index=True
    )
    resolved_by_user_id: Mapped[Optional[int]] = mapped_column(
        Integer,
        ForeignKey("users.id", ondelete="SET NULL"),
        nullable=True,
    )
    resolved_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        default=lambda: datetime.now(timezone.utc),
    )

    __table_args__ = (
        UniqueConstraint("left_work_id", "right_work_id", name="ux_book_merge_proposal_pair"),
        CheckConstraint("left_work_id < right_work_id", name="ck_book_merge_proposal_ordered"),
        Index("ix_book_merge_proposals_status_id", "status", "id"),
    )


class BookWorkMergeLedger(Base):
    """
    Registro audit reversibile delle operazioni Admin di unione/separazione Opere.
    `reversal_snapshot` contiene SOLO ID numerici e stati tecnici (zero testi personali)
    e non viene mai restituito dalle API.
    """

    __tablename__ = "book_work_merge_ledger"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    operation_type: Mapped[str] = mapped_column(String(20), nullable=False)  # 'merge_works' | 'split_edition'
    target_work_id: Mapped[int] = mapped_column(
        Integer,
        ForeignKey("book_works.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    source_work_id: Mapped[Optional[int]] = mapped_column(
        Integer,
        ForeignKey("book_works.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )
    affected_edition_ids: Mapped[list] = mapped_column(JSON, nullable=False, default=list)
    reversal_snapshot: Mapped[dict] = mapped_column(JSON, nullable=False, default=dict)

    # Nullable con SET NULL per non bloccare mai l'eliminazione definitiva di un account Admin
    performed_by_user_id: Mapped[Optional[int]] = mapped_column(
        Integer,
        ForeignKey("users.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )
    performed_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        default=lambda: datetime.now(timezone.utc),
    )
    reverted_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    reverted_by_user_id: Mapped[Optional[int]] = mapped_column(
        Integer,
        ForeignKey("users.id", ondelete="SET NULL"),
        nullable=True,
    )

    performed_by_user: Mapped[Optional["User"]] = relationship(
        "User", foreign_keys=[performed_by_user_id]
    )
    reverted_by_user: Mapped[Optional["User"]] = relationship(
        "User", foreign_keys=[reverted_by_user_id]
    )
