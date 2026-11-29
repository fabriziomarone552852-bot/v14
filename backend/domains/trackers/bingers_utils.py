"""
Shared utilities for Bingers CSV/ZIP import & export (TV Series & Movies).
"""

import io
import zipfile
import logging
from datetime import date, datetime, timezone
from typing import Dict, List, Optional, Tuple

from fastapi import UploadFile
from sqlalchemy import select
from sqlalchemy.orm import Session

from backend.domains.trackers.models import TMDBSeries, TMDBMovie
from backend.domains.trackers import service, movie_service

logger = logging.getLogger(__name__)


def ensure_utc(dt: Optional[datetime]) -> Optional[datetime]:
    """Ensure a datetime object is timezone-aware in UTC for safe arithmetic."""
    if dt is None:
        return None
    if dt.tzinfo is None:
        return dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(timezone.utc)


def timestamps_match_within(
    dt1: Optional[datetime], dt2: Optional[datetime], tolerance_seconds: float = 60.0
) -> bool:
    """Safely compare two datetimes (aware or naive) within a given tolerance."""
    u1 = ensure_utc(dt1)
    u2 = ensure_utc(dt2)
    if u1 is None or u2 is None:
        return False
    return abs((u1 - u2).total_seconds()) < tolerance_seconds


def parse_iso_datetime(date_str: Optional[str]) -> Optional[datetime]:
    """Parse ISO datetime string with timezone awareness."""
    if not date_str:
        return None
    cleaned = date_str.strip()
    if not cleaned:
        return None
    try:
        if cleaned.endswith("Z"):
            cleaned = cleaned[:-1] + "+00:00"
        parsed = datetime.fromisoformat(cleaned)
        return ensure_utc(parsed)
    except Exception:
        try:
            d = datetime.strptime(cleaned[:10], "%Y-%m-%d")
            return d.replace(tzinfo=timezone.utc)
        except Exception:
            return None


def format_iso_datetime(dt: Optional[datetime]) -> str:
    """Format datetime as ISO 8601 with Z suffix."""
    utc_dt = ensure_utc(dt)
    if not utc_dt:
        return ""
    return utc_dt.strftime("%Y-%m-%dT%H:%M:%S.%f")[:-3] + "Z"


def bingers_to_vita_rating(rating_str: str) -> Optional[Tuple[float, float]]:
    """
    Convert Bingers rating (1.0 - 5.0 stars) to Vita DB rating (1.0 - 10.0 half-stars).
    Returns (raw_bingers_rating, vita_db_rating) or None if invalid.
    """
    normalized = rating_str.strip().replace(",", ".")
    if not normalized:
        return None
    try:
        raw_rating = float(normalized)
    except ValueError:
        return None

    raw_rating = max(0.5, min(5.0, raw_rating))
    vita_rating = round(raw_rating * 2.0, 1)
    if vita_rating.is_integer():
        vita_rating = float(int(vita_rating))
    return raw_rating, vita_rating


def vita_to_bingers_rating(vita_rating: Optional[float]) -> float | int:
    """Convert Vita DB rating (1.0 - 10.0) back to Bingers 1-5 stars scale."""
    b_rating = round((vita_rating or 0.0) / 2.0, 2)
    return int(b_rating) if b_rating.is_integer() else b_rating


def _categorize_and_store_csv(filename: str, text: str, csv_map: Dict[str, str]) -> None:
    """Classifies a CSV filename into its canonical Bingers bucket."""
    name = filename.lower()
    if "library" in name or "media" in name:
        csv_map["library"] = text
    elif "watch" in name or "episode" in name:
        csv_map["watches"] = text
    elif "rating" in name or "vote" in name:
        csv_map["ratings"] = text
    elif "list" in name:
        csv_map["lists"] = text


async def extract_csv_contents_from_upload(files: List[UploadFile]) -> Dict[str, str]:
    """
    Extracts text contents of CSV files from either:
    1) A single uploaded .zip archive containing the CSVs.
    2) Multiple uploaded .csv files.
    """
    csv_map: Dict[str, str] = {}

    for file in files:
        filename = (file.filename or "").lower()
        content = await file.read()

        if filename.endswith(".zip"):
            try:
                with zipfile.ZipFile(io.BytesIO(content)) as z:
                    for zip_info in z.infolist():
                        inner_name = zip_info.filename.lower()
                        if inner_name.endswith(".csv"):
                            with z.open(zip_info) as f:
                                text = f.read().decode("utf-8-sig", errors="replace")
                                _categorize_and_store_csv(inner_name, text, csv_map)
            except Exception as e:
                logger.error(f"Errore apertura archivio ZIP {filename}: {e}")
        elif filename.endswith(".csv"):
            text = content.decode("utf-8-sig", errors="replace")
            _categorize_and_store_csv(filename, text, csv_map)

    return csv_map


async def ensure_tmdb_series(
    db: Session,
    tmdb_id: int,
    row: Dict[str, str],
    cache: Dict[int, TMDBSeries],
) -> TMDBSeries:
    """Ensure TMDBSeries exists locally, syncing lazily from TMDB with fallback."""
    if tmdb_id in cache:
        return cache[tmdb_id]

    tmdb_series = db.execute(
        select(TMDBSeries).where(TMDBSeries.tmdb_id == tmdb_id)
    ).scalar_one_or_none()

    if not tmdb_series:
        db.flush()
        try:
            tmdb_series = await service.sync_tmdb_series_lazy(db, tmdb_id)
        except Exception as e:
            logger.warning(f"Impossibile sincronizzare serie TMDB id {tmdb_id}: {e}")
            title = row.get("title") or row.get("original_title") or f"Serie {tmdb_id}"
            tmdb_series = TMDBSeries(
                tmdb_id=tmdb_id,
                title=title,
                original_title=row.get("original_title"),
                last_sync_at=datetime.now(timezone.utc),
            )
            db.add(tmdb_series)
            db.flush()

    cache[tmdb_id] = tmdb_series
    return tmdb_series


async def ensure_tmdb_movie(
    db: Session,
    tmdb_id: int,
    row: Dict[str, str],
    cache: Dict[int, TMDBMovie],
) -> TMDBMovie:
    """Ensure TMDBMovie exists locally, syncing lazily from TMDB with fallback."""
    if tmdb_id in cache:
        return cache[tmdb_id]

    tmdb_movie = db.execute(
        select(TMDBMovie).where(TMDBMovie.tmdb_id == tmdb_id)
    ).scalar_one_or_none()

    if not tmdb_movie:
        db.flush()
        try:
            tmdb_movie = await movie_service.sync_tmdb_movie_metadata(db, tmdb_id)
        except Exception as e:
            logger.warning(f"Impossibile sincronizzare film TMDB id {tmdb_id}: {e}")
            title = row.get("title") or row.get("original_title") or f"Film {tmdb_id}"
            year_str = (row.get("year") or "").strip()
            fallback_release = (
                date(int(year_str), 1, 1)
                if year_str.isdigit() and 1880 <= int(year_str) <= 2100
                else None
            )
            tmdb_movie = TMDBMovie(
                tmdb_id=tmdb_id,
                title=title,
                original_title=row.get("original_title"),
                release_date=fallback_release,
                last_sync_at=datetime.now(timezone.utc),
            )
            db.add(tmdb_movie)
            db.flush()

    cache[tmdb_id] = tmdb_movie
    return tmdb_movie
