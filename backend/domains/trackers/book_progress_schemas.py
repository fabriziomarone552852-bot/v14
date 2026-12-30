"""
Schemi Pydantic per progressi, cambio edizione, "L'ho letto", stati, correzioni ed eliminazioni
(v15.10.0 Blocco 4B).
"""
from __future__ import annotations

from datetime import date, datetime
from typing import Any, Dict, List, Literal, Optional

from pydantic import BaseModel, Field

from backend.core.schemas import StrictBaseModel
from backend.domains.trackers.book_read_schemas import (
    BookAbandonedAttemptItem,
    BookLogDetailItem,
    BookSessionPageItem,
    BookSummaryItem,
)

BookFormatLiteral = Literal["paper", "ebook", "audiobook"]
BookProgressUnitLiteral = Literal["pages", "percent", "minutes"]
BookStatusLiteral = Literal["to_read", "reading", "on_hold", "read", "dropped"]
BookPrecisionLiteral = Literal["day", "year", "unknown"]
BookVisibilityLiteral = Literal["private", "friends_only", "public"]


class BookProgressUpdateRequest(StrictBaseModel):
    """Aggiornamento posizione assoluta raggiunta (idempotente su doppio invio)."""

    unit: BookProgressUnitLiteral
    value: float = Field(..., ge=0.0)
    record_session: bool = True
    session_date: Optional[datetime] = None
    session_rome_date: Optional[date] = None
    started_rome_date: Optional[date] = None
    duration_minutes: Optional[int] = Field(default=None, ge=0)
    note: Optional[str] = Field(default=None, max_length=2000)
    total_pages_override: Optional[int] = Field(default=None, ge=1, le=50000)
    total_minutes_override: Optional[int] = Field(default=None, ge=1, le=500000)
    # Campi facoltativi per la rilevazione dei conflitti multi-dispositivo / coda offline (Blocco 6D, zero modifiche DB)
    client_base_updated_at: Optional[datetime] = None
    expected_cycle_number: Optional[int] = Field(default=None, ge=1)
    allow_stale_override: bool = False


class BookEditionSwitchPreviewResponse(BaseModel):
    """Anteprima cambio edizione a metà lettura (percentuale attuale e nuova posizione proposta)."""

    work_id: int
    redirected_from_work_id: Optional[int] = None
    from_edition_id: Optional[int] = None
    to_edition_id: int
    from_format: BookFormatLiteral
    to_format: BookFormatLiteral
    current_percent: float
    current_page: int
    current_minutes: int
    proposed_page: Optional[int] = None
    proposed_minutes: Optional[int] = None
    target_total_pages: Optional[int] = None
    target_total_minutes: Optional[int] = None


class BookEditionSwitchConfirmRequest(StrictBaseModel):
    """Conferma cambio edizione con posizione eventualmente corretta dall'utente."""

    to_edition_id: int = Field(..., ge=1)
    new_page: Optional[int] = Field(default=None, ge=0)
    new_minutes: Optional[int] = Field(default=None, ge=0)
    new_percent: Optional[float] = Field(default=None, ge=0.0, le=100.0)
    preferred_format: Optional[BookFormatLiteral] = None
    total_pages_override: Optional[int] = Field(default=None, ge=1, le=50000)
    total_minutes_override: Optional[int] = Field(default=None, ge=1, le=500000)


class BookReadCompleteRequest(StrictBaseModel):
    """Azione 'L'ho letto' (data completa, solo anno o sconosciuta; voto/recensione facoltativi)."""

    finished_date_precision: BookPrecisionLiteral = "day"
    finished_rome_date: Optional[date] = None
    finished_at: Optional[datetime] = None
    finished_year: Optional[int] = Field(default=None, ge=1900, le=2200)
    started_rome_date: Optional[date] = None
    rating: Optional[float] = Field(default=None, ge=1.0, le=10.0)
    notes: Optional[str] = Field(default=None, max_length=20000)
    private_notes: Optional[str] = Field(default=None, max_length=20000)
    review_visibility: BookVisibilityLiteral = "friends_only"
    as_reread: bool = False
    edition_id: Optional[int] = Field(default=None, ge=1)
    reading_format: Optional[BookFormatLiteral] = None
    tag_ids: Optional[List[int]] = None
    idempotency_key: Optional[str] = Field(default=None, max_length=120)


class BookTrackingPatchRequest(StrictBaseModel):
    """Modifica stato (eccetto 'read'), formato, totali personali, date o personalizzazioni."""

    status: Optional[BookStatusLiteral] = None
    preferred_format: Optional[BookFormatLiteral] = None
    edition_id: Optional[int] = Field(default=None, ge=1)
    total_pages_override: Optional[int] = Field(default=None, ge=1, le=50000)
    total_minutes_override: Optional[int] = Field(default=None, ge=1, le=500000)
    started_rome_date: Optional[date] = None
    dropped_rome_date: Optional[date] = None
    personal_italy_release_date: Optional[date] = None
    custom_poster_path: Optional[str] = Field(default=None, max_length=255)
    custom_backdrop_path: Optional[str] = Field(default=None, max_length=255)


class BookRestartOrRereadRequest(StrictBaseModel):
    """Payload per 'Ricomincia da capo' dopo abbandono o 'Avvia rilettura' dopo lettura finita."""

    started_rome_date: Optional[date] = None
    edition_id: Optional[int] = Field(default=None, ge=1)
    preferred_format: Optional[BookFormatLiteral] = None


