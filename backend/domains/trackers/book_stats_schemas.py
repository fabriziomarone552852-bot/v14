"""
Schemi Pydantic del Blocco 5: Statistiche SQL `O(1)`, Calendario mensile e Obiettivi annuali Libri.

Allineati per convenzioni e struttura a `MovieFullStats` / `TVFullStats`, nel pieno rispetto delle
regole di conteggio in `Europe/Rome` (zero valori inventati, `None` al posto di `0` quando mancano dati).
"""
from __future__ import annotations

from datetime import date
from typing import Dict, List, Literal, Optional

from pydantic import BaseModel, Field

from backend.core.schemas import StrictBaseModel

BookGoalModeLiteral = Literal["books", "pages", "both"]
BookGoalStatusLiteral = Literal["not_set", "in_progress", "completed", "exceeded"]


class BookYearlyGoalUpdateRequest(StrictBaseModel):
    """Imposta o aggiorna l'obiettivo annuale Libri (libri, pagine o entrambi) senza azzerare l'altra modalità."""

    year: int = Field(..., ge=1900, le=2200)
    mode: Optional[BookGoalModeLiteral] = None
    books_target: Optional[int] = Field(default=None, ge=1, le=5000)
    pages_target: Optional[int] = Field(default=None, ge=1, le=5_000_000)
    clear_books_target: bool = False
    clear_pages_target: bool = False


class BookYearlyGoalResponse(BaseModel):
    """Stato dell'obiettivo annuale per l'anno richiesto (mai `0 su 0` se non configurato)."""

    year: int
    mode: BookGoalModeLiteral = "books"
    books_target: Optional[int] = None
    books_current: int = 0
    books_percentage: Optional[float] = None
    books_remaining: Optional[int] = None
    books_exceeded_by: int = 0
    pages_target: Optional[int] = None
    pages_current: int = 0
    pages_percentage: Optional[float] = None
    pages_remaining: Optional[int] = None
    pages_exceeded_by: int = 0
    is_configured: bool = False
    status: BookGoalStatusLiteral = "not_set"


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


class BookMonthlyTrendItem(BaseModel):
    period: str
    books: int = 0
    new_reads: int = 0
    rereads: int = 0
    pages: int = 0
    audio_minutes: int = 0


class BookDistributionItem(BaseModel):
    key: str
    label: str
    count: int
    percentage: float


class BookAuthorStatItem(BaseModel):
    author: str
    count: int
    pages: int = 0
    average_rating: Optional[float] = None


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


class BookWeekdayHabitItem(BaseModel):
    sessions: int = 0
    pages: int = 0
    audio_minutes: int = 0
    avg_pages: float = 0.0


class BookReadingHabitsResponse(BaseModel):
    by_weekday: Dict[str, BookWeekdayHabitItem] = Field(default_factory=dict)
    by_hour: Dict[str, int] = Field(default_factory=dict)
    sessions_with_known_hour_count: int = 0
    sessions_without_known_hour_count: int = 0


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


class BookHighlightsResponse(BaseModel):
    longest_book: Optional[BookHighlightItem] = None
    highest_rated_book: Optional[BookHighlightItem] = None


class BookFullStatsResponse(BaseModel):
    """Statistiche complete Libri (`GET /trackers/books/full-stats`) con filtro periodo `Europe/Rome`."""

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
    total_audio_time: Dict[str, int] = Field(default_factory=dict)
    avg_pages_per_book: Optional[float] = None
    avg_pages_per_day: Optional[float] = None
    daily_pages_average: BookDailyPagesAverageResponse
    reading_streak_days: int = 0
    best_streak_days: int = 0
    completion_rate: Dict[str, float] = Field(default_factory=dict)
    status_breakdown: Dict[str, int] = Field(default_factory=dict)
    monthly_trend: List[BookMonthlyTrendItem] = Field(default_factory=list)
    habits: BookReadingHabitsResponse
    format_distribution: List[BookDistributionItem] = Field(default_factory=list)
    language_distribution: List[BookDistributionItem] = Field(default_factory=list)
    genres_distribution: List[BookDistributionItem] = Field(default_factory=list)
    genres_multi_count_note: str = (
        "Un libro con più generi conta in ognuno: la somma può superare il numero totale di libri."
    )
    top_authors: List[BookAuthorStatItem] = Field(default_factory=list)
    authors_multi_count_note: str = (
        "Un libro con più autori conta in ognuno: la somma può superare il numero totale di libri."
    )
    ratings: BookRatingsStatsResponse
    reread: BookRereadStatsResponse
    highlights: BookHighlightsResponse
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
