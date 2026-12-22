"""
O(1) SQLAlchemy Core batch loader for `GET /trackers/series/summary` (and
single-series summary recomputation for canonical episode mutation responses).
Never loads episode arrays, overviews, season_logs, ORM entities, or nested comments.
"""
from __future__ import annotations

from collections import defaultdict
from datetime import date, datetime
from typing import Any, Dict, List, NamedTuple, Optional, Sequence, Tuple

from sqlalchemy import select
from sqlalchemy.orm import Session

from backend.domains.trackers import review_tag_service
from backend.domains.trackers.models import (
    TMDBEpisode,
    TMDBSeries,
    UserSeriesLog,
    UserSeriesTracking,
)
from backend.domains.trackers.schemas import (
    SeriesSummaryCreditItem,
    SeriesSummaryLogItem,
    SeriesSummaryResponse,
    SeriesWatchProvider,
    TrackerReviewTagItem,
    TVEpisodeLiteResponse,
)
from backend.domains.trackers.series_progress import (
    SeriesMetaInput,
    SeriesProgressResult,
)
from backend.domains.trackers.series_progress_reader import (
    load_progress_for_metas_configured,
)
from backend.domains.users.models import User

_CONSTRUCT_CREDIT = SeriesSummaryCreditItem.model_construct
_CONSTRUCT_PROVIDER = SeriesWatchProvider.model_construct
_CONSTRUCT_TAG = TrackerReviewTagItem.model_construct
_CONSTRUCT_LOG = SeriesSummaryLogItem.model_construct
_CONSTRUCT_EP_LITE = TVEpisodeLiteResponse.model_construct
_CONSTRUCT_SUMMARY = SeriesSummaryResponse.model_construct


class _CoreSeriesSummaryRow(NamedTuple):
    trk_id: int
    tmdb_id: int
    title: str
    original_title: Optional[str]
    poster_path: Optional[str]
    backdrop_path: Optional[str]
    tmdb_status: Optional[str]
    genres: Optional[str]
    networks: Optional[str]
    creators: Optional[str]
    total_seasons: Optional[int]
    total_episodes: Optional[int]
    first_air_date: Optional[date]
    last_air_date: Optional[date]
    vote_average: Optional[float]
    watch_providers: Optional[list]
    providers_synced_at: Optional[datetime]
    credits_summary: Optional[list]
    last_sync_at: datetime
    trk_status: str
    is_rewatching: bool
    custom_poster: Optional[str]
    custom_backdrop: Optional[str]
    added_at: datetime
    updated_at: Optional[datetime]


def _compact_credits_summary(
    raw_credits: Optional[list],
) -> Optional[List[SeriesSummaryCreditItem]]:
    """
    Preserve `None` ("never synced") vs `[]` ("no data / TMDB 404"), while
    stripping heavy `role`, `department` and `profile_path` strings.
    """
    if raw_credits is None:
        return None
    compact: List[SeriesSummaryCreditItem] = []
    for item in raw_credits:
        if not isinstance(item, dict):
            continue
        cid = item.get("id")
        cname = item.get("name")
        if isinstance(cid, int) and isinstance(cname, str) and cname.strip():
            compact.append(_CONSTRUCT_CREDIT(id=cid, name=cname))
    return compact


def _compact_watch_providers(
    raw_providers: Optional[list],
) -> Optional[List[SeriesWatchProvider]]:
    if raw_providers is None:
        return None
    out: List[SeriesWatchProvider] = []
    for item in raw_providers:
        if isinstance(item, SeriesWatchProvider):
            out.append(item)
            continue
        if not isinstance(item, dict):
            continue
        pid = item.get("provider_id")
        pname = item.get("provider_name")
        if isinstance(pid, int) and isinstance(pname, str):
            logo = item.get("logo_path")
            out.append(
                _CONSTRUCT_PROVIDER(
                    provider_id=pid,
                    provider_name=pname,
                    logo_path=logo if isinstance(logo, str) else None,
                )
            )
    return out


