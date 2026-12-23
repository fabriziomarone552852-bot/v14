"""
Pure in-memory breakdown builders for Movie Full Stats (`v15.9.13`, `TRACKERS-069`).
Extracted from `movie_stats_service.py` to keep every module compact (< 350 lines)
and strictly typed.
"""
from __future__ import annotations

from typing import Dict, Iterable, List, Optional, Tuple

from backend.domains.trackers.movie_schemas import (
    MovieGenreDistributionItem,
    MovieGenreRatingItem,
    MoviePlatformDistributionItem,
    MovieRatingDistributionItem,
    MovieRewatchItem,
    MovieTimeTrendItem,
    MovieTopItem,
)
from backend.domains.trackers.movie_stats_queries import TrackedMovieLiteRow
from backend.domains.trackers.rating_utils import build_half_star_distribution
from backend.domains.trackers.series_stats_temporal import MONTH_NAMES_ITA


def build_movie_ratings_and_rankings(
    *,
    log_ratings: Iterable[Optional[float]],
    film_rating_map: Dict[str, List[float]],
    overall_movie_ratings: Dict[str, List[float]],
    genre_ratings: Dict[str, List[float]],
    rewatch_titles_in_period: Dict[str, int],
) -> Tuple[
    List[MovieRatingDistributionItem],
    List[MovieTopItem],
    List[MovieGenreRatingItem],
    List[MovieRewatchItem],
    List[MovieRewatchItem],
]:
    raw_dist = build_half_star_distribution(log_ratings)
    ratings_dist = [
        MovieRatingDistributionItem(rating=float(item["rating"]), count=int(item["count"]))
        for item in raw_dist
    ]

    top_10 = [
        MovieTopItem(title=title, rating=round(sum(r_list) / len(r_list), 1))
        for title, r_list in film_rating_map.items()
    ]
    top_10.sort(key=lambda x: x.rating, reverse=True)
    top_10 = top_10[:10]

    ratings_by_genre = [
        MovieGenreRatingItem(genre=g, average_rating=round(sum(r) / len(r), 1))
        for g, r in genre_ratings.items()
    ]
    ratings_by_genre.sort(key=lambda x: x.average_rating, reverse=True)

    most_rewatched: List[MovieRewatchItem] = []
    guilty_pleasures: List[MovieRewatchItem] = []
    for title, total_cnt in rewatch_titles_in_period.items():
        r_list = film_rating_map.get(title) or overall_movie_ratings.get(title, [])
        avg_r = round(sum(r_list) / len(r_list), 1) if r_list else None
        item = MovieRewatchItem(title=title, rewatch_count=total_cnt, rating=avg_r)
        most_rewatched.append(item)
        if avg_r is not None:
            guilty_pleasures.append(item)

    most_rewatched.sort(key=lambda x: x.rewatch_count, reverse=True)
    most_rewatched = most_rewatched[:10]
    guilty_pleasures.sort(key=lambda x: x.rating if x.rating is not None else 99.0)
    guilty_pleasures = guilty_pleasures[:5]

    return ratings_dist, top_10, ratings_by_genre, most_rewatched, guilty_pleasures


def build_movie_distributions_and_trend(
    *,
    platform_counts: Dict[str, int],
    genre_counts: Dict[str, int],
    trackings: List[TrackedMovieLiteRow],
    period_active: bool,
    time_trend_map: Dict[str, Dict[int, Dict[str, int]]],
    now_year_str: str,
) -> Tuple[
    List[MoviePlatformDistributionItem],
    List[MovieGenreDistributionItem],
    List[MovieGenreDistributionItem],
    Dict[str, List[MovieTimeTrendItem]],
]:
    total_platform_logs = sum(platform_counts.values()) or 1
    platform_dist = [
        MoviePlatformDistributionItem(
            platform=name,
            percentage=round(cnt / total_platform_logs * 100, 1),
            count=cnt,
        )
        for name, cnt in sorted(platform_counts.items(), key=lambda x: x[1], reverse=True)
    ]

    total_genre_logs = sum(genre_counts.values()) or 1
    genres_distribution = [
        MovieGenreDistributionItem(
            genre=g,
            percentage=round((cnt / total_genre_logs) * 100, 1),
            count=cnt,
        )
        for g, cnt in sorted(genre_counts.items(), key=lambda x: x[1], reverse=True)
    ]

    genres_in_list_distribution: List[MovieGenreDistributionItem] = []
    if not period_active:
        list_genre_counts: Dict[str, int] = {}
        for t in trackings:
            if t.genres:
                for g in t.genres.split(","):
                    g_clean = g.strip()
                    if g_clean:
                        list_genre_counts[g_clean] = list_genre_counts.get(g_clean, 0) + 1
        total_list_genres = sum(list_genre_counts.values()) or 1
        genres_in_list_distribution = [
            MovieGenreDistributionItem(
                genre=g,
                percentage=round((cnt / total_list_genres) * 100, 1),
                count=cnt,
            )
            for g, cnt in sorted(list_genre_counts.items(), key=lambda x: x[1], reverse=True)
        ]

    if now_year_str not in time_trend_map:
        time_trend_map[now_year_str] = {
            i: {"count": 0, "minutes": 0} for i in range(12)
        }

    time_trend: Dict[str, List[MovieTimeTrendItem]] = {
        y_str: [
            MovieTimeTrendItem(
                period=MONTH_NAMES_ITA[idx],
                movies=m_dict[idx]["count"],
                hours=round(m_dict[idx]["minutes"] / 60.0, 1),
            )
            for idx in range(12)
        ]
        for y_str, m_dict in time_trend_map.items()
    }

    return platform_dist, genres_distribution, genres_in_list_distribution, time_trend
