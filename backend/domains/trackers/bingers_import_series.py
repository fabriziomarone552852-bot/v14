"""
Bingers CSV import handlers for TV Series & Episodes.
Uses preloaded caches to avoid per-row N+1 DB queries and flushes on large imports.
"""

from datetime import date, datetime, timezone
from typing import Any, Dict, List, Optional, Set, Tuple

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
from backend.domains.trackers.bingers_status_recompute import (
    recompute_imported_series_statuses,
)
from backend.domains.trackers.bingers_utils import (
    ensure_tmdb_series,
    ensure_utc,
    parse_iso_datetime,
    timestamps_match_within,
)
from backend.domains.users.models import User


def _record_skipped_unmatched_episode(
    result: Dict[str, Any],
    tmdb_id: int,
    series_title: str,
    season_num: int,
    ep_num: int,
    source: str,
) -> None:
    result["skipped_unmatched_episodes_count"] = int(
        result.get("skipped_unmatched_episodes_count", 0)
    ) + 1
    skipped_list = result.setdefault("skipped_unmatched_episodes", [])
    skipped_list.append(
        {
            "tmdb_id": tmdb_id,
            "title": series_title,
            "season_number": season_num,
            "episode_number": ep_num,
            "source": source,
        }
    )


async def import_series_library_row(
    db: Session,
    user: User,
    row: Dict[str, str],
    tmdb_id: int,
    series_cache: Dict[int, TMDBSeries],
    existing_trackings: Dict[int, UserSeriesTracking],
    fav_series_list_holder: List[Optional[MediaList]],
    fav_series_ids: Set[int],
    result: Dict[str, Any],
) -> None:
    """Import a single TV show row from library.csv."""
    await ensure_tmdb_series(db, tmdb_id, row, series_cache)

    list_status = (row.get("list_status") or "").strip().lower()
    stopped_watching_at = (row.get("stopped_watching_at") or "").strip()
    for_later_at = (row.get("for_later_at") or "").strip()

    if stopped_watching_at or list_status in ("stopped_watching", "stopped", "dropped"):
        status_val = "dropped"
    elif for_later_at or list_status in ("for_later", "to_watch"):
        status_val = "to_watch"
    elif list_status in ("completed", "watched"):
        status_val = "watched"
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

        if tmdb_id not in fav_series_ids:
            db.add(
                MediaListItem(
                    list_id=fav_list.id,
                    series_tmdb_id=tmdb_id,
                    media_type="tv",
                )
            )
            fav_series_ids.add(tmdb_id)


async def import_episode_watch_row(
    db: Session,
    user: User,
    row: Dict[str, str],
    tmdb_id: int,
    season_num: int,
    ep_num: int,
    series_cache: Dict[int, TMDBSeries],
    existing_series_trackings: Dict[int, UserSeriesTracking],
    episodes_cache: Dict[Tuple[int, int, int], TMDBEpisode],
    existing_ep_logs: Dict[int, List[UserEpisodeLog]],
    result: Dict[str, Any],
    watches_map: Dict[Tuple[int, int, int], List[UserEpisodeLog]],
    watches_timestamps: Dict[Tuple[int, int, int], datetime],
    resolved_coord: Optional[Tuple[int, int]] = None,
) -> None:
    """Import a single TV episode watch entry from watches.csv without ever creating phantom episodes."""
    series_obj = await ensure_tmdb_series(db, tmdb_id, row, series_cache)
    raw_key = (tmdb_id, season_num, ep_num)

    first_watched = parse_iso_datetime(row.get("first_watched_at"))
    last_watched = parse_iso_datetime(row.get("last_watched_at"))
    watched_at = last_watched or first_watched or datetime.now(timezone.utc)
    oldest_incoming_ts = first_watched or watched_at
    if first_watched and last_watched:
        u_first = ensure_utc(first_watched)
        u_last = ensure_utc(last_watched)
        if u_first and u_last:
            oldest_incoming_ts = u_first if u_first <= u_last else u_last

    # Ensure series is tracked in user's library (even if watches.csv is uploaded standalone)
    tracking = existing_series_trackings.get(tmdb_id)
    if not tracking:
        tracking = UserSeriesTracking(
            user_id=user.id,
            series_tmdb_id=tmdb_id,
            status="watching" if season_num > 0 else "to_watch",
            added_at=oldest_incoming_ts,
        )
        db.add(tracking)
        existing_series_trackings[tmdb_id] = tracking
        result["series_imported"] += 1
    elif tracking.status == "to_watch" and season_num > 0:
        tracking.status = "watching"
        tracking.updated_at = datetime.now(timezone.utc)

    target_coord = resolved_coord if resolved_coord is not None else (season_num, ep_num)
    target_key = (tmdb_id, target_coord[0], target_coord[1])
    ep = episodes_cache.get(target_key)
    if ep is None:
        _record_skipped_unmatched_episode(
            result,
            tmdb_id=tmdb_id,
            series_title=series_obj.title or (row.get("title") or f"Serie {tmdb_id}"),
            season_num=season_num,
            ep_num=ep_num,
            source="watches",
        )
        return

    watches_timestamps[raw_key] = watched_at
    watches_timestamps[target_key] = watched_at

    plays_str = (row.get("plays") or "1").strip()
    plays = max(1, int(plays_str) if plays_str.isdigit() else 1)

    ep_logs = existing_ep_logs.setdefault(ep.id, [])
    watches_map.setdefault(raw_key, [])
    watches_map.setdefault(target_key, [])

    if ep_logs:
        # Episode already watched: never create a duplicate log unless `plays` indicates a real rewatch.
        # Keep the oldest watched_at on the earliest existing log.
        dated_existing = [el for el in ep_logs if el.watched_at is not None]
        if dated_existing:
            oldest_log = min(dated_existing, key=lambda el: ensure_utc(el.watched_at) or watched_at)
            ex_utc = ensure_utc(oldest_log.watched_at)
            inc_utc = ensure_utc(oldest_incoming_ts)
            if ex_utc and inc_utc and inc_utc < ex_utc:
                oldest_log.watched_at = inc_utc
        elif ep_logs[0].watched_at is None and oldest_incoming_ts is not None:
            ep_logs[0].watched_at = oldest_incoming_ts

        watches_map[raw_key].append(ep_logs[0])
        if target_key != raw_key:
            watches_map[target_key].append(ep_logs[0])

        missing_count = max(0, plays - len(ep_logs))
        for _ in range(missing_count):
            new_log = UserEpisodeLog(
                user_id=user.id,
                episode_id=ep.id,
                watched_at=watched_at,
            )
            db.add(new_log)
            ep_logs.append(new_log)
            watches_map[raw_key].append(new_log)
            if target_key != raw_key:
                watches_map[target_key].append(new_log)
            result["episodes_logged"] += 1
    else:
        for idx in range(plays):
            use_first_ts = plays > 1 and idx == 0
            log_ts = oldest_incoming_ts if use_first_ts else watched_at
            new_log = UserEpisodeLog(
                user_id=user.id,
                episode_id=ep.id,
                watched_at=log_ts,
            )
            db.add(new_log)
            ep_logs.append(new_log)
            watches_map[raw_key].append(new_log)
            if target_key != raw_key:
                watches_map[target_key].append(new_log)
            result["episodes_logged"] += 1


