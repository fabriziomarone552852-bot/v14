"""
Concurrent TMDB metadata prefetching and TVDB->TMDB resolution for Bingers imports.
Avoids sequential per-row HTTP calls and defers full season/episode sync to BackgroundTasks.
"""

import asyncio
import logging
from datetime import date, datetime, timedelta, timezone
from typing import Any, Dict, List, Optional, Set, Tuple

import httpx
from sqlalchemy import select
from sqlalchemy.orm import Session

from backend.domains.trackers.models import TMDBMovie, TMDBSeries
from backend.domains.trackers import movie_service, people_service, service

logger = logging.getLogger(__name__)

_TMDB_CONCURRENCY = 12
_CHUNK_SIZE = 500


def _clip(value: Optional[str], max_len: int) -> Optional[str]:
    if value is None:
        return None
    return value[:max_len]


def _chunked(items: List[int], size: int = _CHUNK_SIZE) -> List[List[int]]:
    return [items[i : i + size] for i in range(0, len(items), size)]


def _build_fallback_movie(tmdb_id: int, row: Dict[str, str]) -> TMDBMovie:
    title = (row.get("title") or row.get("original_title") or f"Film {tmdb_id}").strip()
    year_str = (row.get("year") or "").strip()
    fallback_release = (
        date(int(year_str), 1, 1)
        if year_str.isdigit() and 1880 <= int(year_str) <= 2100
        else None
    )
    return TMDBMovie(
        tmdb_id=tmdb_id,
        title=_clip(title, 255) or f"Film {tmdb_id}",
        original_title=_clip(row.get("original_title"), 255),
        release_date=fallback_release,
        last_sync_at=datetime.now(timezone.utc),
    )


def _build_fallback_series(
    tmdb_id: int, row: Dict[str, str], stale_sync_at: datetime
) -> TMDBSeries:
    title = (row.get("title") or row.get("original_title") or f"Serie {tmdb_id}").strip()
    return TMDBSeries(
        tmdb_id=tmdb_id,
        title=_clip(title, 255) or f"Serie {tmdb_id}",
        original_title=_clip(row.get("original_title"), 255),
        last_sync_at=stale_sync_at,
    )


def _build_series_from_raw(
    tmdb_id: int, raw: Dict[str, Any], now_utc: datetime, stale_sync_at: datetime
) -> TMDBSeries:
    genres_str = ", ".join(g["name"] for g in raw.get("genres", []) if g.get("name"))
    networks_str = ", ".join(n["name"] for n in raw.get("networks", []) if n.get("name"))
    creators_str = ", ".join(c["name"] for c in raw.get("created_by", []) if c.get("name"))
    it_wp = raw.get("watch/providers", {}).get("results", {}).get("IT", {})
    watch_providers_list = movie_service._extract_italy_watch_providers_from_it_dict(it_wp)
    credits_summary = people_service.extract_series_credits_summary(raw) or None

    return TMDBSeries(
        tmdb_id=tmdb_id,
        title=_clip(raw.get("name") or raw.get("original_name") or f"Serie {tmdb_id}", 255)
        or f"Serie {tmdb_id}",
        original_title=_clip(raw.get("original_name"), 255),
        overview=raw.get("overview"),
        poster_path=_clip(raw.get("poster_path"), 255),
        backdrop_path=_clip(raw.get("backdrop_path"), 255),
        tmdb_status=_clip(raw.get("status"), 50),
        genres=_clip(genres_str, 255) if genres_str else None,
        networks=_clip(networks_str, 255) if networks_str else None,
        creators=_clip(creators_str, 255) if creators_str else None,
        credits_summary=credits_summary,
        total_seasons=raw.get("number_of_seasons"),
        total_episodes=raw.get("number_of_episodes"),
        first_air_date=service.safe_date(raw.get("first_air_date")),
        last_air_date=service.safe_date(raw.get("last_air_date")),
        vote_average=raw.get("vote_average"),
        watch_providers=watch_providers_list,
        providers_synced_at=now_utc,
        # Mark older than 24h until background episode sync completes
        last_sync_at=stale_sync_at,
    )