class BookSessionUpdateRequest(StrictBaseModel):
    """Modifica di una sessione di lettura esistente (ricalcola il residuo senza spostare la posizione)."""

    pages_read: Optional[int] = Field(default=None, ge=0, le=50000)
    from_page: Optional[int] = Field(default=None, ge=0, le=50000)
    to_page: Optional[int] = Field(default=None, ge=0, le=50000)
    audio_minutes_delta: Optional[int] = Field(default=None, ge=0, le=500000)
    from_minutes: Optional[int] = Field(default=None, ge=0, le=500000)
    to_minutes: Optional[int] = Field(default=None, ge=0, le=500000)
    from_percent: Optional[float] = Field(default=None, ge=0.0, le=100.0)
    to_percent: Optional[float] = Field(default=None, ge=0.0, le=100.0)
    session_date: Optional[datetime] = None
    session_rome_date: Optional[date] = None
    duration_minutes: Optional[int] = Field(default=None, ge=0, le=50000)
    note: Optional[str] = Field(default=None, max_length=2000)


class BookLogUpdateRequest(StrictBaseModel):
    """Modifica di una lettura finita (date, precisione, voto, recensione, note private, visibilità)."""

    finished_date_precision: Optional[BookPrecisionLiteral] = None
    finished_rome_date: Optional[date] = None
    finished_year: Optional[int] = Field(default=None, ge=1900, le=2200)
    started_rome_date: Optional[date] = None
    rating: Optional[float] = Field(default=None, ge=1.0, le=10.0)
    notes: Optional[str] = Field(default=None, max_length=20000)
    private_notes: Optional[str] = Field(default=None, max_length=20000)
    review_visibility: Optional[BookVisibilityLiteral] = None
    reading_format: Optional[BookFormatLiteral] = None
    edition_id: Optional[int] = Field(default=None, ge=1)
    tag_ids: Optional[List[int]] = None


class BookLogRecalculateRequest(StrictBaseModel):
    """Azione esplicita di ricalcolo del residuo di una lettura completata dopo l'aggiunta del totale."""

    total_pages: Optional[int] = Field(default=None, ge=1, le=50000)
    total_minutes: Optional[int] = Field(default=None, ge=1, le=500000)


class BookSessionCorrectionSuggestion(BaseModel):
    """Proposta facoltativa quando la posizione viene corretta sotto le pagine/minuti già registrati."""

    session_id: int
    session_rome_date: Optional[date] = None
    current_from_page: Optional[int] = None
    current_to_page: Optional[int] = None
    current_pages_read: int = 0
    proposed_to_page: Optional[int] = None
    proposed_pages_read: Optional[int] = None
    current_from_minutes: Optional[int] = None
    current_to_minutes: Optional[int] = None
    current_audio_minutes_delta: int = 0
    proposed_to_minutes: Optional[int] = None
    proposed_audio_minutes_delta: Optional[int] = None
    current_to_percent: Optional[float] = None
    proposed_to_percent: Optional[float] = None
    message: str


class BookLogDeletePreviewResponse(BaseModel):
    """Anteprima eliminazione lettura (distingue ciclo corrente da ciclo vecchio)."""

    log_id: int
    work_id: int
    cycle_number: int
    is_current_cycle: bool
    will_reopen_to_reading: bool
    resulting_status: Optional[BookStatusLiteral] = None
    sessions_to_delete_count: int
    requires_confirmation: bool


class BookRemovePreviewResponse(BaseModel):
    """Anteprima rimozione libro dalla libreria con conteggi esatti e opzione 'Elimina anche tutto lo storico'."""

    work_id: int
    redirected_from_work_id: Optional[int] = None
    logs_count: int
    review_comments_count: int = 0
    review_tags_count: int = 0
    sessions_count: int
    quotes_count: int
    abandoned_attempts_count: int
    ownerships_count: int
    lists_count: int
    requires_confirmation: bool
    will_remove_description: str
    will_preserve_description: str
    purge_history_description: str
    lists_preserved_notice: str


class BookMutationResponse(BaseModel):
    """Risposta canonica 0-GET per tutte le mutazioni del Blocco 4B (punto `stats_delta` pronto per Blocco 5)."""

    work_id: int
    redirected_from_work_id: Optional[int] = None
    summary_item: Optional[BookSummaryItem] = None
    session: Optional[BookSessionPageItem] = None
    log: Optional[BookLogDetailItem] = None
    abandoned_attempt: Optional[BookAbandonedAttemptItem] = None
    stats_delta: Optional[Dict[str, Any]] = None

    changed: bool = True
    suggest_mark_as_read: bool = False
    missing_total_pages: bool = False
    missing_total_minutes: bool = False
    proposed_started_rome_date: Optional[date] = None
    correction_only_applied: bool = False
    position_below_logged_sessions: bool = False
    suggested_session_correction: Optional[BookSessionCorrectionSuggestion] = None
    position_mismatch: bool = False
    position_mismatch_detail: Optional[str] = None
    idempotent_replay: bool = False
    reopened_to_reading: bool = False
    deleted_sessions_count: int = 0
    removed_from_library: bool = False
    purged_history: bool = False
    purged_counts: Optional[Dict[str, int]] = None
    preserved_counts: Optional[Dict[str, int]] = None
    lists_preserved_notice: Optional[str] = None
