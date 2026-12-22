"""
Query SQL aggregate `O(1)` per rewatch, piattaforme, voti episodio e recensioni serie
in `GET /trackers/series/full-stats` (`v15.9.12` — `TRACKERS-066`).
"""
from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from typing import List, Optional, Sequence, Tuple

from sqlalchemy import Connection, and_, case, func, literal, select, union_all

from backend.domains.trackers.models import (
    TMDBEpisode,
    TMDBSeries,
    UserEpisodeLog,
    UserSeriesLog,
    UserSeriesTracking,
    UserTVPlatform,
)
from backend.domains.trackers.series_progress import ensure_utc_datetime
from backend.domains.trackers.series_stats_utils import DEFAULT_EPISODE_RUNTIME


@dataclass(frozen=True)
class SeriesRewatchRollupRow:
    series_tmdb_id: int
    period_watches_all_seasons: int
    watched_reg_eps_global: int
    total_reg_watches_global: int
    reg_rewatches_in_period: int
    first_watch_minutes_in_period: int
    rewatch_minutes_in_period: int


@dataclass(frozen=True)
class TopRewatchedEpisodeRow:
    episode_id: int
    series_title: str
    season_number: int
    episode_number: int
    episode_title: Optional[str]
    rewatch_count: int


@dataclass(frozen=True)
class SeriesLogScalarRow:
    series_tmdb_id: int
    rating: Optional[float]
    watched_at: Optional[datetime]


def eff_runtime_expr():
    return case(
        (and_(TMDBEpisode.runtime.is_not(None), TMDBEpisode.runtime > 0), TMDBEpisode.runtime),
        else_=DEFAULT_EPISODE_RUNTIME,
    )


def period_clause(col, start_utc: Optional[datetime], end_utc_excl: Optional[datetime]):
    conds = [col.is_not(None)]
    if start_utc is not None:
        conds.append(col >= start_utc)
    if end_utc_excl is not None:
        conds.append(col < end_utc_excl)
    return and_(*conds)


