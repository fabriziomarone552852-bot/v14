"""
Book Recommendations Service:
- Persistent DB caching on `BookCatalog` so each book queries external APIs once.
- Primary provider: Big Book API, with automatic Google Books fallback.
- Preview resolver (`resolve_book_preview`) to hydrate clicked recommendations.
"""
from __future__ import annotations

import logging
from datetime import datetime, timedelta, timezone
from typing import Any, Dict, List, Optional

import httpx
from fastapi import HTTPException, status
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from backend.core.settings import get_settings
from backend.domains.trackers import book_external_client as ext_client
from backend.domains.trackers import book_genre_recs as genre_recs
from backend.domains.trackers import book_recommendations_client as recs_client
from backend.domains.trackers import book_repository as repo
from backend.domains.trackers.book_models import BookCatalog
from backend.domains.trackers.book_schemas import (
    BookPreviewEnrichmentResponse,
    BookRecommendationItem,
    BookRecommendationsResponse,
    BookSearchResult,
)

logger = logging.getLogger(__name__)

CACHE_TTL_PRIMARY = timedelta(days=30)
CACHE_TTL_FALLBACK = timedelta(days=7)
CACHE_TTL_QUOTA_FALLBACK = timedelta(hours=12)


def _attach_existing_book_ids(
    db: Session,
    items: List[BookRecommendationItem],
) -> List[BookRecommendationItem]:
    if not items:
        return items

    gb_ids = [i.google_books_id for i in items if i.google_books_id]
    isbn13s = [i.isbn_13 for i in items if i.isbn_13]
    bb_ids = [i.big_book_id for i in items if i.big_book_id]

    gb_map, isbn_map = repo.find_catalog_ids_for_external_keys(db, gb_ids, isbn13s)
    bb_map: Dict[int, int] = {}
    if bb_ids:
        rows = db.execute(
            select(BookCatalog.big_book_id, BookCatalog.id).where(
                BookCatalog.big_book_id.in_(bb_ids)
            )
        ).all()
        for bbid, bid in rows:
            if bbid is not None:
                bb_map[bbid] = bid

    lower_titles = list({i.title.strip().lower() for i in items if i.title.strip()})
    title_map: Dict[str, int] = {}
    if lower_titles:
        rows = db.execute(
            select(func.lower(BookCatalog.title), BookCatalog.id).where(
                func.lower(BookCatalog.title).in_(lower_titles)
            )
        ).all()
        for t_low, bid in rows:
            if t_low:
                title_map[t_low] = bid

    for item in items:
        if item.google_books_id and item.google_books_id in gb_map:
            item.existing_book_id = gb_map[item.google_books_id]
        elif item.isbn_13 and item.isbn_13 in isbn_map:
            item.existing_book_id = isbn_map[item.isbn_13]
        elif item.big_book_id and item.big_book_id in bb_map:
            item.existing_book_id = bb_map[item.big_book_id]
        elif item.title.strip().lower() in title_map:
            item.existing_book_id = title_map[item.title.strip().lower()]

    return items


def _is_cache_valid(book: BookCatalog, has_big_book_key: bool) -> bool:
    if book.cached_recommendations is None or book.recommendations_updated_at is None:
        return False
    provider = book.recommendations_provider or ""
    if has_big_book_key and provider in ("google_books_no_key", "genre_cascade_no_key"):
        return False

    updated_at = book.recommendations_updated_at
    if updated_at.tzinfo is None:
        updated_at = updated_at.replace(tzinfo=timezone.utc)
    age = datetime.now(timezone.utc) - updated_at

    if provider == "big_book_api":
        return age < CACHE_TTL_PRIMARY
    if provider in ("google_books_quota_fallback", "genre_cascade_quota_fallback"):
        return age < CACHE_TTL_QUOTA_FALLBACK
    return age < CACHE_TTL_FALLBACK


from backend.core.concurrency import KeyedAsyncLocks, run_with_db_in_thread

_book_recs_locks: KeyedAsyncLocks[int] = KeyedAsyncLocks()


def _load_book_or_cached_recs_sync(
    db: Session,
    book_id: int,
    has_big_book_key: bool,
    force_refresh: bool,
) -> tuple[BookCatalog, Optional[BookRecommendationsResponse]]:
    book = repo.get_book_catalog(db, book_id)
    if not book:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Libro non trovato.")

    if not force_refresh and _is_cache_valid(book, has_big_book_key):
        cached_items = [
            BookRecommendationItem.model_validate(raw)
            for raw in (book.cached_recommendations or [])
            if isinstance(raw, dict)
        ]
        _attach_existing_book_ids(db, cached_items)
        return book, BookRecommendationsResponse(
            book_id=book.id,
            provider=book.recommendations_provider or "none",
            recommendations=cached_items,
            cached=True,
        )

    if book in db:
        db.expunge(book)
    return book, None


