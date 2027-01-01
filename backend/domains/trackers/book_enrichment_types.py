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

_BOXSET_COLLECTION_RE = re.compile(
    r"\b(?:trilog[iy]a?|quadrilog[iy]a?|tetralog[iy]a?|pentalog[iy]a?|"
    r"cofanetto|box\s*set|omnibus|"
    r"serie\s+completa|saga\s+completa|ciclo\s+completo|raccolta\s+completa|opera\s+completa|"
    r"complete\s+(?:series|collection|trilogy|set|works)|"
    r"tutti\s+i\s+(?:libri|romanzi|volumi)|all\s+\d+\s+books|"
    r"(?:libri|volumi|books?|vol\.?)\s+\d+\s*[-–]\s*\d+|"
    r"\d+\s+in\s+1|bundle|collection\s+set)\b",
    re.IGNORECASE,
)

_COMIC_ADAPTATION_RE = re.compile(
    r"\b(?:romanzo\s+a\s+fumetti|a\s+fumetti|graphic\s+novel|fumetto|manga|comic\s+book)\b",
    re.IGNORECASE,
)

_SAGA_PREFIX_SPLIT_RE = re.compile(r"^\s*.{3,}?\s*(?:[-–—:]\s*(?:\d+(?:\.\d+)?\s*[.):-]?\s*)?)\s*(.{4,})$")


def is_boxset_or_collection_title(title: Optional[str], subtitle: Optional[str] = None) -> bool:
    """Riconosce raccolte multi-volume, cofanetti e trilogie tramite regole generali su titolo/sottotitolo."""
    combined = f"{title or ''} {subtitle or ''}".strip()
    return bool(combined and _BOXSET_COLLECTION_RE.search(combined))


def is_comic_or_adaptation_title(title: Optional[str], subtitle: Optional[str] = None) -> bool:
    """Riconosce adattamenti a fumetti / graphic novel tramite regole generali su titolo/sottotitolo."""
    combined = f"{title or ''} {subtitle or ''}".strip()
    return bool(combined and _COMIC_ADAPTATION_RE.search(combined))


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


def extract_title_lookup_variants(title: Optional[str], original_title: Optional[str] = None) -> List[str]:
    """
    Estrae varianti pulite del titolo per ricerca/matching saghe e libreria:
    - titolo ripulito da suffissi editoriali (`Ediz. a colori`, `(edizione italiana)`, ecc.);
    - eventuale segmento dopo `<Saga> - 1. <Titolo>` o `<Saga>: <Titolo>` (se lungo >= 4 e non è un descrittore);
    - titolo originale se diverso.
    """
    out: List[str] = []
    seen_norm: Set[str] = set()

    def _push(val: Optional[str]) -> None:
        if not val or not str(val).strip():
            return
        cleaned = clean_title_for_external_lookup(val)
        n = normalize_edition_grouping_title(cleaned, 160)
        if n and n not in seen_norm:
            seen_norm.add(n)
            out.append(cleaned)

    for raw in (title, original_title):
        if not raw or not str(raw).strip():
            continue
        cleaned = clean_title_for_external_lookup(raw)
        _push(cleaned)
        # Se il titolo ha un prefisso editoriale tipo "Nome Saga - 1. Titolo Libro" o "Nome Saga - Titolo Libro"
        for sep_rx in (
            re.compile(r"\s+[-–—]\s+\d+(?:\.\d+)?\s*[.):-]?\s+(.{4,})$"),
            re.compile(r"\s+[-–—]\s+(.{4,})$"),
            re.compile(r":\s+(?:\d+(?:\.\d+)?\s*[.):-]?\s+)?(.{4,})$"),
        ):
            m = sep_rx.search(cleaned)
            if m:
                seg = clean_title_for_external_lookup(m.group(1))
                if seg and len(seg) >= 4 and not is_boxset_or_collection_title(seg) and not is_comic_or_adaptation_title(seg):
                    _push(seg)
    return out


def compute_outlier_page_indices(page_counts: Sequence[Optional[int]]) -> Set[int]:
    """
    Individua gli indici di edizioni con numero di pagine sospetto/fuori scala rispetto alle altre
    edizioni dello stesso libro (senza mai modificare o inventare valori).
    """
    valid = sorted((idx, int(pc)) for idx, pc in enumerate(page_counts) if pc is not None and int(pc) > 0)
    if len(valid) < 2:
        return set()
    vals = sorted(pc for _, pc in valid)
    if len(vals) == 2:
        low, high = vals[0], vals[1]
        outliers: Set[int] = set()
        if (high >= 900 and high >= low * 1.8) or high >= low * 2.3:
            for idx, pc in valid:
                if pc == high:
                    outliers.add(idx)
        return outliers
    mid = vals[len(vals) // 2]
    outliers = set()
    for idx, pc in valid:
        if (pc >= 600 and pc >= mid * 1.9) or pc >= mid * 2.2 or (mid >= 120 and pc <= mid * 0.35):
            outliers.add(idx)
    return outliers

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