def fetch_rewatch_rollups(
    conn: Connection,
    user_id: int,
    *,
    period_active: bool,
    start_utc: Optional[datetime],
    end_utc_excl: Optional[datetime],
) -> Tuple[List[SeriesRewatchRollupRow], List[TopRewatchedEpisodeRow]]:
    eff_rt = eff_runtime_expr()
    in_per_expr = (
        case((period_clause(UserEpisodeLog.watched_at, start_utc, end_utc_excl), 1), else_=0)
        if period_active
        else literal(1)
    )

    # 1) Rollup serie + prima visione vs rewatch con puro GROUP BY episode_id (zero window sort!)
    null_cnt_col = func.sum(case((UserEpisodeLog.watched_at.is_(None), 1), else_=0))
    min_w_col = func.min(UserEpisodeLog.watched_at)
    ep_agg = (
        select(
            UserEpisodeLog.episode_id.label("episode_id"),
            TMDBEpisode.series_tmdb_id.label("series_tmdb_id"),
            TMDBEpisode.season_number.label("season_number"),
            eff_rt.label("eff_rt"),
            func.count(UserEpisodeLog.id).label("cnt_all"),
            func.coalesce(func.sum(in_per_expr), 0).label("cnt_period"),
            null_cnt_col.label("null_cnt"),
            min_w_col.label("min_watched_at"),
        )
        .select_from(UserEpisodeLog)
        .join(TMDBEpisode, TMDBEpisode.id == UserEpisodeLog.episode_id)
        .join(
            UserSeriesTracking,
            (UserSeriesTracking.user_id == UserEpisodeLog.user_id)
            & (UserSeriesTracking.series_tmdb_id == TMDBEpisode.series_tmdb_id),
        )
        .where(UserEpisodeLog.user_id == user_id)
        .group_by(
            UserEpisodeLog.episode_id,
            TMDBEpisode.series_tmdb_id,
            TMDBEpisode.season_number,
            eff_rt,
        )
        .subquery("ep_agg")
    )

    if period_active:
        first_in_per = case(
            (
                and_(
                    ep_agg.c.cnt_period > 0,
                    ep_agg.c.null_cnt == 0,
                    period_clause(ep_agg.c.min_watched_at, start_utc, end_utc_excl),
                ),
                1,
            ),
            else_=0,
        )
    else:
        first_in_per = literal(1)

    rew_in_per = ep_agg.c.cnt_period - first_in_per

    series_rows = conn.execute(
        select(
            ep_agg.c.series_tmdb_id,
            func.coalesce(func.sum(ep_agg.c.cnt_period), 0),
            func.coalesce(func.sum(case((ep_agg.c.season_number > 0, 1), else_=0)), 0),
            func.coalesce(func.sum(case((ep_agg.c.season_number > 0, ep_agg.c.cnt_all), else_=0)), 0),
            func.coalesce(func.sum(case((ep_agg.c.season_number > 0, rew_in_per), else_=0)), 0),
            func.coalesce(func.sum(first_in_per * ep_agg.c.eff_rt), 0),
            func.coalesce(func.sum(rew_in_per * ep_agg.c.eff_rt), 0),
        ).group_by(ep_agg.c.series_tmdb_id)
    ).all()

    # 2) Top 10 episodi rivisti (window function ristretta e idratazione titolo sui soli Top 10)
    rn_col = func.row_number().over(
        partition_by=UserEpisodeLog.episode_id,
        order_by=(
            case((UserEpisodeLog.watched_at.is_(None), 0), else_=1).asc(),
            UserEpisodeLog.watched_at.asc(),
            UserEpisodeLog.id.asc(),
        ),
    )
    cnt_all_col = func.count(UserEpisodeLog.id).over(partition_by=UserEpisodeLog.episode_id)
    ranked = (
        select(
            UserEpisodeLog.id.label("log_id"),
            UserEpisodeLog.episode_id.label("episode_id"),
            TMDBEpisode.series_tmdb_id.label("series_tmdb_id"),
            rn_col.label("rn"),
            cnt_all_col.label("cnt_all"),
            in_per_expr.label("in_period"),
        )
        .select_from(UserEpisodeLog)
        .join(TMDBEpisode, TMDBEpisode.id == UserEpisodeLog.episode_id)
        .join(
            UserSeriesTracking,
            (UserSeriesTracking.user_id == UserEpisodeLog.user_id)
            & (UserSeriesTracking.series_tmdb_id == TMDBEpisode.series_tmdb_id),
        )
        .where(UserEpisodeLog.user_id == user_id)
        .subquery("ranked_ep_logs")
    )

    rewatch_cnt_expr = case((func.max(ranked.c.cnt_all) < 2, 2), else_=func.max(ranked.c.cnt_all))
    first_rew_id = func.min(ranked.c.log_id)
    top_ep_rows = conn.execute(
        select(
            ranked.c.episode_id,
            TMDBSeries.title,
            TMDBEpisode.season_number,
            TMDBEpisode.episode_number,
            TMDBEpisode.title,
            rewatch_cnt_expr.label("rewatch_cnt"),
        )
        .join(TMDBEpisode, TMDBEpisode.id == ranked.c.episode_id)
        .join(TMDBSeries, TMDBSeries.tmdb_id == ranked.c.series_tmdb_id)
        .where(ranked.c.rn > 1, ranked.c.in_period == 1)
        .group_by(
            ranked.c.episode_id,
            TMDBSeries.title,
            TMDBEpisode.season_number,
            TMDBEpisode.episode_number,
            TMDBEpisode.title,
        )
        .order_by(rewatch_cnt_expr.desc(), first_rew_id.asc())
        .limit(10)
    ).all()

    return (
        [
            SeriesRewatchRollupRow(
                series_tmdb_id=int(r[0]),
                period_watches_all_seasons=int(r[1] or 0),
                watched_reg_eps_global=int(r[2] or 0),
                total_reg_watches_global=int(r[3] or 0),
                reg_rewatches_in_period=int(r[4] or 0),
                first_watch_minutes_in_period=int(r[5] or 0),
                rewatch_minutes_in_period=int(r[6] or 0),
            )
            for r in series_rows
        ],
        [
            TopRewatchedEpisodeRow(
                episode_id=int(r[0]),
                series_title=str(r[1]),
                season_number=int(r[2]),
                episode_number=int(r[3]),
                episode_title=r[4],
                rewatch_count=int(r[5]),
            )
            for r in top_ep_rows
        ],
    )


