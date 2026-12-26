"""
Service for Letterboxd Sync (Bidirectional Import & Export for Movies).
Imports official Letterboxd ZIP exports or standalone CSVs:
- watched.csv, watchlist.csv, diary.csv, ratings.csv, reviews.csv, likes/films.csv, lists/*.csv
Exports Vita Movie library in Letterboxd official import-compatible ZIP format.
"""

import csv
import io
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional, Set, Tuple
from zoneinfo import ZoneInfo

from fastapi import UploadFile
from sqlalchemy import select
from sqlalchemy.orm import Session

from backend.domains.trackers.models import (
    UserMovieTracking,
    UserMovieLog,
    MediaList,
    MediaListItem,
)
from backend.domains.trackers.bingers_utils import (
    bingers_to_vita_rating,
    ensure_utc,
    parse_iso_datetime,
)
from backend.domains.trackers.letterboxd_resolver import (
    FilmLookupKey,
    extract_letterboxd_contents,
    make_film_key,
    parse_letterboxd_list_csv,
    resolve_and_sync_letterboxd_movies,
)
from backend.domains.trackers.letterboxd_export import generate_letterboxd_export_archive
from backend.domains.users.models import User

__all__ = ["process_letterboxd_import", "generate_letterboxd_export_archive"]

ROME_TZ = ZoneInfo("Europe/Rome")


def _parse_date_utc(date_str: Optional[str]) -> Optional[datetime]:
    """Parse Letterboxd YYYY-MM-DD (or ISO) date into UTC datetime."""
    if not date_str or not date_str.strip():
        return None
    return parse_iso_datetime(date_str.strip())


def _same_calendar_day(dt1: Optional[datetime], dt2: Optional[datetime]) -> bool:
    u1 = ensure_utc(dt1)
    u2 = ensure_utc(dt2)
    if u1 is None or u2 is None:
        return False
    return u1.astimezone(ROME_TZ).date() == u2.astimezone(ROME_TZ).date()


def _collect_unique_films(
    buckets: Dict[str, str],
    lists_map: Dict[str, str],
) -> Tuple[Dict[FilmLookupKey, Tuple[str, str]], List[Tuple[str, Optional[str], List[Tuple[str, str]]]]]:
    """Collect all unique (Name, Year) pairs across all uploaded Letterboxd CSVs."""
    unique_films: Dict[FilmLookupKey, Tuple[str, str]] = {}

    for bucket_name in ("watchlist", "watched", "diary", "ratings", "reviews", "likes_films"):
        text = buckets.get(bucket_name)
        if not text:
            continue
        for row in csv.DictReader(io.StringIO(text)):
            name = (row.get("Name") or "").strip()
            year = (row.get("Year") or "").strip()
            if name:
                key = make_film_key(name, year)
                unique_films.setdefault(key, (name, year))

    parsed_lists: List[Tuple[str, Optional[str], List[Tuple[str, str]]]] = []
    for filename, text in lists_map.items():
        l_name, l_desc, items = parse_letterboxd_list_csv(text, filename)
        parsed_lists.append((l_name, l_desc, items))
        for m_name, m_year in items:
            key = make_film_key(m_name, m_year)
            unique_films.setdefault(key, (m_name, m_year))

    return unique_films, parsed_lists


def _ensure_movie_tracking(
    db: Session,
    user: User,
    tmdb_id: int,
    desired_status: str,
    added_at: Optional[datetime],
    existing_trackings: Dict[int, UserMovieTracking],
    counted_movies: Set[int],
    result: Dict[str, Any],
) -> UserMovieTracking:
    """Create or upgrade UserMovieTracking (never downgrades 'watched' to 'to_watch')."""
    tracking = existing_trackings.get(tmdb_id)
    now = datetime.now(timezone.utc)
    eff_added = added_at or now

    if tracking:
        if desired_status == "watched" and tracking.status != "watched":
            tracking.status = "watched"
            tracking.updated_at = now
    else:
        tracking = UserMovieTracking(
            user_id=user.id,
            movie_tmdb_id=tmdb_id,
            status=desired_status,
            added_at=eff_added,
        )
        db.add(tracking)
        db.flush()
        existing_trackings[tmdb_id] = tracking

    if tmdb_id not in counted_movies:
        counted_movies.add(tmdb_id)
        result["movies_imported"] += 1

    return tracking


