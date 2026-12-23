"""
Deterministic episode matcher and TMDB episode preloader for Bingers imports & DB cleanup (`v15.9.12.1`).

Never creates placeholder `TMDBEpisode` rows. Resolves `(season_number, episode_number)` via:
1. Tier 1 — Direct canonical `(season_number, episode_number)` in `tmdb_episodes`.
2. Tier 2 — Official TMDB `episode_groups` (`/tv/{id}/episode_groups` -> `/tv/episode_group/{gid}`),
   requiring unambiguous 1:1 coverage and agreement with already-matched canonical coordinates.
3. Tier 3 — Strict contiguous multi-season -> single-season `S01` bijection when TMDB has only `S01`
   (`1..N`) and Bingers split `S01` into contiguous seasons `1..K` with `max_ep(1) < N` and
   `sum(max_ep(1..K)) <= N`.
"""
from __future__ import annotations

import asyncio
import logging
import re
from dataclasses import dataclass, field
from typing import Dict, Iterable, List, Mapping, Optional, Sequence, Set, Tuple

import httpx
from sqlalchemy import select
from sqlalchemy.orm import Session

from backend.domains.trackers.models import TMDBEpisode

logger = logging.getLogger(__name__)

Coord = Tuple[int, int]  # (season_number, episode_number)
_PLACEHOLDER_TITLE_RE = re.compile(r"^Episodio \d+$")
_GROUP_TYPE_PRIORITY: Dict[int, int] = {
    6: 0,  # Seasons / Production
    1: 1,  # Original air date
    5: 2,  # Story arc
    7: 3,  # TV
    4: 4,  # Digital
    3: 5,  # DVD
    2: 6,  # Absolute
}


class TMDBCleanupPrefetchError(RuntimeError):
    """Raised when TMDB fails, times out, or returns partial episode data during cleanup pre-fetch."""


@dataclass(frozen=True)
class SeriesRemapResolution:
    """Result of resolving a set of Bingers `(season, episode)` coordinates against TMDB."""

    coord_to_target: Dict[Coord, Coord] = field(default_factory=dict)
    method_by_coord: Dict[Coord, str] = field(default_factory=dict)
    group_label: Optional[str] = None


def is_bingers_placeholder_episode(ep: TMDBEpisode) -> bool:
    """Return True iff `ep` matches the synthetic placeholder signature created by older Bingers imports."""
    title = (ep.title or "").strip()
    if not _PLACEHOLDER_TITLE_RE.match(title):
        return False
    if (ep.overview or "").strip():
        return False
    return (
        ep.air_date is None
        and ep.still_path is None
        and ep.vote_average is None
        and ep.runtime is None
    )


def has_real_tmdb_episodes(episodes: Iterable[TMDBEpisode]) -> bool:
    """Return True if the series has at least one non-placeholder regular episode cached."""
    return any(
        ep.season_number > 0 and not is_bingers_placeholder_episode(ep)
        for ep in episodes
    )


async def fetch_tmdb_episode_group_details(
    client: httpx.AsyncClient,
    tmdb_id: int,
    headers: Mapping[str, str],
    base_url: str = "https://api.themoviedb.org/3",
    *,
    raise_on_error: bool = False,
) -> List[Dict[str, object]]:
    """Fetch TMDB `/tv/{tmdb_id}/episode_groups` and detail payloads for non-empty groups."""
    try:
        resp = await client.get(f"{base_url}/tv/{tmdb_id}/episode_groups", headers=headers)
        if resp.status_code != 200:
            if raise_on_error:
                raise TMDBCleanupPrefetchError(
                    f"TMDB /tv/{tmdb_id}/episode_groups ha risposto HTTP {resp.status_code}"
                )
            return []
        summaries = resp.json().get("results") or []
    except TMDBCleanupPrefetchError:
        raise
    except Exception as exc:
        if raise_on_error:
            raise TMDBCleanupPrefetchError(
                f"TMDB episode_groups timeout/errore per serie {tmdb_id}: {exc!r}"
            ) from exc
        logger.warning("TMDB episode_groups lookup fallito per serie %s: %s", tmdb_id, repr(exc))
        return []

    group_ids: List[str] = [
        str(g["id"])
        for g in summaries
        if isinstance(g, dict)
        and g.get("id")
        and int(g.get("episode_count") or 0) > 0
        and int(g.get("group_count") or 0) > 0
    ]
    if not group_ids:
        return []

    async def _fetch_group(gid: str) -> Optional[Dict[str, object]]:
        try:
            r = await client.get(f"{base_url}/tv/episode_group/{gid}", headers=headers)
            if r.status_code != 200:
                if raise_on_error:
                    raise TMDBCleanupPrefetchError(
                        f"TMDB /tv/episode_group/{gid} (serie {tmdb_id}) ha risposto HTTP {r.status_code}"
                    )
                return None
            payload = r.json()
            if isinstance(payload, dict):
                return payload
        except TMDBCleanupPrefetchError:
            raise
        except Exception as exc:
            if raise_on_error:
                raise TMDBCleanupPrefetchError(
                    f"TMDB episode_group {gid} (serie {tmdb_id}) timeout/errore: {exc!r}"
                ) from exc
            logger.warning("TMDB episode_group %s lookup fallito: %s", gid, repr(exc))
        return None

    fetched = await asyncio.gather(*[_fetch_group(gid) for gid in group_ids])
    return [g for g in fetched if g is not None]


