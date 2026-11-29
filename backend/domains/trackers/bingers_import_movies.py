"""
Bingers CSV import handlers for Movies and Mixed Personal Lists (TV + Movies).
"""

import csv
import io
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional

from sqlalchemy import select
from sqlalchemy.orm import Session

from backend.domains.trackers.models import (
    TMDBSeries,
    TMDBMovie,
    UserMovieTracking,
    UserMovieLog,
    MediaList,
    MediaListItem,
)
from backend.domains.trackers.bingers_utils import (
    ensure_tmdb_movie,
    ensure_tmdb_series,
    parse_iso_datetime,
    timestamps_match_within,
)
from backend.domains.users.models import User


async def import_movie_library_row(
    db: Session,
    user: User,
    row: Dict[str, str],
    tmdb_id: int,
    movie_cache: Dict[int, TMDBMovie],
    existing_movie_trackings: Dict[int, UserMovieTracking],
    fav_movie_list_holder: List[Optional[MediaList]],
    result: Dict[str, Any],
) -> None:
    """
    Import a single Movie row from library.csv.
    Note: In Bingers, movies in the library carry list_status='following' (or 'for_later')
    even when watched; watches.csv subsequently promotes watched movies to 'watched'.
    """
    await ensure_tmdb_movie(db, tmdb_id, row, movie_cache)

    list_status = (row.get("list_status") or "").strip().lower()
    for_later_at = (row.get("for_later_at") or "").strip()

    existing = existing_movie_trackings.get(tmdb_id)
    if list_status in ("completed", "watched"):
        status_val = "watched"
    elif existing and existing.status == "watched" and not for_later_at:
        # Preserve existing 'watched' state on re-imports
        status_val = "watched"
    else:
        status_val = "to_watch"

    added_at = parse_iso_datetime(row.get("added_at")) or datetime.now(timezone.utc)
    is_favorite = (row.get("favorite") or "").strip().lower() in ("yes", "true", "1")

    if existing:
        existing.status = status_val
        existing.added_at = added_at
        existing.updated_at = datetime.now(timezone.utc)
    else:
        tracking = UserMovieTracking(
            user_id=user.id,
            movie_tmdb_id=tmdb_id,
            status=status_val,
            added_at=added_at,
        )
        db.add(tracking)
        existing_movie_trackings[tmdb_id] = tracking

    result["movies_imported"] += 1

    if is_favorite:
        fav_list = fav_movie_list_holder[0]
        if not fav_list:
            fav_list = MediaList(
                user_id=user.id,
                name="Preferiti",
                description="I tuoi film preferiti",
                visibility="private",
            )
            db.add(fav_list)
            db.flush()
            fav_movie_list_holder[0] = fav_list

        fav_exists = db.execute(
            select(MediaListItem.id).where(
                MediaListItem.list_id == fav_list.id,
                MediaListItem.movie_tmdb_id == tmdb_id,
            )
        ).scalar_one_or_none()
        if not fav_exists:
            db.add(
                MediaListItem(
                    list_id=fav_list.id,
                    movie_tmdb_id=tmdb_id,
                    media_type="movie",
                )
            )


