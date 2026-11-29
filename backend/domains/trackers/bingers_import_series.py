"""
Bingers CSV import handlers for TV Series & Episodes.
"""

from datetime import datetime, timezone
from typing import Any, Dict, List, Optional, Tuple

from sqlalchemy import select
from sqlalchemy.orm import Session

from backend.domains.trackers.models import (
    TMDBSeries,
    TMDBEpisode,
    UserSeriesTracking,
    UserEpisodeLog,
    UserSeriesLog,
    MediaList,
    MediaListItem,
)
from backend.domains.trackers.bingers_utils import (
    ensure_tmdb_series,
    parse_iso_datetime,
    timestamps_match_within,
)
from backend.domains.users.models import User


async def import_series_library_row(
    db: Session,
    user: User,
    row: Dict[str, str],
    tmdb_id: int,
    series_cache: Dict[int, TMDBSeries],
    existing_trackings: Dict[int, UserSeriesTracking],
    fav_series_list_holder: List[Optional[MediaList]],
    result: Dict[str, Any],
) -> None:
    """Import a single TV show row from library.csv."""
    await ensure_tmdb_series(db, tmdb_id, row, series_cache)

    list_status = (row.get("list_status") or "").strip().lower()
    stopped_watching_at = (row.get("stopped_watching_at") or "").strip()
    for_later_at = (row.get("for_later_at") or "").strip()

    if stopped_watching_at or list_status in ("stopped_watching", "dropped"):
        status_val = "dropped"
    elif for_later_at or list_status in ("for_later", "to_watch"):
        status_val = "to_watch"
    elif list_status in ("completed", "watched"):
        status_val = "completed"
    elif list_status in ("on_hold", "paused"):
        status_val = "on_hold"
    else:
        status_val = "watching"

    added_at = parse_iso_datetime(row.get("added_at")) or datetime.now(timezone.utc)
    is_favorite = (row.get("favorite") or "").strip().lower() in ("yes", "true", "1")

    tracking = existing_trackings.get(tmdb_id)
    if tracking:
        tracking.status = status_val
        tracking.added_at = added_at
        tracking.updated_at = datetime.now(timezone.utc)
    else:
        tracking = UserSeriesTracking(
            user_id=user.id,
            series_tmdb_id=tmdb_id,
            status=status_val,
            added_at=added_at,
        )
        db.add(tracking)
        existing_trackings[tmdb_id] = tracking

    result["series_imported"] += 1

    if is_favorite:
        fav_list = fav_series_list_holder[0]
        if not fav_list:
            fav_list = MediaList(
                user_id=user.id,
                name="Preferite",
                description="Le tue serie preferite",
                visibility="private",
            )
            db.add(fav_list)
            db.flush()
            fav_series_list_holder[0] = fav_list

        fav_exists = db.execute(
            select(MediaListItem.id).where(
                MediaListItem.list_id == fav_list.id,
                MediaListItem.series_tmdb_id == tmdb_id,
            )
        ).scalar_one_or_none()
        if not fav_exists:
            db.add(
                MediaListItem(
                    list_id=fav_list.id,
                    series_tmdb_id=tmdb_id,
                    media_type="tv",
                )
            )


async def import_episode_watch_row(
    db: Session,
    user: User,
    row: Dict[str, str],
    tmdb_id: int,
    season_num: int,
    ep_num: int,
    series_cache: Dict[int, TMDBSeries],
    existing_series_trackings: Dict[int, UserSeriesTracking],
    result: Dict[str, Any],
    watches_map: Dict[Tuple[int, int, int], List[UserEpisodeLog]],
    watches_timestamps: Dict[Tuple[int, int, int], datetime],
) -> None:
    """Import a single TV episode watch entry from watches.csv."""
    await ensure_tmdb_series(db, tmdb_id, row, series_cache)
    key = (tmdb_id, season_num, ep_num)

    first_watched = parse_iso_datetime(row.get("first_watched_at"))
    last_watched = parse_iso_datetime(row.get("last_watched_at"))
    watched_at = last_watched or first_watched or datetime.now(timezone.utc)
    watches_timestamps[key] = watched_at

    # Ensure series is tracked in user's library (even if watches.csv is uploaded standalone)
    tracking = existing_series_trackings.get(tmdb_id)
    if not tracking:
        tracking = db.execute(
            select(UserSeriesTracking).where(
                UserSeriesTracking.user_id == user.id,
                UserSeriesTracking.series_tmdb_id == tmdb_id,
            )
        ).scalar_one_or_none()
        if not tracking:
            tracking = UserSeriesTracking(
                user_id=user.id,
                series_tmdb_id=tmdb_id,
                status="watching" if season_num > 0 else "to_watch",
                added_at=first_watched or watched_at,
            )
            db.add(tracking)
            db.flush()
            result["series_imported"] += 1
        existing_series_trackings[tmdb_id] = tracking
    elif tracking.status == "to_watch" and season_num > 0:
        tracking.status = "watching"
        tracking.updated_at = datetime.now(timezone.utc)

    ep = db.execute(
        select(TMDBEpisode).where(
            TMDBEpisode.series_tmdb_id == tmdb_id,
            TMDBEpisode.season_number == season_num,
            TMDBEpisode.episode_number == ep_num,
        )
    ).scalar_one_or_none()

    if not ep:
        ep = TMDBEpisode(
            series_tmdb_id=tmdb_id,
            season_number=season_num,
            episode_number=ep_num,
            title=f"Episodio {ep_num}",
        )
        db.add(ep)
        db.flush()

    plays_str = (row.get("plays") or "1").strip()
    plays = max(1, int(plays_str) if plays_str.isdigit() else 1)

    existing_logs = db.execute(
        select(UserEpisodeLog)
        .where(
            UserEpisodeLog.user_id == user.id,
            UserEpisodeLog.episode_id == ep.id,
        )
        .order_by(UserEpisodeLog.watched_at.desc())
    ).scalars().all()

    watches_map.setdefault(key, [])

    matching_last = next(
        (el for el in existing_logs if timestamps_match_within(el.watched_at, watched_at)),
        None,
    )
    has_first = bool(
        first_watched
        and any(timestamps_match_within(el.watched_at, first_watched) for el in existing_logs)
    )

    if matching_last:
        watches_map[key].append(matching_last)
        missing_count = max(0, plays - len(existing_logs))
        for _ in range(missing_count):
            new_log = UserEpisodeLog(
                user_id=user.id,
                episode_id=ep.id,
                watched_at=watched_at,
            )
            db.add(new_log)
            db.flush()
            watches_map[key].append(new_log)
            result["episodes_logged"] += 1
    else:
        count_to_create = max(1, plays - len(existing_logs)) if has_first else plays
        initial_ts = first_watched or watched_at
        for idx in range(count_to_create):
            use_first_ts = (not has_first) and count_to_create > 1 and idx == 0
            log_ts = initial_ts if use_first_ts else watched_at
            new_log = UserEpisodeLog(
                user_id=user.id,
                episode_id=ep.id,
                watched_at=log_ts,
            )
            db.add(new_log)
            db.flush()
            watches_map[key].append(new_log)
            result["episodes_logged"] += 1


