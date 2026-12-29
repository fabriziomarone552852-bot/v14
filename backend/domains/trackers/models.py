"""
Database models for Trackers domain (TV Series).
Splits TMDB global data from User Tracking data.
"""

from datetime import date, datetime, timezone
from typing import TYPE_CHECKING, List, Optional
from sqlalchemy import (
    Boolean,
    CheckConstraint,
    Date,
    DateTime,
    Float,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
    JSON,
    UniqueConstraint,
    text,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from backend.core.database import Base

if TYPE_CHECKING:
    from backend.domains.categories.models import UserCategory
    from backend.domains.users.models import User


class TMDBSeries(Base):
    """Global TMDB catalog data for a TV Series (Shared across all users)."""

    __tablename__ = "tmdb_series"

    tmdb_id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=False)
    
    title: Mapped[str] = mapped_column(String(255), nullable=False)
    original_title: Mapped[Optional[str]] = mapped_column(String(255), nullable=True)
    overview: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    
    poster_path: Mapped[Optional[str]] = mapped_column(String(255), nullable=True)
    backdrop_path: Mapped[Optional[str]] = mapped_column(String(255), nullable=True)
    
    # TMDB status: 'Returning Series', 'Ended', 'Canceled', etc.
    tmdb_status: Mapped[Optional[str]] = mapped_column(String(50), nullable=True)
    
    # Extra metadata from backlog
    genres: Mapped[Optional[str]] = mapped_column(String(255), nullable=True)
    networks: Mapped[Optional[str]] = mapped_column(String(255), nullable=True)
    creators: Mapped[Optional[str]] = mapped_column(String(255), nullable=True)
    
    total_seasons: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    total_episodes: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    
    first_air_date: Mapped[Optional[date]] = mapped_column(Date, nullable=True)
    still_path: Mapped[Optional[str]] = mapped_column(String(255), nullable=True)
    last_air_date: Mapped[Optional[date]] = mapped_column(Date, nullable=True)
    vote_average: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    watch_providers: Mapped[Optional[list]] = mapped_column(JSON, nullable=True)
    providers_synced_at: Mapped[Optional[datetime]] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    credits_summary: Mapped[Optional[list]] = mapped_column(JSON, nullable=True)
    
    last_sync_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        default=lambda: datetime.now(timezone.utc),
    )

    episodes: Mapped[List["TMDBEpisode"]] = relationship(
        "TMDBEpisode",
        back_populates="series",
        cascade="all, delete-orphan",
    )
    user_trackings: Mapped[List["UserSeriesTracking"]] = relationship(
        "UserSeriesTracking",
        back_populates="tmdb_series",
        cascade="all, delete-orphan",
    )

    def __repr__(self) -> str:
        return f"<TMDBSeries tmdb_id={self.tmdb_id} title={self.title!r}>"