async def import_movie_watch_row(
    db: Session,
    user: User,
    row: Dict[str, str],
    tmdb_id: int,
    movie_cache: Dict[int, TMDBMovie],
    existing_movie_trackings: Dict[int, UserMovieTracking],
    result: Dict[str, Any],
    movie_watches_map: Dict[int, List[UserMovieLog]],
    movie_watches_timestamps: Dict[int, datetime],
) -> None:
    """
    Import a single Movie watch entry from watches.csv.
    Automatically promotes UserMovieTracking to 'watched' and records viewing sessions/rewatches.
    """
    await ensure_tmdb_movie(db, tmdb_id, row, movie_cache)

    first_watched = parse_iso_datetime(row.get("first_watched_at"))
    last_watched = parse_iso_datetime(row.get("last_watched_at"))
    watched_at = last_watched or first_watched or datetime.now(timezone.utc)
    movie_watches_timestamps[tmdb_id] = watched_at

    # Ensure UserMovieTracking exists and is promoted to 'watched'
    tracking = existing_movie_trackings.get(tmdb_id)
    if not tracking:
        tracking = db.execute(
            select(UserMovieTracking).where(
                UserMovieTracking.user_id == user.id,
                UserMovieTracking.movie_tmdb_id == tmdb_id,
            )
        ).scalar_one_or_none()
        if tracking:
            existing_movie_trackings[tmdb_id] = tracking

    if tracking:
        if tracking.status != "watched":
            tracking.status = "watched"
            tracking.updated_at = datetime.now(timezone.utc)
    else:
        tracking = UserMovieTracking(
            user_id=user.id,
            movie_tmdb_id=tmdb_id,
            status="watched",
            added_at=first_watched or watched_at,
        )
        db.add(tracking)
        db.flush()
        existing_movie_trackings[tmdb_id] = tracking
        result["movies_imported"] += 1

    plays_str = (row.get("plays") or "1").strip()
    plays = max(1, int(plays_str) if plays_str.isdigit() else 1)

    existing_logs = db.execute(
        select(UserMovieLog)
        .where(
            UserMovieLog.user_id == user.id,
            UserMovieLog.movie_tmdb_id == tmdb_id,
        )
        .order_by(UserMovieLog.watched_at.desc())
    ).scalars().all()

    movie_watches_map.setdefault(tmdb_id, [])

    matching_last = next(
        (el for el in existing_logs if timestamps_match_within(el.watched_at, watched_at)),
        None,
    )
    has_first = bool(
        first_watched
        and any(timestamps_match_within(el.watched_at, first_watched) for el in existing_logs)
    )

    if matching_last:
        movie_watches_map[tmdb_id].append(matching_last)
        # If plays increased with identical timestamp, add only missing watches
        missing_count = max(0, plays - len(existing_logs))
        for _ in range(missing_count):
            new_log = UserMovieLog(
                user_id=user.id,
                movie_tmdb_id=tmdb_id,
                watched_at=watched_at,
            )
            db.add(new_log)
            db.flush()
            movie_watches_map[tmdb_id].append(new_log)
            result["movie_watches_logged"] += 1
    else:
        # If first watch is already recorded, only add the new rewatch(es) needed to reach `plays`
        count_to_create = max(1, plays - len(existing_logs)) if has_first else plays
        initial_ts = first_watched or watched_at
        for idx in range(count_to_create):
            use_first_ts = (not has_first) and count_to_create > 1 and idx == 0
            log_ts = initial_ts if use_first_ts else watched_at
            new_log = UserMovieLog(
                user_id=user.id,
                movie_tmdb_id=tmdb_id,
                watched_at=log_ts,
            )
            db.add(new_log)
            db.flush()
            movie_watches_map[tmdb_id].append(new_log)
            result["movie_watches_logged"] += 1


async def import_movie_rating_row(
    db: Session,
    user: User,
    row: Dict[str, str],
    tmdb_id: int,
    raw_rating: float,
    vita_rating: float,
    movie_cache: Dict[int, TMDBMovie],
    existing_movie_trackings: Dict[int, UserMovieTracking],
    result: Dict[str, Any],
    movie_watches_map: Dict[int, List[UserMovieLog]],
    movie_watches_timestamps: Dict[int, datetime],
) -> None:
    """Import a Movie rating from ratings.csv (calibrated from 1-5 to 1-10)."""
    await ensure_tmdb_movie(db, tmdb_id, row, movie_cache)

    tracking = existing_movie_trackings.get(tmdb_id)
    if not tracking:
        tracking = db.execute(
            select(UserMovieTracking).where(
                UserMovieTracking.user_id == user.id,
                UserMovieTracking.movie_tmdb_id == tmdb_id,
            )
        ).scalar_one_or_none()
        if not tracking:
            tracking = UserMovieTracking(
                user_id=user.id,
                movie_tmdb_id=tmdb_id,
                status="watched",
                added_at=movie_watches_timestamps.get(tmdb_id) or datetime.now(timezone.utc),
            )
            db.add(tracking)
            db.flush()
            result["movies_imported"] += 1
        existing_movie_trackings[tmdb_id] = tracking

    # A rated movie is definitely watched even if watches.csv was missing or omitted it
    if tracking.status != "watched":
        tracking.status = "watched"
        tracking.updated_at = datetime.now(timezone.utc)

    target_log: Optional[UserMovieLog] = None

    if tmdb_id in movie_watches_map:
        for l in movie_watches_map[tmdb_id]:
            if l.rating is None or l.rating == raw_rating:
                target_log = l
                break

    if not target_log:
        existing_logs = db.execute(
            select(UserMovieLog)
            .where(UserMovieLog.user_id == user.id, UserMovieLog.movie_tmdb_id == tmdb_id)
            .order_by(UserMovieLog.watched_at.desc())
        ).scalars().all()

        for l in existing_logs:
            if (l.rating is None and not l.notes) or l.rating == raw_rating:
                target_log = l
                break

        if not target_log:
            b_ts = movie_watches_timestamps.get(tmdb_id)
            for l in existing_logs:
                if l.rating in (vita_rating, raw_rating):
                    if not b_ts or timestamps_match_within(l.watched_at, b_ts):
                        l.rating = vita_rating
                        target_log = l
                        break

            if not target_log:
                new_log = UserMovieLog(
                    user_id=user.id,
                    movie_tmdb_id=tmdb_id,
                    rating=vita_rating,
                    watched_at=b_ts or datetime.now(timezone.utc),
                )
                db.add(new_log)
                db.flush()
                result["ratings_imported"] += 1
                return

    if target_log:
        target_log.rating = vita_rating
        target_log.updated_at = datetime.now(timezone.utc)
        result["ratings_imported"] += 1


