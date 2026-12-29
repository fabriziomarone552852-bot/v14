"""
API router for the Trackers domain (TV Series).
"""
from typing import List, Optional
from datetime import date

from fastapi import APIRouter, Depends, Query, status, BackgroundTasks, UploadFile, File
from fastapi.responses import Response, StreamingResponse
from sqlalchemy.orm import Session
from pydantic import BaseModel, TypeAdapter
from datetime import datetime, timezone

from backend.domains.trackers import bingers_sync, letterboxd_sync

from backend.core.deps import get_db, get_current_app_user
from backend.domains.trackers import repository
from backend.domains.trackers.service import sync_tmdb_series_lazy, _build_series_response_with_next
from backend.domains.trackers.models import UserSeriesTracking
from backend.domains.trackers import (
    service,
    season_service,
    diary_service,
    runtime_backfill_guard,
    series_summary_loader,
    tag_reviews_service,
)
from backend.domains.trackers.schemas import (
    TMDBPaginatedSearch,
    TVSeriesCreate,
    TVSeriesResponse,
    TVSeriesUpdate,
    TVEpisodeResponse,
    TVEpisodeMutationResponse,
    SeriesSummaryResponse,
    DiaryEpisodeCard,
    DiaryHistoryPage,
    WatchCalendarItemResponse,
    TVQuoteResponse,
    UpcomingEpisodeResponse,
    TVDashboardStats,
    TVFullStats,
    TVQuoteExtendedResponse
)
from backend.domains.trackers import people_service
from backend.domains.trackers.people_schemas import (
    TMDBPaginatedPersonSearch,
    PersonDetailResponse,
)
from backend.domains.users.models import User

router = APIRouter(prefix="/trackers", tags=["Trackers - Series"])

_SERIES_SUMMARY_LIST_ADAPTER = TypeAdapter(List[SeriesSummaryResponse])
_DIARY_CARD_LIST_ADAPTER = TypeAdapter(List[DiaryEpisodeCard])
_DIARY_HISTORY_PAGE_ADAPTER = TypeAdapter(DiaryHistoryPage)
_WATCH_CALENDAR_LIST_ADAPTER = TypeAdapter(List[WatchCalendarItemResponse])
_TV_FULL_STATS_ADAPTER = TypeAdapter(TVFullStats)


@router.get(
    "/tags/{tag_id}/reviews",
    response_model=tag_reviews_service.MediaTagGroupedReviewsResponse,
)
def get_tag_grouped_reviews(
    tag_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_app_user),
):
    """Restituisce on-demand le recensioni Film e Serie TV dell'utente associate a un singolo tag media."""
    return tag_reviews_service.get_grouped_reviews_for_tag(db, current_user, tag_id)


# --- Series ---


@router.get("/series/{tmdb_id}/extras")
async def get_series_extras(
    tmdb_id: int,
    current_user: User = Depends(get_current_app_user),
):
    return await service.get_tmdb_series_extras(tmdb_id, db=None, persist_missing_credits=True)

@router.get("/series/search", response_model=TMDBPaginatedSearch)
async def search_series(
    query: str = Query("", description="Termine di ricerca per la serie TV (opzionale se si filtra per persona)"),
    page: int = Query(1, ge=1, description="Numero di pagina per la paginazione"),
    with_genres: Optional[str] = None,
    without_genres: Optional[str] = None,
    with_networks: Optional[str] = None,
    with_watch_providers: Optional[str] = None,
    with_status: Optional[str] = None,
    first_air_date_year: Optional[str] = None,
    sort_by: Optional[str] = None,
    with_people: Optional[str] = None,
    people_mode: str = Query("AND", description="Modalita filtro persone: AND o OR"),
    current_user: User = Depends(get_current_app_user),
):
    providers = with_watch_providers or with_networks
    return await service.search_tmdb_series(
        query=query,
        page=page,
        with_genres=with_genres,
        without_genres=without_genres,
        with_watch_providers=providers,
        with_status=with_status,
        first_air_date_year=first_air_date_year,
        sort_by=sort_by,
        with_people=with_people,
        people_mode=people_mode,
        db=None,
    )


@router.get("/series/summary", response_model=List[SeriesSummaryResponse])
def get_my_series_summary(
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_app_user),
):
    items = series_summary_loader.load_user_series_summary_batch(db, current_user)
    return Response(
        content=_SERIES_SUMMARY_LIST_ADAPTER.dump_json(items),
        media_type="application/json",
    )


