"""
Business logic and external API integrations for Trackers domain.
"""
from __future__ import annotations
from datetime import date, datetime, timedelta, timezone
from zoneinfo import ZoneInfo
from typing import List, Optional
from collections import defaultdict

import httpx
from fastapi import HTTPException, status
from sqlalchemy.orm import Session

from backend.core.settings import get_settings
from backend.domains.trackers import repository
from backend.domains.trackers.tmdb_resilience import (
    TMDB_TIMEOUT,
    format_tmdb_error,
    get_cached_tmdb_static_catalog,
    raise_tmdb_unavailable,
)
from backend.domains.trackers.rating_utils import (
    build_half_star_distribution,
    compute_average_star_rating,
    db_rating_to_stars,
)
from backend.domains.trackers.series_stats_utils import (
    DEFAULT_EPISODE_RUNTIME,
    build_series_genre_stat_list,
    compute_series_watchlist_forecast,
    ensure_utc,
    extract_series_episode_runtime_fallback,
    resolve_episode_runtime,
)
from backend.domains.trackers.stats_period_utils import (
    compute_effective_period_days,
    compute_weekday_averages_ita,
    is_datetime_in_period,
    is_period_filtered,
    normalize_period_bounds,
)

def _sync_series_status(db: Session, user_id: int, tmdb_series_id: int):
    from backend.domains.trackers.models import TMDBEpisode, UserEpisodeLog, UserSeriesTracking, TMDBSeries
    import sqlalchemy
    
    tracking = db.execute(
        sqlalchemy.select(UserSeriesTracking)
        .where(UserSeriesTracking.user_id == user_id, UserSeriesTracking.series_tmdb_id == tmdb_series_id)
    ).scalar_one_or_none()
    
    if not tracking:
        return
        
    if tracking.status == "dropped":
        return

    # Escludi gli episodi speciali (Stagione 0) e gli episodi non ancora usciti dal calcolo completamento
    from datetime import date as date_cls

    today_date = date_cls.today()
    series_obj = db.execute(
        sqlalchemy.select(TMDBSeries).where(TMDBSeries.tmdb_id == tmdb_series_id)
    ).scalar_one_or_none()
    tmdb_status_norm = ((series_obj.tmdb_status if series_obj else None) or "").strip().lower()
    upcoming_only_statuses = {"returning series", "in production", "planned", "pilot"}

    if tmdb_status_norm in upcoming_only_statuses:
        released_filter = sqlalchemy.and_(
            TMDBEpisode.air_date.is_not(None),
            TMDBEpisode.air_date <= today_date,
        )
    else:
        released_filter = sqlalchemy.or_(
            TMDBEpisode.air_date.is_(None),
            TMDBEpisode.air_date <= today_date,
        )

    total_eps_stmt = sqlalchemy.select(sqlalchemy.func.count(TMDBEpisode.id)).where(
        TMDBEpisode.series_tmdb_id == tmdb_series_id,
        TMDBEpisode.season_number > 0,
        released_filter,
    )
    total_eps = db.execute(total_eps_stmt).scalar() or 0

    watched_eps_stmt = (
        sqlalchemy.select(sqlalchemy.func.count(sqlalchemy.func.distinct(UserEpisodeLog.episode_id)))
        .join(TMDBEpisode, TMDBEpisode.id == UserEpisodeLog.episode_id)
        .where(
            UserEpisodeLog.user_id == user_id,
            TMDBEpisode.series_tmdb_id == tmdb_series_id,
            TMDBEpisode.season_number > 0,
            released_filter,
        )
    )
    watched_eps = db.execute(watched_eps_stmt).scalar() or 0

    # Controlla comunque se esiste almeno un episodio visto (anche se senza data/futuro)
    any_watched_eps = watched_eps
    if any_watched_eps == 0:
        any_watched_eps = (
            db.execute(
                sqlalchemy.select(
                    sqlalchemy.func.count(sqlalchemy.func.distinct(UserEpisodeLog.episode_id))
                )
                .join(TMDBEpisode, TMDBEpisode.id == UserEpisodeLog.episode_id)
                .where(
                    UserEpisodeLog.user_id == user_id,
                    TMDBEpisode.series_tmdb_id == tmdb_series_id,
                    TMDBEpisode.season_number > 0,
                )
            ).scalar()
            or 0
        )

    if any_watched_eps == 0:
        tracking.status = "to_watch"
        tracking.is_rewatching = False
    elif total_eps > 0 and watched_eps >= total_eps:
        tracking.status = "watched"
        if getattr(tracking, "is_rewatching", False):
            # Controlla se tutti gli episodi già usciti del rewatch sono stati completati
            min_subquery = (
                sqlalchemy.select(
                    TMDBEpisode.id,
                    sqlalchemy.func.count(UserEpisodeLog.id).label("cnt")
                )
                .outerjoin(UserEpisodeLog, (UserEpisodeLog.episode_id == TMDBEpisode.id) & (UserEpisodeLog.user_id == user_id))
                .where(
                    TMDBEpisode.series_tmdb_id == tmdb_series_id,
                    TMDBEpisode.season_number > 0,
                    released_filter,
                )
                .group_by(TMDBEpisode.id)
                .subquery()
            )
            min_cnt_stmt = sqlalchemy.select(
                sqlalchemy.func.min(min_subquery.c.cnt),
                sqlalchemy.func.max(min_subquery.c.cnt)
            )
            min_cnt, max_cnt = db.execute(min_cnt_stmt).one()
            if min_cnt is not None and max_cnt is not None and min_cnt == max_cnt:
                tracking.is_rewatching = False
    else:
        tracking.status = "watching"
        
    db.commit()

from backend.domains.trackers.models import TMDBSeries, TMDBEpisode, UserSeriesTracking

def is_missing_overview(overview: str | None) -> bool:
    if not overview:
        return True
    lower_ov = overview.lower()
    missing_phrases = [
        "nessuna trama",
        "nessuna traduzione",
        "non abbiamo",
        "we don't have",
        "non ci sono",
        "nessun riassunto"
    ]
    return any(phrase in lower_ov for phrase in missing_phrases)

def is_generic_episode_title(title: str | None, episode_number: int | None = None) -> bool:
    if not title or not title.strip():
        return True
    t = title.strip().lower()
    if t in ("tba", "tbd", "untitled", "unknown", "senza titolo", "da definire"):
        return True
    if episode_number is not None:
        generic_patterns = (
            f"episodio {episode_number}",
            f"episode {episode_number}",
            f"ep {episode_number}",
            f"ep. {episode_number}",
            f"puntata {episode_number}",
            f"parte {episode_number}",
            f"part {episode_number}",
        )
        if t in generic_patterns:
            return True
    return False

def is_generic_season_name(name: str | None, season_number: int | None = None) -> bool:
    if not name or not name.strip():
        return True
    s = name.strip().lower()
    if s in ("tba", "tbd", "untitled", "unknown", "senza titolo", "da definire"):
        return True
    if season_number is not None:
        generic_patterns = (
            f"stagione {season_number}",
            f"stagione {season_number:02d}",
            f"season {season_number}",
            f"season {season_number:02d}",
            f"s{season_number}",
            f"s{season_number:02d}",
            f"serie {season_number}",
            f"series {season_number}",
        )
        if s in generic_patterns:
            return True
    import re
    if re.match(r"^(stagione|season|series|serie)\s*\d+$", s):
        return True
    return False

from backend.domains.trackers.schemas import (
    TMDBPaginatedSearch,
    TMDBSeriesSearchResult,
    TVSeriesCreate,
    TVSeriesUpdate,
    TVSeriesResponse,
    TVEpisodeResponse
)
from backend.domains.users.models import User

TMDB_BASE_URL = "https://api.themoviedb.org/3"

def get_tmdb_headers() -> dict:
    settings = get_settings()
    if not settings.tmdb_read_access_token:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="TMDB API non configurata (Token mancante)",
        )
    return {
        "Authorization": f"Bearer {settings.tmdb_read_access_token.get_secret_value()}",
        "accept": "application/json",
    }



def _backfill_series_extras_credits_sync(db: Session, tmdb_id: int, summary: list) -> None:
    if not summary:
        return
    existing_series = db.query(TMDBSeries).filter(TMDBSeries.tmdb_id == tmdb_id).first()
    if existing_series is not None and not existing_series.credits_summary:
        existing_series.credits_summary = summary
        db.commit()


async def get_tmdb_series_extras(
    tmdb_id: int,
    db: Optional[Session] = None,
    *,
    persist_missing_credits: bool = False,
) -> dict:
    from backend.domains.trackers import people_service
    from backend.core.concurrency import run_with_db_in_thread

    url = f"{TMDB_BASE_URL}/tv/{tmdb_id}"
    params = {
        "language": "it-IT",
        "append_to_response": "aggregate_credits,credits,recommendations"
    }

    try:
        async with httpx.AsyncClient(timeout=TMDB_TIMEOUT) as client:
            response = await client.get(url, headers=get_tmdb_headers(), params=params)
    except httpx.HTTPError as exc:
        raise_tmdb_unavailable(exc, f"extra serie {tmdb_id}")

    if response.status_code == 404:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Serie non trovata su TMDB")
    elif response.status_code != 200:
        raise HTTPException(status_code=status.HTTP_502_BAD_GATEWAY, detail="Errore TMDB")

    data = response.json()

    # Estrai il cast principale (primi 10 attori)
    if db is not None or persist_missing_credits:
        summary = people_service.extract_series_credits_summary(data)
        if summary:
            await run_with_db_in_thread(
                _backfill_series_extras_credits_sync,
                tmdb_id,
                summary,
                db=db,
            )

    cast_data = data.get("credits", {}).get("cast", [])
    if not cast_data:
        cast_data = [
            {
                "id": c.get("id"),
                "name": c.get("name"),
                "character": (c.get("roles") or [{}])[0].get("character"),
                "profile_path": c.get("profile_path"),
            }
            for c in data.get("aggregate_credits", {}).get("cast", [])
        ]
    cast = [
        {
            "id": c.get("id"),
            "name": c.get("name"),
            "character": c.get("character"),
            "profile_path": c.get("profile_path")
        } for c in cast_data[:10]
    ]
    
    # Estrai le raccomandazioni (prime 10)
    recs_data = data.get("recommendations", {}).get("results", [])
    recommendations = [
        {
            "id": r.get("id"),
            "name": r.get("name"),
            "title": r.get("name"),
            "tmdb_id": r.get("id"),
            "backdrop_path": r.get("backdrop_path"),
            "poster_path": r.get("poster_path")
        } for r in recs_data[:10]
    ]

    # Estrai le stagioni con risoluzione del nome proprio (IT -> EN -> Stagione N, e 'Episodi Speciali' per stagione 0)
    it_seasons = data.get("seasons", [])
    needs_en = any(
        is_generic_season_name(s.get("name"), s.get("season_number", 0)) or not (s.get("overview") or "").strip()
        for s in it_seasons
        if (s.get("season_number") or 0) > 0
    )
    en_seasons_map: dict[int, dict[str, Optional[str]]] = {}
    if needs_en:
        try:
            async with httpx.AsyncClient(timeout=TMDB_TIMEOUT) as client_en:
                resp_en = await client_en.get(
                    url,
                    headers=get_tmdb_headers(),
                    params={"language": "en-US"},
                )
                if resp_en.status_code == 200:
                    for s in resp_en.json().get("seasons", []):
                        sn = s.get("season_number")
                        sname = s.get("name")
                        if sn is not None:
                            en_seasons_map[sn] = {
                                "name": sname.strip() if sname and not is_generic_season_name(sname, sn) else None,
                                "overview": (s.get("overview") or "").strip() or None,
                            }

        except Exception:
            pass

    seasons = []
    for s in it_seasons:
        sn = s.get("season_number", 0)
        sname_it = (s.get("name") or "").strip()
        if sn == 0:
            final_name = "Episodi Speciali"
        elif sname_it and not is_generic_season_name(sname_it, sn):
            final_name = sname_it
        elif sn in en_seasons_map and en_seasons_map[sn].get("name"):
            final_name = en_seasons_map[sn]["name"] or f"Stagione {sn}"
        else:
            final_name = f"Stagione {sn}"

        seasons.append({
            "season_number": sn,
            "name": final_name,
            "poster_path": s.get("poster_path"),
            "overview": (s.get("overview") or "").strip() or en_seasons_map.get(sn, {}).get("overview"),
            "air_date": s.get("air_date"),
            "episode_count": s.get("episode_count"),
            "vote_average": s.get("vote_average"),
        })

    return {
        "cast": cast,
        "recommendations": recommendations,
        "creators": [c.model_dump() for c in people_service.extract_series_creators(data)],
        "seasons": seasons,
    }

