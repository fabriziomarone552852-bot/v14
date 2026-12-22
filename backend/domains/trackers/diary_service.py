"""
Backend service for TV Series Mobile Diary (`/trackers/diary/next`) and
canonical single-series mutation envelopes. Re-exports `get_diary_history` from
`diary_history_service` and `get_series_watch_calendar` from `watch_calendar_service`.
"""
from __future__ import annotations

from datetime import datetime
from typing import Dict, List, Optional, Sequence

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from backend.domains.trackers import repository
from backend.domains.trackers.diary_cursor import (
    MAX_PAGE_ITEMS,
    build_diary_series_lite,
    compute_display_ranks_for_items,
    rome_day_bounds_utc,
    sort_on_hold_cards,
    to_js_epoch_ms,
)
from backend.domains.trackers.diary_history_service import (
    _query_day_ranked_log_ids,
    get_diary_history,
)
from backend.domains.trackers.models import (
    TMDBEpisode,
    TMDBSeries,
    UserEpisodeLog,
    UserSeriesTracking,
)
from backend.domains.trackers.schemas import (
    DiaryEpisodeCard,
    DiaryEpisodeLite,
    DiaryHistoryItem,
    DiarySeriesLite,
    TVEpisodeMutationResponse,
    TVEpisodeResponse,
)
from backend.domains.trackers.series_progress import (
    SeriesMetaInput,
    SeriesProgressResult,
    WatchStatsMap,
    ensure_utc_datetime,
    load_progress_batch,
)
from backend.domains.trackers.series_progress_reader import (
    load_progress_for_metas_configured,
)
from backend.domains.trackers.series_summary_loader import (
    load_series_summaries_for_trackings,
)
from backend.domains.trackers.watch_calendar_service import get_series_watch_calendar
from backend.domains.users.models import User

__all__ = [
    "MAX_PAGE_ITEMS",
    "_query_day_ranked_log_ids",
    "build_canonical_episode_mutation_response",
    "build_diary_cards_for_trackings",
    "compute_display_ranks_for_items",
    "get_diary_history",
    "get_diary_next",
    "get_series_watch_calendar",
    "rome_day_bounds_utc",
    "to_js_epoch_ms",
]

_CONSTRUCT_SERIES_LITE = DiarySeriesLite.model_construct
_CONSTRUCT_EP_LITE = DiaryEpisodeLite.model_construct
_CONSTRUCT_CARD = DiaryEpisodeCard.model_construct


