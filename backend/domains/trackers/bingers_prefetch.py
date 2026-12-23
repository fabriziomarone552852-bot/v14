"""
Concurrent TMDB metadata prefetching and TVDB->TMDB resolution for Bingers imports.
- Never creates placeholder `TMDBMovie` rows (`v15.9.13`).
- On `/movie/{id}` HTTP 404, attempts deterministic `/search/movie` title+year fallback
  via `bingers_movie_resolver.search_replacement_movie_for_404`.
- Respects `row["type"]` (`movie` vs `tv`) when resolving `tvdb_id` via `/find/{tvdb_id}`.
"""

import asyncio
import logging
from datetime import datetime, timedelta, timezone
from typing import Any, Dict, List, Optional, Set, Tuple

import httpx
from sqlalchemy import select
from sqlalchemy.orm import Session

from backend.domains.trackers import movie_service, people_service, service
from backend.domains.trackers.bingers_movie_resolver import (
    build_tmdb_movie_from_raw,
    search_replacement_movie_for_404,
)
from backend.domains.trackers.models import TMDBMovie, TMDBSeries
from backend.domains.trackers.tmdb_resilience import TMDB_TIMEOUT, format_tmdb_error

logger = logging.getLogger(__name__)

_TMDB_CONCURRENCY = 12
_CHUNK_SIZE = 500


def _clip(value: Optional[str], max_len: int) -> Optional[str]:
    if value is None:
        return None
    return value[:max_len]


def _chunked(items: List[int], size: int = _CHUNK_SIZE) -> List[List[int]]:
    return [items[i : i + size] for i in range(0, len(items), size)]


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
        last_sync_at=stale_sync_at,
    )


