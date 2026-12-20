"""
Paginated keyset history loader for `GET /trackers/diary/history`.
Ranks Europe/Rome days on 5 lightweight scalar columns and hydrates only the
winning `<= 120` page items via lite `IN` queries.
"""
from __future__ import annotations

from collections import defaultdict
from datetime import date, datetime
from typing import Dict, List, Optional, Sequence, Tuple

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from backend.domains.trackers.diary_cursor import (
    MAX_PAGE_ITEMS,
    RankedLogIdRow,
    RankTuple,
    compute_ranks_for_scalar_rows,
    decode_diary_cursor,
    encode_diary_cursor,
    rome_day_bounds_utc,
)
from backend.domains.trackers.models import (
    TMDBEpisode,
    TMDBSeries,
    UserEpisodeLog,
    UserSeriesTracking,
)
from backend.domains.trackers.schemas import (
    DiaryEpisodeLite,
    DiaryHistoryItem,
    DiaryHistoryPage,
    DiarySeriesLite,
)
from backend.domains.trackers.series_progress import ROME_TZ, ensure_utc_datetime
from backend.domains.users.models import User

_CONSTRUCT_SERIES_LITE = DiarySeriesLite.model_construct
_CONSTRUCT_EP_LITE = DiaryEpisodeLite.model_construct


def _probe_watched_timestamps(
    db: Session,
    user_id: int,
    *,
    end_utc: Optional[datetime],
    limit: int,
) -> List[datetime]:
    stmt = (
        select(UserEpisodeLog.watched_at)
        .join(TMDBEpisode, TMDBEpisode.id == UserEpisodeLog.episode_id)
        .join(
            UserSeriesTracking,
            (UserSeriesTracking.series_tmdb_id == TMDBEpisode.series_tmdb_id)
            & (UserSeriesTracking.user_id == UserEpisodeLog.user_id),
        )
        .where(
            UserEpisodeLog.user_id == user_id,
            UserEpisodeLog.watched_at.is_not(None),
        )
    )
    if end_utc is not None:
        stmt = stmt.where(UserEpisodeLog.watched_at < end_utc)
    stmt = stmt.order_by(UserEpisodeLog.watched_at.desc(), UserEpisodeLog.id.desc()).limit(limit)
    conn = db.connection()
    out: List[datetime] = []
    for raw_dt in conn.execute(stmt).scalars().all():
        w_utc = ensure_utc_datetime(raw_dt)
        if w_utc is not None:
            out.append(w_utc)
    return out


def _query_range_scalar_rows(
    db: Session,
    user_id: int,
    start_utc: datetime,
    end_utc: datetime,
) -> List[Tuple[int, datetime, int, int, int]]:
    stmt = (
        select(
            UserEpisodeLog.id,
            UserEpisodeLog.watched_at,
            TMDBEpisode.series_tmdb_id,
            TMDBEpisode.season_number,
            TMDBEpisode.episode_number,
        )
        .join(TMDBEpisode, TMDBEpisode.id == UserEpisodeLog.episode_id)
        .join(
            UserSeriesTracking,
            (UserSeriesTracking.series_tmdb_id == TMDBEpisode.series_tmdb_id)
            & (UserSeriesTracking.user_id == UserEpisodeLog.user_id),
        )
        .where(
            UserEpisodeLog.user_id == user_id,
            UserEpisodeLog.watched_at.is_not(None),
            UserEpisodeLog.watched_at >= start_utc,
            UserEpisodeLog.watched_at < end_utc,
        )
    )
    out: List[Tuple[int, datetime, int, int, int]] = []
    for lid, w_at, s_id, s_num, e_num in db.connection().execute(stmt).all():
        w_utc = ensure_utc_datetime(w_at)
        if w_utc is not None:
            out.append((int(lid), w_utc, int(s_id), int(s_num), int(e_num)))
    return out


def _query_day_ranked_log_ids(
    db: Session,
    user_id: int,
    start_utc: datetime,
    end_utc: datetime,
) -> List[RankedLogIdRow]:
    return compute_ranks_for_scalar_rows(
        _query_range_scalar_rows(db, user_id, start_utc, end_utc)
    )


