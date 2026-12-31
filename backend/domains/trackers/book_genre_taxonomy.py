"""
Motore di unificazione e punteggio dei generi Libri tra fonti e lingue (v15.10.0).
Le tabelle statiche di alias sono centralizzate in `book_genre_aliases.py`.
"""
from __future__ import annotations

from dataclasses import dataclass
from functools import lru_cache
import re
from typing import Dict, Iterable, List, Optional, Sequence, Set, Tuple

from backend.domains.trackers.book_genre_aliases import (
    COMPOUND_DEFS,
    GENERIC_DEFS,
    GENRE_DEFS,
    NON_GENRE_EXACT,
    THRILLER_GIALLI_UMBRELLA_RAW,
    UMBRELLA_COMPOUND_RAW,
)
from backend.domains.trackers.book_text_utils import normalize_book_text

_META_KV_RE = re.compile(r"^[a-z0-9_-]+[:=]", re.IGNORECASE)
_DEWEY_OR_LCC_RE = re.compile(r"^(?:\d{2,4}(?:\.\d+)?|[a-z]{1,3}\d+(?:\.\d+)?\s+\.?[a-z]\d+)", re.IGNORECASE)
_PAREN_NOISE_RE = re.compile(
    r"\((?:fictitious character|imaginary place|lieu imaginaire|personnage fictif|"
    r"fictional works by one author|italia|italy|england|france|spain|expeditions)\)",
    re.IGNORECASE,
)
_NOISE_PHRASE_RE = re.compile(
    r"^(?:translations?\s+into\s+|.*?\b(?:award|bestseller|staff picks|language|century)\b|"
    r"women\s+in\s+|british\s+and\s+irish\s+fiction)",
    re.IGNORECASE,
)

EXACT_GENRE_ALIAS_MAP: Dict[str, Tuple[str, str, int]] = {}
COMPOUND_GENRE_ALIAS_MAP: Dict[str, Tuple[str, ...]] = {}
CANONICAL_GENRE_LABELS: Dict[str, str] = {}
CANONICAL_GENRE_SPECIFICITY: Dict[str, int] = {}
GENERIC_GENRE_ALIAS_MAP: Dict[str, Tuple[str, str]] = {}
GENERIC_GENRE_KEYS: Set[str] = set()

for _ckey, _label, _weight, _aliases in GENRE_DEFS:
    CANONICAL_GENRE_LABELS[_ckey] = _label
    CANONICAL_GENRE_SPECIFICITY[_ckey] = _weight
    for _al in _aliases:
        _norm = normalize_book_text(_al, 100)
        if _norm:
            EXACT_GENRE_ALIAS_MAP[_norm] = (_ckey, _label, _weight)

for _c_aliases, _targets in COMPOUND_DEFS:
    for _cal in _c_aliases:
        _cnorm = normalize_book_text(_cal, 100)
        if _cnorm:
            COMPOUND_GENRE_ALIAS_MAP[_cnorm] = tuple(_targets)

for _gkey, _glabel, _galiases in GENERIC_DEFS:
    GENERIC_GENRE_KEYS.add(_gkey)
    CANONICAL_GENRE_LABELS[_gkey] = _glabel
    CANONICAL_GENRE_SPECIFICITY[_gkey] = 10
    for _gal in _galiases:
        _gnorm = normalize_book_text(_gal, 100)
        if _gnorm:
            GENERIC_GENRE_ALIAS_MAP[_gnorm] = (_gkey, _glabel)

_UMBRELLA_COMPOUND_NORMS: Set[str] = {normalize_book_text(x, 100) for x in UMBRELLA_COMPOUND_RAW}
_THRILLER_GIALLI_UMBRELLA_NORMS: Set[str] = {normalize_book_text(x, 100) for x in THRILLER_GIALLI_UMBRELLA_RAW}
_OUTER_SPLIT_RE = re.compile(r"[,;/|]+|--+")
_DISCIPLINE_HISTORY_RE = re.compile(
    r"^(?:physics|science|mathematics|biology|chemistry|astronomy|medicine|art|music|philosophy|technology|computers?)"
    r"\s*(?:--|,)\s*history\b",
    re.IGNORECASE,
)
_UNKNOWN_SPECIFICITY = 82


