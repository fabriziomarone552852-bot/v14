"""
Helper puri (temporali + rewatch/rating) per il calcolatore ORM di riferimento
usato dai test di parita' e dal benchmark A/B della `v15.9.12`.
"""
from __future__ import annotations

from collections import defaultdict
from datetime import date, datetime, timedelta
from typing import Dict, List, Optional, Sequence

from backend.domains.trackers.models import TMDBEpisode, TMDBSeries, UserEpisodeLog, UserSeriesLog
from backend.domains.trackers.rating_utils import compute_average_star_rating, db_rating_to_stars
from backend.domains.trackers.schemas import (
    GenreRating,
    GuiltyPleasureStat,
    PersonalRecords,
    RewatchComparison,
    RewatchStat,
    SatisfactionStat,
    TimeTrendStat,
    TopSeries,
    ViewingHabits,
)
from backend.domains.trackers.series_progress import ROME_TZ
from backend.domains.trackers.series_stats_utils import DEFAULT_EPISODE_RUNTIME, resolve_episode_runtime
from backend.domains.trackers.stats_period_utils import (
    WEEKDAYS_ITA,
    compute_weekday_averages_ita,
    ensure_utc,
)

MONTHS_ITA = ["Gen", "Feb", "Mar", "Apr", "Mag", "Giu", "Lug", "Ago", "Set", "Ott", "Nov", "Dic"]


def is_synthetic_midnight(dt_utc: datetime) -> bool:
    if dt_utc.minute == 0 and dt_utc.second == 0 and dt_utc.microsecond == 0:
        return dt_utc.hour == 0 or dt_utc.astimezone(ROME_TZ).hour == 0
    return False


