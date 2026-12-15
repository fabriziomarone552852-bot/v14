"""
Backend service for TV Series Mobile Diary (`/trackers/diary/next` and
`/trackers/diary/history`), Watch Calendar (`/trackers/series/watch-calendar`),
and canonical single-series mutation envelopes.
"""
from __future__ import annotations

from datetime import date, datetime
from typing import Dict, List, Optional, Sequence, Tuple

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from backend.domains.trackers import repository
from backend.domains.trackers.diary_cursor import (
    MAX_PAGE_ITEMS,
    RankedHistoryRow,
    RankTuple,
    build_diary_episode_lite,
    build_diary_series_lite,
    compute_display_ranks_for_items,
    decode_diary_cursor,
    encode_diary_cursor,
    rome_day_bounds_utc,
    rome_day_str,
    sort_on_hold_cards,
    to_js_epoch_ms,
)
from backend.domains.trackers.models import (
    TMDBEpisode,
    TMDBSeries,
    UserEpisodeLog,
    UserSeriesLog,
    UserSeriesTracking,
)
from backend.domains.trackers.schemas import (
    DiaryEpisodeCard,
    DiaryEpisodeLite,
    DiaryHistoryItem,
    DiaryHistoryPage,
    TVEpisodeMutationResponse,
    TVEpisodeResponse,
    WatchCalendarItemResponse,
)
from backend.domains.trackers.series_progress import (
    ROME_TZ,
    SeriesProgressResult,
    ensure_utc_datetime,
    load_progress_batch,
)
from backend.domains.trackers.series_summary_loader import (
    load_series_summaries_for_trackings,
)
from backend.domains.users.models import User

__all__ = [
    "MAX_PAGE_ITEMS",
    "build_canonical_episode_mutation_response",
    "build_diary_cards_for_trackings",
    "compute_display_ranks_for_items",
    "get_diary_history",
    "get_diary_next",
    "get_series_watch_calendar",
    "rome_day_bounds_utc",
    "to_js_epoch_ms",
]


def build_diary_cards_for_trackings(
    db: Session,
    user_id: int,
    trackings: Sequence[UserSeriesTracking],
    progress_map: Dict[int, SeriesProgressResult],
) -> List[DiaryEpisodeCard]:
    ep_ids = [
        prog.diary.episode_id
        for prog in progress_map.values()
        if prog.diary is not None
    ]
    if not ep_ids:
        return []

    ep_by_id: Dict[int, TMDBEpisode] = {
        ep.id: ep
        for ep in db.execute(select(TMDBEpisode).where(TMDBEpisode.id.in_(ep_ids))).scalars().all()
    }
    wc_by_ep: Dict[int, int] = {
        ep_id: int(cnt or 0)
        for ep_id, cnt in db.execute(
            select(UserEpisodeLog.episode_id, func.count(UserEpisodeLog.id))
            .where(UserEpisodeLog.user_id == user_id, UserEpisodeLog.episode_id.in_(ep_ids))
            .group_by(UserEpisodeLog.episode_id)
        ).all()
    }

    next_cards: List[DiaryEpisodeCard] = []
    on_hold_cards: List[DiaryEpisodeCard] = []
    unstarted_cards: List[DiaryEpisodeCard] = []

    for t in trackings:
        s = t.tmdb_series
        if s is None:
            continue
        prog = progress_map.get(t.series_tmdb_id)
        if prog is None or prog.diary is None:
            continue
        ep = ep_by_id.get(prog.diary.episode_id)
        if ep is None:
            continue
        card = DiaryEpisodeCard(
            section=prog.diary.section,
            series=build_diary_series_lite(t, s),
            episode=build_diary_episode_lite(ep, wc_by_ep.get(ep.id, 0)),
            remaining_after=prog.diary.remaining_after,
            last_activity_at=prog.diary.last_activity_at,
            is_new_release=prog.diary.is_new_release,
        )
        if card.section == "next":
            next_cards.append(card)
        elif card.section == "on_hold":
            on_hold_cards.append(card)
        else:
            unstarted_cards.append(card)

    next_cards.sort(
        key=lambda c: to_js_epoch_ms(c.last_activity_at) if c.last_activity_at else 0,
        reverse=True,
    )
    unstarted_cards.sort(
        key=lambda c: to_js_epoch_ms(c.last_activity_at) if c.last_activity_at else 0,
        reverse=True,
    )
    return [*next_cards, *sort_on_hold_cards(on_hold_cards), *unstarted_cards]


