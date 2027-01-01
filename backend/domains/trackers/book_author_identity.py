"""
Identità canonica e compatibilità dei nomi autore per i Libri (Blocco 7B-2-BIS Punto 1).

Regole vincolanti:
- Riconosce la stessa persona quando il cognome coincide e nomi/iniziali sono compatibili in ordine
  (es. `'John Ronald Reuel Tolkien'` == `'J. R. R. Tolkien'`, `'George Raymond Richard Martin'` ==
  `'George R. R. Martin'`, `'Joanne Kathleen Rowling'` == `'J. K. Rowling'`).
- Conferma opzionale tramite ID Wikidata o Open Library quando disponibile.
- MAI unire persone diverse: iniziali incompatibili (`C. Tolkien` vs `J. R. R. Tolkien`),
  nomi diversi con stessa iniziale (`John Smith` vs `James Smith`), padre e figlio (`Jr.` / `Sr.` / `II` / `III`),
  o una sola iniziale con cognome senza altra conferma (`J. Smith` vs `John Smith`).
- Restituisce un solo nome noto e pulito ovunque (ricerca, scheda, autore, filtri, statistiche),
  calcolato in lettura con `@lru_cache` senza rallentare e senza modifiche allo schema DB.
"""
from __future__ import annotations

from dataclasses import dataclass
from functools import lru_cache
import re
from typing import Dict, Iterable, List, Optional, Sequence, Tuple

from backend.domains.trackers.book_text_utils import (
    normalize_author_canonical_key,
    normalize_book_text,
)

_GENERATIONAL_SUFFIXES = frozenset({"jr", "sr", "junior", "senior", "ii", "iii", "iv", "v"})
_SURNAME_PARTICLES = frozenset(
    {
        "de", "di", "da", "del", "della", "dello", "degli", "dei", "dal", "dalla",
        "van", "von", "der", "den", "ter", "ten", "le", "la", "du", "des",
        "mc", "mac", "san", "st", "saint", "al", "el", "ben", "ibn",
    }
)
# Nomi d'arte/canonici noti -> forma più riconosciuta mostrata ovunque nell'app
_WELL_KNOWN_CANONICAL_DISPLAY: Dict[str, str] = {
    "jrr tolkien": "J. R. R. Tolkien",
    "john ronald reuel tolkien": "J. R. R. Tolkien",
    "john ronald tolkien": "J. R. R. Tolkien",
    "j r tolkien": "J. R. R. Tolkien",
    "jr tolkien": "J. R. R. Tolkien",
    "jk rowling": "J. K. Rowling",
    "j k rowling": "J. K. Rowling",
    "joanne rowling": "J. K. Rowling",
    "joanne k rowling": "J. K. Rowling",
    "joanne kathleen rowling": "J. K. Rowling",
    "george rr martin": "George R. R. Martin",
    "george raymond richard martin": "George R. R. Martin",
    "grr martin": "George R. R. Martin",
    "cs lewis": "C. S. Lewis",
    "clive staples lewis": "C. S. Lewis",
    "hp lovecraft": "H. P. Lovecraft",
    "howard phillips lovecraft": "H. P. Lovecraft",
    "hg wells": "H. G. Wells",
    "herbert george wells": "H. G. Wells",
    "gk chesterton": "G. K. Chesterton",
    "gilbert keith chesterton": "G. K. Chesterton",
    "em forster": "E. M. Forster",
    "edward morgan forster": "E. M. Forster",
    "jd salinger": "J. D. Salinger",
    "jerome david salinger": "J. D. Salinger",
    "dh lawrence": "D. H. Lawrence",
    "david herbert lawrence": "D. H. Lawrence",
    "ts eliot": "T. S. Eliot",
    "thomas stearns eliot": "T. S. Eliot",
    "pg wodehouse": "P. G. Wodehouse",
    "pelham grenville wodehouse": "P. G. Wodehouse",
    "f scott fitzgerald": "F. Scott Fitzgerald",
    "francis scott fitzgerald": "F. Scott Fitzgerald",
    "aa milne": "A. A. Milne",
    "alan alexander milne": "A. A. Milne",
    "rl stevenson": "Robert Louis Stevenson",
    "ac doyle": "Arthur Conan Doyle",
    "arthur conan doyle": "Arthur Conan Doyle",
    "sir arthur conan doyle": "Arthur Conan Doyle",
    "rl stine": "R. L. Stine",
    "robert lawrence stine": "R. L. Stine",
    "eb white": "E. B. White",
    "elwyn brooks white": "E. B. White",
    "as byatt": "A. S. Byatt",
    "antonia susan byatt": "A. S. Byatt",
    "pd james": "P. D. James",
    "phyllis dorothy james": "P. D. James",
    "nk jemisin": "N. K. Jemisin",
    "nora keita jemisin": "N. K. Jemisin",
    "ve schwab": "V. E. Schwab",
    "victoria elizabeth schwab": "V. E. Schwab",
    "rf kuang": "R. F. Kuang",
    "rebecca f kuang": "R. F. Kuang",
}

