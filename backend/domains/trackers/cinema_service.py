"""
Service for ComingSoon Cinema & Showtimes integration (`v15.9.19`, `PERF-005`).
Provides same-day (`Europe/Rome`) showtimes, movie listings, and theater schedules
backed by 2-tier persistent cache (RAM + PostgreSQL `external_service_cache`, 2h TTL).

Garanzia Precisazione 7:
- Gli orari sono validi ESCLUSIVAMENTE per la data italiana `Europe/Rome` in cui sono
  stati scaricati (`valid_for_date == today_rome`).
- Gli orari di ieri NON vengono MAI serviti come attuali.
- Se ComingSoon non risponde e per oggi non esiste alcuna copia valida in cache,
  viene restituito `503 Orari di oggi non disponibili`.
"""
from __future__ import annotations

from datetime import datetime
from typing import Any, Dict, List, Optional, Tuple

import httpx
from fastapi import HTTPException, status
from sqlalchemy.orm import Session

from backend.core.concurrency import run_with_db_in_thread
from backend.core.external_cache import (
    CachedPayload,
    EXTERNAL_HTTP_TIMEOUT,
    clear_external_ram_cache,
    get_or_fetch_cached,
    now_utc,
    today_rome,
)
from backend.domains.trackers.cinema_parsers import (
    extract_times as _extract_times,
    parse_cinema_schedule_html,
    parse_movie_showtimes_html,
    parse_province_html,
    resolve_tmdb_ids_for_titles_batch_sync,
)
from backend.domains.trackers.cinema_provinces import (
    ITALIAN_PROVINCES,
    get_provinces,
    resolve_province_name,
)
from backend.domains.trackers.cinema_schemas import (
    CinemaSchedule,
    MovieCinemaShowtimes,
    ProvinceCinemaData,
)

BASE_COMINGSOON_URL = "https://www.comingsoon.it/cinema"
CACHE_TTL_SECONDS = 7200  # 2 ore

CINEMA_PROVINCE_CACHE_NS = "cinema_province"
CINEMA_SHOWTIMES_CACHE_NS = "cinema_showtimes"
CINEMA_SCHEDULE_CACHE_NS = "cinema_schedule"
CINEMA_UNAVAILABLE_DETAIL = "Orari di oggi non disponibili"

HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
        "AppleWebKit/537.36 (KHTML, like Gecko) "
        "Chrome/124.0.0.0 Safari/537.36"
    ),
    "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
    "Accept-Language": "it-IT,it;q=0.9,en-US;q=0.8,en;q=0.7",
}

__all__ = [
    "ITALIAN_PROVINCES",
    "get_provinces",
    "_extract_times",
    "clear_cinema_ram_cache",
    "fetch_province_cinemas_and_movies",
    "fetch_movie_showtimes",
    "fetch_movie_showtimes_with_meta",
    "fetch_cinema_schedule",
]


def clear_cinema_ram_cache() -> None:
    """Svuota le cache Cinema in RAM (usato nei test per simulare riavvio server)."""
    clear_external_ram_cache(CINEMA_PROVINCE_CACHE_NS)
    clear_external_ram_cache(CINEMA_SHOWTIMES_CACHE_NS)
    clear_external_ram_cache(CINEMA_SCHEDULE_CACHE_NS)


async def _fetch_comingsoon_html(url: str) -> str:
    async with httpx.AsyncClient(
        timeout=EXTERNAL_HTTP_TIMEOUT,
        headers=HEADERS,
        follow_redirects=True,
    ) as client:
        response = await client.get(url)
    if response.status_code != 200:
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail=f"ComingSoon ha risposto con status {response.status_code}",
        )
    return response.text


