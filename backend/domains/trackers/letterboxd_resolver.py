"""
Letterboxd archive extraction, CSV parsing, and concurrent TMDB Movie resolution.
Ignores deleted/ and orphaned/ directories automatically.
"""

import asyncio
import csv
import io
import logging
import re
import unicodedata
import zipfile
from typing import Any, Dict, List, Optional, Set, Tuple

import httpx
from fastapi import UploadFile
from sqlalchemy import select
from sqlalchemy.orm import Session

from backend.domains.trackers.models import TMDBMovie
from backend.domains.trackers import movie_service
from backend.domains.trackers.tmdb_resilience import TMDB_TIMEOUT, format_tmdb_error

logger = logging.getLogger(__name__)

FilmLookupKey = Tuple[str, str]  # (normalized_title, year_str)


def normalize_title(title: Optional[str]) -> str:
    """Normalize a film title for reliable fuzzy/exact comparison across locales."""
    if not title:
        return ""
    decomposed = unicodedata.normalize("NFKD", title)
    ascii_only = "".join(ch for ch in decomposed if not unicodedata.combining(ch))
    cleaned = re.sub(r"[^a-z0-9]+", " ", ascii_only.lower()).strip()
    return cleaned


def make_film_key(name: Optional[str], year: Optional[str]) -> FilmLookupKey:
    return (normalize_title(name), (year or "").strip())


def _is_ignored_path(path: str) -> bool:
    normalized = path.replace("\\", "/").lower()
    parts = [p for p in normalized.split("/") if p]
    if any(p in ("deleted", "orphaned", "__macosx") for p in parts):
        return True
    if parts and parts[-1].startswith("._"):
        return True
    return False


def _store_letterboxd_csv(
    raw_path: str,
    text: str,
    buckets: Dict[str, str],
    lists_map: Dict[str, str],
) -> None:
    if _is_ignored_path(raw_path):
        return

    norm_path = raw_path.replace("\\", "/").lower().strip("/")
    parts = norm_path.split("/")
    basename = parts[-1]
    parent = parts[-2] if len(parts) >= 2 else ""

    if parent == "likes":
        if basename == "films.csv":
            buckets["likes_films"] = text
        return

    if parent == "lists":
        if basename.endswith(".csv"):
            lists_map[basename] = text
        return

    if basename == "watched.csv":
        buckets["watched"] = text
    elif basename == "watchlist.csv":
        buckets["watchlist"] = text
    elif basename == "diary.csv":
        buckets["diary"] = text
    elif basename == "ratings.csv":
        buckets["ratings"] = text
    elif basename == "reviews.csv":
        buckets["reviews"] = text
    elif basename == "films.csv":
        # Uploaded standalone from likes/films.csv
        buckets["likes_films"] = text
    elif basename.endswith(".csv"):
        # Check if it's a standalone Letterboxd list export file
        first_line = text.splitlines()[0].lower() if text.splitlines() else ""
        if "letterboxd list export" in first_line:
            lists_map[basename] = text


async def extract_letterboxd_contents(
    files: List[UploadFile],
) -> Tuple[Dict[str, str], Dict[str, str]]:
    """
    Extract Letterboxd CSV files from either a single .zip export or multiple .csv files.
    Returns (canonical_buckets, custom_lists_csv_map).
    """
    buckets: Dict[str, str] = {}
    lists_map: Dict[str, str] = {}

    for file in files:
        filename = file.filename or ""
        lower_name = filename.lower()
        content = await file.read()

        if lower_name.endswith(".zip"):
            try:
                with zipfile.ZipFile(io.BytesIO(content)) as z:
                    for info in z.infolist():
                        if info.is_dir():
                            continue
                        if not info.filename.lower().endswith(".csv"):
                            continue
                        if _is_ignored_path(info.filename):
                            continue
                        with z.open(info) as f:
                            text = f.read().decode("utf-8-sig", errors="replace")
                            _store_letterboxd_csv(info.filename, text, buckets, lists_map)
            except Exception as exc:
                logger.error(f"Errore apertura ZIP Letterboxd {filename}: {exc}")
        elif lower_name.endswith(".csv"):
            text = content.decode("utf-8-sig", errors="replace")
            _store_letterboxd_csv(filename, text, buckets, lists_map)

    return buckets, lists_map