@router.get("/series/watch-calendar", response_model=List[WatchCalendarItemResponse])
def get_series_watch_calendar_endpoint(
    start_date: date = Query(...),
    end_date: date = Query(...),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_app_user),
):
    items = diary_service.get_series_watch_calendar(db, current_user, start_date, end_date)
    return Response(
        content=_WATCH_CALENDAR_LIST_ADAPTER.dump_json(items),
        media_type="application/json",
    )


@router.get("/diary/next", response_model=List[DiaryEpisodeCard])
def get_diary_next_endpoint(
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_app_user),
):
    items = diary_service.get_diary_next(db, current_user)
    return Response(
        content=_DIARY_CARD_LIST_ADAPTER.dump_json(items),
        media_type="application/json",
    )


@router.get("/diary/history", response_model=DiaryHistoryPage)
def get_diary_history_endpoint(
    cursor: Optional[str] = Query(default=None),
    limit: int = Query(default=30, ge=1, le=120),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_app_user),
):
    page = diary_service.get_diary_history(db, current_user, cursor=cursor, limit=limit)
    return Response(
        content=_DIARY_HISTORY_PAGE_ADAPTER.dump_json(page),
        media_type="application/json",
    )


@router.get("/series", response_model=List[TVSeriesResponse])
def get_my_series(
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_app_user),
):
    return service.list_user_series(db, current_user)

@router.get("/debug-logs")
def debug_logs(db: Session = Depends(get_db), current_user: User = Depends(get_current_app_user)):
    trackings = service.list_user_series(db, current_user)
    out = []
    for t in trackings:
        for log in getattr(t, "logs", []):
            out.append(log.model_dump())
    return out

@router.post("/series", response_model=TVSeriesResponse, status_code=status.HTTP_201_CREATED)
async def add_series(
    payload: TVSeriesCreate,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_app_user),
):
    return await service.add_series(db, current_user, payload)


@router.get("/series/upcoming", response_model=List[UpcomingEpisodeResponse])
def get_upcoming(
    start_date: Optional[date] = None,
    end_date: Optional[date] = None,
    before_date: Optional[date] = None,
    after_date: Optional[date] = None,
    limit: Optional[int] = None,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_app_user),
):
    return service.get_upcoming_episodes(
        db,
        current_user,
        start_date=start_date,
        end_date=end_date,
        before_date=before_date,
        after_date=after_date,
        limit=limit
    )


@router.get("/series/stats", response_model=TVDashboardStats)
def get_stats(
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_app_user),
):
    return service.get_dashboard_stats(db, current_user)


@router.get("/series/full-stats", response_model=TVFullStats)
def get_full_stats(
    background_tasks: BackgroundTasks,
    start_date: Optional[date] = None,
    end_date: Optional[date] = None,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_app_user),
):
    stats = service.get_full_stats(
        db,
        current_user,
        start_date=start_date,
        end_date=end_date,
    )
    if (
        start_date is None
        and end_date is None
        and runtime_backfill_guard.try_claim_user_backfill_check(current_user.id)
    ):
        background_tasks.add_task(
            runtime_backfill_guard.run_user_runtime_backfill_if_needed,
            current_user.id,
        )
    return Response(
        content=_TV_FULL_STATS_ADAPTER.dump_json(stats),
        media_type="application/json",
    )


@router.post("/series/sync-providers")
async def sync_series_providers(
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_app_user),
):
    return await service.sync_missing_user_series_providers(db, current_user)


@router.post("/series/sync-credits")
async def sync_series_credits(
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_app_user),
):
    return await people_service.sync_missing_user_series_credits(db, current_user)

@router.get("/series/{tmdb_id}", response_model=TVSeriesResponse)
async def get_series_detail(
    tmdb_id: int,
    background_tasks: BackgroundTasks,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_app_user),
):
    series = repository.get_tmdb_series(db, tmdb_id)
    if series:
        from datetime import datetime, timezone, timedelta
        if not series.last_sync_at or datetime.utcnow().replace(tzinfo=None) - series.last_sync_at.replace(tzinfo=None) > timedelta(hours=24):
            background_tasks.add_task(service.background_full_sync_series, tmdb_id)
    return await service.get_series_detail(db, current_user, tmdb_id)