async def search_tmdb_series(
    query: str = "",
    page: int = 1,
    with_genres: Optional[str] = None,
    without_genres: Optional[str] = None,
    with_watch_providers: Optional[str] = None,
    with_status: Optional[str] = None,
    first_air_date_year: Optional[str] = None,
    sort_by: Optional[str] = None,
    with_people: Optional[str] = None,
    people_mode: Optional[str] = "AND",
    db: Optional[Session] = None,
) -> TMDBPaginatedSearch:
    from backend.domains.trackers import people_service

    if people_service.parse_people_tokens(with_people):
        items, virtual_pages, approx_total, resolved_people = await people_service.search_or_discover_media_by_people(
            media_type="tv",
            with_people=with_people or "",
            people_mode=people_mode,
            query=query.strip() or None,
            page=page,
            with_genres=with_genres,
            without_genres=without_genres,
            with_watch_providers=with_watch_providers,
            with_status=with_status,
            year=first_air_date_year,
            sort_by=sort_by,
            db=db,
        )
        results = [TMDBSeriesSearchResult(**item) for item in items]
        return TMDBPaginatedSearch(
            page=page,
            results=results,
            total_pages=virtual_pages,
            total_results=approx_total,
            resolved_people=resolved_people,
        )

    if not query.strip():
        return TMDBPaginatedSearch(page=1, results=[], total_pages=0, total_results=0)

    has_extra_filters = any(
        val and val != "all"
        for val in (
            with_genres,
            without_genres,
            with_watch_providers,
            with_status,
            first_air_date_year,
        )
    ) or (
        sort_by is not None
        and sort_by not in ("", "date_added_desc", "popularity.desc")
    )

    if has_extra_filters:
        from backend.domains.trackers.tmdb_filter_utils import (
            fetch_filtered_tmdb_search_pages,
        )

        items, virtual_pages, approx_total = await fetch_filtered_tmdb_search_pages(
            base_url=TMDB_BASE_URL,
            headers=get_tmdb_headers(),
            media_type="tv",
            query=query,
            page=page,
            with_genres=with_genres,
            without_genres=without_genres,
            with_watch_providers=with_watch_providers,
            with_status=with_status,
            year=first_air_date_year,
            sort_by=sort_by,
            db=db,
        )
        results = [TMDBSeriesSearchResult(**item) for item in items]
        return TMDBPaginatedSearch(
            page=page,
            results=results,
            total_pages=virtual_pages,
            total_results=approx_total,
        )

    url = f"{TMDB_BASE_URL}/search/tv"
    params = {
        "query": query,
        "include_adult": "false",
        "language": "it-IT",
        "page": str(page),
    }

    try:
        async with httpx.AsyncClient(timeout=TMDB_TIMEOUT) as client:
            response = await client.get(url, headers=get_tmdb_headers(), params=params)
    except httpx.HTTPError as exc:
        raise_tmdb_unavailable(exc, "ricerca serie")

    if response.status_code != 200:
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail="Errore nella comunicazione con TMDB",
        )

    return TMDBPaginatedSearch(**response.json())


async def fetch_tmdb_series_details(tmdb_id: int) -> dict:
    url = f"{TMDB_BASE_URL}/tv/{tmdb_id}"
    params = {"language": "it-IT", "append_to_response": "watch/providers,aggregate_credits"}

    try:
        async with httpx.AsyncClient(timeout=TMDB_TIMEOUT) as client:
            response = await client.get(url, headers=get_tmdb_headers(), params=params)
    except httpx.HTTPError as exc:
        raise_tmdb_unavailable(exc, f"dettagli serie {tmdb_id}")

    if response.status_code == 404:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Serie non trovata su TMDB")
    elif response.status_code != 200:
        raise HTTPException(status_code=status.HTTP_502_BAD_GATEWAY, detail="Errore TMDB")

    data = response.json()
    if is_missing_overview(data.get("overview")):
        params_en = {"language": "en-US"}
        try:
            async with httpx.AsyncClient(timeout=TMDB_TIMEOUT) as client:
                resp_en = await client.get(url, headers=get_tmdb_headers(), params=params_en)
                if resp_en.status_code == 200:
                    data_en = resp_en.json()
                    if not is_missing_overview(data_en.get("overview")):
                        data["overview"] = data_en["overview"]
        except httpx.HTTPError:
            pass

    return data

async def fetch_tmdb_series_providers(tmdb_id: int, db: Optional[Session] = None) -> dict:
    from backend.domains.trackers.movie_service import _extract_italy_watch_providers_from_it_dict

    url = f"{TMDB_BASE_URL}/tv/{tmdb_id}/watch/providers"
    try:
        async with httpx.AsyncClient(timeout=TMDB_TIMEOUT) as client:
            response = await client.get(url, headers=get_tmdb_headers())
    except httpx.HTTPError as exc:
        import logging

        logging.warning(
            "Provider TMDB serie %s non disponibili: %s",
            tmdb_id,
            format_tmdb_error(exc),
        )
        return {}
    
    if response.status_code != 200:
        return {}
    
    data = response.json()
    results = data.get("results", {})
    # Return IT providers if available, else empty
    it_providers = results.get("IT", {})

    if db is not None:
        series = repository.get_tmdb_series(db, tmdb_id)
        if series is not None:
            series.watch_providers = _extract_italy_watch_providers_from_it_dict(it_providers)
            series.providers_synced_at = datetime.now(timezone.utc)
            db.commit()

    return it_providers



def safe_date(date_str: str | None):
    if not date_str:
        return None
    try:
        return datetime.strptime(date_str, "%Y-%m-%d").date()
    except ValueError:
        return None


async def sync_tmdb_series_lazy(db: Session, tmdb_id: int) -> TMDBSeries:
    """Lazy update: fetches from TMDB and updates TMDBSeries and TMDBEpisodes."""
    series, seasons = await sync_tmdb_series_metadata_only(db, tmdb_id)
    if seasons:
        await sync_tmdb_episodes_for_seasons(
            db,
            tmdb_id,
            seasons,
            fallback_episode_runtime=getattr(series, "_fallback_episode_runtime", None),
        )
    return series

def build_tmdb_series_from_details(tmdb_data: dict) -> tuple[TMDBSeries, Optional[int], list]:
    """Costruisce in memoria l'istanza `TMDBSeries`, il fallback runtime e la lista stagioni (zero I/O DB)."""
    from backend.domains.trackers.movie_service import _extract_italy_watch_providers_from_it_dict
    from backend.domains.trackers import people_service

    genres_str = ", ".join([g["name"] for g in tmdb_data.get("genres", [])])
    networks_str = ", ".join([n["name"] for n in tmdb_data.get("networks", [])])
    creators_str = ", ".join([c["name"] for c in tmdb_data.get("created_by", [])])

    it_wp = tmdb_data.get("watch/providers", {}).get("results", {}).get("IT", {})
    watch_providers_list = _extract_italy_watch_providers_from_it_dict(it_wp)
    now_utc = datetime.now(timezone.utc)
    credits_summary = people_service.extract_series_credits_summary(tmdb_data) or None

    series = TMDBSeries(
        tmdb_id=tmdb_data.get("id"),
        title=tmdb_data.get("name", "Titolo Sconosciuto"),
        original_title=tmdb_data.get("original_name"),
        overview=tmdb_data.get("overview"),
        poster_path=tmdb_data.get("poster_path"),
        backdrop_path=tmdb_data.get("backdrop_path"),
        tmdb_status=tmdb_data.get("status"),
        genres=genres_str,
        networks=networks_str,
        creators=creators_str,
        credits_summary=credits_summary,
        total_seasons=tmdb_data.get("number_of_seasons"),
        total_episodes=tmdb_data.get("number_of_episodes"),
        first_air_date=safe_date(tmdb_data.get("first_air_date")),
        last_air_date=safe_date(tmdb_data.get("last_air_date")),
        vote_average=tmdb_data.get("vote_average"),
        watch_providers=watch_providers_list,
        providers_synced_at=now_utc,
        last_sync_at=now_utc,
    )
    fallback_rt = extract_series_episode_runtime_fallback(tmdb_data)
    seasons = tmdb_data.get("seasons", [])
    return series, fallback_rt, seasons


async def sync_tmdb_series_metadata_only(db: Session, tmdb_id: int):
    tmdb_data = await fetch_tmdb_series_details(tmdb_id)
    series, fallback_rt, seasons = build_tmdb_series_from_details(tmdb_data)
    series = repository.upsert_tmdb_series(db, series)
    setattr(series, "_fallback_episode_runtime", fallback_rt)
    return series, seasons


