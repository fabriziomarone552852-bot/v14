"""
Bingers CSV import handlers for Movies and Mixed Personal Lists (TV + Movies).
Uses preloaded caches to avoid per-row N+1 DB queries and flushes on large imports.
Never creates placeholder `TMDBMovie` rows (`v15.9.13`): unmatched/404 movies are
recorded in `skipped_unmatched_movies`, and `import_movie_rating_row` updates
existing logs in place without generating fake rewatch logs.
"""

from datetime import datetime, timezone
from typing import Any, Dict, List, Mapping, Optional, Set, Tuple

from sqlalchemy import select
from sqlalchemy.orm import Session

from backend.domains.trackers.bingers_movie_resolver import record_skipped_bingers_movie
from backend.domains.trackers.bingers_utils import (
    ensure_tmdb_movie,
    ensure_tmdb_series,
    parse_iso_datetime,
    timestamps_match_within,
)
from backend.domains.trackers.models import (
    MediaList,
    MediaListItem,
    TMDBMovie,
    TMDBSeries,
    UserMovieLog,
    UserMovieTracking,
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
    fav_movie_ids: Set[int],
    result: Dict[str, Any],
    movie_id_remaps: Optional[Mapping[int, int]] = None,
) -> None:
    eff_id = movie_id_remaps.get(tmdb_id, tmdb_id) if movie_id_remaps else tmdb_id
    movie_obj = await ensure_tmdb_movie(db, eff_id, row, movie_cache)
    if movie_obj is None:
        record_skipped_bingers_movie(result, tmdb_id, row, "library.csv")
        return

    list_status = (row.get("list_status") or "").strip().lower()
    for_later_at = (row.get("for_later_at") or "").strip()

    existing = existing_movie_trackings.get(eff_id)
    if list_status in ("completed", "watched"):
        status_val = "watched"
    elif existing and existing.status == "watched" and not for_later_at:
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
            movie_tmdb_id=eff_id,
            status=status_val,
            added_at=added_at,
        )
        db.add(tracking)
        existing_movie_trackings[eff_id] = tracking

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

        if eff_id not in fav_movie_ids:
            db.add(
                MediaListItem(
                    list_id=fav_list.id,
                    movie_tmdb_id=eff_id,
                    media_type="movie",
                )
            )
            fav_movie_ids.add(eff_id)


async def import_movie_watch_row(
    db: Session,
    user: User,
    row: Dict[str, str],
    tmdb_id: int,
    movie_cache: Dict[int, TMDBMovie],
    existing_movie_trackings: Dict[int, UserMovieTracking],
    existing_movie_logs: Dict[int, List[UserMovieLog]],
    result: Dict[str, Any],
    movie_watches_map: Dict[int, List[UserMovieLog]],
    movie_watches_timestamps: Dict[int, datetime],
    movie_id_remaps: Optional[Mapping[int, int]] = None,
) -> None:
    eff_id = movie_id_remaps.get(tmdb_id, tmdb_id) if movie_id_remaps else tmdb_id
    movie_obj = await ensure_tmdb_movie(db, eff_id, row, movie_cache)
    if movie_obj is None:
        record_skipped_bingers_movie(result, tmdb_id, row, "watches.csv")
        return

    first_watched = parse_iso_datetime(row.get("first_watched_at"))
    last_watched = parse_iso_datetime(row.get("last_watched_at"))
    watched_at = last_watched or first_watched or datetime.now(timezone.utc)
    movie_watches_timestamps[eff_id] = watched_at

    tracking = existing_movie_trackings.get(eff_id)
    if tracking:
        if tracking.status != "watched":
            tracking.status = "watched"
            tracking.updated_at = datetime.now(timezone.utc)
    else:
        tracking = UserMovieTracking(
            user_id=user.id,
            movie_tmdb_id=eff_id,
            status="watched",
            added_at=first_watched or watched_at,
        )
        db.add(tracking)
        existing_movie_trackings[eff_id] = tracking
        result["movies_imported"] += 1

    plays_str = (row.get("plays") or "1").strip()
    plays = max(1, int(plays_str) if plays_str.isdigit() else 1)

    movie_logs = existing_movie_logs.setdefault(eff_id, [])
    movie_watches_map.setdefault(eff_id, [])

    matching_last = next(
        (el for el in movie_logs if timestamps_match_within(el.watched_at, watched_at)),
        None,
    )
    has_first = bool(
        first_watched
        and any(timestamps_match_within(el.watched_at, first_watched) for el in movie_logs)
    )

    if matching_last:
        movie_watches_map[eff_id].append(matching_last)
        missing_count = max(0, plays - len(movie_logs))
        for _ in range(missing_count):
            new_log = UserMovieLog(
                user_id=user.id,
                movie_tmdb_id=eff_id,
                watched_at=watched_at,
            )
            db.add(new_log)
            movie_logs.append(new_log)
            movie_watches_map[eff_id].append(new_log)
            result["movie_watches_logged"] += 1
    else:
        count_to_create = max(1, plays - len(movie_logs)) if has_first else plays
        initial_ts = first_watched or watched_at
        for idx in range(count_to_create):
            use_first_ts = (not has_first) and count_to_create > 1 and idx == 0
            log_ts = initial_ts if use_first_ts else watched_at
            new_log = UserMovieLog(
                user_id=user.id,
                movie_tmdb_id=eff_id,
                watched_at=log_ts,
            )
            db.add(new_log)
            movie_logs.append(new_log)
            movie_watches_map[eff_id].append(new_log)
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
    existing_movie_logs: Dict[int, List[UserMovieLog]],
    result: Dict[str, Any],
    movie_watches_map: Dict[int, List[UserMovieLog]],
    movie_watches_timestamps: Dict[int, datetime],
    movie_id_remaps: Optional[Mapping[int, int]] = None,
) -> None:
    """
    Import a Movie rating from ratings.csv (calibrated from 1-5 to 1-10).
    Updates the latest existing log in place rather than inserting fake rewatch logs.
    """
    eff_id = movie_id_remaps.get(tmdb_id, tmdb_id) if movie_id_remaps else tmdb_id
    movie_obj = await ensure_tmdb_movie(db, eff_id, row, movie_cache)
    if movie_obj is None:
        record_skipped_bingers_movie(result, tmdb_id, row, "ratings.csv")
        return

    tracking = existing_movie_trackings.get(eff_id)
    if not tracking:
        tracking = UserMovieTracking(
            user_id=user.id,
            movie_tmdb_id=eff_id,
            status="watched",
            added_at=movie_watches_timestamps.get(eff_id) or datetime.now(timezone.utc),
        )
        db.add(tracking)
        existing_movie_trackings[eff_id] = tracking
        result["movies_imported"] += 1

    if tracking.status != "watched":
        tracking.status = "watched"
        tracking.updated_at = datetime.now(timezone.utc)

    movie_logs = existing_movie_logs.setdefault(eff_id, [])
    target_log: Optional[UserMovieLog] = None

    if eff_id in movie_watches_map and movie_watches_map[eff_id]:
        for l in movie_watches_map[eff_id]:
            if l.rating is None or l.rating in (raw_rating, vita_rating):
                target_log = l
                break
        if target_log is None:
            target_log = movie_watches_map[eff_id][-1]

    if target_log is None and movie_logs:
        target_log = (
            next((l for l in movie_logs if l.rating in (vita_rating, raw_rating)), None)
            or next((l for l in movie_logs if l.rating is None), None)
            or movie_logs[0]
        )

    if target_log is not None:
        target_log.rating = vita_rating
        target_log.updated_at = datetime.now(timezone.utc)
        result["ratings_imported"] += 1
        return

    b_ts = movie_watches_timestamps.get(eff_id)
    new_log = UserMovieLog(
        user_id=user.id,
        movie_tmdb_id=eff_id,
        rating=vita_rating,
        watched_at=b_ts or datetime.now(timezone.utc),
    )
    db.add(new_log)
    movie_logs.append(new_log)
    result["ratings_imported"] += 1


