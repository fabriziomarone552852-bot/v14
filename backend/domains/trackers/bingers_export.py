"""
Bingers ZIP/CSV export generator for both TV Series and Movies.
Produces library.csv, watches.csv, ratings.csv, and lists.csv.
"""

import csv
import io
import zipfile
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from backend.domains.trackers.models import (
    TMDBSeries,
    TMDBEpisode,
    UserSeriesTracking,
    UserEpisodeLog,
    UserSeriesLog,
    TMDBMovie,
    UserMovieTracking,
    UserMovieLog,
    MediaList,
    MediaListItem,
)
from backend.domains.trackers.bingers_utils import (
    format_iso_datetime,
    vita_to_bingers_rating,
)
from backend.domains.users.models import User


def generate_bingers_export_archive(db: Session, user: User) -> io.BytesIO:
    """
    Generates a ZIP archive containing 4 CSV files formatted to Bingers specifications
    covering both TV Series and Movies:
    1. library.csv
    2. watches.csv
    3. ratings.csv
    4. lists.csv
    """
    buf = io.BytesIO()

    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as z:
        z.writestr("library.csv", _generate_library_csv(db, user))
        z.writestr("watches.csv", _generate_watches_csv(db, user))
        z.writestr("ratings.csv", _generate_ratings_csv(db, user))
        z.writestr("lists.csv", _generate_lists_csv(db, user))

    buf.seek(0)
    return buf


def _generate_library_csv(db: Session, user: User) -> str:
    output = io.StringIO()
    writer = csv.writer(output)
    writer.writerow([
        "type", "title", "original_title", "year", "tvdb_id", "tmdb_id",
        "favorite", "list_status", "added_at", "for_later_at", "stopped_watching_at", "hidden_at",
    ])

    fav_lists = db.execute(
        select(MediaList).where(
            MediaList.user_id == user.id,
            func.lower(MediaList.name).in_(("preferite", "preferiti")),
        )
    ).scalars().all()

    fav_series_ids = set()
    fav_movie_ids = set()
    if fav_lists:
        fav_list_ids = [fl.id for fl in fav_lists]
        fav_items = db.execute(
            select(MediaListItem).where(MediaListItem.list_id.in_(fav_list_ids))
        ).scalars().all()
        for item in fav_items:
            if item.series_tmdb_id is not None:
                fav_series_ids.add(item.series_tmdb_id)
            if item.movie_tmdb_id is not None:
                fav_movie_ids.add(item.movie_tmdb_id)

    # 1. Movies
    movie_trackings = db.execute(
        select(UserMovieTracking, TMDBMovie)
        .join(TMDBMovie, TMDBMovie.tmdb_id == UserMovieTracking.movie_tmdb_id)
        .where(UserMovieTracking.user_id == user.id)
        .order_by(UserMovieTracking.added_at.desc())
    ).all()

    for m_tracking, movie in movie_trackings:
        year_str = str(movie.release_date.year) if movie.release_date else ""
        is_fav = "yes" if m_tracking.movie_tmdb_id in fav_movie_ids else "no"
        writer.writerow([
            "movie",
            movie.title,
            movie.original_title or movie.title,
            year_str,
            "",  # tvdb_id
            movie.tmdb_id,
            is_fav,
            "following",
            format_iso_datetime(m_tracking.added_at),
            "",
            "",
            "",
        ])

    # 2. TV Series
    series_trackings = db.execute(
        select(UserSeriesTracking, TMDBSeries)
        .join(TMDBSeries, TMDBSeries.tmdb_id == UserSeriesTracking.series_tmdb_id)
        .where(UserSeriesTracking.user_id == user.id)
        .order_by(UserSeriesTracking.added_at.desc())
    ).all()

    for tracking, series in series_trackings:
        year_str = str(series.first_air_date.year) if series.first_air_date else ""
        is_fav = "yes" if tracking.series_tmdb_id in fav_series_ids else "no"

        status_raw = tracking.status
        stopped_at = ""
        for_later_at = ""

        if status_raw == "dropped":
            list_status = "stopped_watching"
            stopped_at = format_iso_datetime(tracking.updated_at or tracking.added_at)
        elif status_raw == "to_watch":
            list_status = "for_later"
            for_later_at = format_iso_datetime(tracking.added_at)
        elif status_raw in ("completed", "watched"):
            list_status = "completed"
        elif status_raw in ("on_hold", "paused"):
            list_status = "on_hold"
        else:
            list_status = "watching"

        writer.writerow([
            "show",
            series.title,
            series.original_title or series.title,
            year_str,
            "",  # tvdb_id
            series.tmdb_id,
            is_fav,
            list_status,
            format_iso_datetime(tracking.added_at),
            for_later_at,
            stopped_at,
            "",  # hidden_at
        ])

    return output.getvalue()