def build_ref_temporal_and_records(
    episode_logs: Sequence[UserEpisodeLog],
    ep_map: Dict[int, TMDBEpisode],
    *,
    period_active: bool,
    wd_occ: Dict[int, int],
    now_ref: datetime,
    use_rome: bool,
) -> tuple[Dict[str, List[TimeTrendStat]], ViewingHabits, PersonalRecords]:
    trend_c: Dict[str, List[int]] = {}
    trend_m: Dict[str, List[int]] = {}
    for log in episode_logs:
        w_u = ensure_utc(log.watched_at)
        if not w_u:
            continue
        dt_loc = w_u.astimezone(ROME_TZ) if use_rome else w_u
        yr = str(dt_loc.year)
        if yr not in trend_c:
            trend_c[yr] = [0] * 12
            trend_m[yr] = [0] * 12
        trend_c[yr][dt_loc.month - 1] += 1
        trend_m[yr][dt_loc.month - 1] += resolve_episode_runtime(ep_map.get(log.episode_id))

    years = list(trend_c.keys()) or [str(now_ref.year)]
    time_trend = {
        yr: [
            TimeTrendStat(period=MONTHS_ITA[i], episodes=trend_c.get(yr, [0] * 12)[i], hours=round(trend_m.get(yr, [0] * 12)[i] / 60, 1))
            for i in range(12)
        ]
        for yr in years
    }

    by_time = {"Mattina (6-12)": 0, "Pomeriggio (12-18)": 0, "Sera (18-24)": 0, "Notte (0-6)": 0}
    if period_active:
        if use_rome:
            wd_m, wd_c = [0] * 7, [0] * 7
            for l in episode_logs:
                w_u = ensure_utc(l.watched_at)
                if w_u:
                    wr = w_u.astimezone(ROME_TZ)
                    wd_m[wr.weekday()] += resolve_episode_runtime(ep_map.get(l.episode_id))
                    wd_c[wr.weekday()] += 1
            by_day = {WEEKDAYS_ITA[i]: (round(wd_m[i] / wd_occ[i]) if wd_occ[i] > 0 else 0) for i in range(7)}
            by_day_ep = {WEEKDAYS_ITA[i]: (round(wd_c[i] / wd_occ[i], 1) if wd_occ[i] > 0 else 0.0) for i in range(7)}
        else:
            by_day, by_day_ep = compute_weekday_averages_ita(
                [(l.watched_at, resolve_episode_runtime(ep_map.get(l.episode_id))) for l in episode_logs if l.watched_at],
                wd_occ,
            )
    else:
        last_7 = [(now_ref - timedelta(days=i)).date() for i in range(7)]
        by_day = {("Oggi" if i == 0 else ("Ieri" if i == 1 else WEEKDAYS_ITA[d.weekday()])): 0 for i, d in enumerate(last_7)}
        by_day_ep = dict(by_day)
        for l in episode_logs:
            w_u = ensure_utc(l.watched_at)
            if not w_u:
                continue
            d_l = (w_u.astimezone(ROME_TZ) if use_rome else w_u).date()
            if d_l in last_7:
                idx = (now_ref.date() - d_l).days
                nm = "Oggi" if idx == 0 else ("Ieri" if idx == 1 else WEEKDAYS_ITA[d_l.weekday()])
                by_day[nm] += resolve_episode_runtime(ep_map.get(l.episode_id))
                by_day_ep[nm] += 1

    for l in episode_logs:
        w_u = ensure_utc(l.watched_at)
        if not w_u or (use_rome and is_synthetic_midnight(w_u)):
            continue
        h = (w_u.astimezone(ROME_TZ) if use_rome else w_u).hour
        slot = "Mattina (6-12)" if 6 <= h < 12 else ("Pomeriggio (12-18)" if 12 <= h < 18 else ("Sera (18-24)" if 18 <= h <= 23 else "Notte (0-6)"))
        by_time[slot] += 1

    date_cnts: Dict[str, int] = defaultdict(int)
    for l in sorted(episode_logs, key=lambda x: x.id or 0):
        w_u = ensure_utc(l.watched_at)
        if w_u:
            date_cnts[(w_u.astimezone(ROME_TZ) if use_rome else w_u).strftime("%Y-%m-%d")] += 1
    max_d = max(date_cnts.items(), key=lambda x: x[1]) if date_cnts else (None, 0)

    return (
        time_trend,
        ViewingHabits(by_day=dict(by_day), by_time=by_time, by_day_episodes=dict(by_day_ep)),
        PersonalRecords(max_episodes_in_day=max_d[1], max_episodes_day=max_d[0], fastest_binge_series=None, fastest_binge_days=None),
    )