class TMDBEpisode(Base):
    """Global TMDB catalog data for a TV Episode (Shared across all users)."""

    __tablename__ = "tmdb_episodes"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    
    series_tmdb_id: Mapped[int] = mapped_column(
        Integer,
        ForeignKey("tmdb_series.tmdb_id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    
    season_number: Mapped[int] = mapped_column(Integer, nullable=False)
    episode_number: Mapped[int] = mapped_column(Integer, nullable=False)
    
    title: Mapped[Optional[str]] = mapped_column(String(255), nullable=True)
    overview: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    air_date: Mapped[Optional[date]] = mapped_column(Date, nullable=True)
    still_path: Mapped[Optional[str]] = mapped_column(String(255), nullable=True)
    vote_average: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    runtime: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    
    series: Mapped["TMDBSeries"] = relationship("TMDBSeries", back_populates="episodes")
    user_trackings: Mapped[List["UserEpisodeLog"]] = relationship(
        "UserEpisodeLog",
        back_populates="tmdb_episode",
        cascade="all, delete-orphan",
    )
    quotes: Mapped[List["TVQuote"]] = relationship(
        "TVQuote",
        back_populates="tmdb_episode",
        cascade="all, delete-orphan",
    )

    def __repr__(self) -> str:
        return f"<TMDBEpisode id={self.id} S{self.season_number}E{self.episode_number}>"


class UserSeriesTracking(Base):
    """User-specific tracking data for a TV Series."""

    __tablename__ = "user_series_tracking"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    
    user_id: Mapped[int] = mapped_column(
        Integer,
        ForeignKey("users.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    series_tmdb_id: Mapped[int] = mapped_column(
        Integer,
        ForeignKey("tmdb_series.tmdb_id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    
    # User's personal status: 'to_watch', 'watching', 'watched', 'dropped'
    status: Mapped[str] = mapped_column(String(50), nullable=False, default="to_watch", index=True)
    
    # Custom images
    custom_poster_path: Mapped[Optional[str]] = mapped_column(String(255), nullable=True)
    custom_backdrop_path: Mapped[Optional[str]] = mapped_column(String(255), nullable=True)
    
    is_rewatching: Mapped[bool] = mapped_column(Boolean, default=False, server_default="0", nullable=False)
    
    added_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        default=lambda: datetime.now(timezone.utc)
    )
    updated_at: Mapped[Optional[datetime]] = mapped_column(
        DateTime(timezone=True),
        nullable=True,
        onupdate=lambda: datetime.now(timezone.utc)
    )

    # Relationships
    user: Mapped["User"] = relationship("User")
    tmdb_series: Mapped["TMDBSeries"] = relationship("TMDBSeries", back_populates="user_trackings")

    def __repr__(self) -> str:
        return f"<UserSeriesTracking id={self.id} user={self.user_id} series={self.series_tmdb_id} status={self.status}>"



class UserTVPlatform(Base):
    """Piattaforme di visione personalizzate dell'utente."""
    __tablename__ = "tv_user_platforms"
    
    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    user_id: Mapped[int] = mapped_column(Integer, ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    name: Mapped[str] = mapped_column(String(100), nullable=False)
    
    # Relationships
    user: Mapped["User"] = relationship("User")

class UserSeriesLog(Base):
    """
    User progress/reviews for specific series (Diary pattern).
    Each row represents a specific viewing of the series (rewatch) or a separate review.
    """
    __tablename__ = "tv_user_series_logs"
    
    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    user_id: Mapped[int] = mapped_column(Integer, ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    series_tmdb_id: Mapped[int] = mapped_column(Integer, ForeignKey("tmdb_series.tmdb_id", ondelete="CASCADE"), nullable=False, index=True)
    
    rating: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    notes: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    
    review_visibility: Mapped[str] = mapped_column(String(50), nullable=False, default="friends_only")
    
    watched_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        default=lambda: datetime.now(timezone.utc)
    )
    
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        default=lambda: datetime.now(timezone.utc)
    )
    
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        default=lambda: datetime.now(timezone.utc),
        onupdate=lambda: datetime.now(timezone.utc)
    )
    
    user: Mapped["User"] = relationship("User")
    tmdb_series: Mapped["TMDBSeries"] = relationship("TMDBSeries")
    tag_links: Mapped[List["TrackerReviewTag"]] = relationship(
        "TrackerReviewTag",
        back_populates="series_log",
        cascade="all, delete-orphan",
    )

    def __repr__(self) -> str:
        return f"<UserSeriesLog id={self.id} user={self.user_id} series={self.series_tmdb_id}>"


class UserSeasonLog(Base):
    """
    User viewing logs and reviews for specific TV seasons (Diary pattern).
    Each row represents a rating/review or viewing session for a single season.
    """
    __tablename__ = "tv_user_season_logs"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True, index=True)
    user_id: Mapped[int] = mapped_column(
        Integer,
        ForeignKey("users.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    series_tmdb_id: Mapped[int] = mapped_column(
        Integer,
        ForeignKey("tmdb_series.tmdb_id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    season_number: Mapped[int] = mapped_column(Integer, nullable=False, index=True)

    rating: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    notes: Mapped[Optional[str]] = mapped_column(Text, nullable=True)

    review_visibility: Mapped[str] = mapped_column(String(50), nullable=False, default="friends_only")

    watched_at: Mapped[Optional[datetime]] = mapped_column(
        DateTime(timezone=True),
        nullable=True,
    )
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
    tmdb_series: Mapped["TMDBSeries"] = relationship("TMDBSeries")

    __table_args__ = (
        Index(
            "ix_tv_user_season_logs_user_series_season",
            "user_id",
            "series_tmdb_id",
            "season_number",
        ),
    )

    def __repr__(self) -> str:
        return (
            f"<UserSeasonLog id={self.id} user={self.user_id} "
            f"series={self.series_tmdb_id} S{self.season_number}>"
        )

class UserEpisodeLog(Base):
    """
    User progress for specific episodes (Diary pattern).
    Each row represents a specific viewing of the episode (rewatch).
    """
    __tablename__ = "tv_user_episode_logs"
    
    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    user_id: Mapped[int] = mapped_column(Integer, ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    episode_id: Mapped[int] = mapped_column(Integer, ForeignKey("tmdb_episodes.id", ondelete="CASCADE"), nullable=False)
    
    rating: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    notes: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    
    # Privacy & Social Sharing (FEAT-007)
    review_visibility: Mapped[str] = mapped_column(String(50), nullable=False, default="friends_only")
    viewing_platform_id: Mapped[Optional[int]] = mapped_column(Integer, ForeignKey("tv_user_platforms.id", ondelete="SET NULL"), nullable=True)
    
    watched_at: Mapped[Optional[datetime]] = mapped_column(
        DateTime(timezone=True),
        nullable=True,
    )
    
    # Relationships
    user: Mapped["User"] = relationship("User")
    tmdb_episode: Mapped["TMDBEpisode"] = relationship("TMDBEpisode", back_populates="user_trackings")
    viewing_platform: Mapped[Optional["UserTVPlatform"]] = relationship("UserTVPlatform")

    def __repr__(self) -> str:
        return f"<UserEpisodeLog id={self.id} user={self.user_id} episode={self.episode_id}>"


class TVQuote(Base):
    """Quotes from TV series saved by the user.
    Linked directly to the specific episode.
    """

    __tablename__ = "tracker_tv_quotes"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    user_id: Mapped[int] = mapped_column(
        Integer,
        ForeignKey("users.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    episode_id: Mapped[int] = mapped_column(
        Integer,
        ForeignKey("tmdb_episodes.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    
    quote_text: Mapped[str] = mapped_column(Text, nullable=False)
    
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
    tmdb_episode: Mapped["TMDBEpisode"] = relationship("TMDBEpisode", back_populates="quotes")

    def __repr__(self) -> str:
        return f"<TVQuote id={self.id} episode_id={self.episode_id}>"

class MediaList(Base):
    __tablename__ = "media_lists"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    user_id: Mapped[int] = mapped_column(
        Integer,
        ForeignKey("users.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    name: Mapped[str] = mapped_column(String(100), nullable=False)
    description: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    
    visibility: Mapped[str] = mapped_column(String(50), default="private")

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
    items: Mapped[List["MediaListItem"]] = relationship(
        "MediaListItem",
        back_populates="media_list",
        cascade="all, delete-orphan",
    )

    def __repr__(self) -> str:
        return f"<MediaList id={self.id} name={self.name!r}>"


class MediaListItem(Base):
    """
    Principio Architetturale (Liste Miste):
    Attualmente questa tabella gestisce solo le Serie TV (series_tmdb_id), ma 
    è concepita per diventare una lista mista multimediale universale.
    In futuro, per supportare nuovi elementi (es. film, libri, videogiochi),
    basterà aggiungere nuove colonne opzionali (es. movie_tmdb_id, book_id) 
    e idealmente un campo `media_type` per distinguere rapidamente il contenuto.
    """
    __tablename__ = "media_list_items"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    list_id: Mapped[int] = mapped_column(
        Integer,
        ForeignKey("media_lists.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )

    series_tmdb_id: Mapped[Optional[int]] = mapped_column(
        Integer,
        ForeignKey("tmdb_series.tmdb_id", ondelete="CASCADE"),
        nullable=True,
        index=True,
    )
    movie_tmdb_id: Mapped[Optional[int]] = mapped_column(
        Integer,
        ForeignKey("tmdb_movies.tmdb_id", ondelete="CASCADE"),
        nullable=True,
        index=True,
    )
    book_id: Mapped[Optional[int]] = mapped_column(
        Integer,
        ForeignKey("book_catalog.id", ondelete="CASCADE"),
        nullable=True,
        index=True,
    )
    book_work_id: Mapped[Optional[int]] = mapped_column(
        Integer,
        ForeignKey("book_works.id", ondelete="CASCADE"),
        nullable=True,
        index=True,
    )
    media_type: Mapped[str] = mapped_column(String(20), default="tv", server_default="tv", nullable=False)

    sort_order: Mapped[int] = mapped_column(Integer, default=0)

    added_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        default=lambda: datetime.now(timezone.utc),
    )

    media_list: Mapped["MediaList"] = relationship("MediaList", back_populates="items")
    series: Mapped[Optional["TMDBSeries"]] = relationship("TMDBSeries")
    movie: Mapped[Optional["TMDBMovie"]] = relationship("TMDBMovie")
    book: Mapped[Optional["BookCatalog"]] = relationship("BookCatalog")
    book_work: Mapped[Optional["BookWork"]] = relationship("BookWork")

    __table_args__ = (
        Index(
            "uq_media_list_items_list_book_work",
            "list_id",
            "book_work_id",
            unique=True,
            postgresql_where=text("book_work_id IS NOT NULL"),
            sqlite_where=text("book_work_id IS NOT NULL"),
        ),
    )

    def __repr__(self) -> str:
        return (
            f"<MediaListItem id={self.id} list_id={self.list_id} type={self.media_type} "
            f"series={self.series_tmdb_id} movie={self.movie_tmdb_id} "
            f"book={self.book_id} book_work={self.book_work_id}>"
        )


from datetime import timedelta

class SeriesMatchSession(Base):
    __tablename__ = "series_match_sessions"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    initiator_id: Mapped[int] = mapped_column(
        Integer,
        ForeignKey("users.id", ondelete="CASCADE"),
        nullable=False,
        index=True
    )
    status: Mapped[str] = mapped_column(String(20), default="pending")  # pending, completed, cancelled
    
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        default=lambda: datetime.now(timezone.utc)
    )
    expires_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        default=lambda: datetime.now(timezone.utc) + timedelta(hours=24)
    )

    initiator: Mapped["User"] = relationship("User")
    participants: Mapped[List["SeriesMatchParticipant"]] = relationship(
        "SeriesMatchParticipant",
        back_populates="session",
        cascade="all, delete-orphan"
    )

    def __repr__(self) -> str:
        return f"<SeriesMatchSession id={self.id} initiator={self.initiator_id} status={self.status}>"


class SeriesMatchParticipant(Base):
    __tablename__ = "series_match_participants"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    session_id: Mapped[int] = mapped_column(
        Integer,
        ForeignKey("series_match_sessions.id", ondelete="CASCADE"),
        nullable=False,
        index=True
    )
    user_id: Mapped[int] = mapped_column(
        Integer,
        ForeignKey("users.id", ondelete="CASCADE"),
        nullable=False,
        index=True
    )
    
    media_list_id: Mapped[Optional[int]] = mapped_column(
        Integer,
        ForeignKey("media_lists.id", ondelete="SET NULL"),
        nullable=True
    )
    use_entire_catalog: Mapped[bool] = mapped_column(Boolean, default=False)
    
    status: Mapped[str] = mapped_column(String(20), default="invited")  # invited, joined, declined
    
    joined_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)

    session: Mapped["SeriesMatchSession"] = relationship("SeriesMatchSession", back_populates="participants")
    user: Mapped["User"] = relationship("User")
    media_list: Mapped[Optional["MediaList"]] = relationship("MediaList")

    def __repr__(self) -> str:
        return f"<SeriesMatchParticipant id={self.id} session={self.session_id} user={self.user_id} status={self.status}>"


# ==========================================
# 🎬 DOMINIO FILM (MOVIE TRACKER)
# ==========================================

class TMDBMovie(Base):
    """Global TMDB catalog data for a Movie (Shared across all users)."""

    __tablename__ = "tmdb_movies"

    tmdb_id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=False)

    title: Mapped[str] = mapped_column(String(255), nullable=False)
    original_title: Mapped[Optional[str]] = mapped_column(String(255), nullable=True)
    overview: Mapped[Optional[str]] = mapped_column(Text, nullable=True)

    poster_path: Mapped[Optional[str]] = mapped_column(String(255), nullable=True)
    backdrop_path: Mapped[Optional[str]] = mapped_column(String(255), nullable=True)

    genres: Mapped[Optional[str]] = mapped_column(String(255), nullable=True)
    runtime: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)

    release_date: Mapped[Optional[date]] = mapped_column(Date, nullable=True)
    italy_release_date: Mapped[Optional[date]] = mapped_column(Date, nullable=True)
    vote_average: Mapped[Optional[float]] = mapped_column(Float, nullable=True)

    # Saga / Collezione TMDB
    collection_id: Mapped[Optional[int]] = mapped_column(Integer, nullable=True, index=True)
    collection_name: Mapped[Optional[str]] = mapped_column(String(255), nullable=True)
    collection_poster_path: Mapped[Optional[str]] = mapped_column(String(255), nullable=True)
    collection_backdrop_path: Mapped[Optional[str]] = mapped_column(String(255), nullable=True)

    # Piattaforme streaming TMDB in Italia (flatrate / free / ads)
    watch_providers: Mapped[Optional[list]] = mapped_column(JSON, nullable=True)
    providers_synced_at: Mapped[Optional[datetime]] = mapped_column(
        DateTime(timezone=True),
        nullable=True,
    )
    credits_summary: Mapped[Optional[list]] = mapped_column(JSON, nullable=True)

    last_sync_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        default=lambda: datetime.now(timezone.utc),
    )

    user_trackings: Mapped[List["UserMovieTracking"]] = relationship(
        "UserMovieTracking",
        back_populates="tmdb_movie",
        cascade="all, delete-orphan",
    )
    logs: Mapped[List["UserMovieLog"]] = relationship(
        "UserMovieLog",
        back_populates="tmdb_movie",
        cascade="all, delete-orphan",
    )
    quotes: Mapped[List["MovieQuote"]] = relationship(
        "MovieQuote",
        back_populates="tmdb_movie",
        cascade="all, delete-orphan",
    )

    def __repr__(self) -> str:
        return f"<TMDBMovie tmdb_id={self.tmdb_id} title={self.title!r}>"


class UserMovieTracking(Base):
    """User-specific tracking data for a Movie."""

    __tablename__ = "user_movie_tracking"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)

    user_id: Mapped[int] = mapped_column(
        Integer,
        ForeignKey("users.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    movie_tmdb_id: Mapped[int] = mapped_column(
        Integer,
        ForeignKey("tmdb_movies.tmdb_id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )

    # User's personal status: 'to_watch', 'watched'
    status: Mapped[str] = mapped_column(String(50), nullable=False, default="to_watch", index=True)

    custom_poster_path: Mapped[Optional[str]] = mapped_column(String(255), nullable=True)
    custom_backdrop_path: Mapped[Optional[str]] = mapped_column(String(255), nullable=True)

    is_rewatching: Mapped[bool] = mapped_column(Boolean, default=False, server_default="0", nullable=False)

    obtained_at: Mapped[Optional[datetime]] = mapped_column(
        DateTime(timezone=True),
        nullable=True,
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
    tmdb_movie: Mapped["TMDBMovie"] = relationship("TMDBMovie", back_populates="user_trackings")

    __table_args__ = (
        UniqueConstraint("user_id", "movie_tmdb_id", name="ux_user_movie_tracking"),
    )

    def __repr__(self) -> str:
        return f"<UserMovieTracking id={self.id} user={self.user_id} movie={self.movie_tmdb_id} status={self.status}>"


class UserMovieLog(Base):
    """
    User viewing logs and reviews for specific movies (Diary pattern).
    Each row represents a specific viewing session (including rewatches).
    """

    __tablename__ = "movie_user_logs"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True, index=True)
    user_id: Mapped[int] = mapped_column(
        Integer,
        ForeignKey("users.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    movie_tmdb_id: Mapped[int] = mapped_column(
        Integer,
        ForeignKey("tmdb_movies.tmdb_id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )

    rating: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    notes: Mapped[Optional[str]] = mapped_column(Text, nullable=True)

    review_visibility: Mapped[str] = mapped_column(String(50), nullable=False, default="friends_only")
    viewing_platform_id: Mapped[Optional[int]] = mapped_column(
        Integer, ForeignKey("tv_user_platforms.id", ondelete="SET NULL"), nullable=True
    )

    watched_at: Mapped[Optional[datetime]] = mapped_column(
        DateTime(timezone=True),
        nullable=True,
    )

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
    tmdb_movie: Mapped["TMDBMovie"] = relationship("TMDBMovie", back_populates="logs")
    viewing_platform: Mapped[Optional["UserTVPlatform"]] = relationship("UserTVPlatform")
    tag_links: Mapped[List["TrackerReviewTag"]] = relationship(
        "TrackerReviewTag",
        back_populates="movie_log",
        cascade="all, delete-orphan",
    )

    def __repr__(self) -> str:
        return f"<UserMovieLog id={self.id} user={self.user_id} movie={self.movie_tmdb_id}>"


class MovieQuote(Base):
    """Quotes from Movies saved by the user."""

    __tablename__ = "tracker_movie_quotes"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    user_id: Mapped[int] = mapped_column(
        Integer,
        ForeignKey("users.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    movie_tmdb_id: Mapped[int] = mapped_column(
        Integer,
        ForeignKey("tmdb_movies.tmdb_id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )

    quote_text: Mapped[str] = mapped_column(Text, nullable=False)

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
    tmdb_movie: Mapped["TMDBMovie"] = relationship("TMDBMovie", back_populates="quotes")

    def __repr__(self) -> str:
        return f"<MovieQuote id={self.id} user_id={self.user_id} movie_id={self.movie_tmdb_id}>"


class TrackerReviewTag(Base):
    """
    Associazione tra un tag media (user_categories con genre=MEDIA_TAG)
    e una recensione di Serie TV (UserSeriesLog) o Film (UserMovieLog).
    """

    __tablename__ = "tracker_review_tags"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    user_id: Mapped[int] = mapped_column(
        Integer,
        ForeignKey("users.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    category_id: Mapped[int] = mapped_column(
        Integer,
        ForeignKey("user_categories.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    series_log_id: Mapped[Optional[int]] = mapped_column(
        Integer,
        ForeignKey("tv_user_series_logs.id", ondelete="CASCADE"),
        nullable=True,
        index=True,
    )
    movie_log_id: Mapped[Optional[int]] = mapped_column(
        Integer,
        ForeignKey("movie_user_logs.id", ondelete="CASCADE"),
        nullable=True,
        index=True,
    )
    book_log_id: Mapped[Optional[int]] = mapped_column(
        Integer,
        ForeignKey("book_user_logs.id", ondelete="CASCADE"),
        nullable=True,
        index=True,
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        default=lambda: datetime.now(timezone.utc),
    )

    __table_args__ = (
        CheckConstraint(
            "(series_log_id IS NOT NULL AND movie_log_id IS NULL AND book_log_id IS NULL) OR "
            "(series_log_id IS NULL AND movie_log_id IS NOT NULL AND book_log_id IS NULL) OR "
            "(series_log_id IS NULL AND movie_log_id IS NULL AND book_log_id IS NOT NULL)",
            name="ck_tracker_review_tag_single_target",
        ),
        UniqueConstraint(
            "series_log_id",
            "category_id",
            name="uq_tracker_review_tag_series",
        ),
        UniqueConstraint(
            "movie_log_id",
            "category_id",
            name="uq_tracker_review_tag_movie",
        ),
        UniqueConstraint(
            "book_log_id",
            "category_id",
            name="uq_tracker_review_tag_book",
        ),
    )

    user: Mapped["User"] = relationship("User")
    category: Mapped["UserCategory"] = relationship("UserCategory")
    series_log: Mapped[Optional["UserSeriesLog"]] = relationship(
        "UserSeriesLog",
        back_populates="tag_links",
    )
    movie_log: Mapped[Optional["UserMovieLog"]] = relationship(
        "UserMovieLog",
        back_populates="tag_links",
    )
    book_log: Mapped[Optional["UserBookLog"]] = relationship(
        "UserBookLog",
        back_populates="tag_links",
    )

    def __repr__(self) -> str:
        return (
            f"<TrackerReviewTag id={self.id} category_id={self.category_id} "
            f"series_log_id={self.series_log_id} movie_log_id={self.movie_log_id} "
            f"book_log_id={self.book_log_id}>"
        )


# Re-export Book Tracker models so SQLAlchemy metadata & Alembic always load them together
from backend.domains.trackers.book_models import (  # noqa: E402, F401
    BookAbandonedAttempt,
    BookCatalog,
    BookEdition,
    BookQuote,
    BookSaga,
    BookWork,
    BookWorkMergeLedger,
    BookWorkMergeProposal,
    BookWorkSaga,
    UserBookLog,
    UserBookReadingSession,
    UserBookTracking,
    UserMediaOwnership,
)
from backend.domains.trackers.progress_models import (  # noqa: E402, F401
    SeriesProgressCheckRun,
    SeriesProgressMismatchLog,
    UserSeriesProgress,
    UserSeriesProgressDirty,
)
