"""
Helper sincroni thread-safe per isolare tutte le operazioni DB di Film, Saghe e Sync
fuori dall'event loop di Uvicorn (`v15.9.16`, `TECH-011`), con protezioni anti-doppio-tocco
(`KeyedAsyncLocks`, `InProgressSet`, `SAVEPOINT` `IntegrityError` e `FOR UPDATE`).
"""
from __future__ import annotations

from datetime import datetime, timedelta, timezone
from typing import Dict, List, Optional, Tuple

from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from backend.core.concurrency import InProgressSet, KeyedAsyncLocks
from backend.domains.trackers import movie_repository as repo
from backend.domains.trackers.models import TMDBMovie, UserMovieLog, UserMovieTracking
from backend.domains.trackers.movie_schemas import MovieCreate, MovieResponse
from backend.domains.users.models import User

movie_catalog_locks: KeyedAsyncLocks[int] = KeyedAsyncLocks()
movie_user_locks: KeyedAsyncLocks[Tuple[int, int]] = KeyedAsyncLocks()
in_progress_movie_provider_sync: InProgressSet[int] = InProgressSet()
in_progress_movie_credit_sync: InProgressSet[int] = InProgressSet()
in_progress_letterboxd_import: InProgressSet[int] = InProgressSet()


def movie_exists_in_catalog_sync(db: Session, tmdb_id: int) -> bool:
    return repo.get_tmdb_movie(db, tmdb_id) is not None


def upsert_tmdb_movie_from_raw_safe_sync(
    db: Session,
    tmdb_id: int,
    raw: dict,
) -> TMDBMovie:
    from backend.domains.trackers import movie_service

    movie = repo.get_tmdb_movie(db, tmdb_id)
    if movie is None:
        candidate = TMDBMovie(tmdb_id=tmdb_id, title=raw.get("title") or "Senza Titolo")
        movie_service.populate_tmdb_movie_from_raw(candidate, raw)
        try:
            with db.begin_nested():
                db.add(candidate)
                db.flush()
            db.commit()
            db.refresh(candidate)
            return candidate
        except IntegrityError:
            movie = repo.get_tmdb_movie(db, tmdb_id)
            if movie is None:
                raise

    movie_service.populate_tmdb_movie_from_raw(movie, raw)
    return repo.save_tmdb_movie(db, movie)


def save_single_movie_providers_sync(
    db: Session,
    tmdb_id: int,
    providers_list: List[dict],
) -> None:
    movie = repo.get_tmdb_movie(db, tmdb_id)
    if movie is not None:
        movie.watch_providers = providers_list
        movie.providers_synced_at = datetime.now(timezone.utc)
        repo.save_tmdb_movie(db, movie)


def try_get_movie_detail_if_present_sync(
    db: Session,
    current_user: User,
    tmdb_id: int,
) -> Optional[MovieResponse]:
    from backend.domains.trackers import movie_service

    movie = repo.get_tmdb_movie(db, tmdb_id)
    if movie is None:
        return None
    tracking = repo.get_user_movie_tracking(db, current_user.id, tmdb_id)
    logs = repo.get_user_movie_logs(db, current_user.id, tmdb_id)
    quotes = repo.get_movie_quotes(db, current_user.id, tmdb_id)
    return movie_service._build_movie_response_with_extras(db, tracking, movie, logs, quotes)


def upsert_movie_and_build_detail_sync(
    db: Session,
    current_user: User,
    tmdb_id: int,
    raw: dict,
) -> MovieResponse:
    from backend.domains.trackers import movie_service

    movie = upsert_tmdb_movie_from_raw_safe_sync(db, tmdb_id, raw)
    tracking = repo.get_user_movie_tracking(db, current_user.id, tmdb_id)
    logs = repo.get_user_movie_logs(db, current_user.id, tmdb_id)
    quotes = repo.get_movie_quotes(db, current_user.id, tmdb_id)
    return movie_service._build_movie_response_with_extras(db, tracking, movie, logs, quotes)