async def resolve_missing_tmdb_ids_by_tvdb(
    all_row_lists: List[List[Dict[str, str]]],
) -> None:
    """
    For rows missing `tmdb_id` but carrying a numeric `tvdb_id`, query TMDB `/find/{tvdb_id}`
    concurrently and inject the resolved `tmdb_id` back into the rows in-place, respecting
    `row["type"] == "movie"` (`movie_results`) vs TV (`tv_results`).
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
    ) -> Tuple[str, Optional[int], Optional[int]]:
        url = f"{service.TMDB_BASE_URL}/find/{tvdb_id}"
        params = {"external_source": "tvdb_id", "language": "it-IT"}
        async with sem:
            try:
                resp = await client.get(url, headers=headers, params=params)
                if resp.status_code == 200:
                    data = resp.json()
                    tv_res = data.get("tv_results") or []
                    mov_res = data.get("movie_results") or []
                    tv_id = (
                        int(tv_res[0]["id"])
                        if tv_res and isinstance(tv_res[0].get("id"), int)
                        else None
                    )
                    mov_id = (
                        int(mov_res[0]["id"])
                        if mov_res and isinstance(mov_res[0].get("id"), int)
                        else None
                    )
                    return tvdb_id, tv_id, mov_id
            except Exception as exc:
                logger.warning(
                    "Errore lookup TMDB da tvdb_id %s: %s",
                    tvdb_id,
                    format_tmdb_error(exc),
                )
        return tvdb_id, None, None

    async with httpx.AsyncClient(timeout=TMDB_TIMEOUT) as client:
        resolved_triples = await asyncio.gather(
            *[_find_one(client, tid) for tid in tvdb_ids]
        )

    tvdb_map: Dict[str, Tuple[Optional[int], Optional[int]]] = {
        tvdb_id: (tv_id, mov_id)
        for tvdb_id, tv_id, mov_id in resolved_triples
        if tv_id is not None or mov_id is not None
    }
    if not tvdb_map:
        return

    for rows in all_row_lists:
        for row in rows:
            tmdb_id_str = (row.get("tmdb_id") or "").strip()
            tvdb_id_str = (row.get("tvdb_id") or "").strip()
            if tmdb_id_str.isdigit() or tvdb_id_str not in tvdb_map:
                continue
            tv_id, mov_id = tvdb_map[tvdb_id_str]
            row_type = (row.get("type") or "").strip().lower()
            if row_type == "movie":
                chosen = mov_id
            elif row_type in ("show", "tv", "series", "episode"):
                chosen = tv_id
            else:
                chosen = tv_id if tv_id is not None else mov_id
            if chosen is not None:
                row["tmdb_id"] = str(chosen)


async def prefetch_bingers_tmdb_catalog(
    db: Session,
    movie_rows_by_id: Dict[int, Dict[str, str]],
    series_rows_by_id: Dict[int, Dict[str, str]],
) -> Tuple[Dict[int, TMDBSeries], Dict[int, TMDBMovie], List[int], Dict[int, int]]:
    """
    Preload existing TMDBSeries and TMDBMovie records in batch, then fetch missing metadata
    concurrently from TMDB. Never inserts placeholder TMDBMovie rows; if a movie ID returns
    404 on TMDB, tries deterministic title+year search and populates `movie_id_remaps`.
    Returns `(series_cache, movie_cache, newly_created_series_ids, movie_id_remaps)`.
    """
    movie_cache: Dict[int, TMDBMovie] = {}
    series_cache: Dict[int, TMDBSeries] = {}
    movie_id_remaps: Dict[int, int] = {}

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
        return series_cache, movie_cache, [], movie_id_remaps

    headers: Optional[Dict[str, str]] = None
    try:
        headers = service.get_tmdb_headers()
    except Exception as exc:
        logger.warning(
            "Header TMDB non disponibili durante prefetch Bingers: %s",
            format_tmdb_error(exc),
        )

    now_utc = datetime.now(timezone.utc)
    stale_sync_at = now_utc - timedelta(days=2)

    raw_movies: Dict[int, Dict[str, Any]] = {}
    not_found_movie_ids: List[int] = []
    raw_series: Dict[int, Optional[Dict[str, Any]]] = {}

    if headers:
        sem = asyncio.Semaphore(_TMDB_CONCURRENCY)
        movie_detail_params = {
            "language": "it-IT",
            "append_to_response": "release_dates,credits,recommendations,watch/providers",
        }

        async def _fetch_movie(
            client: httpx.AsyncClient, tmdb_id: int
        ) -> Tuple[int, Optional[Dict[str, Any]], int]:
            url = f"{movie_service.TMDB_BASE_URL}/movie/{tmdb_id}"
            async with sem:
                try:
                    resp = await client.get(url, headers=headers, params=movie_detail_params)
                    if resp.status_code == 200:
                        return tmdb_id, resp.json(), 200
                    return tmdb_id, None, resp.status_code
                except Exception as exc:
                    logger.warning(
                        "Errore fetch TMDB film %s: %s",
                        tmdb_id,
                        format_tmdb_error(exc),
                    )
            return tmdb_id, None, 0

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
                    logger.warning(
                        "Errore fetch TMDB serie %s: %s",
                        tmdb_id,
                        format_tmdb_error(exc),
                    )
            return tmdb_id, None

        async with httpx.AsyncClient(timeout=TMDB_TIMEOUT) as client:
            movie_results, series_results = await asyncio.gather(
                asyncio.gather(*[_fetch_movie(client, mid) for mid in missing_movie_ids]),
                asyncio.gather(*[_fetch_series(client, sid) for sid in missing_series_ids]),
            )
            for mid, m_raw, st_code in movie_results:
                if m_raw is not None:
                    raw_movies[mid] = m_raw
                elif st_code == 404:
                    not_found_movie_ids.append(mid)

            raw_series = dict(series_results)

            # Deterministic title+year fallback for 404 movie IDs
            for old_mid in not_found_movie_ids:
                async with sem:
                    new_mid = await search_replacement_movie_for_404(
                        client, headers, movie_rows_by_id[old_mid]
                    )
                if new_mid is None:
                    continue
                movie_id_remaps[old_mid] = new_mid
                if new_mid in movie_cache or new_mid in raw_movies:
                    continue
                existing_real = db.execute(
                    select(TMDBMovie).where(TMDBMovie.tmdb_id == new_mid)
                ).scalar_one_or_none()
                if existing_real is not None:
                    movie_cache[new_mid] = existing_real
                    continue
                _, rep_raw, _ = await _fetch_movie(client, new_mid)
                if rep_raw is not None:
                    raw_movies[new_mid] = rep_raw
                else:
                    movie_id_remaps.pop(old_mid, None)

    for mid, raw in raw_movies.items():
        if mid in movie_cache:
            continue
        movie = build_tmdb_movie_from_raw(mid, raw)
        db.add(movie)
        movie_cache[mid] = movie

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
    return series_cache, movie_cache, newly_created_series_ids, movie_id_remaps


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
                    format_tmdb_error(exc),
                )
            finally:
                db.close()

    await asyncio.gather(*[_sync_one(tid) for tid in series_tmdb_ids])
