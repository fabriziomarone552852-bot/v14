"""
TMDB live season / episode_group loader helpers for Bingers CSV import & phantom cleanup (`v15.9.12.1`).
"""
from __future__ import annotations

import asyncio
from collections import defaultdict
from dataclasses import dataclass
from datetime import date
from typing import Dict, List, Mapping, Optional, Sequence, Set, Tuple

import httpx
from sqlalchemy.orm import Session

from backend.domains.trackers import service as trackers_service
from backend.domains.trackers.bingers_episode_matcher import (
    Coord,
    TMDBCleanupPrefetchError,
    build_series_episode_remap_table,
    fetch_tmdb_episode_group_details,
    preload_real_episodes_for_bingers_series,
    reload_episodes_cache_for_series,
)
from backend.domains.trackers.models import TMDBEpisode
from backend.domains.trackers.series_stats_utils import extract_series_episode_runtime_fallback
from backend.domains.trackers.tmdb_resilience import TMDB_TIMEOUT


@dataclass(frozen=True)
class LiveTMDBEpisodeMeta:
    season_number: int
    episode_number: int
    title: Optional[str]
    overview: Optional[str]
    air_date: Optional[date]
    still_path: Optional[str]
    vote_average: Optional[float]
    runtime: Optional[int]

    def has_meaningful_metadata(self) -> bool:
        generic = trackers_service.is_generic_episode_title(self.title, self.episode_number)
        return bool(
            not generic
            or (self.overview and self.overview.strip())
            or self.air_date is not None
            or self.still_path is not None
            or (self.vote_average is not None and self.vote_average > 0)
            or (self.runtime is not None and self.runtime > 0)
        )


async def fetch_live_series_bundle(
    client: httpx.AsyncClient,
    sem: asyncio.Semaphore,
    tmdb_id: int,
    seasons_needed: Set[int],
    headers: Mapping[str, str],
    *,
    strict_complete: bool = False,
) -> Tuple[Dict[Coord, LiveTMDBEpisodeMeta], List[Dict[str, object]]]:
    base = trackers_service.TMDB_BASE_URL
    live_eps: Dict[Coord, LiveTMDBEpisodeMeta] = {}
    async with sem:
        try:
            r_ser = await client.get(f"{base}/tv/{tmdb_id}", headers=headers, params={"language": "it-IT"})
        except Exception as exc:
            if strict_complete:
                raise TMDBCleanupPrefetchError(
                    f"Timeout/errore TMDB /tv/{tmdb_id}: {exc!r}"
                ) from exc
            return live_eps, []

        if r_ser.status_code != 200:
            if strict_complete:
                raise TMDBCleanupPrefetchError(
                    f"TMDB /tv/{tmdb_id} ha risposto HTTP {r_ser.status_code}"
                )
            return live_eps, []

        ser_json = r_ser.json()
        fallback_rt = extract_series_episode_runtime_fallback(ser_json)
        expected_count_by_season: Dict[int, int] = {
            int(s["season_number"]): int(s.get("episode_count") or 0)
            for s in (ser_json.get("seasons") or [])
            if isinstance(s, dict) and isinstance(s.get("season_number"), int)
        }
        avail_seasons = set(expected_count_by_season.keys())
        for sn in sorted(seasons_needed & avail_seasons):
            url = f"{base}/tv/{tmdb_id}/season/{sn}"
            try:
                rs = await client.get(url, headers=headers, params={"language": "it-IT"})
            except Exception as exc:
                if strict_complete:
                    raise TMDBCleanupPrefetchError(
                        f"Timeout/errore TMDB /tv/{tmdb_id}/season/{sn}: {exc!r}"
                    ) from exc
                continue

            if rs.status_code != 200:
                if strict_complete:
                    raise TMDBCleanupPrefetchError(
                        f"TMDB /tv/{tmdb_id}/season/{sn} ha risposto HTTP {rs.status_code}"
                    )
                continue

            eps_it = rs.json().get("episodes") or []
            exp_cnt = expected_count_by_season.get(sn, 0)
            if strict_complete and sn > 0 and exp_cnt > 0 and len(eps_it) < exp_cnt:
                raise TMDBCleanupPrefetchError(
                    f"Risposta TMDB parziale per serie {tmdb_id} S{sn:02d}: "
                    f"ricevuti {len(eps_it)}/{exp_cnt} episodi"
                )

            needs_en = any(
                trackers_service.is_missing_overview(e.get("overview"))
                or trackers_service.is_generic_episode_title(e.get("name"), e.get("episode_number"))
                for e in eps_it
                if isinstance(e, dict)
            )
            en_ov: Dict[int, str] = {}
            en_nm: Dict[int, str] = {}
            if needs_en:
                try:
                    ren = await client.get(url, headers=headers, params={"language": "en-US"})
                except Exception as exc:
                    if strict_complete:
                        raise TMDBCleanupPrefetchError(
                            f"Timeout/errore TMDB en-US /tv/{tmdb_id}/season/{sn}: {exc!r}"
                        ) from exc
                    ren = None
                if ren is not None and ren.status_code != 200 and strict_complete:
                    raise TMDBCleanupPrefetchError(
                        f"TMDB en-US /tv/{tmdb_id}/season/{sn} ha risposto HTTP {ren.status_code}"
                    )
                if ren is not None and ren.status_code == 200:
                    for e_en in ren.json().get("episodes") or []:
                        en_num = e_en.get("episode_number")
                        if isinstance(en_num, int):
                            if not trackers_service.is_missing_overview(e_en.get("overview")):
                                en_ov[en_num] = str(e_en["overview"])
                            if not trackers_service.is_generic_episode_title(e_en.get("name"), en_num):
                                en_nm[en_num] = str(e_en["name"])
            for e in eps_it:
                en_num = e.get("episode_number")
                if not isinstance(en_num, int):
                    continue
                ov = e.get("overview")
                if trackers_service.is_missing_overview(ov) and en_num in en_ov:
                    ov = en_ov[en_num]
                nm = e.get("name")
                if trackers_service.is_generic_episode_title(nm, en_num) and en_num in en_nm:
                    nm = en_nm[en_num]
                raw_rt = e.get("runtime")
                rt = int(raw_rt) if isinstance(raw_rt, (int, float)) and raw_rt > 0 else fallback_rt
                va = e.get("vote_average")
                live_eps[(sn, en_num)] = LiveTMDBEpisodeMeta(
                    season_number=sn,
                    episode_number=en_num,
                    title=str(nm) if nm is not None else None,
                    overview=str(ov) if ov is not None else None,
                    air_date=trackers_service.safe_date(e.get("air_date")),
                    still_path=str(e["still_path"]) if e.get("still_path") else None,
                    vote_average=float(va) if isinstance(va, (int, float)) else None,
                    runtime=rt,
                )
        groups = await fetch_tmdb_episode_group_details(
            client, tmdb_id, headers, base_url=base, raise_on_error=strict_complete
        )
    return live_eps, groups