def _hydrate_history_items_for_log_ids(
    db: Session,
    user_id: int,
    ordered_log_ids: Sequence[int],
) -> List[DiaryHistoryItem]:
    if not ordered_log_ids:
        return []

    conn = db.connection()
    log_ep_rows = conn.execute(
        select(
            UserEpisodeLog.id,
            UserEpisodeLog.watched_at,
            UserEpisodeLog.rating,
            func.length(func.trim(func.coalesce(UserEpisodeLog.notes, ""))),
            TMDBEpisode.id,
            TMDBEpisode.series_tmdb_id,
            TMDBEpisode.season_number,
            TMDBEpisode.episode_number,
            TMDBEpisode.title,
            TMDBEpisode.air_date,
            TMDBEpisode.still_path,
        )
        .join(TMDBEpisode, TMDBEpisode.id == UserEpisodeLog.episode_id)
        .where(UserEpisodeLog.id.in_(ordered_log_ids), UserEpisodeLog.user_id == user_id)
    ).all()
    if not log_ep_rows:
        return []

    distinct_series_ids = list({int(row[5]) for row in log_ep_rows})
    distinct_ep_ids = list({int(row[4]) for row in log_ep_rows})

    series_lite_by_tmdb: Dict[int, DiarySeriesLite] = {}
    series_rows = conn.execute(
        select(
            UserSeriesTracking.id,
            TMDBSeries.tmdb_id,
            TMDBSeries.title,
            TMDBSeries.poster_path,
            UserSeriesTracking.custom_poster_path,
            TMDBSeries.backdrop_path,
            UserSeriesTracking.custom_backdrop_path,
            TMDBSeries.tmdb_status,
            UserSeriesTracking.status,
            UserSeriesTracking.is_rewatching,
            UserSeriesTracking.added_at,
            UserSeriesTracking.updated_at,
        )
        .join(TMDBSeries, TMDBSeries.tmdb_id == UserSeriesTracking.series_tmdb_id)
        .where(
            UserSeriesTracking.user_id == user_id,
            TMDBSeries.tmdb_id.in_(distinct_series_ids),
        )
    ).all()
    for sr in series_rows:
        series_lite_by_tmdb[int(sr[1])] = _CONSTRUCT_SERIES_LITE(
            id=sr[0],
            tmdb_id=int(sr[1]),
            title=sr[2],
            poster_path=sr[4] or sr[3],
            custom_poster_path=sr[4],
            backdrop_path=sr[6] or sr[5],
            tmdb_status=sr[7],
            status=sr[8],
            is_rewatching=bool(sr[9]),
            added_at=sr[10],
            updated_at=sr[11],
        )

    wc_by_ep: Dict[int, int] = {
        int(ep_id): int(cnt or 0)
        for ep_id, cnt in conn.execute(
            select(UserEpisodeLog.episode_id, func.count())
            .where(UserEpisodeLog.user_id == user_id, UserEpisodeLog.episode_id.in_(distinct_ep_ids))
            .group_by(UserEpisodeLog.episode_id)
        ).all()
    }

    item_by_log_id: Dict[int, DiaryHistoryItem] = {}
    for lr in log_ep_rows:
        lid, w_raw, rating, notes_len, ep_id, s_tmdb_id, s_num, e_num, ep_title, ep_air_date, ep_still = lr
        w_utc = ensure_utc_datetime(w_raw)
        s_lite = series_lite_by_tmdb.get(int(s_tmdb_id))
        if w_utc is None or s_lite is None:
            continue
        wc = wc_by_ep.get(int(ep_id), 1)
        item_by_log_id[int(lid)] = DiaryHistoryItem.model_construct(
            log_id=int(lid),
            watched_at=w_utc,
            rating=rating,
            has_notes=bool((notes_len or 0) > 0),
            series=s_lite,
            episode=_CONSTRUCT_EP_LITE(
                id=int(ep_id),
                series_tmdb_id=int(s_tmdb_id),
                season_number=int(s_num),
                episode_number=int(e_num),
                title=ep_title,
                air_date=ep_air_date,
                still_path=ep_still,
                watch_count=wc,
                is_watched=wc > 0,
            ),
        )

    return [item_by_log_id[lid] for lid in ordered_log_ids if lid in item_by_log_id]


def _has_logs_before(db: Session, user_id: int, before_utc: datetime) -> bool:
    stmt = (
        select(UserEpisodeLog.id)
        .join(TMDBEpisode, TMDBEpisode.id == UserEpisodeLog.episode_id)
        .join(
            UserSeriesTracking,
            (UserSeriesTracking.series_tmdb_id == TMDBEpisode.series_tmdb_id)
            & (UserSeriesTracking.user_id == UserEpisodeLog.user_id),
        )
        .where(
            UserEpisodeLog.user_id == user_id,
            UserEpisodeLog.watched_at.is_not(None),
            UserEpisodeLog.watched_at < before_utc,
        )
        .order_by(UserEpisodeLog.watched_at.desc(), UserEpisodeLog.id.desc())
        .limit(1)
    )
    return db.connection().execute(stmt).scalar_one_or_none() is not None


def _probe_implies_logs_before(
    db: Session,
    user_id: int,
    probe_dts: Sequence[datetime],
    eff_limit: int,
    boundary_start_utc: datetime,
) -> bool:
    """Avoid an extra SQL round-trip whenever `probe_dts` already answers `watched_at < boundary`."""
    if not probe_dts:
        return False
    if probe_dts[-1] < boundary_start_utc:
        return True
    if len(probe_dts) <= eff_limit:
        return False
    return _has_logs_before(db, user_id, boundary_start_utc)