def fetch_platform_and_ep_rating_rollups(
    conn: Connection,
    user_id: int,
    *,
    period_active: bool,
    start_utc: Optional[datetime],
    end_utc_excl: Optional[datetime],
) -> Tuple[Sequence[Tuple[str, int]], Sequence[Tuple[float, int]]]:
    base_filters = [UserEpisodeLog.user_id == user_id]
    if period_active:
        base_filters.append(period_clause(UserEpisodeLog.watched_at, start_utc, end_utc_excl))

    trimmed_name = func.trim(UserTVPlatform.name)
    plat_stmt = (
        select(
            literal("P").label("kind"),
            trimmed_name.label("plat_name"),
            literal(0.0).label("rating_val"),
            func.count(UserEpisodeLog.id).label("cnt"),
            func.min(UserEpisodeLog.id).label("first_id"),
        )
        .select_from(UserEpisodeLog)
        .join(TMDBEpisode, TMDBEpisode.id == UserEpisodeLog.episode_id)
        .join(
            UserSeriesTracking,
            (UserSeriesTracking.user_id == UserEpisodeLog.user_id)
            & (UserSeriesTracking.series_tmdb_id == TMDBEpisode.series_tmdb_id),
        )
        .join(UserTVPlatform, UserTVPlatform.id == UserEpisodeLog.viewing_platform_id)
        .where(*base_filters, UserTVPlatform.name.is_not(None), trimmed_name != "")
        .group_by(trimmed_name)
    )

    rating_stmt = (
        select(
            literal("R").label("kind"),
            literal("").label("plat_name"),
            UserEpisodeLog.rating.label("rating_val"),
            func.count(UserEpisodeLog.id).label("cnt"),
            literal(0).label("first_id"),
        )
        .select_from(UserEpisodeLog)
        .join(TMDBEpisode, TMDBEpisode.id == UserEpisodeLog.episode_id)
        .join(
            UserSeriesTracking,
            (UserSeriesTracking.user_id == UserEpisodeLog.user_id)
            & (UserSeriesTracking.series_tmdb_id == TMDBEpisode.series_tmdb_id),
        )
        .where(*base_filters, UserEpisodeLog.rating.is_not(None), UserEpisodeLog.rating > 0)
        .group_by(UserEpisodeLog.rating)
    )

    combined_rows = conn.execute(union_all(plat_stmt, rating_stmt)).all()
    plat_raw: List[Tuple[str, int, int]] = []
    rating_out: List[Tuple[float, int]] = []
    for kind, pname, rval, cnt, fid in combined_rows:
        if kind == "P":
            plat_raw.append((str(pname), int(cnt), int(fid or 0)))
        else:
            rating_out.append((float(rval), int(cnt)))
    plat_raw.sort(key=lambda x: (-x[1], x[2]))
    return ([(p, c) for p, c, _fid in plat_raw], rating_out)


def fetch_series_logs_scalar(conn: Connection, user_id: int) -> List[SeriesLogScalarRow]:
    rows = conn.execute(
        select(UserSeriesLog.series_tmdb_id, UserSeriesLog.rating, UserSeriesLog.watched_at)
        .join(
            UserSeriesTracking,
            (UserSeriesTracking.user_id == UserSeriesLog.user_id)
            & (UserSeriesTracking.series_tmdb_id == UserSeriesLog.series_tmdb_id),
        )
        .where(UserSeriesLog.user_id == user_id)
        .order_by(UserSeriesLog.id.asc())
    ).all()
    return [
        SeriesLogScalarRow(
            series_tmdb_id=int(r[0]),
            rating=float(r[1]) if r[1] is not None else None,
            watched_at=ensure_utc_datetime(r[2]),
        )
        for r in rows
    ]