async def import_mixed_lists_csv(
    db: Session,
    user: User,
    csv_text: str,
    series_cache: Dict[int, TMDBSeries],
    movie_cache: Dict[int, TMDBMovie],
    result: Dict[str, Any],
) -> None:
    """Import personal lists from lists.csv supporting both TV shows and Movies."""
    reader = csv.DictReader(io.StringIO(csv_text))

    existing_lists = {
        lst.name.strip().lower(): lst
        for lst in db.execute(select(MediaList).where(MediaList.user_id == user.id)).scalars().all()
    }

    lists_created_set = set()
    order_counters: Dict[int, int] = {}

    for row in reader:
        list_name = (row.get("list_name") or "").strip()
        if not list_name:
            continue

        list_desc = (row.get("list_description") or "").strip()
        tmdb_id_str = (row.get("tmdb_id") or "").strip()
        item_type = (row.get("type") or "").strip().lower()

        key = list_name.lower()
        media_list = existing_lists.get(key)
        if not media_list:
            media_list = MediaList(
                user_id=user.id,
                name=list_name,
                description=list_desc if list_desc else None,
                visibility="private",
            )
            db.add(media_list)
            db.flush()
            existing_lists[key] = media_list
            lists_created_set.add(key)
        elif list_desc and not media_list.description:
            media_list.description = list_desc

        if not tmdb_id_str.isdigit():
            continue

        tmdb_id = int(tmdb_id_str)
        next_sort = order_counters.get(media_list.id, 0)

        if item_type == "movie":
            await ensure_tmdb_movie(db, tmdb_id, row, movie_cache)
            item_exists = db.execute(
                select(MediaListItem.id).where(
                    MediaListItem.list_id == media_list.id,
                    MediaListItem.movie_tmdb_id == tmdb_id,
                )
            ).scalar_one_or_none()
            if not item_exists:
                db.add(
                    MediaListItem(
                        list_id=media_list.id,
                        movie_tmdb_id=tmdb_id,
                        media_type="movie",
                        sort_order=next_sort,
                    )
                )
                order_counters[media_list.id] = next_sort + 1
        else:
            await ensure_tmdb_series(db, tmdb_id, row, series_cache)
            item_exists = db.execute(
                select(MediaListItem.id).where(
                    MediaListItem.list_id == media_list.id,
                    MediaListItem.series_tmdb_id == tmdb_id,
                )
            ).scalar_one_or_none()
            if not item_exists:
                db.add(
                    MediaListItem(
                        list_id=media_list.id,
                        series_tmdb_id=tmdb_id,
                        media_type="tv",
                        sort_order=next_sort,
                    )
                )
                order_counters[media_list.id] = next_sort + 1

    result["lists_created"] += len(lists_created_set)
    db.flush()