async def import_episode_or_series_rating_row(
    db: Session,
    user: User,
    row: Dict[str, str],
    tmdb_id: int,
    raw_rating: float,
    vita_rating: float,
    series_cache: Dict[int, TMDBSeries],
    result: Dict[str, Any],
    watches_map: Dict[Tuple[int, int, int], List[UserEpisodeLog]],
    watches_timestamps: Dict[Tuple[int, int, int], datetime],
) -> None:
    """Import a rating for either a specific TV episode or a whole TV series."""
    season_str = (row.get("season_number") or "").strip()
    episode_str = (row.get("episode_number") or "").strip()

    if season_str.isdigit() and episode_str.isdigit():
        season_num = int(season_str)
        ep_num = int(episode_str)
        key = (tmdb_id, season_num, ep_num)

        ep = db.execute(
            select(TMDBEpisode).where(
                TMDBEpisode.series_tmdb_id == tmdb_id,
                TMDBEpisode.season_number == season_num,
                TMDBEpisode.episode_number == ep_num,
            )
        ).scalar_one_or_none()

        if not ep:
            await ensure_tmdb_series(db, tmdb_id, row, series_cache)
            ep = TMDBEpisode(
                series_tmdb_id=tmdb_id,
                season_number=season_num,
                episode_number=ep_num,
                title=f"Episodio {ep_num}",
            )
            db.add(ep)
            db.flush()

        target_log: Optional[UserEpisodeLog] = None

        if key in watches_map:
            for l in watches_map[key]:
                if l.rating is None or l.rating == raw_rating:
                    target_log = l
                    break

        if not target_log:
            existing_logs = db.execute(
                select(UserEpisodeLog)
                .where(UserEpisodeLog.user_id == user.id, UserEpisodeLog.episode_id == ep.id)
                .order_by(UserEpisodeLog.watched_at.desc())
            ).scalars().all()

            for l in existing_logs:
                if (l.rating is None and not l.notes) or l.rating == raw_rating:
                    target_log = l
                    break

            if not target_log:
                b_ts = watches_timestamps.get(key)
                for l in existing_logs:
                    if l.rating in (vita_rating, raw_rating):
                        if not b_ts or timestamps_match_within(l.watched_at, b_ts):
                            l.rating = vita_rating
                            target_log = l
                            break

                if not target_log:
                    target_log = UserEpisodeLog(
                        user_id=user.id,
                        episode_id=ep.id,
                        rating=vita_rating,
                        watched_at=watches_timestamps.get(key) or datetime.now(timezone.utc),
                    )
                    db.add(target_log)
                    db.flush()
                    result["ratings_imported"] += 1
                    return

        if target_log:
            target_log.rating = vita_rating
            result["ratings_imported"] += 1
        return

    # Whole TV series rating
    await ensure_tmdb_series(db, tmdb_id, row, series_cache)

    existing_series_logs = db.execute(
        select(UserSeriesLog)
        .where(UserSeriesLog.user_id == user.id, UserSeriesLog.series_tmdb_id == tmdb_id)
        .order_by(UserSeriesLog.created_at.desc())
    ).scalars().all()

    target_series_log: Optional[UserSeriesLog] = None
    for sl in existing_series_logs:
        if (sl.rating is None and not sl.notes) or sl.rating == raw_rating:
            target_series_log = sl
            break

    if not target_series_log:
        already_matched = any(sl.rating in (vita_rating, raw_rating) for sl in existing_series_logs)
        if not already_matched and len(existing_series_logs) > 0:
            new_sl = UserSeriesLog(
                user_id=user.id,
                series_tmdb_id=tmdb_id,
                rating=vita_rating,
                watched_at=datetime.now(timezone.utc),
            )
            db.add(new_sl)
            db.flush()
            result["ratings_imported"] += 1
            return
        elif existing_series_logs:
            target_series_log = existing_series_logs[0]
        else:
            new_sl = UserSeriesLog(
                user_id=user.id,
                series_tmdb_id=tmdb_id,
                rating=vita_rating,
                watched_at=datetime.now(timezone.utc),
            )
            db.add(new_sl)
            db.flush()
            result["ratings_imported"] += 1
            return

    if target_series_log:
        target_series_log.rating = vita_rating
        target_series_log.updated_at = datetime.now(timezone.utc)
        result["ratings_imported"] += 1
