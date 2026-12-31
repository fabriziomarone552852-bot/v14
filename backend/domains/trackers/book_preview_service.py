"""
Servizio di anteprima completa in sola lettura di un libro (`GET /trackers/books/preview`, Blocco 7B-2-BIS).
Garanzie:
- ZERO scritture nelle tabelle Libri; ZERO sessioni DB aperte durante le chiamate HTTP.
- Carica subito trama (migliore in italiano; Google on-the-fly senza salvarla), anno originale,
  titolo originale, generi unificati, pagine, editore, ISBN e fonti usate.
- Non mostra mai "La trama di Google Books verrà caricata dopo l'aggiunta del libro".
"""
from __future__ import annotations

from typing import Dict, List, Optional

from sqlalchemy.orm import Session

from backend.core.concurrency import run_with_db_in_thread
from backend.domains.trackers.book_author_identity import canonicalize_authors_list
from backend.domains.trackers.book_cover_utils import resolve_book_cover
from backend.domains.trackers.book_enrichment_external import fetch_enrichment_candidates_for_work
from backend.domains.trackers.book_enrichment_rules import (
    EditionSnapshot,
    SOURCE_LABELS,
    WorkSnapshot,
    compute_enrichment_plan,
)
from backend.domains.trackers.book_genre_taxonomy import normalize_genres_string
from backend.domains.trackers.book_google_overview_service import fetch_google_volume_description_by_id
from backend.domains.trackers.book_schemas import BookSearchResult
from backend.domains.trackers.book_search_matcher import (
    LocalMatchSnapshot,
    lookup_local_catalog_sync,
)
from backend.domains.trackers.book_text_utils import (
    normalize_isbn_pair,
    visual_group_key,
)
from backend.domains.trackers.book_work_schemas import BookPreviewResponse


