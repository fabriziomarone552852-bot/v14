"""
Pydantic schemas for the Book Tracker domain.
"""
from __future__ import annotations

from datetime import date, datetime
from typing import Any, Dict, List, Optional, Union

from pydantic import BaseModel, Field, field_validator

from backend.core.schemas import ORMBaseModel, StrictBaseModel
from backend.domains.trackers.schemas import TrackerReviewTagItem

VALID_BOOK_STATUSES = {"to_read", "reading", "read", "on_hold", "dropped"}
VALID_BOOK_FORMATS = {"paperback", "hardcover", "ebook", "audiobook"}
VALID_PROGRESS_UNITS = {"pages", "percent"}
VALID_VISIBILITIES = {"private", "friends_only", "group", "public"}


class BookExternalDataInput(BaseModel):
    """Dati opzionali di un risultato di ricerca esterno per creare il libro nel catalogo."""
    google_books_id: Optional[str] = None
    open_library_key: Optional[str] = None
    isbn_10: Optional[str] = None
    isbn_13: Optional[str] = None
    source: str = "google_books"
    title: str
    subtitle: Optional[str] = None
    original_title: Optional[str] = None
    authors: List[str] = Field(default_factory=list)
    overview: Optional[str] = None
    publisher: Optional[str] = None
    published_date: Optional[str] = None
    italy_release_date: Optional[date] = None
    published_year: Optional[int] = None
    page_count: Optional[int] = None
    language: Optional[str] = None
    genres: Optional[str] = None
    cover_url: Optional[str] = None
    average_rating: Optional[float] = None
    series_name: Optional[str] = None
    series_position: Optional[float] = None


class BookCreate(StrictBaseModel):
    """Aggiunge un libro (già nel catalogo o da ricerca esterna) alla libreria utente."""
    book_id: Optional[int] = None
    external_data: Optional[BookExternalDataInput] = None
    status: str = Field(default="to_read")
    preferred_format: Optional[str] = None
    total_pages_override: Optional[int] = Field(default=None, ge=1)
    obtained_at: Optional[datetime] = None
    is_obtained: Optional[bool] = None

    @field_validator("status")
    @classmethod
    def validate_status(cls, value: str) -> str:
        if value not in VALID_BOOK_STATUSES:
            raise ValueError(f"Stato non valido per i libri. Valori ammessi: {VALID_BOOK_STATUSES}")
        return value

    @field_validator("preferred_format")
    @classmethod
    def validate_format(cls, value: Optional[str]) -> Optional[str]:
        if value is not None and value not in VALID_BOOK_FORMATS:
            raise ValueError(f"Formato lettura non valido. Valori ammessi: {VALID_BOOK_FORMATS}")
        return value


class BookManualCreate(StrictBaseModel):
    """Creazione manuale di un libro non presente nei cataloghi esterni."""
    title: str = Field(..., min_length=1, max_length=300)
    subtitle: Optional[str] = Field(default=None, max_length=300)
    authors: List[str] = Field(default_factory=list)
    overview: Optional[str] = None
    publisher: Optional[str] = Field(default=None, max_length=255)
    published_date: Optional[str] = Field(default=None, max_length=20)
    italy_release_date: Optional[date] = None
    page_count: Optional[int] = Field(default=None, ge=1)
    isbn_10: Optional[str] = Field(default=None, max_length=20)
    isbn_13: Optional[str] = Field(default=None, max_length=20)
    language: Optional[str] = Field(default="it", max_length=16)
    genres: Optional[str] = Field(default=None, max_length=255)
    cover_url: Optional[str] = Field(default=None, max_length=500)
    series_name: Optional[str] = Field(default=None, max_length=255)
    series_position: Optional[float] = None
    status: str = Field(default="to_read")
    preferred_format: Optional[str] = None

    @field_validator("status")
    @classmethod
    def validate_status(cls, value: str) -> str:
        if value not in VALID_BOOK_STATUSES:
            raise ValueError(f"Stato non valido. Valori ammessi: {VALID_BOOK_STATUSES}")
        return value

    @field_validator("preferred_format")
    @classmethod
    def validate_format(cls, value: Optional[str]) -> Optional[str]:
        if value is not None and value not in VALID_BOOK_FORMATS:
            raise ValueError(f"Formato non valido. Valori ammessi: {VALID_BOOK_FORMATS}")
        return value


