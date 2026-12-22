"""
Aggregazioni temporali in Python con `ZoneInfo("Europe/Rome")` (ora legale inclusa,
zero `AT TIME ZONE` in SQL) sui bucket orari UTC ed esclusione delle mezzanotti
sintetiche (`00:00:00.000` `UTC` o `Europe/Rome`) da `viewing_habits.by_time` (`v15.9.12`).
"""
from __future__ import annotations

from collections import defaultdict
from datetime import date, datetime, timedelta
from typing import Dict, List, Optional, Sequence, Tuple

from backend.domains.trackers.diary_cursor import rome_day_bounds_utc
from backend.domains.trackers.rating_utils import (
    HALF_STAR_BUCKETS,
    db_rating_to_stars,
    snap_stars_to_half_step,
)
from backend.domains.trackers.schemas import (
    PersonalRecords,
    RatingDistribution,
    TimeTrendStat,
    ViewingHabits,
)
from backend.domains.trackers.series_progress import ROME_TZ
from backend.domains.trackers.series_stats_queries import UtcHourBucketRow
from backend.domains.trackers.stats_period_utils import (
    WEEKDAYS_ITA,
    compute_effective_period_days,
)

MONTH_NAMES_ITA: Tuple[str, ...] = (
    "Gen", "Feb", "Mar", "Apr", "Mag", "Giu",
    "Lug", "Ago", "Set", "Ott", "Nov", "Dic",
)


def normalize_rome_period(
    start_date: Optional[date],
    end_date: Optional[date],
) -> Tuple[Optional[date], Optional[date], Optional[datetime], Optional[datetime]]:
    s_d, e_d = start_date, end_date
    if s_d is not None and e_d is not None and e_d < s_d:
        s_d, e_d = e_d, s_d
    start_utc = rome_day_bounds_utc(s_d)[0] if s_d is not None else None
    end_utc_excl = rome_day_bounds_utc(e_d)[1] if e_d is not None else None
    return s_d, e_d, start_utc, end_utc_excl


def in_rome_period(
    dt_utc: Optional[datetime],
    start_utc: Optional[datetime],
    end_utc_excl: Optional[datetime],
) -> bool:
    if dt_utc is None:
        return False
    if start_utc is not None and dt_utc < start_utc:
        return False
    if end_utc_excl is not None and dt_utc >= end_utc_excl:
        return False
    return True


def time_slot_ita(hour_rome: int) -> str:
    if 6 <= hour_rome < 12:
        return "Mattina (6-12)"
    if 12 <= hour_rome < 18:
        return "Pomeriggio (12-18)"
    if 18 <= hour_rome <= 23:
        return "Sera (18-24)"
    return "Notte (0-6)"


def build_ep_rating_distribution(rating_counts: Sequence[Tuple[float, int]]) -> List[RatingDistribution]:
    counts: Dict[float, int] = {b: 0 for b in HALF_STAR_BUCKETS}
    for raw_r, cnt in rating_counts:
        stars = db_rating_to_stars(raw_r)
        if stars is None:
            continue
        b = snap_stars_to_half_step(stars)
        if b is not None and b in counts:
            counts[b] += cnt
    return [RatingDistribution(rating=b, count=counts[b]) for b in HALF_STAR_BUCKETS]


