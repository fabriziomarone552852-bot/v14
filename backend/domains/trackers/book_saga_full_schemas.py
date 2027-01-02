"""Schemi Pydantic per la Saga completa Libri (Blocco 7B-3-BIS Punto 3)."""
from __future__ import annotations

from typing import List, Optional

from pydantic import BaseModel, Field


class BookSagaFullVolumeItem(BaseModel):
    """Singolo volume della saga completa (sia già in Vita sia esterno in anteprima)."""

    item_key: str
    wikidata_qid: Optional[str] = None
    work_id: Optional[int] = None
    title: str
    original_title: Optional[str] = None
    authors: List[str] = Field(default_factory=list)
    position: Optional[str] = None
    published_year: Optional[int] = None
    is_unreleased: bool = False
    is_novella_or_prologue: bool = False
    cover_url: Optional[str] = None
    cover_source: Optional[str] = None
    isbn_13: Optional[str] = None
    apple_track_id: Optional[str] = None
    openlibrary_work_id: Optional[str] = None
    source: str = "wikidata"
    source_url: Optional[str] = None
    in_user_library: bool = False
    user_status: Optional[str] = None
    is_read: bool = False
    is_reading: bool = False
    is_abandoned: bool = False
    is_current: bool = False


class BookSagaFullItem(BaseModel):
    """Una saga completa con tutti i volumi conosciuti e il riepilogo avanzamento utente."""

    saga_id: Optional[int] = None
    saga_qid: Optional[str] = None
    name: str
    source_url: Optional[str] = None
    order_is_uncertain: bool = False
    source_unavailable: bool = False
    total_reliable: bool = False
    total_volumes: int = 0
    read_count: int = 0
    in_library_count: int = 0
    volumes: List[BookSagaFullVolumeItem] = Field(default_factory=list)


class BookSagaFullResponse(BaseModel):
    """Risposta completa per la tab Saga (supporta sia libri in libreria sia anteprima)."""

    sagas: List[BookSagaFullItem] = Field(default_factory=list)
    source_unavailable: bool = False
