"""
Tipi, costanti, validatori di plausibilità e matcher puri per l'incrocio fonti Libri (Blocco 7B-2 Parte 3).
"""
from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, timezone
import re
from typing import Dict, List, Optional, Sequence, Set, Tuple

from backend.domains.trackers.book_author_identity import are_author_names_compatible
from backend.domains.trackers.book_text_utils import (
    core_title_without_articles,
    normalize_author_canonical_key,
    normalize_edition_grouping_title,
    normalize_isbn_pair,
)

_LOOKUP_EDITION_SUFFIX_RE = re.compile(
    r"(?:\s*\((?:illustrato|enhanced edition|edizione\s+[^)]+|ediz\.[^)]*|romanzo|libro|special edition|illustrated edition)[^)]*\)"
    r"|\.\s*(?:ediz\.|edizione|illustrato|illustrazioni|con\s+illustrazioni|a\s+colori)[^.]*"
    r"|\s*[-–:]\s*(?:romanzo|ediz\.[^-–]*|edizione\s+[^-–]*|illustrato[^-–]*))$",
    re.IGNORECASE,
)


def clean_title_for_external_lookup(raw: Optional[str]) -> str:
    """Rimuove suffissi editoriali (`. Ediz. a colori`, `(Enhanced Edition)`, `- romanzo`) per interrogare fonti esterne."""
    if not raw or not str(raw).strip():
        return ""
    cur = str(raw).strip()
    for _ in range(3):
        nxt = _LOOKUP_EDITION_SUFFIX_RE.sub("", cur).strip(" .:-–")
        if not nxt or nxt == cur:
            break
        cur = nxt
    return cur or str(raw).strip()

MAX_PLAUSIBLE_PAGES = 10_000
MAX_PLAUSIBLE_AUDIO_MINUTES = 30_000
MIN_PLAUSIBLE_YEAR = 1000

EDITION_FIELD_PRIORITY: Dict[str, int] = {
    "open_library": 3,
    "google_books": 2,
    "apple_books": 1,
}
WORK_YEAR_PRIORITY: Dict[str, int] = {
    "wikidata": 3,
    "open_library": 2,
}
SOURCE_LABELS: Dict[str, str] = {
    "apple_books": "Apple Books",
    "google_books": "Google Books",
    "open_library": "Open Library",
    "wikidata": "Wikidata",
    "wikipedia_it": "Wikipedia (IT)",
    "manual": "Inserimento manuale",
}


@dataclass(frozen=True)
class EnrichmentCandidate:
    """Record normalizzato proveniente da una fonte esterna (Apple, Google, Open Library, Wikidata)."""

    source: str
    source_url: Optional[str] = None
    title: Optional[str] = None
    original_title: Optional[str] = None
    authors: Tuple[str, ...] = ()
    overview: Optional[str] = None
    genres: Optional[str] = None
    first_published_year: Optional[int] = None
    published_year: Optional[int] = None
    publisher: Optional[str] = None
    page_count: Optional[int] = None
    audio_duration_minutes: Optional[int] = None
    language: Optional[str] = None
    format: Optional[str] = None
    isbn_10: Optional[str] = None
    isbn_13: Optional[str] = None
    apple_track_id: Optional[str] = None
    google_books_id: Optional[str] = None
    openlibrary_work_id: Optional[str] = None
    openlibrary_edition_key: Optional[str] = None
    openlibrary_cover_id: Optional[int] = None
    cover_url: Optional[str] = None


@dataclass(frozen=True)
class WorkSnapshot:
    work_id: int
    canonical_title: str
    original_title: Optional[str]
    authors: Tuple[str, ...]
    overview: Optional[str]
    overview_source: Optional[str]
    genres: Optional[str]
    first_published_year: Optional[int]
    default_cover_url: Optional[str]
    cover_source: Optional[str]
    openlibrary_work_id: Optional[str]
    editions: Tuple["EditionSnapshot", ...]


