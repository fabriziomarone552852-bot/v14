"""
O(1) SQLAlchemy Core scalar & aggregate queries for Movie Statistics, Upcoming Releases,
and Movie Watch Calendar (`v15.9.13`, `TRACKERS-069`).
- Joins `user_movie_tracking` on every log query so logs of removed movies are excluded.
- Never hydrates ORM `TMDBMovie` / `UserMovieLog` objects and never downloads
  `credits_summary`, `watch_providers`, `overview`, or `notes`.
- Zero `AT TIME ZONE` in SQL (portable across PostgreSQL 17 and SQLite).
"""
from __future__ import annotations

from dataclasses import dataclass
from datetime import date, datetime
from typing import List, Optional

from sqlalchemy import Connection, and_, case, func, select

from backend.domains.trackers.diary_cursor import rome_day_bounds_utc, rome_day_str
from backend.domains.trackers.models import (
    TMDBMovie,
    UserMovieLog,
    UserMovieTracking,
    UserTVPlatform,
)
from backend.domains.trackers.movie_schemas import (
    MovieDashboardStats,
    MovieWatchCalendarItemResponse,
)
from backend.domains.trackers.stats_period_utils import ensure_utc


@dataclass(frozen=True)
class UpcomingMovieCoreRow:
    status: str
    tmdb_id: int
    title: str
    poster_path: Optional[str]
    backdrop_path: Optional[str]
    release_date: Optional[date]
    italy_release_date: Optional[date]


@dataclass(frozen=True)
class TrackedMovieLiteRow:
    movie_tmdb_id: int
    status: str
    title: str
    genres: Optional[str]
    runtime: int


@dataclass(frozen=True)
class MovieLogLiteRow:
    log_id: int
    movie_tmdb_id: int
    watched_at: Optional[datetime]
    rating: Optional[float]
    platform_name: Optional[str]


def eff_movie_runtime_expr():
    """Match Python `runtime or 100` (treats NULL and <= 0 as 100 minutes)."""
    return case(
        (and_(TMDBMovie.runtime.is_not(None), TMDBMovie.runtime > 0), TMDBMovie.runtime),
        else_=100,
    )


def fetch_upcoming_movies_core(conn: Connection, user_id: int) -> List[UpcomingMovieCoreRow]:
    rows = conn.execute(
        select(
            UserMovieTracking.status,
            TMDBMovie.tmdb_id,
            TMDBMovie.title,
            TMDBMovie.poster_path,
            TMDBMovie.backdrop_path,
            TMDBMovie.release_date,
            TMDBMovie.italy_release_date,
        )
        .join(TMDBMovie, TMDBMovie.tmdb_id == UserMovieTracking.movie_tmdb_id)
        .where(UserMovieTracking.user_id == user_id)
    ).all()
    return [
        UpcomingMovieCoreRow(
            status=str(r[0]),
            tmdb_id=int(r[1]),
            title=str(r[2]),
            poster_path=r[3],
            backdrop_path=r[4],
            release_date=r[5],
            italy_release_date=r[6],
        )
        for r in rows
    ]


def fetch_movie_dashboard_stats_core(
    conn: Connection,
    user_id: int,
    *,
    year_start_utc: datetime,
    year_end_utc: datetime,
) -> MovieDashboardStats:
    total_tracked, to_watch_cnt = conn.execute(
        select(
            func.count(UserMovieTracking.id),
            func.coalesce(
                func.sum(case((UserMovieTracking.status == "to_watch", 1), else_=0)),
                0,
            ),
        )
        .join(TMDBMovie, TMDBMovie.tmdb_id == UserMovieTracking.movie_tmdb_id)
        .where(UserMovieTracking.user_id == user_id)
    ).one()

    last_added = conn.execute(
        select(TMDBMovie.title)
        .select_from(UserMovieTracking)
        .join(TMDBMovie, TMDBMovie.tmdb_id == UserMovieTracking.movie_tmdb_id)
        .where(UserMovieTracking.user_id == user_id)
        .order_by(UserMovieTracking.added_at.desc(), UserMovieTracking.id.desc())
        .limit(1)
    ).scalar_one_or_none()

    watched_this_year = int(
        conn.execute(
            select(func.count(UserMovieLog.id))
            .select_from(UserMovieLog)
            .join(
                UserMovieTracking,
                (UserMovieTracking.user_id == UserMovieLog.user_id)
                & (UserMovieTracking.movie_tmdb_id == UserMovieLog.movie_tmdb_id),
            )
            .where(
                UserMovieLog.user_id == user_id,
                UserMovieLog.watched_at.is_not(None),
                UserMovieLog.watched_at >= year_start_utc,
                UserMovieLog.watched_at < year_end_utc,
            )
        ).scalar_one()
        or 0
    )

    last_watched = conn.execute(
        select(TMDBMovie.title)
        .select_from(UserMovieLog)
        .join(
            UserMovieTracking,
            (UserMovieTracking.user_id == UserMovieLog.user_id)
            & (UserMovieTracking.movie_tmdb_id == UserMovieLog.movie_tmdb_id),
        )
        .join(TMDBMovie, TMDBMovie.tmdb_id == UserMovieLog.movie_tmdb_id)
        .where(
            UserMovieLog.user_id == user_id,
            UserMovieLog.watched_at.is_not(None),
        )
        .order_by(
            UserMovieLog.watched_at.desc(),
            UserMovieLog.created_at.desc(),
            UserMovieLog.id.desc(),
        )
        .limit(1)
    ).scalar_one_or_none()

    return MovieDashboardStats(
        movies_watched_this_year=watched_this_year,
        total_movies_tracked=int(total_tracked or 0),
        movies_in_watchlist=int(to_watch_cnt or 0),
        last_added_movie=last_added,
        last_watched_movie=last_watched,
    )