def build_ref_ratings_and_rewatches(
    *,
    slogs: Sequence[UserSeriesLog],
    all_slogs: Sequence[UserSeriesLog],
    episode_logs: Sequence[UserEpisodeLog],
    all_ep_counts: Dict[int, List[UserEpisodeLog]],
    first_ids: set[int],
    series_map: Dict[int, TMDBSeries],
    series_episodes_map: Dict[int, List[TMDBEpisode]],
    ep_map: Dict[int, TMDBEpisode],
    period_active: bool,
) -> tuple[
    List[SatisfactionStat],
    List[Optional[float]],
    List[GenreRating],
    List[TopSeries],
    List[RewatchStat],
    List[RewatchStat],
    RewatchComparison,
    List[GuiltyPleasureStat],
]:
    sat_idx: List[SatisfactionStat] = []
    s_raw_r: List[Optional[float]] = []
    g_ratings: Dict[str, List[float]] = defaultdict(list)
    s_avg_map: Dict[str, List[float]] = defaultdict(list)
    for sl in slogs:
        s = series_map.get(sl.series_tmdb_id)
        r_v = db_rating_to_stars(sl.rating) if s else None
        if s and r_v is not None:
            s_raw_r.append(sl.rating)
            if s.genres:
                for g in (x.strip() for x in s.genres.split(",") if x.strip()):
                    g_ratings[g].append(r_v)
            s_eps = series_episodes_map.get(s.tmdb_id)
            s_mins = sum(resolve_episode_runtime(e) for e in s_eps) if s_eps else (s.total_episodes or 0) * DEFAULT_EPISODE_RUNTIME
            sat_idx.append(SatisfactionStat(title=s.title, time_spent_hours=round(s_mins / 60, 1), rating=r_v))
            s_avg_map[s.title].append(r_v)

    sr_list: Dict[int, List[float]] = defaultdict(list)
    for sl in slogs:
        if sl.rating:
            sr_list[sl.series_tmdb_id].append(sl.rating)
    if period_active:
        for sl in all_slogs:
            if sl.rating and sl.series_tmdb_id not in sr_list:
                sr_list[sl.series_tmdb_id].append(sl.rating)
    sr_map = {tid: avg for tid, rl in sr_list.items() if (avg := compute_average_star_rating(rl)) is not None}

    ep_rew_c: Dict[int, int] = defaultdict(int)
    rew_sids: set[int] = set()
    first_m = rew_m = 0
    for l in sorted(episode_logs, key=lambda x: x.id or 0):
        ep = ep_map.get(l.episode_id)
        rt = resolve_episode_runtime(ep)
        if l.id is not None and l.id in first_ids:
            first_m += rt
        else:
            rew_m += rt
            ep_rew_c[l.episode_id] = max(len(all_ep_counts.get(l.episode_id, [])), 2)
            if ep and (ep.season_number or 0) > 0:
                rew_sids.add(ep.series_tmdb_id)

    s_ep_c: Dict[int, List[int]] = defaultdict(list)
    for eid, ll in all_ep_counts.items():
        ep = ep_map.get(eid)
        if ep and (ep.season_number or 0) > 0 and ll:
            s_ep_c[ep.series_tmdb_id].append(len(ll))

    s_wc: Dict[int, tuple[int, int]] = {}
    for tid in (rew_sids if period_active else set(s_ep_c.keys())):
        cs = s_ep_c.get(tid, [])
        if cs:
            rw = round(sum(cs) / len(cs))
            if period_active and rw <= 1:
                rw = 2
            if rw > 1:
                s_wc[tid] = (rw, sum(cs))

    most_rew: List[RewatchStat] = []
    guilty: List[GuiltyPleasureStat] = []
    for tid, (wc, _vol) in sorted(s_wc.items(), key=lambda x: (x[1][0], x[1][1]), reverse=True):
        s = series_map.get(tid)
        if s:
            rtg = sr_map.get(tid)
            most_rew.append(RewatchStat(title=s.title, rewatch_count=wc, rating=round(rtg, 1) if rtg is not None else None))
            if rtg is not None and wc > 1:
                guilty.append(GuiltyPleasureStat(title=s.title, rewatch_count=wc, rating=round(rtg, 1)))
    guilty.sort(key=lambda x: x.rating)

    most_rew_eps = [
        RewatchStat(
            title=f"{series_map[ep.series_tmdb_id].title if ep.series_tmdb_id in series_map else 'Serie ignota'} - S{ep.season_number}E{ep.episode_number} ({ep.title})",
            rewatch_count=rc,
            rating=None,
        )
        for eid, rc in sorted(ep_rew_c.items(), key=lambda x: x[1], reverse=True)
        if (ep := ep_map.get(eid)) is not None
    ][:10]

    return (
        sat_idx,
        s_raw_r,
        [GenreRating(genre=g, average_rating=round(sum(rs) / len(rs), 1)) for g, rs in g_ratings.items() if rs],
        [TopSeries(title=t, rating=r) for t, r in sorted(((t, round(sum(rs) / len(rs), 1)) for t, rs in s_avg_map.items()), key=lambda x: x[1], reverse=True)[:10]],
        most_rew[:10],
        most_rew_eps,
        RewatchComparison(first_watch_hours=round(first_m / 60, 1), rewatch_hours=round(rew_m / 60, 1)),
        guilty[:5],
    )