@router.patch("/series/{tmdb_id}", response_model=TVSeriesResponse)
def update_series(
    tmdb_id: int,
    payload: TVSeriesUpdate,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_app_user),
):
    return service.update_series(db, current_user, tmdb_id, payload)


@router.delete("/series/{tmdb_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_series(
    tmdb_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_app_user),
):
    service.delete_series(db, current_user, tmdb_id)


@router.post("/series/{tmdb_id}/watch-next", response_model=TVSeriesResponse)
def watch_next_episode(
    tmdb_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_app_user),
):
    """
    Pulsante rapido '+1': segna come visto il prossimo episodio disponibile.
    """
    return service.watch_next_episode(db, current_user, tmdb_id)



from backend.domains.trackers.schemas import UserSeriesLogCreate, UserSeriesLogUpdate, UserSeasonLogCreate, UserSeasonLogUpdate

@router.post("/series/{tmdb_id}/logs", response_model=TVSeriesResponse)
def add_series_log(
    tmdb_id: int,
    payload: UserSeriesLogCreate,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_app_user),
):
    return service.add_series_log(db, current_user, tmdb_id, payload)

@router.patch("/series/logs/{log_id}", response_model=TVSeriesResponse)
def update_series_log(
    log_id: int,
    payload: UserSeriesLogUpdate,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_app_user),
):
    return service.update_series_log(db, current_user, log_id, payload)

@router.delete("/series/logs/{log_id}", response_model=TVSeriesResponse)
def delete_series_log(
    log_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_app_user),
):
    return service.delete_series_log(db, current_user, log_id)


# --- Season Logs (Diary Pattern) ---

@router.post("/series/{tmdb_id}/seasons/{season_number}/logs", response_model=TVSeriesResponse, status_code=status.HTTP_201_CREATED)
async def add_season_log(
    tmdb_id: int,
    season_number: int,
    payload: UserSeasonLogCreate,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_app_user),
):
    return await season_service.add_season_log(db, current_user, tmdb_id, season_number, payload)


@router.patch("/series/season-logs/{log_id}", response_model=TVSeriesResponse)
def update_season_log(
    log_id: int,
    payload: UserSeasonLogUpdate,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_app_user),
):
    return season_service.update_season_log(db, current_user, log_id, payload)


@router.delete("/series/season-logs/{log_id}", response_model=TVSeriesResponse)
def delete_season_log(
    log_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_app_user),
):
    return season_service.delete_season_log(db, current_user, log_id)


# --- Episodes ---

class EpisodeNotesUpdate(BaseModel):
    rating: int | None = None
    notes: str | None = None
    review_visibility: str | None = None
    watched_at: str | None = None

@router.post("/episodes/{episode_id}/watched", response_model=TVEpisodeMutationResponse)
def mark_episode_watched(
    episode_id: int,
    is_historic: bool = False,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_app_user),
):
    return service.toggle_episode_watched(db, current_user, episode_id, watched=True, is_historic=is_historic)


@router.delete("/episodes/{episode_id}/watched", response_model=TVEpisodeMutationResponse)
def mark_episode_unwatched(
    episode_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_app_user),
):
    return service.toggle_episode_watched(db, current_user, episode_id, watched=False)


@router.patch("/episodes/{episode_id}", response_model=TVEpisodeMutationResponse)
def update_episode_notes(
    episode_id: int,
    payload: EpisodeNotesUpdate,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_app_user),
):
    return service.update_episode_notes(db, current_user, episode_id, payload.notes, payload.review_visibility, payload.rating, payload.watched_at)



# --- Episode Logs (Diary Pattern) ---

from datetime import date
class EpisodeLogCreate(BaseModel):
    rating: int | None = None
    notes: str | None = None
    review_visibility: str | None = "friends_only"
    watched_at: date | datetime | None = None
    viewing_platform_name: str | None = None

@router.post("/episodes/{episode_id}/logs", response_model=TVEpisodeMutationResponse, status_code=status.HTTP_201_CREATED)
def add_episode_log(
    episode_id: int,
    payload: EpisodeLogCreate,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_app_user),
):
    return service.add_episode_log(db, current_user, episode_id, payload.notes, payload.review_visibility, payload.rating, payload.watched_at, payload.viewing_platform_name)