def get_diary_next(
    db: Session,
    current_user: User,
    *,
    now_utc: Optional[datetime] = None,
) -> List[DiaryEpisodeCard]:
    trackings = [t for t in repository.list_user_series(db, current_user.id) if t.tmdb_series]
    if not trackings:
        return []
    progress_map = load_progress_batch(db, current_user.id, trackings, now_utc=now_utc)
    return build_diary_cards_for_trackings(db, current_user.id, trackings, progress_map)


def _query_history_rows(
    db: Session,
    user_id: int,
    *,
    start_utc: Optional[datetime] = None,
    end_utc: Optional[datetime] = None,
    limit: Optional[int] = None,
) -> List[DiaryHistoryItem]:
    stmt = (
        select(UserEpisodeLog, TMDBEpisode, TMDBSeries, UserSeriesTracking)
        .join(TMDBEpisode, TMDBEpisode.id == UserEpisodeLog.episode_id)
        .join(TMDBSeries, TMDBSeries.tmdb_id == TMDBEpisode.series_tmdb_id)
        .join(
            UserSeriesTracking,
            (UserSeriesTracking.series_tmdb_id == TMDBSeries.tmdb_id)
            & (UserSeriesTracking.user_id == UserEpisodeLog.user_id),
        )
        .where(
            UserEpisodeLog.user_id == user_id,
            UserEpisodeLog.watched_at.is_not(None),
        )
    )
    if start_utc is not None:
        stmt = stmt.where(UserEpisodeLog.watched_at >= start_utc)
    if end_utc is not None:
        stmt = stmt.where(UserEpisodeLog.watched_at < end_utc)

    stmt = stmt.order_by(UserEpisodeLog.watched_at.desc(), UserEpisodeLog.id.desc())
    if limit is not None:
        stmt = stmt.limit(limit)

    rows = db.execute(stmt).all()
    if not rows:
        return []

    ep_ids = list({ep.id for _log, ep, _s, _t in rows})
    wc_by_ep: Dict[int, int] = {
        ep_id: int(cnt or 0)
        for ep_id, cnt in db.execute(
            select(UserEpisodeLog.episode_id, func.count(UserEpisodeLog.id))
            .where(UserEpisodeLog.user_id == user_id, UserEpisodeLog.episode_id.in_(ep_ids))
            .group_by(UserEpisodeLog.episode_id)
        ).all()
    }

    out: List[DiaryHistoryItem] = []
    for log, ep, series, tracking in rows:
        w_utc = ensure_utc_datetime(log.watched_at)
        if w_utc is None:
            continue
        out.append(
            DiaryHistoryItem(
                log_id=log.id,
                watched_at=w_utc,
                rating=log.rating,
                has_notes=bool(log.notes and log.notes.strip()),
                series=build_diary_series_lite(tracking, series),
                episode=build_diary_episode_lite(ep, wc_by_ep.get(ep.id, 1)),
            )
        )
    return out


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
    return db.execute(stmt).scalar_one_or_none() is not None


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
        day_items = _query_history_rows(db, current_user.id, start_utc=start_utc, end_utc=end_utc)
        ranked_day = compute_display_ranks_for_items(day_items)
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

        return DiaryHistoryPage(items=[r.item for r in reversed(page_slice)], next_cursor=next_c)

    upper_utc: Optional[datetime] = None
    if decoded and decoded.get("mode") == "before_day":
        prev_day = date.fromisoformat(str(decoded["day"]))
        upper_utc, _ = rome_day_bounds_utc(prev_day)

    probe = _query_history_rows(db, current_user.id, end_utc=upper_utc, limit=eff_limit + 1)
    if not probe:
        return DiaryHistoryPage(items=[], next_cursor=None)

    touched_days_desc: List[date] = []
    seen_days: set[date] = set()
    for it in probe[:eff_limit]:
        d = it.watched_at.astimezone(ROME_TZ).date()
        if d not in seen_days:
            seen_days.add(d)
            touched_days_desc.append(d)

    collected_ranked: List[RankedHistoryRow] = []
    next_cursor_out: Optional[str] = None
    last_completed_day: Optional[date] = None

    for d in touched_days_desc:
        d_start, d_end = rome_day_bounds_utc(d)
        day_items = _query_history_rows(db, current_user.id, start_utc=d_start, end_utc=d_end)
        ranked_day_asc = sorted(compute_display_ranks_for_items(day_items), key=lambda r: r.rank)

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
            elif _has_logs_before(db, current_user.id, d_start):
                next_cursor_out = encode_diary_cursor({"mode": "before_day", "day": d.isoformat()})
            last_completed_day = None
            break

    if last_completed_day is not None and next_cursor_out is None:
        lc_start, _ = rome_day_bounds_utc(last_completed_day)
        if _has_logs_before(db, current_user.id, lc_start):
            next_cursor_out = encode_diary_cursor(
                {"mode": "before_day", "day": last_completed_day.isoformat()}
            )

    collected_ranked.sort(key=lambda r: r.rank)
    return DiaryHistoryPage(
        items=[r.item for r in collected_ranked],
        next_cursor=next_cursor_out,
    )


