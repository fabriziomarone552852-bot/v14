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



async def get_tmdb_series_extras(tmdb_id: int, db: Optional[Session] = None) -> dict:
    from backend.domains.trackers import people_service

    url = f"{TMDB_BASE_URL}/tv/{tmdb_id}"
    params = {
        "language": "it-IT",
        "append_to_response": "aggregate_credits,credits,recommendations"
    }

    async with httpx.AsyncClient(timeout=15.0) as client:
        response = await client.get(url, headers=get_tmdb_headers(), params=params)

    if response.status_code == 404:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Serie non trovata su TMDB")
    elif response.status_code != 200:
        raise HTTPException(status_code=status.HTTP_502_BAD_GATEWAY, detail="Errore TMDB")

    data = response.json()
    
    # Estrai il cast principale (primi 10 attori)
    if db is not None:
        existing_series = db.query(TMDBSeries).filter(TMDBSeries.tmdb_id == tmdb_id).first()
        if existing_series is not None and not existing_series.credits_summary:
            summary = people_service.extract_series_credits_summary(data)
            if summary:
                existing_series.credits_summary = summary
                db.commit()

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
            async with httpx.AsyncClient(timeout=15.0) as client_en:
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

    async with httpx.AsyncClient(timeout=15.0) as client:
        response = await client.get(url, headers=get_tmdb_headers(), params=params)

    if response.status_code != 200:
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail="Errore nella comunicazione con TMDB",
        )

    return TMDBPaginatedSearch(**response.json())


async def fetch_tmdb_series_details(tmdb_id: int) -> dict:
    url = f"{TMDB_BASE_URL}/tv/{tmdb_id}"
    params = {"language": "it-IT", "append_to_response": "watch/providers,aggregate_credits"}

    async with httpx.AsyncClient(timeout=15.0) as client:
        response = await client.get(url, headers=get_tmdb_headers(), params=params)

    if response.status_code == 404:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Serie non trovata su TMDB")
    elif response.status_code != 200:
        raise HTTPException(status_code=status.HTTP_502_BAD_GATEWAY, detail="Errore TMDB")

    data = response.json()
    if is_missing_overview(data.get("overview")):
        params_en = {"language": "en-US"}
        async with httpx.AsyncClient(timeout=15.0) as client:
            resp_en = await client.get(url, headers=get_tmdb_headers(), params=params_en)
            if resp_en.status_code == 200:
                data_en = resp_en.json()
                if not is_missing_overview(data_en.get("overview")):
                    data["overview"] = data_en["overview"]

    return data

async def fetch_tmdb_series_providers(tmdb_id: int, db: Optional[Session] = None) -> dict:
    from backend.domains.trackers.movie_service import _extract_italy_watch_providers_from_it_dict

    url = f"{TMDB_BASE_URL}/tv/{tmdb_id}/watch/providers"
    async with httpx.AsyncClient(timeout=15.0) as client:
        response = await client.get(url, headers=get_tmdb_headers())
    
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

async def sync_tmdb_series_metadata_only(db: Session, tmdb_id: int):
    from backend.domains.trackers.movie_service import _extract_italy_watch_providers_from_it_dict

    tmdb_data = await fetch_tmdb_series_details(tmdb_id)
    
    genres_str = ", ".join([g["name"] for g in tmdb_data.get("genres", [])])
    networks_str = ", ".join([n["name"] for n in tmdb_data.get("networks", [])])
    creators_str = ", ".join([c["name"] for c in tmdb_data.get("created_by", [])])

    it_wp = tmdb_data.get("watch/providers", {}).get("results", {}).get("IT", {})
    watch_providers_list = _extract_italy_watch_providers_from_it_dict(it_wp)
    now_utc = datetime.now(timezone.utc)

    from backend.domains.trackers import people_service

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
        last_sync_at=now_utc
    )
    series = repository.upsert_tmdb_series(db, series)
    setattr(
        series,
        "_fallback_episode_runtime",
        extract_series_episode_runtime_fallback(tmdb_data),
    )
    seasons = tmdb_data.get("seasons", [])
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

    async with httpx.AsyncClient(timeout=15.0) as client:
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