@router.patch("/episodes/logs/{log_id}", response_model=TVEpisodeMutationResponse)
def update_episode_log(
    log_id: int,
    payload: EpisodeLogCreate,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_app_user),
):
    update_watched_at = "watched_at" in payload.model_fields_set
    return service.update_episode_log(
        db,
        current_user,
        log_id,
        payload.notes,
        payload.review_visibility,
        payload.rating,
        payload.watched_at,
        payload.viewing_platform_name,
        update_watched_at=update_watched_at,
    )

@router.delete("/episodes/logs/{log_id}", response_model=TVEpisodeMutationResponse)
def delete_episode_log(
    log_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_app_user),
):
    return service.delete_episode_log(db, current_user, log_id)

# --- Quotes ---

class QuoteCreate(BaseModel):
    episode_id: int
    quote_text: str

@router.post("/quotes", response_model=TVQuoteResponse, status_code=status.HTTP_201_CREATED)
def add_quote(
    payload: QuoteCreate,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_app_user),
):
    return service.add_quote(db, current_user, payload.episode_id, payload.quote_text)


@router.get("/quotes", response_model=List[TVQuoteExtendedResponse])
def get_user_quotes(
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_app_user),
):
    return service.get_user_quotes(db, current_user)


class QuoteUpdate(BaseModel):
    quote_text: str

@router.patch("/quotes/{quote_id}", response_model=TVQuoteResponse)
def update_quote(
    quote_id: int,
    payload: QuoteUpdate,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_app_user),
):
    return service.update_quote(db, current_user, quote_id, payload.quote_text)

@router.delete("/quotes/{quote_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_quote(
    quote_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_app_user),
):
    service.delete_quote(db, current_user, quote_id)

# --- Media Lists ---
from backend.domains.trackers import media_lists_service
from backend.domains.trackers.schemas import (
    MediaListCopyRequest,
    MediaListCreate,
    MediaListExportResponse,
    MediaListItemCreate,
    MediaListItemResponse,
    MediaListItemUpdate,
    MediaListReorderRequest,
    MediaListResponse,
    MediaListUpdate,
)

@router.get("/lists", response_model=List[MediaListResponse])
def get_media_lists(
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_app_user),
):
    return service.get_user_media_lists(db, current_user)

@router.post("/lists", response_model=MediaListResponse, status_code=status.HTTP_201_CREATED)
def create_media_list(
    payload: MediaListCreate,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_app_user),
):
    return service.create_media_list(db, current_user, payload)

@router.get("/lists/{list_id}", response_model=MediaListResponse)
def get_media_list(
    list_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_app_user),
):
    return service.get_media_list(db, current_user, list_id)

@router.patch("/lists/{list_id}", response_model=MediaListResponse)
def update_media_list(
    list_id: int,
    payload: MediaListUpdate,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_app_user),
):
    return service.update_media_list(db, current_user, list_id, payload)

@router.delete("/lists/{list_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_media_list(
    list_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_app_user),
):
    service.delete_media_list(db, current_user, list_id)

@router.post("/lists/{list_id}/items", response_model=MediaListItemResponse, status_code=status.HTTP_201_CREATED)
async def add_item_to_list(
    list_id: int,
    payload: MediaListItemCreate,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_app_user),
):
    return await service.add_item_to_media_list(db, current_user, list_id, payload)

@router.patch("/lists/{list_id}/items/{item_id}", response_model=MediaListItemResponse)
def update_media_list_item(
    list_id: int,
    item_id: int,
    payload: MediaListItemUpdate,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_app_user),
):
    return media_lists_service.update_media_list_item_order_sync(
        db, current_user=current_user, list_id=list_id, item_id=item_id, payload=payload
    )

@router.post("/lists/{list_id}/reorder", response_model=MediaListResponse)
def reorder_media_list(
    list_id: int,
    payload: MediaListReorderRequest,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_app_user),
):
    return media_lists_service.reorder_media_list_items_sync(
        db, current_user=current_user, list_id=list_id, payload=payload
    )

@router.post("/lists/{list_id}/copy", response_model=MediaListResponse, status_code=status.HTTP_201_CREATED)
def copy_media_list(
    list_id: int,
    payload: Optional[MediaListCopyRequest] = None,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_app_user),
):
    return media_lists_service.copy_media_list_sync(
        db, current_user=current_user, list_id=list_id, payload=payload
    )