def get_series_watch_calendar(
    db: Session,
    current_user: User,
    start_date: date,
    end_date: date,
) -> List[WatchCalendarItemResponse]:
    start_utc, _ = rome_day_bounds_utc(start_date)
    _, end_utc = rome_day_bounds_utc(end_date)

    ep_stmt = (
        select(UserEpisodeLog, TMDBEpisode, TMDBSeries, UserSeriesTracking)
        .join(TMDBEpisode, TMDBEpisode.id == UserEpisodeLog.episode_id)
        .join(TMDBSeries, TMDBSeries.tmdb_id == TMDBEpisode.series_tmdb_id)
        .join(
            UserSeriesTracking,
            (UserSeriesTracking.series_tmdb_id == TMDBSeries.tmdb_id)
            & (UserSeriesTracking.user_id == UserEpisodeLog.user_id),
        )
        .where(
            UserEpisodeLog.user_id == current_user.id,
            UserEpisodeLog.watched_at.is_not(None),
            UserEpisodeLog.watched_at >= start_utc,
            UserEpisodeLog.watched_at < end_utc,
        )
        .order_by(UserEpisodeLog.watched_at.asc(), UserEpisodeLog.id.asc())
    )

    items: List[WatchCalendarItemResponse] = []
    seen_day_series: set[Tuple[str, int]] = set()

    for log, ep, series, tracking in db.execute(ep_stmt).all():
        w_utc = ensure_utc_datetime(log.watched_at)
        if w_utc is None:
            continue
        d_str = rome_day_str(w_utc)
        s_ref_id = tracking.id or series.tmdb_id
        seen_day_series.add((d_str, s_ref_id))
        items.append(
            WatchCalendarItemResponse(
                date_str=d_str,
                series_id=s_ref_id,
                series_tmdb_id=series.tmdb_id,
                series_title=series.title,
                poster_path=tracking.custom_poster_path or series.poster_path,
                episode_id=ep.id,
                season_number=ep.season_number,
                episode_number=ep.episode_number,
                episode_title=ep.title,
                watched_at=w_utc,
                rating=log.rating,
                notes=log.notes,
            )
        )

    s_stmt = (
        select(UserSeriesLog, TMDBSeries, UserSeriesTracking)
        .join(TMDBSeries, TMDBSeries.tmdb_id == UserSeriesLog.series_tmdb_id)
        .join(
            UserSeriesTracking,
            (UserSeriesTracking.series_tmdb_id == TMDBSeries.tmdb_id)
            & (UserSeriesTracking.user_id == UserSeriesLog.user_id),
        )
        .where(
            UserSeriesLog.user_id == current_user.id,
            UserSeriesLog.watched_at.is_not(None),
            UserSeriesLog.watched_at >= start_utc,
            UserSeriesLog.watched_at < end_utc,
        )
        .order_by(UserSeriesLog.watched_at.asc(), UserSeriesLog.id.asc())
    )

    for slog, series, tracking in db.execute(s_stmt).all():
        w_utc = ensure_utc_datetime(slog.watched_at)
        if w_utc is None:
            continue
        d_str = rome_day_str(w_utc)
        s_ref_id = tracking.id or series.tmdb_id
        if (d_str, s_ref_id) in seen_day_series:
            continue
        seen_day_series.add((d_str, s_ref_id))
        items.append(
            WatchCalendarItemResponse(
                date_str=d_str,
                series_id=s_ref_id,
                series_tmdb_id=series.tmdb_id,
                series_title=series.title,
                poster_path=tracking.custom_poster_path or series.poster_path,
                episode_id=0,
                season_number=0,
                episode_number=0,
                episode_title="Serie completata / vista",
                watched_at=w_utc,
                rating=slog.rating,
                notes=slog.notes,
            )
        )

    return items


