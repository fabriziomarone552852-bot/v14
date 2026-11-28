"""Time Capsules domain models."""
from __future__ import annotations

from datetime import datetime, timezone
from typing import Optional

from sqlalchemy import DateTime, ForeignKey, Index, Integer, Text
from sqlalchemy.orm import Mapped, mapped_column

from backend.core.database import Base


class TimeCapsule(Base):
    """Lettera o nota sigillata dall'utente per essere sbloccata in futuro."""

    __tablename__ = "time_capsules"

    __table_args__ = (
        Index("ix_time_capsules_user_unlock", "user_id", "unlock_at"),
        Index(
            "ix_time_capsules_user_notify",
            "user_id",
            "unlock_notified_at",
            "unlock_at",
        ),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    user_id: Mapped[int] = mapped_column(
        Integer,
        ForeignKey("users.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    title: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    content: Mapped[str] = mapped_column(Text, nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        default=lambda: datetime.now(timezone.utc),
    )
    unlock_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    unlock_notified_at: Mapped[Optional[datetime]] = mapped_column(
        DateTime(timezone=True),
        nullable=True,
    )
    read_at: Mapped[Optional[datetime]] = mapped_column(
        DateTime(timezone=True),
        nullable=True,
    )