async def import_episode_or_series_rating_row(
    db: Session,
    user: User,
    row: Dict[str, str],
    tmdb_id: int,
    raw_rating: float,
    vita_rating: float,
    series_cache: Dict[int, TMDBSeries],
    episodes_cache: Dict[Tuple[int, int, int], TMDBEpisode],
    existing_ep_logs: Dict[int, List[UserEpisodeLog]],
    result: Dict[str, Any],
    watches_map: Dict[Tuple[int, int, int], List[UserEpisodeLog]],
    watches_timestamps: Dict[Tuple[int, int, int], datetime],
    resolved_coord: Optional[Tuple[int, int]] = None,
) -> None:
    """Import a rating for either a specific TV episode or a whole TV series (never creating phantom episodes)."""
    season_str = (row.get("season_number") or "").strip()
    episode_str = (row.get("episode_number") or "").strip()

    if season_str.isdigit() and episode_str.isdigit():
        season_num = int(season_str)
        ep_num = int(episode_str)
        target_coord = resolved_coord if resolved_coord is not None else (season_num, ep_num)
        key = (tmdb_id, target_coord[0], target_coord[1])

        ep = episodes_cache.get(key)
        if not ep:
            series_obj = await ensure_tmdb_series(db, tmdb_id, row, series_cache)
            _record_skipped_unmatched_episode(
                result,
                tmdb_id=tmdb_id,
                series_title=series_obj.title or (row.get("title") or f"Serie {tmdb_id}"),
                season_num=season_num,
                ep_num=ep_num,
                source="ratings",
            )
            return

        target_log: Optional[UserEpisodeLog] = None

        if key in watches_map:
            for l in watches_map[key]:
                if l.rating is None or l.rating == raw_rating:
                    target_log = l
                    break

        if not target_log:
            ep_logs = existing_ep_logs.get(ep.id)
            if ep_logs is None:
                ep_logs = list(
                    db.execute(
                        select(UserEpisodeLog)
                        .where(
                            UserEpisodeLog.user_id == user.id,
                            UserEpisodeLog.episode_id == ep.id,
                        )
                        .order_by(UserEpisodeLog.watched_at.desc())
                    ).scalars().all()
                )
                existing_ep_logs[ep.id] = ep_logs

            for l in ep_logs:
                if (l.rating is None and not l.notes) or l.rating == raw_rating:
                    target_log = l
                    break

            if not target_log:
                b_ts = watches_timestamps.get(key)
                for l in ep_logs:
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
                    ep_logs.append(target_log)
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
            result["ratings_imported"] += 1
            return

    if target_series_log:
        target_series_log.rating = vita_rating
        target_series_log.updated_at = datetime.now(timezone.utc)
        result["ratings_imported"] += 1


__all__ = [
    "import_series_library_row",
    "import_episode_watch_row",
    "import_episode_or_series_rating_row",
    "recompute_imported_series_statuses",
]


