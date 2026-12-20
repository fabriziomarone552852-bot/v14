"""
Lightweight SQLAlchemy Core loader for `GET /trackers/series/watch-calendar`.
Avoids loading full `TMDBSeries` / `TMDBEpisode` / `UserEpisodeLog` ORM entities
and omits heavy `notes` text payloads, while preserving exact per-watch item
granularity (no day/series grouping).
"""
from __future__ import annotations

from datetime import date
from typing import Dict, List, Optional, Tuple

from sqlalchemy import select
from sqlalchemy.orm import Session

from backend.domains.trackers.diary_cursor import rome_day_bounds_utc, rome_day_str
from backend.domains.trackers.models import (
    TMDBEpisode,
    TMDBSeries,
    UserEpisodeLog,
    UserSeriesLog,
    UserSeriesTracking,
)
from backend.domains.trackers.schemas import WatchCalendarItemResponse
from backend.domains.trackers.series_progress import ensure_utc_datetime
from backend.domains.users.models import User


def get_series_watch_calendar(
    db: Session,
    current_user: User,
    start_date: date,
    end_date: date,
) -> List[WatchCalendarItemResponse]:
    start_utc, _ = rome_day_bounds_utc(start_date)
    _, end_utc = rome_day_bounds_utc(end_date)
    uid = current_user.id

    conn = db.connection()
    # Query 1: scalar episode watch rows (no TMDBSeries join, no `notes` text, no episode `overview`)
    ep_rows = conn.execute(
        select(
            UserEpisodeLog.watched_at,
            UserEpisodeLog.rating,
            TMDBEpisode.id,
            TMDBEpisode.series_tmdb_id,
            TMDBEpisode.season_number,
            TMDBEpisode.episode_number,
            TMDBEpisode.title,
        )
        .join(TMDBEpisode, TMDBEpisode.id == UserEpisodeLog.episode_id)
        .join(
            UserSeriesTracking,
            (UserSeriesTracking.series_tmdb_id == TMDBEpisode.series_tmdb_id)
            & (UserSeriesTracking.user_id == UserEpisodeLog.user_id),
        )
        .where(
            UserEpisodeLog.user_id == uid,
            UserEpisodeLog.watched_at.is_not(None),
            UserEpisodeLog.watched_at >= start_utc,
            UserEpisodeLog.watched_at < end_utc,
        )
        .order_by(UserEpisodeLog.watched_at.asc(), UserEpisodeLog.id.asc())
    ).all()

    # Query 2: scalar series-level completion logs in the month (no `notes`, no ORM)
    series_log_rows = conn.execute(
        select(
            UserSeriesLog.watched_at,
            UserSeriesLog.rating,
            UserSeriesLog.series_tmdb_id,
        )
        .join(
            UserSeriesTracking,
            (UserSeriesTracking.series_tmdb_id == UserSeriesLog.series_tmdb_id)
            & (UserSeriesTracking.user_id == UserSeriesLog.user_id),
        )
        .where(
            UserSeriesLog.user_id == uid,
            UserSeriesLog.watched_at.is_not(None),
            UserSeriesLog.watched_at >= start_utc,
            UserSeriesLog.watched_at < end_utc,
        )
        .order_by(UserSeriesLog.watched_at.asc(), UserSeriesLog.id.asc())
    ).all()

    if not ep_rows and not series_log_rows:
        return []

    distinct_series_ids = list(
        {int(r[3]) for r in ep_rows} | {int(r[2]) for r in series_log_rows}
    )

    # Query 3: load `(tracking_id, title, poster_path)` ONCE per distinct watched series
    series_meta: Dict[int, Tuple[int, str, Optional[str]]] = {}
    meta_rows = conn.execute(
        select(
            UserSeriesTracking.id,
            TMDBSeries.tmdb_id,
            TMDBSeries.title,
            UserSeriesTracking.custom_poster_path,
            TMDBSeries.poster_path,
        )
        .join(TMDBSeries, TMDBSeries.tmdb_id == UserSeriesTracking.series_tmdb_id)
        .where(
            UserSeriesTracking.user_id == uid,
            TMDBSeries.tmdb_id.in_(distinct_series_ids),
        )
    ).all()
    for trk_id, tmdb_id, title, custom_poster, poster in meta_rows:
        t_int = int(tmdb_id)
        series_meta[t_int] = (
            int(trk_id) if trk_id is not None else t_int,
            str(title),
            custom_poster or poster,
        )

    items: List[WatchCalendarItemResponse] = []
    seen_day_series: set[Tuple[str, int]] = set()
    construct_item = WatchCalendarItemResponse.model_construct

    for w_raw, rating, ep_id, s_tmdb_id, s_num, e_num, ep_title in ep_rows:
        w_utc = ensure_utc_datetime(w_raw)
        meta = series_meta.get(int(s_tmdb_id))
        if w_utc is None or meta is None:
            continue
        s_ref_id, s_title, s_poster = meta
        d_str = rome_day_str(w_utc)
        seen_day_series.add((d_str, s_ref_id))
        items.append(
            construct_item(
                date_str=d_str,
                series_id=s_ref_id,
                series_tmdb_id=int(s_tmdb_id),
                series_title=s_title,
                poster_path=s_poster,
                episode_id=int(ep_id),
                season_number=int(s_num),
                episode_number=int(e_num),
                episode_title=ep_title,
                watched_at=w_utc,
                rating=rating,
                notes=None,
            )
        )

    for w_raw, rating, s_tmdb_id in series_log_rows:
        w_utc = ensure_utc_datetime(w_raw)
        meta = series_meta.get(int(s_tmdb_id))
        if w_utc is None or meta is None:
            continue
        s_ref_id, s_title, s_poster = meta
        d_str = rome_day_str(w_utc)
        if (d_str, s_ref_id) in seen_day_series:
            continue
        seen_day_series.add((d_str, s_ref_id))
        items.append(
            construct_item(
                date_str=d_str,
                series_id=s_ref_id,
                series_tmdb_id=int(s_tmdb_id),
                series_title=s_title,
                poster_path=s_poster,
                episode_id=0,
                season_number=0,
                episode_number=0,
                episode_title="Serie completata / vista",
                watched_at=w_utc,
                rating=rating,
                notes=None,
            )
        )

    return items
