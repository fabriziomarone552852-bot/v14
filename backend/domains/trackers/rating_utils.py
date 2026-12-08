"""
Shared rating scale conversion and statistics helpers for all Tracker domains
(TV Series, Movies, and any future media trackers).

Canonical storage convention in DB (`User*Log.rating`):
- Scale `1.0 .. 10.0` (where each unit = half a star: 1 -> 0.5★, 2 -> 1.0★, ..., 10 -> 5.0★).
- UI, stats distributions, rankings, genre averages, and rewatch cards always use `0.5 .. 5.0` stars.
"""

from typing import Any, Dict, Iterable, List, Optional

HALF_STAR_BUCKETS: tuple[float, ...] = tuple(r / 2.0 for r in range(1, 11))


def db_rating_to_stars(raw_rating: Optional[float]) -> Optional[float]:
    """Convert a DB rating (1..10 scale) to UI stars (0.5..5.0 scale)."""
    if raw_rating is None or raw_rating <= 0:
        return None
    return float(raw_rating) / 2.0


def snap_stars_to_half_step(stars: float) -> Optional[float]:
    """Snap a star rating to the nearest 0.5 step within [0.5, 5.0]."""
    if stars <= 0:
        return None
    stepped = round(stars * 2.0) / 2.0
    if stepped < 0.5:
        return 0.5
    if stepped > 5.0:
        return 5.0
    return stepped


def build_half_star_distribution(raw_ratings: Iterable[Optional[float]]) -> List[Dict[str, Any]]:
    """
    Build the canonical 10-bucket half-star distribution (0.5, 1.0, ..., 5.0)
    from raw DB ratings (1..10 scale).
    """
    counts: Dict[float, int] = {bucket: 0 for bucket in HALF_STAR_BUCKETS}
    for raw in raw_ratings:
        stars = db_rating_to_stars(raw)
        if stars is None:
            continue
        bucket = snap_stars_to_half_step(stars)
        if bucket is not None and bucket in counts:
            counts[bucket] += 1

    return [{"rating": bucket, "count": counts[bucket]} for bucket in HALF_STAR_BUCKETS]


def compute_average_star_rating(
    raw_ratings: Iterable[Optional[float]],
    decimals: int = 1,
) -> Optional[float]:
    """Convert raw DB ratings (1..10) to 0.5..5.0 stars and return their rounded average."""
    stars_list = [s for r in raw_ratings if (s := db_rating_to_stars(r)) is not None]
    if not stars_list:
        return None
    return round(sum(stars_list) / len(stars_list), decimals)