def build_canonical_episode_mutation_response(
    db: Session,
    current_user: User,
    base_ep_resp: TVEpisodeResponse,
    *,
    created_or_updated_log: Optional[UserEpisodeLog] = None,
    removed_log_id: Optional[int] = None,
    now_utc: Optional[datetime] = None,
) -> TVEpisodeMutationResponse:
    series_tmdb_id = base_ep_resp.series_tmdb_id
    tracking = repository.get_user_series_tracking(db, series_tmdb_id, current_user.id)
    payload = base_ep_resp.model_dump()

    if tracking is None or tracking.tmdb_series is None:
        return TVEpisodeMutationResponse(**payload, removed_log_id=removed_log_id)

    prog_map = load_progress_batch(db, current_user.id, [tracking], now_utc=now_utc)
    summaries = load_series_summaries_for_trackings(
        db,
        current_user.id,
        [tracking],
        precomputed_progress=prog_map,
        now_utc=now_utc,
    )
    diary_cards = build_diary_cards_for_trackings(
        db, current_user.id, [tracking], prog_map
    )

    history_entry: Optional[DiaryHistoryItem] = None
    if created_or_updated_log is not None and created_or_updated_log.watched_at is not None:
        w_utc = ensure_utc_datetime(created_or_updated_log.watched_at)
        if w_utc is not None:
            history_entry = DiaryHistoryItem(
                log_id=created_or_updated_log.id,
                watched_at=w_utc,
                rating=created_or_updated_log.rating,
                has_notes=bool(
                    created_or_updated_log.notes and created_or_updated_log.notes.strip()
                ),
                series=build_diary_series_lite(tracking, tracking.tmdb_series),
                episode=DiaryEpisodeLite(
                    id=base_ep_resp.id,
                    series_tmdb_id=series_tmdb_id,
                    season_number=base_ep_resp.season_number,
                    episode_number=base_ep_resp.episode_number,
                    title=base_ep_resp.title,
                    air_date=base_ep_resp.air_date,
                    still_path=base_ep_resp.still_path,
                    watch_count=base_ep_resp.watch_count,
                    is_watched=base_ep_resp.is_watched,
                ),
            )

    return TVEpisodeMutationResponse(
        **payload,
        series_summary=summaries[0] if summaries else None,
        diary_entry=diary_cards[0] if diary_cards else None,
        history_entry=history_entry,
        removed_log_id=removed_log_id,
    )