async def fetch_province_cinemas_and_movies(
    province_slug: str,
    db: Optional[Session] = None,
    *,
    now_override_utc: Optional[datetime] = None,
) -> ProvinceCinemaData:
    eff_now = now_override_utc or now_utc()
    eff_today = today_rome(eff_now)
    province_name = resolve_province_name(province_slug)

    async def _fetcher() -> Dict[str, Any]:
        content = await _fetch_comingsoon_html(f"{BASE_COMINGSOON_URL}/{province_slug}/")
        cinemas, movies = parse_province_html(content, province_slug, province_name)
        if movies:
            title_map = await run_with_db_in_thread(
                resolve_tmdb_ids_for_titles_batch_sync,
                [m.title for m in movies],
                db=db,
            )
            for m in movies:
                m.tmdb_id = title_map.get(m.title.strip().lower())
        data = ProvinceCinemaData(
            province_name=province_name,
            province_slug=province_slug,
            movies=movies,
            cinemas=cinemas,
        )
        return data.model_dump(mode="json")

    cached = await get_or_fetch_cached(
        namespace=CINEMA_PROVINCE_CACHE_NS,
        raw_key=f"province_{province_slug}",
        ttl_seconds=CACHE_TTL_SECONDS,
        fetcher=_fetcher,
        db=db,
        required_valid_date=eff_today,
        valid_for_date_on_write=eff_today,
        now_override_utc=eff_now,
        unavailable_detail=CINEMA_UNAVAILABLE_DETAIL,
    )

    return ProvinceCinemaData.model_validate(cached.payload).model_copy(
        update={
            "from_cache": cached.from_cache,
            "stale": cached.stale,
            "cached_at": cached.cached_at.isoformat(),
            "valid_for_date": (
                cached.valid_for_date.isoformat()
                if cached.valid_for_date is not None
                else eff_today.isoformat()
            ),
        }
    )


async def fetch_movie_showtimes_with_meta(
    province_slug: str,
    idf: str,
    *,
    db: Optional[Session] = None,
    now_override_utc: Optional[datetime] = None,
) -> Tuple[List[MovieCinemaShowtimes], CachedPayload]:
    eff_now = now_override_utc or now_utc()
    eff_today = today_rome(eff_now)

    async def _fetcher() -> List[Dict[str, Any]]:
        content = await _fetch_comingsoon_html(
            f"{BASE_COMINGSOON_URL}/{province_slug}/?idf={idf}"
        )
        items = parse_movie_showtimes_html(content)
        return [item.model_dump(mode="json") for item in items]

    cached = await get_or_fetch_cached(
        namespace=CINEMA_SHOWTIMES_CACHE_NS,
        raw_key=f"showtimes_{province_slug}_{idf}",
        ttl_seconds=CACHE_TTL_SECONDS,
        fetcher=_fetcher,
        db=db,
        required_valid_date=eff_today,
        valid_for_date_on_write=eff_today,
        now_override_utc=eff_now,
        unavailable_detail=CINEMA_UNAVAILABLE_DETAIL,
    )

    items = [MovieCinemaShowtimes.model_validate(raw) for raw in (cached.payload or [])]
    return items, cached


async def fetch_movie_showtimes(
    province_slug: str,
    idf: str,
    *,
    db: Optional[Session] = None,
    now_override_utc: Optional[datetime] = None,
) -> List[MovieCinemaShowtimes]:
    items, _ = await fetch_movie_showtimes_with_meta(
        province_slug=province_slug,
        idf=idf,
        db=db,
        now_override_utc=now_override_utc,
    )
    return items


async def fetch_cinema_schedule(
    province_slug: str,
    cinema_slug: str,
    cinema_id: str,
    db: Optional[Session] = None,
    *,
    now_override_utc: Optional[datetime] = None,
) -> CinemaSchedule:
    eff_now = now_override_utc or now_utc()
    eff_today = today_rome(eff_now)

    async def _fetcher() -> Dict[str, Any]:
        content = await _fetch_comingsoon_html(
            f"{BASE_COMINGSOON_URL}/{province_slug}/{cinema_slug}/{cinema_id}/"
        )
        schedule = parse_cinema_schedule_html(
            content,
            cinema_slug=cinema_slug,
            cinema_id=cinema_id,
        )
        if schedule.movies:
            title_map = await run_with_db_in_thread(
                resolve_tmdb_ids_for_titles_batch_sync,
                [m.title for m in schedule.movies],
                db=db,
            )
            for m in schedule.movies:
                m.tmdb_id = title_map.get(m.title.strip().lower())
        return schedule.model_dump(mode="json")

    cached = await get_or_fetch_cached(
        namespace=CINEMA_SCHEDULE_CACHE_NS,
        raw_key=f"cinema_{province_slug}_{cinema_slug}_{cinema_id}",
        ttl_seconds=CACHE_TTL_SECONDS,
        fetcher=_fetcher,
        db=db,
        required_valid_date=eff_today,
        valid_for_date_on_write=eff_today,
        now_override_utc=eff_now,
        unavailable_detail=CINEMA_UNAVAILABLE_DETAIL,
    )

    return CinemaSchedule.model_validate(cached.payload).model_copy(
        update={
            "from_cache": cached.from_cache,
            "stale": cached.stale,
            "cached_at": cached.cached_at.isoformat(),
            "valid_for_date": (
                cached.valid_for_date.isoformat()
                if cached.valid_for_date is not None
                else eff_today.isoformat()
            ),
        }
    )
