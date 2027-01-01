"""
Helper puri di formattazione e arrotondamento per la Sezione Amici unificata (Blocco 4D / 7B-3).
"""
from __future__ import annotations

from datetime import date, datetime, timezone
import math
from typing import Dict, Optional, Tuple

from backend.domains.trackers.friends_section_queries import ROME_TZ
from backend.domains.trackers.friends_section_schemas import FriendsMediaType

_STATUS_LABELS: Dict[str, Dict[str, str]] = {
    "movie": {"watched": "Visto", "to_watch": "Da vedere", "dropped": "Abbandonato"},
    "series": {
        "watching": "In corso",
        "completed": "Completata",
        "plan_to_watch": "Da iniziare",
        "on_hold": "In pausa",
        "dropped": "Abbandonata",
    },
    "episode": {"watched": "Vista"},
    "book": {
        "read": "Letto",
        "reading": "In lettura",
        "to_read": "Da leggere",
        "on_hold": "In pausa",
        "dropped": "Abbandonato",
    },
}


def round_to_half_star(stars: float) -> float:
    """Arrotonda una media in stelle (0..5) al mezzo punto coerente con `ratingUtils.ts`."""
    floor_val = math.floor(stars)
    frac = stars - floor_val
    if 0.25 <= frac <= 0.75:
        return float(floor_val + 0.5)
    if frac > 0.75:
        return float(floor_val + 1.0)
    return float(floor_val)


def format_italian_stars(stars: float) -> str:
    """Formatta il numero preciso a 1 decimale con virgola italiana (es. `4.2` -> `'4,2'`)."""
    return f"{stars:.1f}".replace(".", ",")


def rating_metrics_from_10(
    avg_rating_10: Optional[float],
) -> Tuple[Optional[float], Optional[float], Optional[float], Optional[str]]:
    if avg_rating_10 is None or avg_rating_10 <= 0:
        return None, None, None, None
    exact_stars = float(avg_rating_10) / 2.0
    rounded_stars_1 = round(exact_stars, 1)
    return (
        round(float(avg_rating_10), 2),
        rounded_stars_1,
        round_to_half_star(exact_stars),
        format_italian_stars(rounded_stars_1),
    )


def to_rome_date(dt: Optional[datetime]) -> Optional[date]:
    if dt is None:
        return None
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(ROME_TZ).date()


def build_status_label(media_type: FriendsMediaType, raw_status: str) -> str:
    norm = (raw_status or "").strip().lower()
    return _STATUS_LABELS.get(media_type, {}).get(norm, raw_status or "")


def build_activity_label(
    media_type: FriendsMediaType,
    raw_status: str,
    activity_count: int,
) -> str:
    if activity_count > 0:
        if media_type == "movie":
            return "Visto 1 volta" if activity_count == 1 else f"Visto {activity_count} volte"
        if media_type in ("series", "episode"):
            return "Vista 1 volta" if activity_count == 1 else f"Vista {activity_count} volte"
        return "Letto 1 volta" if activity_count == 1 else f"Letto {activity_count} volte"
    return build_status_label(media_type, raw_status)


def build_reviews_label(media_type: FriendsMediaType, logs_count: int) -> Optional[str]:
    if media_type != "series" or logs_count <= 0:
        return None
    return "1 recensione" if logs_count == 1 else f"{logs_count} recensioni"