async def sync_missing_user_series_providers(db: Session, current_user: User) -> dict:
    """
    Sincronizza in blocco i watch_providers IT per le serie TV del catalogo utente
    che non sono mai state sincronizzate o il cui sync è più vecchio di 14 giorni.
    """
    import asyncio
    from datetime import timedelta
    from backend.domains.trackers.movie_service import _extract_italy_watch_providers_from_it_dict

    trackings = repository.list_user_series(db, current_user.id)
    now = datetime.now(timezone.utc)
    stale_cutoff = now - timedelta(days=14)

    sorted_trackings = sorted(
        trackings,
        key=lambda t: 0 if t.status in ("watching", "to_watch") else 1,
    )

    to_sync_series: List[TMDBSeries] = []
    seen_series_ids: set[int] = set()

    for t in sorted_trackings:
        s = t.tmdb_series
        if not s or s.tmdb_id in seen_series_ids:
            continue
        seen_series_ids.add(s.tmdb_id)

        synced_at = s.providers_synced_at
        if synced_at is not None and synced_at.tzinfo is None:
            synced_at = synced_at.replace(tzinfo=timezone.utc)

        if s.watch_providers is None or synced_at is None or synced_at < stale_cutoff:
            to_sync_series.append(s)

    if not to_sync_series:
        return {"synced_count": 0, "remaining_count": 0, "updated_items": {}}

    batch = to_sync_series[:50]
    remaining = max(0, len(to_sync_series) - len(batch))
    headers = get_tmdb_headers()
    sem = asyncio.Semaphore(8)

    async def _fetch_one(client: httpx.AsyncClient, tmdb_id: int):
        async with sem:
            try:
                resp = await client.get(
                    f"{TMDB_BASE_URL}/tv/{tmdb_id}/watch/providers",
                    headers=headers,
                )
                if resp.status_code == 200:
                    it_dict = resp.json().get("results", {}).get("IT", {})
                    return tmdb_id, _extract_italy_watch_providers_from_it_dict(it_dict)
                if resp.status_code == 404:
                    return tmdb_id, []
            except Exception:
                pass
            return tmdb_id, None

    async with httpx.AsyncClient(timeout=TMDB_TIMEOUT) as client:
        results = await asyncio.gather(*[_fetch_one(client, s.tmdb_id) for s in batch])

    series_map = {s.tmdb_id: s for s in batch}
    synced_count = 0
    updated_items: Dict[str, dict] = {}
    synced_at_iso = now.isoformat()
    for tmdb_id, providers_list in results:
        if providers_list is not None and tmdb_id in series_map:
            target = series_map[tmdb_id]
            target.watch_providers = providers_list
            target.providers_synced_at = now
            synced_count += 1
            updated_items[str(tmdb_id)] = {
                "watch_providers": providers_list,
                "providers_synced_at": synced_at_iso,
            }

    if synced_count > 0:
        db.commit()

    return {
        "synced_count": synced_count,
        "remaining_count": remaining,
        "updated_items": updated_items,
    }

async def fetch_tmdb_seasons_episodes_payload(
    tmdb_id: int,
    seasons: list,
    fallback_episode_runtime: Optional[int] = None,
) -> List[TMDBEpisode]:
    """Scarica in modo puramente asincrono gli episodi delle stagioni indicate da TMDB (zero I/O DB)."""
    season_numbers = [s["season_number"] for s in seasons]
    if not season_numbers:
        return []

    import asyncio

    headers = get_tmdb_headers()
    sem = asyncio.Semaphore(6)

    async def fetch_season(client: httpx.AsyncClient, sn: int):
        url = f"{TMDB_BASE_URL}/tv/{tmdb_id}/season/{sn}"
        async with sem:
            resp = await client.get(url, headers=headers, params={"language": "it-IT"})
            if resp.status_code != 200:
                return []
            data = resp.json().get("episodes", [])
            needs_en = any(
                is_missing_overview(ep.get("overview"))
                or is_generic_episode_title(ep.get("name"), ep.get("episode_number"))
                for ep in data
            )
            if needs_en:
                resp_en = await client.get(url, headers=headers, params={"language": "en-US"})
                if resp_en.status_code == 200:
                    data_en = resp_en.json().get("episodes", [])
                    en_overview_dict = {
                        ep.get("episode_number"): ep.get("overview")
                        for ep in data_en
                        if not is_missing_overview(ep.get("overview"))
                    }
                    en_name_dict = {
                        ep.get("episode_number"): ep.get("name")
                        for ep in data_en
                        if not is_generic_episode_title(ep.get("name"), ep.get("episode_number"))
                    }
                    for ep in data:
                        ep_num = ep.get("episode_number")
                        if is_missing_overview(ep.get("overview")) and ep_num in en_overview_dict:
                            ep["overview"] = en_overview_dict[ep_num]
                        if is_generic_episode_title(ep.get("name"), ep_num) and ep_num in en_name_dict:
                            ep["name"] = en_name_dict[ep_num]
            return data

    async with httpx.AsyncClient(timeout=TMDB_TIMEOUT) as client:
        seasons_data = await asyncio.gather(*(fetch_season(client, sn) for sn in season_numbers))

    episodes_to_upsert: List[TMDBEpisode] = []
    for season_eps in seasons_data:
        for ep_data in season_eps:
            raw_ep_runtime = ep_data.get("runtime")
            ep_runtime = (
                int(raw_ep_runtime)
                if isinstance(raw_ep_runtime, (int, float)) and raw_ep_runtime > 0
                else fallback_episode_runtime
            )
            episodes_to_upsert.append(
                TMDBEpisode(
                    series_tmdb_id=tmdb_id,
                    season_number=ep_data.get("season_number"),
                    episode_number=ep_data.get("episode_number"),
                    title=ep_data.get("name"),
                    overview=ep_data.get("overview"),
                    air_date=safe_date(ep_data.get("air_date")),
                    still_path=ep_data.get("still_path"),
                    vote_average=ep_data.get("vote_average"),
                    runtime=ep_runtime,
                )
            )
    return episodes_to_upsert


async def sync_tmdb_episodes_for_seasons(
    db: Session,
    tmdb_id: int,
    seasons: list,
    fallback_episode_runtime: Optional[int] = None,
):
    episodes_to_upsert = await fetch_tmdb_seasons_episodes_payload(
        tmdb_id,
        seasons,
        fallback_episode_runtime=fallback_episode_runtime,
    )
    if episodes_to_upsert:
        repository.upsert_tmdb_episodes(db, episodes_to_upsert)

async def background_sync_tmdb_episodes(
    tmdb_id: int,
    seasons: list,
    fallback_episode_runtime: Optional[int] = None,
):
    from backend.core.database import SessionLocal
    db = SessionLocal()
    try:
        await sync_tmdb_episodes_for_seasons(
            db, tmdb_id, seasons, fallback_episode_runtime=fallback_episode_runtime
        )
    finally:
        db.close()

async def background_full_sync_series(tmdb_id: int):
    from backend.core.database import SessionLocal
    import logging
    db = SessionLocal()
    try:
        series, seasons = await sync_tmdb_series_metadata_only(db, tmdb_id)
        if seasons:
            await sync_tmdb_episodes_for_seasons(
                db,
                tmdb_id,
                seasons,
                fallback_episode_runtime=getattr(series, "_fallback_episode_runtime", None),
            )
    except Exception as e:
        logging.error(
            "Error in background full sync for %s: %s",
            tmdb_id,
            format_tmdb_error(e),
        )
    finally:
        db.close()


def find_series_ids_needing_runtime_backfill(
    db: Session,
    user_id: int,
    limit: int = 15,
) -> List[int]:
    """
    Trova le serie tracciate dall'utente che hanno episodi regolari *reali e già usciti*
    senza `runtime` e che non sono state sincronizzate nelle ultime 24 ore.
    Esclude sia eventuali righe segnaposto prive di metadati TMDB sia episodi futuri/TBA,
    evitando risincronizzazioni giornaliere a vuoto.
    """
    import sqlalchemy

    now_utc = datetime.now(timezone.utc)
    cutoff = now_utc - timedelta(hours=24)
    today_rome = now_utc.astimezone(ROME_TZ).date()
    upcoming_statuses = ("returning series", "in production", "planned", "pilot")

    has_real_tmdb_metadata = sqlalchemy.or_(
        TMDBEpisode.air_date.is_not(None),
        TMDBEpisode.still_path.is_not(None),
        TMDBEpisode.vote_average.is_not(None),
        sqlalchemy.func.coalesce(sqlalchemy.func.trim(TMDBEpisode.overview), "") != "",
    )
    is_released_episode = sqlalchemy.or_(
        sqlalchemy.and_(TMDBEpisode.air_date.is_not(None), TMDBEpisode.air_date <= today_rome),
        sqlalchemy.and_(
            TMDBEpisode.air_date.is_(None),
            sqlalchemy.or_(
                TMDBSeries.tmdb_status.is_(None),
                ~sqlalchemy.func.lower(sqlalchemy.func.trim(TMDBSeries.tmdb_status)).in_(
                    upcoming_statuses
                ),
            ),
        ),
    )

    stmt = (
        sqlalchemy.select(UserSeriesTracking.series_tmdb_id)
        .join(TMDBSeries, TMDBSeries.tmdb_id == UserSeriesTracking.series_tmdb_id)
        .join(TMDBEpisode, TMDBEpisode.series_tmdb_id == TMDBSeries.tmdb_id)
        .where(
            UserSeriesTracking.user_id == user_id,
            TMDBEpisode.season_number > 0,
            TMDBEpisode.runtime.is_(None),
            TMDBSeries.last_sync_at < cutoff,
            has_real_tmdb_metadata,
            is_released_episode,
        )
        .distinct()
        .limit(limit)
    )
    return list(db.execute(stmt).scalars().all())


async def background_sync_missing_episode_runtimes(series_tmdb_ids: List[int]) -> None:
    """Popola in background la durata reale degli episodi senza bloccare l'event loop e senza duplicati per serie."""
    from backend.domains.trackers import runtime_backfill_guard

    await runtime_backfill_guard.backfill_series_episode_runtimes_nonblocking(series_tmdb_ids)


async def add_series(db: Session, current_user: User, payload: TVSeriesCreate) -> TVSeriesResponse:
    existing = repository.get_user_series_tracking(db, tmdb_id=payload.tmdb_id, user_id=current_user.id)
    if existing:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Hai già aggiunto questa serie.")

    # Lazy sync the global catalog
    series = repository.get_tmdb_series(db, payload.tmdb_id)
    if not series:
        series = await sync_tmdb_series_lazy(db, payload.tmdb_id)
        
    tracking = UserSeriesTracking(
        user_id=current_user.id,
        series_tmdb_id=series.tmdb_id,
        status=payload.status,
    )
    tracking = repository.add_user_series_tracking(db, tracking)
    
    episodes_data = repository.get_series_episodes_with_user_tracking(db, tracking.series_tmdb_id, current_user.id)
    return _build_series_response_with_next(db, current_user, tracking, episodes_data)


