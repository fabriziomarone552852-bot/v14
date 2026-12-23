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
from collections import defaultdict
from datetime import date, datetime, timezone
from typing import Any, Dict, List, Optional, Set, Tuple

from fastapi import BackgroundTasks, UploadFile
from sqlalchemy import select
from sqlalchemy.orm import Session

from backend.domains.trackers.models import (
    TMDBEpisode,
    UserSeriesTracking,
    UserEpisodeLog,
    UserMovieTracking,
    UserMovieLog,
    MediaList,
    MediaListItem,
)
from backend.domains.trackers.bingers_utils import (
    bingers_to_vita_rating,
    extract_csv_contents_from_upload,
)
from backend.domains.trackers.bingers_episode_matcher import (
    fetch_tmdb_episode_group_details,
)
from backend.domains.trackers.bingers_phantom_tmdb_loader import (
    prepare_bingers_csv_episodes_and_remaps,
)
from backend.domains.trackers.bingers_prefetch import (
    background_sync_imported_series_episodes,
    prefetch_bingers_tmdb_catalog,
    resolve_missing_tmdb_ids_by_tvdb,
)
from backend.domains.trackers.bingers_import_series import (
    import_series_library_row,
    import_episode_watch_row,
    import_episode_or_series_rating_row,
    recompute_imported_series_statuses,
)
from backend.domains.trackers.bingers_import_movies import (
    import_movie_library_row,
    import_movie_watch_row,
    import_movie_rating_row,
    import_mixed_lists_rows,
)
from backend.domains.trackers.bingers_export import generate_bingers_export_archive
from backend.domains.users.models import User

__all__ = ["process_bingers_import", "generate_bingers_export_archive"]

_CHUNK_SIZE = 500


def _parse_csv_rows(csv_text: Optional[str]) -> List[Dict[str, str]]:
    if not csv_text:
        return []
    return list(csv.DictReader(io.StringIO(csv_text)))


def _chunked(items: List[int], size: int = _CHUNK_SIZE) -> List[List[int]]:
    return [items[i : i + size] for i in range(0, len(items), size)]


def _collect_tmdb_refs(
    row_lists: List[List[Dict[str, str]]],
) -> Tuple[Dict[int, Dict[str, str]], Dict[int, Dict[str, str]]]:
    """Collect unique TMDB Movie and TV Series IDs with a representative CSV row for fallback."""
    movie_rows: Dict[int, Dict[str, str]] = {}
    series_rows: Dict[int, Dict[str, str]] = {}

    for rows in row_lists:
        for row in rows:
            tmdb_id_str = (row.get("tmdb_id") or "").strip()
            if not tmdb_id_str.isdigit():
                continue
            tmdb_id = int(tmdb_id_str)
            row_type = (row.get("type") or "").strip().lower()
            if row_type == "movie":
                movie_rows.setdefault(tmdb_id, row)
            else:
                series_rows.setdefault(tmdb_id, row)

    return movie_rows, series_rows


