"""
Schemi Pydantic per Statistiche SQL `O(1)`, Calendario mensile e Obiettivi annuali Libri
(Blocco 5 / Blocco 7C-BIS allineato 1:1 a Serie TV e Film).
"""
from __future__ import annotations

from datetime import date
from typing import Dict, List, Literal, Optional

from pydantic import BaseModel, Field

from backend.core.schemas import StrictBaseModel

BookGoalModeLiteral = Literal["books", "pages", "both"]
BookGoalStatusLiteral = Literal["not_set", "in_progress", "completed", "exceeded"]


class BookYearlyGoalUpdateRequest(StrictBaseModel):
    """Aggiorna l'obiettivo annuale libri e/o pagine senza toccare l'altro target."""

    year: int = Field(..., ge=1900, le=2200)
    mode: Optional[BookGoalModeLiteral] = None
    books_target: Optional[int] = Field(default=None, ge=1, le=5000)
    pages_target: Optional[int] = Field(default=None, ge=1, le=5_000_000)
    clear_books_target: bool = False
    clear_pages_target: bool = False


class BookYearlyGoalResponse(BaseModel):
    """Obiettivo annuale Libri: entrambi i target esistono sempre (predefiniti 24 libri e 7200 pagine)."""

    year: int
    mode: BookGoalModeLiteral = "both"
    books_target: int = 24
    books_current: int = 0
    books_percentage: float = 0.0
    books_remaining: int = 24
    books_exceeded_by: int = 0
    pages_target: int = 7200
    pages_current: int = 0
    pages_percentage: float = 0.0
    pages_remaining: int = 7200
    pages_exceeded_by: int = 0
    is_configured: bool = True
    status: BookGoalStatusLiteral = "in_progress"


class BookDashboardStatsResponse(BaseModel):
    """Contatori sintetici `O(1)` (`GET /trackers/books/stats` e `stats_delta` nelle mutazioni 4B/4C)."""

    year: int
    books_read_this_year: int = 0
    rereads_this_year: int = 0
    pages_read_this_year: int = 0
    audio_minutes_this_year: int = 0
    total_books_read_all_time: int = 0
    total_distinct_works_read_all_time: int = 0
    total_rereads_all_time: int = 0
    total_pages_read_all_time: int = 0
    total_audio_minutes_all_time: int = 0
    total_books_tracked: int = 0
    books_currently_reading: int = 0
    books_to_read: int = 0
    books_on_hold: int = 0
    books_dropped: int = 0
    books_read_status_count: int = 0
    reading_streak_days: int = 0
    best_streak_days: int = 0
    last_added_book: Optional[str] = None
    last_read_book: Optional[str] = None
    goal: BookYearlyGoalResponse


class BookDailyPagesAverageResponse(BaseModel):
    """Media giornaliera pagine su giorni DISTINTI coperti (audiolibri esclusi, `None` se dati insufficienti)."""

    avg_pages_per_day: Optional[float] = None
    included_pages: float = 0.0
    distinct_active_days: int = 0
    excluded_residual_pages_no_start_date: int = 0
    has_sufficient_data: bool = False


class BookReadingSpeedResponse(BaseModel):
    """Velocità di lettura in pagine/giorno (ultimi 30g in Generale, oppure media del periodo scelto)."""

    pages_per_day: Optional[float] = None
    pages_in_window: float = 0.0
    window_days: int = 30
    is_clamped_since_first_read: bool = False
    is_period_average: bool = False


class BookWatchlistForecastResponse(BaseModel):
    """Proiezioni future: pagine da leggere + residue in corso divise per la velocità."""

    estimated_date: Optional[str] = None
    remaining_pages: int = 0
    daily_pace: Optional[float] = None


class BookBingeRecordResponse(BaseModel):
    """Giorno con più pagine lette (solo sessioni reali o letture iniziate e finite lo stesso giorno)."""

    max_pages: int = 0
    best_day: Optional[str] = None


class BookRecentWindowsResponse(BaseModel):
    """Finestre mobili fisse 30 giorni e 365 giorni (non cambiano col filtro periodo)."""

    books_last_30_days: int = 0
    pages_last_30_days: int = 0
    books_last_365_days: int = 0
    pages_last_365_days: int = 0


class BookGraveyardItem(BaseModel):
    work_id: int
    title: str
    date: Optional[str] = None


class BookGraveyardResponse(BaseModel):
    abandoned: List[BookGraveyardItem] = Field(default_factory=list)
    on_hold: List[BookGraveyardItem] = Field(default_factory=list)


class BookHabitDayItem(BaseModel):
    """Voce giornaliera per 'Ultimi 7 Giorni' (Generale) o 'Media per Giorno' (Periodo)."""

    label: str
    pages: float = 0.0
    audio_minutes: float = 0.0


class BookMonthlyTrendItem(BaseModel):
    period: str
    books: int = 0
    new_reads: int = 0
    rereads: int = 0
    pages: int = 0
    audio_minutes: int = 0


class BookTimeTrendItem(BaseModel):
    """Punto mensile (Gen..Dic) per il grafico Andamento Mensile identico a Serie TV."""

    period: str
    pages: int = 0
    books: int = 0
    audio_minutes: int = 0