async def resolve_missing_tmdb_ids_by_tvdb(
    all_row_lists: List[List[Dict[str, str]]],
) -> None:
    """
    For rows missing `tmdb_id` but carrying a numeric `tvdb_id`, query TMDB `/find/{tvdb_id}`
    concurrently and inject the resolved `tmdb_id` back into the rows in-place.
    """
    tvdb_ids: Set[str] = set()
    for rows in all_row_lists:
        for row in rows:
            tmdb_id_str = (row.get("tmdb_id") or "").strip()
            tvdb_id_str = (row.get("tvdb_id") or "").strip()
            if not tmdb_id_str.isdigit() and tvdb_id_str.isdigit():
                tvdb_ids.add(tvdb_id_str)

    if not tvdb_ids:
        return

    try:
        headers = service.get_tmdb_headers()
    except Exception:
        return

    sem = asyncio.Semaphore(_TMDB_CONCURRENCY)

    async def _find_one(
        client: httpx.AsyncClient, tvdb_id: str
    ) -> Tuple[str, Optional[int]]:
        url = f"{service.TMDB_BASE_URL}/find/{tvdb_id}"
        params = {"external_source": "tvdb_id", "language": "it-IT"}
        async with sem:
            try:
                resp = await client.get(url, headers=headers, params=params)
                if resp.status_code == 200:
                    data = resp.json()
                    tv_results = data.get("tv_results") or []
                    if tv_results and isinstance(tv_results[0].get("id"), int):
                        return tvdb_id, tv_results[0]["id"]
                    movie_results = data.get("movie_results") or []
                    if movie_results and isinstance(movie_results[0].get("id"), int):
                        return tvdb_id, movie_results[0]["id"]
            except Exception as exc:
                logger.warning(f"Errore lookup TMDB da tvdb_id {tvdb_id}: {exc}")
        return tvdb_id, None

    async with httpx.AsyncClient(timeout=15.0) as client:
        resolved_pairs = await asyncio.gather(
            *[_find_one(client, tid) for tid in tvdb_ids]
        )

    tvdb_to_tmdb = {
        tvdb_id: str(tmdb_id)
        for tvdb_id, tmdb_id in resolved_pairs
        if tmdb_id is not None
    }
    if not tvdb_to_tmdb:
        return

    for rows in all_row_lists:
        for row in rows:
            tmdb_id_str = (row.get("tmdb_id") or "").strip()
            tvdb_id_str = (row.get("tvdb_id") or "").strip()
            if not tmdb_id_str.isdigit() and tvdb_id_str in tvdb_to_tmdb:
                row["tmdb_id"] = tvdb_to_tmdb[tvdb_id_str]