async def preview_book_unified(
    db: Optional[Session],
    *,
    title: str,
    source: str = "apple_books",
    authors: Optional[List[str]] = None,
    isbn_13: Optional[str] = None,
    isbn_10: Optional[str] = None,
    google_books_id: Optional[str] = None,
    apple_track_id: Optional[str] = None,
    openlibrary_work_id: Optional[str] = None,
    openlibrary_edition_key: Optional[str] = None,
    openlibrary_cover_id: Optional[int] = None,
    cover_url: Optional[str] = None,
    overview: Optional[str] = None,
    source_url: Optional[str] = None,
    publisher: Optional[str] = None,
    published_date: Optional[str] = None,
    published_year: Optional[int] = None,
    page_count: Optional[int] = None,
    language: Optional[str] = None,
    genres: Optional[str] = None,
    book_format: str = "paper",
    enrich_live: bool = True,
) -> BookPreviewResponse:
    """Anteprima completa in sola lettura di un libro (zero scritture DB, ordine copertine Rev. 3)."""
    valid_10, valid_13 = normalize_isbn_pair(isbn_13, isbn_10)
    clean_authors = canonicalize_authors_list(a.strip() for a in (authors or []) if a.strip())
    src = (source or "apple_books").strip().lower()
    clean_title = title.strip()

    probe_item = BookSearchResult(
        external_id=apple_track_id or google_books_id or openlibrary_edition_key or clean_title,
        apple_track_id=apple_track_id,
        google_books_id=google_books_id,
        openlibrary_work_id=openlibrary_work_id,
        openlibrary_edition_key=openlibrary_edition_key,
        openlibrary_cover_id=openlibrary_cover_id,
        isbn_10=valid_10,
        isbn_13=valid_13,
        source=src,
        source_url=source_url,
        title=clean_title,
        authors=clean_authors,
        visual_group_key=visual_group_key(clean_title, clean_authors),
    )

    snap: LocalMatchSnapshot = await run_with_db_in_thread(
        lookup_local_catalog_sync,
        query=valid_13 or clean_title,
        isbn_13=valid_13,
        external_items=[probe_item],
        db=db,
    )

    existing_work_id: Optional[int] = None
    existing_edition_id: Optional[int] = None
    if valid_13 and valid_13 in snap.by_isbn13:
        existing_work_id, existing_edition_id = snap.by_isbn13[valid_13]
    elif google_books_id and google_books_id in snap.by_google_id:
        existing_work_id, existing_edition_id = snap.by_google_id[google_books_id]
    elif apple_track_id and apple_track_id in snap.by_apple_id:
        existing_work_id, existing_edition_id = snap.by_apple_id[apple_track_id]
    elif openlibrary_edition_key and openlibrary_edition_key in snap.by_ol_edition:
        existing_work_id, existing_edition_id = snap.by_ol_edition[openlibrary_edition_key]
    elif openlibrary_work_id and openlibrary_work_id in snap.by_ol_work:
        existing_work_id = snap.by_ol_work[openlibrary_work_id]

    gkey = visual_group_key(clean_title, clean_authors)
    candidates = snap.candidates_by_group_key.get(gkey, []) if existing_work_id is None else []

    eff_overview: Optional[str] = None if src == "google_books" else (overview.strip() if overview and overview.strip() else None)
    eff_overview_src: Optional[str] = src if (eff_overview and src != "google_books") else None
    eff_genres = normalize_genres_string(genres) if genres else None
    eff_first_year: Optional[int] = published_year if src in ("open_library", "manual") else None
    eff_original_title: Optional[str] = None
    eff_publisher = publisher.strip() if publisher and publisher.strip() else None
    eff_page_count = page_count if (page_count and page_count > 0) else None
    eff_isbn_13 = valid_13
    eff_isbn_10 = valid_10
    eff_ol_work_id = openlibrary_work_id
    eff_ol_ed_key = openlibrary_edition_key
    eff_ol_cover_id = openlibrary_cover_id
    eff_gb_id = google_books_id
    eff_cover_url = cover_url if src != "google_books" else None
    eff_cover_src: Optional[str] = src if src in ("apple_books", "open_library") else None
    sources_used: List[Dict[str, Optional[str]]] = []

    if src != "manual":
        sources_used.append({"source": src, "label": SOURCE_LABELS.get(src, src), "url": source_url})

    # Incrocio live in sola lettura (0 scritture DB) per completare anno originale, trama IT, pagine, editore, ISBN e generi
    if enrich_live and src != "manual" and clean_title:
        try:
            ed_snap = EditionSnapshot(
                edition_id=0,
                title=clean_title,
                publisher=eff_publisher,
                published_year=published_year,
                language=language,
                format=book_format or "paper",
                page_count=eff_page_count,
                audio_duration_minutes=None,
                isbn_10=eff_isbn_10,
                isbn_13=eff_isbn_13,
                cover_url=eff_cover_url,
                cover_source=eff_cover_src,
                openlibrary_cover_id=eff_ol_cover_id,
                source=src,
                source_url=source_url,
                apple_track_id=apple_track_id,
                google_books_id=eff_gb_id,
                openlibrary_edition_key=eff_ol_ed_key,
            )
            work_snap = WorkSnapshot(
                work_id=0,
                canonical_title=clean_title,
                original_title=None,
                authors=tuple(clean_authors),
                overview=eff_overview,
                overview_source=eff_overview_src,
                genres=eff_genres,
                first_published_year=eff_first_year,
                default_cover_url=eff_cover_url,
                cover_source=eff_cover_src,
                openlibrary_work_id=eff_ol_work_id,
                editions=(ed_snap,),
            )
            ext_cands = await fetch_enrichment_candidates_for_work(
                work_snap, use_persistent_db=True, cache_db=db
            )
            plan = compute_enrichment_plan(work_snap, ext_cands)
            wu = plan.work_updates
            eu = plan.edition_updates.get(0, {})

            if isinstance(wu.get("first_published_year"), int):
                eff_first_year = int(wu["first_published_year"])
            if isinstance(wu.get("original_title"), str):
                eff_original_title = wu["original_title"]
            if not eff_overview and isinstance(wu.get("overview"), str):
                eff_overview = wu["overview"]
                eff_overview_src = str(wu.get("overview_source") or "apple_books")
            if isinstance(wu.get("genres"), str):
                eff_genres = wu["genres"]
            if not eff_ol_work_id and isinstance(wu.get("openlibrary_work_id"), str):
                eff_ol_work_id = wu["openlibrary_work_id"]
            if not eff_cover_url and isinstance(wu.get("default_cover_url"), str):
                eff_cover_url = wu["default_cover_url"]
                eff_cover_src = str(wu.get("cover_source") or "apple_books")

            if not eff_page_count and isinstance(eu.get("page_count"), int):
                eff_page_count = int(eu["page_count"])
            if not eff_publisher and isinstance(eu.get("publisher"), str):
                eff_publisher = eu["publisher"]
            if not eff_isbn_13 and isinstance(eu.get("isbn_13"), str):
                eff_isbn_13 = eu["isbn_13"]
            if not eff_isbn_10 and isinstance(eu.get("isbn_10"), str):
                eff_isbn_10 = eu["isbn_10"]
            if not eff_ol_ed_key and isinstance(eu.get("openlibrary_edition_key"), str):
                eff_ol_ed_key = eu["openlibrary_edition_key"]
            if not eff_ol_cover_id and isinstance(eu.get("openlibrary_cover_id"), int):
                eff_ol_cover_id = int(eu["openlibrary_cover_id"])
            if not eff_gb_id and isinstance(eu.get("google_books_id"), str):
                eff_gb_id = eu["google_books_id"]
            if not eff_cover_url and isinstance(eu.get("cover_url"), str):
                eff_cover_url = eu["cover_url"]
                eff_cover_src = str(eu.get("cover_source") or "open_library")
            if plan.sources_used:
                sources_used = plan.sources_used
        except Exception:
            pass

    # Se non c'è ancora una trama non-Google ma abbiamo un volume Google Books, carica live al volo (MAI salvata!)
    if enrich_live and not eff_overview and eff_gb_id:
        g_desc, g_link, _, _ = await fetch_google_volume_description_by_id(eff_gb_id, fallback_url=source_url)
        if g_desc:
            eff_overview = g_desc
            eff_overview_src = "google_books"
            if not any(s.get("source") == "google_books" for s in sources_used):
                sources_used.append({"source": "google_books", "label": "Google Books", "url": g_link})

    resolved_cover, resolved_src = resolve_book_cover(
        edition_cover_url=eff_cover_url,
        edition_cover_source=eff_cover_src,
        edition_openlibrary_cover_id=eff_ol_cover_id,
        edition_openlibrary_edition_key=eff_ol_ed_key,
        edition_google_books_id=eff_gb_id if cover_url or src != "google_books" else None,
    )

    attribution_map = {
        "apple_books": "Vedi su Apple Books",
        "google_books": "Powered by Google",
        "open_library": "Dati da Open Library",
    }

    return BookPreviewResponse(
        title=clean_title,
        original_title=eff_original_title,
        authors=clean_authors,
        source=src,
        source_url=source_url,
        attribution_label=attribution_map.get(src),
        overview=eff_overview,
        overview_source=eff_overview_src,
        google_overview_deferred=False,
        publisher=eff_publisher,
        published_date=published_date,
        first_published_year=eff_first_year,
        published_year=published_year,
        page_count=eff_page_count,
        language=language,
        genres=eff_genres,
        format=book_format,
        isbn_10=eff_isbn_10,
        isbn_13=eff_isbn_13,
        apple_track_id=apple_track_id,
        google_books_id=eff_gb_id,
        openlibrary_work_id=eff_ol_work_id,
        openlibrary_edition_key=eff_ol_ed_key,
        openlibrary_cover_id=eff_ol_cover_id,
        resolved_cover_url=resolved_cover,
        resolved_cover_source=resolved_src,
        sources_used=sources_used,
        existing_work_id=existing_work_id,
        existing_edition_id=existing_edition_id,
        already_in_vita=existing_work_id is not None,
        candidate_existing_works=candidates,
        can_create_manual=True,
    )
