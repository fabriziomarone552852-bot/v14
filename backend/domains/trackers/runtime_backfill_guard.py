"""
Coordinatore non bloccante per il backfill in background dei `runtime` episodi Serie TV (`v15.9.13.1`).

Garanzie architetturali:
1. Cooldown in memoria di 6 ore per utente: `GET /trackers/series/full-stats` non esegue la
   query `DISTINCT` di ricerca serie a ogni apertura e non pianifica sync ripetute.
2. Guardia anti-duplicato per serie (`_in_flight_series_ids`): la stessa `series_tmdb_id` non
   viene MAI sincronizzata due volte in parallelo, anche se richiesta da più utenti/chiamate.
3. Isolamento threadpool (`asyncio.to_thread`): tutte le letture e scritture SQLAlchemy sincrone
   (`find_series_ids_needing_runtime_backfill`, `upsert_tmdb_series`, `upsert_tmdb_episodes`)
   girano in worker thread con `SessionLocal()` dedicata al thread, lasciando sempre libero
   l'event loop dell'unico worker Uvicorn.
"""
from __future__ import annotations

import asyncio
import logging
import threading
import time
from typing import Callable, Iterable, List, Optional, Set

from backend.core.database import SessionLocal
from backend.domains.trackers import repository
from backend.domains.trackers.models import TMDBEpisode, TMDBSeries
from backend.domains.trackers.tmdb_resilience import format_tmdb_error

RUNTIME_BACKFILL_USER_COOLDOWN_SECONDS: float = 6 * 3600.0  # 6 ore
MAX_CONCURRENT_RUNTIME_BACKFILL_SERIES: int = 2

_guard_lock = threading.Lock()
_user_last_checked_monotonic: dict[int, float] = {}
_in_flight_series_ids: Set[int] = set()


def reset_runtime_backfill_guard_state() -> None:
    """Azzera cooldown utenti e set in-flight (usato nei test unitari)."""
    with _guard_lock:
        _user_last_checked_monotonic.clear()
        _in_flight_series_ids.clear()


def get_in_flight_backfill_series_ids() -> Set[int]:
    """Restituisce una copia delle serie attualmente in sincronizzazione runtime."""
    with _guard_lock:
        return set(_in_flight_series_ids)


def try_claim_user_backfill_check(
    user_id: int,
    *,
    cooldown_seconds: float = RUNTIME_BACKFILL_USER_COOLDOWN_SECONDS,
    clock_fn: Callable[[], float] = time.monotonic,
) -> bool:
    """
    Verifica e prenota atomicamente il controllo backfill per `user_id`.
    Restituisce `True` al massimo una volta ogni `cooldown_seconds` per utente.
    """
    now_mono = clock_fn()
    with _guard_lock:
        last_checked = _user_last_checked_monotonic.get(user_id)
        if last_checked is not None and (now_mono - last_checked) < cooldown_seconds:
            return False
        _user_last_checked_monotonic[user_id] = now_mono
        return True


def try_acquire_series_backfill(tmdb_id: int) -> bool:
    """Acquisisce il lock logico in memoria per `tmdb_id`; `False` se già in corso."""
    with _guard_lock:
        if tmdb_id in _in_flight_series_ids:
            return False
        _in_flight_series_ids.add(tmdb_id)
        return True


def release_series_backfill(tmdb_id: int) -> None:
    """Rilascia il lock logico in memoria per `tmdb_id`."""
    with _guard_lock:
        _in_flight_series_ids.discard(tmdb_id)


def _find_missing_series_ids_sync(user_id: int, limit: int) -> List[int]:
    from backend.domains.trackers import service

    db = SessionLocal()
    try:
        return service.find_series_ids_needing_runtime_backfill(db, user_id, limit=limit)
    finally:
        db.close()


def _persist_series_and_episodes_sync(
    series_obj: TMDBSeries,
    episodes_to_upsert: List[TMDBEpisode],
) -> None:
    db = SessionLocal()
    try:
        repository.upsert_tmdb_series(db, series_obj)
        if episodes_to_upsert:
            repository.upsert_tmdb_episodes(db, episodes_to_upsert)
    finally:
        db.close()


async def backfill_series_episode_runtimes_nonblocking(
    series_tmdb_ids: Iterable[int],
    *,
    persist_fn: Optional[Callable[[TMDBSeries, List[TMDBEpisode]], None]] = None,
) -> List[int]:
    """
    Sincronizza i runtime mancanti per le serie indicate senza mai bloccare l'event loop
    e saltando qualsiasi `tmdb_id` già in sincronizzazione in parallelo.
    Restituisce la lista ordinata di `tmdb_id` effettivamente processati con successo.
    """
    from backend.domains.trackers import service

    unique_ids: List[int] = []
    seen_local: Set[int] = set()
    for raw_id in series_tmdb_ids:
        tid = int(raw_id)
        if tid not in seen_local:
            seen_local.add(tid)
            unique_ids.append(tid)

    if not unique_ids:
        return []

    claimed_ids = [tid for tid in unique_ids if try_acquire_series_backfill(tid)]
    if not claimed_ids:
        return []

    effective_persist = persist_fn or _persist_series_and_episodes_sync
    sem = asyncio.Semaphore(MAX_CONCURRENT_RUNTIME_BACKFILL_SERIES)
    completed: List[int] = []

    async def _sync_one(tmdb_id: int) -> None:
        try:
            async with sem:
                tmdb_data = await service.fetch_tmdb_series_details(tmdb_id)
                series_obj, fallback_rt, seasons = service.build_tmdb_series_from_details(
                    tmdb_data
                )
                episodes_to_upsert: List[TMDBEpisode] = []
                if seasons:
                    episodes_to_upsert = await service.fetch_tmdb_seasons_episodes_payload(
                        tmdb_id,
                        seasons,
                        fallback_episode_runtime=fallback_rt,
                    )
                await asyncio.to_thread(effective_persist, series_obj, episodes_to_upsert)
                completed.append(tmdb_id)
        except Exception as exc:
            logging.warning(
                "Backfill runtime fallito per serie %s: %s",
                tmdb_id,
                format_tmdb_error(exc),
            )
        finally:
            release_series_backfill(tmdb_id)

    await asyncio.gather(*(_sync_one(tid) for tid in claimed_ids))
    return completed


async def run_user_runtime_backfill_if_needed(
    user_id: int,
    *,
    limit: int = 15,
) -> List[int]:
    """
    Cerca in worker thread eventuali serie con runtime mancanti per `user_id`
    e ne avvia il backfill non bloccante.
    """
    try:
        missing_ids = await asyncio.to_thread(_find_missing_series_ids_sync, user_id, limit)
    except Exception as exc:
        logging.warning(
            "Controllo backfill runtime fallito per user %s: %s",
            user_id,
            format_tmdb_error(exc),
        )
        return []

    if not missing_ids:
        return []
    return await backfill_series_episode_runtimes_nonblocking(missing_ids)