def _build_diary_and_review_entries(
    buckets: Dict[str, str],
    resolved_map: Dict[FilmLookupKey, int],
) -> List[Dict[str, Any]]:
    """
    Merge diary.csv and reviews.csv entries into unified viewing sessions.
    Avoids duplicates when the same viewing appears in both files.
    """
    entries_by_key: Dict[Tuple[int, str], Dict[str, Any]] = {}
    ordered_entries: List[Dict[str, Any]] = []

    def _ingest_row(row: Dict[str, str], has_review_col: bool) -> None:
        name = (row.get("Name") or "").strip()
        year = (row.get("Year") or "").strip()
        tmdb_id = resolved_map.get(make_film_key(name, year))
        if not tmdb_id:
            return

        watched_raw = (row.get("Watched Date") or "").strip()
        logged_raw = (row.get("Date") or "").strip()
        eff_date_str = watched_raw or logged_raw
        watched_dt = _parse_date_utc(eff_date_str) or datetime.now(timezone.utc)
        added_dt = _parse_date_utc(logged_raw) or watched_dt

        rating_str = (row.get("Rating") or "").strip()
        converted = bingers_to_vita_rating(rating_str) if rating_str else None
        vita_rating = converted[1] if converted else None

        review_text = (row.get("Review") or "").strip() if has_review_col else ""
        day_key = (tmdb_id, watched_dt.astimezone(ROME_TZ).strftime("%Y-%m-%d"))

        if day_key in entries_by_key:
            existing = entries_by_key[day_key]
            if vita_rating is not None and existing["rating"] is None:
                existing["rating"] = vita_rating
            if review_text and not existing["notes"]:
                existing["notes"] = review_text
            return

        entry = {
            "tmdb_id": tmdb_id,
            "watched_at": watched_dt,
            "added_at": added_dt,
            "rating": vita_rating,
            "notes": review_text if review_text else None,
        }
        entries_by_key[day_key] = entry
        ordered_entries.append(entry)

    if "diary" in buckets:
        for row in csv.DictReader(io.StringIO(buckets["diary"])):
            _ingest_row(row, has_review_col=False)

    if "reviews" in buckets:
        for row in csv.DictReader(io.StringIO(buckets["reviews"])):
            _ingest_row(row, has_review_col=True)

    return ordered_entries