class BookUpdate(StrictBaseModel):
    """Aggiornamento stato, edizione personale, formato, copertina o metadati di un libro."""
    status: Optional[str] = None
    current_page: Optional[int] = Field(default=None, ge=0)
    progress_percent: Optional[float] = Field(default=None, ge=0, le=100)
    progress_unit: Optional[str] = None
    total_pages_override: Optional[int] = Field(default=None, ge=0)
    preferred_format: Optional[str] = None
    is_rereading: Optional[bool] = None
    obtained_at: Optional[datetime] = None
    is_obtained: Optional[bool] = None
    custom_poster_path: Optional[str] = None
    custom_backdrop_path: Optional[str] = None
    custom_series_name: Optional[str] = None
    custom_series_position: Optional[float] = None
    started_at: Optional[datetime] = None
    italy_release_date: Optional[date] = None

    @field_validator("status")
    @classmethod
    def validate_status(cls, value: Optional[str]) -> Optional[str]:
        if value is not None and value not in VALID_BOOK_STATUSES:
            raise ValueError(f"Stato non valido. Valori ammessi: {VALID_BOOK_STATUSES}")
        return value

    @field_validator("preferred_format")
    @classmethod
    def validate_format(cls, value: Optional[str]) -> Optional[str]:
        if value is not None and value != "" and value not in VALID_BOOK_FORMATS:
            raise ValueError(f"Formato non valido. Valori ammessi: {VALID_BOOK_FORMATS}")
        return value or None

    @field_validator("progress_unit")
    @classmethod
    def validate_unit(cls, value: Optional[str]) -> Optional[str]:
        if value is not None and value not in VALID_PROGRESS_UNITS:
            raise ValueError(f"Unità progresso non valida. Valori ammessi: {VALID_PROGRESS_UNITS}")
        return value


class BookProgressUpdate(BaseModel):
    """Aggiornamento rapido avanzamento lettura (crea una UserBookReadingSession)."""
    current_page: Optional[int] = Field(default=None, ge=0)
    progress_percent: Optional[float] = Field(default=None, ge=0, le=100)
    progress_unit: Optional[str] = None
    duration_minutes: Optional[int] = Field(default=None, ge=0)
    note: Optional[str] = None
    session_date: Optional[Union[datetime, date]] = None
    mark_as_read: bool = False


class UserBookReadingSessionResponse(ORMBaseModel):
    id: int
    user_id: int
    book_id: int
    session_date: datetime
    from_page: Optional[int] = None
    to_page: Optional[int] = None
    pages_read: int = 0
    from_percent: Optional[float] = None
    to_percent: Optional[float] = None
    percent_delta: Optional[float] = None
    duration_minutes: Optional[int] = None
    note: Optional[str] = None
    created_at: datetime


class UserBookLogCreate(BaseModel):
    """Nuova lettura / rilettura / recensione nel diario (rating DB 1..10)."""
    rating: Optional[float] = Field(default=None, ge=1, le=10)
    notes: Optional[str] = None
    review_visibility: Optional[str] = "friends_only"
    reading_format: Optional[str] = None
    started_at: Optional[Union[datetime, date]] = None
    finished_at: Optional[Union[datetime, date]] = None
    tag_ids: Optional[List[int]] = None
    is_historic: bool = False


class UserBookLogUpdate(BaseModel):
    rating: Optional[float] = Field(default=None, ge=1, le=10)
    notes: Optional[str] = None
    review_visibility: Optional[str] = None
    reading_format: Optional[str] = None
    started_at: Optional[Union[datetime, date]] = None
    finished_at: Optional[Union[datetime, date]] = None
    tag_ids: Optional[List[int]] = None


