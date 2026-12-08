"""
Shared helpers for TV Series statistics, episode runtime resolution, and 365-day watchlist forecast.
"""

from datetime import date, datetime, timedelta, timezone
from typing import Any, Dict, Iterable, List, Optional, Sequence, Set

from backend.domains.trackers.models import TMDBEpisode, TMDBSeries, UserSeriesTracking
from backend.domains.trackers.stats_period_utils import (
    compute_forecast_from_pace,
    ensure_utc,
)

DEFAULT_EPISODE_RUNTIME = 45


def resolve_episode_runtime(
    ep: Optional[TMDBEpisode],
    fallback: int = DEFAULT_EPISODE_RUNTIME,
) -> int:
    """Return the stored TMDB episode runtime in minutes, falling back to default if missing."""
    if ep is not None and isinstance(ep.runtime, int) and ep.runtime > 0:
        return ep.runtime
    return fallback


def is_episode_released_for_forecast(
    ep: TMDBEpisode,
    series_tmdb_status: Optional[str],
    today: date,
) -> bool:
    """
    Determine whether an episode counts as currently available/released for watchlist backlog:
    - Excludes Season 0 specials
    - Excludes episodes with a future air_date (> today)
    - Excludes undated TBA episodes on ongoing ('Returning Series') shows
    """
    if (ep.season_number or 0) <= 0:
        return False
    if ep.air_date is not None and ep.air_date > today:
        return False
    if ep.air_date is None and series_tmdb_status == "Returning Series":
        return False
    return True


def compute_series_watchlist_forecast(
    trackings: Sequence[UserSeriesTracking],
    series_map: Dict[int, TMDBSeries],
    series_episodes_map: Dict[int, List[TMDBEpisode]],
    watched_ep_ids: Set[int],
    watched_eps_by_series: Dict[int, int],
    minutes_in_window: int,
    now: datetime,
    window_days: int = 365,
    minutes_last_year: Optional[int] = None,
) -> Dict[str, Any]:
    """
    Compute realistic watchlist completion forecast using:
    - Real remaining minutes from released regular episodes in `tmdb_episodes`
    - Rolling 365-day pace (default) or custom period pace (`minutes_in_window / window_days`)
    - Returns `estimated_date = None` (rendered as 'N/A') when remaining == 0 or pace == 0.
    """
    today = now.date()
    remaining_minutes = 0
    effective_minutes = minutes_last_year if minutes_last_year is not None else minutes_in_window

    for t in trackings:
        if t.status not in ("to_watch", "watching"):
            continue
        s = series_map.get(t.series_tmdb_id)
        s_status = s.tmdb_status if s else None
        regular_eps = series_episodes_map.get(t.series_tmdb_id)

        if regular_eps:
            for ep in regular_eps:
                if ep.id in watched_ep_ids:
                    continue
                if is_episode_released_for_forecast(ep, s_status, today):
                    remaining_minutes += resolve_episode_runtime(ep)
        else:
            tot_eps = s.total_episodes if (s and s.total_episodes) else 10
            watched = watched_eps_by_series.get(t.series_tmdb_id, 0)
            remaining_minutes += max(tot_eps - watched, 0) * DEFAULT_EPISODE_RUNTIME

    estimated_date, daily_pace_minutes = compute_forecast_from_pace(
        remaining_minutes=remaining_minutes,
        minutes_in_window=effective_minutes,
        window_days=window_days,
        now=now,
    )

    return {
        "estimated_date": estimated_date,
        "remaining_minutes": remaining_minutes,
        "daily_pace": daily_pace_minutes,
    }


def extract_series_episode_runtime_fallback(tmdb_data: Dict[str, Any]) -> Optional[int]:
    """Extract the first positive integer from TMDB's `episode_run_time` list, if any."""
    raw_list = tmdb_data.get("episode_run_time") or []
    for item in raw_list:
        if isinstance(item, (int, float)) and item > 0:
            return int(item)
    return None


def build_series_genre_stat_list(
    series_list: Sequence[TMDBSeries],
) -> List[Dict[str, Any]]:
    """Aggregate genre counts and percentages across distinct TV series."""
    genre_counts: Dict[str, int] = {}
    total_genres = 0
    for s in series_list:
        if s and s.genres:
            for g in s.genres.split(","):
                g_clean = g.strip()
                if g_clean:
                    genre_counts[g_clean] = genre_counts.get(g_clean, 0) + 1
                    total_genres += 1

    if total_genres == 0:
        return []

    return [
        {
            "genre": genre,
            "count": count,
            "percentage": round((count / total_genres) * 100, 1),
        }
        for genre, count in sorted(genre_counts.items(), key=lambda x: x[1], reverse=True)
    ]