def _persist_letterboxd_user_data_sync(
    db: Session,
    user: User,
    buckets: Dict[str, str],
    parsed_lists: list,
    resolved_map: Dict[FilmLookupKey, int],
    result: Dict[str, Any],
) -> Dict[str, Any]:
    existing_trackings: Dict[int, UserMovieTracking] = {
        t.movie_tmdb_id: t
        for t in db.execute(
            select(UserMovieTracking).where(UserMovieTracking.user_id == user.id)
        ).scalars().all()
    }
    existing_logs_by_movie: Dict[int, List[UserMovieLog]] = {}
    for l in db.execute(
        select(UserMovieLog)
        .where(UserMovieLog.user_id == user.id)
        .order_by(UserMovieLog.watched_at.desc())
    ).scalars().all():
        existing_logs_by_movie.setdefault(l.movie_tmdb_id, []).append(l)

    counted_movies: Set[int] = set()

    # 1. Watchlist (to_watch)
    if "watchlist" in buckets:
        for row in csv.DictReader(io.StringIO(buckets["watchlist"])):
            tmdb_id = resolved_map.get(make_film_key(row.get("Name"), row.get("Year")))
            if not tmdb_id:
                continue
            was_watched = (
                tmdb_id in existing_trackings and existing_trackings[tmdb_id].status == "watched"
            )
            _ensure_movie_tracking(
                db, user, tmdb_id, "to_watch", _parse_date_utc(row.get("Date")),
                existing_trackings, counted_movies, result,
            )
            if not was_watched:
                result["watchlist_imported"] += 1

    # 2. Diary + Reviews (precision Watched Date, multi-rewatch & full reviews)
    diary_entries = _build_diary_and_review_entries(buckets, resolved_map)
    movies_with_diary: Set[int] = set()

    for entry in diary_entries:
        tmdb_id: int = entry["tmdb_id"]
        watched_dt: datetime = entry["watched_at"]
        added_dt: datetime = entry["added_at"]
        vita_rating: Optional[float] = entry["rating"]
        notes: Optional[str] = entry["notes"]

        _ensure_movie_tracking(
            db, user, tmdb_id, "watched", added_dt,
            existing_trackings, counted_movies, result,
        )
        movies_with_diary.add(tmdb_id)

        movie_logs = existing_logs_by_movie.setdefault(tmdb_id, [])
        same_day_log = next(
            (l for l in movie_logs if _same_calendar_day(l.watched_at, watched_dt)),
            None,
        )

        if same_day_log:
            if vita_rating is not None and same_day_log.rating != vita_rating:
                same_day_log.rating = vita_rating
                result["ratings_imported"] += 1
            if notes and not same_day_log.notes:
                same_day_log.notes = notes
                result["reviews_imported"] += 1
            same_day_log.updated_at = datetime.now(timezone.utc)
        else:
            new_log = UserMovieLog(
                user_id=user.id,
                movie_tmdb_id=tmdb_id,
                rating=vita_rating,
                notes=notes,
                watched_at=watched_dt,
            )
            db.add(new_log)
            db.flush()
            movie_logs.append(new_log)
            result["watches_logged"] += 1
            if vita_rating is not None:
                result["ratings_imported"] += 1
            if notes:
                result["reviews_imported"] += 1

    # 3. Watched (films watched without a diary entry)
    if "watched" in buckets:
        for row in csv.DictReader(io.StringIO(buckets["watched"])):
            tmdb_id = resolved_map.get(make_film_key(row.get("Name"), row.get("Year")))
            if not tmdb_id:
                continue
            watched_dt = _parse_date_utc(row.get("Date")) or datetime.now(timezone.utc)
            _ensure_movie_tracking(
                db, user, tmdb_id, "watched", watched_dt,
                existing_trackings, counted_movies, result,
            )
            movie_logs = existing_logs_by_movie.setdefault(tmdb_id, [])
            if tmdb_id not in movies_with_diary and not movie_logs:
                new_log = UserMovieLog(
                    user_id=user.id,
                    movie_tmdb_id=tmdb_id,
                    watched_at=watched_dt,
                )
                db.add(new_log)
                db.flush()
                movie_logs.append(new_log)
                result["watches_logged"] += 1

    # 4. Ratings
    if "ratings" in buckets:
        for row in csv.DictReader(io.StringIO(buckets["ratings"])):
            tmdb_id = resolved_map.get(make_film_key(row.get("Name"), row.get("Year")))
            rating_str = (row.get("Rating") or "").strip()
            if not tmdb_id or not rating_str:
                continue
            converted = bingers_to_vita_rating(rating_str)
            if not converted:
                continue
            _, vita_rating = converted
            rated_dt = _parse_date_utc(row.get("Date")) or datetime.now(timezone.utc)

            _ensure_movie_tracking(
                db, user, tmdb_id, "watched", rated_dt,
                existing_trackings, counted_movies, result,
            )
            movie_logs = existing_logs_by_movie.setdefault(tmdb_id, [])

            if any(l.rating == vita_rating for l in movie_logs):
                continue

            unrated_log = next((l for l in movie_logs if l.rating is None), None)
            if unrated_log:
                unrated_log.rating = vita_rating
                unrated_log.updated_at = datetime.now(timezone.utc)
                result["ratings_imported"] += 1
            elif movie_logs:
                movie_logs[0].rating = vita_rating
                movie_logs[0].updated_at = datetime.now(timezone.utc)
                result["ratings_imported"] += 1
            else:
                new_log = UserMovieLog(
                    user_id=user.id,
                    movie_tmdb_id=tmdb_id,
                    rating=vita_rating,
                    watched_at=rated_dt,
                )
                db.add(new_log)
                db.flush()
                movie_logs.append(new_log)
                result["watches_logged"] += 1
                result["ratings_imported"] += 1

    # 5. Likes/films.csv -> Lista "Preferiti"
    if "likes_films" in buckets:
        fav_list = db.execute(
            select(MediaList).where(
                MediaList.user_id == user.id, MediaList.name == "Preferiti"
            )
        ).scalar_one_or_none()

        for row in csv.DictReader(io.StringIO(buckets["likes_films"])):
            tmdb_id = resolved_map.get(make_film_key(row.get("Name"), row.get("Year")))
            if not tmdb_id:
                continue
            if not fav_list:
                fav_list = MediaList(
                    user_id=user.id,
                    name="Preferiti",
                    description="I tuoi film preferiti",
                    visibility="private",
                )
                db.add(fav_list)
                db.flush()
                result["lists_created"] += 1

            exists = db.execute(
                select(MediaListItem.id).where(
                    MediaListItem.list_id == fav_list.id,
                    MediaListItem.movie_tmdb_id == tmdb_id,
                )
            ).scalar_one_or_none()
            if not exists:
                db.add(
                    MediaListItem(
                        list_id=fav_list.id,
                        movie_tmdb_id=tmdb_id,
                        media_type="movie",
                    )
                )
                result["likes_imported"] += 1

    # 6. Custom Lists (lists/*.csv)
    if parsed_lists:
        existing_lists = {
            lst.name.strip().lower(): lst
            for lst in db.execute(
                select(MediaList).where(MediaList.user_id == user.id)
            ).scalars().all()
        }
        for l_name, l_desc, items in parsed_lists:
            if not items:
                continue
            key = l_name.strip().lower()
            m_list = existing_lists.get(key)
            if not m_list:
                m_list = MediaList(
                    user_id=user.id,
                    name=l_name,
                    description=l_desc,
                    visibility="private",
                )
                db.add(m_list)
                db.flush()
                existing_lists[key] = m_list
                result["lists_created"] += 1

            for sort_idx, (m_name, m_year) in enumerate(items):
                tmdb_id = resolved_map.get(make_film_key(m_name, m_year))
                if not tmdb_id:
                    continue
                item_exists = db.execute(
                    select(MediaListItem.id).where(
                        MediaListItem.list_id == m_list.id,
                        MediaListItem.movie_tmdb_id == tmdb_id,
                    )
                ).scalar_one_or_none()
                if not item_exists:
                    db.add(
                        MediaListItem(
                            list_id=m_list.id,
                            movie_tmdb_id=tmdb_id,
                            media_type="movie",
                            sort_order=sort_idx,
                        )
                    )

    db.commit()
    return result


