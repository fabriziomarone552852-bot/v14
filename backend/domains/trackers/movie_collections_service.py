"""
Servizio batch O(1) con cache persistente 7 giorni (`config`) per il riepilogo delle saghe/collezioni TMDB (`v15.9.13.2`).

Sostituisce la raffica `N x GET /trackers/movies/{id}/extras` di `FranchiseTrackerList`
(24 chiamate concorrenti su `fap_distro`, 187 su `dana.darc`) con UNA sola richiesta leggera
`GET /trackers/movies/collections-summary` che:
1. Esegue tutte le letture/scritture SQLAlchemy su worker thread (`asyncio.to_thread`) senza mai
   bloccare l'event loop dell'unico worker Uvicorn.
2. Mantiene una cache condivisa tra utenti a doppio livello (RAM + chiave JSON
   `tmdb_cache:movie_collections_parts_v1` in tabella `config`, TTL 7 giorni, zero migrazioni).
3. Per eventuali collezioni non ancora in cache interroga direttamente `/collection/{id}` su TMDB
   (1 chiamata anziché 2) riusando un singolo `httpx.AsyncClient` con keep-alive TLS, concorrenza
   limitata (`Semaphore(6)`) e budget massimo complessivo così da non fallire mai con HTTP 500.
"""
from __future__ import annotations

import asyncio
import json
import logging
import threading
import time
from typing import Any, Awaitable, Callable, Dict, Iterable, List, Optional, Set, Tuple

import httpx
from sqlalchemy import select

from backend.core.database import SessionLocal
from backend.domains.config.models import Config
from backend.domains.trackers.models import TMDBMovie, UserMovieTracking
from backend.domains.trackers.movie_schemas import MovieCollectionSummaryItem
from backend.domains.trackers.tmdb_resilience import TMDB_TIMEOUT, format_tmdb_error

logger = logging.getLogger(__name__)

COLLECTIONS_CACHE_CFG_KEY = "tmdb_cache:movie_collections_parts_v1"
COLLECTIONS_CACHE_TTL_SECONDS: float = 7.0 * 24.0 * 3600.0  # 7 giorni
COLLECTIONS_FETCH_CONCURRENCY: int = 6
COLLECTIONS_FETCH_BUDGET_SECONDS: float = 5.0

_cache_lock = threading.Lock()
_ram_hydrated_from_db: bool = False
# { collection_id: (cached_at_epoch, {"part_ids": [...], "poster_path": ...}) }
_ram_collections_cache: Dict[int, Tuple[float, Dict[str, Any]]] = {}


def clear_movie_collections_ram_cache() -> None:
    """Azzera la cache in memoria (usato nei test per simulare il riavvio del container)."""
    global _ram_hydrated_from_db
    with _cache_lock:
        _ram_collections_cache.clear()
        _ram_hydrated_from_db = False


def _normalize_entry_payload(raw_entry: Any) -> Optional[Tuple[float, Dict[str, Any]]]:
    if not isinstance(raw_entry, dict):
        return None
    raw_parts = raw_entry.get("part_ids")
    if not isinstance(raw_parts, list):
        return None
    part_ids: List[int] = []
    seen: Set[int] = set()
    for pid in raw_parts:
        if isinstance(pid, int) and pid > 0 and pid not in seen:
            seen.add(pid)
            part_ids.append(pid)
    poster = raw_entry.get("poster_path")
    poster_str = poster if isinstance(poster, str) and poster.strip() else None
    ts = float(raw_entry.get("ts") or 0.0)
    return ts, {"part_ids": part_ids, "poster_path": poster_str}


