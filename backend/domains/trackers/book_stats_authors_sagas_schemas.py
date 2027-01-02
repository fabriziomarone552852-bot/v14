"""
Schemi Pydantic per la scheda Statistiche Libri "Autori e saghe"
(`GET /trackers/books/stats/authors-sagas`, Blocco 7C-TER Parte 2).
"""
from __future__ import annotations

from datetime import date
from typing import List, Optional

from pydantic import BaseModel, Field


class BookAuthorStatItem(BaseModel):
    """Singolo autore nella classifica "I tuoi autori" (Top 10 per libri diversi finiti)."""

    author_key: str
    display_name: str
    photo_url: Optional[str] = None
    books_count: int = 0
    percentage: float = 0.0
    last_read_date: Optional[str] = None
    context_work_id: Optional[int] = None


class BookSagaStatItem(BaseModel):
    """Singola saga nella scheda "Le tue saghe" (In corso / Completate)."""

    saga_id: int
    name: str
    cover_url: Optional[str] = None
    read_volumes: int = 0
    total_volumes: Optional[int] = None
    total_reliable: bool = False
    percentage: Optional[float] = None
    is_completed: bool = False
    next_volume_title: Optional[str] = None
    next_volume_position: Optional[str] = None
    last_read_work_id: int
    last_read_date: Optional[str] = None


class BookAuthorsSagasStatsResponse(BaseModel):
    """Risposta `O(1)` per la scheda "Autori e saghe" (zero chiamate esterne)."""

    is_period_filtered: bool = False
    filter_start_date: Optional[date] = None
    filter_end_date: Optional[date] = None
    total_distinct_books_read: int = 0
    authors: List[BookAuthorStatItem] = Field(default_factory=list)
    in_progress_sagas: List[BookSagaStatItem] = Field(default_factory=list)
    completed_sagas: List[BookSagaStatItem] = Field(default_factory=list)