_DOTTED_INITIALS_RE = re.compile(r"\b([A-Za-z])\.(?=[A-Za-z]\.)")
_TRAILING_DOT_INITIAL_RE = re.compile(r"\b([A-Za-z])\.([A-Za-z]{2,})")
_HONORIFIC_PREFIXES = frozenset({"sir", "dott", "dr", "prof", "lady", "lord"})


@dataclass(frozen=True)
class AuthorNameParts:
    given_tokens: Tuple[str, ...]
    surname_tokens: Tuple[str, ...]
    suffix: Optional[str]
    canonical_key: str


def _expand_initial_token(tok: str) -> List[str]:
    """Espande un blocco compatto di iniziali pure (es. `'jrr'` se privo di vocali o noto) o lascia il token."""
    if len(tok) == 1:
        return [tok]
    if 2 <= len(tok) <= 4 and tok.isalpha() and not any(ch in "aeiouy" for ch in tok):
        return list(tok)
    return [tok]


@lru_cache(maxsize=2048)
def parse_author_name_parts(raw: Optional[str]) -> AuthorNameParts:
    """Scompone un nome autore in `(nomi/iniziali, cognome, suffisso generazionale, chiave canonica)`."""
    norm = normalize_book_text(raw, 160)
    if not norm:
        return AuthorNameParts((), (), None, "")
    tokens = norm.split()
    while len(tokens) > 1 and tokens[0] in _HONORIFIC_PREFIXES:
        tokens = tokens[1:]

    suffix: Optional[str] = None
    if len(tokens) >= 2 and tokens[-1] in _GENERATIONAL_SUFFIXES:
        raw_suf = tokens.pop()
        suffix = "jr" if raw_suf in ("jr", "junior") else ("sr" if raw_suf in ("sr", "senior") else raw_suf)

    if len(tokens) == 1:
        return AuthorNameParts((), (tokens[0],), suffix, normalize_author_canonical_key(raw, 160))

    # Cognome: ultimo token più eventuali particelle nobiliari/composte immediatamente precedenti
    surname_start = len(tokens) - 1
    while surname_start > 1 and tokens[surname_start - 1] in _SURNAME_PARTICLES:
        surname_start -= 1
    surname_tokens = tuple(tokens[surname_start:])
    raw_given = tokens[:surname_start]

    given_expanded: List[str] = []
    for tok in raw_given:
        given_expanded.extend(_expand_initial_token(tok))

    ckey = normalize_author_canonical_key(" ".join([*given_expanded, *surname_tokens]), 160)
    if suffix:
        ckey = f"{ckey} {suffix}"
    return AuthorNameParts(tuple(given_expanded), surname_tokens, suffix, ckey)