def _load_user_collection_ids_and_hydrate_cache_sync(
    user_id: int,
    session_factory: Callable[[], Any] = SessionLocal,
) -> List[int]:
    """Legge i `collection_id` distinti dell'utente e idrata la cache RAM da `config` se fredda."""
    global _ram_hydrated_from_db
    db = session_factory()
    try:
        rows = db.execute(
            select(TMDBMovie.collection_id)
            .distinct()
            .select_from(UserMovieTracking)
            .join(TMDBMovie, TMDBMovie.tmdb_id == UserMovieTracking.movie_tmdb_id)
            .where(
                UserMovieTracking.user_id == user_id,
                TMDBMovie.collection_id.is_not(None),
            )
        ).scalars().all()
        collection_ids = sorted({int(cid) for cid in rows if cid is not None and int(cid) > 0})

        need_db_hydrate = False
        with _cache_lock:
            if not _ram_hydrated_from_db:
                need_db_hydrate = True

        if need_db_hydrate:
            raw_cfg = db.execute(
                select(Config.value).where(Config.key == COLLECTIONS_CACHE_CFG_KEY)
            ).scalar_one_or_none()
            parsed_entries: Dict[int, Tuple[float, Dict[str, Any]]] = {}
            if raw_cfg:
                try:
                    decoded = json.loads(raw_cfg)
                    entries_obj = decoded.get("entries") if isinstance(decoded, dict) else None
                    if isinstance(entries_obj, dict):
                        for k_str, raw_val in entries_obj.items():
                            cid = int(k_str)
                            norm = _normalize_entry_payload(raw_val)
                            if cid > 0 and norm is not None:
                                parsed_entries[cid] = norm
                except Exception as exc:
                    logger.warning(
                        "Lettura cache collezioni TMDB (%s) fallita: %s",
                        COLLECTIONS_CACHE_CFG_KEY,
                        format_tmdb_error(exc),
                    )
            with _cache_lock:
                for cid, entry_tuple in parsed_entries.items():
                    if cid not in _ram_collections_cache:
                        _ram_collections_cache[cid] = entry_tuple
                _ram_hydrated_from_db = True

        return collection_ids
    finally:
        db.close()


def _persist_collections_cache_to_db_sync(
    session_factory: Callable[[], Any] = SessionLocal,
) -> None:
    """Salva una copia compatta dell'intera mappa collezioni nella tabella `config`."""
    with _cache_lock:
        snapshot = {
            str(cid): {
                "ts": round(ts, 1),
                "part_ids": list(payload["part_ids"]),
                "poster_path": payload.get("poster_path"),
            }
            for cid, (ts, payload) in _ram_collections_cache.items()
        }

    db = session_factory()
    try:
        serialized = json.dumps({"entries": snapshot}, ensure_ascii=False, separators=(",", ":"))
        desc = "Cache automatica 7gg parti collezioni/saghe Film TMDB"
        existing = db.get(Config, COLLECTIONS_CACHE_CFG_KEY)
        if existing is None:
            db.add(Config(key=COLLECTIONS_CACHE_CFG_KEY, value=serialized, descrizione=desc))
        else:
            existing.value = serialized
            if not existing.descrizione:
                existing.descrizione = desc
        db.commit()
    except Exception as exc:
        db.rollback()
        logger.warning(
            "Salvataggio cache collezioni TMDB (%s) fallito: %s",
            COLLECTIONS_CACHE_CFG_KEY,
            format_tmdb_error(exc),
        )
    finally:
        db.close()


async def _default_fetch_collection_from_tmdb(
    client: httpx.AsyncClient,
    collection_id: int,
    headers: Dict[str, str],
    base_url: str,
) -> Optional[Dict[str, Any]]:
    resp = await client.get(
        f"{base_url}/collection/{collection_id}",
        headers=headers,
        params={"language": "it-IT"},
    )
    if resp.status_code == 200:
        data = resp.json()
        raw_parts = data.get("parts") or []
        part_ids: List[int] = []
        seen: Set[int] = set()
        for part in raw_parts:
            pid = part.get("id") if isinstance(part, dict) else None
            if isinstance(pid, int) and pid > 0 and pid not in seen:
                seen.add(pid)
                part_ids.append(pid)
        poster = data.get("poster_path")
        return {
            "part_ids": part_ids,
            "poster_path": poster if isinstance(poster, str) and poster.strip() else None,
        }
    if resp.status_code == 404:
        return {"part_ids": [], "poster_path": None}
    return None


