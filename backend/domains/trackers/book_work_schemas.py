"""
Schemi Pydantic dedicati al modello Opera + Edizioni (v15.10.0 Blocco 2A):
- raggruppamento visivo e candidati catalogo locale nella ricerca
- anteprima in sola lettura (`GET /trackers/books/preview`)
- aggiunta / creazione manuale su `book_works` + `book_editions` + `user_book_tracking`
"""
from __future__ import annotations

from datetime import date, datetime
from typing import Dict, List, Optional

from pydantic import BaseModel, Field, field_validator

from backend.core.schemas import ORMBaseModel, StrictBaseModel

VALID_WORK_STATUSES = {"to_read", "reading", "read", "on_hold", "dropped"}
VALID_WORK_FORMATS = {"paper", "ebook", "audiobook"}
VALID_BINDING_DETAILS = {"paperback", "hardcover"}
_LEGACY_FORMAT_MAP: Dict[str, str] = {
    "paperback": "paper",
    "hardcover": "paper",
    "paper": "paper",
    "ebook": "ebook",
    "audiobook": "audiobook",
}


def normalize_book_format_input(value: Optional[str]) -> Optional[str]:
    """Normalizza i 3 formati operativi (`paper`, `ebook`, `audiobook`), accettando alias legacy."""
    if value is None or value == "":
        return None
    lowered = value.strip().lower()
    mapped = _LEGACY_FORMAT_MAP.get(lowered)
    if mapped is None:
        raise ValueError("Formato non valido. Valori ammessi: paper, ebook, audiobook.")
    return mapped


class BookCandidateWorkSummary(BaseModel):
    """Sintesi leggera di un'Opera già presente in Vita con stesso Titolo + Autore."""

    work_id: int
    canonical_title: str
    authors: List[str] = Field(default_factory=list)
    first_published_year: Optional[int] = None
    cover_url: Optional[str] = None
    editions_count: int = 0
    in_vita_badge: str = "Già presente in Vita"


class BookSearchVisualGroup(BaseModel):
    """
    Gruppo SOLO VISIVO di risultati con stesso `(titolo normalizzato, autore principale)`.
    Non effettua mai unione automatica: espone per prima l'eventuale Opera già in Vita.
    """

    group_key: str
    display_title: str
    display_authors: List[str] = Field(default_factory=list)
    existing_vita_work_id: Optional[int] = None
    in_vita_badge: Optional[str] = None
    items: List[Dict[str, object]] = Field(default_factory=list)


class BookPreviewResponse(BaseModel):
    """Anteprima completa in sola lettura di un libro (zero scritture sul DB)."""

    title: str
    subtitle: Optional[str] = None
    original_title: Optional[str] = None
    authors: List[str] = Field(default_factory=list)
    source: str
    source_url: Optional[str] = None
    attribution_label: Optional[str] = None
    overview: Optional[str] = None
    overview_source: Optional[str] = None
    google_overview_deferred: bool = False
    publisher: Optional[str] = None
    published_date: Optional[str] = None
    italy_release_date: Optional[date] = None
    first_published_year: Optional[int] = None
    published_year: Optional[int] = None
    page_count: Optional[int] = None
    language: Optional[str] = None
    genres: Optional[str] = None
    format: str = "paper"
    isbn_10: Optional[str] = None
    isbn_13: Optional[str] = None
    apple_track_id: Optional[str] = None
    google_books_id: Optional[str] = None
    openlibrary_work_id: Optional[str] = None
    openlibrary_edition_key: Optional[str] = None
    openlibrary_cover_id: Optional[int] = None
    resolved_cover_url: Optional[str] = None
    resolved_cover_source: Optional[str] = None
    sources_used: List[Dict[str, Optional[str]]] = Field(default_factory=list)
    existing_work_id: Optional[int] = None
    existing_edition_id: Optional[int] = None
    already_in_vita: bool = False
    candidate_existing_works: List[BookCandidateWorkSummary] = Field(default_factory=list)
    can_create_manual: bool = True