@dataclass(frozen=True)
class EditionSnapshot:
    edition_id: int
    title: str
    publisher: Optional[str]
    published_year: Optional[int]
    language: Optional[str]
    format: str
    page_count: Optional[int]
    audio_duration_minutes: Optional[int]
    isbn_10: Optional[str]
    isbn_13: Optional[str]
    cover_url: Optional[str]
    cover_source: Optional[str]
    openlibrary_cover_id: Optional[int]
    source: str
    source_url: Optional[str]
    apple_track_id: Optional[str]
    google_books_id: Optional[str]
    openlibrary_edition_key: Optional[str]


@dataclass
class EnrichmentPlan:
    work_updates: Dict[str, object] = field(default_factory=dict)
    edition_updates: Dict[int, Dict[str, object]] = field(default_factory=dict)
    sources_used: List[Dict[str, Optional[str]]] = field(default_factory=list)
    field_sources: Dict[str, str] = field(default_factory=dict)


def is_plausible_year(year: Optional[int], *, current_year: Optional[int] = None) -> bool:
    if year is None or not isinstance(year, int):
        return False
    ref_year = current_year if current_year is not None else datetime.now(timezone.utc).year
    return MIN_PLAUSIBLE_YEAR <= year <= (ref_year + 2)


def is_plausible_pages(pages: Optional[int]) -> bool:
    return isinstance(pages, int) and 0 < pages <= MAX_PLAUSIBLE_PAGES


def is_plausible_minutes(minutes: Optional[int]) -> bool:
    return isinstance(minutes, int) and 0 < minutes <= MAX_PLAUSIBLE_AUDIO_MINUTES


def _author_keys(authors: Sequence[str]) -> Set[str]:
    return {k for a in authors if (k := normalize_author_canonical_key(a, 160))}


def candidate_matches_edition_strict(ed: EditionSnapshot, cand: EnrichmentCandidate) -> bool:
    """
    Match stretto a livello Edizione: SOLO stesso ISBN-13/10 oppure stesso identificativo fonte.
    Titolo + autore uguali NON bastano MAI per copiare pagine, ISBN o editore.
    """
    cand_10, cand_13 = normalize_isbn_pair(cand.isbn_13, cand.isbn_10)
    ed_10, ed_13 = normalize_isbn_pair(ed.isbn_13, ed.isbn_10)
    if ed_13 and cand_13 and ed_13 == cand_13:
        return True
    if ed_10 and cand_10 and ed_10 == cand_10:
        return True
    if ed.apple_track_id and cand.apple_track_id and ed.apple_track_id == cand.apple_track_id:
        return True
    if ed.google_books_id and cand.google_books_id and ed.google_books_id == cand.google_books_id:
        return True
    if ed.openlibrary_edition_key and cand.openlibrary_edition_key and ed.openlibrary_edition_key == cand.openlibrary_edition_key:
        return True
    return False


def candidate_matches_work_certain(work: WorkSnapshot, cand: EnrichmentCandidate) -> bool:
    """Match certo a livello Opera: ID Opera/Edizione condiviso oppure stesso nucleo titolo + stesso autore."""
    if work.openlibrary_work_id and cand.openlibrary_work_id:
        if work.openlibrary_work_id.strip() == cand.openlibrary_work_id.strip():
            return True
    for ed in work.editions:
        if candidate_matches_edition_strict(ed, cand):
            return True

    if not work.authors or not cand.authors:
        return False
    if not any(are_author_names_compatible(wa, ca) for wa in work.authors for ca in cand.authors):
        return False

    work_cores = {
        c
        for raw in (work.canonical_title, work.original_title, *(e.title for e in work.editions))
        if raw
        for c in (
            core_title_without_articles(raw, 200),
            normalize_edition_grouping_title(raw, 200),
            core_title_without_articles(clean_title_for_external_lookup(raw), 200),
        )
        if c
    }
    cand_cores = {
        c
        for raw in (cand.title, cand.original_title)
        if raw
        for c in (
            core_title_without_articles(raw, 200),
            normalize_edition_grouping_title(raw, 200),
            core_title_without_articles(clean_title_for_external_lookup(raw), 200),
        )
        if c
    }
    if not work_cores or not cand_cores:
        return False
    return bool(work_cores & cand_cores)
