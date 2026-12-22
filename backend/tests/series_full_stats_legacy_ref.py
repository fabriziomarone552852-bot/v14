"""
Calcolatori ORM di riferimento per i test di parita' e il benchmark A/B della `v15.9.12`:
1. `compute_legacy_orm_full_stats`: copia fedele del vecchio calcolo ORM `v15.9.11` (UTC,
   senza esclusione serie rimosse e senza filtro mezzanotti sintetiche).
2. `compute_rome_orm_reference_full_stats`: calcolo ORM di riferimento in Python con le 3
   regole della `v15.9.12` (`TRACKERS-066` solo serie in libreria, fuso `Europe/Rome`,
   esclusione `00:00:00.000` `UTC`/`Europe/Rome` da `viewing_habits.by_time`).
"""
from __future__ import annotations

from collections import defaultdict
from datetime import date, datetime, timedelta, timezone
from typing import Dict, List, Optional

import sqlalchemy
from sqlalchemy.orm import Session

from backend.domains.trackers.diary_cursor import rome_day_bounds_utc
from backend.domains.trackers.models import (
    TMDBEpisode,
    TMDBSeries,
    UserEpisodeLog,
    UserSeriesLog,
    UserSeriesTracking,
)
from backend.domains.trackers.rating_utils import build_half_star_distribution
from backend.domains.trackers.schemas import (
    CompletionRate,
    GeneralStats,
    GenreStat,
    GraveyardStat,
    PlatformStat,
    RatingDistribution,
    TotalWatchTime,
    TVFullStats,
    WatchlistForecast,
)
from backend.domains.trackers.series_progress import ROME_TZ
from backend.domains.trackers.series_stats_utils import (
    build_series_genre_stat_list,
    compute_series_watchlist_forecast,
    resolve_episode_runtime,
)
from backend.domains.trackers.stats_period_utils import (
    compute_effective_period_days,
    ensure_utc,
    is_datetime_in_period,
    is_period_filtered,
    normalize_period_bounds,
)
from backend.domains.users.models import User
from backend.tests.series_full_stats_ref_helpers import (
    build_ref_ratings_and_rewatches,
    build_ref_temporal_and_records,
)