def _assemble_summaries_from_core_rows(
    db: Session,
    user_id: int,
    core_rows: Sequence[_CoreSeriesSummaryRow],
    *,
    precomputed_progress: Optional[Dict[int, SeriesProgressResult]] = None,
    now_utc: Optional[datetime] = None,
    is_full_library: bool = True,
) -> List[SeriesSummaryResponse]:
    if not core_rows:
        if precomputed_progress is None and is_full_library:
            load_progress_for_metas_configured(
                db,
                user_id,
                [],
                endpoint_name="series_summary",
                now_utc=now_utc,
                include_platforms=True,
                is_full_library=True,
            )
        return []

    series_ids = [int(r.tmdb_id) for r in core_rows]
    if precomputed_progress is not None:
        progress_map = precomputed_progress
    else:
        metas = [
            SeriesMetaInput(
                tmdb_id=int(r.tmdb_id),
                tmdb_status=r.tmdb_status,
                first_air_date=r.first_air_date,
                tracking_status=str(r.trk_status),
                is_rewatching=bool(r.is_rewatching),
                added_at=r.added_at,
                updated_at=r.updated_at,
            )
            for r in core_rows
        ]
        progress_map, _ = load_progress_for_metas_configured(
            db,
            user_id,
            metas,
            endpoint_name="series_summary",
            now_utc=now_utc,
            include_platforms=True,
            is_full_library=is_full_library,
        )

    conn = db.connection()
    # Core query: series-level reviews (no ORM UserSeriesLog objects, no ORM Session chunks) + tags
    raw_logs_by_tmdb: Dict[int, List[Tuple[Any, ...]]] = defaultdict(list)
    series_log_ids: List[int] = []
    log_rows = conn.execute(
        select(
            UserSeriesLog.id,
            UserSeriesLog.user_id,
            UserSeriesLog.series_tmdb_id,
            UserSeriesLog.rating,
            UserSeriesLog.notes,
            UserSeriesLog.review_visibility,
            UserSeriesLog.watched_at,
            UserSeriesLog.updated_at,
        )
        .where(
            UserSeriesLog.user_id == user_id,
            UserSeriesLog.series_tmdb_id.in_(series_ids),
        )
        .order_by(UserSeriesLog.updated_at.desc())
    ).all()
    for lrow in log_rows:
        lid = int(lrow[0])
        raw_logs_by_tmdb[int(lrow[2])].append(lrow)
        series_log_ids.append(lid)

    raw_tags_map = (
        review_tag_service.get_tags_map_for_series_logs(db, series_log_ids)
        if series_log_ids
        else {}
    )
    series_tags_map: Dict[int, List[TrackerReviewTagItem]] = {
        lid: [_CONSTRUCT_TAG(**t) if isinstance(t, dict) else t for t in tag_list]
        for lid, tag_list in raw_tags_map.items()
    }

    # Core query: ONLY the `next_episode_id` scalar columns (at most 1 per series, no `overview`)
    next_ep_ids = [
        prog.next_episode_id
        for prog in progress_map.values()
        if prog.next_episode_id is not None
    ]
    next_ep_by_id: Dict[int, TVEpisodeLiteResponse] = {}
    if next_ep_ids:
        ep_rows = conn.execute(
            select(
                TMDBEpisode.id,
                TMDBEpisode.series_tmdb_id,
                TMDBEpisode.season_number,
                TMDBEpisode.episode_number,
                TMDBEpisode.title,
                TMDBEpisode.air_date,
                TMDBEpisode.still_path,
                TMDBEpisode.vote_average,
            ).where(TMDBEpisode.id.in_(next_ep_ids))
        ).all()
        for eid, stid, snum, enum, etitle, eair, estill, evote in ep_rows:
            next_ep_by_id[int(eid)] = _CONSTRUCT_EP_LITE(
                id=int(eid),
                series_tmdb_id=int(stid),
                season_number=int(snum),
                episode_number=int(enum),
                title=etitle,
                air_date=eair,
                still_path=estill,
                vote_average=evote,
                is_watched=False,
                watch_count=0,
            )

    responses: List[SeriesSummaryResponse] = []
    for r in core_rows:
        t_int = int(r.tmdb_id)
        prog = progress_map.get(t_int)

        logs_resp = [
            _CONSTRUCT_LOG(
                id=int(lr[0]),
                user_id=int(lr[1]),
                series_tmdb_id=int(lr[2]),
                rating=lr[3],
                notes=lr[4],
                review_visibility=str(lr[5]),
                watched_at=lr[6],
                updated_at=lr[7],
                tags=series_tags_map.get(int(lr[0]), []),
            )
            for lr in raw_logs_by_tmdb.get(t_int, ())
        ]

        next_ep_resp = (
            next_ep_by_id.get(prog.next_episode_id)
            if prog is not None and prog.next_episode_id is not None
            else None
        )

        responses.append(
            _CONSTRUCT_SUMMARY(
                id=int(r.trk_id),
                tmdb_id=t_int,
                title=str(r.title),
                original_title=r.original_title,
                poster_path=r.custom_poster or r.poster_path,
                backdrop_path=r.custom_backdrop or r.backdrop_path,
                tmdb_status=r.tmdb_status,
                genres=r.genres,
                networks=r.networks,
                creators=r.creators,
                total_seasons=r.total_seasons,
                total_episodes=r.total_episodes,
                first_air_date=r.first_air_date,
                last_air_date=r.last_air_date,
                vote_average=r.vote_average,
                watch_providers=_compact_watch_providers(r.watch_providers),
                providers_synced_at=r.providers_synced_at,
                credits_summary=_compact_credits_summary(r.credits_summary),
                last_sync_at=r.last_sync_at,
                status=prog.status if prog else str(r.trk_status),
                is_rewatching=bool(r.is_rewatching),
                custom_poster_path=r.custom_poster,
                custom_backdrop_path=r.custom_backdrop,
                added_at=r.added_at,
                updated_at=r.updated_at,
                logs=logs_resp,
                episodes_total=prog.episodes_total if prog else 0,
                episodes_aired=prog.episodes_aired if prog else 0,
                episodes_watched=prog.episodes_watched if prog else 0,
                watched_minutes=prog.watched_minutes if prog else 0,
                last_watched_at=prog.last_watched_at if prog else None,
                episode_platforms=prog.episode_platforms if prog else [],
                next_episode_to_watch=next_ep_resp,
            )
        )

    return responses