def _persist_book_recs_and_attach_ids_sync(
    db: Session,
    book_id: int,
    resolved_bb_id: Optional[int],
    items: List[BookRecommendationItem],
    provider: str,
) -> None:
    book = repo.get_book_catalog(db, book_id)
    if book is not None:
        dirty = False
        if resolved_bb_id and not book.big_book_id:
            book.big_book_id = resolved_bb_id
            dirty = True
        if items:
            book.cached_recommendations = [i.model_dump(exclude={"existing_book_id"}) for i in items]
            book.recommendations_provider = provider
            book.recommendations_updated_at = datetime.now(timezone.utc)
            dirty = True
        if dirty:
            db.add(book)
            db.commit()
    _attach_existing_book_ids(db, items)


async def get_book_recommendations(
    db: Optional[Session],
    book_id: int,
    *,
    force_refresh: bool = False,
) -> BookRecommendationsResponse:
    settings = get_settings()
    api_key = settings.big_book_api_key.get_secret_value().strip() if settings.big_book_api_key else ""
    has_big_book_key = bool(api_key)

    async with _book_recs_locks.acquire(book_id):
        detached_book, cached_resp = await run_with_db_in_thread(
            _load_book_or_cached_recs_sync,
            book_id,
            has_big_book_key,
            force_refresh,
            db=db,
        )
        if cached_resp is not None:
            return cached_resp

        items: List[BookRecommendationItem] = []
        provider = "none"
        quota_hit = False
        resolved_bb_id: Optional[int] = None

        if has_big_book_key:
            try:
                resolved_bb_id, bb_items = await recs_client.fetch_big_book_recommendations(
                    api_key, detached_book, limit=12
                )
                if bb_items:
                    items = bb_items
                    provider = "big_book_api"
            except recs_client.BigBookQuotaError:
                quota_hit = True
                logger.warning("[BookRecs] Big Book API quota exhausted (HTTP 402), using fallback.")
            except Exception as exc:
                logger.warning(
                    "[BookRecs] Big Book API failed for book %s (%s), using fallback.",
                    detached_book.id,
                    exc,
                )

        if not items:
            fallback_items = await recs_client.fetch_genre_fallback_recommendations(
                detached_book, limit=12
            )
            if fallback_items:
                items = fallback_items
                if not has_big_book_key:
                    provider = "genre_cascade_no_key"
                elif quota_hit:
                    provider = "genre_cascade_quota_fallback"
                else:
                    provider = "genre_cascade_fallback"

        await run_with_db_in_thread(
            _persist_book_recs_and_attach_ids_sync,
            book_id,
            resolved_bb_id,
            items,
            provider,
            db=db,
        )
        return BookRecommendationsResponse(
            book_id=detached_book.id,
            provider=provider,
            recommendations=items,
            cached=False,
        )


async def get_preview_book_recommendations(
    db: Optional[Session],
    *,
    title: str,
    genres: Optional[str] = None,
    author: Optional[str] = None,
    google_books_id: Optional[str] = None,
    isbn_13: Optional[str] = None,
) -> BookRecommendationsResponse:
    """
    Pre-add recommendations for untracked books opened from search:
    uses ONLY the genre-overlap cascade (X+Y+Z -> pairs -> singles) with zero Big Book API calls.
    """
    authors_list = [author.strip()] if author and author.strip() else []
    items = await genre_recs.fetch_genre_cascade_recommendations(
        title=title,
        genres_raw=genres,
        authors=authors_list,
        google_books_id=google_books_id,
        isbn_13=isbn_13,
        limit=12,
    )
    await run_with_db_in_thread(_attach_existing_book_ids, items, db=db)
    return BookRecommendationsResponse(
        book_id=0,
        provider="genre_cascade_preview",
        recommendations=items,
        cached=False,
    )


async def enrich_book_preview(
    *,
    title: str,
    author: Optional[str] = None,
    isbn_13: Optional[str] = None,
    isbn_10: Optional[str] = None,
    cover_url: Optional[str] = None,
    published_date: Optional[str] = None,
    publisher: Optional[str] = None,
    page_count: Optional[int] = None,
    genres: Optional[str] = None,
) -> BookPreviewEnrichmentResponse:
    """Lightweight pre-add enrichment (HD cover, pages, publisher, ISBN, Italian release date, Italian genres)."""
    enriched = await ext_client.enrich_book_on_save(
        title=title,
        authors=[author.strip()] if author and author.strip() else [],
        isbn_13=isbn_13,
        isbn_10=isbn_10,
        google_cover_url=cover_url,
        published_date=published_date,
        publisher=publisher,
        page_count=page_count,
        genres=genres,
    )
    return BookPreviewEnrichmentResponse(
        cover_url=enriched.cover_url,
        italy_release_date=enriched.italy_release_date,
        publisher=enriched.publisher,
        isbn_13=enriched.isbn_13,
        isbn_10=enriched.isbn_10,
        page_count=enriched.page_count,
        genres=enriched.genres,
    )


