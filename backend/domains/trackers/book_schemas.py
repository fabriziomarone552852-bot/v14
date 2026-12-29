"""
Schemi Pydantic di ricerca unificata Libri (`BookSearchResult` e `BookPaginatedSearch`).

Nel Blocco 5 sono stati rimossi tutti i vecchi schemi legacy basati su `book_catalog` / `book_id`
(`BookResponse`, `BookDashboardStats`, `BookFullStats`, `UserBookLogResponse`, ecc.),
ormai sostituiti da `book_read_schemas.py`, `book_progress_schemas.py`, `book_social_schemas.py`
e `book_stats_schemas.py`.
"""
from __future__ import annotations

from datetime import date
from typing import Any, Dict, List, Optional

from pydantic import BaseModel, Field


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


class BookPaginatedSearch(BaseModel):
    """Risposta paginata della ricerca Libri con gruppi visivi e stato fonti."""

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