async def resolve_collections_summary_for_ids(
    collection_ids: Iterable[int],
    *,
    ttl_seconds: float = COLLECTIONS_CACHE_TTL_SECONDS,
    budget_seconds: float = COLLECTIONS_FETCH_BUDGET_SECONDS,
    now_epoch: Optional[float] = None,
    session_factory: Callable[[], Any] = SessionLocal,
    single_fetcher: Optional[Callable[[int], Awaitable[Optional[Dict[str, Any]]]]] = None,
) -> Dict[str, MovieCollectionSummaryItem]:
    """Risolve `part_ids` e `poster_path` per gli ID collezione richiesti con cache 7gg e fallback anti-500."""
    unique_ids = sorted({int(c) for c in collection_ids if c is not None and int(c) > 0})
    if not unique_ids:
        return {}

    eff_now = time.time() if now_epoch is None else float(now_epoch)
    fresh_map: Dict[int, Dict[str, Any]] = {}
    stale_map: Dict[int, Dict[str, Any]] = {}
    missing_ids: List[int] = []

    with _cache_lock:
        for cid in unique_ids:
            cached = _ram_collections_cache.get(cid)
            if cached is not None:
                c_ts, c_payload = cached
                if (eff_now - c_ts) < ttl_seconds:
                    fresh_map[cid] = c_payload
                    continue
                stale_map[cid] = c_payload
            missing_ids.append(cid)

    newly_fetched: Dict[int, Dict[str, Any]] = {}
    if missing_ids:
        sem = asyncio.Semaphore(COLLECTIONS_FETCH_CONCURRENCY)

        if single_fetcher is not None:
            async def _fetch_task(cid: int) -> None:
                async with sem:
                    try:
                        res = await single_fetcher(cid)
                        if res is not None:
                            newly_fetched[cid] = res
                    except Exception as exc:
                        logger.warning(
                            "Fetch collezione TMDB %s fallito: %s",
                            cid,
                            format_tmdb_error(exc),
                        )

            tasks = [asyncio.create_task(_fetch_task(cid)) for cid in missing_ids]
            if tasks:
                _, pending = await asyncio.wait(tasks, timeout=budget_seconds)
                for p in pending:
                    p.cancel()
                if pending:
                    await asyncio.gather(*pending, return_exceptions=True)
        else:
            from backend.domains.trackers.movie_service import TMDB_BASE_URL, get_tmdb_headers

            try:
                headers = get_tmdb_headers()
            except Exception:
                headers = {}

            if headers:
                async with httpx.AsyncClient(timeout=TMDB_TIMEOUT) as client:
                    async def _fetch_http_task(cid: int) -> None:
                        async with sem:
                            try:
                                res = await _default_fetch_collection_from_tmdb(
                                    client, cid, headers, TMDB_BASE_URL
                                )
                                if res is not None:
                                    newly_fetched[cid] = res
                            except Exception as exc:
                                logger.warning(
                                    "Fetch collezione TMDB %s fallito: %s",
                                    cid,
                                    format_tmdb_error(exc),
                                )

                    tasks = [asyncio.create_task(_fetch_http_task(cid)) for cid in missing_ids]
                    if tasks:
                        _, pending = await asyncio.wait(tasks, timeout=budget_seconds)
                        for p in pending:
                            p.cancel()
                        if pending:
                            await asyncio.gather(*pending, return_exceptions=True)

    if newly_fetched:
        with _cache_lock:
            for cid, payload in newly_fetched.items():
                norm = _normalize_entry_payload({**payload, "ts": eff_now})
                if norm is not None:
                    _ram_collections_cache[cid] = norm
                    fresh_map[cid] = norm[1]
        await asyncio.to_thread(_persist_collections_cache_to_db_sync, session_factory)

    result: Dict[str, MovieCollectionSummaryItem] = {}
    for cid in unique_ids:
        chosen = fresh_map.get(cid) or stale_map.get(cid)
        if chosen is not None:
            result[str(cid)] = MovieCollectionSummaryItem(
                collection_id=cid,
                part_ids=list(chosen.get("part_ids") or []),
                poster_path=chosen.get("poster_path"),
            )
    return result


async def get_user_movie_collections_summary(
    user_id: int,
    *,
    session_factory: Callable[[], Any] = SessionLocal,
    single_fetcher: Optional[Callable[[int], Awaitable[Optional[Dict[str, Any]]]]] = None,
    budget_seconds: float = COLLECTIONS_FETCH_BUDGET_SECONDS,
    now_epoch: Optional[float] = None,
) -> Dict[str, MovieCollectionSummaryItem]:
    """Entry-point asincrono non bloccante per `GET /trackers/movies/collections-summary`."""
    collection_ids = await asyncio.to_thread(
        _load_user_collection_ids_and_hydrate_cache_sync,
        user_id,
        session_factory,
    )
    return await resolve_collections_summary_for_ids(
        collection_ids,
        budget_seconds=budget_seconds,
        now_epoch=now_epoch,
        session_factory=session_factory,
        single_fetcher=single_fetcher,
    )