@router.get("/lists/{list_id}/export", response_model=MediaListExportResponse)
def export_media_list(
    list_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_app_user),
):
    return media_lists_service.export_media_list_sync(
        db, current_user=current_user, list_id=list_id
    )

@router.delete("/lists/{list_id}/items/{item_id}", status_code=status.HTTP_204_NO_CONTENT)
def remove_item_from_list(
    list_id: int,
    item_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_app_user),
):
    service.remove_item_from_media_list(db, current_user, list_id, item_id)

from backend.domains.trackers.schemas import FriendSeriesLogResponse, FriendEpisodeLogResponse, FriendSeasonLogResponse

@router.get("/series/{tmdb_id}/friends-reviews", response_model=List[FriendSeriesLogResponse])
def get_friends_series_reviews(
    tmdb_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_app_user),
):
    return service.get_friends_series_logs(db, current_user, tmdb_id)

@router.get("/episodes/{episode_id}/friends-reviews", response_model=List[FriendEpisodeLogResponse])
def get_friends_episode_reviews(
    episode_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_app_user),
):
    return service.get_friends_episode_logs(db, current_user, episode_id)


@router.get("/series/{tmdb_id}/seasons/{season_number}/friends-reviews", response_model=List[FriendSeasonLogResponse])
def get_friends_season_reviews(
    tmdb_id: int,
    season_number: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_app_user),
):
    return season_service.get_friends_season_logs(db, current_user.id, tmdb_id, season_number)

@router.get("/series/{tmdb_id}/providers")
async def get_series_providers(
    tmdb_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_app_user),
):
    return await service.fetch_tmdb_series_providers(tmdb_id, db=db)


@router.get("/series/{tmdb_id}/preview", response_model=TVSeriesResponse)
async def get_series_preview(
    tmdb_id: int,
    background_tasks: BackgroundTasks,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_app_user),
):
    series = repository.get_tmdb_series(db, tmdb_id)
    episodes_data = repository.get_series_episodes_with_user_tracking(db, tmdb_id, current_user.id)
    from datetime import datetime, timezone, timedelta
    if not series:
        series, seasons = await service.sync_tmdb_series_metadata_only(db, tmdb_id)
        if seasons:
            background_tasks.add_task(service.background_sync_tmdb_episodes, tmdb_id, seasons)
        episodes_data = []
    else:
        if not series.last_sync_at or datetime.utcnow().replace(tzinfo=None) - series.last_sync_at.replace(tzinfo=None) > timedelta(hours=24):
            background_tasks.add_task(service.background_full_sync_series, tmdb_id)
        elif len(episodes_data) == 0:
            series, seasons = await service.sync_tmdb_series_metadata_only(db, tmdb_id)
            if seasons:
                background_tasks.add_task(service.background_sync_tmdb_episodes, tmdb_id, seasons)
            episodes_data = []
    
    from datetime import datetime
    dummy_tracking = UserSeriesTracking(
        user_id=current_user.id,
        series_tmdb_id=tmdb_id,
        status="to_watch",
        added_at=datetime.utcnow(),
        updated_at=datetime.utcnow()
    )
    dummy_tracking.id = 0
    dummy_tracking.review_visibility = "private"
    dummy_tracking.tmdb_series = series

    return _build_series_response_with_next(db, current_user, dummy_tracking, episodes_data)

@router.post("/series/{tmdb_id}/watched-all")
def mark_all_episodes_watched_endpoint(
    tmdb_id: int,
    is_historic: bool = False,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_app_user),
):
    return service.mark_all_episodes_watched(db, current_user, tmdb_id, is_historic=is_historic)



@router.get("/tmdb/genres")
async def get_tmdb_genres(
    current_user: User = Depends(get_current_app_user),
):
    return await service.get_tmdb_genres(db=None)

@router.get("/tmdb/providers")
async def get_tmdb_providers(
    current_user: User = Depends(get_current_app_user),
):
    return await service.get_tmdb_providers(db=None)

