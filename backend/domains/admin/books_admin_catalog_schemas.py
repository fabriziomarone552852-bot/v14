"""
Schemi Pydantic per la gestione Admin completa Libri (Blocco 7C):
- Conteggi panoramica Admin (proposte pendenti, opere, saghe)
- Catalogo Opere & Edizioni (solo metadati catalogo + conteggi aggregati utenti/letture, zero testi personali)
- Modifica Opera / Edizione con blocco campi (`admin_locked_fields`) e gestione conflitto ISBN (`409`)
- Gestione Saghe Admin (rinomina, nascondi/ripristina volume, aggiungi volume, cambia numero, unisci saghe, collega/scollega).
"""
from __future__ import annotations

from datetime import date, datetime
from typing import Dict, List, Literal, Optional

from pydantic import BaseModel, Field

from backend.core.schemas import StrictBaseModel


class AdminBooksOverviewCountsResponse(BaseModel):
    pending_proposals_count: int = 0
    works_count: int = 0
    sagas_count: int = 0


class AdminBookEditionItem(BaseModel):
    id: int
    work_id: int
    title: str
    subtitle: Optional[str] = None
    publisher: Optional[str] = None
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
    is_default_italian: bool = False
    admin_locked_fields: List[str] = Field(default_factory=list)
    users_count: int = 0
    logs_count: int = 0


class AdminBookSagaLinkBrief(BaseModel):
    saga_id: int
    saga_name: str
    position: Optional[str] = None


class AdminBookWorkDetailItem(BaseModel):
    id: int
    canonical_title: str
    original_title: Optional[str] = None
    authors: List[str] = Field(default_factory=list)
    overview: Optional[str] = None
    overview_source: Optional[str] = None
    genres: Optional[str] = None
    first_published_year: Optional[int] = None
    italy_release_date: Optional[date] = None
    default_cover_url: Optional[str] = None
    cover_source: Optional[str] = None
    merged_into_work_id: Optional[int] = None
    saga_auto_link_blocked: bool = False
    admin_locked_fields: List[str] = Field(default_factory=list)
    editions_count: int = 0
    users_count: int = 0
    logs_count: int = 0
    sagas: List[AdminBookSagaLinkBrief] = Field(default_factory=list)
    editions: List[AdminBookEditionItem] = Field(default_factory=list)


class AdminBookWorksPageResponse(BaseModel):
    items: List[AdminBookWorkDetailItem] = Field(default_factory=list)
    next_cursor: Optional[str] = None
    has_more: bool = False
    total_count: int = 0


class AdminBookWorkUpdateRequest(StrictBaseModel):
    canonical_title: Optional[str] = Field(default=None, min_length=1, max_length=300)
    original_title: Optional[str] = Field(default=None, max_length=300)
    authors: Optional[List[str]] = None
    overview: Optional[str] = None
    genres: Optional[str] = Field(default=None, max_length=255)
    first_published_year: Optional[int] = Field(default=None, ge=1000, le=2200)
    italy_release_date: Optional[date] = None
    default_cover_url: Optional[str] = Field(default=None, max_length=500)


class AdminBookEditionUpdateRequest(StrictBaseModel):
    title: Optional[str] = Field(default=None, min_length=1, max_length=300)
    publisher: Optional[str] = Field(default=None, max_length=255)
    language: Optional[str] = Field(default=None, max_length=16)
    format: Optional[Literal["paper", "ebook", "audiobook"]] = None
    binding_detail: Optional[str] = Field(default=None, max_length=30)
    isbn_13: Optional[str] = Field(default=None, max_length=32)
    isbn_10: Optional[str] = Field(default=None, max_length=20)
    page_count: Optional[int] = Field(default=None, ge=1, le=50000)
    audio_duration_minutes: Optional[int] = Field(default=None, ge=1, le=500000)
    published_year: Optional[int] = Field(default=None, ge=1000, le=2200)
    cover_url: Optional[str] = Field(default=None, max_length=500)


class AdminSagaAddedVolumeInput(StrictBaseModel):
    key: Optional[str] = Field(default=None, max_length=120)
    work_id: Optional[int] = Field(default=None, ge=1)
    title: str = Field(..., min_length=1, max_length=300)
    authors: List[str] = Field(default_factory=list)
    position: Optional[str] = Field(default=None, max_length=32)
    published_year: Optional[int] = Field(default=None, ge=1000, le=2200)


class AdminSagaVolumeView(BaseModel):
    item_key: str
    wikidata_qid: Optional[str] = None
    work_id: Optional[int] = None
    title: str
    authors: List[str] = Field(default_factory=list)
    position: Optional[str] = None
    base_position: Optional[str] = None
    published_year: Optional[int] = None
    cover_url: Optional[str] = None
    origin: Literal["wikidata", "catalog", "manual_override"] = "catalog"
    is_hidden: bool = False
    is_manual_added: bool = False


class AdminBookSagaSummaryItem(BaseModel):
    id: int
    name: str
    source: str = "manual"
    external_saga_key: Optional[str] = None
    works_count: int = 0
    hidden_count: int = 0
    added_count: int = 0
    updated_at: Optional[datetime] = None


class AdminBookSagaDetailResponse(BaseModel):
    id: int
    name: str
    source: str = "manual"
    external_saga_key: Optional[str] = None
    admin_overrides: Dict[str, object] = Field(default_factory=dict)
    volumes: List[AdminSagaVolumeView] = Field(default_factory=list)
    linked_works: List[AdminBookWorkDetailItem] = Field(default_factory=list)


class AdminBookSagaUpdateRequest(StrictBaseModel):
    name: Optional[str] = Field(default=None, min_length=1, max_length=255)
    hide_keys: Optional[List[str]] = None
    restore_keys: Optional[List[str]] = None
    position_overrides: Optional[Dict[str, Optional[str]]] = None
    add_volume: Optional[AdminSagaAddedVolumeInput] = None
    remove_added_key: Optional[str] = Field(default=None, max_length=120)
    link_work_id: Optional[int] = Field(default=None, ge=1)
    link_position: Optional[str] = Field(default=None, max_length=32)
    unlink_work_id: Optional[int] = Field(default=None, ge=1)


class AdminBookSagaMergeRequest(StrictBaseModel):
    source_saga_id: int = Field(..., ge=1)