def list_user_series(db: Session, current_user: User) -> List[TVSeriesResponse]:
    from backend.domains.trackers.series_list_loader import load_user_series_list_batch

    return load_user_series_list_batch(db, current_user)


def update_series(db: Session, current_user: User, tmdb_id: int, payload: TVSeriesUpdate) -> TVSeriesResponse:
    tracking = repository.get_user_series_tracking(db, tmdb_id, current_user.id)
    if not tracking:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Serie non trovata.")

    update_data = payload.model_dump(exclude_unset=True)
    if "status" in update_data:
        tracking.status = update_data["status"]

    if "is_rewatching" in update_data:
        tracking.is_rewatching = update_data["is_rewatching"]

    if "custom_poster_path" in update_data:
        tracking.custom_poster_path = update_data["custom_poster_path"]
    if "custom_backdrop_path" in update_data:
        tracking.custom_backdrop_path = update_data["custom_backdrop_path"]

    tracking = repository.update_user_series_tracking(db, tracking)
    return _build_series_response(tracking, db, current_user)


def delete_series(db: Session, current_user: User, tmdb_id: int) -> None:
    tracking = repository.get_user_series_tracking(db, tmdb_id, current_user.id)
    if not tracking:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Serie non trovata.")
    repository.delete_user_series_tracking(db, tracking)


def _build_series_response(tracking: UserSeriesTracking, db=None, current_user=None, preloaded_season_logs: Optional[List[dict]] = None) -> TVSeriesResponse:
    s = tracking.tmdb_series
    
    logs_data = []
    season_logs_data = preloaded_season_logs if preloaded_season_logs is not None else []
    if db and current_user and preloaded_season_logs is None:
        from backend.domains.trackers import season_service
        season_logs_data = season_service.get_user_season_logs(db, current_user.id, tracking.series_tmdb_id)
    if db and current_user:
        import sqlalchemy
        from backend.domains.trackers.comments_loader import load_review_comments_map
        from backend.domains.trackers.models import UserSeriesLog
        from backend.domains.trackers import review_tag_service
        
        stmt = sqlalchemy.select(UserSeriesLog).where(
            UserSeriesLog.user_id == current_user.id,
            UserSeriesLog.series_tmdb_id == tracking.series_tmdb_id
        ).order_by(UserSeriesLog.updated_at.desc())
        raw_logs = list(db.execute(stmt).scalars().all())
        raw_log_ids = [raw_log.id for raw_log in raw_logs]
        tags_map = review_tag_service.get_tags_map_for_series_logs(db, raw_log_ids)
        comments_map = load_review_comments_map(
            db,
            "SERIES_REVIEW_COMMENT",
            raw_log_ids,
            stringify_ids_and_dates=False,
        )
        
        for raw_log in raw_logs:
            log_dict = {
                "id": raw_log.id,
                "user_id": raw_log.user_id,
                "series_tmdb_id": raw_log.series_tmdb_id,
                "rating": raw_log.rating,
                "notes": raw_log.notes,
                "review_visibility": raw_log.review_visibility,
                "watched_at": raw_log.watched_at,
                "updated_at": raw_log.updated_at,
                "comments": comments_map.get(raw_log.id, []),
                "tags": tags_map.get(raw_log.id, []),
            }
            logs_data.append(log_dict)
    return TVSeriesResponse(
        id=tracking.id,
        tmdb_id=s.tmdb_id,
        title=s.title,
        original_title=s.original_title,
        overview=s.overview,
        poster_path=tracking.custom_poster_path or s.poster_path,
        backdrop_path=tracking.custom_backdrop_path or s.backdrop_path,
        tmdb_status=s.tmdb_status,
        genres=s.genres,
        networks=s.networks,
        creators=s.creators,
        total_seasons=s.total_seasons,
        total_episodes=s.total_episodes,
        first_air_date=s.first_air_date,
        last_air_date=s.last_air_date,
        vote_average=s.vote_average,
        credits_summary=s.credits_summary,
        watch_providers=s.watch_providers,
        providers_synced_at=s.providers_synced_at,
        last_sync_at=s.last_sync_at,
        status=tracking.status,
        is_rewatching=getattr(tracking, 'is_rewatching', False) or False,
        custom_poster_path=tracking.custom_poster_path,
        custom_backdrop_path=tracking.custom_backdrop_path,
        added_at=tracking.added_at,
        logs=logs_data,
        season_logs=season_logs_data,
        updated_at=tracking.updated_at,
        episodes=[]
    )

def _build_episode_response(tmdb_ep: TMDBEpisode, user_logs: List["UserEpisodeLog"], quotes: List["TVQuote"] = None, db=None) -> TVEpisodeResponse:
    from backend.domains.trackers.comments_loader import load_review_comments_map
    from backend.domains.trackers.schemas import EpisodeLogResponse, TVQuoteResponse
    
    comments_map = (
        load_review_comments_map(
            db,
            "EPISODE_REVIEW_COMMENT",
            [log.id for log in user_logs],
            stringify_ids_and_dates=False,
        )
        if db and user_logs
        else {}
    )
    
    logs_resp = [
        EpisodeLogResponse(
            id=log.id,
            rating=log.rating,
            notes=log.notes,
            review_visibility=log.review_visibility,
            viewing_platform_name=log.viewing_platform.name if log.viewing_platform else None,
            watched_at=log.watched_at,
            comments=comments_map.get(log.id, []),
        )
        for log in user_logs
    ]
    
    quotes_resp = []
    if quotes:
        quotes_resp = [
            TVQuoteResponse(
                id=q.id,
                episode_id=q.episode_id,
                quote_text=q.quote_text,
                created_at=q.created_at
            ) for q in quotes
        ]
    
    return TVEpisodeResponse(
        id=tmdb_ep.id,
        series_tmdb_id=tmdb_ep.series_tmdb_id,
        season_number=tmdb_ep.season_number,
        episode_number=tmdb_ep.episode_number,
        title=tmdb_ep.title,
        overview=tmdb_ep.overview,
        air_date=tmdb_ep.air_date,
        still_path=tmdb_ep.still_path,
        vote_average=tmdb_ep.vote_average,
        is_watched=len(user_logs) > 0,
        watch_count=len(user_logs),
        logs=logs_resp,
        quotes=quotes_resp
    )

def watch_next_episode(db: Session, current_user: User, tmdb_id: int) -> TVSeriesResponse:
    tracking = repository.get_user_series_tracking(db, tmdb_id, current_user.id)
    if not tracking:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Serie non trovata.")

    episodes_data = repository.get_series_episodes_with_user_tracking(db, tmdb_id, current_user.id)
    
    next_ep = None
    for tmdb_ep, user_logs, quotes in episodes_data:
        if (tmdb_ep.season_number or 0) <= 0:
            continue
        if len(user_logs) == 0:
            # First unwatched episode found
            next_ep = tmdb_ep
            break
            
    if not next_ep:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Nessun episodio da guardare. Serie completata?")
        
    repository.mark_episode_watched(db, current_user.id, next_ep.id)
    _sync_series_status(db, current_user.id, next_ep.series_tmdb_id)
    episodes_data = repository.get_series_episodes_with_user_tracking(db, tmdb_id, current_user.id)
    
    return _build_series_response_with_next(db, current_user, tracking, episodes_data)

def _build_series_response_with_next(db, current_user, tracking, episodes_data, preloaded_season_logs: Optional[List[dict]] = None) -> TVSeriesResponse:
    from collections import defaultdict
    import sqlalchemy
    from backend.domains.notifications.models import Interaction
    from backend.domains.trackers.series_list_loader import _build_episode_response_fast

    response = _build_series_response(tracking, db, current_user, preloaded_season_logs=preloaded_season_logs)

    # Pre-carica i commenti di tutti i log episodi di questa serie in 1 sola query (zero N+1)
    log_ids = [log.id for _ep, user_logs, _quotes in episodes_data for log in user_logs]
    ep_comments_by_log: Dict[int, List[dict]] = defaultdict(list)
    if log_ids:
        comments_stmt = (
            sqlalchemy.select(Interaction, User)
            .join(User, User.id == Interaction.author_id)
            .where(
                Interaction.interaction_type == "EPISODE_REVIEW_COMMENT",
                Interaction.reference_id.in_(log_ids),
            )
            .order_by(Interaction.created_at.asc())
        )
        for c_int, c_user in db.execute(comments_stmt).all():
            ep_comments_by_log[c_int.reference_id].append(
                {
                    "id": c_int.id,
                    "author_id": c_user.id,
                    "author_name": c_user.username,
                    "author_avatar": c_user.profile_picture_url,
                    "text": c_int.content,
                    "created_at": c_int.created_at,
                }
            )

    response.episodes = [
        _build_episode_response_fast(tmdb_ep, user_logs, quotes, ep_comments_by_log)
        for tmdb_ep, user_logs, quotes in episodes_data
    ]

    # Trova il next_episode_to_watch
    for ep_resp in response.episodes:
        if (ep_resp.season_number or 0) <= 0:
            continue
        if not ep_resp.is_watched:
            response.next_episode_to_watch = ep_resp
            break

    return response

async def get_series_detail(db: Session, current_user: User, tmdb_id: int) -> TVSeriesResponse:
    tracking = repository.get_user_series_tracking(db, tmdb_id, current_user.id)
    if not tracking:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Serie non trovata.")

    episodes_data = repository.get_series_episodes_with_user_tracking(db, tmdb_id, current_user.id)
    return _build_series_response_with_next(db, current_user, tracking, episodes_data)

def toggle_episode_watched(db: Session, current_user: User, episode_id: int, watched: bool, is_historic: bool = False):
    import sqlalchemy
    from backend.domains.trackers import diary_service
    stmt = sqlalchemy.select(TMDBEpisode).where(TMDBEpisode.id == episode_id)
    tmdb_ep = db.execute(stmt).scalar_one_or_none()
    if not tmdb_ep:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Episodio non trovato.")

    created_log = None
    removed_log_id = None
    if watched:
        created_log = repository.mark_episode_watched(db, current_user.id, episode_id, is_historic=is_historic)
    else:
        removed_log_id = repository.mark_episode_unwatched(db, current_user.id, episode_id)

    _sync_series_status(db, current_user.id, tmdb_ep.series_tmdb_id)

    from backend.domains.trackers.models import UserEpisodeLog, TVQuote
    logs_stmt = sqlalchemy.select(UserEpisodeLog).where(UserEpisodeLog.user_id == current_user.id, UserEpisodeLog.episode_id == episode_id).order_by(UserEpisodeLog.watched_at.desc().nullslast(), UserEpisodeLog.id.desc())
    user_logs = list(db.execute(logs_stmt).scalars().all())

    quotes_stmt = sqlalchemy.select(TVQuote).where(TVQuote.user_id == current_user.id, TVQuote.episode_id == episode_id).order_by(TVQuote.created_at.desc())
    user_quotes = list(db.execute(quotes_stmt).scalars().all())

    base_resp = _build_episode_response(tmdb_ep, user_logs, user_quotes, db=db)
    return diary_service.build_canonical_episode_mutation_response(
        db,
        current_user,
        base_resp,
        created_or_updated_log=created_log,
        removed_log_id=removed_log_id,
    )