@router.get("/tmdb/discover", response_model=TMDBPaginatedSearch)
async def discover_tmdb_series(
    with_genres: Optional[str] = None,
    without_genres: Optional[str] = None,
    with_networks: Optional[str] = None,
    with_watch_providers: Optional[str] = None,
    with_status: Optional[str] = None,
    first_air_date_year: Optional[str] = None,
    sort_by: Optional[str] = None,
    with_people: Optional[str] = None,
    people_mode: str = Query("AND", description="Modalita filtro persone: AND o OR"),
    page: int = Query(1, ge=1),
    current_user: User = Depends(get_current_app_user),
):
    providers = with_watch_providers or with_networks
    return await service.discover_tmdb_series(
        with_genres=with_genres,
        without_genres=without_genres,
        with_networks=providers,
        with_status=with_status,
        first_air_date_year=first_air_date_year,
        sort_by=sort_by,
        page=page,
        with_people=with_people,
        people_mode=people_mode,
        db=None,
    )


# --- People (Attori, Registi, Creatori) ---

@router.get("/people/search", response_model=TMDBPaginatedPersonSearch)
async def search_people(
    query: str = Query("", description="Nome attore, regista o creatore"),
    page: int = Query(1, ge=1, description="Numero di pagina"),
    current_user: User = Depends(get_current_app_user),
):
    return await people_service.search_tmdb_people(query=query, page=page)


@router.get("/people/{person_id}", response_model=PersonDetailResponse)
async def get_person_detail(
    person_id: int,
    current_user: User = Depends(get_current_app_user),
):
    return await people_service.get_person_detail(person_id)

# --- TV Platforms ---

from backend.domains.trackers.schemas import UserTVPlatformResponse

@router.get("/platforms", response_model=List[UserTVPlatformResponse])
def get_user_platforms(
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_app_user),
):
    from backend.domains.trackers.models import UserTVPlatform
    import sqlalchemy
    platforms = db.execute(sqlalchemy.select(UserTVPlatform).where(UserTVPlatform.user_id == current_user.id).order_by(UserTVPlatform.name.asc())).scalars().all()
    return platforms

@router.post("/platforms", response_model=UserTVPlatformResponse, status_code=status.HTTP_201_CREATED)
def create_user_platform(
    payload: dict,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_app_user),
):
    from backend.domains.trackers.service import _get_or_create_tv_platform
    from backend.domains.trackers.models import UserTVPlatform
    import sqlalchemy
    from fastapi import HTTPException
    
    name = (payload.get("name") or "").strip()
    if not name:
        raise HTTPException(status_code=400, detail="Il nome della piattaforma non può essere vuoto")
        
    platform_id = _get_or_create_tv_platform(db, current_user.id, name)
    platform = db.execute(
        sqlalchemy.select(UserTVPlatform).where(
            UserTVPlatform.id == platform_id,
            UserTVPlatform.user_id == current_user.id
        )
    ).scalar_one()
    return platform

@router.patch("/platforms/{platform_id}", response_model=UserTVPlatformResponse)
def rename_platform(
    platform_id: int,
    payload: dict,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_app_user),
):
    from backend.domains.trackers.models import UserTVPlatform
    import sqlalchemy
    from fastapi import HTTPException
    
    platform = db.execute(sqlalchemy.select(UserTVPlatform).where(UserTVPlatform.id == platform_id, UserTVPlatform.user_id == current_user.id)).scalar_one_or_none()
    if not platform:
        raise HTTPException(status_code=404, detail="Piattaforma non trovata")
        
    new_name = payload.get("name")
    if new_name and new_name.strip():
        platform.name = new_name.strip()
        db.commit()
        db.refresh(platform)
        
    return platform

@router.delete("/platforms/{platform_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_platform(
    platform_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_app_user),
):
    from backend.domains.trackers.models import UserTVPlatform, UserSeriesLog
    import sqlalchemy
    from fastapi import HTTPException
    
    platform = db.execute(sqlalchemy.select(UserTVPlatform).where(UserTVPlatform.id == platform_id, UserTVPlatform.user_id == current_user.id)).scalar_one_or_none()
    if not platform:
        raise HTTPException(status_code=404, detail="Piattaforma non trovata")
        
    db.delete(platform)
    db.commit()







# --- Series Match Sessions ---
from backend.domains.trackers.schemas import (
    SeriesMatchSessionCreate,
    SeriesMatchJoin,
    SeriesMatchSessionResponse,
    SeriesMatchResult
)