def _extract_group_coord_map(
    group_detail: Mapping[str, object],
    real_coords: Set[Coord],
) -> Dict[Coord, Coord]:
    """Convert one TMDB episode_group payload into `(group_order, 1_based_pos) -> (tmdb_season, tmdb_ep)`."""
    raw_groups = group_detail.get("groups")
    if not isinstance(raw_groups, list):
        return {}

    mapping: Dict[Coord, Coord] = {}
    for grp in raw_groups:
        if not isinstance(grp, dict):
            continue
        raw_order = grp.get("order")
        if not isinstance(raw_order, int) or raw_order < 0:
            continue
        if raw_order == 0:
            g_name_norm = str(grp.get("name") or "").strip().lower()
            if not any(
                tok in g_name_norm
                for tok in ("special", "season 0", "stagione 0", "shorts", "ova", "oad")
            ):
                continue
        raw_eps = grp.get("episodes")
        if not isinstance(raw_eps, list) or not raw_eps:
            continue

        indexed_eps: List[Tuple[int, int, Dict[str, object]]] = []
        for idx, ep_item in enumerate(raw_eps):
            if isinstance(ep_item, dict):
                ep_ord = ep_item.get("order")
                sort_ord = ep_ord if isinstance(ep_ord, int) else idx
                indexed_eps.append((sort_ord, idx, ep_item))
        indexed_eps.sort(key=lambda t: (t[0], t[1]))

        for pos_1, (_so, _idx, ep_item) in enumerate(indexed_eps, start=1):
            ts = ep_item.get("season_number")
            te = ep_item.get("episode_number")
            if isinstance(ts, int) and isinstance(te, int) and (ts, te) in real_coords:
                mapping[(raw_order, pos_1)] = (ts, te)
    return mapping