def _generate_watches_csv(db: Session, user: User) -> str:
    output = io.StringIO()
    writer = csv.writer(output)
    writer.writerow([
        "type", "title", "tvdb_id", "tmdb_id", "season_number", "episode_number",
        "first_watched_at", "last_watched_at", "plays",
    ])

    # 1. TV Episodes
    ep_stmt = (
        select(
            TMDBSeries.title,
            TMDBSeries.tmdb_id,
            TMDBEpisode.season_number,
            TMDBEpisode.episode_number,
            func.min(UserEpisodeLog.watched_at).label("first_watched"),
            func.max(UserEpisodeLog.watched_at).label("last_watched"),
            func.count(UserEpisodeLog.id).label("plays"),
        )
        .join(TMDBEpisode, TMDBEpisode.id == UserEpisodeLog.episode_id)
        .join(TMDBSeries, TMDBSeries.tmdb_id == TMDBEpisode.series_tmdb_id)
        .where(UserEpisodeLog.user_id == user.id)
        .group_by(
            TMDBSeries.title,
            TMDBSeries.tmdb_id,
            TMDBEpisode.season_number,
            TMDBEpisode.episode_number,
        )
        .order_by(func.max(UserEpisodeLog.watched_at).desc())
    )

    for row in db.execute(ep_stmt).all():
        writer.writerow([
            "episode",
            row.title,
            "",  # tvdb_id
            row.tmdb_id,
            row.season_number,
            row.episode_number,
            format_iso_datetime(row.first_watched),
            format_iso_datetime(row.last_watched),
            row.plays,
        ])

    # 2. Movies
    movie_stmt = (
        select(
            TMDBMovie.title,
            TMDBMovie.tmdb_id,
            func.min(UserMovieLog.watched_at).label("first_watched"),
            func.max(UserMovieLog.watched_at).label("last_watched"),
            func.count(UserMovieLog.id).label("plays"),
        )
        .join(TMDBMovie, TMDBMovie.tmdb_id == UserMovieLog.movie_tmdb_id)
        .where(UserMovieLog.user_id == user.id)
        .group_by(TMDBMovie.title, TMDBMovie.tmdb_id)
        .order_by(func.max(UserMovieLog.watched_at).desc())
    )

    for m_row in db.execute(movie_stmt).all():
        writer.writerow([
            "movie",
            m_row.title,
            "",  # tvdb_id
            m_row.tmdb_id,
            "",  # season_number
            "",  # episode_number
            format_iso_datetime(m_row.first_watched),
            format_iso_datetime(m_row.last_watched),
            m_row.plays,
        ])

    return output.getvalue()


def _generate_ratings_csv(db: Session, user: User) -> str:
    output = io.StringIO()
    writer = csv.writer(output)
    writer.writerow([
        "type", "title", "tvdb_id", "tmdb_id", "season_number", "episode_number",
        "rating", "favorite_character", "emotions",
    ])

    # 1. Episode ratings
    ep_stmt = (
        select(
            TMDBSeries.title,
            TMDBSeries.tmdb_id,
            TMDBEpisode.season_number,
            TMDBEpisode.episode_number,
            UserEpisodeLog.rating,
        )
        .join(TMDBEpisode, TMDBEpisode.id == UserEpisodeLog.episode_id)
        .join(TMDBSeries, TMDBSeries.tmdb_id == TMDBEpisode.series_tmdb_id)
        .where(UserEpisodeLog.user_id == user.id, UserEpisodeLog.rating.isnot(None))
        .order_by(UserEpisodeLog.watched_at.desc())
    )
    for ep_row in db.execute(ep_stmt).all():
        writer.writerow([
            "episode",
            ep_row.title,
            "",
            ep_row.tmdb_id,
            ep_row.season_number,
            ep_row.episode_number,
            vita_to_bingers_rating(ep_row.rating),
            "",
            "",
        ])

    # 2. Series ratings
    series_stmt = (
        select(TMDBSeries.title, TMDBSeries.tmdb_id, UserSeriesLog.rating)
        .join(TMDBSeries, TMDBSeries.tmdb_id == UserSeriesLog.series_tmdb_id)
        .where(UserSeriesLog.user_id == user.id, UserSeriesLog.rating.isnot(None))
    )
    for s_row in db.execute(series_stmt).all():
        writer.writerow([
            "show",
            s_row.title,
            "",
            s_row.tmdb_id,
            "",
            "",
            vita_to_bingers_rating(s_row.rating),
            "",
            "",
        ])

    # 3. Movie ratings
    movie_stmt = (
        select(TMDBMovie.title, TMDBMovie.tmdb_id, UserMovieLog.rating)
        .join(TMDBMovie, TMDBMovie.tmdb_id == UserMovieLog.movie_tmdb_id)
        .where(UserMovieLog.user_id == user.id, UserMovieLog.rating.isnot(None))
        .order_by(UserMovieLog.watched_at.desc())
    )
    for m_row in db.execute(movie_stmt).all():
        writer.writerow([
            "movie",
            m_row.title,
            "",
            m_row.tmdb_id,
            "",
            "",
            vita_to_bingers_rating(m_row.rating),
            "",
            "",
        ])

    return output.getvalue()


def _generate_lists_csv(db: Session, user: User) -> str:
    output = io.StringIO()
    writer = csv.writer(output)
    writer.writerow(["list_name", "list_description", "title", "type", "tvdb_id", "tmdb_id"])

    stmt = (
        select(MediaList, MediaListItem, TMDBSeries, TMDBMovie)
        .join(MediaListItem, MediaListItem.list_id == MediaList.id)
        .outerjoin(TMDBSeries, TMDBSeries.tmdb_id == MediaListItem.series_tmdb_id)
        .outerjoin(TMDBMovie, TMDBMovie.tmdb_id == MediaListItem.movie_tmdb_id)
        .where(MediaList.user_id == user.id)
        .order_by(MediaList.name.asc(), MediaListItem.sort_order.asc(), MediaListItem.id.asc())
    )

    for m_list, item, series, movie in db.execute(stmt).all():
        if (item.media_type == "movie" or item.movie_tmdb_id is not None) and movie is not None:
            writer.writerow([
                m_list.name,
                m_list.description or "",
                movie.title,
                "movie",
                "",
                movie.tmdb_id,
            ])
        elif series is not None:
            writer.writerow([
                m_list.name,
                m_list.description or "",
                series.title,
                "show",
                "",
                series.tmdb_id,
            ])

    return output.getvalue()
