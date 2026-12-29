"""
Schemas for Trackers domain (TV Series).
"""

from datetime import date, datetime
from typing import List, Optional, Dict, Union, Literal
from pydantic import Field, field_validator, BaseModel

from backend.core.schemas import ORMBaseModel, StrictBaseModel
from backend.domains.trackers.people_schemas import (
    MediaCreditMember,
    ResolvedPersonRef,
)


class TrackerReviewTagItem(ORMBaseModel):
    """Tag media associato a una recensione di Serie TV o Film."""
    id: int
    category_name: str
    colore: Optional[str] = None


class TVSeriesCreate(StrictBaseModel):
    """Payload to add a new TV Series to the user's tracker."""
    tmdb_id: int
    status: str = Field(default="to_watch")
    review_visibility: str = Field(default="friends_only")

    @field_validator("status")
    @classmethod
    def validate_status(cls, value: str) -> str:
        valid_statuses = {"to_watch", "watching", "waiting", "watched", "dropped"}
        if value not in valid_statuses:
            raise ValueError(f"Stato non valido. Valori ammessi: {valid_statuses}")
        return value

    @field_validator("review_visibility")
    @classmethod
    def validate_visibility(cls, value: str) -> str:
        valid = {"private", "friends_only", "group", "public"}
        if value not in valid:
            raise ValueError(f"Visibilità non valida. Valori ammessi: {valid}")
        return value


class TVSeriesUpdate(StrictBaseModel):
    """Payload to update an existing tracked TV Series."""
    status: Optional[str] = None
    is_rewatching: Optional[bool] = None
    rating: Optional[float] = Field(None, ge=1, le=5)
    notes: Optional[str] = None
    custom_poster_path: Optional[str] = None
    custom_backdrop_path: Optional[str] = None
    review_visibility: Optional[str] = None

    @field_validator("status")
    @classmethod
    def validate_status(cls, value: Optional[str]) -> Optional[str]:
        if value is None:
            return value
        valid_statuses = {"to_watch", "watching", "waiting", "watched", "dropped"}
        if value not in valid_statuses:
            raise ValueError(f"Stato non valido. Valori ammessi: {valid_statuses}")
        return value

    @field_validator("review_visibility")
    @classmethod
    def validate_visibility(cls, value: Optional[str]) -> Optional[str]:
        if value is None:
            return value
        valid = {"private", "friends_only", "group", "public"}
        if value not in valid:
            raise ValueError(f"Visibilità non valida. Valori ammessi: {valid}")
        return value


class TVQuoteResponse(ORMBaseModel):
    """Response model for a TV Quote."""
    id: int
    episode_id: int
    quote_text: str
    created_at: datetime


class EpisodeLogResponse(ORMBaseModel):
    """A single view (rewatch) of an episode."""
    id: int
    rating: Optional[float] = None
    notes: Optional[str] = None
    review_visibility: str
    viewing_platform_name: Optional[str] = None  # Mappato dalla relazione viewing_platform
    watched_at: Optional[datetime] = None
    comments: List[dict] = Field(default_factory=list)


class TVEpisodeResponse(ORMBaseModel):
    """Response model for a TV Episode, combining global data and user tracking logs."""
    id: int
    series_tmdb_id: int
    season_number: int
    episode_number: int
    title: Optional[str] = None
    overview: Optional[str] = None
    air_date: Optional[date] = None
    still_path: Optional[str] = None
    vote_average: Optional[float] = None
    
    # User specific fields
    is_watched: bool
    watch_count: int
    logs: List[EpisodeLogResponse] = Field(default_factory=list)
    quotes: List[TVQuoteResponse] = Field(default_factory=list)




class UserTVPlatformResponse(ORMBaseModel):
    id: int
    user_id: int
    name: str

class UserSeriesLogCreate(BaseModel):
    rating: Optional[float] = None
    notes: Optional[str] = None
    review_visibility: Optional[str] = "friends_only"
    watched_at: Optional[datetime] = None
    tag_ids: Optional[List[int]] = None

class UserSeriesLogUpdate(BaseModel):
    rating: Optional[float] = None
    notes: Optional[str] = None
    review_visibility: Optional[str] = None
    watched_at: Optional[datetime] = None
    tag_ids: Optional[List[int]] = None

class UserSeriesLogResponse(ORMBaseModel):
    id: int
    user_id: int
    series_tmdb_id: int
    rating: Optional[float] = None
    notes: Optional[str] = None
    review_visibility: str
    watched_at: Optional[datetime] = None
    updated_at: Optional[datetime] = None
    comments: List[dict] = Field(default_factory=list)
    tags: List[TrackerReviewTagItem] = Field(default_factory=list)