class UserBookLogResponse(ORMBaseModel):
    id: int
    user_id: int
    book_id: int
    rating: Optional[float] = None
    notes: Optional[str] = None
    review_visibility: str
    reading_format: Optional[str] = None
    started_at: Optional[datetime] = None
    finished_at: Optional[datetime] = None
    created_at: datetime
    updated_at: datetime
    comments: List[Dict[str, Any]] = Field(default_factory=list)
    tags: List[TrackerReviewTagItem] = Field(default_factory=list)


class FriendBookLogResponse(ORMBaseModel):
    id: int
    friend_id: int
    friend_name: str
    friend_avatar: Optional[str] = None
    status: str = "read"
    rating: Optional[float] = None
    notes: Optional[str] = None
    review_visibility: str
    reading_format: Optional[str] = None
    finished_at: Optional[datetime] = None
    comments: List[Dict[str, Any]] = Field(default_factory=list)
    tags: List[TrackerReviewTagItem] = Field(default_factory=list)


class BookQuoteCreate(BaseModel):
    quote_text: str = Field(..., min_length=1)
    page_number: Optional[int] = Field(default=None, ge=1)


class BookQuoteUpdate(BaseModel):
    quote_text: Optional[str] = Field(default=None, min_length=1)
    page_number: Optional[int] = Field(default=None, ge=1)


class BookQuoteResponse(ORMBaseModel):
    id: int
    user_id: int
    book_id: int
    quote_text: str
    page_number: Optional[int] = None
    created_at: datetime
    book_title: Optional[str] = None
    book_cover_url: Optional[str] = None
    book_authors: Optional[str] = None


class BookResponse(ORMBaseModel):
    """Risposta completa per un libro tracciato (catalogo + tracking + diario + sessioni + citazioni)."""
    id: int
    book_id: int
    google_books_id: Optional[str] = None
    open_library_key: Optional[str] = None
    isbn_10: Optional[str] = None
    isbn_13: Optional[str] = None
    source: str = "google_books"

    title: str
    subtitle: Optional[str] = None
    original_title: Optional[str] = None
    authors: List[str] = Field(default_factory=list)
    authors_text: Optional[str] = None
    overview: Optional[str] = None
    publisher: Optional[str] = None
    published_date: Optional[str] = None
    italy_release_date: Optional[date] = None
    published_year: Optional[int] = None
    page_count: Optional[int] = None
    effective_page_count: Optional[int] = None
    language: Optional[str] = None
    genres: Optional[str] = None
    cover_url: Optional[str] = None
    poster_path: Optional[str] = None
    average_rating: Optional[float] = None
    series_name: Optional[str] = None
    series_position: Optional[float] = None

    # User tracking
    status: str = "to_read"
    current_page: int = 0
    progress_percent: float = 0.0
    progress_unit: str = "pages"
    total_pages_override: Optional[int] = None
    preferred_format: Optional[str] = None
    is_rereading: bool = False
    obtained_at: Optional[datetime] = None
    is_obtained: bool = False
    custom_poster_path: Optional[str] = None
    custom_backdrop_path: Optional[str] = None
    custom_series_name: Optional[str] = None
    custom_series_position: Optional[float] = None
    started_at: Optional[datetime] = None
    added_at: Optional[datetime] = None
    updated_at: Optional[datetime] = None

    read_count: int = 0
    my_rating: Optional[float] = None
    my_last_finished_at: Optional[datetime] = None

    logs: List[UserBookLogResponse] = Field(default_factory=list)
    reading_sessions: List[UserBookReadingSessionResponse] = Field(default_factory=list)
    quotes: List[BookQuoteResponse] = Field(default_factory=list)


