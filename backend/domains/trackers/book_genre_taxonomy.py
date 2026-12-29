"""
Tabella unica di unificazione dei generi Libri tra fonti e lingue (v15.10.0 Parte 1 Punto 2).

Regole vincolanti:
- Solo corrispondenze ESATTE su token normalizzati (MAI corrispondenze per parti di parola/substring).
- I generi sconosciuti restano intatti con la loro chiave normalizzata e nome leggibile.
- Ogni genere viene contato UNA SOLA volta per libro anche se presente in lingue/fonti diverse.
- Generi generici (`Narrativa`, `Fiction`, `Libri`, `Romanzo`, ...) sono separati dai generi
  specifici: non contano nel numero di generi in comune finché esistono generi specifici e si
  usano solo se il libro non ha altri generi o se mancano candidati migliori.
- Specificità deterministica per spareggio stabile a parità di numero di generi condivisi.
"""
from __future__ import annotations

from dataclasses import dataclass
import re
from typing import Dict, Iterable, List, Optional, Sequence, Set, Tuple

from backend.domains.trackers.book_text_utils import normalize_book_text

# Mappa esatta: chiave normalizzata -> (canonical_key, etichetta_italiana, peso_specificita)
# Pesi specificità più alti = generi più specifici (vincono a parità di conteggio e `to_read`).
_GENRE_DEFS: Sequence[Tuple[str, str, int, Sequence[str]]] = (
    ("giallo", "Giallo", 85, ("giallo", "gialli", "mystery", "detective", "mystery & detective", "mystery detective", "poliziesco", "crime", "crime fiction", "giallo classico", "whodunit")),
    ("giallo_storico", "Giallo storico", 95, ("giallo storico", "historical mystery", "medieval mystery")),
    ("storico", "Storico", 80, ("storico", "storia", "history", "historical", "historical fiction", "romanzo storico", "narrativa storica", "storica")),
    ("thriller", "Thriller", 78, ("thriller", "thrillers", "suspense", "thrillers & suspense", "thrillers suspense", "psychological thriller", "thriller psicologico", "spy thriller", "spionaggio", "espionage")),
    ("fantasy", "Fantasy", 80, ("fantasy", "fantastico", "fantasy fiction", "epic fantasy", "high fantasy", "urban fantasy", "dark fantasy", "sword and sorcery")),
    ("fantascienza", "Fantascienza", 84, ("fantascienza", "science fiction", "sci fi", "scifi", "space opera", "cyberpunk", "hard science fiction")),
    ("distopia", "Distopia", 92, ("distopia", "distopico", "dystopian", "dystopian fiction", "dystopia", "post apocalyptic", "post apocalittico")),
    ("horror", "Horror", 86, ("horror", "orrore", "horror fiction", "gothic", "gotico", "gothic fiction", "soprannaturale", "supernatural")),
    ("rosa", "Rosa", 75, ("rosa", "romance", "romanzo rosa", "narrativa rosa", "love stories", "romantico", "contemporary romance", "historical romance")),
    ("avventura", "Avventura", 72, ("avventura", "adventure", "action & adventure", "action adventure", "azione e avventura", "adventure fiction", "azione", "action")),
    ("biografia", "Biografia", 82, ("biografia", "biografie", "biography", "autobiografia", "autobiography", "biography & autobiography", "biography autobiography", "memoir", "memorie")),
    ("saggistica", "Saggistica", 70, ("saggistica", "saggio", "saggi", "essays", "non fiction", "nonfiction", "saggistica generale")),
    ("filosofia", "Filosofia", 90, ("filosofia", "philosophy", "etica", "ethics")),
    ("psicologia", "Psicologia", 88, ("psicologia", "psychology", "self help", "crescita personale", "self improvement")),
    ("scienza", "Scienza", 88, ("scienza", "scienze", "science", "divulgazione scientifica", "popular science", "fisica", "physics", "astronomia", "astronomy", "biologia", "biology")),
    ("poesia", "Poesia", 90, ("poesia", "poesie", "poetry")),
    ("fumetti", "Fumetti", 88, ("fumetti", "fumetto", "comics", "graphic novel", "graphic novels", "comics & graphic novels", "comics graphic novels", "manga")),
    ("classici", "Classici", 76, ("classici", "classics", "classic", "classic literature", "letteratura classica", "classics of literature")),
    ("ragazzi", "Ragazzi", 74, ("ragazzi", "young adult", "young adult fiction", "ya", "juvenile fiction", "narrativa per ragazzi", "bambini", "children", "children s books")),
    ("umorismo", "Umorismo", 84, ("umorismo", "humor", "humour", "commedia", "comedy", "satira", "satire", "umoristico")),
    ("drammatico", "Drammatico", 72, ("drammatico", "dramma", "drama", "teatro", "plays")),
    ("religione", "Religione", 86, ("religione", "religion", "spiritualita", "spirituality", "teologia", "theology")),
    ("viaggi", "Viaggi", 85, ("viaggi", "viaggio", "travel", "letteratura di viaggio", "travel writing")),
    ("arte", "Arte", 87, ("arte", "art", "architettura", "architecture", "storia dell arte", "art history", "musica", "music", "cinema", "performing arts")),
    ("cucina", "Cucina", 89, ("cucina", "cooking", "gastronomia", "food", "ricette", "recipes")),
    ("economia", "Economia", 86, ("economia", "economics", "business", "business & economics", "business economics", "finanza", "finance", "management")),
    ("politica", "Politica", 86, ("politica", "politics", "political science", "scienze politiche", "geopolitica", "geopolitics")),
    ("tecnologia", "Tecnologia", 88, ("tecnologia", "technology", "informatica", "computers", "computer science", "programming", "programmazione", "engineering", "ingegneria")),
    ("mistero", "Mistero", 83, ("mistero", "misteri", "enigma", "occulto", "esoterismo")),
)