def parse_letterboxd_list_csv(
    csv_text: str, fallback_filename: str
) -> Tuple[str, Optional[str], List[Tuple[str, str]]]:
    """
    Parse a Letterboxd custom list CSV (format v7+ with metadata header + items table).
    Returns (list_name, list_description, [(movie_name, movie_year), ...]).
    """
    rows = list(csv.reader(io.StringIO(csv_text)))
    fallback_name = re.sub(r"\.csv$", "", fallback_filename, flags=re.IGNORECASE)
    fallback_name = fallback_name.replace("-", " ").replace("_", " ").strip().title() or "Lista Letterboxd"

    list_name = fallback_name
    list_desc: Optional[str] = None
    items: List[Tuple[str, str]] = []

    items_header_idx: Optional[int] = None

    for idx, row in enumerate(rows):
        if not row:
            continue
        lower_cells = [c.strip().lower() for c in row]

        # Metadata header row: Date,Name,Tags,URL,Description
        if "name" in lower_cells and "description" in lower_cells and "position" not in lower_cells:
            if idx + 1 < len(rows) and rows[idx + 1]:
                meta_row = rows[idx + 1]
                name_i = lower_cells.index("name")
                desc_i = lower_cells.index("description")
                if name_i < len(meta_row) and meta_row[name_i].strip():
                    list_name = meta_row[name_i].strip()
                if desc_i < len(meta_row) and meta_row[desc_i].strip():
                    list_desc = meta_row[desc_i].strip()

        # Film items header row: Position,Name,Year,URL,Description
        if "position" in lower_cells and "name" in lower_cells and "year" in lower_cells:
            items_header_idx = idx
            break

    if items_header_idx is not None:
        header = [c.strip().lower() for c in rows[items_header_idx]]
        name_i = header.index("name")
        year_i = header.index("year")
        for row in rows[items_header_idx + 1 :]:
            if len(row) <= max(name_i, year_i):
                continue
            m_name = row[name_i].strip()
            m_year = row[year_i].strip()
            if m_name:
                items.append((m_name, m_year))

    return list_name, list_desc, items


def _score_tmdb_candidate(
    candidate: Dict[str, Any], target_norm: str, target_year: Optional[int]
) -> float:
    """Compute a deterministic match confidence score for a TMDB search candidate."""
    c_title = normalize_title(candidate.get("title"))
    c_orig = normalize_title(candidate.get("original_title"))
    c_rel = (candidate.get("release_date") or "").strip()
    c_year: Optional[int] = None
    if len(c_rel) >= 4 and c_rel[:4].isdigit():
        c_year = int(c_rel[:4])

    score = 0.0
    if c_title == target_norm or c_orig == target_norm:
        score += 100.0
    elif target_norm and (
        target_norm in c_title
        or c_title in target_norm
        or (c_orig and (target_norm in c_orig or c_orig in target_norm))
    ):
        score += 45.0
    else:
        return -100.0

    if target_year is not None and c_year is not None:
        diff = abs(c_year - target_year)
        if diff == 0:
            score += 80.0
        elif diff == 1:
            score += 35.0
        elif diff == 2:
            score += 5.0
        else:
            score -= 60.0

    popularity = float(candidate.get("popularity") or 0.0)
    score += min(popularity, 60.0) * 0.4
    return score


def _pick_best_candidate(
    candidates: List[Dict[str, Any]], target_norm: str, target_year: Optional[int]
) -> Optional[int]:
    best_id: Optional[int] = None
    best_score = 49.9  # Minimum confidence threshold
    for cand in candidates:
        cand_id = cand.get("id")
        if not isinstance(cand_id, int):
            continue
        sc = _score_tmdb_candidate(cand, target_norm, target_year)
        if sc > best_score:
            best_score = sc
            best_id = cand_id
    return best_id


def _load_local_movie_index_sync(
    db: Session,
) -> Tuple[Dict[FilmLookupKey, int], Set[int]]:
    local_rows = db.execute(
        select(
            TMDBMovie.tmdb_id,
            TMDBMovie.title,
            TMDBMovie.original_title,
            TMDBMovie.release_date,
        )
    ).all()
    local_index: Dict[FilmLookupKey, int] = {}
    existing_tmdb_ids: Set[int] = set()
    for mid, m_title, m_orig, m_rel in local_rows:
        existing_tmdb_ids.add(int(mid))
        yr = str(m_rel.year) if m_rel else ""
        if m_title:
            local_index[(normalize_title(m_title), yr)] = int(mid)
        if m_orig:
            local_index[(normalize_title(m_orig), yr)] = int(mid)
    return local_index, existing_tmdb_ids


def _persist_fetched_letterboxd_movies_sync(
    db: Session,
    detail_results: List[Tuple[int, Optional[dict]]],
) -> Set[int]:
    from sqlalchemy.exc import IntegrityError

    persisted_ids: Set[int] = set()
    for tid, raw_data in detail_results:
        if raw_data is None:
            continue
        existing = db.execute(
            select(TMDBMovie).where(TMDBMovie.tmdb_id == tid)
        ).scalar_one_or_none()
        if not existing:
            candidate = TMDBMovie(
                tmdb_id=tid,
                title=raw_data.get("title") or raw_data.get("original_title") or f"Film {tid}",
            )
            movie_service.populate_tmdb_movie_from_raw(candidate, raw_data)
            try:
                with db.begin_nested():
                    db.add(candidate)
                    db.flush()
                persisted_ids.add(tid)
                continue
            except IntegrityError:
                existing = db.execute(
                    select(TMDBMovie).where(TMDBMovie.tmdb_id == tid)
                ).scalar_one_or_none()
        if existing is not None:
            movie_service.populate_tmdb_movie_from_raw(existing, raw_data)
            db.flush()
            persisted_ids.add(tid)
    if persisted_ids:
        db.commit()
    return persisted_ids