class UserSeasonLogCreate(BaseModel):
    rating: Optional[float] = Field(None, ge=1, le=10)
    notes: Optional[str] = None
    review_visibility: Optional[str] = "friends_only"
    watched_at: Optional[Union[datetime, date]] = None

    @field_validator("review_visibility")
    @classmethod
    def validate_visibility(cls, value: Optional[str]) -> Optional[str]:
        if value is None:
            return value
        valid = {"private", "friends_only", "group", "public"}
        if value not in valid:
            raise ValueError(f"Visibilità non valida. Valori ammessi: {valid}")
        return value


class UserSeasonLogUpdate(BaseModel):
    rating: Optional[float] = Field(None, ge=1, le=10)
    notes: Optional[str] = None
    review_visibility: Optional[str] = None
    watched_at: Optional[Union[datetime, date]] = None

    @field_validator("review_visibility")
    @classmethod
    def validate_visibility(cls, value: Optional[str]) -> Optional[str]:
        if value is None:
            return value
        valid = {"private", "friends_only", "group", "public"}
        if value not in valid:
            raise ValueError(f"Visibilità non valida. Valori ammessi: {valid}")
        return value


class UserSeasonLogResponse(ORMBaseModel):
    id: int
    user_id: int
    series_tmdb_id: int
    season_number: int
    rating: Optional[float] = None
    notes: Optional[str] = None
    review_visibility: str
    watched_at: Optional[datetime] = None
    created_at: datetime
    updated_at: datetime
    comments: List[dict] = Field(default_factory=list)


class SeriesWatchProvider(BaseModel):
    provider_id: int
    provider_name: str
    logo_path: Optional[str] = None


class TVSeriesResponse(ORMBaseModel):
    """Response model for a tracked TV Series, combining global data and user tracking."""
    # TMDB Global fields
    tmdb_id: int
    title: str
    original_title: Optional[str] = None
    overview: Optional[str] = None
    poster_path: Optional[str] = None
    backdrop_path: Optional[str] = None
    tmdb_status: Optional[str] = None
    genres: Optional[str] = None
    networks: Optional[str] = None
    creators: Optional[str] = None
    total_seasons: Optional[int] = None
    total_episodes: Optional[int] = None
    first_air_date: Optional[date] = None
    last_air_date: Optional[date] = None
    vote_average: Optional[float] = None
    watch_providers: Optional[List[SeriesWatchProvider]] = None
    providers_synced_at: Optional[datetime] = None
    credits_summary: Optional[List[MediaCreditMember]] = None
    last_sync_at: datetime

    # User Tracking fields
    id: int  # The tracking record ID
    status: str
    is_rewatching: bool = False
    custom_poster_path: Optional[str] = None
    custom_backdrop_path: Optional[str] = None
    added_at: datetime
    logs: List[UserSeriesLogResponse] = Field(default_factory=list)
    season_logs: List[UserSeasonLogResponse] = Field(default_factory=list)
    updated_at: Optional[datetime] = None
    
    # Used for the quick "+1 episode" button and tracking display in the grid
    next_episode_to_watch: Optional[TVEpisodeResponse] = None
    
    episodes: List[TVEpisodeResponse] = Field(default_factory=list)


class SeriesSummaryCreditItem(BaseModel):
    id: int
    name: str


class SeriesSummaryLogItem(ORMBaseModel):
    id: int
    user_id: int
    series_tmdb_id: int
    rating: Optional[float] = None
    notes: Optional[str] = None
    review_visibility: str
    watched_at: Optional[datetime] = None
    updated_at: Optional[datetime] = None
    tags: List[TrackerReviewTagItem] = Field(default_factory=list)


class TVEpisodeLiteResponse(ORMBaseModel):
    id: int
    series_tmdb_id: int
    season_number: int
    episode_number: int
    title: Optional[str] = None
    air_date: Optional[date] = None
    still_path: Optional[str] = None
    vote_average: Optional[float] = None
    is_watched: bool = False
    watch_count: int = 0


