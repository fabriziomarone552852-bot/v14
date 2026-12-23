"""
Statistiche, Analytics, Prossime Uscite e Calendario Visioni per il modulo Tracker Film (`v15.9.13`).
- Query SQLAlchemy Core `O(1)` (`movie_stats_queries.py`, zero ORM `TMDBMovie` / `UserMovieLog`).
- Esclusione automatica delle visioni appartenenti a film rimossi dalla libreria (`JOIN user_movie_tracking`).
- Fuso orario italiano `Europe/Rome` (`ZoneInfo("Europe/Rome")`, ora legale inclusa, zero `AT TIME ZONE` in SQL).
- Esclusione delle mezzanotti esatte (`00:00:00.000 UTC` o `00:00:00.000 Europe/Rome`) solo da `viewing_habits.by_hour`.
"""
from __future__ import annotations

from datetime import date, datetime, timedelta, timezone
from typing import Dict, List, Optional, Set
from zoneinfo import ZoneInfo

from sqlalchemy.orm import Session

from backend.domains.trackers.diary_cursor import rome_day_bounds_utc
from backend.domains.trackers.movie_schemas import (
    MovieDashboardStats,
    MovieFullStats,
    MovieWatchCalendarItemResponse,
    UpcomingMovieResponse,
)
from backend.domains.trackers.movie_stats_aggregators import (
    build_movie_distributions_and_trend,
    build_movie_ratings_and_rankings,
)
from backend.domains.trackers.movie_stats_queries import (
    MovieLogLiteRow,
    TrackedMovieLiteRow,
    fetch_movie_dashboard_stats_core,
    fetch_movie_watch_calendar_core,
    fetch_tracked_movies_lite,
    fetch_upcoming_movies_core,
    fetch_user_movie_logs_lite,
)
from backend.domains.trackers.rating_utils import db_rating_to_stars
from backend.domains.trackers.series_stats_temporal import (
    in_rome_period,
    normalize_rome_period,
)
from backend.domains.trackers.stats_period_utils import (
    WEEKDAYS_ITA,
    compute_effective_period_days,
    compute_forecast_from_pace,
    is_period_filtered,
)
from backend.domains.users.models import User

ROME_TZ = ZoneInfo("Europe/Rome")


def _resolve_now_utc(now_utc: Optional[datetime]) -> datetime:
    if now_utc is None:
        return datetime.now(timezone.utc)
    if now_utc.tzinfo is None:
        return now_utc.replace(tzinfo=timezone.utc)
    return now_utc.astimezone(timezone.utc)


def _is_synthetic_exact_midnight(dt_utc: datetime, dt_rome: datetime) -> bool:
    is_utc_zero = (
        dt_utc.hour == 0
        and dt_utc.minute == 0
        and dt_utc.second == 0
        and dt_utc.microsecond == 0
    )
    is_rome_zero = (
        dt_rome.hour == 0
        and dt_rome.minute == 0
        and dt_rome.second == 0
        and dt_rome.microsecond == 0
    )
    return is_utc_zero or is_rome_zero


def get_upcoming_movies(
    db: Session,
    current_user: User,
    start_date: Optional[date] = None,
    end_date: Optional[date] = None,
    *,
    now_utc: Optional[datetime] = None,
) -> List[UpcomingMovieResponse]:
    rows = fetch_upcoming_movies_core(db.connection(), current_user.id)
    today = _resolve_now_utc(now_utc).astimezone(ROME_TZ).date()
    cutoff_recent = today - timedelta(days=14)
    has_range = start_date is not None or end_date is not None

    upcoming_list: List[UpcomingMovieResponse] = []
    for r in rows:
        if not has_range and r.status != "to_watch":
            continue
        rel_date = r.italy_release_date or r.release_date
        if not rel_date:
            continue
        if has_range:
            if (start_date and rel_date < start_date) or (end_date and rel_date > end_date):
                continue
        elif rel_date < cutoff_recent:
            continue

        is_recent = cutoff_recent <= rel_date <= today
        days_since = (today - rel_date).days if is_recent else None
        upcoming_list.append(
            UpcomingMovieResponse(
                movie_tmdb_id=r.tmdb_id,
                title=r.title,
                poster_path=r.poster_path,
                backdrop_path=r.backdrop_path,
                release_date=r.release_date,
                italy_release_date=r.italy_release_date,
                is_recent_release=is_recent,
                days_since_release=days_since,
                is_watched=(r.status == "watched") if has_range else False,
            )
        )

    if has_range:
        upcoming_list.sort(key=lambda x: x.italy_release_date or x.release_date or date.min)
        return upcoming_list

    recent_movies = [m for m in upcoming_list if m.is_recent_release]
    future_movies = [m for m in upcoming_list if not m.is_recent_release]
    recent_movies.sort(
        key=lambda x: x.italy_release_date or x.release_date or date.min, reverse=True
    )
    future_movies.sort(key=lambda x: x.italy_release_date or x.release_date or date.max)
    return recent_movies + future_movies


def get_movie_dashboard_stats(
    db: Session,
    current_user: User,
    *,
    now_utc: Optional[datetime] = None,
) -> MovieDashboardStats:
    today_rome = _resolve_now_utc(now_utc).astimezone(ROME_TZ).date()
    year_start_utc, _ = rome_day_bounds_utc(date(today_rome.year, 1, 1))
    _, year_end_utc = rome_day_bounds_utc(date(today_rome.year, 12, 31))
    return fetch_movie_dashboard_stats_core(
        db.connection(),
        current_user.id,
        year_start_utc=year_start_utc,
        year_end_utc=year_end_utc,
    )


def get_movie_watch_calendar(
    db: Session,
    current_user: User,
    start_date: date,
    end_date: date,
) -> List[MovieWatchCalendarItemResponse]:
    return fetch_movie_watch_calendar_core(
        db.connection(), current_user.id, start_date, end_date
    )