@dataclass(frozen=True)
class ParsedBookGenres:
    specific_keys: frozenset[str]
    generic_keys: frozenset[str]
    labels_by_key: Dict[str, str]
    specificity_by_key: Dict[str, int]

    def has_any(self) -> bool:
        return bool(self.specific_keys or self.generic_keys)

    def display_labels(self, *, include_generic_fallback: bool = True) -> List[str]:
        keys = self.specific_keys if self.specific_keys else (self.generic_keys if include_generic_fallback else frozenset())
        ranked = sorted(
            keys,
            key=lambda k: (-self.specificity_by_key.get(k, CANONICAL_GENRE_SPECIFICITY.get(k, _UNKNOWN_SPECIFICITY)), self.labels_by_key.get(k, k).lower()),
        )
        return [self.labels_by_key.get(k, CANONICAL_GENRE_LABELS.get(k, k)) for k in ranked]


def _format_unknown_label(raw_token: str) -> str:
    cleaned = " ".join(raw_token.strip().split())
    return (cleaned[0].upper() + cleaned[1:]) if cleaned else ""


def is_non_genre_noise(raw_token: str) -> bool:
    """Riconosce voci non-genere (premi, classifiche NYT, luoghi, personaggi, lingue, codici Dewey/LCC)."""
    trimmed = raw_token.strip()
    if not trimmed:
        return True
    if _META_KV_RE.match(trimmed) or _DEWEY_OR_LCC_RE.match(trimmed) or _PAREN_NOISE_RE.search(trimmed):
        return True
    norm = normalize_book_text(trimmed, 120)
    if len(norm) < 2 or norm in NON_GENRE_EXACT:
        return True
    return bool(_NOISE_PHRASE_RE.match(norm))


def _add_canonical(ckey: str, specific: Set[str], labels: Dict[str, str], weights: Dict[str, int]) -> None:
    specific.add(ckey)
    labels.setdefault(ckey, CANONICAL_GENRE_LABELS.get(ckey, ckey))
    weights.setdefault(ckey, CANONICAL_GENRE_SPECIFICITY.get(ckey, _UNKNOWN_SPECIFICITY))


def _match_single_piece(
    piece: str,
    *,
    allow_unknown: bool,
    specific: Set[str],
    generic: Set[str],
    labels: Dict[str, str],
    weights: Dict[str, int],
) -> None:
    if is_non_genre_noise(piece):
        return
    norm = normalize_book_text(piece, 100)
    if len(norm) < 2:
        return

    if norm in COMPOUND_GENRE_ALIAS_MAP:
        for ckey in COMPOUND_GENRE_ALIAS_MAP[norm]:
            _add_canonical(ckey, specific, labels, weights)
        return

    if norm in GENERIC_GENRE_ALIAS_MAP:
        gkey, glabel = GENERIC_GENRE_ALIAS_MAP[norm]
        generic.add(gkey)
        labels.setdefault(gkey, glabel)
        weights.setdefault(gkey, 10)
        return

    if norm in EXACT_GENRE_ALIAS_MAP:
        ckey, clabel, cweight = EXACT_GENRE_ALIAS_MAP[norm]
        specific.add(ckey)
        labels.setdefault(ckey, clabel)
        weights.setdefault(ckey, cweight)
        return

    if "(" in piece and ")" in piece:
        outer = re.sub(r"\([^)]*\)", "", piece).strip()
        inners = re.findall(r"\(([^)]*)\)", piece)
        matched_any = False
        for sub in [outer, *inners]:
            sub_norm = normalize_book_text(sub, 100)
            if sub_norm in EXACT_GENRE_ALIAS_MAP:
                ckey, clabel, cweight = EXACT_GENRE_ALIAS_MAP[sub_norm]
                specific.add(ckey)
                labels.setdefault(ckey, clabel)
                weights.setdefault(ckey, cweight)
                matched_any = True
        if matched_any:
            return

    if allow_unknown:
        specific.add(norm)
        labels.setdefault(norm, _format_unknown_label(piece))
        weights.setdefault(norm, _UNKNOWN_SPECIFICITY)


