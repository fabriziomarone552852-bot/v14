"""
Schemi Pydantic per il Blocco 4C-1:
- Possesso "Ce l'ho" multi-formato (`paper`, `ebook`, `audiobook`, numero copie, edizione facoltativa)
- Saghe N:M (posizioni decimali `1.5`, prossimo volume, volumi abbandonati, volumi mancanti certi)
- Citazioni Libri a cursore keyset (`0 OFFSET`) e risposta leggera per la Citazione del Giorno.
"""
from __future__ import annotations

from datetime import date, datetime
from decimal import Decimal
from typing import Any, Dict, List, Literal, Optional

from pydantic import BaseModel, Field

from backend.core.schemas import StrictBaseModel
from backend.domains.trackers.book_read_schemas import (
    BookOwnershipItem,
    BookSummaryItem,
)
from backend.domains.trackers.schemas import TrackerReviewTagItem

BookOwnedFormatLiteral = Literal["paper", "ebook", "audiobook"]


# ============================================================================
# A) POSSESSO "CE L'HO"
# ============================================================================

class BookOwnershipUpsertRequest(StrictBaseModel):
    """Aggiunge o aggiorna un formato posseduto per un libro in libreria (prestiti/scaffali esclusi)."""

    owned_format: BookOwnedFormatLiteral
    copies_count: int = Field(default=1, ge=1, le=99)
    book_edition_id: Optional[int] = Field(default=None, ge=1)


class BookOwnershipMutationResponse(BaseModel):
    """Risposta canonica 0-GET per le azioni su 'Ce l'ho'."""

    work_id: int
    redirected_from_work_id: Optional[int] = None
    ownerships: List[BookOwnershipItem] = Field(default_factory=list)
    owned_formats: List[str] = Field(default_factory=list)
    is_obtained: bool = False
    summary_item: Optional[BookSummaryItem] = None
    stats_delta: Optional[Dict[str, Any]] = None
    changed: bool = True


# ============================================================================
# B) SAGHE
# ============================================================================

class BookSagaCreateRequest(StrictBaseModel):
    """Creazione saga (aperta a tutti gli utenti; stesso nome normalizzato -> propone l'esistente)."""

    name: str = Field(..., min_length=1, max_length=255)
    description: Optional[str] = Field(default=None, max_length=4000)
    total_planned_volumes: Optional[int] = Field(default=None, ge=1, le=500)
    force_use_existing: bool = False


class BookSagaUpdateRequest(StrictBaseModel):
    """Modifica saga (riservata agli Admin `require_superuser`)."""

    name: Optional[str] = Field(default=None, min_length=1, max_length=255)
    description: Optional[str] = Field(default=None, max_length=4000)
    total_planned_volumes: Optional[int] = Field(default=None, ge=1, le=500)


class BookSagaLinkWorkRequest(StrictBaseModel):
    """Collega un libro a una saga con posizione facoltativa anche decimale (es. `1.5`)."""

    work_id: int = Field(..., ge=1)
    position: Optional[Decimal] = Field(default=None, ge=Decimal("0"), le=Decimal("9999.99"))
    position_label: Optional[str] = Field(default=None, max_length=32)


class BookSagaWorkItem(BaseModel):
    """Singolo libro all'interno di una saga con lo stato personale del solo utente collegato."""

    work_id: int
    canonical_title: str
    authors: List[str] = Field(default_factory=list)
    cover_url: Optional[str] = None
    position: Optional[str] = None
    position_numeric: Optional[float] = None
    position_label: Optional[str] = None
    in_user_library: bool = False
    user_status: Optional[str] = None
    is_read: bool = False
    is_reading: bool = False
    is_abandoned: bool = False
    owned_formats: List[str] = Field(default_factory=list)
    is_obtained: bool = False


class BookSagaNextVolumeInfo(BaseModel):
    """Indicazione chiara del prossimo volume da leggere o di un volume abbandonato nella saga."""

    work_id: int
    canonical_title: str
    position: Optional[str] = None
    user_status: Optional[str] = None
    status_label: str
    display_label: Optional[str] = None
    is_reading: bool = False
    is_abandoned: bool = False


