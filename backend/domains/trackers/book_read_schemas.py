"""
Schemi Pydantic per la lettura leggera della libreria (`GET /trackers/books/summary`),
la scheda completa on-demand (`GET /trackers/books/{work_id}`), la paginazione sessioni
a cursore (`GET /trackers/books/{work_id}/sessions`) e la trama Google on-demand
(`GET /trackers/books/{work_id}/google-overview`) — v15.10.0 Blocco 4A.
"""
from __future__ import annotations

from datetime import date, datetime
from typing import List, Optional

from pydantic import BaseModel, Field

from backend.core.schemas import ORMBaseModel
from backend.domains.trackers.friends_section_schemas import FriendMediaCommentItem
from backend.domains.trackers.schemas import TrackerReviewTagItem


class BookSummarySagaBrief(BaseModel):
    """Sintesi compatta di una saga collegata all'Opera."""

    saga_id: int
    saga_name: str
    position: Optional[str] = None


class BookSummaryItem(BaseModel):
    """
    Riga leggera 1:1 per la libreria dell'utente (`GET /trackers/books/summary`).
    NON include mai trama, note, recensioni, note private, commenti, citazioni né sessioni.
    """

    tracking_id: int
    work_id: int
    edition_id: Optional[int] = None

    title: str
    authors: List[str] = Field(default_factory=list)
    genres: Optional[str] = None
    cover_url: Optional[str] = None
    cover_source: Optional[str] = None

    status: str
    is_rereading: bool = False
    current_cycle_number: int = 1

    preferred_format: Optional[str] = None
    edition_format: Optional[str] = None
    edition_language: Optional[str] = None
    isbn_13: Optional[str] = None
    apple_track_id: Optional[str] = None
    google_books_id: Optional[str] = None
    openlibrary_edition_key: Optional[str] = None
    openlibrary_work_id: Optional[str] = None

    progress_unit: str = "pages"
    current_page: int = 0
    progress_percent: float = 0.0
    current_minutes: int = 0
    effective_total_pages: Optional[int] = None
    effective_total_minutes: Optional[int] = None
    total_pages_override: Optional[int] = None
    total_minutes_override: Optional[int] = None

    my_rating: Optional[float] = None
    read_count: int = 0

    owned_formats: List[str] = Field(default_factory=list)
    is_obtained: bool = False
    sagas: List[BookSummarySagaBrief] = Field(default_factory=list)

    first_published_year: Optional[int] = None
    italy_release_date: Optional[date] = None
    personal_italy_release_date: Optional[date] = None
    started_rome_date: Optional[date] = None
    last_finished_rome_date: Optional[date] = None
    added_at: Optional[datetime] = None
    updated_at: Optional[datetime] = None


class BookEditionDetailItem(BaseModel):
    """Edizione concreta esposta nella scheda dell'Opera (copertina Google derivata a runtime)."""

    id: int
    work_id: int
    title: str
    subtitle: Optional[str] = None
    authors: List[str] = Field(default_factory=list)
    publisher: Optional[str] = None
    published_date: Optional[str] = None
    published_year: Optional[int] = None
    language: Optional[str] = None
    format: str = "paper"
    binding_detail: Optional[str] = None
    page_count: Optional[int] = None
    audio_duration_minutes: Optional[int] = None
    isbn_10: Optional[str] = None
    isbn_13: Optional[str] = None
    cover_url: Optional[str] = None
    cover_source: Optional[str] = None
    source: str = "manual"
    source_url: Optional[str] = None
    apple_track_id: Optional[str] = None
    google_books_id: Optional[str] = None
    openlibrary_edition_key: Optional[str] = None
    is_default_italian: bool = False


class BookTrackingDetailState(BaseModel):
    """Stato di lettura personale dell'utente collegato sull'Opera."""

    tracking_id: int
    work_id: int
    edition_id: Optional[int] = None
    status: str
    preferred_format: Optional[str] = None
    is_rereading: bool = False
    current_cycle_number: int = 1
    progress_unit: str = "pages"
    current_page: int = 0
    progress_percent: float = 0.0
    current_minutes: int = 0
    effective_total_pages: Optional[int] = None
    effective_total_minutes: Optional[int] = None
    total_pages_override: Optional[int] = None
    total_minutes_override: Optional[int] = None
    personal_italy_release_date: Optional[date] = None
    current_segment_number: int = 1
    segment_start_page: int = 0
    segment_start_minutes: int = 0
    prior_segments_unlogged_pages: int = 0
    prior_segments_unlogged_audio_minutes: int = 0
    started_at: Optional[datetime] = None
    started_rome_date: Optional[date] = None
    dropped_rome_date: Optional[date] = None
    dropped_unlogged_pages: int = 0
    dropped_unlogged_audio_minutes: int = 0
    obtained_at: Optional[datetime] = None
    custom_poster_path: Optional[str] = None
    custom_backdrop_path: Optional[str] = None
    added_at: Optional[datetime] = None
    updated_at: Optional[datetime] = None