@router.post("/series/match/create", response_model=SeriesMatchSessionResponse)
def create_match_session(
    data: SeriesMatchSessionCreate,
    current_user: User = Depends(get_current_app_user),
    db: Session = Depends(get_db)
):
    """Crea una nuova sessione di incrocio liste e invita gli amici."""
    return service.create_series_match_session(db, current_user.id, data)

@router.post("/series/match/{session_id}/join", response_model=SeriesMatchSessionResponse)
def join_match_session(
    session_id: int,
    data: SeriesMatchJoin,
    current_user: User = Depends(get_current_app_user),
    db: Session = Depends(get_db)
):
    """Risponde a un invito all'incrocio liste."""
    return service.join_series_match_session(db, current_user.id, session_id, data)

@router.post("/series/match/{session_id}/decline", status_code=status.HTTP_204_NO_CONTENT)
def decline_match_session(
    session_id: int,
    current_user: User = Depends(get_current_app_user),
    db: Session = Depends(get_db)
):
    """Rifiuta un invito all'incrocio liste."""
    service.decline_series_match_session(db, current_user.id, session_id)

@router.get("/series/match", response_model=List[SeriesMatchSessionResponse])
def list_match_sessions(
    current_user: User = Depends(get_current_app_user),
    db: Session = Depends(get_db)
):
    """Mostra le sessioni di incrocio attive per l'utente."""
    return service.get_user_match_sessions(db, current_user.id)

@router.get("/series/match/{session_id}", response_model=SeriesMatchSessionResponse)
def get_match_session(
    session_id: int,
    current_user: User = Depends(get_current_app_user),
    db: Session = Depends(get_db)
):
    """Mostra i dettagli di una specifica sessione (chi ha accettato, ecc)."""
    return service.get_series_match_session(db, current_user.id, session_id)

@router.get("/series/match/{session_id}/results", response_model=List[SeriesMatchResult])
def get_match_results(
    session_id: int,
    current_user: User = Depends(get_current_app_user),
    db: Session = Depends(get_db)
):
    """Calcola i risultati dell'incrocio liste (disponibile solo se completato)."""
    return service.calculate_match_results(db, current_user.id, session_id)


# --- Bingers Sync (Import / Export) ---

@router.post("/sync/bingers/import")
async def import_bingers_data(
    background_tasks: BackgroundTasks,
    files: List[UploadFile] = File(...),
    current_user: User = Depends(get_current_app_user),
    db: Session = Depends(get_db),
):
    """Importa archivio ZIP o file CSV da Bingers per sincronizzare serie, episodi visti, voti e liste."""
    return await bingers_sync.process_bingers_import(
        db, current_user, files, background_tasks=background_tasks
    )


@router.get("/sync/bingers/export")
def export_bingers_data(
    current_user: User = Depends(get_current_app_user),
    db: Session = Depends(get_db),
):
    """Esporta i dati di tracking dell'utente in formato compatibile Bingers (ZIP contenente i 4 file CSV)."""
    zip_buffer = bingers_sync.generate_bingers_export_archive(db, current_user)
    timestamp = datetime.now(timezone.utc).strftime("%Y%m%d_%H%M%S")
    filename = f"vita_trackers_export_{timestamp}.zip"

    return StreamingResponse(
        zip_buffer,
        media_type="application/zip",
        headers={"Content-Disposition": f'attachment; filename="{filename}"'}
    )



# --- Letterboxd Sync (Import / Export Film) ---

@router.post("/sync/letterboxd/import")
async def import_letterboxd_data(
    files: List[UploadFile] = File(...),
    current_user: User = Depends(get_current_app_user),
):
    """Importa archivio ZIP o file CSV esportati da Letterboxd (watched, watchlist, diary, ratings, reviews, likes, lists)."""
    return await letterboxd_sync.process_letterboxd_import(None, current_user, files)


@router.get("/sync/letterboxd/export")
def export_letterboxd_data(
    current_user: User = Depends(get_current_app_user),
    db: Session = Depends(get_db),
):
    """Esporta il catalogo Film dell'utente in formato ZIP compatibile con l'importer ufficiale di Letterboxd."""
    zip_buffer = letterboxd_sync.generate_letterboxd_export_archive(db, current_user)
    timestamp = datetime.now(timezone.utc).strftime("%Y%m%d_%H%M%S")
    filename = f"vita_letterboxd_export_{timestamp}.zip"

    return StreamingResponse(
        zip_buffer,
        media_type="application/zip",
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )
