"""
Servizio `O(1)` per `GET /trackers/series/full-stats` (`v15.9.12` — `TRACKERS-066`):
coordina le 8 query SQL aggregate costanti (`series_stats_queries.py`) e l'aggregazione
temporale in ora italiana `Europe/Rome` (`series_stats_temporal.py`), senza idratazione ORM.
"""
from __future__ import annotations

from collections import defaultdict
from datetime import date, datetime, timedelta, timezone
from typing import Dict, List, Optional, Tuple

from sqlalchemy.orm import Session

from backend.domains.trackers.rating_utils import (
    build_half_star_distribution,
    compute_average_star_rating,
    db_rating_to_stars,
)
from backend.domains.trackers.schemas import (
    CompletionRate,
    GeneralStats,
    GenreRating,
    GenreStat,
    GraveyardStat,
    GuiltyPleasureStat,
    PlatformStat,
    RatingDistribution,
    RewatchComparison,
    RewatchStat,
    SatisfactionStat,
    TopSeries,
    TotalWatchTime,
    TVFullStats,
    WatchlistForecast,
)
from backend.domains.trackers.series_progress import ROME_TZ, ensure_utc_datetime
from backend.domains.trackers.series_stats_queries import (
    TrackedSeriesLiteRow,
    fetch_platform_and_ep_rating_rollups,
    fetch_rewatch_rollups,
    fetch_rolling_and_undated_totals,
    fetch_series_episode_rollups,
    fetch_series_logs_scalar,
    fetch_tracked_series_lite,
    fetch_utc_hour_buckets,
)
from backend.domains.trackers.series_stats_temporal import (
    aggregate_rome_temporal_stats,
    build_ep_rating_distribution,
    in_rome_period,
    normalize_rome_period,
)
from backend.domains.trackers.series_stats_utils import (
    DEFAULT_EPISODE_RUNTIME,
    build_series_genre_stat_list,
)
from backend.domains.trackers.stats_period_utils import (
    compute_forecast_from_pace,
    is_period_filtered,
)
from backend.domains.users.models import User