def mark_all_episodes_watched(db: Session, current_user: User, tmdb_series_id: int, is_historic: bool = False):
    tracking = repository.get_user_series_tracking(db, tmdb_series_id, current_user.id)
    if not tracking:
        tracking = repository.create_user_series_tracking(db, tmdb_series_id, current_user.id, status="watching")
        
    repository.mark_all_episodes_watched(db, current_user.id, tmdb_series_id, is_historic=is_historic)
    _sync_series_status(db, current_user.id, tmdb_series_id)
    return {"status": "success"}

def update_episode_notes(db: Session, current_user: User, episode_id: int, notes: str | None, review_visibility: str | None = None, rating: int | None = None, watched_at_str: str | None = None) -> TVEpisodeResponse:
    import sqlalchemy
    from datetime import datetime, timezone
    from backend.domains.trackers.models import UserEpisodeLog, TVQuote
    stmt = sqlalchemy.select(TMDBEpisode).where(TMDBEpisode.id == episode_id)
    tmdb_ep = db.execute(stmt).scalar_one_or_none()
    if not tmdb_ep:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Episodio non trovato.")
        
    # Trova l'ultimo log, o ne crea uno se non esiste
    latest_log_stmt = sqlalchemy.select(UserEpisodeLog).where(UserEpisodeLog.user_id == current_user.id, UserEpisodeLog.episode_id == episode_id).order_by(UserEpisodeLog.watched_at.desc()).limit(1)
    latest_log = db.execute(latest_log_stmt).scalar_one_or_none()
    
    if not latest_log:
        latest_log = repository.mark_episode_watched(db, current_user.id, episode_id)
        
    if notes is not None:
        latest_log.notes = notes
    if rating is not None:
        latest_log.rating = rating
    if watched_at_str is not None:
        try:
            parsed_date = datetime.strptime(watched_at_str, "%Y-%m-%d").replace(tzinfo=timezone.utc)
            latest_log.watched_at = parsed_date
        except Exception:
            pass

    tmdb_ep = db.execute(sqlalchemy.select(TMDBEpisode).where(TMDBEpisode.id == episode_id)).scalar_one_or_none()
    if tmdb_ep:
        _sync_series_status(db, current_user.id, tmdb_ep.series_tmdb_id)
    if review_visibility is not None:
        latest_log.review_visibility = review_visibility
    db.commit()
    db.refresh(latest_log)
    
    # Ricarica tutti i log e quotes per la response
    logs_stmt = sqlalchemy.select(UserEpisodeLog).where(UserEpisodeLog.user_id == current_user.id, UserEpisodeLog.episode_id == episode_id).order_by(UserEpisodeLog.watched_at.desc())
    user_logs = list(db.execute(logs_stmt).scalars().all())
    
    quotes_stmt = sqlalchemy.select(TVQuote).where(TVQuote.user_id == current_user.id, TVQuote.episode_id == episode_id).order_by(TVQuote.created_at.desc())
    user_quotes = list(db.execute(quotes_stmt).scalars().all())
    
    from backend.domains.trackers import diary_service
    base_resp = _build_episode_response(tmdb_ep, user_logs, user_quotes, db=db)
    return diary_service.build_canonical_episode_mutation_response(
        db,
        current_user,
        base_resp,
        created_or_updated_log=latest_log,
    )


ROME_TZ = ZoneInfo("Europe/Rome")


def resolve_episode_watched_at(
    value: datetime | date | None,
    *,
    is_new: bool,
    existing_watched_at: datetime | None = None,
) -> datetime | None:
    """Risolve watched_at preservando la cristallizzazione e 00:00 UTC sui cambi data manuali."""
    if value is None:
        return None
    if isinstance(value, datetime):
        return (
            value.astimezone(timezone.utc)
            if value.tzinfo is not None
            else value.replace(tzinfo=timezone.utc)
        )
    if not is_new and existing_watched_at is not None:
        existing_utc = (
            existing_watched_at.astimezone(timezone.utc)
            if existing_watched_at.tzinfo is not None
            else existing_watched_at.replace(tzinfo=timezone.utc)
        )
        if existing_utc.astimezone(ROME_TZ).date() == value:
            return existing_watched_at
    if is_new and value == datetime.now(ROME_TZ).date():
        return datetime.now(timezone.utc)
    return datetime.combine(value, datetime.min.time(), tzinfo=timezone.utc)


def add_episode_log(db: Session, current_user: User, episode_id: int, notes: str | None, review_visibility: str | None = None, rating: int | None = None, watched_at_date: datetime | date | None = None, viewing_platform_name: str | None = None) -> TVEpisodeResponse:
    import sqlalchemy
    from datetime import datetime, timezone
    from backend.domains.trackers.models import UserEpisodeLog, TMDBEpisode, TVQuote
    from fastapi import HTTPException, status
    
    stmt = sqlalchemy.select(TMDBEpisode).where(TMDBEpisode.id == episode_id)
    tmdb_ep = db.execute(stmt).scalar_one_or_none()
    if not tmdb_ep:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Episodio non trovato.")
        
    watched_dt = resolve_episode_watched_at(watched_at_date, is_new=True)

    platform_id = None
    if viewing_platform_name and viewing_platform_name.strip():
        platform_id = _get_or_create_tv_platform(db, current_user.id, viewing_platform_name)
        
    new_log = UserEpisodeLog(
        user_id=current_user.id,
        episode_id=episode_id,
        rating=rating,
        notes=notes,
        review_visibility=review_visibility or "friends_only",
        viewing_platform_id=platform_id,
        watched_at=watched_dt
    )
    db.add(new_log)
    db.commit()
    _sync_series_status(db, current_user.id, tmdb_ep.series_tmdb_id)
    
    # Ricarica e restituisci l'episodio
    logs_stmt = sqlalchemy.select(UserEpisodeLog).where(UserEpisodeLog.user_id == current_user.id, UserEpisodeLog.episode_id == episode_id).order_by(UserEpisodeLog.watched_at.desc().nullslast(), UserEpisodeLog.id.desc())
    user_logs = list(db.execute(logs_stmt).scalars().all())
    quotes_stmt = sqlalchemy.select(TVQuote).where(TVQuote.user_id == current_user.id, TVQuote.episode_id == episode_id).order_by(TVQuote.created_at.desc())
    user_quotes = list(db.execute(quotes_stmt).scalars().all())
    from backend.domains.trackers import diary_service
    base_resp = _build_episode_response(tmdb_ep, user_logs, user_quotes, db=db)
    return diary_service.build_canonical_episode_mutation_response(
        db,
        current_user,
        base_resp,
        created_or_updated_log=new_log,
    )

def update_episode_log(
    db: Session,
    current_user: User,
    log_id: int,
    notes: str | None,
    review_visibility: str | None = None,
    rating: int | None = None,
    watched_at_date: datetime | date | None = None,
    viewing_platform_name: str | None = None,
    update_watched_at: bool = True,
) -> TVEpisodeResponse:
    import sqlalchemy
    from datetime import datetime, timezone
    from backend.domains.trackers.models import UserEpisodeLog, TMDBEpisode, TVQuote
    from fastapi import HTTPException, status

    if log_id <= 0 or log_id > 2_147_483_647:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Recensione non trovata.")

    stmt = sqlalchemy.select(UserEpisodeLog).where(UserEpisodeLog.id == log_id, UserEpisodeLog.user_id == current_user.id)
    log = db.execute(stmt).scalar_one_or_none()
    if not log:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Recensione non trovata.")
        
    log.notes = notes
    log.rating = rating
    if review_visibility:
        log.review_visibility = review_visibility
    if update_watched_at:
        log.watched_at = resolve_episode_watched_at(
            watched_at_date,
            is_new=False,
            existing_watched_at=log.watched_at,
        )

    # Gestione piattaforma: '' = rimuovi, stringa non vuota = imposta, None = non toccare
    if viewing_platform_name is not None:
        if viewing_platform_name.strip():
            log.viewing_platform_id = _get_or_create_tv_platform(db, current_user.id, viewing_platform_name)
        else:
            log.viewing_platform_id = None
        
    db.commit()
    
    # Ricarica e restituisci
    ep_stmt = sqlalchemy.select(TMDBEpisode).where(TMDBEpisode.id == log.episode_id)
    tmdb_ep = db.execute(ep_stmt).scalar_one_or_none()
    if tmdb_ep:
        _sync_series_status(db, current_user.id, tmdb_ep.series_tmdb_id)

    logs_stmt = sqlalchemy.select(UserEpisodeLog).where(UserEpisodeLog.user_id == current_user.id, UserEpisodeLog.episode_id == log.episode_id).order_by(UserEpisodeLog.watched_at.desc().nullslast(), UserEpisodeLog.id.desc())
    user_logs = list(db.execute(logs_stmt).scalars().all())
    quotes_stmt = sqlalchemy.select(TVQuote).where(TVQuote.user_id == current_user.id, TVQuote.episode_id == log.episode_id).order_by(TVQuote.created_at.desc())
    user_quotes = list(db.execute(quotes_stmt).scalars().all())
    from backend.domains.trackers import diary_service
    base_resp = _build_episode_response(tmdb_ep, user_logs, user_quotes, db=db)
    return diary_service.build_canonical_episode_mutation_response(
        db,
        current_user,
        base_resp,
        created_or_updated_log=log if log.watched_at is not None else None,
        removed_log_id=log.id if log.watched_at is None else None,
    )

