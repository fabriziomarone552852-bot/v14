"""
Modelli SQLAlchemy additivi per la `v15.9.11` (`user_series_progress`):
1. `UserSeriesProgress`: riepilogo 1:1 indipendente dalla data per `(user_id, series_tmdb_id)`.
2. `UserSeriesProgressDirty`: coda compatta popolata dai trigger DB (PK `(user_id, series_tmdb_id)`).
3. `SeriesProgressMismatchLog`: registro giornaliero deduplicato delle differenze in `shadow` e
   degli eventuali fallback automatici in `table`.
4. `SeriesProgressCheckRun`: storico delle verifiche notturne (`04:15`) e manuali da Admin.
"""
from __future__ import annotations

from datetime import date, datetime, timezone
from typing import Any, Optional

from sqlalchemy import JSON, Date, DateTime, ForeignKey, Index, Integer, String
from sqlalchemy.orm import Mapped, mapped_column

from backend.core.database import Base


class UserSeriesProgress(Base):
    __tablename__ = "user_series_progress"

    user_id: Mapped[int] = mapped_column(
        Integer,
        ForeignKey("users.id", ondelete="CASCADE"),
        primary_key=True,
    )
    series_tmdb_id: Mapped[int] = mapped_column(
        Integer,
        ForeignKey("tmdb_series.tmdb_id", ondelete="CASCADE"),
        primary_key=True,
    )
    regular_episodes_total: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    regular_episodes_watched: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    watched_minutes: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    last_watched_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)

    first_unwatched_ep_id: Mapped[Optional[int]] = mapped_column(
        Integer,
        ForeignKey("tmdb_episodes.id", ondelete="SET NULL"),
        nullable=True,
    )
    first_unwatched_air_date: Mapped[Optional[date]] = mapped_column(Date, nullable=True)

    next_rewatch_ep_id: Mapped[Optional[int]] = mapped_column(
        Integer,
        ForeignKey("tmdb_episodes.id", ondelete="SET NULL"),
        nullable=True,
    )
    rewatch_remaining_in_cycle: Mapped[int] = mapped_column(Integer, nullable=False, default=0)

    regular_max_air_date: Mapped[Optional[date]] = mapped_column(Date, nullable=True)
    regular_undated_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    episode_platforms: Mapped[list[str]] = mapped_column(JSON, nullable=False, default=list)
    computed_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        default=lambda: datetime.now(timezone.utc),
    )


class UserSeriesProgressDirty(Base):
    __tablename__ = "user_series_progress_dirty"

    user_id: Mapped[int] = mapped_column(
        Integer,
        ForeignKey("users.id", ondelete="CASCADE"),
        primary_key=True,
    )
    series_tmdb_id: Mapped[int] = mapped_column(
        Integer,
        ForeignKey("tmdb_series.tmdb_id", ondelete="CASCADE"),
        primary_key=True,
    )
    marked_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        default=lambda: datetime.now(timezone.utc),
    )


class SeriesProgressMismatchLog(Base):
    __tablename__ = "series_progress_mismatch_log"

    rome_day: Mapped[date] = mapped_column(Date, primary_key=True)
    user_id: Mapped[int] = mapped_column(
        Integer,
        ForeignKey("users.id", ondelete="CASCADE"),
        primary_key=True,
    )
    series_tmdb_id: Mapped[int] = mapped_column(
        Integer,
        ForeignKey("tmdb_series.tmdb_id", ondelete="CASCADE"),
        primary_key=True,
    )
    endpoint: Mapped[str] = mapped_column(String(32), nullable=False)
    occurrences: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    diff_sample: Mapped[dict[str, Any]] = mapped_column(JSON, nullable=False, default=dict)
    first_seen_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        default=lambda: datetime.now(timezone.utc),
    )
    last_seen_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        default=lambda: datetime.now(timezone.utc),
    )

    __table_args__ = (
        Index("ix_series_prog_mismatch_seen", "last_seen_at"),
    )


class SeriesProgressCheckRun(Base):
    __tablename__ = "series_progress_check_runs"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    started_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    finished_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    trigger_source: Mapped[str] = mapped_column(String(20), nullable=False)
    checked_users: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    checked_series: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    mismatches_fixed: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    orphans_cleaned: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    details_sample: Mapped[list[dict[str, Any]]] = mapped_column(
        JSON,
        nullable=False,
        default=list,
    )


__all__ = [
    "SeriesProgressCheckRun",
    "SeriesProgressMismatchLog",
    "UserSeriesProgress",
    "UserSeriesProgressDirty",
]