async def process_bingers_import(
    db: Session,
    user: User,
    files: List[UploadFile],
    background_tasks: Optional[BackgroundTasks] = None,
) -> Dict[str, Any]:
    """
    Main orchestration logic for importing Bingers data (TV Series & Movies).
    Parses library.csv, watches.csv, ratings.csv, and lists.csv using concurrent
    TMDB prefetching and batch DB caches to avoid timeouts on large libraries.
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
        "skipped_unmatched_movies_count": 0,
        "skipped_unmatched_movies": [],
        "skipped_unmatched_episodes_count": 0,
        "skipped_unmatched_episodes": [],
        "warnings": [],
        "errors": [],
    }

    if not csv_contents:
        result["success"] = False
        result["errors"].append(
            "Nessun file CSV valido (o archivio ZIP) rilevato nell'upload."
        )
        return result

    library_rows = _parse_csv_rows(csv_contents.get("library"))
    watches_rows = _parse_csv_rows(csv_contents.get("watches"))
    ratings_rows = _parse_csv_rows(csv_contents.get("ratings"))
    lists_rows = _parse_csv_rows(csv_contents.get("lists"))
    all_row_lists = [library_rows, watches_rows, ratings_rows, lists_rows]

    # 0. Risoluzione righe senza tmdb_id tramite tvdb_id + Prefetch parallelo TMDB
    await resolve_missing_tmdb_ids_by_tvdb(all_row_lists)
    movie_rows_by_id, series_rows_by_id = _collect_tmdb_refs(all_row_lists)
    series_cache, movie_cache, newly_created_series_ids, movie_id_remaps = (
        await prefetch_bingers_tmdb_catalog(db, movie_rows_by_id, series_rows_by_id)
    )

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
    if library_rows:
        fav_series_list = db.execute(
            select(MediaList).where(
                MediaList.user_id == user.id, MediaList.name == "Preferite"
            )
        ).scalar_one_or_none()
        fav_movie_list = db.execute(
            select(MediaList).where(
                MediaList.user_id == user.id, MediaList.name == "Preferiti"
            )
        ).scalar_one_or_none()

        fav_series_holder: List[Optional[MediaList]] = [fav_series_list]
        fav_movie_holder: List[Optional[MediaList]] = [fav_movie_list]

        fav_series_ids: Set[int] = set()
        if fav_series_list:
            fav_series_ids = {
                sid
                for sid in db.execute(
                    select(MediaListItem.series_tmdb_id).where(
                        MediaListItem.list_id == fav_series_list.id,
                        MediaListItem.series_tmdb_id.is_not(None),
                    )
                ).scalars().all()
                if sid is not None
            }

        fav_movie_ids: Set[int] = set()
        if fav_movie_list:
            fav_movie_ids = {
                mid
                for mid in db.execute(
                    select(MediaListItem.movie_tmdb_id).where(
                        MediaListItem.list_id == fav_movie_list.id,
                        MediaListItem.movie_tmdb_id.is_not(None),
                    )
                ).scalars().all()
                if mid is not None
            }

        for row in library_rows:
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
                    fav_movie_ids,
                    result,
                    movie_id_remaps=movie_id_remaps,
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
                    fav_series_ids,
                    result,
                )
        db.flush()

    # Pre-carica in batch episodi reali e mappa di risoluzione episodi (Tier 1 -> Tier 2 episode_groups -> Tier 3 biiezione S01)
    all_series_ids = list(series_rows_by_id.keys())
    episodes_cache, remap_by_series = await prepare_bingers_csv_episodes_and_remaps(
        db,
        all_series_ids,
        watches_rows,
        ratings_rows,
        group_fetcher=fetch_tmdb_episode_group_details,
    )

    existing_ep_logs: Dict[int, List[UserEpisodeLog]] = defaultdict(list)
    if all_series_ids:
        for chunk in _chunked(all_series_ids):
            for log in db.execute(
                select(UserEpisodeLog)
                .join(TMDBEpisode, TMDBEpisode.id == UserEpisodeLog.episode_id)
                .where(
                    UserEpisodeLog.user_id == user.id,
                    TMDBEpisode.series_tmdb_id.in_(chunk),
                )
                .order_by(UserEpisodeLog.watched_at.desc())
            ).scalars().all():
                existing_ep_logs[log.episode_id].append(log)

    existing_movie_logs: Dict[int, List[UserMovieLog]] = defaultdict(list)
    all_movie_ids = sorted(set(movie_rows_by_id.keys()) | set(movie_id_remaps.values()))
    for chunk in _chunked(all_movie_ids):
        for mlog in db.execute(
            select(UserMovieLog)
            .where(
                UserMovieLog.user_id == user.id,
                UserMovieLog.movie_tmdb_id.in_(chunk),
            )
            .order_by(UserMovieLog.watched_at.desc())
        ).scalars().all():
            existing_movie_logs[mlog.movie_tmdb_id].append(mlog)

    # 2. Ingestione watches.csv (Diario Puntate + Visioni Film)
    ep_watches_map: Dict[Tuple[int, int, int], List[UserEpisodeLog]] = {}
    ep_watches_timestamps: Dict[Tuple[int, int, int], datetime] = {}
    movie_watches_map: Dict[int, List[UserMovieLog]] = {}
    movie_watches_timestamps: Dict[int, datetime] = {}

    if watches_rows:
        for row in watches_rows:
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
                    existing_movie_logs,
                    result,
                    movie_watches_map,
                    movie_watches_timestamps,
                    movie_id_remaps=movie_id_remaps,
                )
            elif season_str.isdigit() and episode_str.isdigit():
                s_num, e_num = int(season_str), int(episode_str)
                resolved_c = remap_by_series.get(tmdb_id, {}).get((s_num, e_num))
                await import_episode_watch_row(
                    db,
                    user,
                    row,
                    tmdb_id,
                    s_num,
                    e_num,
                    series_cache,
                    existing_series_trackings,
                    episodes_cache,
                    existing_ep_logs,
                    result,
                    ep_watches_map,
                    ep_watches_timestamps,
                    resolved_coord=resolved_c,
                )
        db.flush()

    # 3. Ingestione ratings.csv (Voti Episodi, Serie TV & Film)
    if ratings_rows:
        for row in ratings_rows:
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
                    existing_movie_logs,
                    result,
                    movie_watches_map,
                    movie_watches_timestamps,
                    movie_id_remaps=movie_id_remaps,
                )
            else:
                sn_r = (row.get("season_number") or "").strip()
                en_r = (row.get("episode_number") or "").strip()
                resolved_rc = (
                    remap_by_series.get(tmdb_id, {}).get((int(sn_r), int(en_r)))
                    if sn_r.isdigit() and en_r.isdigit()
                    else None
                )
                await import_episode_or_series_rating_row(
                    db,
                    user,
                    row,
                    tmdb_id,
                    raw_rating,
                    vita_rating,
                    series_cache,
                    episodes_cache,
                    existing_ep_logs,
                    result,
                    ep_watches_map,
                    ep_watches_timestamps,
                    resolved_coord=resolved_rc,
                )
        db.flush()

    # 3b. Garantisci che ogni film marcato 'watched' da library.csv abbia almeno 1 log nel Diario
    watched_movie_ids = [
        m_id for m_id, tr in existing_movie_trackings.items() if tr.status == "watched"
    ]
    if watched_movie_ids:
        logged_movie_ids: Set[int] = {
            mid for mid, logs in existing_movie_logs.items() if logs
        }
        missing_check_ids = [mid for mid in watched_movie_ids if mid not in logged_movie_ids]
        for chunk in _chunked(missing_check_ids):
            logged_movie_ids.update(
                db.execute(
                    select(UserMovieLog.movie_tmdb_id).where(
                        UserMovieLog.user_id == user.id,
                        UserMovieLog.movie_tmdb_id.in_(chunk),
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
    if lists_rows:
        await import_mixed_lists_rows(
            db,
            user,
            lists_rows,
            series_cache,
            movie_cache,
            result,
            movie_id_remaps=movie_id_remaps,
        )

    # 4b. Ricalcola lo stato reale (to_watch / watching / watched) di tutte le serie importate
    # (Bingers esporta `list_status='watching'` anche per le serie già completate o da iniziare)
    extra_series_needing_sync = recompute_imported_series_statuses(
        series_ids=set(series_rows_by_id.keys()),
        newly_created_series_ids=set(newly_created_series_ids),
        series_cache=series_cache,
        existing_series_trackings=existing_series_trackings,
        episodes_cache=episodes_cache,
        existing_ep_logs=existing_ep_logs,
    )

    db.commit()

    # 5. Sincronizza in background i dettagli completi di stagioni/episodi e riallinea lo stato
    series_to_sync_bg = list(dict.fromkeys(newly_created_series_ids + extra_series_needing_sync))
    if series_to_sync_bg and background_tasks is not None:
        background_tasks.add_task(
            background_sync_imported_series_episodes,
            user.id,
            series_to_sync_bg,
        )

    return result
