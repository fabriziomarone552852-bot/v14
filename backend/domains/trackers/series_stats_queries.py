"""
Query SQL aggregate `O(1)` per anagrafica serie tracciate, backlog forecast,
totali rolling (30d/365d) e bucket orari UTC (zero `AT TIME ZONE` in SQL) (`v15.9.12`).
"""
from __future__ import annotations

from dataclasses import dataclass
from datetime import date, datetime, timezone
from typing import Dict, List, Optional

from sqlalchemy import Connection, String, and_, case, func, not_, or_, select

from backend.domains.trackers.models import (
    TMDBEpisode,
    TMDBSeries,
    UserEpisodeLog,
    UserSeriesTracking,
)
from backend.domains.trackers.series_progress import ensure_utc_datetime
from backend.domains.trackers.series_stats_rewatch_queries import (
    SeriesLogScalarRow,
    SeriesRewatchRollupRow,
    TopRewatchedEpisodeRow,
    eff_runtime_expr,
    fetch_platform_and_ep_rating_rollups,
    fetch_rewatch_rollups,
    fetch_series_logs_scalar,
    period_clause,
)

__all__ = [
    "RollingAndUndatedTotals",
    "SeriesEpisodeRollupRow",
    "SeriesLogScalarRow",
    "SeriesRewatchRollupRow",
    "TopRewatchedEpisodeRow",
    "TrackedSeriesLiteRow",
    "UtcHourBucketRow",
    "fetch_platform_and_ep_rating_rollups",
    "fetch_rewatch_rollups",
    "fetch_rolling_and_undated_totals",
    "fetch_series_episode_rollups",
    "fetch_series_logs_scalar",
    "fetch_tracked_series_lite",
    "fetch_utc_hour_buckets",
]


@dataclass(frozen=True)
class TrackedSeriesLiteRow:
    series_tmdb_id: int
    status: str
    added_at: Optional[datetime]
    updated_at: Optional[datetime]
    title: str
    tmdb_status: Optional[str]
    genres: Optional[str]
    total_episodes: Optional[int]


@dataclass(frozen=True)
class SeriesEpisodeRollupRow:
    reg_ep_count: int
    reg_total_minutes: int
    unwatched_released_minutes: int


@dataclass(frozen=True)
class RollingAndUndatedTotals:
    episodes_last_month: int
    episodes_last_year: int
    minutes_last_year: int
    undated_minutes: int


@dataclass(frozen=True)
class UtcHourBucketRow:
    hour_utc: datetime
    ep_count: int
    sum_minutes: int
    first_log_id: int
    exact_zero_min_sec_count: int


def fetch_tracked_series_lite(conn: Connection, user_id: int) -> List[TrackedSeriesLiteRow]:
    rows = conn.execute(
        select(
            UserSeriesTracking.series_tmdb_id,
            UserSeriesTracking.status,
            UserSeriesTracking.added_at,
            UserSeriesTracking.updated_at,
            TMDBSeries.title,
            TMDBSeries.tmdb_status,
            TMDBSeries.genres,
            TMDBSeries.total_episodes,
        )
        .join(TMDBSeries, TMDBSeries.tmdb_id == UserSeriesTracking.series_tmdb_id)
        .where(UserSeriesTracking.user_id == user_id)
        .order_by(UserSeriesTracking.id.asc())
    ).all()
    return [
        TrackedSeriesLiteRow(
            series_tmdb_id=int(r[0]),
            status=str(r[1]),
            added_at=ensure_utc_datetime(r[2]),
            updated_at=ensure_utc_datetime(r[3]),
            title=str(r[4]),
            tmdb_status=r[5],
            genres=r[6],
            total_episodes=int(r[7]) if r[7] is not None else None,
        )
        for r in rows
    ]


def fetch_series_episode_rollups(
    conn: Connection,
    user_id: int,
    today_rome: date,
) -> Dict[int, SeriesEpisodeRollupRow]:
    eff_rt = eff_runtime_expr()
    watched_subq = (
        select(UserEpisodeLog.episode_id)
        .where(UserEpisodeLog.user_id == user_id)
        .distinct()
        .subquery("w_eps")
    )
    is_released = or_(
        and_(TMDBEpisode.air_date.is_not(None), TMDBEpisode.air_date <= today_rome),
        and_(
            TMDBEpisode.air_date.is_(None),
            or_(TMDBSeries.tmdb_status.is_(None), TMDBSeries.tmdb_status != "Returning Series"),
        ),
    )
    rows = conn.execute(
        select(
            TMDBEpisode.series_tmdb_id,
            func.count(TMDBEpisode.id),
            func.coalesce(func.sum(eff_rt), 0),
            func.coalesce(
                func.sum(case((and_(watched_subq.c.episode_id.is_(None), is_released), eff_rt), else_=0)),
                0,
            ),
        )
        .select_from(UserSeriesTracking)
        .join(TMDBSeries, TMDBSeries.tmdb_id == UserSeriesTracking.series_tmdb_id)
        .join(TMDBEpisode, TMDBEpisode.series_tmdb_id == TMDBSeries.tmdb_id)
        .outerjoin(watched_subq, watched_subq.c.episode_id == TMDBEpisode.id)
        .where(UserSeriesTracking.user_id == user_id, TMDBEpisode.season_number > 0)
        .group_by(TMDBEpisode.series_tmdb_id)
    ).all()
    return {
        int(r[0]): SeriesEpisodeRollupRow(
            reg_ep_count=int(r[1] or 0),
            reg_total_minutes=int(r[2] or 0),
            unwatched_released_minutes=int(r[3] or 0),
        )
        for r in rows
    }