def persist_add_movie_sync(
    db: Session,
    current_user: User,
    payload: MovieCreate,
    raw_if_fetched: Optional[dict],
) -> MovieResponse:
    from backend.domains.trackers import movie_service

    movie = repo.get_tmdb_movie(db, payload.tmdb_id)
    if movie is None:
        if raw_if_fetched is None:
            raise RuntimeError(f"Metadati TMDB mancanti per film {payload.tmdb_id}")
        movie = upsert_tmdb_movie_from_raw_safe_sync(db, payload.tmdb_id, raw_if_fetched)

    obtained_val: Optional[datetime] = None
    has_obtained_field = "obtained_at" in payload.model_fields_set
    if has_obtained_field:
        obtained_val = payload.obtained_at
    elif payload.is_obtained is not None:
        obtained_val = datetime.now(timezone.utc) if payload.is_obtained else None

    tracking = repo.get_user_movie_tracking(db, current_user.id, payload.tmdb_id)
    if tracking is None:
        candidate_tracking = UserMovieTracking(
            user_id=current_user.id,
            movie_tmdb_id=payload.tmdb_id,
            status=payload.status,
            obtained_at=obtained_val,
            added_at=datetime.now(timezone.utc),
        )
        try:
            with db.begin_nested():
                db.add(candidate_tracking)
                db.flush()
            db.commit()
            db.refresh(candidate_tracking)
            tracking = candidate_tracking
        except IntegrityError:
            tracking = repo.get_user_movie_tracking(db, current_user.id, payload.tmdb_id)

    # Lock sulla riga tracking su PostgreSQL per serializzare anche richieste multi-connessione
    # ed evitare doppi UserMovieLog iniziali in caso di doppio tocco con status="watched".
    locked_tracking = db.execute(
        select(UserMovieTracking)
        .where(
            UserMovieTracking.user_id == current_user.id,
            UserMovieTracking.movie_tmdb_id == payload.tmdb_id,
        )
        .with_for_update()
    ).scalar_one()

    dirty_tracking = False
    if locked_tracking.status != payload.status:
        locked_tracking.status = payload.status
        dirty_tracking = True
    if has_obtained_field and locked_tracking.obtained_at != payload.obtained_at:
        locked_tracking.obtained_at = payload.obtained_at
        dirty_tracking = True
    elif not has_obtained_field and payload.is_obtained is not None:
        target_obt = datetime.now(timezone.utc) if payload.is_obtained else None
        if bool(locked_tracking.obtained_at) != bool(target_obt):
            locked_tracking.obtained_at = target_obt
            dirty_tracking = True
    if dirty_tracking:
        db.add(locked_tracking)
        db.flush()

    logs = repo.get_user_movie_logs(db, current_user.id, payload.tmdb_id)
    if payload.status == "watched" and not logs:
        initial_log = UserMovieLog(
            user_id=current_user.id,
            movie_tmdb_id=payload.tmdb_id,
            review_visibility=payload.review_visibility,
            watched_at=datetime.now(timezone.utc),
        )
        db.add(initial_log)
        db.flush()
        logs = [initial_log]

    db.commit()
    db.refresh(locked_tracking)
    quotes = repo.get_movie_quotes(db, current_user.id, payload.tmdb_id)
    return movie_service._build_movie_response_with_extras(db, locked_tracking, movie, logs, quotes)


def select_movie_ids_needing_provider_sync_sync(
    db: Session,
    user_id: int,
    now: datetime,
) -> Tuple[List[int], int]:
    trackings = repo.list_user_movie_trackings(db, user_id)
    stale_cutoff = now - timedelta(days=14)
    sorted_trackings = sorted(trackings, key=lambda t: 0 if t.status == "to_watch" else 1)

    to_sync_ids: List[int] = []
    seen_ids: set[int] = set()
    for t in sorted_trackings:
        m = t.tmdb_movie
        if not m or m.tmdb_id in seen_ids:
            continue
        seen_ids.add(m.tmdb_id)
        synced_at = m.providers_synced_at
        if synced_at is not None and synced_at.tzinfo is None:
            synced_at = synced_at.replace(tzinfo=timezone.utc)
        if m.watch_providers is None or synced_at is None or synced_at < stale_cutoff:
            to_sync_ids.append(m.tmdb_id)

    batch_ids = to_sync_ids[:50]
    remaining = max(0, len(to_sync_ids) - len(batch_ids))
    return batch_ids, remaining


def apply_synced_movie_providers_sync(
    db: Session,
    results: List[Tuple[int, Optional[List[dict]]]],
    now: datetime,
) -> Tuple[int, Dict[str, dict]]:
    valid = [(tid, plist) for tid, plist in results if plist is not None]
    if not valid:
        return 0, {}
    target_ids = [tid for tid, _ in valid]
    movies = {
        m.tmdb_id: m
        for m in db.execute(select(TMDBMovie).where(TMDBMovie.tmdb_id.in_(target_ids))).scalars().all()
    }
    synced_count = 0
    updated_items: Dict[str, dict] = {}
    now_iso = now.isoformat()
    for tid, plist in valid:
        target = movies.get(tid)
        if target is not None and plist is not None:
            target.watch_providers = plist
            target.providers_synced_at = now
            synced_count += 1
            updated_items[str(tid)] = {
                "watch_providers": plist,
                "providers_synced_at": now_iso,
            }
    if synced_count > 0:
        db.commit()
    return synced_count, updated_items


def backfill_extras_credits_and_load_collection_state_sync(
    db: Session,
    current_user_id: int,
    tmdb_id: int,
    credits_summary: List[dict],
    part_ids: List[int],
) -> Tuple[Dict[int, str], Dict[int, List[float]]]:
    existing_movie = repo.get_tmdb_movie(db, tmdb_id)
    if existing_movie is not None and existing_movie.credits_summary is None:
        existing_movie.credits_summary = credits_summary
        repo.save_tmdb_movie(db, existing_movie)

    user_trackings: Dict[int, str] = {}
    user_ratings_map: Dict[int, List[float]] = {}
    if part_ids:
        for mid_row, st_row in db.execute(
            select(UserMovieTracking.movie_tmdb_id, UserMovieTracking.status).where(
                UserMovieTracking.user_id == current_user_id,
                UserMovieTracking.movie_tmdb_id.in_(part_ids),
            )
        ).all():
            user_trackings[int(mid_row)] = str(st_row)
        for mid_row, r_row in db.execute(
            select(UserMovieLog.movie_tmdb_id, UserMovieLog.rating)
            .where(
                UserMovieLog.user_id == current_user_id,
                UserMovieLog.movie_tmdb_id.in_(part_ids),
                UserMovieLog.rating.is_not(None),
            )
            .order_by(UserMovieLog.watched_at.desc().nulls_last(), UserMovieLog.id.desc())
        ).all():
            if r_row is not None and float(r_row) > 0:
                user_ratings_map.setdefault(int(mid_row), []).append(float(r_row))
    return user_trackings, user_ratings_map