_GENERIC_DEFS: Sequence[Tuple[str, str, Sequence[str]]] = (
    ("narrativa", "Narrativa", ("narrativa", "fiction", "general fiction", "literary fiction", "narrativa generale", "narrativa contemporanea", "contemporary fiction", "narrativa moderna", "romanzo", "romanzi", "novel", "novels", "letteratura", "literature", "general", "generale")),
    ("libri", "Libri", ("libri", "libro", "books", "book", "ebook", "ebooks", "audiobook", "audiobooks")),
)

EXACT_GENRE_ALIAS_MAP: Dict[str, Tuple[str, str, int]] = {}
CANONICAL_GENRE_LABELS: Dict[str, str] = {}
CANONICAL_GENRE_SPECIFICITY: Dict[str, int] = {}
GENERIC_GENRE_ALIAS_MAP: Dict[str, Tuple[str, str]] = {}
GENERIC_GENRE_KEYS: Set[str] = set()

for _ckey, _label, _weight, _aliases in _GENRE_DEFS:
    CANONICAL_GENRE_LABELS[_ckey] = _label
    CANONICAL_GENRE_SPECIFICITY[_ckey] = _weight
    for _al in _aliases:
        _norm = normalize_book_text(_al, 80)
        if _norm:
            EXACT_GENRE_ALIAS_MAP[_norm] = (_ckey, _label, _weight)

for _gkey, _glabel, _galiases in _GENERIC_DEFS:
    GENERIC_GENRE_KEYS.add(_gkey)
    CANONICAL_GENRE_LABELS[_gkey] = _glabel
    CANONICAL_GENRE_SPECIFICITY[_gkey] = 10
    for _gal in _galiases:
        _gnorm = normalize_book_text(_gal, 80)
        if _gnorm:
            GENERIC_GENRE_ALIAS_MAP[_gnorm] = (_gkey, _glabel)

_SPLIT_RE = re.compile(r"[,;/|]+")
_UNKNOWN_SPECIFICITY = 82  # Generi sconosciuti di nicchia restano specifici


@dataclass(frozen=True)
class ParsedBookGenres:
    specific_keys: frozenset[str]
    generic_keys: frozenset[str]
    labels_by_key: Dict[str, str]
    specificity_by_key: Dict[str, int]

    def has_any(self) -> bool:
        return bool(self.specific_keys or self.generic_keys)


def _format_unknown_label(raw_token: str) -> str:
    cleaned = " ".join(raw_token.strip().split())
    if not cleaned:
        return ""
    return cleaned[0].upper() + cleaned[1:]


def parse_book_genres(raw_genres: Optional[str]) -> ParsedBookGenres:
    """
    Normalizza una stringa di generi usando SOLO corrispondenze esatte (zero substring).
    Ogni genere canonico compare una sola volta anche se scritto in più lingue/sinonimi.
    """
    if not raw_genres or not raw_genres.strip():
        return ParsedBookGenres(frozenset(), frozenset(), {}, {})

    specific: Set[str] = set()
    generic: Set[str] = set()
    labels: Dict[str, str] = {}
    weights: Dict[str, int] = {}

    for raw_part in _SPLIT_RE.split(raw_genres):
        piece = raw_part.strip()
        if not piece:
            continue
        norm = normalize_book_text(piece, 80)
        if len(norm) < 2:
            continue

        if norm in GENERIC_GENRE_ALIAS_MAP:
            gkey, glabel = GENERIC_GENRE_ALIAS_MAP[norm]
            generic.add(gkey)
            labels.setdefault(gkey, glabel)
            weights.setdefault(gkey, 10)
            continue

        if norm in EXACT_GENRE_ALIAS_MAP:
            ckey, clabel, cweight = EXACT_GENRE_ALIAS_MAP[norm]
            specific.add(ckey)
            labels.setdefault(ckey, clabel)
            weights.setdefault(ckey, cweight)
            continue

        # Genere sconosciuto: resta intatto (nessun match per parti di parola!)
        specific.add(norm)
        labels.setdefault(norm, _format_unknown_label(piece))
        weights.setdefault(norm, _UNKNOWN_SPECIFICITY)

    return ParsedBookGenres(
        specific_keys=frozenset(specific),
        generic_keys=frozenset(generic),
        labels_by_key=labels,
        specificity_by_key=weights,
    )


def score_shared_genres(
    open_genres: ParsedBookGenres,
    candidate_genres: ParsedBookGenres,
) -> Tuple[int, int, int, Tuple[str, ...]]:
    """
    Restituisce `(specific_count, generic_count, specificity_sum, ordered_labels)`:
    - `specific_count`: numero di generi specifici in comune (deduplicati tra lingue/fonti);
    - `generic_count`: numero di generi generici in comune (usati solo come fallback);
    - `specificity_sum`: somma dei pesi di specificità dei generi condivisi (spareggio stabile);
    - `ordered_labels`: etichette italiane ordinate per specificità decrescente, poi alfabetico.
    """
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
    if not chosen:
        return "Genere simile"
    return f"Generi in comune: {', '.join(chosen)}"