async def import_mixed_lists_rows(
    db: Session,
    user: User,
    list_rows: List[Dict[str, str]],
    series_cache: Dict[int, TMDBSeries],
    movie_cache: Dict[int, TMDBMovie],
    result: Dict[str, Any],
    movie_id_remaps: Optional[Mapping[int, int]] = None,
) -> None:
    """Import personal lists from lists.csv rows supporting both TV shows and Movies."""
    if not list_rows:
        return

    existing_lists = {
        lst.name.strip().lower(): lst
        for lst in db.execute(select(MediaList).where(MediaList.user_id == user.id)).scalars().all()
    }

    existing_list_ids = [lst.id for lst in existing_lists.values()]
    existing_items: Set[Tuple[int, str, int]] = set()
    if existing_list_ids:
        for item in db.execute(
            select(MediaListItem).where(MediaListItem.list_id.in_(existing_list_ids))
        ).scalars().all():
            if item.movie_tmdb_id is not None:
                existing_items.add((item.list_id, "movie", item.movie_tmdb_id))
            if item.series_tmdb_id is not None:
                existing_items.add((item.list_id, "tv", item.series_tmdb_id))

    lists_created_set: Set[str] = set()
    order_counters: Dict[int, int] = {}

    for row in list_rows:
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
            eff_id = movie_id_remaps.get(tmdb_id, tmdb_id) if movie_id_remaps else tmdb_id
            movie_obj = await ensure_tmdb_movie(db, eff_id, row, movie_cache)
            if movie_obj is None:
                record_skipped_bingers_movie(result, tmdb_id, row, "lists.csv")
                continue
            item_key = (media_list.id, "movie", eff_id)
            if item_key not in existing_items:
                db.add(
                    MediaListItem(
                        list_id=media_list.id,
                        movie_tmdb_id=eff_id,
                        media_type="movie",
                        sort_order=next_sort,
                    )
                )
                existing_items.add(item_key)
                order_counters[media_list.id] = next_sort + 1
        else:
            await ensure_tmdb_series(db, tmdb_id, row, series_cache)
            item_key = (media_list.id, "tv", tmdb_id)
            if item_key not in existing_items:
                db.add(
                    MediaListItem(
                        list_id=media_list.id,
                        series_tmdb_id=tmdb_id,
                        media_type="tv",
                        sort_order=next_sort,
                    )
                )
                existing_items.add(item_key)
                order_counters[media_list.id] = next_sort + 1

    result["lists_created"] += len(lists_created_set)
    db.flush()
