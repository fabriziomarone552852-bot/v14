"""
Letterboxd ZIP/CSV export generator for Movies.
Produces files compatible with the official Letterboxd CSV importer:
- letterboxd_diary.csv (tmdbID,Title,Year,WatchedDate,Rating,Rewatch,Review)
- letterboxd_watchlist.csv (tmdbID,Title,Year)
"""

import csv
import io
import zipfile
from typing import Set

from sqlalchemy import select
from sqlalchemy.orm import Session

from backend.domains.trackers.models import (
    TMDBMovie,
    UserMovieTracking,
    UserMovieLog,
)
from backend.domains.trackers.bingers_utils import vita_to_bingers_rating
from backend.domains.users.models import User


def generate_letterboxd_export_archive(db: Session, user: User) -> io.BytesIO:
    """
    Generate a ZIP archive formatted for the official Letterboxd CSV importer:
    1. letterboxd_diary.csv
    2. letterboxd_watchlist.csv
    """
    diary_buf = io.StringIO()
    diary_writer = csv.writer(diary_buf)
    diary_writer.writerow(["tmdbID", "Title", "Year", "WatchedDate", "Rating", "Rewatch", "Review"])

    logs_stmt = (
        select(UserMovieLog, TMDBMovie)
        .join(TMDBMovie, TMDBMovie.tmdb_id == UserMovieLog.movie_tmdb_id)
        .where(UserMovieLog.user_id == user.id)
        .order_by(UserMovieLog.watched_at.asc().nullslast(), UserMovieLog.id.asc())
    )
    seen_movies: Set[int] = set()
    for log, movie in db.execute(logs_stmt).all():
        is_rewatch = "Yes" if movie.tmdb_id in seen_movies else ""
        seen_movies.add(movie.tmdb_id)
        year_str = str(movie.release_date.year) if movie.release_date else ""
        watched_str = log.watched_at.strftime("%Y-%m-%d") if log.watched_at else ""
        rating_val = vita_to_bingers_rating(log.rating) if log.rating is not None else ""
        diary_writer.writerow([
            movie.tmdb_id,
            movie.original_title or movie.title,
            year_str,
            watched_str,
            rating_val,
            is_rewatch,
            log.notes or "",
        ])

    watchlist_buf = io.StringIO()
    wl_writer = csv.writer(watchlist_buf)
    wl_writer.writerow(["tmdbID", "Title", "Year"])

    wl_stmt = (
        select(UserMovieTracking, TMDBMovie)
        .join(TMDBMovie, TMDBMovie.tmdb_id == UserMovieTracking.movie_tmdb_id)
        .where(
            UserMovieTracking.user_id == user.id,
            UserMovieTracking.status == "to_watch",
        )
        .order_by(UserMovieTracking.added_at.desc())
    )
    for _, movie in db.execute(wl_stmt).all():
        year_str = str(movie.release_date.year) if movie.release_date else ""
        wl_writer.writerow([
            movie.tmdb_id,
            movie.original_title or movie.title,
            year_str,
        ])

    out = io.BytesIO()
    with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as z:
        z.writestr("letterboxd_diary.csv", diary_buf.getvalue())
        z.writestr("letterboxd_watchlist.csv", watchlist_buf.getvalue())

    out.seek(0)
    return out