def get_full_stats(
    db: Session,
    current_user: User,
    start_date: Optional[date] = None,
    end_date: Optional[date] = None,
    *,
    now_utc: Optional[datetime] = None,
) -> TVFullStats:
    effective_now = ensure_utc_datetime(now_utc) or datetime.now(timezone.utc)
    now_rome = effective_now.astimezone(ROME_TZ)
    today_rome = now_rome.date()
    one_month_ago = effective_now - timedelta(days=30)
    one_year_ago = effective_now - timedelta(days=365)

    period_active = is_period_filtered(start_date, end_date)
    s_date, e_date, start_utc, end_utc_excl = normalize_rome_period(start_date, end_date)

    uid = current_user.id
    conn = db.connection()
    tracked_list: List[TrackedSeriesLiteRow] = fetch_tracked_series_lite(conn, uid)
    tracked_by_id: Dict[int, TrackedSeriesLiteRow] = {t.series_tmdb_id: t for t in tracked_list}

    ep_rollups = fetch_series_episode_rollups(conn, uid, today_rome) if tracked_list else {}
    rolling = (
        fetch_rolling_and_undated_totals(conn, uid, one_month_ago=one_month_ago, one_year_ago=one_year_ago)
        if tracked_list
        else None
    )
    hour_buckets = (
        fetch_utc_hour_buckets(conn, uid, period_active=period_active, start_utc=start_utc, end_utc_excl=end_utc_excl)
        if tracked_list
        else []
    )
    series_rewatch_rows, top_rewatched_eps = (
        fetch_rewatch_rollups(conn, uid, period_active=period_active, start_utc=start_utc, end_utc_excl=end_utc_excl)
        if tracked_list
        else ([], [])
    )
    plat_rows, ep_rating_rows = (
        fetch_platform_and_ep_rating_rollups(
            conn, uid, period_active=period_active, start_utc=start_utc, end_utc_excl=end_utc_excl
        )
        if tracked_list
        else ([], [])
    )
    all_series_logs = fetch_series_logs_scalar(conn, uid) if tracked_list else []

    general_stats = GeneralStats(
        episodes_last_month=rolling.episodes_last_month if rolling else 0,
        episodes_last_year=rolling.episodes_last_year if rolling else 0,
        series_completed_last_month=sum(1 for t in tracked_list if t.status == "watched" and t.updated_at and t.updated_at >= one_month_ago),
        series_completed_last_year=sum(1 for t in tracked_list if t.status == "watched" and t.updated_at and t.updated_at >= one_year_ago),
        series_watching_last_month=sum(1 for t in tracked_list if t.status == "watching" and t.updated_at and t.updated_at >= one_month_ago),
        series_watching_last_year=sum(1 for t in tracked_list if t.status == "watching" and t.updated_at and t.updated_at >= one_year_ago),
        series_to_watch_last_month=sum(1 for t in tracked_list if t.status == "to_watch" and t.added_at and t.added_at >= one_month_ago),
        series_to_watch_last_year=sum(1 for t in tracked_list if t.status == "to_watch" and t.added_at and t.added_at >= one_year_ago),
        series_dropped_last_month=sum(1 for t in tracked_list if t.status == "dropped" and t.updated_at and t.updated_at >= one_month_ago),
        series_dropped_last_year=sum(1 for t in tracked_list if t.status == "dropped" and t.updated_at and t.updated_at >= one_year_ago),
    )

    watched_sids_period = {r.series_tmdb_id for r in series_rewatch_rows if r.period_watches_all_seasons > 0}
    if period_active:
        watched_for_genres = [t for t in tracked_list if t.series_tmdb_id in watched_sids_period]
        completed_for_genres: List[TrackedSeriesLiteRow] = []
    else:
        watched_for_genres = tracked_list
        completed_for_genres = [t for t in tracked_list if t.status == "watched"]

    genres_distribution = [GenreStat(**g) for g in build_series_genre_stat_list(watched_for_genres)]  # type: ignore[arg-type]
    genres_completed_distribution = [GenreStat(**g) for g in build_series_genre_stat_list(completed_for_genres)]  # type: ignore[arg-type]

    time_trend, viewing_habits, personal_records, dated_mins, range_days = aggregate_rome_temporal_stats(
        hour_buckets,
        period_active=period_active,
        start_date=s_date,
        end_date=e_date,
        now_rome=now_rome,
    )

    total_minutes = dated_mins + (0 if period_active or not rolling else rolling.undated_minutes)
    total_watch_time = TotalWatchTime(
        days=total_minutes // 1440,
        hours=(total_minutes % 1440) // 60,
        minutes=total_minutes % 60,
    )

    completed_cnt = sum(1 for t in tracked_list if t.status == "watched")
    dropped_cnt = sum(1 for t in tracked_list if t.status == "dropped")
    started_cnt = completed_cnt + dropped_cnt + sum(1 for t in tracked_list if t.status == "watching")
    completion_rate = CompletionRate(
        completed=completed_cnt,
        dropped=dropped_cnt,
        percentage=round((completed_cnt / started_cnt * 100.0) if started_cnt > 0 else 0.0, 1),
    )

    rew_by_sid = {r.series_tmdb_id: r for r in series_rewatch_rows}
    remaining_minutes = 0
    for t in tracked_list:
        if t.status not in ("to_watch", "watching"):
            continue
        er = ep_rollups.get(t.series_tmdb_id)
        if er is not None and er.reg_ep_count > 0:
            remaining_minutes += er.unwatched_released_minutes
        else:
            tot_eps = t.total_episodes if t.total_episodes else 10
            watched_reg = rew_by_sid[t.series_tmdb_id].watched_reg_eps_global if t.series_tmdb_id in rew_by_sid else 0
            remaining_minutes += max(tot_eps - watched_reg, 0) * DEFAULT_EPISODE_RUNTIME

    est_date, daily_pace = compute_forecast_from_pace(
        remaining_minutes=remaining_minutes,
        minutes_in_window=total_minutes if period_active else (rolling.minutes_last_year if rolling else 0),
        window_days=range_days if period_active else 365,
        now=now_rome,
    )
    watchlist_forecast = WatchlistForecast(
        estimated_date=est_date,
        remaining_minutes=remaining_minutes,
        daily_pace=daily_pace,
    )

    tot_plat = sum(cnt for _p, cnt in plat_rows)
    platform_distribution = [
        PlatformStat(platform=p, count=c, percentage=round((c / tot_plat) * 100.0, 1))
        for p, c in sorted(plat_rows, key=lambda x: x[1], reverse=True)[:10]
    ] if tot_plat > 0 else []

    graveyard = [
        GraveyardStat(
            title=t.title,
            abandoned_date=t.updated_at.astimezone(ROME_TZ).strftime("%Y-%m-%d") if t.updated_at else None,
        )
        for t in tracked_list
        if t.status == "dropped" and (not period_active or in_rome_period(t.updated_at, start_utc, end_utc_excl))
    ]

    period_series_logs = (
        [sl for sl in all_series_logs if in_rome_period(sl.watched_at, start_utc, end_utc_excl)]
        if period_active
        else all_series_logs
    )
    satisfaction_index: List[SatisfactionStat] = []
    series_raw_ratings: List[Optional[float]] = []
    genre_ratings: Dict[str, List[float]] = defaultdict(list)
    series_avg_map: Dict[str, List[float]] = defaultdict(list)

    for sl in period_series_logs:
        t_row = tracked_by_id.get(sl.series_tmdb_id)
        r_val = db_rating_to_stars(sl.rating) if t_row is not None else None
        if t_row is None or r_val is None:
            continue
        series_raw_ratings.append(sl.rating)
        if t_row.genres:
            for g in (x.strip() for x in t_row.genres.split(",") if x.strip()):
                genre_ratings[g].append(r_val)
        er = ep_rollups.get(sl.series_tmdb_id)
        s_tot_mins = (
            er.reg_total_minutes
            if (er is not None and er.reg_ep_count > 0)
            else (t_row.total_episodes or 0) * DEFAULT_EPISODE_RUNTIME
        )
        satisfaction_index.append(
            SatisfactionStat(title=t_row.title, time_spent_hours=round(s_tot_mins / 60.0, 1), rating=r_val)
        )
        series_avg_map[t_row.title].append(r_val)

    series_ratings_distribution = [RatingDistribution(**x) for x in build_half_star_distribution(series_raw_ratings)]
    episode_ratings_distribution = build_ep_rating_distribution(ep_rating_rows)
    ratings_by_genre = [GenreRating(genre=g, average_rating=round(sum(rs) / len(rs), 1)) for g, rs in genre_ratings.items() if rs]
    top_10_series = [
        TopSeries(title=title, rating=avg_r)
        for title, avg_r in sorted(
            ((title, round(sum(rs) / len(rs), 1)) for title, rs in series_avg_map.items()),
            key=lambda x: x[1],
            reverse=True,
        )[:10]
    ]

    s_ratings_list: Dict[int, List[float]] = defaultdict(list)
    for sl in period_series_logs:
        if sl.rating:
            s_ratings_list[sl.series_tmdb_id].append(sl.rating)
    if period_active:
        for sl in all_series_logs:
            if sl.rating and sl.series_tmdb_id not in s_ratings_list:
                s_ratings_list[sl.series_tmdb_id].append(sl.rating)
    series_ratings_map = {
        sid: avg for sid, raws in s_ratings_list.items() if (avg := compute_average_star_rating(raws)) is not None
    }

    total_first_mins = sum(r.first_watch_minutes_in_period for r in series_rewatch_rows)
    total_rew_mins = sum(r.rewatch_minutes_in_period for r in series_rewatch_rows)

    series_watch_counts: Dict[int, Tuple[int, int]] = {}
    for r in series_rewatch_rows:
        if r.watched_reg_eps_global <= 0 or (period_active and r.reg_rewatches_in_period <= 0):
            continue
        rounded_w = round(r.total_reg_watches_global / r.watched_reg_eps_global)
        if period_active and rounded_w <= 1:
            rounded_w = 2
        if rounded_w > 1:
            series_watch_counts[r.series_tmdb_id] = (rounded_w, r.total_reg_watches_global)

    most_rewatched: List[RewatchStat] = []
    guilty_pleasures: List[GuiltyPleasureStat] = []
    for sid, (w_cnt, _vol) in sorted(series_watch_counts.items(), key=lambda x: (x[1][0], x[1][1]), reverse=True):
        t_row = tracked_by_id.get(sid)
        if t_row is None:
            continue
        rtg = series_ratings_map.get(sid)
        most_rewatched.append(RewatchStat(title=t_row.title, rewatch_count=w_cnt, rating=round(rtg, 1) if rtg is not None else None))
        if rtg is not None and w_cnt > 1:
            guilty_pleasures.append(GuiltyPleasureStat(title=t_row.title, rewatch_count=w_cnt, rating=round(rtg, 1)))

    guilty_pleasures.sort(key=lambda x: x.rating)
    most_rewatched_episodes = [
        RewatchStat(
            title=f"{ep.series_title} - S{ep.season_number}E{ep.episode_number} ({ep.episode_title})",
            rewatch_count=ep.rewatch_count,
            rating=None,
        )
        for ep in top_rewatched_eps
    ]

    return TVFullStats(
        general_stats=general_stats,
        genres_distribution=genres_distribution,
        genres_completed_distribution=genres_completed_distribution,
        time_trend=time_trend,
        total_watch_time=total_watch_time,
        completion_rate=completion_rate,
        watchlist_forecast=watchlist_forecast,
        platform_distribution=platform_distribution,
        viewing_habits=viewing_habits,
        graveyard=graveyard,
        satisfaction_index=satisfaction_index,
        personal_records=personal_records,
        series_ratings_distribution=series_ratings_distribution,
        episode_ratings_distribution=episode_ratings_distribution,
        ratings_by_genre=ratings_by_genre,
        top_10_series=top_10_series,
        most_rewatched=most_rewatched[:10],
        most_rewatched_episodes=most_rewatched_episodes,
        rewatch_comparison=RewatchComparison(
            first_watch_hours=round(total_first_mins / 60.0, 1),
            rewatch_hours=round(total_rew_mins / 60.0, 1),
        ),
        guilty_pleasures=guilty_pleasures[:5],
        is_period_filtered=period_active,
    )
