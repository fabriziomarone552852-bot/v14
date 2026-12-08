"""
Shared date-range helpers for Tracker Full Stats (Movies, TV Series, and future trackers).
"""

from datetime import date, datetime, time, timedelta, timezone
from typing import Dict, Iterable, List, Optional, Sequence, Tuple

WEEKDAYS_ITA: List[str] = [
    "Lunedì",
    "Martedì",
    "Mercoledì",
    "Giovedì",
    "Venerdì",
    "Sabato",
    "Domenica",
]


def ensure_utc(dt: Optional[datetime]) -> Optional[datetime]:
    """Normalize naive or aware datetime to UTC for safe comparisons."""
    if dt is None:
        return None
    if dt.tzinfo is None:
        return dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(timezone.utc)


def is_period_filtered(
    start_date: Optional[date],
    end_date: Optional[date],
) -> bool:
    """Return True if at least one date boundary is provided."""
    return start_date is not None or end_date is not None


def normalize_period_bounds(
    start_date: Optional[date],
    end_date: Optional[date],
) -> Tuple[Optional[datetime], Optional[datetime]]:
    """Convert inclusive calendar dates to UTC datetime boundaries."""
    if start_date and end_date and end_date < start_date:
        start_date, end_date = end_date, start_date

    start_dt = (
        datetime.combine(start_date, time.min, tzinfo=timezone.utc)
        if start_date is not None
        else None
    )
    end_dt = (
        datetime.combine(end_date, time.max, tzinfo=timezone.utc)
        if end_date is not None
        else None
    )
    return start_dt, end_dt


def is_datetime_in_period(
    dt: Optional[datetime],
    start_dt: Optional[datetime],
    end_dt: Optional[datetime],
) -> bool:
    """Return True if `dt` falls within the inclusive `[start_dt, end_dt]` UTC window."""
    if dt is None:
        return False
    dt_utc = ensure_utc(dt)
    if dt_utc is None:
        return False
    if start_dt is not None and dt_utc < start_dt:
        return False
    if end_dt is not None and dt_utc > end_dt:
        return False
    return True


def compute_effective_period_days(
    start_date: Optional[date],
    end_date: Optional[date],
    log_dates: Sequence[date],
    today: Optional[date] = None,
) -> Tuple[date, date, int, Dict[int, int]]:
    """
    Compute effective `[eff_start, eff_end]`, total day count (>= 1), and
    exact occurrence counts for each weekday (`0=Monday..6=Sunday`).

    If `end_date` extends into the future while `eff_start <= today`, clamps `eff_end`
    to `today` so empty future days do not dilute pace or weekday averages.
    """
    ref_today = today or date.today()
    s_date = start_date
    e_date = end_date

    if s_date and e_date and e_date < s_date:
        s_date, e_date = e_date, s_date

    eff_start = s_date if s_date is not None else (min(log_dates) if log_dates else ref_today)
    eff_end = e_date if e_date is not None else ref_today

    if e_date is not None and eff_start <= ref_today < eff_end:
        eff_end = ref_today

    if eff_end < eff_start:
        eff_end = eff_start

    range_days = max(1, (eff_end - eff_start).days + 1)

    full_weeks, rem_days = divmod(range_days, 7)
    weekday_occurrences: Dict[int, int] = {wd: full_weeks for wd in range(7)}
    start_wd = eff_start.weekday()
    for offset in range(rem_days):
        weekday_occurrences[(start_wd + offset) % 7] += 1

    return eff_start, eff_end, range_days, weekday_occurrences


def compute_weekday_averages_ita(
    entries: Iterable[Tuple[datetime, int]],
    weekday_occurrences: Dict[int, int],
) -> Tuple[Dict[str, int], Dict[str, float]]:
    """
    Aggregate `(watched_at, runtime_minutes)` entries into Italian weekday maps:
    - average minutes per weekday occurrence (rounded integer)
    - average item count per weekday occurrence (rounded to 1 decimal)
    """
    sum_mins: Dict[int, int] = {wd: 0 for wd in range(7)}
    sum_counts: Dict[int, int] = {wd: 0 for wd in range(7)}

    for dt, runtime_mins in entries:
        dt_utc = ensure_utc(dt)
        if dt_utc is None:
            continue
        wd = dt_utc.weekday()
        sum_mins[wd] += max(0, runtime_mins)
        sum_counts[wd] += 1

    avg_minutes: Dict[str, int] = {}
    avg_counts: Dict[str, float] = {}

    for wd, name in enumerate(WEEKDAYS_ITA):
        occ = weekday_occurrences.get(wd, 0)
        if occ > 0:
            avg_minutes[name] = round(sum_mins[wd] / occ)
            avg_counts[name] = round(sum_counts[wd] / occ, 1)
        else:
            avg_minutes[name] = 0
            avg_counts[name] = 0.0

    return avg_minutes, avg_counts


def compute_forecast_from_pace(
    remaining_minutes: int,
    minutes_in_window: int,
    window_days: int,
    now: datetime,
) -> Tuple[Optional[str], float]:
    """
    Compute estimated watchlist completion date (`YYYY-MM-DD`) and daily pace (min/day)
    given remaining backlog minutes and watched minutes over `window_days`.
    """
    if remaining_minutes <= 0 or minutes_in_window <= 0 or window_days <= 0:
        return None, 0.0

    daily_pace = minutes_in_window / float(window_days)
    if daily_pace <= 0:
        return None, 0.0

    estimated_days = remaining_minutes / daily_pace
    estimated_date = (now + timedelta(days=estimated_days)).strftime("%Y-%m-%d")
    return estimated_date, round(daily_pace, 1)
