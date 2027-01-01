"""
Regole pure e deterministiche per l'incrocio delle fonti Libri (v15.10.0 Blocco 7B-2 Parte 3).

Regole vincolanti:
1. Dati dell'Opera combinabili da fonti con match certo (ID condiviso o stesso nucleo titolo + autore).
2. Dati dell'Edizione combinabili SOLO con stesso ISBN o identificativo collegato (MAI solo titolo+autore).
3. Conflitti sulla stessa edizione: priorità fissa senza medie (`open_library` > `google_books` > `apple_books`),
   scartando valori impossibili.
4. Google Books ToS §5e: MAI salvare `overview`, `cover_url` o `average_rating` di Google nel DB.
5. MAI sovrascrivere campi non vuoti, dati inseriti a mano, scelte utente o modifiche Admin.
"""
from __future__ import annotations

from typing import Dict, List, Optional, Sequence, Tuple

from backend.domains.trackers.book_cover_utils import (
    is_unverified_openlibrary_olid_url,
    sanitize_persisted_cover_url,
)
from backend.domains.trackers.book_enrichment_types import (
    EDITION_FIELD_PRIORITY,
    MAX_PLAUSIBLE_AUDIO_MINUTES,
    MAX_PLAUSIBLE_PAGES,
    MIN_PLAUSIBLE_YEAR,
    SOURCE_LABELS,
    WORK_YEAR_PRIORITY,
    EditionSnapshot,
    EnrichmentCandidate,
    EnrichmentPlan,
    WorkSnapshot,
    candidate_matches_edition_strict,
    candidate_matches_work_certain,
    is_plausible_minutes,
    is_plausible_pages,
    is_plausible_year,
)
from backend.domains.trackers.book_genre_taxonomy import normalize_genres_string
from backend.domains.trackers.book_text_utils import (
    normalize_book_text,
    normalize_isbn_pair,
    utf8_safe_truncate,
)

__all__ = [
    "EDITION_FIELD_PRIORITY",
    "MAX_PLAUSIBLE_AUDIO_MINUTES",
    "MAX_PLAUSIBLE_PAGES",
    "MIN_PLAUSIBLE_YEAR",
    "SOURCE_LABELS",
    "WORK_YEAR_PRIORITY",
    "EditionSnapshot",
    "EnrichmentCandidate",
    "EnrichmentPlan",
    "WorkSnapshot",
    "candidate_matches_edition_strict",
    "candidate_matches_work_certain",
    "compute_enrichment_plan",
    "is_plausible_minutes",
    "is_plausible_pages",
    "is_plausible_year",
]


def _register_source(
    sources_map: Dict[str, Dict[str, Optional[str]]],
    source: str,
    url: Optional[str],
) -> None:
    clean_src = (source or "").strip().lower()
    if not clean_src or clean_src == "manual":
        return
    if clean_src not in sources_map or (not sources_map[clean_src].get("url") and url):
        sources_map[clean_src] = {
            "source": clean_src,
            "label": SOURCE_LABELS.get(clean_src, clean_src),
            "url": url.strip()[:500] if url and url.strip() else None,
        }