async def resolve_and_sync_letterboxd_movies(
    db: Optional[Session],
    unique_films: Dict[FilmLookupKey, Tuple[str, str]],
) -> Tuple[Dict[FilmLookupKey, int], List[str]]:
    """
    Resolve all unique (Name, Year) tuples from Letterboxd to TMDB IDs and
    ensure each matched movie is stored in tmdb_movies (localized in it-IT).
    Returns (resolved_key_to_tmdb_id, unmatched_labels).
    """
    from backend.core.concurrency import run_with_db_in_thread

    resolved: Dict[FilmLookupKey, int] = {}
    unmatched: List[str] = []

    if not unique_films:
        return resolved, unmatched

    # 1. Pre-match against already cached local tmdb_movies in worker thread
    local_index, existing_tmdb_ids = await run_with_db_in_thread(
        _load_local_movie_index_sync,
        db=db,
    )

    to_search: List[Tuple[FilmLookupKey, str, str]] = []
    for key, (raw_name, raw_year) in unique_films.items():
        if key in local_index:
            resolved[key] = local_index[key]
        else:
            to_search.append((key, raw_name, raw_year))

    if not to_search:
        return resolved, unmatched

    headers = movie_service.get_tmdb_headers()
    sem = asyncio.Semaphore(8)

    async def _search_one(
        client: httpx.AsyncClient, key: FilmLookupKey, name: str, year_str: str
    ) -> Tuple[FilmLookupKey, str, str, Optional[int]]:
        target_norm = key[0]
        target_year = int(year_str) if year_str.isdigit() else None
        search_url = f"{movie_service.TMDB_BASE_URL}/search/movie"

        async with sem:
            try:
                # Primary query: English/international title + exact release year
                params: Dict[str, Any] = {
                    "query": name,
                    "language": "en-US",
                    "include_adult": "false",
                    "page": 1,
                }
                if target_year is not None:
                    params["primary_release_year"] = target_year

                resp = await client.get(search_url, headers=headers, params=params)
                candidates = resp.json().get("results", []) if resp.status_code == 200 else []
                best_id = _pick_best_candidate(candidates, target_norm, target_year)

                # Fallback query without year filter (festival vs theatrical year ±1)
                if best_id is None and target_year is not None:
                    params.pop("primary_release_year", None)
                    resp2 = await client.get(search_url, headers=headers, params=params)
                    cand2 = resp2.json().get("results", []) if resp2.status_code == 200 else []
                    best_id = _pick_best_candidate(cand2, target_norm, target_year)

                return key, name, year_str, best_id
            except Exception as exc:
                logger.warning(
                    "Errore ricerca TMDB Letterboxd per '%s' (%s): %s",
                    name,
                    year_str,
                    format_tmdb_error(exc),
                )
                return key, name, year_str, None

    async with httpx.AsyncClient(timeout=TMDB_TIMEOUT) as client:
        search_results = await asyncio.gather(
            *[_search_one(client, key, name, yr) for key, name, yr in to_search]
        )

        ids_to_fetch: Set[int] = set()
        pending_matches: List[Tuple[FilmLookupKey, str, str, int]] = []
        for key, name, yr, matched_id in search_results:
            if matched_id is not None:
                if matched_id in existing_tmdb_ids:
                    resolved[key] = matched_id
                else:
                    ids_to_fetch.add(matched_id)
                    pending_matches.append((key, name, yr, matched_id))
            else:
                label = f"{name} ({yr})" if yr else name
                unmatched.append(label)

        # Fetch full localized (it-IT) details concurrently for new TMDB movies
        async def _fetch_detail(tmdb_id: int) -> Tuple[int, Optional[dict]]:
            detail_url = f"{movie_service.TMDB_BASE_URL}/movie/{tmdb_id}"
            detail_params = {
                "language": "it-IT",
                "append_to_response": "release_dates,credits,recommendations,watch/providers",
            }
            async with sem:
                try:
                    resp = await client.get(detail_url, headers=headers, params=detail_params)
                    if resp.status_code == 200:
                        return tmdb_id, resp.json()
                except Exception as exc:
                    logger.warning(
                        "Errore fetch dettagli TMDB film %s: %s",
                        tmdb_id,
                        format_tmdb_error(exc),
                    )
                return tmdb_id, None

        persisted_ids: Set[int] = set()
        if ids_to_fetch:
            detail_results = await asyncio.gather(
                *[_fetch_detail(tid) for tid in ids_to_fetch]
            )
            persisted_ids = await run_with_db_in_thread(
                _persist_fetched_letterboxd_movies_sync,
                list(detail_results),
                db=db,
            )

        # Record in `resolved` ONLY movies confirmed present in `tmdb_movies` (prevents FK IntegrityError!)
        for key, name, yr, matched_id in pending_matches:
            if matched_id in persisted_ids or matched_id in existing_tmdb_ids:
                resolved[key] = matched_id
            else:
                label = f"{name} ({yr})" if yr else name
                unmatched.append(label)

    return resolved, unmatched