def delete_episode_log(db: Session, current_user: User, log_id: int) -> TVEpisodeResponse:
    import sqlalchemy
    from backend.domains.trackers.models import UserEpisodeLog, TMDBEpisode, TVQuote
    from fastapi import HTTPException, status

    if log_id <= 0 or log_id > 2_147_483_647:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Recensione non trovata.")

    stmt = sqlalchemy.select(UserEpisodeLog).where(UserEpisodeLog.id == log_id, UserEpisodeLog.user_id == current_user.id)
    log = db.execute(stmt).scalar_one_or_none()
    if not log:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Recensione non trovata.")
        
    episode_id = log.episode_id
    db.delete(log)
    db.commit()
    
    ep_stmt = sqlalchemy.select(TMDBEpisode).where(TMDBEpisode.id == episode_id)
    tmdb_ep = db.execute(ep_stmt).scalar_one_or_none()
    if tmdb_ep:
        _sync_series_status(db, current_user.id, tmdb_ep.series_tmdb_id)
    
    logs_stmt = sqlalchemy.select(UserEpisodeLog).where(UserEpisodeLog.user_id == current_user.id, UserEpisodeLog.episode_id == episode_id).order_by(UserEpisodeLog.watched_at.desc())
    user_logs = list(db.execute(logs_stmt).scalars().all())
    quotes_stmt = sqlalchemy.select(TVQuote).where(TVQuote.user_id == current_user.id, TVQuote.episode_id == episode_id).order_by(TVQuote.created_at.desc())
    user_quotes = list(db.execute(quotes_stmt).scalars().all())
    from backend.domains.trackers import diary_service
    base_resp = _build_episode_response(tmdb_ep, user_logs, user_quotes, db=db)
    return diary_service.build_canonical_episode_mutation_response(
        db,
        current_user,
        base_resp,
        removed_log_id=log_id,
    )

def add_quote(db: Session, current_user: User, episode_id: int, quote_text: str) -> TVQuoteResponse:
    from backend.domains.trackers.models import TVQuote
    from backend.domains.trackers.schemas import TVQuoteResponse
    quote = TVQuote(user_id=current_user.id, episode_id=episode_id, quote_text=quote_text)
    db.add(quote)
    db.commit()
    db.refresh(quote)
    return TVQuoteResponse.model_validate(quote)

def update_quote(db: Session, current_user: User, quote_id: int, quote_text: str):
    import sqlalchemy
    from backend.domains.trackers.models import TVQuote
    from backend.domains.trackers.schemas import TVQuoteResponse
    from fastapi import HTTPException, status
    stmt = sqlalchemy.select(TVQuote).where(TVQuote.id == quote_id, TVQuote.user_id == current_user.id)
    quote = db.execute(stmt).scalar_one_or_none()
    if not quote:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Citazione non trovata.")
    quote.quote_text = quote_text
    db.commit()
    db.refresh(quote)
    return TVQuoteResponse.model_validate(quote)

def delete_quote(db: Session, current_user: User, quote_id: int) -> None:
    import sqlalchemy
    from backend.domains.trackers.models import TVQuote
    stmt = sqlalchemy.select(TVQuote).where(TVQuote.id == quote_id, TVQuote.user_id == current_user.id)
    quote = db.execute(stmt).scalar_one_or_none()
    if not quote:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Citazione non trovata.")
    db.delete(quote)
    db.commit()

def get_upcoming_episodes(
    db: Session,
    current_user: User,
    start_date=None,
    end_date=None,
    before_date=None,
    after_date=None,
    limit: Optional[int] = None
) -> List[UpcomingEpisodeResponse]:
    from backend.domains.trackers.schemas import UpcomingEpisodeResponse
    results = repository.get_upcoming_episodes(
        db,
        current_user.id,
        start_date=start_date,
        end_date=end_date,
        before_date=before_date,
        after_date=after_date,
        limit=limit
    )
    return [
        UpcomingEpisodeResponse(
            episode_id=ep.id,
            series_tmdb_id=s.tmdb_id,
            series_title=s.title,
            series_poster_path=custom_poster_path or s.poster_path,
            series_backdrop_path=s.backdrop_path,
            season_number=ep.season_number,
            episode_number=ep.episode_number,
            episode_title=ep.title,
            episode_overview=ep.overview,
            episode_still_path=ep.still_path,
            air_date=ep.air_date,
            is_watched=bool(is_watched)
        )
        for ep, s, is_watched, custom_poster_path in results
    ]

def get_user_quotes(db: Session, current_user: User) -> List[TVQuoteExtendedResponse]:
    from backend.domains.trackers.schemas import TVQuoteExtendedResponse
    results = repository.get_user_quotes_extended(db, current_user.id)
    return [
        TVQuoteExtendedResponse(
            id=q.id,
            episode_id=q.episode_id,
            quote_text=q.quote_text,
            created_at=q.created_at,
            series_title=s.title,
            season_number=ep.season_number,
            episode_number=ep.episode_number,
            series_poster_path=s.poster_path
        )
        for q, ep, s in results
    ]


def get_dashboard_stats(
    db: Session,
    current_user: User,
    *,
    now_utc: Optional[datetime] = None,
) -> TVDashboardStats:
    from backend.domains.trackers.schemas import TVDashboardStats
    stats = repository.get_dashboard_stats(db, current_user.id, now_utc=now_utc)
    return TVDashboardStats(
        episodes_watched_this_year=stats["ep_count"],
        series_completed_this_year=stats["series_comp"],
        total_series_tracked=stats["total_series"],
        last_added_series=stats["last_added"],
        last_watched_episode=stats["last_ep"],
        last_completed_series=stats["last_completed"]
    )

from backend.domains.trackers.schemas import MediaListCreate, MediaListUpdate, MediaListResponse, MediaListItemCreate, MediaListItemResponse, MediaListItemUpdate, TMDBSeriesSimpleResponse, TMDBMovieSimpleResponse, BookSimpleResponse
from backend.domains.trackers.models import MediaList, MediaListItem

def get_user_media_lists(db: Session, current_user: User) -> List[MediaListResponse]:
    lists = repository.get_media_lists(db, current_user.id)
    return [_build_media_list_response(l) for l in lists]

def get_media_list(db: Session, current_user: User, list_id: int) -> MediaListResponse:
    lst = repository.get_media_list(db, list_id, current_user.id)
    if not lst:
        raise HTTPException(status_code=404, detail="Lista non trovata")
    return _build_media_list_response(lst)

def create_media_list(db: Session, current_user: User, payload: MediaListCreate) -> MediaListResponse:
    lst = MediaList(
        user_id=current_user.id,
        name=payload.name,
        description=payload.description,
        visibility=payload.visibility
    )
    lst = repository.create_media_list(db, lst)
    return _build_media_list_response(lst)

def update_media_list(db: Session, current_user: User, list_id: int, payload: MediaListUpdate) -> MediaListResponse:
    lst = repository.get_media_list(db, list_id, current_user.id)
    if not lst:
        raise HTTPException(status_code=404, detail="Lista non trovata")
    if payload.name is not None:
        lst.name = payload.name
    if payload.description is not None:
        lst.description = payload.description
    if payload.visibility is not None:
        lst.visibility = payload.visibility
    lst = repository.update_media_list(db, lst)
    return _build_media_list_response(lst)

def delete_media_list(db: Session, current_user: User, list_id: int) -> None:
    lst = repository.get_media_list(db, list_id, current_user.id)
    if not lst:
        raise HTTPException(status_code=404, detail="Lista non trovata")
    repository.delete_media_list(db, lst)

async def add_item_to_media_list(db: Session, current_user: User, list_id: int, payload: MediaListItemCreate) -> MediaListItemResponse:
    lst = repository.get_media_list(db, list_id, current_user.id)
    if not lst:
        raise HTTPException(status_code=404, detail="Lista non trovata")

    media_type = payload.media_type or (
        "book" if payload.book_id else ("movie" if payload.movie_tmdb_id else "tv")
    )

    # Se aggiungiamo una Serie TV, assicurati che esista nel catalogo locale
    if payload.series_tmdb_id and media_type == "tv":
        series = repository.get_tmdb_series(db, payload.series_tmdb_id)
        if not series:
            await sync_tmdb_series_lazy(db, payload.series_tmdb_id)

        # Evita duplicati della stessa serie nella lista
        existing = next((x for x in lst.items if x.series_tmdb_id == payload.series_tmdb_id and x.media_type == "tv"), None)
        if existing:
            return _build_media_list_item_response(existing)

    # Se aggiungiamo un Film, assicurati che esista nel catalogo locale
    if payload.movie_tmdb_id and media_type == "movie":
        from backend.domains.trackers.movie_service import sync_tmdb_movie_metadata
        from backend.domains.trackers.movie_repository import get_tmdb_movie
        movie = get_tmdb_movie(db, payload.movie_tmdb_id)
        if not movie:
            await sync_tmdb_movie_metadata(db, payload.movie_tmdb_id)

        # Evita duplicati dello stesso film nella lista
        existing = next((x for x in lst.items if x.movie_tmdb_id == payload.movie_tmdb_id and x.media_type == "movie"), None)
        if existing:
            return _build_media_list_item_response(existing)

    # Se aggiungiamo un Libro, verifica esistenza nel catalogo locale ed evita duplicati
    if payload.book_id and media_type == "book":
        from backend.domains.trackers.book_repository import get_book_catalog
        book = get_book_catalog(db, payload.book_id)
        if not book:
            raise HTTPException(status_code=404, detail="Libro non trovato nel catalogo")
        existing = next((x for x in lst.items if x.book_id == payload.book_id and x.media_type == "book"), None)
        if existing:
            return _build_media_list_item_response(existing)

    item = MediaListItem(
        list_id=list_id,
        series_tmdb_id=payload.series_tmdb_id if media_type == "tv" else None,
        movie_tmdb_id=payload.movie_tmdb_id if media_type == "movie" else None,
        book_id=payload.book_id if media_type == "book" else None,
        media_type=media_type,
        sort_order=payload.sort_order or 0,
    )
    item = repository.add_item_to_media_list(db, item)
    lst = repository.get_media_list(db, list_id, current_user.id)
    added = next((x for x in lst.items if x.id == item.id), item)
    return _build_media_list_item_response(added)

def remove_item_from_media_list(db: Session, current_user: User, list_id: int, item_id: int) -> None:
    lst = repository.get_media_list(db, list_id, current_user.id)
    if not lst:
        raise HTTPException(status_code=404, detail="Lista non trovata")
    item = repository.get_media_list_item(db, item_id)
    if not item or item.list_id != lst.id:
        raise HTTPException(status_code=404, detail="Elemento non trovato")
    repository.delete_item_from_media_list(db, item)

