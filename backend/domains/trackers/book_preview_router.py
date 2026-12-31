"""
Rotte statiche di anteprima completa in sola lettura (`/preview` e `/preview-recommendations`).
Dichiarate PRIMA di `/{work_id}` in `book_router.py`. Zero scritture DB; `Cache-Control: no-store`
per i contenuti live Google Books e per i consigliati in anteprima.
"""
from __future__ import annotations

from typing import Optional

from fastapi import APIRouter, Depends, Query, Response

from backend.core.deps import get_current_app_user
from backend.domains.trackers import book_recs_service as work_recs_service
from backend.domains.trackers import book_search_service as search_service
from backend.domains.trackers.book_recs_provider_base import BookWorkRecommendationsResponse
from backend.domains.trackers.book_work_schemas import (
    BookPreviewRecommendationsRequest,
    BookPreviewResponse,
)
from backend.domains.users.models import User

preview_static_router = APIRouter()


@preview_static_router.get("/preview", response_model=BookPreviewResponse)
async def preview_book(
    response: Response,
    title: str = Query(..., min_length=1),
    source: str = Query("apple_books"),
    author: Optional[str] = Query(None),
    isbn_13: Optional[str] = Query(None),
    isbn_10: Optional[str] = Query(None),
    google_books_id: Optional[str] = Query(None),
    apple_track_id: Optional[str] = Query(None),
    openlibrary_work_id: Optional[str] = Query(None),
    openlibrary_edition_key: Optional[str] = Query(None),
    openlibrary_cover_id: Optional[int] = Query(None),
    cover_url: Optional[str] = Query(None),
    overview: Optional[str] = Query(None),
    source_url: Optional[str] = Query(None),
    publisher: Optional[str] = Query(None),
    published_date: Optional[str] = Query(None),
    published_year: Optional[int] = Query(None),
    page_count: Optional[int] = Query(None),
    language: Optional[str] = Query(None),
    genres: Optional[str] = Query(None),
    book_format: str = Query("paper", alias="format"),
    current_user: User = Depends(get_current_app_user),
):
    """Anteprima completa in sola lettura di un libro (zero scritture DB, trama/anno/generi/pagine live)."""
    authors = [a.strip() for a in author.split(",")] if author else []
    payload = await search_service.preview_book_unified(
        None,
        title=title,
        source=source,
        authors=authors,
        isbn_13=isbn_13,
        isbn_10=isbn_10,
        google_books_id=google_books_id,
        apple_track_id=apple_track_id,
        openlibrary_work_id=openlibrary_work_id,
        openlibrary_edition_key=openlibrary_edition_key,
        openlibrary_cover_id=openlibrary_cover_id,
        cover_url=cover_url,
        overview=overview,
        source_url=source_url,
        publisher=publisher,
        published_date=published_date,
        published_year=published_year,
        page_count=page_count,
        language=language,
        genres=genres,
        book_format=book_format,
    )
    if payload.overview_source == "google_books" or payload.resolved_cover_source == "google_books_runtime":
        response.headers["Cache-Control"] = "no-store"
    return payload


@preview_static_router.post("/preview-recommendations", response_model=BookWorkRecommendationsResponse)
async def preview_book_recommendations(
    payload: BookPreviewRecommendationsRequest,
    response: Response,
    current_user: User = Depends(get_current_app_user),
):
    """Consigliati Motore di Vita anche in anteprima prima dell'aggiunta (zero scritture DB, no-store)."""
    response.headers["Cache-Control"] = "no-store"
    return await work_recs_service.get_preview_recommendations_default(
        None,
        user_id=current_user.id,
        title=payload.title,
        original_title=payload.original_title,
        authors=payload.authors,
        genres=payload.genres,
        openlibrary_work_id=payload.openlibrary_work_id,
        limit=payload.limit,
        include_external=True,
    )