def get_diary_history(
    db: Session,
    current_user: User,
    *,
    cursor: Optional[str] = None,
    limit: int = 30,
) -> DiaryHistoryPage:
    eff_limit = max(1, min(int(limit or 30), MAX_PAGE_ITEMS))
    decoded = decode_diary_cursor(cursor)

    if decoded and decoded.get("mode") == "intra_day":
        day_iso = str(decoded["day"])
        target_day = date.fromisoformat(day_iso)
        raw_rank = decoded["rank"]
        cursor_rank: RankTuple = (
            str(raw_rank[0]),
            int(raw_rank[1]),
            int(raw_rank[2]),
            int(raw_rank[3]),
            int(raw_rank[4]),
            int(raw_rank[5]),
            int(raw_rank[6]),
            int(raw_rank[7]),
        )
        start_utc, end_utc = rome_day_bounds_utc(target_day)
        ranked_day = _query_day_ranked_log_ids(db, current_user.id, start_utc, end_utc)
        eligible = sorted(
            (r for r in ranked_day if r.rank < cursor_rank),
            key=lambda r: r.rank,
            reverse=True,
        )
        if not eligible:
            if not _has_logs_before(db, current_user.id, start_utc):
                return DiaryHistoryPage(items=[], next_cursor=None)
            return get_diary_history(
                db,
                current_user,
                cursor=encode_diary_cursor({"mode": "before_day", "day": day_iso}),
                limit=eff_limit,
            )

        page_slice = eligible[:eff_limit]
        if len(eligible) > eff_limit:
            next_c: Optional[str] = encode_diary_cursor(
                {"mode": "intra_day", "day": day_iso, "rank": list(page_slice[-1].rank)}
            )
        elif _has_logs_before(db, current_user.id, start_utc):
            next_c = encode_diary_cursor({"mode": "before_day", "day": day_iso})
        else:
            next_c = None

        ordered_ids = [r.log_id for r in reversed(page_slice)]
        return DiaryHistoryPage(
            items=_hydrate_history_items_for_log_ids(db, current_user.id, ordered_ids),
            next_cursor=next_c,
        )

    upper_utc: Optional[datetime] = None
    if decoded and decoded.get("mode") == "before_day":
        prev_day = date.fromisoformat(str(decoded["day"]))
        upper_utc, _ = rome_day_bounds_utc(prev_day)

    probe_dts = _probe_watched_timestamps(
        db, current_user.id, end_utc=upper_utc, limit=eff_limit + 1
    )
    if not probe_dts:
        return DiaryHistoryPage(items=[], next_cursor=None)

    touched_days_desc: List[date] = []
    seen_days: set[date] = set()
    for w_dt in probe_dts[:eff_limit]:
        d = w_dt.astimezone(ROME_TZ).date()
        if d not in seen_days:
            seen_days.add(d)
            touched_days_desc.append(d)

    # Single O(1) range query spanning all touched Europe/Rome days instead of 1 query per day
    oldest_start, _ = rome_day_bounds_utc(touched_days_desc[-1])
    _, newest_end = rome_day_bounds_utc(touched_days_desc[0])
    range_end_utc = min(newest_end, upper_utc) if upper_utc is not None else newest_end

    rows_by_day: Dict[date, List[Tuple[int, datetime, int, int, int]]] = defaultdict(list)
    for row in _query_range_scalar_rows(db, current_user.id, oldest_start, range_end_utc):
        rows_by_day[row[1].astimezone(ROME_TZ).date()].append(row)

    collected_ranked: List[RankedLogIdRow] = []
    next_cursor_out: Optional[str] = None
    last_completed_day: Optional[date] = None

    for d in touched_days_desc:
        d_start, _ = rome_day_bounds_utc(d)
        ranked_day_asc = sorted(
            compute_ranks_for_scalar_rows(rows_by_day.get(d, ())),
            key=lambda r: r.rank,
        )

        if len(collected_ranked) + len(ranked_day_asc) <= MAX_PAGE_ITEMS:
            collected_ranked.extend(ranked_day_asc)
            last_completed_day = d
            if len(collected_ranked) >= eff_limit:
                break
        else:
            needed = max(1, eff_limit - len(collected_ranked))
            ranked_day_desc = list(reversed(ranked_day_asc))
            slice_desc = ranked_day_desc[:needed]
            collected_ranked.extend(slice_desc)
            if len(ranked_day_desc) > needed:
                next_cursor_out = encode_diary_cursor(
                    {"mode": "intra_day", "day": d.isoformat(), "rank": list(slice_desc[-1].rank)}
                )
            elif _probe_implies_logs_before(db, current_user.id, probe_dts, eff_limit, d_start):
                next_cursor_out = encode_diary_cursor({"mode": "before_day", "day": d.isoformat()})
            last_completed_day = None
            break

    if last_completed_day is not None and next_cursor_out is None:
        lc_start, _ = rome_day_bounds_utc(last_completed_day)
        if _probe_implies_logs_before(db, current_user.id, probe_dts, eff_limit, lc_start):
            next_cursor_out = encode_diary_cursor(
                {"mode": "before_day", "day": last_completed_day.isoformat()}
            )

    collected_ranked.sort(key=lambda r: r.rank)
    ordered_ids = [r.log_id for r in collected_ranked]
    return DiaryHistoryPage(
        items=_hydrate_history_items_for_log_ids(db, current_user.id, ordered_ids),
        next_cursor=next_cursor_out,
    )
