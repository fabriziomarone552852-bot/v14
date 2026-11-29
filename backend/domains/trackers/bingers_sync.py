"""
Service orchestrator for Bingers Sync (Bidirectional Import and Export).
Supports both TV Series (shows & episodes) and Movies across:
- library.csv
- watches.csv
- ratings.csv
- lists.csv
"""

import csv
import io
from datetime import datetime
from typing import Any, Dict, List, Optional, Tuple

from fastapi import UploadFile
from sqlalchemy import select
from sqlalchemy.orm import Session

from backend.domains.trackers.models import (
    TMDBSeries,
    TMDBMovie,
    UserSeriesTracking,
    UserEpisodeLog,
    UserMovieTracking,
    UserMovieLog,
    MediaList,
)
from backend.domains.trackers.bingers_utils import (
    bingers_to_vita_rating,
    extract_csv_contents_from_upload,
)
from backend.domains.trackers.bingers_import_series import (
    import_series_library_row,
    import_episode_watch_row,
    import_episode_or_series_rating_row,
)
from backend.domains.trackers.bingers_import_movies import (
    import_movie_library_row,
    import_movie_watch_row,
    import_movie_rating_row,
    import_mixed_lists_csv,
)
from backend.domains.trackers.bingers_export import generate_bingers_export_archive
from backend.domains.users.models import User

__all__ = ["process_bingers_import", "generate_bingers_export_archive"]