class BookPreviewRecommendationsRequest(BaseModel):
    """Richiesta consigliati in anteprima (sola lettura, zero scritture nel DB)."""

    title: str = Field(..., min_length=1, max_length=300)
    original_title: Optional[str] = Field(default=None, max_length=300)
    authors: List[str] = Field(default_factory=list)
    genres: Optional[str] = Field(default=None, max_length=255)
    isbn_13: Optional[str] = Field(default=None, max_length=20)
    openlibrary_work_id: Optional[str] = Field(default=None, max_length=64)
    limit: int = Field(default=6, ge=1, le=20)


class BookWorkExternalInput(BaseModel):
    """Metadati di un'edizione proveniente da Apple Books IT, Google Books, Open Library o manuale."""

    source: str = "apple_books"
    source_url: Optional[str] = None
    apple_track_id: Optional[str] = None
    google_books_id: Optional[str] = None
    openlibrary_work_id: Optional[str] = None
    openlibrary_edition_key: Optional[str] = None
    openlibrary_cover_id: Optional[int] = None
    goodreads_book_id: Optional[str] = None
    storygraph_book_uid: Optional[str] = None
    isbn_10: Optional[str] = None
    isbn_13: Optional[str] = None

    title: str = Field(..., min_length=1)
    subtitle: Optional[str] = None
    original_title: Optional[str] = None
    authors: List[str] = Field(default_factory=list)
    overview: Optional[str] = None
    publisher: Optional[str] = None
    published_date: Optional[str] = None
    italy_release_date: Optional[date] = None
    published_year: Optional[int] = None
    page_count: Optional[int] = Field(default=None, ge=1)
    audio_duration_minutes: Optional[int] = Field(default=None, ge=1)
    language: Optional[str] = None
    genres: Optional[str] = None
    format: str = "paper"
    binding_detail: Optional[str] = None
    cover_url: Optional[str] = None
    cover_source: Optional[str] = None
    fallback_cover_url: Optional[str] = None
    fallback_cover_source: Optional[str] = None
    fallback_overview: Optional[str] = None
    fallback_overview_source: Optional[str] = None
    average_rating: Optional[float] = None

    @field_validator("format")
    @classmethod
    def validate_format(cls, value: str) -> str:
        normalized = normalize_book_format_input(value)
        return normalized or "paper"

    @field_validator("binding_detail")
    @classmethod
    def validate_binding(cls, value: Optional[str]) -> Optional[str]:
        if value is not None and value != "" and value not in VALID_BINDING_DETAILS:
            raise ValueError("Rilegatura non valida. Valori ammessi: paperback, hardcover.")
        return value or None


class BookWorkAddRequest(StrictBaseModel):
    """
    Aggiunta di un libro nel modello Opera + Edizioni:
    - se `existing_work_id` è valorizzato: collega l'edizione/tracking a quell'Opera scelta dall'utente;
    - se `force_new_work=True`: crea una nuova Opera distinta (e una proposta Admin se esiste omonimo stesso autore);
    - se ISBN o ID fonte corrispondono già a un'edizione: riusa l'edizione senza creare doppioni (mai 500).
    """

    existing_work_id: Optional[int] = None
    existing_edition_id: Optional[int] = None
    force_new_work: bool = False
    external_data: Optional[BookWorkExternalInput] = None
    status: str = Field(default="to_read")
    preferred_format: Optional[str] = None
    total_pages_override: Optional[int] = Field(default=None, ge=1)
    total_minutes_override: Optional[int] = Field(default=None, ge=1)
    obtained_at: Optional[datetime] = None
    is_obtained: Optional[bool] = None

    @field_validator("status")
    @classmethod
    def validate_status(cls, value: str) -> str:
        if value not in VALID_WORK_STATUSES:
            raise ValueError(f"Stato non valido. Valori ammessi: {sorted(VALID_WORK_STATUSES)}")
        return value

    @field_validator("preferred_format")
    @classmethod
    def validate_pref_format(cls, value: Optional[str]) -> Optional[str]:
        return normalize_book_format_input(value)