class SeriesSummaryResponse(ORMBaseModel):
    """Lightweight catalog row for a tracked TV Series (zero episodes array)."""
    tmdb_id: int
    title: str
    original_title: Optional[str] = None
    poster_path: Optional[str] = None
    backdrop_path: Optional[str] = None
    tmdb_status: Optional[str] = None
    genres: Optional[str] = None
    networks: Optional[str] = None
    creators: Optional[str] = None
    total_seasons: Optional[int] = None
    total_episodes: Optional[int] = None
    first_air_date: Optional[date] = None
    last_air_date: Optional[date] = None
    vote_average: Optional[float] = None
    watch_providers: Optional[List[SeriesWatchProvider]] = None
    providers_synced_at: Optional[datetime] = None
    credits_summary: Optional[List[SeriesSummaryCreditItem]] = None
    last_sync_at: datetime

    id: int
    status: str
    is_rewatching: bool = False
    custom_poster_path: Optional[str] = None
    custom_backdrop_path: Optional[str] = None
    added_at: datetime
    updated_at: Optional[datetime] = None
    logs: List[SeriesSummaryLogItem] = Field(default_factory=list)

    episodes_total: int = 0
    episodes_aired: int = 0
    episodes_watched: int = 0
    watched_minutes: int = 0
    last_watched_at: Optional[datetime] = None
    episode_platforms: List[str] = Field(default_factory=list)
    next_episode_to_watch: Optional[TVEpisodeLiteResponse] = None


class DiarySeriesLite(BaseModel):
    id: int
    tmdb_id: int
    title: str
    poster_path: Optional[str] = None
    custom_poster_path: Optional[str] = None
    backdrop_path: Optional[str] = None
    tmdb_status: Optional[str] = None
    status: str
    is_rewatching: bool = False
    added_at: Optional[datetime] = None
    updated_at: Optional[datetime] = None


class DiaryEpisodeLite(BaseModel):
    id: int
    series_tmdb_id: int
    season_number: int
    episode_number: int
    title: Optional[str] = None
    air_date: Optional[date] = None
    still_path: Optional[str] = None
    watch_count: int = 0
    is_watched: bool = False


class DiaryEpisodeCard(BaseModel):
    section: Literal["next", "on_hold", "unstarted"]
    series: DiarySeriesLite
    episode: DiaryEpisodeLite
    remaining_after: int
    last_activity_at: Optional[datetime] = None
    is_new_release: bool = False


class DiaryHistoryItem(BaseModel):
    log_id: int
    watched_at: datetime
    rating: Optional[float] = None
    has_notes: bool = False
    series: DiarySeriesLite
    episode: DiaryEpisodeLite


class DiaryHistoryPage(BaseModel):
    items: List[DiaryHistoryItem] = Field(default_factory=list)
    next_cursor: Optional[str] = None


class WatchCalendarItemResponse(BaseModel):
    date_str: str
    series_id: int
    series_tmdb_id: int
    series_title: str
    poster_path: Optional[str] = None
    episode_id: int
    season_number: int
    episode_number: int
    episode_title: Optional[str] = None
    watched_at: datetime
    rating: Optional[float] = None
    notes: Optional[str] = None


class TVEpisodeMutationResponse(TVEpisodeResponse):
    """Canonical episode mutation response (backward-compatible superset of TVEpisodeResponse)."""
    series_summary: Optional[SeriesSummaryResponse] = None
    diary_entry: Optional[DiaryEpisodeCard] = None
    history_entry: Optional[DiaryHistoryItem] = None
    removed_log_id: Optional[int] = None


class UpcomingEpisodeResponse(BaseModel):
    """Schema per il carousel 'Prossime Uscite' e feed uscite episodi."""
    episode_id: int
    series_tmdb_id: int
    series_title: str
    series_poster_path: Optional[str] = None
    series_backdrop_path: Optional[str] = None
    season_number: int
    episode_number: int
    episode_title: Optional[str] = None
    episode_overview: Optional[str] = None
    episode_still_path: Optional[str] = None
    air_date: date
    is_watched: bool = False


class TVDashboardStats(BaseModel):
    """Schema per gli obiettivi annuali e statistiche della top bar."""
    episodes_watched_this_year: int
    series_completed_this_year: int
    total_series_tracked: int
    
    # Per la Top Bar a 3 indicatori: ("Ultima Aggiunta", "Ultimo Episodio", "Ultima Completata")
    last_added_series: Optional[str] = None
    last_watched_episode: Optional[str] = None
    last_completed_series: Optional[str] = None


class TVQuoteExtendedResponse(TVQuoteResponse):
    """Quote con informazioni aggiuntive sulla serie/episodio."""
    series_title: str
    season_number: int
    episode_number: int
    series_poster_path: Optional[str] = None


# --- TMDB External API Schemas ---