@lru_cache(maxsize=2048)
def canonicalize_author_display_name(raw: Optional[str]) -> str:
    """
    Restituisce il nome canonico più conosciuto e coerente per un autore:
    - `'John Ronald Reuel Tolkien'` -> `'J. R. R. Tolkien'`
    - `'J.K. Rowling'` / `'Joanne Rowling'` -> `'J. K. Rowling'`
    - `'George R.R. Martin'` / `'George Raymond Richard Martin'` -> `'George R. R. Martin'`
    - Mantiene inalterati nomi già puliti (`'Umberto Eco'`, `'Haruki Murakami'`, alfabeti non latini).
    """
    if not raw or not isinstance(raw, str):
        return ""
    cleaned = " ".join(raw.strip().split())
    if not cleaned:
        return ""
    ckey = normalize_author_canonical_key(cleaned, 160)
    if ckey in _WELL_KNOWN_CANONICAL_DISPLAY:
        return _WELL_KNOWN_CANONICAL_DISPLAY[ckey]
    parts = parse_author_name_parts(cleaned)
    if parts.canonical_key in _WELL_KNOWN_CANONICAL_DISPLAY:
        return _WELL_KNOWN_CANONICAL_DISPLAY[parts.canonical_key]

    # Spaziatura coerente delle iniziali puntate: "J.R.R. Tolkien" -> "J. R. R. Tolkien"
    spaced = _DOTTED_INITIALS_RE.sub(r"\1. ", cleaned)
    spaced = _TRAILING_DOT_INITIAL_RE.sub(r"\1. \2", spaced)
    spaced = " ".join(spaced.split())
    # Se dopo spaziatura rientra nei nomi canonici noti, normalizza
    spaced_ck = normalize_author_canonical_key(spaced, 160)
    if spaced_ck in _WELL_KNOWN_CANONICAL_DISPLAY:
        return _WELL_KNOWN_CANONICAL_DISPLAY[spaced_ck]
    return spaced


def canonicalize_authors_list(authors: Optional[Iterable[str]]) -> List[str]:
    """Canonicalizza e deduplica una lista di autori mantenendo l'ordine originale."""
    if not authors:
        return []
    out: List[str] = []
    for raw in authors:
        if not raw or not isinstance(raw, str):
            continue
        subparts = [p.strip() for p in re.split(r"\s+&\s+", raw) if p.strip()] if " & " in raw else [raw]
        for part in subparts:
            disp = canonicalize_author_display_name(part)
            if not disp:
                continue
            if any(are_author_names_compatible(existing, disp) for existing in out):
                continue
            out.append(disp)
    return out


def _tokens_compatible_in_order(a_tokens: Tuple[str, ...], b_tokens: Tuple[str, ...]) -> bool:
    """
    Verifica la compatibilità ordinata tra due sequenze di nomi/iniziali:
    - Due nomi pieni (`len > 1`) nella stessa posizione devono essere IDENTICI (`John` != `James`).
    - Un'iniziale (`len == 1`) combacia con un nome pieno che inizia con quella lettera (`j` == `john`).
    - Una sequenza più corta può combaciare come sottosequenza ordinata SOLO se:
      * non è una singola iniziale contro un cognome (evita `J. Smith` == `John Smith`);
      * il primo token combacia (stesso nome pieno o almeno 2 iniziali compatibili in ordine).
    """
    if not a_tokens or not b_tokens:
        return False

    def _tok_eq(t1: str, t2: str) -> bool:
        if t1 == t2:
            return True
        if len(t1) == 1 and len(t2) > 1:
            return t2[0] == t1
        if len(t2) == 1 and len(t1) > 1:
            return t1[0] == t2
        return False

    shorter, longer = (a_tokens, b_tokens) if len(a_tokens) <= len(b_tokens) else (b_tokens, a_tokens)

    # Guardia anti-omonimi: una sola iniziale (`J. Smith`) NON basta senza conferma ID esterna
    if len(shorter) == 1 and len(shorter[0]) == 1 and shorter != longer:
        return False

    # Stessa lunghezza: ogni posizione deve combaciare (e almeno un nome pieno o >= 2 iniziali)
    if len(shorter) == len(longer):
        if not all(_tok_eq(x, y) for x, y in zip(shorter, longer)):
            return False
        # Evita false unioni tipo `J. Smith` vs `J. Smith` già coperte da exact match,
        # e verifica che non ci siano solo 1 iniziale diversa (impossibile qui)
        return True

    # Lunghezza diversa: il primo nome deve combaciare, e i token della più corta devono apparire
    # in ordine nella più lunga (es. `George Martin` vs `George R. R. Martin`, `J. R. Tolkien` vs `J. R. R. Tolkien`)
    if not _tok_eq(shorter[0], longer[0]):
        return False
    # Se la più corta ha solo 1 token, deve essere un nome pieno (>= 2 char), MAI una singola iniziale
    if len(shorter) == 1 and len(shorter[0]) < 2:
        return False
    # Se la più corta ha un solo nome pieno e la più lunga ha un'iniziale come primo nome (es. "John" vs "J. R. R."),
    # richiedi almeno 2 token sulla più corta per evitare "John Smith" == "J. R. Smith"
    if len(shorter) == 1 and len(longer[0]) == 1:
        return False

    pos = 0
    for tok in shorter:
        found = False
        while pos < len(longer):
            if _tok_eq(tok, longer[pos]):
                found = True
                pos += 1
                break
            pos += 1
        if not found:
            return False
    return True