def _assemble_diary_cards_from_lite_series(
    db: Session,
    user_id: int,
    series_lites: Sequence[DiarySeriesLite],
    progress_map: Dict[int, SeriesProgressResult],
    preloaded_watch_stats: Optional[WatchStatsMap] = None,
) -> List[DiaryEpisodeCard]:
    ep_ids = [
        prog.diary.episode_id
        for prog in progress_map.values()
        if prog.diary is not None
    ]
    if not ep_ids:
        return []

    conn = db.connection()
    ep_rows = conn.execute(
        select(
            TMDBEpisode.id,
            TMDBEpisode.series_tmdb_id,
            TMDBEpisode.season_number,
            TMDBEpisode.episode_number,
            TMDBEpisode.title,
            TMDBEpisode.air_date,
            TMDBEpisode.still_path,
        ).where(TMDBEpisode.id.in_(ep_ids))
    ).all()

    if preloaded_watch_stats is not None:
        wc_by_ep = {
            int(eid): preloaded_watch_stats[int(eid)][0]
            for eid in ep_ids
            if int(eid) in preloaded_watch_stats
        }
    else:
        wc_by_ep = {
            int(ep_id): int(cnt or 0)
            for ep_id, cnt in conn.execute(
                select(UserEpisodeLog.episode_id, func.count())
                .where(UserEpisodeLog.user_id == user_id, UserEpisodeLog.episode_id.in_(ep_ids))
                .group_by(UserEpisodeLog.episode_id)
            ).all()
        }

    ep_lite_by_id: Dict[int, DiaryEpisodeLite] = {}
    for eid, stid, snum, enum, etitle, eair, estill in ep_rows:
        e_int = int(eid)
        wc = wc_by_ep.get(e_int, 0)
        ep_lite_by_id[e_int] = _CONSTRUCT_EP_LITE(
            id=e_int,
            series_tmdb_id=int(stid),
            season_number=int(snum),
            episode_number=int(enum),
            title=etitle,
            air_date=eair,
            still_path=estill,
            watch_count=wc,
            is_watched=wc > 0,
        )

    next_cards: List[DiaryEpisodeCard] = []
    on_hold_cards: List[DiaryEpisodeCard] = []
    unstarted_cards: List[DiaryEpisodeCard] = []

    for s_lite in series_lites:
        prog = progress_map.get(s_lite.tmdb_id)
        if prog is None or prog.diary is None:
            continue
        ep_lite = ep_lite_by_id.get(prog.diary.episode_id)
        if ep_lite is None:
            continue
        card = _CONSTRUCT_CARD(
            section=prog.diary.section,
            series=s_lite,
            episode=ep_lite,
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


def build_diary_cards_for_trackings(
    db: Session,
    user_id: int,
    trackings: Sequence[UserSeriesTracking],
    progress_map: Dict[int, SeriesProgressResult],
) -> List[DiaryEpisodeCard]:
    series_lites = [
        build_diary_series_lite(t, t.tmdb_series)
        for t in trackings
        if t.tmdb_series is not None
    ]
    return _assemble_diary_cards_from_lite_series(
        db, user_id, series_lites, progress_map
    )


def get_diary_next(
    db: Session,
    current_user: User,
    *,
    now_utc: Optional[datetime] = None,
) -> List[DiaryEpisodeCard]:
    rows = db.connection().execute(
        select(
            UserSeriesTracking.id,
            TMDBSeries.tmdb_id,
            TMDBSeries.title,
            TMDBSeries.poster_path,
            UserSeriesTracking.custom_poster_path,
            TMDBSeries.backdrop_path,
            UserSeriesTracking.custom_backdrop_path,
            TMDBSeries.tmdb_status,
            TMDBSeries.first_air_date,
            UserSeriesTracking.status,
            UserSeriesTracking.is_rewatching,
            UserSeriesTracking.added_at,
            UserSeriesTracking.updated_at,
        )
        .join(TMDBSeries, TMDBSeries.tmdb_id == UserSeriesTracking.series_tmdb_id)
        .where(UserSeriesTracking.user_id == current_user.id)
    ).all()
    if not rows:
        load_progress_for_metas_configured(
            db,
            current_user.id,
            [],
            endpoint_name="diary_next",
            now_utc=now_utc,
            include_platforms=False,
            is_full_library=True,
        )
        return []

    metas: List[SeriesMetaInput] = []
    series_lites: List[DiarySeriesLite] = []
    for (
        trk_id,
        tmdb_id,
        title,
        poster,
        custom_poster,
        backdrop,
        custom_backdrop,
        tmdb_status,
        first_air,
        status_val,
        is_rew,
        added_at,
        updated_at,
    ) in rows:
        t_int = int(tmdb_id)
        rew_bool = bool(is_rew)
        metas.append(
            SeriesMetaInput(
                tmdb_id=t_int,
                tmdb_status=tmdb_status,
                first_air_date=first_air,
                tracking_status=str(status_val),
                is_rewatching=rew_bool,
                added_at=added_at,
                updated_at=updated_at,
            )
        )
        series_lites.append(
            _CONSTRUCT_SERIES_LITE(
                id=int(trk_id),
                tmdb_id=t_int,
                title=str(title),
                poster_path=custom_poster or poster,
                custom_poster_path=custom_poster,
                backdrop_path=custom_backdrop or backdrop,
                tmdb_status=tmdb_status,
                status=str(status_val),
                is_rewatching=rew_bool,
                added_at=added_at,
                updated_at=updated_at,
            )
        )

    progress_map, watch_stats = load_progress_for_metas_configured(
        db,
        current_user.id,
        metas,
        endpoint_name="diary_next",
        now_utc=now_utc,
        include_platforms=False,
        is_full_library=True,
    )
    return _assemble_diary_cards_from_lite_series(
        db,
        current_user.id,
        series_lites,
        progress_map,
        preloaded_watch_stats=watch_stats,
    )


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