class TMDBSeriesSearchResult(BaseModel):
    """Schema for TMDB search results."""
    model_config = {"extra": "ignore"}

    id: int
    name: str
    original_name: Optional[str] = None
    overview: Optional[str] = None
    poster_path: Optional[str] = None
    backdrop_path: Optional[str] = None
    first_air_date: Optional[str] = None
    vote_average: Optional[float] = None


class TMDBPaginatedSearch(BaseModel):
    """Schema for TMDB paginated search response."""
    model_config = {"extra": "ignore"}

    page: int
    results: List[TMDBSeriesSearchResult]
    total_pages: int
    total_results: int
    resolved_people: List[ResolvedPersonRef] = Field(default_factory=list)

# --- Media Lists ---

class MediaListCreate(BaseModel):
    name: str
    description: Optional[str] = None
    visibility: Optional[str] = "private"

class MediaListUpdate(BaseModel):
    name: Optional[str] = None
    description: Optional[str] = None
    visibility: Optional[str] = None

class TMDBSeriesSimpleResponse(ORMBaseModel):
    tmdb_id: int
    title: str
    poster_path: Optional[str] = None
    first_air_date: Optional[date] = None
    genres: Optional[str] = None

class TMDBMovieSimpleResponse(ORMBaseModel):
    tmdb_id: int
    title: str
    poster_path: Optional[str] = None
    backdrop_path: Optional[str] = None
    release_date: Optional[date] = None
    genres: Optional[str] = None

class BookSimpleResponse(ORMBaseModel):
    id: int
    work_id: Optional[int] = None
    title: str
    poster_path: Optional[str] = None
    cover_url: Optional[str] = None
    authors_text: Optional[str] = None
    published_year: Optional[int] = None
    genres: Optional[str] = None

class MediaListItemCreate(BaseModel):
    series_tmdb_id: Optional[int] = None
    movie_tmdb_id: Optional[int] = None
    book_id: Optional[int] = None
    book_work_id: Optional[int] = None
    media_type: Optional[str] = None
    sort_order: Optional[int] = 0

class MediaListItemUpdate(BaseModel):
    sort_order: Optional[int] = None

class MediaListReorderRequest(BaseModel):
    item_ids: List[int] = Field(default_factory=list)

class MediaListCopyRequest(BaseModel):
    name: Optional[str] = Field(default=None, min_length=1, max_length=150)
    visibility: Optional[str] = "private"

class MediaListExportItem(BaseModel):
    media_type: str
    title: str
    series_tmdb_id: Optional[int] = None
    movie_tmdb_id: Optional[int] = None
    book_work_id: Optional[int] = None
    authors: Optional[str] = None
    year: Optional[str] = None
    sort_order: int = 0

class MediaListExportResponse(BaseModel):
    list_id: int
    name: str
    description: Optional[str] = None
    visibility: str
    exported_at: datetime
    items: List[MediaListExportItem] = Field(default_factory=list)

class MediaListItemResponse(ORMBaseModel):
    id: int
    list_id: int
    series_tmdb_id: Optional[int] = None
    movie_tmdb_id: Optional[int] = None
    book_id: Optional[int] = None
    book_work_id: Optional[int] = None
    media_type: str = "tv"
    sort_order: int
    added_at: datetime
    series: Optional[TMDBSeriesSimpleResponse] = None
    movie: Optional[TMDBMovieSimpleResponse] = None
    book: Optional[BookSimpleResponse] = None

class MediaListResponse(ORMBaseModel):
    id: int
    user_id: int
    name: str
    description: Optional[str] = None
    visibility: str
    created_at: datetime
    updated_at: Optional[datetime] = None
    items: List[MediaListItemResponse] = Field(default_factory=list)


# --- Friends Reviews ---

class FriendSeriesLogResponse(ORMBaseModel):
    id: int
    friend_id: int
    friend_name: str
    friend_avatar: Optional[str] = None
    status: str
    rating: Optional[float] = None
    notes: Optional[str] = None
    review_visibility: str
    updated_at: datetime
    comments: Optional[List[dict]] = Field(default_factory=list)
    tags: List[TrackerReviewTagItem] = Field(default_factory=list)

class FriendEpisodeLogResponse(ORMBaseModel):
    id: int
    friend_id: int
    friend_name: str
    friend_avatar: Optional[str] = None
    rating: Optional[float] = None
    notes: Optional[str] = None
    review_visibility: str
    watched_at: Optional[datetime] = None
    comments: Optional[List[dict]] = Field(default_factory=list)