def _run_orm_reference(
    db: Session,
    current_user: User,
    start_date: Optional[date],
    end_date: Optional[date],
    *,
    now_utc: datetime,
    use_rome_and_tracked_only: bool,
) -> TVFullStats:
    period_active = is_period_filtered(start_date, end_date)
    s_d, e_d = start_date, end_date
    if s_d and e_d and e_d < s_d:
        s_d, e_d = e_d, s_d

    if use_rome_and_tracked_only:
        start_dt = rome_day_bounds_utc(s_d)[0] if s_d else None
        end_dt_excl = rome_day_bounds_utc(e_d)[1] if e_d else None

        def in_period(dt_val: Optional[datetime]) -> bool:
            w = ensure_utc(dt_val)
            return bool(w and (start_dt is None or w >= start_dt) and (end_dt_excl is None or w < end_dt_excl))
    else:
        start_dt_inc, end_dt_inc = normalize_period_bounds(start_date, end_date)

        def in_period(dt_val: Optional[datetime]) -> bool:
            return is_datetime_in_period(dt_val, start_dt_inc, end_dt_inc)

    trackings = (
        db.query(UserSeriesTracking)
        .filter(UserSeriesTracking.user_id == current_user.id)
        .order_by(UserSeriesTracking.id.asc())
        .all()
    )
    tracked_ids = {t.series_tmdb_id for t in trackings}
    series_map = (
        {s.tmdb_id: s for s in db.query(TMDBSeries).filter(TMDBSeries.tmdb_id.in_(tracked_ids)).all()}
        if tracked_ids
        else {}
    )

    raw_ep_logs = list(
        db.execute(
            sqlalchemy.select(UserEpisodeLog)
            .options(sqlalchemy.orm.joinedload(UserEpisodeLog.viewing_platform))
            .where(UserEpisodeLog.user_id == current_user.id)
        )
        .scalars()
        .all()
    )

    series_episodes_map: Dict[int, List[TMDBEpisode]] = defaultdict(list)
    ep_map: Dict[int, TMDBEpisode] = {}
    if tracked_ids:
        for ep in db.query(TMDBEpisode).filter(TMDBEpisode.series_tmdb_id.in_(tracked_ids)).all():
            ep_map[ep.id] = ep
            if (ep.season_number or 0) > 0:
                series_episodes_map[ep.series_tmdb_id].append(ep)

    if use_rome_and_tracked_only:
        all_episode_logs = [log for log in raw_ep_logs if log.episode_id in ep_map]
    else:
        all_episode_logs = raw_ep_logs
        missing_ids = {log.episode_id for log in all_episode_logs if log.episode_id not in ep_map}
        if missing_ids:
            for ep in db.query(TMDBEpisode).filter(TMDBEpisode.id.in_(missing_ids)).all():
                ep_map[ep.id] = ep

    sorted_all = sorted(
        all_episode_logs,
        key=lambda log: (ensure_utc(log.watched_at) or datetime.min.replace(tzinfo=timezone.utc), log.id or 0),
    )
    seen_eps: set[int] = set()
    first_ids: set[int] = set()
    all_ep_counts: Dict[int, List[UserEpisodeLog]] = defaultdict(list)
    for log in sorted_all:
        all_ep_counts[log.episode_id].append(log)
        if log.episode_id not in seen_eps:
            seen_eps.add(log.episode_id)
            if log.id is not None:
                first_ids.add(log.id)

    watched_eps_by_series: Dict[int, int] = defaultdict(int)
    for eid, logs_l in all_ep_counts.items():
        ep = ep_map.get(eid)
        if ep and (ep.season_number or 0) > 0 and logs_l:
            watched_eps_by_series[ep.series_tmdb_id] += 1

    episode_logs = [l for l in all_episode_logs if in_period(l.watched_at)] if period_active else all_episode_logs
    watched_sids_period = {ep_map[l.episode_id].series_tmdb_id for l in episode_logs if l.episode_id in ep_map}

    now_ref = now_utc.astimezone(ROME_TZ) if use_rome_and_tracked_only else now_utc
    one_month_ago = now_utc - timedelta(days=30)
    one_year_ago = now_utc - timedelta(days=365)

    ep_m = ep_y = min_y = 0
    for log in all_episode_logs:
        w = ensure_utc(log.watched_at)
        if w:
            if w >= one_month_ago:
                ep_m += 1
            if w >= one_year_ago:
                ep_y += 1
                min_y += resolve_episode_runtime(ep_map.get(log.episode_id))

    general_stats = GeneralStats(
        episodes_last_month=ep_m,
        episodes_last_year=ep_y,
        series_completed_last_month=sum(1 for t in trackings if t.status == "watched" and (u := ensure_utc(t.updated_at)) and u >= one_month_ago),
        series_completed_last_year=sum(1 for t in trackings if t.status == "watched" and (u := ensure_utc(t.updated_at)) and u >= one_year_ago),
        series_watching_last_month=sum(1 for t in trackings if t.status == "watching" and (u := ensure_utc(t.updated_at)) and u >= one_month_ago),
        series_watching_last_year=sum(1 for t in trackings if t.status == "watching" and (u := ensure_utc(t.updated_at)) and u >= one_year_ago),
        series_to_watch_last_month=sum(1 for t in trackings if t.status == "to_watch" and (a := ensure_utc(t.added_at)) and a >= one_month_ago),
        series_to_watch_last_year=sum(1 for t in trackings if t.status == "to_watch" and (a := ensure_utc(t.added_at)) and a >= one_year_ago),
        series_dropped_last_month=sum(1 for t in trackings if t.status == "dropped" and (u := ensure_utc(t.updated_at)) and u >= one_month_ago),
        series_dropped_last_year=sum(1 for t in trackings if t.status == "dropped" and (u := ensure_utc(t.updated_at)) and u >= one_year_ago),
    )

    if period_active:
        w_objs = [series_map[t.series_tmdb_id] for t in trackings if t.series_tmdb_id in watched_sids_period and t.series_tmdb_id in series_map]
        c_objs: List[TMDBSeries] = []
    else:
        w_objs = [series_map[t.series_tmdb_id] for t in trackings if t.series_tmdb_id in series_map]
        c_objs = [series_map[t.series_tmdb_id] for t in trackings if t.status == "watched" and t.series_tmdb_id in series_map]

    loc_dates = [
        (w_u.astimezone(ROME_TZ) if use_rome_and_tracked_only else w_u).date()
        for l in episode_logs
        if (w_u := ensure_utc(l.watched_at)) is not None
    ]
    range_days = 365
    wd_occ = {wd: 1 for wd in range(7)}
    if period_active:
        _, _, range_days, wd_occ = compute_effective_period_days(s_d, e_d, loc_dates, today=now_ref.date())

    time_trend, viewing_habits, personal_records = build_ref_temporal_and_records(
        episode_logs, ep_map, period_active=period_active, wd_occ=wd_occ, now_ref=now_ref, use_rome=use_rome_and_tracked_only
    )

    total_minutes = sum(resolve_episode_runtime(ep_map.get(l.episode_id)) for l in episode_logs)
    comp_c = sum(1 for t in trackings if t.status == "watched")
    drop_c = sum(1 for t in trackings if t.status == "dropped")
    start_c = comp_c + drop_c + sum(1 for t in trackings if t.status == "watching")

    watchlist_forecast = WatchlistForecast(
        **compute_series_watchlist_forecast(
            trackings=trackings,
            series_map=series_map,
            series_episodes_map=series_episodes_map,
            watched_ep_ids=set(all_ep_counts.keys()),
            watched_eps_by_series=watched_eps_by_series,
            minutes_in_window=total_minutes if period_active else min_y,
            window_days=range_days if period_active else 365,
            now=now_ref,
        )
    )

    plat_counts: Dict[str, int] = defaultdict(int)
    tot_plat = 0
    for log in episode_logs:
        if log.viewing_platform and log.viewing_platform.name and log.viewing_platform.name.strip():
            plat_counts[log.viewing_platform.name.strip()] += 1
            tot_plat += 1
    platform_distribution = [
        PlatformStat(platform=p, count=c, percentage=round((c / tot_plat) * 100, 1))
        for p, c in sorted(plat_counts.items(), key=lambda x: x[1], reverse=True)[:10]
    ] if tot_plat > 0 else []

    graveyard = [
        GraveyardStat(
            title=series_map[t.series_tmdb_id].title if t.series_tmdb_id in series_map else "Sconosciuto",
            abandoned_date=((u_dt.astimezone(ROME_TZ) if use_rome_and_tracked_only else u_dt).strftime("%Y-%m-%d") if (u_dt := ensure_utc(t.updated_at)) else None),
        )
        for t in trackings
        if t.status == "dropped" and (not period_active or in_period(t.updated_at))
    ]

    all_slogs = [
        sl
        for sl in db.execute(sqlalchemy.select(UserSeriesLog).where(UserSeriesLog.user_id == current_user.id).order_by(UserSeriesLog.id.asc())).scalars().all()
        if (not use_rome_and_tracked_only or sl.series_tmdb_id in tracked_ids)
    ]
    slogs = [sl for sl in all_slogs if in_period(sl.watched_at)] if period_active else all_slogs
    sat_idx, s_raw_r, r_by_g, top_10, most_rew, most_rew_eps, rew_cmp, guilty = build_ref_ratings_and_rewatches(
        slogs=slogs,
        all_slogs=all_slogs,
        episode_logs=episode_logs,
        all_ep_counts=all_ep_counts,
        first_ids=first_ids,
        series_map=series_map,
        series_episodes_map=series_episodes_map,
        ep_map=ep_map,
        period_active=period_active,
    )

    return TVFullStats(
        general_stats=general_stats,
        genres_distribution=[GenreStat(**x) for x in build_series_genre_stat_list(w_objs)],
        genres_completed_distribution=[GenreStat(**x) for x in build_series_genre_stat_list(c_objs)],
        time_trend=time_trend,
        total_watch_time=TotalWatchTime(days=total_minutes // 1440, hours=(total_minutes % 1440) // 60, minutes=total_minutes % 60),
        completion_rate=CompletionRate(completed=comp_c, dropped=drop_c, percentage=round((comp_c / start_c * 100) if start_c > 0 else 0, 1)),
        watchlist_forecast=watchlist_forecast,
        platform_distribution=platform_distribution,
        viewing_habits=viewing_habits,
        graveyard=graveyard,
        satisfaction_index=sat_idx,
        personal_records=personal_records,
        series_ratings_distribution=[RatingDistribution(**x) for x in build_half_star_distribution(s_raw_r)],
        episode_ratings_distribution=[RatingDistribution(**x) for x in build_half_star_distribution(l.rating for l in episode_logs)],
        ratings_by_genre=r_by_g,
        top_10_series=top_10,
        most_rewatched=most_rew,
        most_rewatched_episodes=most_rew_eps,
        rewatch_comparison=rew_cmp,
        guilty_pleasures=guilty,
        is_period_filtered=period_active,
    )


def compute_legacy_orm_full_stats(
    db: Session,
    current_user: User,
    start_date: Optional[date] = None,
    end_date: Optional[date] = None,
    *,
    now_utc: Optional[datetime] = None,
) -> TVFullStats:
    ref_now = ensure_utc(now_utc) or datetime.now(timezone.utc)
    return _run_orm_reference(db, current_user, start_date, end_date, now_utc=ref_now, use_rome_and_tracked_only=False)


def compute_rome_orm_reference_full_stats(
    db: Session,
    current_user: User,
    start_date: Optional[date] = None,
    end_date: Optional[date] = None,
    *,
    now_utc: Optional[datetime] = None,
) -> TVFullStats:
    ref_now = ensure_utc(now_utc) or datetime.now(timezone.utc)
    return _run_orm_reference(db, current_user, start_date, end_date, now_utc=ref_now, use_rome_and_tracked_only=True)