class BookDistributionItem(BaseModel):
    key: str
    label: str
    count: int
    percentage: float


class BookRatingDistributionItem(BaseModel):
    rating: float
    count: int


class BookGenreRatingItem(BaseModel):
    genre: str
    average_rating: float
    count: int


class BookHighlightItem(BaseModel):
    work_id: int
    title: str
    authors: List[str] = Field(default_factory=list)
    cover_url: Optional[str] = None
    pages: Optional[int] = None
    rating: Optional[float] = None
    stars: Optional[float] = None


class BookRereadItem(BaseModel):
    work_id: int
    title: str
    reads_count: int
    rereads_count: int
    average_stars: Optional[float] = None


class BookGuiltyPleasureItem(BaseModel):
    """Voce per 'Il Test del Tempo' (libri riletti con voto, ordinati dal voto medio più basso in su)."""

    work_id: int
    title: str
    reads_count: int
    average_stars: float


class BookRatingsStatsResponse(BaseModel):
    average: Optional[float] = None
    rated_count: int = 0
    unrated_count: int = 0
    distribution: List[BookRatingDistributionItem] = Field(default_factory=list)
    by_genre: List[BookGenreRatingItem] = Field(default_factory=list)
    top_rated_books: List[BookHighlightItem] = Field(default_factory=list)


class BookRereadStatsResponse(BaseModel):
    total_new_reads: int = 0
    total_rereads: int = 0
    most_reread: List[BookRereadItem] = Field(default_factory=list)
    guilty_pleasures: List[BookGuiltyPleasureItem] = Field(default_factory=list)


class BookFullStatsResponse(BaseModel):
    """Statistiche complete Libri (`GET /trackers/books/full-stats`) allineate a Serie TV e Film."""

    is_period_filtered: bool = False
    filter_start_date: Optional[date] = None
    filter_end_date: Optional[date] = None
    total_books_read: int = 0
    distinct_works_read: int = 0
    new_reads_count: int = 0
    rereads_count: int = 0
    books_without_month_count: int = 0
    books_year_only_count: int = 0
    books_unknown_date_count: int = 0
    books_without_page_total_count: int = 0
    total_pages_read: int = 0
    total_audio_minutes: int = 0
    avg_pages_per_book: Optional[float] = None
    avg_pages_per_day: Optional[float] = None
    daily_pages_average: BookDailyPagesAverageResponse
    reading_speed_30d: BookReadingSpeedResponse
    watchlist_forecast: BookWatchlistForecastResponse
    binge_record: BookBingeRecordResponse
    recent_windows: BookRecentWindowsResponse
    graveyard: BookGraveyardResponse
    reading_streak_days: int = 0
    best_streak_days: int = 0
    completion_rate: Dict[str, float] = Field(default_factory=dict)
    status_breakdown: Dict[str, int] = Field(default_factory=dict)
    recent_7_days: List[BookHabitDayItem] = Field(default_factory=list)
    time_is_audiobook_only: bool = True
    monthly_trend: List[BookMonthlyTrendItem] = Field(default_factory=list)
    time_trend: Dict[str, List[BookTimeTrendItem]] = Field(default_factory=dict)
    format_distribution: List[BookDistributionItem] = Field(default_factory=list)
    genres_distribution: List[BookDistributionItem] = Field(default_factory=list)
    genres_completed_distribution: List[BookDistributionItem] = Field(default_factory=list)
    ratings: BookRatingsStatsResponse
    reread: BookRereadStatsResponse
    goal: BookYearlyGoalResponse


class BookCalendarSessionItem(BaseModel):
    session_id: int
    work_id: int
    book_title: str
    cover_url: Optional[str] = None
    reading_format: str
    pages_read: int = 0
    audio_minutes_delta: int = 0
    session_rome_hour: Optional[int] = None


class BookCalendarCompletedBookItem(BaseModel):
    log_id: int
    work_id: int
    book_title: str
    cover_url: Optional[str] = None
    reading_format: Optional[str] = None
    rating: Optional[float] = None
    stars: Optional[float] = None
    residual_pages: int = 0
    residual_audio_minutes: int = 0
    is_reread: bool = False


class BookReadingCalendarDayResponse(BaseModel):
    date_str: str
    sessions_count: int = 0
    session_pages: int = 0
    residual_pages: int = 0
    pages_read: int = 0
    session_audio_minutes: int = 0
    residual_audio_minutes: int = 0
    audio_minutes: int = 0
    books_completed_count: int = 0
    sessions: List[BookCalendarSessionItem] = Field(default_factory=list)
    completed_books: List[BookCalendarCompletedBookItem] = Field(default_factory=list)


class BookReadingCalendarMonthResponse(BaseModel):
    """Calendario mensile lettura (`GET /trackers/books/reading-calendar`, max 2 query SQL)."""

    year: int
    month: int
    start_date: date
    end_date: date
    today_rome: date
    total_sessions: int = 0
    total_pages: int = 0
    total_audio_minutes: int = 0
    total_books_completed: int = 0
    days: List[BookReadingCalendarDayResponse] = Field(default_factory=list)