def _build_media_list_item_response(item: MediaListItem) -> MediaListItemResponse:
    series_resp = None
    if item.series:
        series_resp = TMDBSeriesSimpleResponse(
            tmdb_id=item.series.tmdb_id,
            title=item.series.title,
            poster_path=item.series.poster_path,
            backdrop_path=item.series.backdrop_path,
            genres=item.series.genres
        )

    movie_resp = None
    if item.movie:
        movie_resp = TMDBMovieSimpleResponse(
            tmdb_id=item.movie.tmdb_id,
            title=item.movie.title,
            poster_path=item.movie.poster_path,
            backdrop_path=item.movie.backdrop_path,
            release_date=item.movie.release_date,
            genres=item.movie.genres
        )

    book_resp = None
    if item.book:
        book_resp = BookSimpleResponse(
            id=item.book.id,
            title=item.book.title,
            poster_path=item.book.cover_url,
            cover_url=item.book.cover_url,
            authors_text=item.book.authors_text,
            published_year=item.book.published_year,
            genres=item.book.genres,
        )

    return MediaListItemResponse(
        id=item.id,
        list_id=item.list_id,
        series_tmdb_id=item.series_tmdb_id,
        movie_tmdb_id=item.movie_tmdb_id,
        book_id=item.book_id,
        media_type=item.media_type or ("book" if item.book_id else ("movie" if item.movie_tmdb_id else "tv")),
        sort_order=item.sort_order,
        added_at=item.added_at,
        series=series_resp,
        movie=movie_resp,
        book=book_resp,
    )

def _build_media_list_response(lst: MediaList) -> MediaListResponse:
    items = sorted([_build_media_list_item_response(i) for i in lst.items], key=lambda x: x.sort_order)
    return MediaListResponse(
        id=lst.id,
        user_id=lst.user_id,
        name=lst.name,
        description=lst.description,
        visibility=lst.visibility,
        created_at=lst.created_at,
        updated_at=lst.updated_at,
        items=items
    )

def get_friends_series_logs(db: Session, current_user: User, tmdb_id: int):
    return repository.get_friends_series_logs(db, current_user.id, tmdb_id)

def get_friends_episode_logs(db: Session, current_user: User, episode_id: int):
    return repository.get_friends_episode_logs(db, current_user.id, episode_id)












def _get_or_create_tv_platform(db: Session, user_id: int, platform_name: str) -> int:
    from backend.domains.trackers.models import UserTVPlatform
    import sqlalchemy
    platform_name = platform_name.strip()
    platform = db.execute(sqlalchemy.select(UserTVPlatform).where(UserTVPlatform.user_id == user_id, UserTVPlatform.name.ilike(platform_name))).scalar_one_or_none()
    if platform:
        return platform.id
    
    new_platform = UserTVPlatform(user_id=user_id, name=platform_name)
    db.add(new_platform)
    db.commit()
    return new_platform.id

def add_series_log(db, current_user, tmdb_id, payload):
    import sqlalchemy
    from backend.domains.trackers.models import UserSeriesLog
    from backend.domains.trackers import review_tag_service
    from datetime import datetime, timezone

    tag_ids = getattr(payload, "tag_ids", None)
    if tag_ids is not None:
        review_tag_service.validate_media_tag_ids(db, current_user.id, tag_ids)

    # Ensure tracking exists
    tracking = repository.get_user_series_tracking(db, tmdb_id, current_user.id)
    if not tracking:
        from backend.domains.trackers.router import TVSeriesCreate
        tracking = create_series(db, current_user, TVSeriesCreate(tmdb_id=tmdb_id))
        
    log = UserSeriesLog(
        user_id=current_user.id,
        series_tmdb_id=tmdb_id,
        rating=payload.rating,
        notes=payload.notes,
        review_visibility=payload.review_visibility or "friends_only",
        updated_at=payload.watched_at or datetime.now(timezone.utc)
    )
    db.add(log)
    db.commit()
    db.refresh(log)

    if tag_ids is not None:
        review_tag_service.sync_review_tags(
            db, current_user.id, tag_ids, series_log_id=log.id
        )

    db.expire_all() # Force fresh fetch, don't detach users
    
    # Reload tracking
    tracking = repository.get_user_series_tracking(db, tmdb_id, current_user.id)
    return _build_series_response(tracking, db, current_user)

def update_series_log(db, current_user, log_id, payload):
    import sqlalchemy
    from fastapi import HTTPException, status
    from backend.domains.trackers.models import UserSeriesLog
    from backend.domains.trackers import review_tag_service

    if log_id <= 0 or log_id > 2_147_483_647:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Log non trovato")

    log = db.execute(sqlalchemy.select(UserSeriesLog).where(UserSeriesLog.id == log_id, UserSeriesLog.user_id == current_user.id)).scalar_one_or_none()
    if not log:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Log non trovato")

    tag_ids = getattr(payload, "tag_ids", None)
    if tag_ids is not None:
        review_tag_service.validate_media_tag_ids(db, current_user.id, tag_ids)

    if getattr(payload, "rating", None) is not None:
        log.rating = payload.rating
    if getattr(payload, "notes", None) is not None:
        log.notes = payload.notes
    if getattr(payload, "review_visibility", None) is not None:
        log.review_visibility = payload.review_visibility
        
    if getattr(payload, "watched_at", None) is not None:
        log.updated_at = payload.watched_at
        
    series_tmdb_id = log.series_tmdb_id
    db.commit()

    if tag_ids is not None:
        review_tag_service.sync_review_tags(
            db, current_user.id, tag_ids, series_log_id=log.id
        )

    db.expire_all() # Force fresh fetch, don't detach users
    tracking = repository.get_user_series_tracking(db, series_tmdb_id, current_user.id)
    return _build_series_response(tracking, db, current_user)

def delete_series_log(db, current_user, log_id):
    import sqlalchemy
    from backend.domains.trackers.models import UserSeriesLog
    from fastapi import HTTPException, status

    if log_id <= 0 or log_id > 2_147_483_647:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Log non trovato")

    log = db.execute(sqlalchemy.select(UserSeriesLog).where(UserSeriesLog.id == log_id, UserSeriesLog.user_id == current_user.id)).scalar_one_or_none()
    if not log:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Log non trovato")
        
    tmdb_id = log.series_tmdb_id
    db.delete(log)
    db.commit()
    
    tracking = repository.get_user_series_tracking(db, tmdb_id, current_user.id)
    return _build_series_response(tracking, db, current_user)

def get_full_stats(
    db: Session,
    current_user: User,
    start_date: Optional[date] = None,
    end_date: Optional[date] = None,
    *,
    now_utc: Optional[datetime] = None,
):
    """Delega al servizio SQL O(1) (`series_stats_service.get_full_stats`, v15.9.12 — TRACKERS-066)."""
    from backend.domains.trackers import series_stats_service

    return series_stats_service.get_full_stats(
        db,
        current_user,
        start_date=start_date,
        end_date=end_date,
        now_utc=now_utc,
    )


async def get_tmdb_genres(db: Optional[Session] = None) -> dict:
    async def _fetch() -> dict:
        url = f"{TMDB_BASE_URL}/genre/tv/list"
        params = {"language": "it-IT"}
        async with httpx.AsyncClient(timeout=TMDB_TIMEOUT) as client:
            response = await client.get(url, headers=get_tmdb_headers(), params=params)
        if response.status_code != 200:
            raise RuntimeError(f"TMDB /genre/tv/list HTTP {response.status_code}")
        payload = response.json()
        if not isinstance(payload, dict) or not isinstance(payload.get("genres"), list):
            raise RuntimeError("Formato generi serie TMDB non valido")
        return payload

    return await get_cached_tmdb_static_catalog(
        cache_name="tv_genres",
        fetcher=_fetch,
        empty_fallback={"genres": []},
        db=db,
    )


async def get_tmdb_providers(db: Optional[Session] = None) -> dict:
    async def _fetch() -> dict:
        url = f"{TMDB_BASE_URL}/watch/providers/tv"
        params = {"language": "it-IT", "watch_region": "IT"}
        async with httpx.AsyncClient(timeout=TMDB_TIMEOUT) as client:
            response = await client.get(url, headers=get_tmdb_headers(), params=params)
        if response.status_code != 200:
            raise RuntimeError(f"TMDB /watch/providers/tv HTTP {response.status_code}")
        payload = response.json()
        if not isinstance(payload, dict) or not isinstance(payload.get("results"), list):
            raise RuntimeError("Formato provider serie TMDB non valido")
        return payload

    return await get_cached_tmdb_static_catalog(
        cache_name="tv_providers_it",
        fetcher=_fetch,
        empty_fallback={"results": []},
        db=db,
    )

async def discover_tmdb_series(
    with_genres: Optional[str] = None,
    without_genres: Optional[str] = None,
    with_networks: Optional[str] = None,
    with_status: Optional[str] = None,
    first_air_date_year: Optional[str] = None,
    sort_by: Optional[str] = None,
    page: int = 1,
    with_people: Optional[str] = None,
    people_mode: Optional[str] = "AND",
    db: Optional[Session] = None,
) -> TMDBPaginatedSearch:
    from backend.domains.trackers import people_service

    if people_service.parse_people_tokens(with_people):
        items, virtual_pages, approx_total, resolved_people = await people_service.search_or_discover_media_by_people(
            media_type="tv",
            with_people=with_people or "",
            people_mode=people_mode,
            query=None,
            page=page,
            with_genres=with_genres,
            without_genres=without_genres,
            with_watch_providers=with_networks,
            with_status=with_status,
            year=first_air_date_year,
            sort_by=sort_by,
            db=db,
        )
        results = [TMDBSeriesSearchResult(**item) for item in items]
        return TMDBPaginatedSearch(
            page=page,
            results=results,
            total_pages=virtual_pages,
            total_results=approx_total,
            resolved_people=resolved_people,
        )

    from backend.domains.trackers.tmdb_filter_utils import (
        execute_tmdb_discover_variants,
        map_tv_statuses_for_discover,
        normalize_tmdb_sort_by,
    )

    url = f"{TMDB_BASE_URL}/discover/tv"
    tmdb_sort = normalize_tmdb_sort_by(sort_by, "tv")
    base_params: dict[str, str] = {
        "include_adult": "false",
        "language": "it-IT",
        "page": str(page),
        "sort_by": tmdb_sort,
        "watch_region": "IT",
    }
    if with_genres and with_genres != "all":
        base_params["with_genres"] = with_genres
    if without_genres and without_genres != "all":
        base_params["without_genres"] = without_genres
    if with_networks and with_networks != "all":
        base_params["with_watch_providers"] = with_networks

    status_codes, include_miniseries = map_tv_statuses_for_discover(with_status)
    extra_variants: list[dict[str, str]] = []
    if status_codes:
        extra_variants.append({"with_status": status_codes})
    if include_miniseries:
        extra_variants.append({"with_type": "2"})

    try:
        merged_raw, max_pages, total_res = await execute_tmdb_discover_variants(
            url=url,
            headers=get_tmdb_headers(),
            base_params=base_params,
            year_raw=first_air_date_year,
            year_param_name="first_air_date_year",
            date_range_prefix="first_air_date",
            extra_variants=extra_variants,
            tmdb_sort=tmdb_sort,
            title_field="name",
            date_field="first_air_date",
        )
    except httpx.HTTPError as exc:
        raise_tmdb_unavailable(exc, "esplora serie")
    except RuntimeError:
        raise HTTPException(status_code=502, detail="Errore da TMDB API")

    results = [TMDBSeriesSearchResult(**item) for item in merged_raw]
    return TMDBPaginatedSearch(
        page=page,
        results=results,
        total_pages=max_pages,
        total_results=total_res,
    )