def get_movie_full_stats(
    db: Session,
    current_user: User,
    start_date: Optional[date] = None,
    end_date: Optional[date] = None,
    *,
    now_utc: Optional[datetime] = None,
) -> MovieFullStats:
    conn = db.connection()
    trackings: List[TrackedMovieLiteRow] = fetch_tracked_movies_lite(conn, current_user.id)
    all_logs: List[MovieLogLiteRow] = fetch_user_movie_logs_lite(conn, current_user.id)
    movie_meta_by_id: Dict[int, TrackedMovieLiteRow] = {t.movie_tmdb_id: t for t in trackings}

    period_active = is_period_filtered(start_date, end_date)
    norm_start, norm_end, start_utc, end_utc_excl = normalize_rome_period(start_date, end_date)

    seen_movies_global: Set[int] = set()
    first_watch_log_ids: Set[int] = set()
    total_watch_counts_by_movie: Dict[int, int] = {}
    overall_movie_ratings: Dict[str, List[float]] = {}

    for l in all_logs:
        total_watch_counts_by_movie[l.movie_tmdb_id] = (
            total_watch_counts_by_movie.get(l.movie_tmdb_id, 0) + 1
        )
        if l.movie_tmdb_id not in seen_movies_global:
            seen_movies_global.add(l.movie_tmdb_id)
            first_watch_log_ids.add(l.log_id)
        meta = movie_meta_by_id.get(l.movie_tmdb_id)
        if meta is not None:
            s_rating = db_rating_to_stars(l.rating)
            if s_rating is not None:
                overall_movie_ratings.setdefault(meta.title, []).append(s_rating)

    logs = (
        [l for l in all_logs if in_rome_period(l.watched_at, start_utc, end_utc_excl)]
        if period_active
        else all_logs
    )
    watched_movie_ids_in_period = (
        sorted({l.movie_tmdb_id for l in logs}) if period_active else None
    )

    eff_now_utc = _resolve_now_utc(now_utc)
    now_rome = eff_now_utc.astimezone(ROME_TZ)
    today_rome = now_rome.date()
    one_month_ago = eff_now_utc - timedelta(days=30)
    one_year_ago = eff_now_utc - timedelta(days=365)

    total_minutes = 0
    days_counter_ita: Dict[str, float] = {}
    weekday_counts = [0] * 7
    hours_counter: Dict[str, float] = {}
    day_movie_count: Dict[date, int] = {}
    day_first_id: Dict[date, int] = {}
    time_trend_map: Dict[str, Dict[int, Dict[str, int]]] = {}

    movies_last_month = 0
    movies_last_year = 0
    minutes_last_month = 0
    minutes_last_year = 0

    film_rating_map: Dict[str, List[float]] = {}
    genre_ratings: Dict[str, List[float]] = {}
    genre_counts: Dict[str, int] = {}
    platform_counts: Dict[str, int] = {}
    rewatch_titles_in_period: Dict[str, int] = {}
    movie_first_watch_minutes = 0
    movie_rewatch_minutes = 0

    for l in logs:
        meta = movie_meta_by_id.get(l.movie_tmdb_id)
        m_runtime = meta.runtime if meta is not None else 100
        total_minutes += m_runtime

        if l.log_id in first_watch_log_ids:
            movie_first_watch_minutes += m_runtime
        else:
            movie_rewatch_minutes += m_runtime
            if meta is not None:
                total_cnt = total_watch_counts_by_movie.get(l.movie_tmdb_id, 2)
                rewatch_titles_in_period[meta.title] = max(
                    rewatch_titles_in_period.get(meta.title, 0), total_cnt
                )

        star_rating = db_rating_to_stars(l.rating)
        if meta is not None:
            if star_rating is not None:
                film_rating_map.setdefault(meta.title, []).append(star_rating)
            if meta.genres:
                for g in meta.genres.split(","):
                    g_clean = g.strip()
                    if g_clean:
                        genre_counts[g_clean] = genre_counts.get(g_clean, 0) + 1
                        if star_rating is not None:
                            genre_ratings.setdefault(g_clean, []).append(star_rating)
        if l.platform_name:
            platform_counts[l.platform_name] = platform_counts.get(l.platform_name, 0) + 1

        if l.watched_at is not None:
            w_utc = l.watched_at
            if w_utc >= one_month_ago:
                movies_last_month += 1
                minutes_last_month += m_runtime
            if w_utc >= one_year_ago:
                movies_last_year += 1
                minutes_last_year += m_runtime

            w_rome = w_utc.astimezone(ROME_TZ)
            d_rome = w_rome.date()
            day_movie_count[d_rome] = day_movie_count.get(d_rome, 0) + 1
            if d_rome not in day_first_id or l.log_id < day_first_id[d_rome]:
                day_first_id[d_rome] = l.log_id

            wd_idx = w_rome.weekday()
            wd_name = WEEKDAYS_ITA[wd_idx]
            days_counter_ita[wd_name] = days_counter_ita.get(wd_name, 0.0) + 1.0
            weekday_counts[wd_idx] += 1

            if not _is_synthetic_exact_midnight(w_utc, w_rome):
                h_str = str(w_rome.hour)
                hours_counter[h_str] = hours_counter.get(h_str, 0) + 1

            y_str = str(w_rome.year)
            m_idx = w_rome.month - 1
            if y_str not in time_trend_map:
                time_trend_map[y_str] = {i: {"count": 0, "minutes": 0} for i in range(12)}
            time_trend_map[y_str][m_idx]["count"] += 1
            time_trend_map[y_str][m_idx]["minutes"] += m_runtime

    range_days = 365
    if period_active:
        _, _, range_days, weekday_occ = compute_effective_period_days(
            start_date=norm_start,
            end_date=norm_end,
            log_dates=list(day_movie_count.keys()),
            today=today_rome,
        )
        by_day_result: Dict[str, float] = {
            name: (round(weekday_counts[idx] / weekday_occ[idx], 1) if weekday_occ.get(idx, 0) > 0 else 0.0)
            for idx, name in enumerate(WEEKDAYS_ITA)
        }
    else:
        by_day_result = days_counter_ita

    max_movies_day: Optional[str] = None
    max_movies_in_day = 0
    if day_movie_count:
        best_day = max(
            sorted(day_movie_count.keys(), key=lambda d: day_first_id.get(d, 0)),
            key=lambda d: day_movie_count[d],
        )
        max_movies_in_day = day_movie_count[best_day]
        max_movies_day = best_day.isoformat()

    watched_count = sum(1 for t in trackings if t.status == "watched")
    to_watch_count = sum(1 for t in trackings if t.status == "to_watch")
    total_tracked = watched_count + to_watch_count
    completion_pct = (watched_count / total_tracked * 100) if total_tracked > 0 else 0.0

    estimated_date: Optional[str] = None
    if period_active:
        remaining_movie_minutes = sum(t.runtime for t in trackings if t.status == "to_watch")
        estimated_date, _ = compute_forecast_from_pace(
            remaining_minutes=remaining_movie_minutes,
            minutes_in_window=total_minutes,
            window_days=range_days,
            now=now_rome,
        )
    elif to_watch_count > 0 and movies_last_year > 0:
        daily_rate = movies_last_year / 365.0
        if daily_rate > 0:
            estimated_date = (today_rome + timedelta(days=int(to_watch_count / daily_rate))).strftime("%Y-%m-%d")

    ratings_dist, top_10, ratings_by_genre, most_rewatched, guilty_pleasures = (
        build_movie_ratings_and_rankings(
            log_ratings=(l.rating for l in logs),
            film_rating_map=film_rating_map,
            overall_movie_ratings=overall_movie_ratings,
            genre_ratings=genre_ratings,
            rewatch_titles_in_period=rewatch_titles_in_period,
        )
    )
    platform_dist, genres_distribution, genres_in_list_distribution, time_trend = (
        build_movie_distributions_and_trend(
            platform_counts=platform_counts,
            genre_counts=genre_counts,
            trackings=trackings,
            period_active=period_active,
            time_trend_map=time_trend_map,
            now_year_str=str(today_rome.year),
        )
    )

    return MovieFullStats(
        total_watch_time={
            "days": total_minutes // (60 * 24),
            "hours": (total_minutes % (60 * 24)) // 60,
            "minutes": total_minutes % 60,
            "total_minutes": total_minutes,
        },
        completion_rate={
            "percentage": round(completion_pct, 1),
            "watched": watched_count,
            "to_watch": to_watch_count,
        },
        watchlist_forecast={"estimated_date": estimated_date},
        personal_records={
            "max_movies_in_day": str(max_movies_in_day),
            "max_movies_day": max_movies_day,
        },
        general_stats={
            "movies_last_month": movies_last_month,
            "movies_last_year": movies_last_year,
            "hours_last_month": round(minutes_last_month / 60.0, 1),
            "hours_last_year": round(minutes_last_year / 60.0, 1),
            "minutes_last_month": minutes_last_month,
            "minutes_last_year": minutes_last_year,
            "movies_watched_total": watched_count,
            "movies_to_watch_total": to_watch_count,
        },
        ratings_distribution=ratings_dist,
        ratings_by_genre=ratings_by_genre,
        top_10_movies=top_10,
        most_rewatched=most_rewatched,
        rewatch_comparison={
            "first_watch_hours": round(movie_first_watch_minutes / 60.0, 1),
            "rewatch_hours": round(movie_rewatch_minutes / 60.0, 1),
        },
        guilty_pleasures=guilty_pleasures,
        platform_distribution=platform_dist,
        viewing_habits={"by_day": by_day_result, "by_hour": hours_counter},
        genres_distribution=genres_distribution,
        genres_in_list_distribution=genres_in_list_distribution,
        time_trend=time_trend,
        is_period_filtered=period_active,
        watched_movie_ids_in_period=watched_movie_ids_in_period,
    )