def _try_resolve_via_episode_groups(
    real_coords: Set[Coord],
    candidate_coords: Set[Coord],
    episode_group_details: Sequence[Mapping[str, object]],
) -> Optional[Tuple[Dict[Coord, Coord], str]]:
    """
    Find a consistent TMDB episode_group covering all unmatched regular coordinates (and optional S00).
    Rejects ambiguous disagreements across equally ranked groups.
    """
    unmatched_reg = {c for c in candidate_coords if c[0] > 0 and c not in real_coords}
    matched_reg = {c for c in candidate_coords if c[0] > 0 and c in real_coords}
    unmatched_s0 = {c for c in candidate_coords if c[0] == 0 and c not in real_coords}

    if not unmatched_reg and not unmatched_s0:
        return None

    valid_candidates: List[Tuple[Tuple[int, int], Dict[Coord, Coord], str]] = []
    reg_cand_all = {c for c in candidate_coords if c[0] > 0}

    for gd in episode_group_details:
        gmap = _extract_group_coord_map(gd, real_coords)
        if not gmap:
            continue

        resolved_sub: Dict[Coord, Coord] = {}
        if unmatched_reg:
            # Path A: exact coordinate preservation on matched prefix (e.g. DB Super, Mio matrimonio felice, Monologo Speziale)
            matched_in_gmap = [c for c in matched_reg if c in gmap]
            path_a_ok = (
                all(c in gmap for c in unmatched_reg)
                and bool(matched_in_gmap)
                and all(gmap[c] == c for c in matched_in_gmap)
                and len({gmap[c] for c in unmatched_reg}) == len(unmatched_reg)
                and not ({gmap[c] for c in unmatched_reg} & set(matched_in_gmap))
            )
            if path_a_ok:
                for c in unmatched_reg:
                    resolved_sub[c] = gmap[c]
            else:
                # Path B: reordered season / episodes moved to S00 (e.g. Non fidarti 39331 where S1+S2=26 maps bijectively onto S1+S2+S00)
                if all(c in gmap for c in reg_cand_all):
                    ordered_cands = sorted(reg_cand_all)
                    g_targets = [gmap[c] for c in ordered_cands]
                    if len(set(g_targets)) == len(ordered_cands) and matched_reg.issubset(set(g_targets)):
                        rem_targets = [t for t in g_targets if t not in matched_reg]
                        if len(rem_targets) == len(unmatched_reg):
                            for src_c, dst_c in zip(sorted(unmatched_reg), rem_targets):
                                resolved_sub[src_c] = dst_c
            if not resolved_sub:
                continue
        for c in unmatched_s0:
            if c in gmap and gmap[c] not in resolved_sub.values():
                resolved_sub[c] = gmap[c]

        if not resolved_sub:
            continue

        gtype = gd.get("type")
        prio = _GROUP_TYPE_PRIORITY.get(gtype if isinstance(gtype, int) else 99, 99)
        reg_group_eps = sum(1 for k in gmap if k[0] > 0)
        size_diff = abs(reg_group_eps - len(reg_cand_all))
        gname = str(gd.get("name") or gd.get("id") or "episode_group")
        gid = str(gd.get("id") or "")
        label = f"tmdb_episode_group:{gname}({gid})"
        valid_candidates.append(((size_diff, prio), resolved_sub, label))

    if not valid_candidates:
        return None

    valid_candidates.sort(key=lambda item: item[0])
    best_rank, best_map, best_label = valid_candidates[0]

    # If another group has the exact same top rank (`size_diff, prio`) but disagrees:
    # - if they agree on the exact same SET of target episodes per source season (pure internal permutation of unaired specials),
    #   normalize deterministically by sorting targets; otherwise reject as ambiguous.
    same_rank_maps = [m for r, m, _lbl in valid_candidates if r == best_rank]
    if any(m != best_map for m in same_rank_maps[1:]):
        target_sets = [{m[k] for k in best_map} for m in same_rank_maps]
        if all(ts == target_sets[0] for ts in target_sets[1:]):
            sorted_keys = sorted(best_map.keys())
            sorted_targets = sorted(target_sets[0])
            best_map = dict(zip(sorted_keys, sorted_targets))
        else:
            return None

    return best_map, best_label


def _try_resolve_single_season_bijection(
    real_coords: Set[Coord],
    candidate_coords: Set[Coord],
) -> Optional[Dict[Coord, Coord]]:
    """
    Strict fallback when TMDB has only Season 1 (`1..N`) and Bingers split it into contiguous seasons `1..K`
    with `max_ep(1) < N` and `sum(max_ep(1..K)) <= N` (e.g. Mew Mew 26 + 26 = 52).
    """
    real_reg_seasons = {s for (s, _e) in real_coords if s > 0}
    if real_reg_seasons != {1}:
        return None

    real_s1_eps = sorted(e for (s, e) in real_coords if s == 1)
    n_total = len(real_s1_eps)
    if n_total == 0 or real_s1_eps != list(range(1, n_total + 1)):
        return None

    cand_reg = [c for c in candidate_coords if c[0] > 0]
    cand_seasons = sorted({s for (s, _e) in cand_reg})
    if len(cand_seasons) < 2 or cand_seasons != list(range(1, cand_seasons[-1] + 1)):
        return None

    max_by_s: Dict[int, int] = {}
    for s in cand_seasons:
        s_eps = [e for (ss, e) in cand_reg if ss == s]
        if not s_eps or min(s_eps) < 1:
            return None
        max_e = max(s_eps)
        # All non-final split seasons must be dense (1..max_e) to establish a trustworthy offset
        if s < cand_seasons[-1] and len(set(s_eps)) != max_e:
            return None
        max_by_s[s] = max_e

    # Crucial guard: S01 in candidate_coords MUST stop strictly before N (excludes spin-off S02 like Total Drama 27 == 27)
    if max_by_s[1] >= n_total:
        return None

    extra_total = sum(max_by_s[s] for s in cand_seasons[1:])
    s1_eps_set = {e for (ss, e) in cand_reg if ss == 1}
    if max_by_s[1] + extra_total <= n_total:
        s1_split = max_by_s[1]
    elif n_total - extra_total >= 1 and set(range(1, n_total - extra_total + 1)).issubset(s1_eps_set):
        # User also tapped some canonical S01 episodes beyond the Bingers S01 split; align split to N - extra_total
        s1_split = n_total - extra_total
    else:
        return None

    offset = s1_split
    resolved: Dict[Coord, Coord] = {}
    for s in cand_seasons[1:]:
        for ss, e in cand_reg:
            if ss == s:
                target = (1, offset + e)
                if target not in real_coords:
                    return None
                resolved[(ss, e)] = target
        offset += max_by_s[s]

    return resolved