async def prefetch_bingers_tmdb_catalog(
    db: Session,
    movie_rows_by_id: Dict[int, Dict[str, str]],
    series_rows_by_id: Dict[int, Dict[str, str]],
) -> Tuple[Dict[int, TMDBSeries], Dict[int, TMDBMovie], List[int]]:
    """
    Preload existing TMDBSeries and TMDBMovie records in batch, then fetch missing metadata
    concurrently from TMDB (movies + series metadata only).
    Returns (series_cache, movie_cache, newly_created_series_ids).
    """
    movie_cache: Dict[int, TMDBMovie] = {}
    series_cache: Dict[int, TMDBSeries] = {}

    # 1. Batch-load already cached catalog entries from DB
    for chunk in _chunked(list(movie_rows_by_id.keys())):
        for m in db.execute(
            select(TMDBMovie).where(TMDBMovie.tmdb_id.in_(chunk))
        ).scalars().all():
            movie_cache[m.tmdb_id] = m

    for chunk in _chunked(list(series_rows_by_id.keys())):
        for s in db.execute(
            select(TMDBSeries).where(TMDBSeries.tmdb_id.in_(chunk))
        ).scalars().all():
            series_cache[s.tmdb_id] = s

    missing_movie_ids = [mid for mid in movie_rows_by_id if mid not in movie_cache]
    missing_series_ids = [sid for sid in series_rows_by_id if sid not in series_cache]

    if not missing_movie_ids and not missing_series_ids:
        return series_cache, movie_cache, []

    headers: Optional[Dict[str, str]] = None
    try:
        headers = service.get_tmdb_headers()
    except Exception as exc:
        logger.warning(f"Header TMDB non disponibili durante prefetch Bingers: {exc}")

    now_utc = datetime.now(timezone.utc)
    stale_sync_at = now_utc - timedelta(days=2)

    raw_movies: Dict[int, Optional[Dict[str, Any]]] = {}
    raw_series: Dict[int, Optional[Dict[str, Any]]] = {}

    if headers:
        sem = asyncio.Semaphore(_TMDB_CONCURRENCY)

        async def _fetch_movie(
            client: httpx.AsyncClient, tmdb_id: int
        ) -> Tuple[int, Optional[Dict[str, Any]]]:
            url = f"{movie_service.TMDB_BASE_URL}/movie/{tmdb_id}"
            params = {
                "language": "it-IT",
                "append_to_response": "release_dates,credits,recommendations,watch/providers",
            }
            async with sem:
                try:
                    resp = await client.get(url, headers=headers, params=params)
                    if resp.status_code == 200:
                        return tmdb_id, resp.json()
                except Exception as exc:
                    logger.warning(f"Errore fetch TMDB film {tmdb_id}: {exc}")
            return tmdb_id, None

        async def _fetch_series(
            client: httpx.AsyncClient, tmdb_id: int
        ) -> Tuple[int, Optional[Dict[str, Any]]]:
            url = f"{service.TMDB_BASE_URL}/tv/{tmdb_id}"
            params = {
                "language": "it-IT",
                "append_to_response": "watch/providers,aggregate_credits",
            }
            async with sem:
                try:
                    resp = await client.get(url, headers=headers, params=params)
                    if resp.status_code == 200:
                        return tmdb_id, resp.json()
                except Exception as exc:
                    logger.warning(f"Errore fetch TMDB serie {tmdb_id}: {exc}")
            return tmdb_id, None

        async with httpx.AsyncClient(timeout=15.0) as client:
            movie_coros = [_fetch_movie(client, mid) for mid in missing_movie_ids]
            series_coros = [_fetch_series(client, sid) for sid in missing_series_ids]
            movie_results, series_results = await asyncio.gather(
                asyncio.gather(*movie_coros),
                asyncio.gather(*series_coros),
            )

        raw_movies = dict(movie_results)
        raw_series = dict(series_results)

    # 2. Persist missing movies in a single batch
    for mid in missing_movie_ids:
        raw = raw_movies.get(mid)
        if raw is not None:
            movie = TMDBMovie(
                tmdb_id=mid,
                title=_clip(
                    raw.get("title") or raw.get("original_title") or f"Film {mid}", 255
                )
                or f"Film {mid}",
            )
            movie_service.populate_tmdb_movie_from_raw(movie, raw)
            movie.title = _clip(movie.title, 255) or f"Film {mid}"
            movie.original_title = _clip(movie.original_title, 255)
            movie.genres = _clip(movie.genres, 255)
            movie.collection_name = _clip(movie.collection_name, 255)
        else:
            movie = _build_fallback_movie(mid, movie_rows_by_id[mid])
        db.add(movie)
        movie_cache[mid] = movie

    # 3. Persist missing series metadata in a single batch
    newly_created_series_ids: List[int] = []
    for sid in missing_series_ids:
        raw = raw_series.get(sid)
        if raw is not None:
            series_obj = _build_series_from_raw(sid, raw, now_utc, stale_sync_at)
        else:
            series_obj = _build_fallback_series(sid, series_rows_by_id[sid], stale_sync_at)
        db.add(series_obj)
        series_cache[sid] = series_obj
        newly_created_series_ids.append(sid)

    db.flush()
    return series_cache, movie_cache, newly_created_series_ids


async def background_sync_imported_series_episodes(
    user_id: int,
    series_tmdb_ids: List[int],
) -> None:
    """
    Scarica in background i dettagli completi di stagioni/episodi per le serie appena
    importate da Bingers e ricalcola automaticamente lo stato utente (to_watch/watching/watched).
    """
    from backend.core.database import SessionLocal

    if not series_tmdb_ids:
        return

    sem = asyncio.Semaphore(3)

    async def _sync_one(tmdb_id: int) -> None:
        async with sem:
            db = SessionLocal()
            try:
                series_obj, seasons = await service.sync_tmdb_series_metadata_only(db, tmdb_id)
                if seasons:
                    await service.sync_tmdb_episodes_for_seasons(
                        db,
                        tmdb_id,
                        seasons,
                        fallback_episode_runtime=getattr(
                            series_obj, "_fallback_episode_runtime", None
                        ),
                    )
                service._sync_series_status(db, user_id, tmdb_id)
            except Exception as exc:
                logger.warning(
                    "Sync background episodi/stato Bingers fallito per serie %s: %s",
                    tmdb_id,
                    exc,
                )
            finally:
                db.close()

    await asyncio.gather(*[_sync_one(tid) for tid in series_tmdb_ids])