async def sync_tmdb_episodes_for_seasons(
    db: Session,
    tmdb_id: int,
    seasons: list,
    fallback_episode_runtime: Optional[int] = None,
):
    season_numbers = [s["season_number"] for s in seasons]
    
    if season_numbers:
        import asyncio
        async def fetch_season(sn: int):
            url = f"{TMDB_BASE_URL}/tv/{tmdb_id}/season/{sn}"
            params = {"language": "it-IT"}
            async with httpx.AsyncClient(timeout=15.0) as client:
                resp = await client.get(url, headers=get_tmdb_headers(), params=params)
                if resp.status_code == 200:
                    data = resp.json().get("episodes", [])
                    needs_en = any(
                        is_missing_overview(ep.get("overview")) or
                        is_generic_episode_title(ep.get("name"), ep.get("episode_number"))
                        for ep in data
                    )
                    if needs_en:
                        resp_en = await client.get(url, headers=get_tmdb_headers(), params={"language": "en-US"})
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
                return []
                
        seasons_data = await asyncio.gather(*[fetch_season(sn) for sn in season_numbers])
        
        episodes_to_upsert = []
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
        logging.error(f"Error in background full sync for {tmdb_id}: {e}")
    finally:
        db.close()


def find_series_ids_needing_runtime_backfill(
    db: Session,
    user_id: int,
    limit: int = 15,
) -> List[int]:
    """
    Trova le serie tracciate dall'utente che hanno episodi regolari senza `runtime`
    e che non sono state sincronizzate nelle ultime 24 ore.
    """
    import sqlalchemy
    cutoff = datetime.now(timezone.utc) - timedelta(hours=24)
    stmt = (
        sqlalchemy.select(UserSeriesTracking.series_tmdb_id)
        .join(TMDBSeries, TMDBSeries.tmdb_id == UserSeriesTracking.series_tmdb_id)
        .join(TMDBEpisode, TMDBEpisode.series_tmdb_id == TMDBSeries.tmdb_id)
        .where(
            UserSeriesTracking.user_id == user_id,
            TMDBEpisode.season_number > 0,
            TMDBEpisode.runtime.is_(None),
            TMDBSeries.last_sync_at < cutoff,
        )
        .distinct()
        .limit(limit)
    )
    return list(db.execute(stmt).scalars().all())


async def background_sync_missing_episode_runtimes(series_tmdb_ids: List[int]) -> None:
    """Popola in background la durata reale degli episodi per serie pregresse."""
    import asyncio
    import logging
    from backend.core.database import SessionLocal

    if not series_tmdb_ids:
        return

    sem = asyncio.Semaphore(3)

    async def _sync_one(tmdb_id: int) -> None:
        async with sem:
            db = SessionLocal()
            try:
                series, seasons = await sync_tmdb_series_metadata_only(db, tmdb_id)
                if seasons:
                    await sync_tmdb_episodes_for_seasons(
                        db,
                        tmdb_id,
                        seasons,
                        fallback_episode_runtime=getattr(
                            series, "_fallback_episode_runtime", None
                        ),
                    )
            except Exception as exc:
                logging.warning("Backfill runtime fallito per serie %s: %s", tmdb_id, exc)
            finally:
                db.close()

    await asyncio.gather(*[_sync_one(tid) for tid in series_tmdb_ids])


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


def get_dashboard_stats(db: Session, current_user: User) -> TVDashboardStats:
    from backend.domains.trackers.schemas import TVDashboardStats
    stats = repository.get_dashboard_stats(db, current_user.id)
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

from collections import defaultdict
from datetime import timedelta
import math