async def process_letterboxd_import(
    db: Optional[Session], user: User, files: List[UploadFile]
) -> Dict[str, Any]:
    """
    Main orchestrator for importing a Letterboxd ZIP export or CSV files into Vita Movies.
    """
    from fastapi import HTTPException
    from backend.core.concurrency import run_with_db_in_thread
    from backend.domains.trackers.movie_async_db_helpers import in_progress_letterboxd_import

    if not in_progress_letterboxd_import.try_claim(user.id):
        raise HTTPException(
            status_code=409,
            detail="Importazione Letterboxd già in corso per questo utente.",
        )

    try:
        buckets, lists_map = await extract_letterboxd_contents(files)

        result: Dict[str, Any] = {
            "success": True,
            "movies_imported": 0,
            "watchlist_imported": 0,
            "watches_logged": 0,
            "ratings_imported": 0,
            "reviews_imported": 0,
            "likes_imported": 0,
            "lists_created": 0,
            "unmatched_titles": [],
            "warnings": [],
            "errors": [],
        }

        if not buckets and not lists_map:
            result["success"] = False
            result["errors"].append(
                "Nessun file CSV Letterboxd valido rilevato (attesi watched.csv, watchlist.csv, diary.csv, ratings.csv, reviews.csv o archivio .zip)."
            )
            return result

        unique_films, parsed_lists = _collect_unique_films(buckets, lists_map)
        resolved_map, unmatched = await resolve_and_sync_letterboxd_movies(db, unique_films)
        result["unmatched_titles"] = unmatched

        if unmatched:
            result["warnings"].append(
                f"{len(unmatched)} titoli non sono stati abbinati automaticamente su TMDB."
            )

        return await run_with_db_in_thread(
            _persist_letterboxd_user_data_sync,
            user,
            buckets,
            parsed_lists,
            resolved_map,
            result,
            db=db,
        )
    finally:
        in_progress_letterboxd_import.release(user.id)