# --- Series Match Session Logic ---
from datetime import timedelta
import sqlalchemy
from backend.domains.trackers import models, schemas
from backend.domains.notifications.service import create_system_interaction
from backend.domains.social.permissions import get_accepted_friend_ids, is_blocked_between
from backend.domains.users.models import User


def _assert_owned_media_list(db: Session, user_id: int, media_list_id: Optional[int]) -> None:
    if media_list_id is None:
        return
    owned = db.execute(
        sqlalchemy.select(models.MediaList.id).where(
            models.MediaList.id == media_list_id,
            models.MediaList.user_id == user_id,
        )
    ).scalar_one_or_none()
    if owned is None:
        raise HTTPException(status_code=404, detail="Lista media non trovata.")


def create_series_match_session(
    db: Session,
    user_id: int,
    data: schemas.SeriesMatchSessionCreate
) -> models.SeriesMatchSession:
    # Validate input
    unique_friend_ids = list(dict.fromkeys(data.friend_ids or []))
    if not unique_friend_ids:
        raise HTTPException(status_code=400, detail="Devi invitare almeno un amico.")
    if user_id in unique_friend_ids:
        raise HTTPException(status_code=400, detail="Non puoi invitare te stesso a un incrocio liste.")
    if not data.media_list_id and not data.use_entire_catalog:
        raise HTTPException(status_code=400, detail="Devi selezionare una lista o l'intero catalogo.")

    _assert_owned_media_list(db, user_id, data.media_list_id)

    accepted_ids = get_accepted_friend_ids(db, user_id, unique_friend_ids)
    if len(accepted_ids) != len(unique_friend_ids):
        raise HTTPException(
            status_code=403,
            detail="Puoi invitare all'incrocio liste solo i tuoi amici.",
        )

    initiator_username = (
        db.execute(sqlalchemy.select(User.username).where(User.id == user_id)).scalar_one_or_none()
        or "Un amico"
    )

    # Create session
    new_session = models.SeriesMatchSession(
        initiator_id=user_id,
        status="pending"
    )
    db.add(new_session)
    db.flush()

    # Add initiator as participant
    initiator_participant = models.SeriesMatchParticipant(
        session_id=new_session.id,
        user_id=user_id,
        media_list_id=data.media_list_id,
        use_entire_catalog=data.use_entire_catalog,
        status="joined",
        joined_at=datetime.now(timezone.utc)
    )
    db.add(initiator_participant)

    # Add friends as invited
    for friend_id in unique_friend_ids:
        friend_participant = models.SeriesMatchParticipant(
            session_id=new_session.id,
            user_id=friend_id,
            status="invited"
        )
        db.add(friend_participant)

    db.commit()
    db.refresh(new_session)

    # Send system notifications to invited friends (via internal helper, non POST /interactions)
    system_user = db.execute(sqlalchemy.select(User).where(User.username == "System")).scalar_one_or_none()
    system_author_id = system_user.id if system_user else None
    for friend_id in unique_friend_ids:
        create_system_interaction(
            db=db,
            interaction_type="SYSTEM_ALERT",
            author_id=system_author_id,
            recipient_id=friend_id,
            reference_id=new_session.id,
            content=f"Sei stato invitato a un incrocio di liste TV da {initiator_username}! Clicca qui per unirti: /trackers/series/match/{new_session.id}",
        )

    db.refresh(new_session)
    return new_session

def join_series_match_session(
    db: Session,
    user_id: int,
    session_id: int,
    data: schemas.SeriesMatchJoin
) -> models.SeriesMatchSession:
    if not data.media_list_id and not data.use_entire_catalog:
        raise HTTPException(status_code=400, detail="Devi selezionare una lista o l'intero catalogo.")

    _assert_owned_media_list(db, user_id, data.media_list_id)

    stmt = sqlalchemy.select(models.SeriesMatchParticipant).where(
        models.SeriesMatchParticipant.session_id == session_id,
        models.SeriesMatchParticipant.user_id == user_id
    )
    participant = db.execute(stmt).scalar_one_or_none()

    if not participant:
        raise HTTPException(status_code=404, detail="Non sei stato invitato a questa sessione.")

    if participant.status != "invited":
        raise HTTPException(status_code=400, detail="Hai già risposto a questo invito.")

    match_session = db.execute(
        sqlalchemy.select(models.SeriesMatchSession).where(models.SeriesMatchSession.id == session_id)
    ).scalar_one()

    if is_blocked_between(db, user_id, match_session.initiator_id):
        raise HTTPException(status_code=403, detail="Non puoi partecipare a questa sessione.")

    participant.media_list_id = data.media_list_id
    participant.use_entire_catalog = data.use_entire_catalog
    participant.status = "joined"
    participant.joined_at = datetime.now(timezone.utc)

    # Check if all participants have joined
    all_stmt = sqlalchemy.select(models.SeriesMatchParticipant).where(
        models.SeriesMatchParticipant.session_id == session_id
    )
    all_participants = db.execute(all_stmt).scalars().all()

    all_joined = all(p.status == "joined" for p in all_participants)

    if all_joined:
        match_session.status = "completed"
        match_session.expires_at = datetime.now(timezone.utc) + timedelta(hours=24)

    db.commit()

    if all_joined:
        system_user = db.execute(sqlalchemy.select(User).where(User.username == "System")).scalar_one_or_none()
        system_author_id = system_user.id if system_user else None
        for p in all_participants:
            create_system_interaction(
                db=db,
                interaction_type="SYSTEM_ALERT",
                author_id=system_author_id,
                recipient_id=p.user_id,
                reference_id=session_id,
                content=f"L'incrocio liste è pronto! Scopri i risultati: /trackers/series/match/{session_id}/results",
            )

    db.refresh(match_session)
    return match_session

def decline_series_match_session(
    db: Session,
    user_id: int,
    session_id: int
):
    stmt = sqlalchemy.select(models.SeriesMatchParticipant).where(
        models.SeriesMatchParticipant.session_id == session_id,
        models.SeriesMatchParticipant.user_id == user_id
    )
    participant = db.execute(stmt).scalar_one_or_none()

    if not participant:
        raise HTTPException(status_code=404, detail="Non sei stato invitato a questa sessione.")

    participant.status = "declined"

    match_session = db.execute(sqlalchemy.select(models.SeriesMatchSession).where(models.SeriesMatchSession.id == session_id)).scalar_one()
    match_session.status = "cancelled"
    
    db.commit()

def get_series_match_session(
    db: Session,
    user_id: int,
    session_id: int
) -> models.SeriesMatchSession:
    stmt = sqlalchemy.select(models.SeriesMatchSession).options(
        sqlalchemy.orm.joinedload(models.SeriesMatchSession.participants)
    ).where(models.SeriesMatchSession.id == session_id)
    match_session = db.execute(stmt).unique().scalar_one_or_none()

    if not match_session:
        raise HTTPException(status_code=404, detail="Sessione non trovata.")

    is_participant = any(p.user_id == user_id for p in match_session.participants)
    if not is_participant:
        raise HTTPException(status_code=403, detail="Non hai accesso a questa sessione.")

    return match_session

def get_user_match_sessions(
    db: Session,
    user_id: int
) -> List[models.SeriesMatchSession]:
    stmt = sqlalchemy.select(models.SeriesMatchSession).join(models.SeriesMatchParticipant).options(
        sqlalchemy.orm.joinedload(models.SeriesMatchSession.participants)
    ).where(
        models.SeriesMatchParticipant.user_id == user_id,
        models.SeriesMatchSession.expires_at > datetime.now(timezone.utc)
    ).order_by(models.SeriesMatchSession.created_at.desc())
    
    return list(db.execute(stmt).unique().scalars().all())


def calculate_match_results(
    db: Session,
    user_id: int,
    session_id: int
) -> List[schemas.SeriesMatchResult]:
    match_session = get_series_match_session(db, user_id, session_id)
    if match_session.status != "completed":
        raise HTTPException(status_code=400, detail="L'incrocio non è ancora completato.")

    user_tmdb_ids = {} 
    series_info = {} 

    for p in match_session.participants:
        if p.status != "joined":
            continue
            
        tmdb_ids = set()
        if p.use_entire_catalog:
            stmt = sqlalchemy.select(models.UserSeriesTracking, models.TMDBSeries).join(
                models.TMDBSeries, models.UserSeriesTracking.series_tmdb_id == models.TMDBSeries.tmdb_id
            ).where(
                models.UserSeriesTracking.user_id == p.user_id,
                models.UserSeriesTracking.status.in_(["to_watch", "watching"])
            )
            for tracking, series in db.execute(stmt).all():
                tmdb_ids.add(series.tmdb_id)
                if series.tmdb_id not in series_info:
                    series_info[series.tmdb_id] = {"title": series.title, "poster_path": series.poster_path}
        elif p.media_list_id:
            stmt = sqlalchemy.select(models.MediaListItem, models.TMDBSeries).join(
                models.TMDBSeries, models.MediaListItem.series_tmdb_id == models.TMDBSeries.tmdb_id
            ).where(
                models.MediaListItem.list_id == p.media_list_id
            )
            for item, series in db.execute(stmt).all():
                tmdb_ids.add(series.tmdb_id)
                if series.tmdb_id not in series_info:
                    series_info[series.tmdb_id] = {"title": series.title, "poster_path": series.poster_path}
        
        user_tmdb_ids[p.user_id] = tmdb_ids

    if not user_tmdb_ids:
        return []
        
    all_tmdb_ids = set.union(*user_tmdb_ids.values())
    all_results = []
    for tmdb_id in all_tmdb_ids:
        matched_by = [uid for uid, ids in user_tmdb_ids.items() if tmdb_id in ids]
        if len(matched_by) > 1: # We only care about matches with > 1 user. Or maybe all? Let's say len > 1 for matches, or len >= 1 for everything. The prompt said "anche quelli che non hanno corrispondenza".
            all_results.append(schemas.SeriesMatchResult(
                tmdb_id=tmdb_id,
                title=series_info[tmdb_id]["title"],
                poster_path=series_info[tmdb_id]["poster_path"],
                matched_users=matched_by
            ))
        elif len(matched_by) == 1:
            all_results.append(schemas.SeriesMatchResult(
                tmdb_id=tmdb_id,
                title=series_info[tmdb_id]["title"],
                poster_path=series_info[tmdb_id]["poster_path"],
                matched_users=matched_by
            ))

    return all_results