@lru_cache(maxsize=4096)
def are_author_names_compatible(
    name_a: Optional[str],
    name_b: Optional[str],
    *,
    confirmed_id_match: bool = False,
) -> bool:
    """
    Determina se due stringhe autore rappresentano la stessa persona in modo prudente e deterministico.
    """
    if not name_a or not name_b:
        return False
    if confirmed_id_match:
        return True

    disp_a = canonicalize_author_display_name(name_a)
    disp_b = canonicalize_author_display_name(name_b)
    if disp_a and disp_b and disp_a.casefold() == disp_b.casefold():
        return True

    pa = parse_author_name_parts(disp_a or name_a)
    pb = parse_author_name_parts(disp_b or name_b)
    if not pa.surname_tokens or not pb.surname_tokens:
        return False
    if pa.canonical_key and pa.canonical_key == pb.canonical_key:
        return True
    # Padre/figlio con suffissi generazionali diversi (Jr./Sr./II/III) non vanno MAI uniti
    if pa.suffix != pb.suffix:
        return False
    if pa.surname_tokens != pb.surname_tokens:
        # Supporto ordine cognome-nome (es. "Liu Cixin" vs "Cixin Liu", 2 token esatti >= 2 char ciascuno)
        if (
            len(pa.given_tokens) == 1
            and len(pa.surname_tokens) == 1
            and len(pb.given_tokens) == 1
            and len(pb.surname_tokens) == 1
            and len(pa.given_tokens[0]) >= 2
            and len(pa.surname_tokens[0]) >= 2
            and pa.given_tokens == pb.surname_tokens
            and pa.surname_tokens == pb.given_tokens
        ):
            return True
        return False
    if not pa.given_tokens or not pb.given_tokens:
        return False
    return _tokens_compatible_in_order(pa.given_tokens, pb.given_tokens)


def author_family_group_key(raw: Optional[str]) -> str:
    """
    Chiave compatta per il raggruppamento autore: usa la forma canonica se nota
    (`'John Ronald Reuel Tolkien'` -> `'jrr tolkien'`), altrimenti la chiave canonica.
    """
    disp = canonicalize_author_display_name(raw)
    return normalize_author_canonical_key(disp or raw, 120)


def pick_preferred_author_display(variants: Sequence[str]) -> str:
    """Sceglie tra più varianti compatibili la forma più riconosciuta e leggibile."""
    cleaned = [canonicalize_author_display_name(v) for v in variants if v and v.strip()]
    if not cleaned:
        return ""
    for c in cleaned:
        if normalize_author_canonical_key(c, 160) in _WELL_KNOWN_CANONICAL_DISPLAY:
            return c
    # Preferisci forme con maiuscole corrette e senza punteggiatura sporca
    cleaned.sort(key=lambda s: (1 if "." in s else 0, len(s)), reverse=False)
    return cleaned[0]
