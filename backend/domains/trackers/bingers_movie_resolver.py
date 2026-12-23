"""
Deterministic TMDB Movie 404 fallback resolver & skipped-movie reporting helpers
for Bingers CSV/ZIP imports (`v15.9.13`).
- Never creates placeholder `TMDBMovie` rows in `tmdb_movies`.
- When `/movie/{id}` returns `404` on TMDB (stale/deleted ID in Bingers export) and the CSV
  row carries a title, attempts an exact normalized title + release year (`±1`) match via
  TMDB `/search/movie`, persisting the resolved real movie only if the match is unambiguous.
"""
from __future__ import annotations

import logging
from typing import Any, Dict, List, Mapping, Optional, Set

import httpx

from backend.domains.trackers import movie_service
from backend.domains.trackers.letterboxd_resolver import normalize_title
from backend.domains.trackers.models import TMDBMovie
from backend.domains.trackers.tmdb_resilience import format_tmdb_error

logger = logging.getLogger(__name__)


def _clip(value: Optional[str], max_len: int) -> Optional[str]:
    if value is None:
        return None
    return value[:max_len]


def build_tmdb_movie_from_raw(tmdb_id: int, raw: Dict[str, Any]) -> TMDBMovie:
    movie = TMDBMovie(
        tmdb_id=tmdb_id,
        title=_clip(
            raw.get("title") or raw.get("original_title") or f"Film {tmdb_id}", 255
        )
        or f"Film {tmdb_id}",
    )
    movie_service.populate_tmdb_movie_from_raw(movie, raw)
    movie.title = _clip(movie.title, 255) or f"Film {tmdb_id}"
    movie.original_title = _clip(movie.original_title, 255)
    movie.genres = _clip(movie.genres, 255)
    movie.collection_name = _clip(movie.collection_name, 255)
    return movie


def record_skipped_bingers_movie(
    result: Dict[str, Any],
    tmdb_id: int,
    row: Mapping[str, str],
    source: str,
) -> None:
    skipped_list: List[Dict[str, Any]] = result.setdefault("skipped_unmatched_movies", [])
    already = any(
        item.get("tmdb_id") == tmdb_id and item.get("source") == source
        for item in skipped_list
    )
    if not already:
        title = (row.get("title") or row.get("original_title") or f"Film {tmdb_id}").strip()
        year_str = (row.get("year") or "").strip() or None
        skipped_list.append(
            {
                "tmdb_id": tmdb_id,
                "title": title,
                "year": year_str,
                "source": source,
            }
        )
    result["skipped_unmatched_movies_count"] = len(skipped_list)
    unique_movie_ids = {int(item["tmdb_id"]) for item in skipped_list if "tmdb_id" in item}
    result["movies_skipped"] = len(unique_movie_ids)


def pick_unique_exact_movie_candidate(
    candidates: List[Dict[str, Any]],
    target_norms: Set[str],
    target_year: Optional[int],
) -> Optional[int]:
    """
    Pick a TMDB movie ID from `/search/movie` candidates ONLY when deterministic:
    - Normalized `title` or `original_title` must equal one of `target_norms` exactly;
    - If `target_year` is present:
        * First look for exact year (`diff == 0`): if a single movie matches (or one clearly
          dominates popularity >= 5x over obscure homonyms), return it; if multiple tied, return None.
        * Otherwise look for `diff == 1` (festival vs theatrical release): return ONLY if unique.
    - If `target_year` is absent: return ONLY if a single candidate matches `target_norms` exactly.
    """
    if not candidates or not target_norms:
        return None

    exact_year_matches: List[Dict[str, Any]] = []
    near_year_matches: List[Dict[str, Any]] = []
    no_year_matches: List[Dict[str, Any]] = []
    seen_ids: Set[int] = set()

    for cand in candidates:
        cid = cand.get("id")
        if not isinstance(cid, int) or cid in seen_ids or cand.get("adult") is True:
            continue
        c_norms = {
            n
            for n in (
                normalize_title(cand.get("title")),
                normalize_title(cand.get("original_title")),
            )
            if n
        }
        if not (c_norms & target_norms):
            continue

        seen_ids.add(cid)
        rel = (cand.get("release_date") or "").strip()
        c_year = int(rel[:4]) if len(rel) >= 4 and rel[:4].isdigit() else None

        if target_year is not None:
            if c_year is None:
                continue
            diff = abs(c_year - target_year)
            if diff == 0:
                exact_year_matches.append(cand)
            elif diff == 1:
                near_year_matches.append(cand)
        else:
            no_year_matches.append(cand)

    if target_year is not None:
        if len(exact_year_matches) == 1:
            return int(exact_year_matches[0]["id"])
        if len(exact_year_matches) > 1:
            ranked = sorted(
                exact_year_matches,
                key=lambda x: float(x.get("popularity") or 0.0),
                reverse=True,
            )
            p0 = float(ranked[0].get("popularity") or 0.0)
            p1 = float(ranked[1].get("popularity") or 0.0)
            if p0 > 0 and p0 >= max(5.0, p1 * 5.0):
                return int(ranked[0]["id"])
            return None
        if len(near_year_matches) == 1:
            return int(near_year_matches[0]["id"])
        return None

    if len(no_year_matches) == 1:
        return int(no_year_matches[0]["id"])
    return None


async def search_replacement_movie_for_404(
    client: httpx.AsyncClient,
    headers: Mapping[str, str],
    row: Mapping[str, str],
) -> Optional[int]:
    """Query TMDB `/search/movie` (`en-US` then `it-IT`) to resolve a stale 404 Bingers movie ID."""
    raw_title = (row.get("title") or row.get("original_title") or "").strip()
    raw_orig = (row.get("original_title") or "").strip()
    target_norms = {n for n in (normalize_title(raw_title), normalize_title(raw_orig)) if n}
    if not raw_title or not target_norms:
        return None

    year_str = (row.get("year") or "").strip()
    target_year = (
        int(year_str)
        if year_str.isdigit() and 1880 <= int(year_str) <= 2100
        else None
    )
    search_url = f"{movie_service.TMDB_BASE_URL}/search/movie"

    collected: List[Dict[str, Any]] = []
    for lang in ("en-US", "it-IT"):
        try:
            resp = await client.get(
                search_url,
                headers=headers,
                params={
                    "query": raw_title,
                    "language": lang,
                    "include_adult": "false",
                    "page": 1,
                },
            )
            if resp.status_code == 200:
                collected.extend(resp.json().get("results") or [])
        except Exception as exc:
            logger.warning(
                "Ricerca fallback TMDB per film '%s' (%s) fallita: %s",
                raw_title,
                lang,
                format_tmdb_error(exc),
            )
        matched = pick_unique_exact_movie_candidate(collected, target_norms, target_year)
        if matched is not None:
            return matched

    return None