class BookWorkManualCreateRequest(StrictBaseModel):
    """Inserimento manuale di un libro non trovato nelle fonti esterne."""

    title: str = Field(..., min_length=1, max_length=300)
    subtitle: Optional[str] = Field(default=None, max_length=300)
    authors: List[str] = Field(default_factory=list)
    overview: Optional[str] = None
    publisher: Optional[str] = Field(default=None, max_length=255)
    published_date: Optional[str] = Field(default=None, max_length=32)
    published_year: Optional[int] = Field(default=None, ge=1000, le=2100)
    page_count: Optional[int] = Field(default=None, ge=1)
    audio_duration_minutes: Optional[int] = Field(default=None, ge=1)
    isbn_10: Optional[str] = Field(default=None, max_length=32)
    isbn_13: Optional[str] = Field(default=None, max_length=32)
    language: Optional[str] = Field(default="it", max_length=16)
    genres: Optional[str] = Field(default=None, max_length=255)
    format: str = Field(default="paper")
    binding_detail: Optional[str] = None
    cover_url: Optional[str] = Field(default=None, max_length=500)
    status: str = Field(default="to_read")
    existing_work_id: Optional[int] = None
    force_new_work: bool = False

    @field_validator("status")
    @classmethod
    def validate_status(cls, value: str) -> str:
        if value not in VALID_WORK_STATUSES:
            raise ValueError(f"Stato non valido. Valori ammessi: {sorted(VALID_WORK_STATUSES)}")
        return value

    @field_validator("format")
    @classmethod
    def validate_format(cls, value: str) -> str:
        return normalize_book_format_input(value) or "paper"

    @field_validator("binding_detail")
    @classmethod
    def validate_binding(cls, value: Optional[str]) -> Optional[str]:
        if value is not None and value != "" and value not in VALID_BINDING_DETAILS:
            raise ValueError("Rilegatura non valida. Valori ammessi: paperback, hardcover.")
        return value or None


class BookWorkEditionCreateRequest(StrictBaseModel):
    """Aggiunta di una nuova edizione concreta a un'Opera esistente (senza alterare lo stato di lettura)."""

    title: Optional[str] = Field(default=None, max_length=300)
    publisher: Optional[str] = Field(default=None, max_length=255)
    published_year: Optional[int] = Field(default=None, ge=1000, le=2100)
    language: Optional[str] = Field(default="it", max_length=16)
    format: str = Field(default="paper")
    binding_detail: Optional[str] = None
    page_count: Optional[int] = Field(default=None, ge=1)
    audio_duration_minutes: Optional[int] = Field(default=None, ge=1)
    isbn_10: Optional[str] = Field(default=None, max_length=32)
    isbn_13: Optional[str] = Field(default=None, max_length=32)

    @field_validator("format")
    @classmethod
    def validate_format(cls, value: str) -> str:
        return normalize_book_format_input(value) or "paper"

    @field_validator("binding_detail")
    @classmethod
    def validate_binding(cls, value: Optional[str]) -> Optional[str]:
        if value is not None and value != "" and value not in VALID_BINDING_DETAILS:
            raise ValueError("Rilegatura non valida. Valori ammessi: paperback, hardcover.")
        return value or None


class BookWorkIngestResponse(ORMBaseModel):
    """Risposta canonica della creazione/aggiunta Opera + Edizione + Tracking utente."""

    work_id: int
    edition_id: Optional[int] = None
    tracking_id: int
    canonical_title: str
    authors: List[str] = Field(default_factory=list)
    status: str
    preferred_format: Optional[str] = None
    isbn_13: Optional[str] = None
    isbn_10: Optional[str] = None
    resolved_cover_url: Optional[str] = None
    resolved_cover_source: Optional[str] = None
    reused_existing_work: bool = False
    reused_existing_edition: bool = False
    merge_proposal_created: bool = False
    merge_proposal_reason: Optional[str] = None
    current_cycle_number: int = 1
    previously_read: bool = False
    previous_reads_count: int = 0
    previously_read_notice: Optional[str] = None