class BookSagaSummaryItem(BaseModel):
    """Riepilogo saga personalizzato per l'utente collegato."""

    saga_id: int
    name: str
    description: Optional[str] = None
    total_planned_volumes: Optional[int] = None
    known_works_count: int = 0
    read_count: int = 0
    reading_count: int = 0
    abandoned_count: int = 0
    owned_count: int = 0
    # `None` se `total_planned_volumes` non è noto (mai dichiarare completa una saga senza totale previsto!)
    is_complete: Optional[bool] = None
    next_volume: Optional[BookSagaNextVolumeInfo] = None
    # Valorizzato quando `next_volume` è abbandonato: indica il volume successivo leggibile (es. "Prossimo possibile: 2")
    next_readable_volume: Optional[BookSagaNextVolumeInfo] = None
    abandoned_volumes: List[BookSagaNextVolumeInfo] = Field(default_factory=list)
    # Solo numeri interi certi (buchi nella numerazione o fino a `total_planned_volumes`), mai titoli inventati
    missing_volumes: List[int] = Field(default_factory=list)
    works: List[BookSagaWorkItem] = Field(default_factory=list)


class BookSagaDeletePreviewResponse(BaseModel):
    """Anteprima eliminazione saga (solo Admin): indica quanti libri sono collegati."""

    saga_id: int
    saga_name: str
    linked_works_count: int


class BookSagaMutationResponse(BaseModel):
    """Risposta canonica 0-GET per creazione/collegamento/modifica/eliminazione saga."""

    saga: Optional[BookSagaSummaryItem] = None
    reused_existing: bool = False
    work_id: Optional[int] = None
    redirected_from_work_id: Optional[int] = None
    summary_item: Optional[BookSummaryItem] = None
    deleted_saga_id: Optional[int] = None
    unlinked_works_count: int = 0
    stats_delta: Optional[Dict[str, Any]] = None


# ============================================================================
# C) CITAZIONI LIBRI (A CURSORE + CITAZIONE DEL GIORNO)
# ============================================================================

class BookQuoteCreateRequest(StrictBaseModel):
    """Crea una citazione personale per un libro (visibilità privata al solo proprietario)."""

    quote_text: str = Field(..., min_length=1, max_length=10000)
    page_number: Optional[int] = Field(default=None, ge=1, le=50000)


class BookQuoteUpdateRequest(StrictBaseModel):
    """Modifica una propria citazione esistente."""

    quote_text: Optional[str] = Field(default=None, min_length=1, max_length=10000)
    page_number: Optional[int] = Field(default=None, ge=1, le=50000)


class BookQuoteFeedItem(BaseModel):
    """Citazione personale con metadati minimi dell'Opera per elenco e Citazione del Giorno."""

    id: int
    work_id: int
    book_title: str
    authors: List[str] = Field(default_factory=list)
    cover_url: Optional[str] = None
    quote_text: str
    page_number: Optional[int] = None
    created_at: datetime
    updated_at: Optional[datetime] = None


class BookQuotesCursorPageResponse(BaseModel):
    """Elenco citazioni paginato a cursore keyset (`0 OFFSET`, solo utente collegato)."""

    items: List[BookQuoteFeedItem] = Field(default_factory=list)
    next_cursor: Optional[str] = None
    has_more: bool = False
    cursor_reset: bool = False
    total_returned: int = 0


class BookDailyQuoteResponse(BaseModel):
    """Risposta leggera `O(1)` per il widget 'Citazione del giorno'."""

    quote: Optional[BookQuoteFeedItem] = None
    rome_date: date
    total_quotes: int = 0


class BookQuoteMutationResponse(BaseModel):
    """Risposta canonica 0-GET per aggiunta/modifica/eliminazione citazione."""

    work_id: int
    redirected_from_work_id: Optional[int] = None
    quote: Optional[BookQuoteFeedItem] = None
    deleted_quote_id: Optional[int] = None
    summary_item: Optional[BookSummaryItem] = None
    stats_delta: Optional[Dict[str, Any]] = None


# ============================================================================
# D) RECENSIONI DEGLI AMICI (BLOCCO 4C-2A)
# ============================================================================

class FriendBookReviewCommentItem(BaseModel):
    """Commento sotto una recensione libro visibile agli amici."""

    id: str
    author_id: str
    author_name: str
    author_avatar: Optional[str] = None
    text: str
    created_at: str


class FriendBookReviewItem(BaseModel):
    """
    Scheda recensione di un amico accettato su un'Opera.
    `private_notes` è intenzionalmente ASSENTE dallo schema.
    """

    id: int
    work_id: int
    friend_id: int
    friend_name: str
    friend_avatar: Optional[str] = None
    status: str
    format: Optional[str] = None
    reads_count: int = 0
    rating: Optional[float] = None
    notes: Optional[str] = None
    review_visibility: str = "friends_only"
    finished_rome_date: Optional[date] = None
    finished_year: Optional[int] = None
    updated_at: str = ""
    comments: List[FriendBookReviewCommentItem] = Field(default_factory=list)
    comments_count: int = 0
    tags: List[TrackerReviewTagItem] = Field(default_factory=list)