def fetch_tracked_movies_lite(conn: Connection, user_id: int) -> List[TrackedMovieLiteRow]:
    rows = conn.execute(
        select(
            UserMovieTracking.movie_tmdb_id,
            UserMovieTracking.status,
            TMDBMovie.title,
            TMDBMovie.genres,
            eff_movie_runtime_expr(),
        )
        .join(TMDBMovie, TMDBMovie.tmdb_id == UserMovieTracking.movie_tmdb_id)
        .where(UserMovieTracking.user_id == user_id)
    ).all()
    return [
        TrackedMovieLiteRow(
            movie_tmdb_id=int(r[0]),
            status=str(r[1]),
            title=str(r[2]),
            genres=r[3],
            runtime=int(r[4]),
        )
        for r in rows
    ]


def fetch_user_movie_logs_lite(conn: Connection, user_id: int) -> List[MovieLogLiteRow]:
    """
    Fetch only scalar log columns for tracked movies, ordered chronologically
    (undated historic logs first, then `watched_at ASC, id ASC`) so first-watch vs rewatch
    detection happens in a single pass with zero extra sorting.
    """
    null_first_expr = case((UserMovieLog.watched_at.is_(None), 0), else_=1)
    rows = conn.execute(
        select(
            UserMovieLog.id,
            UserMovieLog.movie_tmdb_id,
            UserMovieLog.watched_at,
            UserMovieLog.rating,
            UserTVPlatform.name,
        )
        .select_from(UserMovieLog)
        .join(
            UserMovieTracking,
            (UserMovieTracking.user_id == UserMovieLog.user_id)
            & (UserMovieTracking.movie_tmdb_id == UserMovieLog.movie_tmdb_id),
        )
        .outerjoin(UserTVPlatform, UserTVPlatform.id == UserMovieLog.viewing_platform_id)
        .where(UserMovieLog.user_id == user_id)
        .order_by(
            null_first_expr.asc(),
            UserMovieLog.watched_at.asc(),
            UserMovieLog.id.asc(),
        )
    ).all()
    return [
        MovieLogLiteRow(
            log_id=int(r[0]),
            movie_tmdb_id=int(r[1]),
            watched_at=ensure_utc(r[2]),
            rating=float(r[3]) if r[3] is not None else None,
            platform_name=str(r[4]) if r[4] is not None else None,
        )
        for r in rows
    ]


def fetch_movie_watch_calendar_core(
    conn: Connection,
    user_id: int,
    start_date: date,
    end_date: date,
) -> List[MovieWatchCalendarItemResponse]:
    s_d, e_d = (end_date, start_date) if end_date < start_date else (start_date, end_date)
    start_utc, _ = rome_day_bounds_utc(s_d)
    _, end_utc = rome_day_bounds_utc(e_d)

    rows = conn.execute(
        select(
            UserMovieLog.id,
            UserMovieLog.watched_at,
            UserMovieLog.rating,
            TMDBMovie.tmdb_id,
            TMDBMovie.title,
            UserMovieTracking.custom_poster_path,
            TMDBMovie.poster_path,
            UserTVPlatform.name,
        )
        .select_from(UserMovieLog)
        .join(
            UserMovieTracking,
            (UserMovieTracking.user_id == UserMovieLog.user_id)
            & (UserMovieTracking.movie_tmdb_id == UserMovieLog.movie_tmdb_id),
        )
        .join(TMDBMovie, TMDBMovie.tmdb_id == UserMovieLog.movie_tmdb_id)
        .outerjoin(UserTVPlatform, UserTVPlatform.id == UserMovieLog.viewing_platform_id)
        .where(
            UserMovieLog.user_id == user_id,
            UserMovieLog.watched_at.is_not(None),
            UserMovieLog.watched_at >= start_utc,
            UserMovieLog.watched_at < end_utc,
        )
        .order_by(UserMovieLog.watched_at.asc(), UserMovieLog.id.asc())
    ).all()

    construct = MovieWatchCalendarItemResponse.model_construct
    items: List[MovieWatchCalendarItemResponse] = []
    for lid, w_raw, rating, mid, m_title, custom_poster, poster, plat_name in rows:
        w_utc = ensure_utc(w_raw)
        if w_utc is None:
            continue
        items.append(
            construct(
                log_id=int(lid),
                date_str=rome_day_str(w_utc),
                movie_tmdb_id=int(mid),
                movie_title=str(m_title),
                poster_path=custom_poster or poster,
                watched_at=w_utc,
                rating=float(rating) if rating is not None else None,
                notes=None,
                platform_name=str(plat_name) if plat_name is not None else None,
            )
        )
    return items
