"""
Schemi Pydantic per la gestione Admin Libri (v15.10.0 Blocco 2B):
- Proposte di unione a cursore keyset (`0 OFFSET`)
- Anteprime unione/separazione con SOLI conteggi (mai testi personali o nomi liste private)
- Operazioni atomiche di unione, separazione e annullamento (MAI `reversal_snapshot` nelle API)
- Modifica `italy_release_date` comune e rimozione/aggiornamento contenuti per singola fonte.
"""
from __future__ import annotations

from datetime import date, datetime
from typing import List, Literal, Optional

from pydantic import BaseModel, Field

from backend.core.schemas import StrictBaseModel


class AdminBookWorkBrief(BaseModel):
    """Sintesi pubblica di catalogo di un'Opera (solo dati catalogo, mai testi personali)."""

    id: int
    canonical_title: str
    authors: List[str] = Field(default_factory=list)
    first_published_year: Optional[int] = None
    italy_release_date: Optional[date] = None
    default_cover_url: Optional[str] = None
    merged_into_work_id: Optional[int] = None
    saga_auto_link_blocked: bool = False
    editions_count: int = 0


class AdminBookMergeProposalItem(BaseModel):
    id: int
    left_work_id: int
    right_work_id: int
    match_reason: str
    status: str
    created_at: datetime
    resolved_at: Optional[datetime] = None
    resolved_by_user_id: Optional[int] = None
    left_work: Optional[AdminBookWorkBrief] = None
    right_work: Optional[AdminBookWorkBrief] = None


class AdminBookMergeProposalsPage(BaseModel):
    items: List[AdminBookMergeProposalItem] = Field(default_factory=list)
    next_cursor: Optional[str] = None
    has_more: bool = False
    total_pending: int = 0


class AdminBookImpactCounts(BaseModel):
    """SOLI conteggi aggregati per anteprima unione/separazione (zero testi personali o nomi liste)."""

    editions_count: int = 0
    users_affected: int = 0
    overlapping_users: int = 0
    active_reading_conflicts: int = 0
    logs_count: int = 0
    sessions_count: int = 0
    abandoned_attempts_count: int = 0
    quotes_count: int = 0
    list_items_count: int = 0
    ownerships_count: int = 0
    sagas_count: int = 0


class AdminBookMergePreviewResponse(BaseModel):
    source_work: AdminBookWorkBrief
    target_work: AdminBookWorkBrief
    counts: AdminBookImpactCounts


class AdminBookSplitPreviewResponse(BaseModel):
    source_work: AdminBookWorkBrief
    edition_ids: List[int] = Field(default_factory=list)
    remaining_editions_count: int = 0
    counts: AdminBookImpactCounts


class AdminBookMergeRequest(StrictBaseModel):
    source_work_id: int = Field(..., ge=1)
    target_work_id: int = Field(..., ge=1)


class AdminBookProposalApproveRequest(StrictBaseModel):
    target_work_id: Optional[int] = Field(default=None, ge=1)


class AdminBookSplitRequest(StrictBaseModel):
    source_work_id: int = Field(..., ge=1)
    edition_ids: List[int] = Field(..., min_length=1)
    new_canonical_title: Optional[str] = Field(default=None, max_length=300)


class AdminBookLedgerSummary(BaseModel):
    """Voce del registro unioni/separazioni: espone SOLO ID e conteggi, MAI `reversal_snapshot`."""

    id: int
    operation_type: str
    target_work_id: int
    source_work_id: Optional[int] = None
    affected_edition_ids: List[int] = Field(default_factory=list)
    performed_by_user_id: Optional[int] = None
    performed_at: datetime
    reverted_at: Optional[datetime] = None
    reverted_by_user_id: Optional[int] = None
    moved_trackings_count: int = 0
    moved_logs_count: int = 0
    moved_sessions_count: int = 0
    moved_abandoned_count: int = 0
    moved_quotes_count: int = 0
    moved_list_items_count: int = 0
    moved_ownerships_count: int = 0
    moved_sagas_count: int = 0


class AdminBookMergeLedgerPage(BaseModel):
    items: List[AdminBookLedgerSummary] = Field(default_factory=list)
    next_cursor: Optional[str] = None
    has_more: bool = False


class AdminBookMergeActionResponse(BaseModel):
    ledger_id: int
    operation_type: str
    source_work_id: Optional[int] = None
    target_work_id: int
    already_merged: bool = False
    already_reverted: bool = False
    counts: AdminBookImpactCounts


class AdminBookItalyReleaseDateUpdate(StrictBaseModel):
    italy_release_date: Optional[date] = None


class AdminBookSagaAutoLinkUpdate(StrictBaseModel):
    blocked: bool


class AdminBookPurgeSourceContentPreviewResponse(BaseModel):
    """Anteprima in sola lettura di `purge-source-content` con il numero di libri/edizioni coinvolti."""

    source: Literal["apple_books", "open_library"]
    action: Literal["clear", "update"] = "clear"
    work_id: Optional[int] = None
    target_overview: bool = True
    target_cover: bool = True
    works_overview_affected: int = 0
    works_cover_affected: int = 0
    editions_cover_affected: int = 0
    distinct_works_affected: int = 0
    preserves_user_custom_covers: bool = True
    preserves_manual_entries: bool = True


class AdminBookPurgeSourceContentRequest(StrictBaseModel):
    """
    Rimuove o aggiorna trama/copertina attribuite a una singola fonte esterna (`apple_books` | `open_library`).
    Richiede conferma esplicita (`confirm=True`) dopo l'anteprima e NON tocca mai dati manuali
    né copertine personalizzate scelte dagli utenti.
    """

    source: Literal["apple_books", "open_library"]
    action: Literal["clear", "update"] = "clear"
    confirm: bool = Field(..., description="Conferma esplicita obbligatoria dopo aver visto l'anteprima.")
    work_id: Optional[int] = Field(default=None, ge=1)
    target_overview: bool = True
    target_cover: bool = True
    new_overview: Optional[str] = None
    new_cover_url: Optional[str] = Field(default=None, max_length=500)


class AdminBookPurgeSourceContentResponse(BaseModel):
    source: str
    action: str
    works_overview_updated: int = 0
    works_cover_updated: int = 0
    editions_cover_updated: int = 0
    distinct_works_updated: int = 0