async def _apply_preview_enrichment(cand: BookSearchResult) -> BookSearchResult:
    try:
        enriched = await ext_client.enrich_book_on_save(
            title=cand.title,
            authors=cand.authors,
            isbn_13=cand.isbn_13,
            isbn_10=cand.isbn_10,
            google_cover_url=cand.cover_url,
            published_date=cand.published_date,
            publisher=cand.publisher,
            page_count=cand.page_count,
            italy_release_date=cand.italy_release_date,
            genres=cand.genres,
        )
        cand.cover_url = enriched.cover_url or cand.cover_url
        cand.italy_release_date = enriched.italy_release_date or cand.italy_release_date
        cand.publisher = cand.publisher or enriched.publisher
        cand.isbn_13 = cand.isbn_13 or enriched.isbn_13
        cand.isbn_10 = cand.isbn_10 or enriched.isbn_10
        cand.page_count = cand.page_count or enriched.page_count
        if enriched.genres:
            cand.genres = enriched.genres
    except Exception as exc:
        logger.debug("[BookPreview] Enrichment skipped for '%s': %s", cand.title, exc)
    return cand


def _lookup_local_preview_book_sync(
    db: Session,
    title: str,
    isbn_13: Optional[str],
    google_books_id: Optional[str],
) -> Optional[BookSearchResult]:
    existing = repo.find_existing_catalog_book(
        db,
        google_books_id=google_books_id,
        isbn_13=isbn_13,
    )
    if not existing and title.strip():
        existing = db.execute(
            select(BookCatalog).where(func.lower(BookCatalog.title) == title.strip().lower())
        ).scalars().first()
    if not existing:
        return None
    authors_list = [str(a) for a in (existing.authors or []) if str(a).strip()]
    return BookSearchResult(
        external_id=existing.google_books_id or existing.open_library_key or str(existing.id),
        google_books_id=existing.google_books_id,
        open_library_key=existing.open_library_key,
        isbn_10=existing.isbn_10,
        isbn_13=existing.isbn_13,
        source=existing.source,
        title=existing.title,
        subtitle=existing.subtitle,
        authors=authors_list,
        overview=existing.overview,
        publisher=existing.publisher,
        published_date=existing.published_date,
        italy_release_date=existing.italy_release_date,
        published_year=existing.published_year,
        page_count=existing.page_count,
        language=existing.language,
        genres=existing.genres,
        cover_url=existing.cover_url,
        average_rating=existing.average_rating,
        existing_book_id=existing.id,
    )


def _attach_single_preview_existing_id_sync(db: Session, best: BookSearchResult) -> None:
    gb_map, isbn_map = repo.find_catalog_ids_for_external_keys(
        db,
        [best.google_books_id] if best.google_books_id else [],
        [best.isbn_13] if best.isbn_13 else [],
    )
    if best.google_books_id and best.google_books_id in gb_map:
        best.existing_book_id = gb_map[best.google_books_id]
    elif best.isbn_13 and best.isbn_13 in isbn_map:
        best.existing_book_id = isbn_map[best.isbn_13]


async def resolve_book_preview(
    db: Optional[Session],
    *,
    title: str,
    author: Optional[str] = None,
    isbn_13: Optional[str] = None,
    google_books_id: Optional[str] = None,
) -> Optional[BookSearchResult]:
    local_hit = await run_with_db_in_thread(
        _lookup_local_preview_book_sync,
        title,
        isbn_13,
        google_books_id,
        db=db,
    )
    if local_hit is not None:
        return local_hit

    if google_books_id:
        try:
            params: Dict[str, Any] = {}
            settings = get_settings()
            if settings.google_books_api_key:
                params["key"] = settings.google_books_api_key.get_secret_value()
            async with httpx.AsyncClient(timeout=8.0) as client:
                resp = await client.get(f"{ext_client.GOOGLE_BOOKS_BASE}/{google_books_id}", params=params)
                if resp.status_code == 200:
                    mapped = ext_client._map_google_volume(resp.json())
                    if mapped:
                        return await _apply_preview_enrichment(mapped)
        except Exception as exc:
            logger.warning("[BookPreview] Direct Google Books lookup failed: %s", exc)

    search_query = isbn_13.strip() if isbn_13 and isbn_13.strip() else f"{title} {author or ''}".strip()
    if not search_query:
        return None

    res = await ext_client.search_external_books(query=search_query, page=1, page_size=6, lang="it")
    if not res.results:
        return None

    norm_target = recs_client.norm_text(title)
    best = res.results[0]
    best_score = -1
    for cand in res.results:
        score = 0
        if recs_client.norm_text(cand.title) == norm_target:
            score += 5
        elif recs_client.titles_overlap(title, cand.title):
            score += 3
        if cand.overview:
            score += 2
        if cand.cover_url:
            score += 1
        if (cand.language or "").lower().startswith("it"):
            score += 2
        if score > best_score:
            best_score = score
            best = cand

    best = await _apply_preview_enrichment(best)
    await run_with_db_in_thread(_attach_single_preview_existing_id_sync, best, db=db)
    return best