async def prepare_bingers_csv_episodes_and_remaps(
    db: Session,
    all_series_ids: Sequence[int],
    watches_rows: Sequence[Mapping[str, str]],
    ratings_rows: Sequence[Mapping[str, str]],
    *,
    group_fetcher=fetch_tmdb_episode_group_details,
) -> Tuple[Dict[Tuple[int, int, int], TMDBEpisode], Dict[int, Dict[Coord, Coord]]]:
    """Preload real TMDB episodes for CSV series and build per-series coordinate remap tables."""
    csv_ep_coords_by_series: Dict[int, Set[Coord]] = defaultdict(set)
    for src_rows in (watches_rows, ratings_rows):
        for r in src_rows:
            if (r.get("type") or "").strip().lower() == "movie":
                continue
            tid_s = (r.get("tmdb_id") or "").strip()
            sn_s = (r.get("season_number") or "").strip()
            en_s = (r.get("episode_number") or "").strip()
            if tid_s.isdigit() and sn_s.isdigit() and en_s.isdigit():
                csv_ep_coords_by_series[int(tid_s)].add((int(sn_s), int(en_s)))

    episodes_cache, raw_eps_by_series = reload_episodes_cache_for_series(db, all_series_ids)
    if csv_ep_coords_by_series:
        await preload_real_episodes_for_bingers_series(
            db, list(csv_ep_coords_by_series.keys()), raw_eps_by_series
        )
        episodes_cache, _ = reload_episodes_cache_for_series(db, all_series_ids)

    remap_by_series: Dict[int, Dict[Coord, Coord]] = {}
    if not csv_ep_coords_by_series:
        return episodes_cache, remap_by_series

    real_coords_by_series: Dict[int, Set[Coord]] = defaultdict(set)
    for tsid, s_num, e_num in episodes_cache:
        real_coords_by_series[tsid].add((s_num, e_num))

    series_needing_groups = [
        sid
        for sid, coords in csv_ep_coords_by_series.items()
        if real_coords_by_series.get(sid)
        and any(c not in real_coords_by_series[sid] for c in coords)
    ]
    groups_by_series: Dict[int, List[Dict[str, object]]] = {}
    if series_needing_groups:
        try:
            tmdb_headers = trackers_service.get_tmdb_headers()
            sem = asyncio.Semaphore(6)

            async def _load_grp(client: httpx.AsyncClient, sid: int) -> Tuple[int, List[Dict[str, object]]]:
                async with sem:
                    details = await group_fetcher(
                        client, sid, tmdb_headers, base_url=trackers_service.TMDB_BASE_URL
                    )
                    return sid, details

            async with httpx.AsyncClient(timeout=TMDB_TIMEOUT) as client:
                loaded = await asyncio.gather(*[_load_grp(client, s) for s in series_needing_groups])
            groups_by_series = dict(loaded)
        except Exception:
            groups_by_series = {}

    for sid, coords in csv_ep_coords_by_series.items():
        res = build_series_episode_remap_table(
            real_coords_by_series.get(sid, set()),
            coords,
            groups_by_series.get(sid, ()),
        )
        remap_by_series[sid] = res.coord_to_target

    return episodes_cache, remap_by_series