async def process_bingers_import(
    db: Session, user: User, files: List[UploadFile]
) -> Dict[str, Any]:
    """
    Main orchestration logic for importing Bingers data (TV Series & Movies).
    Parses library.csv, watches.csv, ratings.csv, and lists.csv.
    """
    csv_contents = await extract_csv_contents_from_upload(files)

    result: Dict[str, Any] = {
        "success": True,
        "series_imported": 0,
        "movies_imported": 0,
        "episodes_logged": 0,
        "movie_watches_logged": 0,
        "ratings_imported": 0,
        "lists_created": 0,
        "movies_skipped": 0,
        "warnings": [],
        "errors": [],
    }

    if not csv_contents:
        result["success"] = False
        result["errors"].append(
            "Nessun file CSV valido (o archivio ZIP) rilevato nell'upload."
        )
        return result

    series_cache: Dict[int, TMDBSeries] = {}
    movie_cache: Dict[int, TMDBMovie] = {}

    existing_series_trackings: Dict[int, UserSeriesTracking] = {
        t.series_tmdb_id: t
        for t in db.execute(
            select(UserSeriesTracking).where(UserSeriesTracking.user_id == user.id)
        ).scalars().all()
    }
    existing_movie_trackings: Dict[int, UserMovieTracking] = {
        t.movie_tmdb_id: t
        for t in db.execute(
            select(UserMovieTracking).where(UserMovieTracking.user_id == user.id)
        ).scalars().all()
    }

    # 1. Ingestione library.csv (Serie TV + Film)
    if "library" in csv_contents:
        fav_series_holder: List[Optional[MediaList]] = [
            db.execute(
                select(MediaList).where(
                    MediaList.user_id == user.id, MediaList.name == "Preferite"
                )
            ).scalar_one_or_none()
        ]
        fav_movie_holder: List[Optional[MediaList]] = [
            db.execute(
                select(MediaList).where(
                    MediaList.user_id == user.id, MediaList.name == "Preferiti"
                )
            ).scalar_one_or_none()
        ]

        reader = csv.DictReader(io.StringIO(csv_contents["library"]))
        for row in reader:
            tmdb_id_str = (row.get("tmdb_id") or "").strip()
            if not tmdb_id_str.isdigit():
                continue
            tmdb_id = int(tmdb_id_str)
            media_type = (row.get("type") or "").strip().lower()

            if media_type == "movie":
                await import_movie_library_row(
                    db,
                    user,
                    row,
                    tmdb_id,
                    movie_cache,
                    existing_movie_trackings,
                    fav_movie_holder,
                    result,
                )
            else:
                await import_series_library_row(
                    db,
                    user,
                    row,
                    tmdb_id,
                    series_cache,
                    existing_series_trackings,
                    fav_series_holder,
                    result,
                )
        db.flush()

    # 2. Ingestione watches.csv (Diario Puntate + Visioni Film)
    ep_watches_map: Dict[Tuple[int, int, int], List[UserEpisodeLog]] = {}
    ep_watches_timestamps: Dict[Tuple[int, int, int], datetime] = {}
    movie_watches_map: Dict[int, List[UserMovieLog]] = {}
    movie_watches_timestamps: Dict[int, datetime] = {}

    if "watches" in csv_contents:
        reader = csv.DictReader(io.StringIO(csv_contents["watches"]))
        for row in reader:
            tmdb_id_str = (row.get("tmdb_id") or "").strip()
            if not tmdb_id_str.isdigit():
                continue
            tmdb_id = int(tmdb_id_str)
            row_type = (row.get("type") or "").strip().lower()
            season_str = (row.get("season_number") or "").strip()
            episode_str = (row.get("episode_number") or "").strip()

            if row_type == "movie":
                await import_movie_watch_row(
                    db,
                    user,
                    row,
                    tmdb_id,
                    movie_cache,
                    existing_movie_trackings,
                    result,
                    movie_watches_map,
                    movie_watches_timestamps,
                )
            elif season_str.isdigit() and episode_str.isdigit():
                await import_episode_watch_row(
                    db,
                    user,
                    row,
                    tmdb_id,
                    int(season_str),
                    int(episode_str),
                    series_cache,
                    existing_series_trackings,
                    result,
                    ep_watches_map,
                    ep_watches_timestamps,
                )
        db.flush()

    # 3. Ingestione ratings.csv (Voti Episodi, Serie TV & Film)
    if "ratings" in csv_contents:
        reader = csv.DictReader(io.StringIO(csv_contents["ratings"]))
        for row in reader:
            tmdb_id_str = (row.get("tmdb_id") or "").strip()
            rating_str = (row.get("rating") or "").strip()
            if not tmdb_id_str.isdigit() or not rating_str:
                continue

            converted = bingers_to_vita_rating(rating_str)
            if not converted:
                continue
            raw_rating, vita_rating = converted
            tmdb_id = int(tmdb_id_str)
            row_type = (row.get("type") or "").strip().lower()

            if row_type == "movie":
                await import_movie_rating_row(
                    db,
                    user,
                    row,
                    tmdb_id,
                    raw_rating,
                    vita_rating,
                    movie_cache,
                    existing_movie_trackings,
                    result,
                    movie_watches_map,
                    movie_watches_timestamps,
                )
            else:
                await import_episode_or_series_rating_row(
                    db,
                    user,
                    row,
                    tmdb_id,
                    raw_rating,
                    vita_rating,
                    series_cache,
                    result,
                    ep_watches_map,
                    ep_watches_timestamps,
                )
        db.flush()

    # 3b. Garantisci che ogni film marcato 'watched' da library.csv abbia almeno 1 log nel Diario
    watched_movie_ids = [
        m_id for m_id, tr in existing_movie_trackings.items() if tr.status == "watched"
    ]
    if watched_movie_ids:
        logged_movie_ids = set(
            db.execute(
                select(UserMovieLog.movie_tmdb_id).where(
                    UserMovieLog.user_id == user.id,
                    UserMovieLog.movie_tmdb_id.in_(watched_movie_ids),
                )
            ).scalars().all()
        )
        for m_id in watched_movie_ids:
            if m_id not in logged_movie_ids:
                tr = existing_movie_trackings[m_id]
                db.add(
                    UserMovieLog(
                        user_id=user.id,
                        movie_tmdb_id=m_id,
                        watched_at=tr.added_at,
                    )
                )
                result["movie_watches_logged"] += 1
        db.flush()

    # 4. Ingestione lists.csv (Liste Personali Miste Serie TV + Film)
    if "lists" in csv_contents:
        await import_mixed_lists_csv(
            db, user, csv_contents["lists"], series_cache, movie_cache, result
        )

    db.commit()
    return result