def parse_book_genres(raw_genres: Optional[str], *, allow_unknown: bool = True) -> ParsedBookGenres:
    """Normalizza una stringa di generi usando SOLO corrispondenze esatte (zero substring)."""
    if not raw_genres or not raw_genres.strip():
        return ParsedBookGenres(frozenset(), frozenset(), {}, {})

    specific: Set[str] = set()
    generic: Set[str] = set()
    labels: Dict[str, str] = {}
    weights: Dict[str, int] = {}
    deferred_umbrellas: List[str] = []
    has_thriller_gialli_umbrella = False

    for raw_part in _OUTER_SPLIT_RE.split(raw_genres):
        piece = raw_part.strip()
        if not piece:
            continue
        norm_piece = normalize_book_text(piece, 100)
        if norm_piece in _THRILLER_GIALLI_UMBRELLA_NORMS:
            has_thriller_gialli_umbrella = True
            continue
        if norm_piece in _UMBRELLA_COMPOUND_NORMS:
            deferred_umbrellas.append(norm_piece)
            continue
        _match_single_piece(
            piece,
            allow_unknown=allow_unknown,
            specific=specific,
            generic=generic,
            labels=labels,
            weights=weights,
        )

    # Ombrello "Thriller e gialli": vale 1 solo genere (MAI 2) e assegna Giallo SOLO se già confermato da altra voce
    if has_thriller_gialli_umbrella and ("giallo" not in specific and "thriller" not in specific):
        _add_canonical("thriller", specific, labels, weights)

    for umb_norm in deferred_umbrellas:
        targets = COMPOUND_GENRE_ALIAS_MAP.get(umb_norm, ())
        if not any(t in specific for t in targets):
            for ckey in targets:
                _add_canonical(ckey, specific, labels, weights)

    return ParsedBookGenres(frozenset(specific), frozenset(generic), labels, weights)


def extract_open_library_genres(raw_subjects: Sequence[str], *, max_genres: int = 5) -> Optional[str]:
    """Estrae i soli generi reali da un lungo elenco `subject` di Open Library scartando il rumore."""
    if not raw_subjects:
        return None
    specific: Set[str] = set()
    generic: Set[str] = set()
    labels: Dict[str, str] = {}
    weights: Dict[str, int] = {}
    has_thriller_gialli_umbrella = False

    sample = [str(x or "").strip() for x in raw_subjects[:100] if str(x or "").strip()]
    # Se Open Library contiene sottovoci disciplinari tipo "Physics--history" o "Physics, history",
    # il tag isolato "History" è una sottovoce LCC della disciplina, non un libro di Storia.
    suppress_bare_history = any(_DISCIPLINE_HISTORY_RE.match(s) for s in sample)

    for text in sample:
        if is_non_genre_noise(text) or _PAREN_NOISE_RE.search(text):
            continue
        if suppress_bare_history and normalize_book_text(text, 80) == "history":
            continue
        # Se usa sottovoci LCC `--` (es. "Physics--history--20th century"), conta solo la disciplina primaria prima di `--`
        effective_text = text.split("--", 1)[0].strip() if "--" in text else text
        if _DISCIPLINE_HISTORY_RE.match(text):
            effective_text = re.split(r"--|,", text, maxsplit=1)[0].strip()
        for sub in _OUTER_SPLIT_RE.split(effective_text):
            piece = sub.strip()
            if not piece:
                continue
            norm_p = normalize_book_text(piece, 100)
            if suppress_bare_history and norm_p == "history":
                continue
            if norm_p in _THRILLER_GIALLI_UMBRELLA_NORMS:
                has_thriller_gialli_umbrella = True
                continue
            _match_single_piece(
                piece,
                allow_unknown=False,
                specific=specific,
                generic=generic,
                labels=labels,
                weights=weights,
            )

    if has_thriller_gialli_umbrella and ("giallo" not in specific and "thriller" not in specific):
        _add_canonical("thriller", specific, labels, weights)

    # Se il libro è chiaramente narrativa storica (`romanzo_storico`), evita il doppione saggistico `storia` da OL `History`
    if "romanzo_storico" in specific and "storia" in specific and "saggistica" not in specific:
        specific.discard("storia")

    parsed = ParsedBookGenres(frozenset(specific), frozenset(generic), labels, weights)
    chosen = parsed.display_labels(include_generic_fallback=True)[:max_genres]
    return ", ".join(chosen)[:255] if chosen else None