class BookSessionPageItem(ORMBaseModel):
    """Singola sessione di lettura dell'utente collegato."""

    id: int
    work_id: int
    edition_id: Optional[int] = None
    reading_log_id: Optional[int] = None
    cycle_number: int = 1
    segment_number: int = 1
    reading_format: Optional[str] = None
    input_unit: Optional[str] = None
    from_page: Optional[int] = None
    to_page: Optional[int] = None
    pages_read: int = 0
    from_percent: Optional[float] = None
    to_percent: Optional[float] = None
    percent_delta: Optional[float] = None
    from_minutes: Optional[int] = None
    to_minutes: Optional[int] = None
    audio_minutes_delta: Optional[int] = None
    duration_minutes: Optional[int] = None
    session_date: datetime
    session_rome_date: Optional[date] = None
    session_rome_hour: Optional[int] = None
    note: Optional[str] = None
    created_at: datetime


class BookSessionsPageResponse(BaseModel):
    """Risposta paginata a cursore keyset (`0 OFFSET`) per le sessioni di lettura."""

    work_id: int
    items: List[BookSessionPageItem] = Field(default_factory=list)
    next_cursor: Optional[str] = None
    has_more: bool = False
    cursor_reset: bool = False
    total_returned: int = 0


class BookLogDetailItem(BaseModel):
    """Lettura completata / rilettura / recensione personale dell'utente collegato (`private_notes` solo al proprietario)."""

    id: int
    work_id: int
    edition_id: Optional[int] = None
    cycle_number: int = 1
    reading_format: Optional[str] = None
    rating: Optional[float] = None
    notes: Optional[str] = None
    private_notes: Optional[str] = None
    review_visibility: str = "friends_only"
    started_rome_date: Optional[date] = None
    finished_rome_date: Optional[date] = None
    finished_year: Optional[int] = None
    finished_date_precision: str = "day"
    has_reading_sessions: bool = False
    residual_pages: int = 0
    residual_audio_minutes: int = 0
    created_at: datetime
    updated_at: datetime
    tags: List[TrackerReviewTagItem] = Field(default_factory=list)
    comments: List[FriendMediaCommentItem] = Field(default_factory=list)


class BookAbandonedAttemptItem(ORMBaseModel):
    """Tentativo abbandonato storicizzato su 'Ricomincia da capo'."""

    id: int
    work_id: int
    edition_id: Optional[int] = None
    cycle_number: int
    reading_format: str = "paper"
    started_rome_date: Optional[date] = None
    dropped_rome_date: Optional[date] = None
    stopped_page: int = 0
    stopped_percent: float = 0.0
    stopped_minutes: int = 0
    unlogged_pages: int = 0
    unlogged_audio_minutes: int = 0
    created_at: datetime


class BookQuoteDetailItem(ORMBaseModel):
    id: int
    work_id: int
    quote_text: str
    page_number: Optional[int] = None
    created_at: datetime


class BookOwnershipItem(ORMBaseModel):
    id: int
    book_work_id: int
    book_edition_id: Optional[int] = None
    owned_format: str
    copies_count: int = 1
    location_label: Optional[str] = None
    loaned_to: Optional[str] = None
    loaned_at: Optional[datetime] = None
    loan_notes: Optional[str] = None
    obtained_at: Optional[datetime] = None
    created_at: datetime


class BookSourceUsedItem(BaseModel):
    """Singola fonte dati usata per costruire o arricchire la scheda (esposta nell'icona ⓘ)."""

    source: str
    label: str
    url: Optional[str] = None


class BookWorkDetailResponse(BaseModel):
    """Scheda completa on-demand di un'Opera (`GET /trackers/books/{work_id}`)."""

    work_id: int
    requested_work_id: int
    redirected_from_work_id: Optional[int] = None

    canonical_title: str
    subtitle: Optional[str] = None
    original_title: Optional[str] = None
    authors: List[str] = Field(default_factory=list)
    overview: Optional[str] = None
    overview_source: Optional[str] = None
    google_overview_available: bool = False
    genres: Optional[str] = None
    first_published_year: Optional[int] = None
    italy_release_date: Optional[date] = None
    cover_url: Optional[str] = None
    cover_source: Optional[str] = None
    average_rating: Optional[float] = None
    average_rating_source: Optional[str] = None
    sources_used: List[BookSourceUsedItem] = Field(default_factory=list)
    enrichment_pending: bool = False

    editions: List[BookEditionDetailItem] = Field(default_factory=list)
    sagas: List[BookSummarySagaBrief] = Field(default_factory=list)

    # Dati personali ESCLUSIVI dell'utente collegato (vuoti se non in libreria)
    in_user_library: bool = False
    tracking: Optional[BookTrackingDetailState] = None
    logs: List[BookLogDetailItem] = Field(default_factory=list)
    abandoned_attempts: List[BookAbandonedAttemptItem] = Field(default_factory=list)
    quotes: List[BookQuoteDetailItem] = Field(default_factory=list)
    ownerships: List[BookOwnershipItem] = Field(default_factory=list)
    sessions_page: BookSessionsPageResponse


class BookGoogleOverviewResponse(BaseModel):
    """Trama Google Books on-demand (`GET /trackers/books/{work_id}/google-overview`, MAI salvata nel DB)."""

    work_id: int
    google_books_id: Optional[str] = None
    overview: Optional[str] = None
    attribution_label: Optional[str] = "Powered by Google"
    source_url: Optional[str] = None
    available: bool = False
    message: Optional[str] = None