def load_series_summaries_for_trackings(
    db: Session,
    user_id: int,
    trackings: Sequence[UserSeriesTracking],
    *,
    precomputed_progress: Optional[Dict[int, SeriesProgressResult]] = None,
    now_utc: Optional[datetime] = None,
) -> List[SeriesSummaryResponse]:
    """Assemble `SeriesSummaryResponse` rows for pre-loaded ORM `trackings` (e.g. single-series mutation)."""
    core_rows = [
        _CoreSeriesSummaryRow(
            t.id,
            t.tmdb_series.tmdb_id,
            t.tmdb_series.title,
            t.tmdb_series.original_title,
            t.tmdb_series.poster_path,
            t.tmdb_series.backdrop_path,
            t.tmdb_series.tmdb_status,
            t.tmdb_series.genres,
            t.tmdb_series.networks,
            t.tmdb_series.creators,
            t.tmdb_series.total_seasons,
            t.tmdb_series.total_episodes,
            t.tmdb_series.first_air_date,
            t.tmdb_series.last_air_date,
            t.tmdb_series.vote_average,
            t.tmdb_series.watch_providers,
            t.tmdb_series.providers_synced_at,
            t.tmdb_series.credits_summary,
            t.tmdb_series.last_sync_at,
            t.status,
            bool(getattr(t, "is_rewatching", False)),
            t.custom_poster_path,
            t.custom_backdrop_path,
            t.added_at,
            t.updated_at,
        )
        for t in trackings
        if t.tmdb_series is not None
    ]
    return _assemble_summaries_from_core_rows(
        db,
        user_id,
        core_rows,
        precomputed_progress=precomputed_progress,
        now_utc=now_utc,
        is_full_library=False,
    )


def load_user_series_summary_batch(
    db: Session,
    current_user: User,
    *,
    now_utc: Optional[datetime] = None,
) -> List[SeriesSummaryResponse]:
    """
    Fast SQLAlchemy Core path: single JOIN fetching only summary columns
    (never hydrating ORM entities and never reading `TMDBSeries.overview`).
    """
    raw_rows = db.connection().execute(
        select(
            UserSeriesTracking.id,
            TMDBSeries.tmdb_id,
            TMDBSeries.title,
            TMDBSeries.original_title,
            TMDBSeries.poster_path,
            TMDBSeries.backdrop_path,
            TMDBSeries.tmdb_status,
            TMDBSeries.genres,
            TMDBSeries.networks,
            TMDBSeries.creators,
            TMDBSeries.total_seasons,
            TMDBSeries.total_episodes,
            TMDBSeries.first_air_date,
            TMDBSeries.last_air_date,
            TMDBSeries.vote_average,
            TMDBSeries.watch_providers,
            TMDBSeries.providers_synced_at,
            TMDBSeries.credits_summary,
            TMDBSeries.last_sync_at,
            UserSeriesTracking.status,
            UserSeriesTracking.is_rewatching,
            UserSeriesTracking.custom_poster_path,
            UserSeriesTracking.custom_backdrop_path,
            UserSeriesTracking.added_at,
            UserSeriesTracking.updated_at,
        )
        .join(TMDBSeries, TMDBSeries.tmdb_id == UserSeriesTracking.series_tmdb_id)
        .where(UserSeriesTracking.user_id == current_user.id)
    ).all()
    core_rows = [_CoreSeriesSummaryRow(*row) for row in raw_rows]
    return _assemble_summaries_from_core_rows(
        db, current_user.id, core_rows, now_utc=now_utc
    )