def build_series_episode_remap_table(
    real_coords: Set[Coord],
    candidate_coords: Set[Coord],
    episode_group_details: Sequence[Mapping[str, object]] = (),
) -> SeriesRemapResolution:
    """Resolve `candidate_coords` to canonical `real_coords` via Tier 1, Tier 2, and Tier 3."""
    coord_to_target: Dict[Coord, Coord] = {}
    method_by_coord: Dict[Coord, str] = {}

    for c in candidate_coords:
        if c in real_coords:
            coord_to_target[c] = c
            method_by_coord[c] = "canonical"

    needs_remap = any(c not in real_coords for c in candidate_coords)
    if not needs_remap:
        return SeriesRemapResolution(coord_to_target=coord_to_target, method_by_coord=method_by_coord)

    grp_res = _try_resolve_via_episode_groups(real_coords, candidate_coords, episode_group_details)
    if grp_res is not None:
        grp_map, grp_label = grp_res
        for src, dst in grp_map.items():
            coord_to_target[src] = dst
            method_by_coord[src] = grp_label
        return SeriesRemapResolution(
            coord_to_target=coord_to_target,
            method_by_coord=method_by_coord,
            group_label=grp_label,
        )

    bij_map = _try_resolve_single_season_bijection(real_coords, candidate_coords)
    if bij_map is not None:
        for src, dst in bij_map.items():
            coord_to_target[src] = dst
            method_by_coord[src] = "single_season_contiguous_bijection"
        return SeriesRemapResolution(
            coord_to_target=coord_to_target,
            method_by_coord=method_by_coord,
            group_label="single_season_contiguous_bijection",
        )

    return SeriesRemapResolution(coord_to_target=coord_to_target, method_by_coord=method_by_coord)


async def preload_real_episodes_for_bingers_series(
    db: Session,
    series_ids: Sequence[int],
    existing_episodes_by_series: Mapping[int, Sequence[TMDBEpisode]],
) -> None:
    """Ensure every series referenced by episode watches/ratings has real TMDB episodes synced before matching."""
    from backend.domains.trackers import service

    to_sync = [
        sid
        for sid in dict.fromkeys(series_ids)
        if not has_real_tmdb_episodes(existing_episodes_by_series.get(sid, ()))
    ]
    if not to_sync:
        return

    for sid in to_sync:
        try:
            await service.sync_tmdb_series_lazy(db, sid)
        except Exception as exc:
            logger.warning("Pre-sync episodi TMDB Bingers fallito per serie %s: %s", sid, repr(exc))


def reload_episodes_cache_for_series(
    db: Session,
    series_ids: Sequence[int],
    chunk_size: int = 500,
) -> Tuple[Dict[Tuple[int, int, int], TMDBEpisode], Dict[int, List[TMDBEpisode]]]:
    """Batch-load non-placeholder `TMDBEpisode` rows for `series_ids` in O(1) queries."""
    ep_cache: Dict[Tuple[int, int, int], TMDBEpisode] = {}
    by_series: Dict[int, List[TMDBEpisode]] = {}
    unique_ids = list(dict.fromkeys(series_ids))
    for i in range(0, len(unique_ids), chunk_size):
        chunk = unique_ids[i : i + chunk_size]
        rows = db.execute(select(TMDBEpisode).where(TMDBEpisode.series_tmdb_id.in_(chunk))).scalars().all()
        for ep in rows:
            by_series.setdefault(ep.series_tmdb_id, []).append(ep)
            if not is_bingers_placeholder_episode(ep):
                ep_cache[(ep.series_tmdb_id, ep.season_number, ep.episode_number)] = ep
    return ep_cache, by_series