def score_shared_genres(
    open_genres: ParsedBookGenres,
    candidate_genres: ParsedBookGenres,
) -> Tuple[int, int, int, Tuple[str, ...]]:
    """Restituisce `(specific_count, generic_count, specificity_sum, ordered_labels)`."""
    shared_specific = open_genres.specific_keys & candidate_genres.specific_keys
    if shared_specific:
        ranked = sorted(
            shared_specific,
            key=lambda k: (
                -open_genres.specificity_by_key.get(k, CANONICAL_GENRE_SPECIFICITY.get(k, _UNKNOWN_SPECIFICITY)),
                open_genres.labels_by_key.get(k, CANONICAL_GENRE_LABELS.get(k, k)).lower(),
                k,
            ),
        )
        spec_sum = sum(
            open_genres.specificity_by_key.get(k, CANONICAL_GENRE_SPECIFICITY.get(k, _UNKNOWN_SPECIFICITY))
            for k in ranked
        )
        labels = tuple(open_genres.labels_by_key.get(k, CANONICAL_GENRE_LABELS.get(k, k)) for k in ranked)
        return len(ranked), 0, spec_sum, labels

    shared_generic = open_genres.generic_keys & candidate_genres.generic_keys
    if shared_generic:
        ranked_g = sorted(
            shared_generic,
            key=lambda k: (open_genres.labels_by_key.get(k, CANONICAL_GENRE_LABELS.get(k, k)).lower(), k),
        )
        labels_g = tuple(open_genres.labels_by_key.get(k, CANONICAL_GENRE_LABELS.get(k, k)) for k in ranked_g)
        return 0, len(ranked_g), len(ranked_g) * 10, labels_g

    return 0, 0, 0, ()


def format_shared_genres_reason(shared_labels: Iterable[str], *, max_names: int = 3) -> str:
    """Motivo utente in italiano: `'Generi in comune: Giallo, Storico'` (massimo 3 nomi)."""
    chosen = [lbl.strip() for lbl in shared_labels if lbl and lbl.strip()][:max_names]
    return f"Generi in comune: {', '.join(chosen)}" if chosen else "Genere simile"


@lru_cache(maxsize=512)
def normalize_genres_string(
    raw_genres: Optional[str],
    *,
    max_genres: int = 5,
    allow_unknown: bool = True,
) -> Optional[str]:
    """
    Normalizza una stringa generi applicando la tabella unificata e le regole ombrello
    (es. `'Fantasy, Fantascienza e fantasy'` -> `'Fantasy'`), per scheda libro e filtri.
    """
    if not raw_genres or not raw_genres.strip():
        return None
    parsed = parse_book_genres(raw_genres, allow_unknown=allow_unknown)
    labels = parsed.display_labels(include_generic_fallback=True)[:max_genres]
    return ", ".join(labels)[:255] if labels else None