class FriendSeasonLogResponse(ORMBaseModel):
    id: int
    friend_id: int
    friend_name: str
    friend_avatar: Optional[str] = None
    season_number: int
    rating: Optional[float] = None
    notes: Optional[str] = None
    review_visibility: str
    watched_at: Optional[datetime] = None
    updated_at: Optional[datetime] = None
    comments: List[dict] = Field(default_factory=list)


class GenreStat(BaseModel):
    genre: str
    count: int
    percentage: float

class TimeTrendStat(BaseModel):
    period: str
    episodes: int
    hours: float

class TotalWatchTime(BaseModel):
    days: int
    hours: int
    minutes: int

class CompletionRate(BaseModel):
    completed: int
    dropped: int
    percentage: float

class WatchlistForecast(BaseModel):
    estimated_date: Optional[str]
    remaining_minutes: int
    daily_pace: float

class PlatformStat(BaseModel):
    platform: str
    count: int
    percentage: float

class ViewingHabits(BaseModel):
    by_day: Dict[str, float]
    by_time: Dict[str, int]
    by_day_episodes: Optional[Dict[str, float]] = None

class GraveyardStat(BaseModel):
    title: str
    abandoned_date: Optional[str]

class SatisfactionStat(BaseModel):
    title: str
    time_spent_hours: float
    rating: float

class PersonalRecords(BaseModel):
    max_episodes_in_day: int
    max_episodes_day: Optional[str]
    fastest_binge_series: Optional[str]
    fastest_binge_days: Optional[int]

class RatingDistribution(BaseModel):
    rating: float
    count: int

class GenreRating(BaseModel):
    genre: str
    average_rating: float

class TopSeries(BaseModel):
    title: str
    rating: float

class RewatchStat(BaseModel):
    title: str
    rewatch_count: int
    rating: Optional[float] = None

class RewatchComparison(BaseModel):
    first_watch_hours: float
    rewatch_hours: float


class GuiltyPleasureStat(BaseModel):
    title: str
    rewatch_count: int
    rating: float

class GeneralStats(BaseModel):
    episodes_last_month: int
    episodes_last_year: int
    series_completed_last_month: int
    series_completed_last_year: int
    series_watching_last_month: int
    series_watching_last_year: int
    series_to_watch_last_month: int
    series_to_watch_last_year: int
    series_dropped_last_month: int
    series_dropped_last_year: int

class TVFullStats(BaseModel):
    genres_distribution: List[GenreStat]
    genres_completed_distribution: List[GenreStat] = Field(default_factory=list)
    time_trend: Dict[str, List[TimeTrendStat]]
    total_watch_time: TotalWatchTime
    completion_rate: CompletionRate
    watchlist_forecast: WatchlistForecast
    platform_distribution: List[PlatformStat]
    viewing_habits: ViewingHabits
    graveyard: List[GraveyardStat]
    satisfaction_index: List[SatisfactionStat]
    personal_records: PersonalRecords
    series_ratings_distribution: List[RatingDistribution]
    episode_ratings_distribution: List[RatingDistribution]
    general_stats: GeneralStats
    ratings_by_genre: List[GenreRating]
    top_10_series: List[TopSeries]
    most_rewatched: List[RewatchStat]
    most_rewatched_episodes: List[RewatchStat] = Field(default_factory=list)
    rewatch_comparison: RewatchComparison
    guilty_pleasures: List[GuiltyPleasureStat] = Field(default_factory=list)
    is_period_filtered: bool = False

# --- Series Match Session ---

class SeriesMatchParticipantCreate(BaseModel):
    user_id: int

class SeriesMatchSessionCreate(BaseModel):
    friend_ids: List[int]
    media_list_id: Optional[int] = None
    use_entire_catalog: bool = False

class SeriesMatchJoin(BaseModel):
    media_list_id: Optional[int] = None
    use_entire_catalog: bool = False

class SeriesMatchParticipantResponse(ORMBaseModel):
    id: int
    user_id: int
    media_list_id: Optional[int] = None
    use_entire_catalog: bool
    status: str
    joined_at: Optional[datetime] = None

class SeriesMatchSessionResponse(ORMBaseModel):
    id: int
    initiator_id: int
    status: str
    created_at: datetime
    expires_at: datetime
    participants: List[SeriesMatchParticipantResponse] = Field(default_factory=list)

class SeriesMatchResult(BaseModel):
    tmdb_id: int
    title: str
    poster_path: Optional[str] = None
    matched_users: List[int]