def get_full_stats(
    db: Session,
    current_user: User,
    start_date: Optional[date] = None,
    end_date: Optional[date] = None,
):
    from backend.domains.trackers.schemas import (
        TVFullStats, GenreStat, TimeTrendStat, TotalWatchTime,
        CompletionRate, WatchlistForecast, PlatformStat, ViewingHabits,
        GraveyardStat, SatisfactionStat, PersonalRecords,
        RatingDistribution, GenreRating, TopSeries, RewatchStat, RewatchComparison, GeneralStats, GuiltyPleasureStat
    )
    from backend.domains.trackers.models import UserSeriesTracking, TMDBSeries, UserEpisodeLog, TMDBEpisode, UserSeriesLog
    import sqlalchemy

    period_active = is_period_filtered(start_date, end_date)
    start_dt, end_dt = normalize_period_bounds(start_date, end_date)

    # 1. Fetch user's series tracking
    trackings = db.query(UserSeriesTracking).filter(UserSeriesTracking.user_id == current_user.id).all()
    tracking_by_series = {t.series_tmdb_id: t for t in trackings}
    tmdb_ids = [t.series_tmdb_id for t in trackings]

    # 2. Fetch TMDB info for these series
    series_map = {}
    if tmdb_ids:
        series_info = db.query(TMDBSeries).filter(TMDBSeries.tmdb_id.in_(tmdb_ids)).all()
        series_map = {s.tmdb_id: s for s in series_info}

    # 3. Fetch user's episode logs (with viewing_platform) & all episodes for tracked series
    all_episode_logs_stmt = (
        sqlalchemy.select(UserEpisodeLog)
        .options(sqlalchemy.orm.joinedload(UserEpisodeLog.viewing_platform))
        .where(UserEpisodeLog.user_id == current_user.id)
    )
    all_episode_logs = list(db.execute(all_episode_logs_stmt).scalars().all())

    series_episodes_map: dict[int, List[TMDBEpisode]] = defaultdict(list)
    ep_map: dict[int, TMDBEpisode] = {}
    if tmdb_ids:
        all_series_episodes = (
            db.query(TMDBEpisode)
            .filter(TMDBEpisode.series_tmdb_id.in_(tmdb_ids))
            .all()
        )
        for ep in all_series_episodes:
            ep_map[ep.id] = ep
            if (ep.season_number or 0) > 0:
                series_episodes_map[ep.series_tmdb_id].append(ep)

    missing_logged_ep_ids = [
        log.episode_id for log in all_episode_logs if log.episode_id not in ep_map
    ]
    if missing_logged_ep_ids:
        extra_eps = (
            db.query(TMDBEpisode)
            .filter(TMDBEpisode.id.in_(set(missing_logged_ep_ids)))
            .all()
        )
        for ep in extra_eps:
            ep_map[ep.id] = ep

    # Identify global first-watch episode logs & backlog counts
    sorted_all_ep_logs = sorted(
        all_episode_logs,
        key=lambda log: (
            ensure_utc(log.watched_at) or datetime.min.replace(tzinfo=timezone.utc),
            log.id or 0,
        ),
    )
    seen_eps_global = set()
    first_watch_ep_log_ids = set()
    all_ep_watch_counts = defaultdict(list)
    for log in sorted_all_ep_logs:
        all_ep_watch_counts[log.episode_id].append(log)
        if log.episode_id not in seen_eps_global:
            seen_eps_global.add(log.episode_id)
            if log.id is not None:
                first_watch_ep_log_ids.add(log.id)

    watched_ep_ids_global = set(all_ep_watch_counts.keys())
    watched_eps_by_series_global = defaultdict(int)
    for ep_id, ep_logs in all_ep_watch_counts.items():
        ep = ep_map.get(ep_id)
        if ep and (ep.season_number or 0) > 0 and len(ep_logs) > 0:
            watched_eps_by_series_global[ep.series_tmdb_id] += 1

    episode_logs = (
        [
            log
            for log in all_episode_logs
            if is_datetime_in_period(log.watched_at, start_dt, end_dt)
        ]
        if period_active
        else all_episode_logs
    )
    watched_series_ids_in_period = {
        ep_map[log.episode_id].series_tmdb_id
        for log in episode_logs
        if log.episode_id in ep_map
    }

    now = datetime.now(timezone.utc)
    one_month_ago = now - timedelta(days=30)
    one_year_ago = now - timedelta(days=365)

    # --- General Stats ---
    episodes_last_month = 0
    episodes_last_year = 0
    minutes_last_year = 0
    for log in all_episode_logs:
        w_at = ensure_utc(log.watched_at)
        if not w_at:
            continue
        if w_at >= one_month_ago:
            episodes_last_month += 1
        if w_at >= one_year_ago:
            episodes_last_year += 1
            minutes_last_year += resolve_episode_runtime(ep_map.get(log.episode_id))

    series_completed_last_month = sum(
        1 for t in trackings
        if t.status == 'watched' and (u := ensure_utc(t.updated_at)) and u >= one_month_ago
    )
    series_completed_last_year = sum(
        1 for t in trackings
        if t.status == 'watched' and (u := ensure_utc(t.updated_at)) and u >= one_year_ago
    )

    series_watching_last_month = sum(
        1 for t in trackings
        if t.status == 'watching' and (u := ensure_utc(t.updated_at)) and u >= one_month_ago
    )
    series_watching_last_year = sum(
        1 for t in trackings
        if t.status == 'watching' and (u := ensure_utc(t.updated_at)) and u >= one_year_ago
    )

    series_to_watch_last_month = sum(
        1 for t in trackings
        if t.status == 'to_watch' and (a := ensure_utc(t.added_at)) and a >= one_month_ago
    )
    series_to_watch_last_year = sum(
        1 for t in trackings
        if t.status == 'to_watch' and (a := ensure_utc(t.added_at)) and a >= one_year_ago
    )

    series_dropped_last_month = sum(
        1 for t in trackings
        if t.status == 'dropped' and (u := ensure_utc(t.updated_at)) and u >= one_month_ago
    )
    series_dropped_last_year = sum(
        1 for t in trackings
        if t.status == 'dropped' and (u := ensure_utc(t.updated_at)) and u >= one_year_ago
    )
    
    general_stats = GeneralStats(
        episodes_last_month=episodes_last_month,
        episodes_last_year=episodes_last_year,
        series_completed_last_month=series_completed_last_month,
        series_completed_last_year=series_completed_last_year,
        series_watching_last_month=series_watching_last_month,
        series_watching_last_year=series_watching_last_year,
        series_to_watch_last_month=series_to_watch_last_month,
        series_to_watch_last_year=series_to_watch_last_year,
        series_dropped_last_month=series_dropped_last_month,
        series_dropped_last_year=series_dropped_last_year
    )
    
    # --- Genre Distribution ---
    if period_active:
        watched_series_objs = [
            series_map[sid] for sid in watched_series_ids_in_period if sid in series_map
        ]
        completed_series_objs = []
    else:
        watched_series_objs = [
            series_map[t.series_tmdb_id] for t in trackings if t.series_tmdb_id in series_map
        ]
        completed_series_objs = [
            series_map[t.series_tmdb_id]
            for t in trackings
            if t.status == "watched" and t.series_tmdb_id in series_map
        ]

    genres_distribution = [
        GenreStat(**item) for item in build_series_genre_stat_list(watched_series_objs)
    ]
    genres_completed_distribution = [
        GenreStat(**item) for item in build_series_genre_stat_list(completed_series_objs)
    ]
            
    # --- Time Trend (By Year) ---
    time_trend_counts = defaultdict(lambda: defaultdict(int))
    time_trend_minutes = defaultdict(lambda: defaultdict(int))
    for log in episode_logs:
        if log.watched_at:
            year = log.watched_at.strftime("%Y")
            period = log.watched_at.strftime("%b").capitalize()  # e.g., 'Gen', 'Feb'
            time_trend_counts[year][period] += 1
            time_trend_minutes[year][period] += resolve_episode_runtime(
                ep_map.get(log.episode_id)
            )

    time_trend = {}
    months = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"]
    # localized roughly
    month_names = ["Gen", "Feb", "Mar", "Apr", "Mag", "Giu", "Lug", "Ago", "Set", "Ott", "Nov", "Dic"]

    # Reprocess properly to have all 12 months for every year found
    years_found = list(time_trend_counts.keys())
    if not years_found:
        years_found = [now.strftime("%Y")]

    for year in years_found:
        time_trend[year] = []
        for eng_m, ita_m in zip(months, month_names):
            # check both English and Italian just in case locale affects strftime
            count = time_trend_counts[year].get(eng_m, 0) + time_trend_counts[year].get(ita_m, 0)
            mins = time_trend_minutes[year].get(eng_m, 0) + time_trend_minutes[year].get(ita_m, 0)
            time_trend[year].append(TimeTrendStat(
                period=ita_m,
                episodes=count,
                hours=round(mins / 60, 1)
            ))

    # --- Total Watch Time ---
    total_minutes = sum(
        resolve_episode_runtime(ep_map.get(log.episode_id)) for log in episode_logs
    )
    days = total_minutes // 1440
    hours = (total_minutes % 1440) // 60
    minutes = total_minutes % 60
    total_watch_time = TotalWatchTime(days=days, hours=hours, minutes=minutes)
    
    # --- Completion Rate ---
    completed_count = sum(1 for t in trackings if t.status == "watched")
    dropped_count = sum(1 for t in trackings if t.status == "dropped")
    total_started = completed_count + dropped_count + sum(1 for t in trackings if t.status == "watching")
    
    completion_rate = CompletionRate(
        completed=completed_count,
        dropped=dropped_count,
        percentage=round((completed_count / total_started * 100) if total_started > 0 else 0, 1)
    )
    
    # --- Forecast (Rolling 365d pace or Custom Period pace + real episode runtimes) ---
    period_log_dates = [
        w_at.date()
        for log in episode_logs
        if (w_at := ensure_utc(log.watched_at)) is not None
    ]
    range_days = 365
    weekday_occurrences = {wd: 1 for wd in range(7)}
    if period_active:
        _, _, range_days, weekday_occurrences = compute_effective_period_days(
            start_date=start_date,
            end_date=end_date,
            log_dates=period_log_dates,
            today=now.date(),
        )

    forecast_data = compute_series_watchlist_forecast(
        trackings=trackings,
        series_map=series_map,
        series_episodes_map=series_episodes_map,
        watched_ep_ids=watched_ep_ids_global,
        watched_eps_by_series=watched_eps_by_series_global,
        minutes_in_window=total_minutes if period_active else minutes_last_year,
        window_days=range_days if period_active else 365,
        now=now,
    )
    watchlist_forecast = WatchlistForecast(**forecast_data)

    # --- Platform Distribution ---
    platform_counts = defaultdict(int)
    total_platforms = 0
    for log in episode_logs:
        if log.viewing_platform and log.viewing_platform.name:
            platform = log.viewing_platform.name.strip()
            if platform:
                platform_counts[platform] += 1
                total_platforms += 1

    platform_distribution = []
    if total_platforms > 0:
        for platform, count in sorted(platform_counts.items(), key=lambda x: x[1], reverse=True)[:10]:
            platform_distribution.append(PlatformStat(
                platform=platform,
                count=count,
                percentage=round((count / total_platforms) * 100, 1)
            ))

    # --- Viewing Habits ---
    by_day = {}
    by_day_episodes = {}
    by_time = {"Mattina (6-12)": 0, "Pomeriggio (12-18)": 0, "Sera (18-24)": 0, "Notte (0-6)": 0}

    if period_active:
        weekday_entries = [
            (log.watched_at, resolve_episode_runtime(ep_map.get(log.episode_id)))
            for log in episode_logs
            if log.watched_at
        ]
        avg_mins_by_day, avg_eps_by_day = compute_weekday_averages_ita(
            entries=weekday_entries,
            weekday_occurrences=weekday_occurrences,
        )
        by_day = avg_mins_by_day
        by_day_episodes = avg_eps_by_day

        for log in episode_logs:
            w_at = ensure_utc(log.watched_at)
            if not w_at:
                continue
            h = w_at.hour
            if 6 <= h < 12:
                by_time["Mattina (6-12)"] += 1
            elif 12 <= h < 18:
                by_time["Pomeriggio (12-18)"] += 1
            elif 18 <= h <= 23:
                by_time["Sera (18-24)"] += 1
            else:
                by_time["Notte (0-6)"] += 1
    else:
        weekdays = ["Lunedì", "Martedì", "Mercoledì", "Giovedì", "Venerdì", "Sabato", "Domenica"]
        last_7_dates = [(now - timedelta(days=i)).date() for i in range(7)]
        for i, d in enumerate(last_7_dates):
            name = "Oggi" if i == 0 else ("Ieri" if i == 1 else weekdays[d.weekday()])
            by_day[name] = 0
            by_day_episodes[name] = 0

        for log in episode_logs:
            w_at = ensure_utc(log.watched_at)
            if not w_at:
                continue
            d = w_at.date()
            if d in last_7_dates:
                idx = (now.date() - d).days
                name = "Oggi" if idx == 0 else ("Ieri" if idx == 1 else weekdays[d.weekday()])
                by_day[name] += resolve_episode_runtime(ep_map.get(log.episode_id))
                by_day_episodes[name] += 1

            h = w_at.hour
            if 6 <= h < 12:
                by_time["Mattina (6-12)"] += 1
            elif 12 <= h < 18:
                by_time["Pomeriggio (12-18)"] += 1
            elif 18 <= h <= 23:
                by_time["Sera (18-24)"] += 1
            else:
                by_time["Notte (0-6)"] += 1

    viewing_habits = ViewingHabits(
        by_day=dict(by_day),
        by_time=by_time,
        by_day_episodes=dict(by_day_episodes),
    )

    # --- Graveyard ---
    graveyard = []
    for t in trackings:
        if t.status == "dropped":
            if period_active and not is_datetime_in_period(t.updated_at, start_dt, end_dt):
                continue
            s = series_map.get(t.series_tmdb_id)
            graveyard.append(GraveyardStat(
                title=s.title if s else "Sconosciuto",
                abandoned_date=t.updated_at.strftime("%Y-%m-%d") if t.updated_at else None
            ))

    # --- Ratings & Satisfaction ---
    series_logs_stmt = sqlalchemy.select(UserSeriesLog).where(UserSeriesLog.user_id == current_user.id)
    all_series_logs = list(db.execute(series_logs_stmt).scalars().all())
    series_logs = (
        [
            log
            for log in all_series_logs
            if is_datetime_in_period(log.watched_at, start_dt, end_dt)
        ]
        if period_active
        else all_series_logs
    )

    satisfaction_index = []

    series_raw_ratings = []
    genre_ratings = defaultdict(list)
    top_series_list = []

    for log in series_logs:
        s = series_map.get(log.series_tmdb_id)
        if not s:
            continue

        r_val = db_rating_to_stars(log.rating)
        if r_val is not None:
            series_raw_ratings.append(log.rating)
            if s.genres:
                for g in [g.strip() for g in s.genres.split(",")]:
                    genre_ratings[g].append(r_val)

            series_eps = series_episodes_map.get(s.tmdb_id)
            if series_eps:
                series_total_minutes = sum(resolve_episode_runtime(ep) for ep in series_eps)
            else:
                series_total_minutes = (s.total_episodes or 0) * DEFAULT_EPISODE_RUNTIME

            satisfaction_index.append(SatisfactionStat(
                title=s.title,
                time_spent_hours=round(series_total_minutes / 60, 1),
                rating=r_val
            ))

            top_series_list.append((s.title, r_val, log.watched_at))

    series_ratings_distribution = [
        RatingDistribution(**item) for item in build_half_star_distribution(series_raw_ratings)
    ]
    episode_ratings_distribution = [
        RatingDistribution(**item)
        for item in build_half_star_distribution(log.rating for log in episode_logs)
    ]
    
    ratings_by_genre = []
    for genre, ratings in genre_ratings.items():
        if len(ratings) > 0:
            ratings_by_genre.append(GenreRating(
                genre=genre,
                average_rating=round(sum(ratings) / len(ratings), 1)
            ))
            
    series_avg_map = {}
    for title, r_val, watched_at in top_series_list:
        if title not in series_avg_map:
            series_avg_map[title] = []
        series_avg_map[title].append(r_val)
        
    avg_series_list = [(title, round(sum(ratings) / len(ratings), 1)) for title, ratings in series_avg_map.items()]
    top_10 = sorted(avg_series_list, key=lambda x: x[1], reverse=True)[:10]
    top_10_series = [TopSeries(title=t, rating=r) for t, r in top_10]
    
    # --- Personal Records ---
    date_counts = defaultdict(int)
    for log in episode_logs:
        if log.watched_at:
            d = log.watched_at.strftime("%Y-%m-%d")
            date_counts[d] += 1
            
    max_day = max(date_counts.items(), key=lambda x: x[1]) if date_counts else (None, 0)
    
    personal_records = PersonalRecords(
        max_episodes_in_day=max_day[1] if max_day else 0,
        max_episodes_day=max_day[0] if max_day else None,
        fastest_binge_series=None,
        fastest_binge_days=None
    )
    
    # --- Rewatch Stats ---
    # Series rating map (prioritizing period series logs with fallback to overall user rating for rewatched series)
    series_ratings_list = defaultdict(list)
    for log in series_logs:
        if log.rating:
            series_ratings_list[log.series_tmdb_id].append(log.rating)
    if period_active:
        for log in all_series_logs:
            if log.rating and log.series_tmdb_id not in series_ratings_list:
                series_ratings_list[log.series_tmdb_id].append(log.rating)

    series_ratings_map = {
        tid: avg
        for tid, raw_list in series_ratings_list.items()
        if (avg := compute_average_star_rating(raw_list)) is not None
    }

    episode_rewatch_counts = defaultdict(int)
    rewatched_series_ids = set()
    total_first_watch_minutes = 0
    total_rewatch_minutes = 0

    for log in episode_logs:
        ep = ep_map.get(log.episode_id)
        ep_rt = resolve_episode_runtime(ep)
        is_first_ever = log.id in first_watch_ep_log_ids if log.id is not None else False
        if is_first_ever:
            total_first_watch_minutes += ep_rt
        else:
            total_rewatch_minutes += ep_rt
            total_ep_cnt = max(len(all_ep_watch_counts.get(log.episode_id, [])), 2)
            episode_rewatch_counts[log.episode_id] = total_ep_cnt
            if ep and (ep.season_number or 0) > 0:
                rewatched_series_ids.add(ep.series_tmdb_id)

    series_ep_counts = defaultdict(list)
    for ep_id, ep_logs in all_ep_watch_counts.items():
        ep = ep_map.get(ep_id)
        if ep and (ep.season_number or 0) > 0 and len(ep_logs) > 0:
            series_ep_counts[ep.series_tmdb_id].append(len(ep_logs))

    series_watch_counts = {}
    target_series_ids = rewatched_series_ids if period_active else set(series_ep_counts.keys())
    for tmdb_id in target_series_ids:
        counts = series_ep_counts.get(tmdb_id, [])
        if not counts:
            continue
        avg_watch = sum(counts) / len(counts)
        rounded_watch = round(avg_watch)
        if period_active and rounded_watch <= 1:
            rounded_watch = 2
        if rounded_watch > 1:
            series_watch_counts[tmdb_id] = (rounded_watch, sum(counts))
            
    most_rewatched = []
    guilty_pleasures = []
    most_rewatched_episodes = []
    
    # Sort by rounded_watch DESC, then sum_counts DESC
    for tmdb_id, (watch_cnt, total_volume) in sorted(series_watch_counts.items(), key=lambda x: (x[1][0], x[1][1]), reverse=True):
        s = series_map.get(tmdb_id)
        if s:
            rating = series_ratings_map.get(tmdb_id)
            most_rewatched.append(RewatchStat(
                title=s.title,
                rewatch_count=watch_cnt,
                rating=round(rating, 1) if rating is not None else None
            ))
            if rating is not None and watch_cnt > 1:
                guilty_pleasures.append(GuiltyPleasureStat(
                    title=s.title,
                    rewatch_count=watch_cnt,
                    rating=round(rating, 1)
                ))
                
    for ep_id, rewatch_cnt in sorted(episode_rewatch_counts.items(), key=lambda x: x[1], reverse=True):
        ep = ep_map.get(ep_id)
        if ep:
            s = series_map.get(ep.series_tmdb_id)
            ep_title = f"{s.title if s else 'Serie ignota'} - S{ep.season_number}E{ep.episode_number} ({ep.title})"
            most_rewatched_episodes.append(RewatchStat(
                title=ep_title,
                rewatch_count=rewatch_cnt,
                rating=None
            ))
                
    most_rewatched = most_rewatched[:10]
    most_rewatched_episodes = most_rewatched_episodes[:10]
    
    # Guilty pleasures: order by rating ASC (lowest first)
    guilty_pleasures.sort(key=lambda x: x.rating)
    guilty_pleasures = guilty_pleasures[:5]
    
    rewatch_comparison = RewatchComparison(
        first_watch_hours=round(total_first_watch_minutes / 60, 1),
        rewatch_hours=round(total_rewatch_minutes / 60, 1)
    )

    return TVFullStats(
        general_stats=general_stats,
        genres_distribution=genres_distribution,
        genres_completed_distribution=genres_completed_distribution,
        time_trend=time_trend,
        total_watch_time=total_watch_time,
        completion_rate=completion_rate,
        watchlist_forecast=watchlist_forecast,
        platform_distribution=platform_distribution,
        viewing_habits=viewing_habits,
        graveyard=graveyard,
        satisfaction_index=satisfaction_index,
        personal_records=personal_records,
        series_ratings_distribution=series_ratings_distribution,
        episode_ratings_distribution=episode_ratings_distribution,
        ratings_by_genre=ratings_by_genre,
        top_10_series=top_10_series,
        most_rewatched=most_rewatched,
        most_rewatched_episodes=most_rewatched_episodes,
        rewatch_comparison=rewatch_comparison,
        guilty_pleasures=guilty_pleasures,
        is_period_filtered=period_active,
    )


async def get_tmdb_genres():
    url = f"{TMDB_BASE_URL}/genre/tv/list"
    params = {"language": "it-IT"}
    async with httpx.AsyncClient(timeout=10.0) as client:
        response = await client.get(url, headers=get_tmdb_headers(), params=params)
    if response.status_code == 200:
        return response.json()
    return {"genres": []}

async def get_tmdb_providers():
    url = f"{TMDB_BASE_URL}/watch/providers/tv"
    params = {"language": "it-IT", "watch_region": "IT"}
    async with httpx.AsyncClient(timeout=10.0) as client:
        response = await client.get(url, headers=get_tmdb_headers(), params=params)
    if response.status_code == 200:
        return response.json()
    return {"results": []}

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
from backend.domains.notifications.service import create_interaction
from backend.domains.notifications.schemas import InteractionCreate
from backend.domains.users.models import User

def create_series_match_session(
    db: Session,
    user_id: int,
    data: schemas.SeriesMatchSessionCreate
) -> models.SeriesMatchSession:
    # Validate input
    if not data.friend_ids:
        raise HTTPException(status_code=400, detail="Devi invitare almeno un amico.")
    if not data.media_list_id and not data.use_entire_catalog:
        raise HTTPException(status_code=400, detail="Devi selezionare una lista o l'intero catalogo.")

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
    for friend_id in data.friend_ids:
        friend_participant = models.SeriesMatchParticipant(
            session_id=new_session.id,
            user_id=friend_id,
            status="invited"
        )
        db.add(friend_participant)
        
        # Send Notification to friend
        system_user = db.execute(sqlalchemy.select(User).where(User.username == "System")).scalar_one_or_none()
        if system_user:
            create_interaction(
                db=db,
                current_user=system_user,
                payload=InteractionCreate(
                    interaction_type="SYSTEM_ALERT",
                    recipient_id=friend_id,
                    reference_id=new_session.id,
                    content=f"Sei stato invitato a un incrocio di liste TV da {user_id}! Clicca qui per unirti: /trackers/series/match/{new_session.id}"
                )
            )

    db.commit()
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

    stmt = sqlalchemy.select(models.SeriesMatchParticipant).where(
        models.SeriesMatchParticipant.session_id == session_id,
        models.SeriesMatchParticipant.user_id == user_id
    )
    participant = db.execute(stmt).scalar_one_or_none()

    if not participant:
        raise HTTPException(status_code=404, detail="Non sei stato invitato a questa sessione.")

    if participant.status != "invited":
        raise HTTPException(status_code=400, detail="Hai già risposto a questo invito.")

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
    
    match_session = db.execute(sqlalchemy.select(models.SeriesMatchSession).where(models.SeriesMatchSession.id == session_id)).scalar_one()

    if all_joined:
        match_session.status = "completed"
        match_session.expires_at = datetime.now(timezone.utc) + timedelta(hours=24)
        
        # Notify all participants that it's complete
        for p in all_participants:
            system_user = db.execute(sqlalchemy.select(User).where(User.username == "System")).scalar_one_or_none()
            if system_user:
                create_interaction(
                    db=db,
                    current_user=system_user,
                    payload=InteractionCreate(
                        interaction_type="SYSTEM_ALERT",
                        recipient_id=p.user_id,
                        reference_id=session_id,
                        content=f"L'incrocio liste è pronto! Scopri i risultati: /trackers/series/match/{session_id}/results"
                    )
                )

    db.commit()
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