def compute_enrichment_plan(
    work: WorkSnapshot,
    candidates: Sequence[EnrichmentCandidate],
    *,
    current_year: Optional[int] = None,
) -> EnrichmentPlan:
    """Calcola in modo puro e deterministico i soli campi vuoti da completare su Opera ed Edizioni."""
    plan = EnrichmentPlan()
    sources_map: Dict[str, Dict[str, Optional[str]]] = {}

    for ed in work.editions:
        if ed.source and ed.source != "manual":
            _register_source(sources_map, ed.source, ed.source_url)
    if work.overview_source and work.overview_source != "manual":
        _register_source(sources_map, work.overview_source, None)
    if work.cover_source and work.cover_source != "manual":
        _register_source(sources_map, work.cover_source, None)

    work_matches = [c for c in candidates if candidate_matches_work_certain(work, c)]

    # --- 1) Dati Opera (solo campi vuoti, mai sovrascrivere dati manuali) ---
    is_manual_work = all(e.source == "manual" for e in work.editions) and bool(work.editions)

    if not work.openlibrary_work_id:
        for c in work_matches:
            if c.openlibrary_work_id and c.openlibrary_work_id.strip():
                plan.work_updates["openlibrary_work_id"] = utf8_safe_truncate(c.openlibrary_work_id.strip(), 64)
                plan.field_sources["openlibrary_work_id"] = c.source
                _register_source(sources_map, c.source, c.source_url)
                break

    if not work.original_title and not is_manual_work:
        norm_canon = normalize_book_text(work.canonical_title, 200)
        orig_cands = [
            c
            for c in work_matches
            if c.original_title
            and c.original_title.strip()
            and normalize_book_text(c.original_title, 200) != norm_canon
        ]
        orig_cands.sort(key=lambda c: -WORK_YEAR_PRIORITY.get(c.source, 1))
        if orig_cands:
            chosen = orig_cands[0]
            plan.work_updates["original_title"] = utf8_safe_truncate(chosen.original_title.strip(), 300)
            plan.field_sources["original_title"] = chosen.source
            _register_source(sources_map, chosen.source, chosen.source_url)

    edition_years = {e.published_year for e in work.editions if e.published_year is not None}
    can_replace_reprint_year = (
        work.first_published_year is not None
        and not is_manual_work
        and work.first_published_year in edition_years
    )
    if work.first_published_year is None or can_replace_reprint_year:
        year_cands: List[Tuple[int, int, EnrichmentCandidate]] = []
        for c in work_matches:
            y = c.first_published_year
            if not is_plausible_year(y, current_year=current_year):
                continue
            if c.source not in WORK_YEAR_PRIORITY:
                continue
            year_cands.append((WORK_YEAR_PRIORITY[c.source], -int(y), c))
        if year_cands:
            year_cands.sort(key=lambda t: (-t[0], -t[1]))
            chosen_c = year_cands[0][2]
            best_y = int(chosen_c.first_published_year or 0)
            if work.first_published_year is None or (can_replace_reprint_year and best_y < work.first_published_year):
                plan.work_updates["first_published_year"] = best_y
                plan.field_sources["first_published_year"] = chosen_c.source
                _register_source(sources_map, chosen_c.source, chosen_c.source_url)

    if not work.overview and work.overview_source != "manual":
        ov_cands = [
            c
            for c in work_matches
            if c.source != "google_books" and c.overview and len(c.overview.strip()) >= 20
        ]
        ov_cands.sort(
            key=lambda c: (
                1 if (c.language or "").lower().startswith("it") else 0,
                1 if c.source == "apple_books" else 0,
                len((c.overview or "").strip()),
            ),
            reverse=True,
        )
        if ov_cands:
            chosen = ov_cands[0]
            plan.work_updates["overview"] = chosen.overview.strip()
            plan.work_updates["overview_source"] = utf8_safe_truncate(chosen.source, 32)
            plan.field_sources["overview"] = chosen.source
            _register_source(sources_map, chosen.source, chosen.source_url)

    if not is_manual_work:
        combined_raw_parts: List[str] = []
        if work.genres and work.genres.strip():
            combined_raw_parts.append(work.genres.strip())
        genre_srcs: List[EnrichmentCandidate] = []
        if not work.genres or not work.genres.strip():
            for c in work_matches:
                if c.genres and c.genres.strip():
                    combined_raw_parts.append(c.genres.strip())
                    genre_srcs.append(c)
        merged_genres = normalize_genres_string(", ".join(combined_raw_parts)) if combined_raw_parts else None
        if merged_genres and merged_genres != work.genres:
            plan.work_updates["genres"] = utf8_safe_truncate(merged_genres, 255)
            if genre_srcs:
                plan.field_sources["genres"] = genre_srcs[0].source
                for gs in genre_srcs:
                    _register_source(sources_map, gs.source, gs.source_url)

    needs_work_cover = (
        not work.default_cover_url or is_unverified_openlibrary_olid_url(work.default_cover_url)
    )
    if needs_work_cover and work.cover_source != "manual":
        # Priorità: edizione italiana prima, poi altre; Apple Books o Open Library con cover_id confermato
        ranked_cover_cands = sorted(
            work_matches,
            key=lambda x: (
                0 if (x.language or "").lower().startswith("it") else 1,
                0 if (x.source == "open_library" and x.openlibrary_cover_id) else (1 if x.source == "apple_books" else 2),
            ),
        )
        for c in ranked_cover_cands:
            if c.source == "google_books":
                continue
            cov_url, cov_src = sanitize_persisted_cover_url(
                c.cover_url,
                c.source,
                openlibrary_cover_id=c.openlibrary_cover_id,
                openlibrary_edition_key=c.openlibrary_edition_key,
            )
            if cov_url:
                plan.work_updates["default_cover_url"] = utf8_safe_truncate(cov_url, 500)
                plan.work_updates["cover_source"] = utf8_safe_truncate(cov_src, 32)
                plan.field_sources["default_cover_url"] = c.source
                _register_source(sources_map, c.source, c.source_url)
                break

    # --- 2) Dati Edizione (SOLO match stretto per ISBN o ID collegato) ---
    for ed in work.editions:
        if ed.source == "manual":
            continue
        ed_matches = [c for c in candidates if candidate_matches_edition_strict(ed, c)]
        if not ed_matches:
            continue
        ranked_ed = sorted(ed_matches, key=lambda c: -EDITION_FIELD_PRIORITY.get(c.source, 0))
        ed_patch: Dict[str, object] = {}

        if ed.page_count is None and ed.format != "audiobook":
            for c in ranked_ed:
                if is_plausible_pages(c.page_count):
                    ed_patch["page_count"] = int(c.page_count)
                    plan.field_sources[f"edition:{ed.edition_id}:page_count"] = c.source
                    _register_source(sources_map, c.source, c.source_url)
                    break

        if ed.audio_duration_minutes is None and ed.format == "audiobook":
            for c in ranked_ed:
                if is_plausible_minutes(c.audio_duration_minutes):
                    ed_patch["audio_duration_minutes"] = int(c.audio_duration_minutes)
                    plan.field_sources[f"edition:{ed.edition_id}:audio_duration_minutes"] = c.source
                    _register_source(sources_map, c.source, c.source_url)
                    break

        if not ed.publisher:
            for c in ranked_ed:
                if c.publisher and c.publisher.strip():
                    ed_patch["publisher"] = utf8_safe_truncate(c.publisher.strip(), 255)
                    plan.field_sources[f"edition:{ed.edition_id}:publisher"] = c.source
                    _register_source(sources_map, c.source, c.source_url)
                    break

        if ed.published_year is None:
            for c in ranked_ed:
                if is_plausible_year(c.published_year, current_year=current_year):
                    ed_patch["published_year"] = int(c.published_year)
                    plan.field_sources[f"edition:{ed.edition_id}:published_year"] = c.source
                    _register_source(sources_map, c.source, c.source_url)
                    break

        if not ed.isbn_13 or not ed.isbn_10:
            for c in ranked_ed:
                c10, c13 = normalize_isbn_pair(c.isbn_13, c.isbn_10)
                if not ed.isbn_13 and c13:
                    ed_patch["isbn_13"] = c13
                    plan.field_sources[f"edition:{ed.edition_id}:isbn_13"] = c.source
                    _register_source(sources_map, c.source, c.source_url)
                if not ed.isbn_10 and c10:
                    ed_patch["isbn_10"] = c10
                    _register_source(sources_map, c.source, c.source_url)
                if ed_patch.get("isbn_13") or ed.isbn_13:
                    break

        if not ed.google_books_id:
            for c in ranked_ed:
                if c.google_books_id and c.google_books_id.strip():
                    ed_patch["google_books_id"] = utf8_safe_truncate(c.google_books_id.strip(), 64)
                    _register_source(sources_map, c.source, c.source_url)
                    break

        if not ed.openlibrary_edition_key:
            for c in ranked_ed:
                if c.openlibrary_edition_key and c.openlibrary_edition_key.strip():
                    ed_patch["openlibrary_edition_key"] = utf8_safe_truncate(c.openlibrary_edition_key.strip(), 64)
                    _register_source(sources_map, c.source, c.source_url)
                    break

        needs_ed_cover = (
            not ed.cover_url
            or (is_unverified_openlibrary_olid_url(ed.cover_url) and not ed.openlibrary_cover_id)
        )
        if needs_ed_cover and ed.cover_source != "manual":
            found_valid_ed_cov = False
            for c in ranked_ed:
                if c.source == "google_books":
                    continue
                cov_url, cov_src = sanitize_persisted_cover_url(
                    c.cover_url,
                    c.source,
                    openlibrary_cover_id=c.openlibrary_cover_id,
                    openlibrary_edition_key=c.openlibrary_edition_key,
                )
                if cov_url:
                    ed_patch["cover_url"] = utf8_safe_truncate(cov_url, 500)
                    ed_patch["cover_source"] = utf8_safe_truncate(cov_src, 32)
                    if c.openlibrary_cover_id and not ed.openlibrary_cover_id:
                        ed_patch["openlibrary_cover_id"] = int(c.openlibrary_cover_id)
                    _register_source(sources_map, c.source, c.source_url)
                    found_valid_ed_cov = True
                    break
            if not found_valid_ed_cov and ed.cover_url and is_unverified_openlibrary_olid_url(ed.cover_url):
                ed_patch["cover_url"] = None
                if ed.cover_source == "open_library":
                    ed_patch["cover_source"] = None

        if ed_patch:
            plan.edition_updates[ed.edition_id] = ed_patch

    plan.sources_used = list(sources_map.values())
    return plan