class BookSearchResult(BaseModel):
    """Risultato singolo della ricerca (catalogo locale Vita / Apple Books IT / Google Books / Open Library)."""
    external_id: str
    apple_track_id: Optional[str] = None
    google_books_id: Optional[str] = None
    open_library_key: Optional[str] = None
    openlibrary_work_id: Optional[str] = None
    openlibrary_edition_key: Optional[str] = None
    openlibrary_cover_id: Optional[int] = None
    isbn_10: Optional[str] = None
    isbn_13: Optional[str] = None
    source: str = "apple_books"
    source_url: Optional[str] = None
    format: str = "paper"
    title: str
    subtitle: Optional[str] = None
    authors: List[str] = Field(default_factory=list)
    overview: Optional[str] = None
    overview_source: Optional[str] = None
    publisher: Optional[str] = None
    published_date: Optional[str] = None
    italy_release_date: Optional[date] = None
    published_year: Optional[int] = None
    page_count: Optional[int] = None
    language: Optional[str] = None
    genres: Optional[str] = None
    cover_url: Optional[str] = None
    cover_source: Optional[str] = None
    runtime_cover_url: Optional[str] = None
    average_rating: Optional[float] = None
    # Conteggio valutazioni transitorio dalla fonte (solo per spareggio consigli in RAM, MAI salvato nel DB)
    source_ratings_count: Optional[int] = None
    existing_book_id: Optional[int] = None
    existing_work_id: Optional[int] = None
    existing_edition_id: Optional[int] = None
    already_in_vita: bool = False
    in_vita_badge: Optional[str] = None
    match_kind: Optional[str] = None
    candidate_existing_work_id: Optional[int] = None
    candidate_existing_work_title: Optional[str] = None
    visual_group_key: Optional[str] = None


class BookPreviewEnrichmentResponse(BaseModel):
    """Metadati arricchiti (copertina HD, editore, pagine, ISBN, uscita IT, generi) per anteprima pre-aggiunta."""
    cover_url: Optional[str] = None
    italy_release_date: Optional[date] = None
    publisher: Optional[str] = None
    isbn_13: Optional[str] = None
    isbn_10: Optional[str] = None
    page_count: Optional[int] = None
    genres: Optional[str] = None


class BookPaginatedSearch(BaseModel):
    page: int
    results: List[BookSearchResult]
    total_pages: int
    total_results: int
    provider: str = "hybrid"
    groups: List[Dict[str, Any]] = Field(default_factory=list)
    sources_status: Dict[str, str] = Field(default_factory=dict)
    pending_sources: List[str] = Field(default_factory=list)
    unavailable_sources: List[str] = Field(default_factory=list)
    local_matches_count: int = 0
    can_create_manual: bool = True
    normalized_isbn_13: Optional[str] = None
    notice: Optional[str] = None


class BookRecommendationItem(BaseModel):
    """Singolo libro consigliato (da Big Book API o fallback Google Books)."""
    id: str
    big_book_id: Optional[int] = None
    google_books_id: Optional[str] = None
    open_library_key: Optional[str] = None
    isbn_10: Optional[str] = None
    isbn_13: Optional[str] = None
    title: str
    subtitle: Optional[str] = None
    authors: List[str] = Field(default_factory=list)
    overview: Optional[str] = None
    publisher: Optional[str] = None
    published_date: Optional[str] = None
    published_year: Optional[int] = None
    page_count: Optional[int] = None
    language: Optional[str] = None
    genres: Optional[str] = None
    cover_url: Optional[str] = None
    average_rating: Optional[float] = None
    source: str = "big_book_api"
    existing_book_id: Optional[int] = None


class BookRecommendationsResponse(BaseModel):
    """Lista dei libri consigliati per uno specifico libro in catalogo."""
    book_id: int
    provider: str = "none"
    recommendations: List[BookRecommendationItem] = Field(default_factory=list)
    cached: bool = False


class BookDashboardStats(BaseModel):
    books_read_this_year: int
    pages_read_this_year: int
    total_books_tracked: int
    books_currently_reading: int
    books_to_read: int
    last_added_book: Optional[str] = None
    last_read_book: Optional[str] = None


class BookFullStats(BaseModel):
    total_pages_read: int
    total_books_read: int
    avg_pages_per_book: float
    avg_pages_per_day: float
    reading_streak_days: int
    best_streak_days: int
    completion_rate: Dict[str, Any]
    status_breakdown: Dict[str, int]
    genres_distribution: List[Dict[str, Any]]
    format_distribution: List[Dict[str, Any]]
    top_authors: List[Dict[str, Any]]
    monthly_trend: List[Dict[str, Any]]
    habits: Dict[str, Any]
    ratings: Dict[str, Any]
    reread: Dict[str, Any]
    calendar: Dict[str, Any]