def fetch_rolling_and_undated_totals(
    conn: Connection,
    user_id: int,
    *,
    one_month_ago: datetime,
    one_year_ago: datetime,
) -> RollingAndUndatedTotals:
    eff_rt = eff_runtime_expr()
    row = conn.execute(
        select(
            func.coalesce(func.sum(case((and_(UserEpisodeLog.watched_at.is_not(None), UserEpisodeLog.watched_at >= one_month_ago), 1), else_=0)), 0),
            func.coalesce(func.sum(case((and_(UserEpisodeLog.watched_at.is_not(None), UserEpisodeLog.watched_at >= one_year_ago), 1), else_=0)), 0),
            func.coalesce(func.sum(case((and_(UserEpisodeLog.watched_at.is_not(None), UserEpisodeLog.watched_at >= one_year_ago), eff_rt), else_=0)), 0),
            func.coalesce(func.sum(case((UserEpisodeLog.watched_at.is_(None), eff_rt), else_=0)), 0),
        )
        .select_from(UserEpisodeLog)
        .join(TMDBEpisode, TMDBEpisode.id == UserEpisodeLog.episode_id)
        .join(
            UserSeriesTracking,
            (UserSeriesTracking.user_id == UserEpisodeLog.user_id)
            & (UserSeriesTracking.series_tmdb_id == TMDBEpisode.series_tmdb_id),
        )
        .where(UserEpisodeLog.user_id == user_id)
    ).one()
    return RollingAndUndatedTotals(
        episodes_last_month=int(row[0] or 0),
        episodes_last_year=int(row[1] or 0),
        minutes_last_year=int(row[2] or 0),
        undated_minutes=int(row[3] or 0),
    )


def fetch_utc_hour_buckets(
    conn: Connection,
    user_id: int,
    *,
    period_active: bool,
    start_utc: Optional[datetime],
    end_utc_excl: Optional[datetime],
) -> List[UtcHourBucketRow]:
    eff_rt = eff_runtime_expr()
    if conn.dialect.name == "postgresql":
        hour_expr = func.date_trunc("hour", UserEpisodeLog.watched_at)
        exact_zero_expr = case((UserEpisodeLog.watched_at == hour_expr, 1), else_=0)
    else:
        hour_expr = func.strftime("%Y-%m-%dT%H:00:00+00:00", UserEpisodeLog.watched_at)
        w_txt = func.cast(UserEpisodeLog.watched_at, String)
        exact_zero_expr = case(
            (
                and_(
                    func.strftime("%M:%S", UserEpisodeLog.watched_at) == "00:00",
                    func.strftime("%f", UserEpisodeLog.watched_at) == "00.000",
                    not_(w_txt.op("GLOB")("*.000[1-9]*")),
                    not_(w_txt.op("GLOB")("*.0000[1-9]*")),
                    not_(w_txt.op("GLOB")("*.00000[1-9]*")),
                ),
                1,
            ),
            else_=0,
        )

    filters = [UserEpisodeLog.user_id == user_id]
    filters.append(
        period_clause(UserEpisodeLog.watched_at, start_utc, end_utc_excl)
        if period_active
        else UserEpisodeLog.watched_at.is_not(None)
    )

    rows = conn.execute(
        select(
            hour_expr,
            func.count(UserEpisodeLog.id),
            func.coalesce(func.sum(eff_rt), 0),
            func.min(UserEpisodeLog.id),
            func.coalesce(func.sum(exact_zero_expr), 0),
        )
        .select_from(UserEpisodeLog)
        .join(TMDBEpisode, TMDBEpisode.id == UserEpisodeLog.episode_id)
        .join(
            UserSeriesTracking,
            (UserSeriesTracking.user_id == UserEpisodeLog.user_id)
            & (UserSeriesTracking.series_tmdb_id == TMDBEpisode.series_tmdb_id),
        )
        .where(*filters)
        .group_by(hour_expr)
    ).all()

    out: List[UtcHourBucketRow] = []
    for raw_hr, cnt, mins, min_id, zero_cnt in rows:
        if raw_hr is None:
            continue
        dt_utc = (
            datetime.fromisoformat(raw_hr).astimezone(timezone.utc)
            if isinstance(raw_hr, str)
            else ensure_utc_datetime(raw_hr)
        )
        assert dt_utc is not None
        out.append(
            UtcHourBucketRow(
                hour_utc=dt_utc,
                ep_count=int(cnt or 0),
                sum_minutes=int(mins or 0),
                first_log_id=int(min_id or 0),
                exact_zero_min_sec_count=int(zero_cnt or 0),
            )
        )
    return out