def aggregate_rome_temporal_stats(
    hour_buckets: Sequence[UtcHourBucketRow],
    *,
    period_active: bool,
    start_date: Optional[date],
    end_date: Optional[date],
    now_rome: datetime,
) -> Tuple[Dict[str, List[TimeTrendStat]], ViewingHabits, PersonalRecords, int, int]:
    today_rome = now_rome.date()
    trend_counts: Dict[str, List[int]] = {}
    trend_mins: Dict[str, List[int]] = {}
    day_counts: Dict[date, int] = defaultdict(int)
    day_mins: Dict[date, int] = defaultdict(int)
    day_first_id: Dict[date, int] = {}
    by_time: Dict[str, int] = {
        "Mattina (6-12)": 0,
        "Pomeriggio (12-18)": 0,
        "Sera (18-24)": 0,
        "Notte (0-6)": 0,
    }
    dated_minutes_total = 0

    for b in hour_buckets:
        rome_dt = b.hour_utc.astimezone(ROME_TZ)
        y_str = str(rome_dt.year)
        m_idx = rome_dt.month - 1
        if y_str not in trend_counts:
            trend_counts[y_str] = [0] * 12
            trend_mins[y_str] = [0] * 12
        trend_counts[y_str][m_idx] += b.ep_count
        trend_mins[y_str][m_idx] += b.sum_minutes
        dated_minutes_total += b.sum_minutes

        d_rome = rome_dt.date()
        day_counts[d_rome] += b.ep_count
        day_mins[d_rome] += b.sum_minutes
        prev_id = day_first_id.get(d_rome)
        if prev_id is None or b.first_log_id < prev_id:
            day_first_id[d_rome] = b.first_log_id

        # Escludi mezzanotti sintetiche (00:00:00.000 Europe/Rome o 00:00:00.000 UTC) da by_time
        is_midnight_bucket = (rome_dt.hour == 0) or (b.hour_utc.hour == 0)
        timed_cnt = max(0, b.ep_count - b.exact_zero_min_sec_count) if is_midnight_bucket else b.ep_count
        if timed_cnt > 0:
            by_time[time_slot_ita(rome_dt.hour)] += timed_cnt

    years_found = list(trend_counts.keys()) or [str(now_rome.year)]
    time_trend: Dict[str, List[TimeTrendStat]] = {
        yr: [
            TimeTrendStat(
                period=MONTH_NAMES_ITA[i],
                episodes=trend_counts.get(yr, [0] * 12)[i],
                hours=round(trend_mins.get(yr, [0] * 12)[i] / 60.0, 1),
            )
            for i in range(12)
        ]
        for yr in years_found
    }

    range_days = 365
    by_day: Dict[str, float] = {}
    by_day_episodes: Dict[str, float] = {}
    if period_active:
        _, _, range_days, weekday_occ = compute_effective_period_days(
            start_date=start_date,
            end_date=end_date,
            log_dates=list(day_counts.keys()),
            today=today_rome,
        )
        wd_mins = [0] * 7
        wd_cnts = [0] * 7
        for d_r, cnt in day_counts.items():
            wd = d_r.weekday()
            wd_cnts[wd] += cnt
            wd_mins[wd] += day_mins[d_r]
        for wd, name in enumerate(WEEKDAYS_ITA):
            occ = weekday_occ.get(wd, 0)
            by_day[name] = round(wd_mins[wd] / occ) if occ > 0 else 0
            by_day_episodes[name] = round(wd_cnts[wd] / occ, 1) if occ > 0 else 0.0
    else:
        last_7 = [today_rome - timedelta(days=i) for i in range(7)]
        for i, d_r in enumerate(last_7):
            lbl = "Oggi" if i == 0 else ("Ieri" if i == 1 else WEEKDAYS_ITA[d_r.weekday()])
            by_day[lbl] = day_mins.get(d_r, 0)
            by_day_episodes[lbl] = day_counts.get(d_r, 0)

    if day_counts:
        best_day = max(
            sorted(day_counts.keys(), key=lambda d: day_first_id.get(d, 0)),
            key=lambda d: day_counts[d],
        )
        records = PersonalRecords(
            max_episodes_in_day=day_counts[best_day],
            max_episodes_day=best_day.isoformat(),
            fastest_binge_series=None,
            fastest_binge_days=None,
        )
    else:
        records = PersonalRecords(
            max_episodes_in_day=0,
            max_episodes_day=None,
            fastest_binge_series=None,
            fastest_binge_days=None,
        )

    habits = ViewingHabits(by_day=by_day, by_time=by_time, by_day_episodes=by_day_episodes)
    return time_trend, habits, records, dated_minutes_total, range_days
