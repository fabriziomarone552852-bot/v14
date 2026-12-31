"""
Utility pure Python per normalizzazione testo, troncamento sicuro UTF-8 (`SQL_ASCII`),
validazione ISBN-10/13 con cifra di controllo e mascheramento segreti.

Sia `family-smart` sia `test-smart` su PostgreSQL 17 usano `server_encoding = SQL_ASCII`:
- `VARCHAR(N)` su `SQL_ASCII` conta i **byte**, non i caratteri Unicode.
- `LOWER()` / `UPPER()` / `ILIKE` in SQL non normalizzano i caratteri accentati in `SQL_ASCII`.
Tutte le normalizzazioni (titoli, autori, saghe) e i tagli `VARCHAR` avvengono quindi
interamente in Python tramite questi helper.
"""
from __future__ import annotations

from dataclasses import dataclass
from datetime import date, datetime
import re
import unicodedata
from typing import Iterable, Optional, Tuple

_NON_ALNUM_RE = re.compile(r"[^a-z0-9]+")
_ISBN_CLEAN_RE = re.compile(r"[^0-9Xx]")
_ISBN_PREFIX_RE = re.compile(r"^\s*isbn(?:[- ]?(?:10|13))?\s*[:#]?\s*", re.IGNORECASE)
_ISBN_CHARS_ONLY_RE = re.compile(r"^[0-9Xx\-\s]+$")


@dataclass(frozen=True)
class IsbnQueryResult:
    """Esito del parsing di una query rispetto al formato ISBN-10 / ISBN-13."""

    is_isbn_candidate: bool
    valid: bool
    isbn_13: Optional[str] = None
    isbn_10: Optional[str] = None
    error: Optional[str] = None


def utf8_safe_truncate(value: Optional[str], max_bytes: int) -> Optional[str]:
    """
    Tronca `value` affinché la sua codifica UTF-8 occupi al massimo `max_bytes` byte,
    senza mai tagliare a metà un carattere multi-byte (accenti, emoji, simboli, CJK/cirillico).
    """
    if value is None:
        return None
    if max_bytes <= 0:
        return ""
    raw = value.encode("utf-8")
    if len(raw) <= max_bytes:
        return value
    cut = raw[:max_bytes]
    return cut.decode("utf-8", errors="ignore")


def normalize_book_text(value: Optional[str], max_bytes: int = 300) -> str:
    """
    Normalizza un titolo, autore o nome saga in puro Python:
    - NFKC + casefold
    - rimozione diacritici sui caratteri latini
    - preserva caratteri alfanumerici non latini (es. giapponese, cirillico, greco, arabo)
      così titoli non latini non collassano in stringa vuota
    - compatta punteggiatura/apostrofi/spazi in un singolo spazio.
    """
    if not value:
        return ""
    nfkc = unicodedata.normalize("NFKC", value).casefold()
    decomposed = unicodedata.normalize("NFKD", nfkc)
    chars: list[str] = []
    for ch in decomposed:
        if unicodedata.combining(ch):
            continue
        if ch.isalnum():
            chars.append(ch)
        else:
            chars.append(" ")
    compact = " ".join("".join(chars).split())
    return utf8_safe_truncate(compact, max_bytes) or ""


def extract_primary_author_norm(authors: Optional[Iterable[str]], max_bytes: int = 200) -> Optional[str]:
    """Estrae e normalizza il primo autore non vuoto (per indici e raggruppamento visivo)."""
    if not authors:
        return None
    for raw in authors:
        norm = normalize_book_text(raw, max_bytes=max_bytes)
        if norm:
            return norm
    return None


_LEADING_ARTICLE_WORDS = frozenset(
    {
        "il", "lo", "la", "i", "gli", "le", "un", "uno", "una", "l",
        "the", "a", "an",
        "le", "la", "les", "un", "une", "des",
        "el", "la", "los", "las", "una",
        "der", "die", "das", "ein", "eine",
    }
)
_SUBTITLE_SPLIT_RE = re.compile(r"(?:\s*[:—–]\s*|\s+-\s+|,\s+or\s+|,\s+ovvero\s+|\s*\([^)]*\)\s*$)", re.IGNORECASE)
_EDITION_PAREN_RE = re.compile(
    r"\s*\((?:[^)]*\b(?:"
    r"illustrat[oaie]?|illustrazioni|edizione|edition|enhanced|annotated|deluxe|special|"
    r"collector'?s?|integrale|unabridged|abridged|audiolibro|audiobook|ebook|e-book|"
    r"tascabile|brossura|copertina\s+rigida|hardcover|paperback|classici|omnibus|"
    r"nuova\s+traduzione|nuova\s+edizione|riveduta|ampliata"
    r")\b[^)]*)\)\s*$",
    re.IGNORECASE,
)
_EDITION_TRAIL_RE = re.compile(
    r"(?:\s*[.:—–-]\s+|\s+-\s+)(?:"
    r"illustrat[oaie]?\b.*|"
    r"illustrazioni\b.*|"
    r"con\s+(?:le\s+)?illustrazioni\b.*|"
    r"con\s+\d+\s+illustrazioni\b.*|"
    r"(?:edizione|ediz\.?)\s+(?:illustrata|annotata|integrale|speciale|definitiva|critica|deluxe|nuova|riveduta|a\s+colori|numerata|limitata)\b.*|"
    r"audiolibro\b.*|"
    r"nuova\s+(?:edizione|traduzione)\b.*|"
    r"enhanced\s+edition\b.*|"
    r"annotated\s+edition\b.*|"
    r"deluxe\s+edition\b.*|"
    r"testo\s+integrale\b.*|"
    r"a\s+cura\s+di\b.*|"
    r"traduzione\s+di\b.*"
    r")$",
    re.IGNORECASE,
)


def normalize_author_canonical_key(name: Optional[str], max_bytes: int = 160) -> str:
    """
    Normalizza il nome di un autore unificando varianti di iniziali, punti, accenti e spazi:
    es. `'J.K. Rowling'` == `'J. K. Rowling'` -> `'jk rowling'`,
    `'J.R.R. Tolkien'` == `'J. R. R. Tolkien'` -> `'jrr tolkien'`.
    Preserva alfabeti non latini.
    """
    norm = normalize_book_text(name, max_bytes=max_bytes)
    if not norm:
        return ""
    tokens = norm.split()
    merged: list[str] = []
    idx = 0
    while idx < len(tokens):
        if len(tokens[idx]) == 1 and tokens[idx].isalpha():
            run: list[str] = []
            while idx < len(tokens) and len(tokens[idx]) == 1 and tokens[idx].isalpha():
                run.append(tokens[idx])
                idx += 1
            merged.append("".join(run))
        else:
            merged.append(tokens[idx])
            idx += 1
    return utf8_safe_truncate(" ".join(merged), max_bytes) or ""


def core_title_without_articles(title: Optional[str], max_bytes: int = 200) -> str:
    """
    Estrae il nucleo del titolo rimuovendo sottotitoli, parentesi di serie e articoli iniziali
    multilingua (IT/EN/FR/ES/DE): es. `'Lo Hobbit'` e `'The Hobbit, or There and Back Again'`
    producono entrambi `'hobbit'`. Usato per escludere traduzioni/edizioni dello stesso libro.
    """
    if not title or not title.strip():
        return ""
    head = _SUBTITLE_SPLIT_RE.split(title.strip(), maxsplit=1)[0].strip() or title.strip()
    norm = normalize_book_text(head, max_bytes=max_bytes)
    if not norm:
        return ""
    tokens = norm.split()
    while len(tokens) > 1 and tokens[0] in _LEADING_ARTICLE_WORDS:
        tokens = tokens[1:]
    return " ".join(tokens)


def normalize_edition_grouping_title(title: Optional[str], max_bytes: int = 200) -> str:
    """
    Normalizza un titolo rimuovendo SOLO i descrittori di edizione (es. `(illustrato)`,
    `(Enhanced Edition)`, `. Illustrato dall'autore`, `. Illustrazioni di Alan Lee`,
    `Edizione integrale`), preservando intatti i sottotitoli di contenuto
    (es. `Lo Hobbit e la filosofia`, `Lo Hobbit: La desolazione di Smaug`, `Lo Hobbit. Un viaggio inaspettato`).
    """
    if not title or not title.strip():
        return ""
    cleaned = title.strip()
    for _ in range(3):
        next_val = _EDITION_PAREN_RE.sub("", cleaned).strip()
        next_val = _EDITION_TRAIL_RE.sub("", next_val).strip()
        next_val = next_val.rstrip(".:;-–— ").strip()
        if next_val == cleaned or not next_val:
            break
        cleaned = next_val
    return normalize_book_text(cleaned or title, max_bytes=max_bytes)


def visual_group_key(title: Optional[str], authors: Optional[Iterable[str]]) -> str:
    """Chiave di raggruppamento solo visivo `(titolo_edizione_normalizzato, autore_canonico)`."""
    from backend.domains.trackers.book_author_identity import author_family_group_key

    t_norm = normalize_edition_grouping_title(title, max_bytes=200)
    a_norm = ""
    if authors:
        for raw in authors:
            ak = author_family_group_key(raw)
            if ak:
                a_norm = ak
                break
    return f"{t_norm}|{a_norm}"


def clean_isbn(raw: Optional[str]) -> Optional[str]:
    """Pulisce un ISBN rimuovendo prefisso 'ISBN', trattini e spazi; restituisce None se lunghezza != 10/13."""
    if not raw:
        return None
    stripped = _ISBN_PREFIX_RE.sub("", raw.strip())
    cleaned = _ISBN_CLEAN_RE.sub("", stripped).upper()
    return cleaned if len(cleaned) in (10, 13) else None


def validate_isbn10(raw: Optional[str]) -> Optional[str]:
    """Verifica formato e cifra di controllo di un ISBN-10; restituisce i 10 caratteri puliti o None."""
    cleaned = clean_isbn(raw)
    if not cleaned or len(cleaned) != 10:
        return None
    if not cleaned[:9].isdigit():
        return None
    last = cleaned[9]
    if last != "X" and not last.isdigit():
        return None
    total = 0
    for idx in range(9):
        total += (10 - idx) * int(cleaned[idx])
    total += 10 if last == "X" else int(last)
    return cleaned if total % 11 == 0 else None


def validate_isbn13(raw: Optional[str]) -> Optional[str]:
    """Verifica formato (`978`/`979`) e cifra di controllo di un ISBN-13; restituisce le 13 cifre o None."""
    cleaned = clean_isbn(raw)
    if not cleaned or len(cleaned) != 13 or not cleaned.isdigit():
        return None
    if not (cleaned.startswith("978") or cleaned.startswith("979")):
        return None
    total = sum(int(ch) * (1 if idx % 2 == 0 else 3) for idx, ch in enumerate(cleaned[:12]))
    expected_check = (10 - (total % 10)) % 10
    return cleaned if int(cleaned[12]) == expected_check else None


def isbn10_to_isbn13(isbn_10: Optional[str]) -> Optional[str]:
    """Converte un ISBN-10 valido (cifra di controllo verificata) in ISBN-13 (`978...`)."""
    valid10 = validate_isbn10(isbn_10)
    if not valid10:
        return None
    prefix12 = "978" + valid10[:9]
    total = sum(int(ch) * (1 if idx % 2 == 0 else 3) for idx, ch in enumerate(prefix12))
    check = (10 - (total % 10)) % 10
    return f"{prefix12}{check}"


def normalize_isbn10(isbn_10: Optional[str]) -> Optional[str]:
    """Restituisce l'ISBN-10 pulito solo se valido (cifra di controllo corretta)."""
    return validate_isbn10(isbn_10)


def normalize_isbn13(isbn_13: Optional[str], isbn_10: Optional[str] = None) -> Optional[str]:
    """Restituisce ISBN-13 valido (da `isbn_13` o convertendo un `isbn_10` valido)."""
    valid13 = validate_isbn13(isbn_13)
    if valid13:
        return valid13
    return isbn10_to_isbn13(isbn_10)


def normalize_isbn_pair(
    isbn_13: Optional[str],
    isbn_10: Optional[str] = None,
) -> Tuple[Optional[str], Optional[str]]:
    """Valida e normalizza la coppia `(isbn_10, isbn_13)` convertendo ISBN-10 -> ISBN-13."""
    valid10 = validate_isbn10(isbn_10)
    valid13 = validate_isbn13(isbn_13) or (isbn10_to_isbn13(valid10) if valid10 else None)
    return valid10, valid13


def parse_isbn_query(raw: Optional[str]) -> IsbnQueryResult:
    """
    Analizza una stringa di ricerca per distinguere:
    - testo normale (es. 'Il nome della rosa', '1984') -> `is_isbn_candidate=False`
    - ISBN valido (ISBN-10 o ISBN-13, con spazi/trattini o prefisso 'ISBN') -> `valid=True` + `isbn_13`
    - ISBN malformato o con cifra di controllo errata -> `is_isbn_candidate=True, valid=False, error=...`
    """
    if not raw or not raw.strip():
        return IsbnQueryResult(is_isbn_candidate=False, valid=False)

    trimmed = raw.strip()
    has_isbn_prefix = bool(_ISBN_PREFIX_RE.match(trimmed))
    body = _ISBN_PREFIX_RE.sub("", trimmed).strip()

    if not body:
        if has_isbn_prefix:
            return IsbnQueryResult(
                is_isbn_candidate=True,
                valid=False,
                error="Codice ISBN incompleto: inserisci un ISBN-10 o ISBN-13 valido.",
            )
        return IsbnQueryResult(is_isbn_candidate=False, valid=False)

    if not _ISBN_CHARS_ONLY_RE.match(body):
        if has_isbn_prefix:
            return IsbnQueryResult(
                is_isbn_candidate=True,
                valid=False,
                error="Codice ISBN non valido: sono ammessi solo cifre, trattini, spazi e 'X' finale per ISBN-10.",
            )
        return IsbnQueryResult(is_isbn_candidate=False, valid=False)

    compact = _ISBN_CLEAN_RE.sub("", body).upper()
    # Titoli puramente numerici brevi (es. '1984', '2001', '1900') non sono candidati ISBN
    is_candidate = (
        has_isbn_prefix
        or len(compact) in (10, 13)
        or (len(compact) in (11, 12, 14) and compact.startswith(("978", "979")))
        or (len(compact) == 9 and "-" in body)
    )
    if not is_candidate:
        return IsbnQueryResult(is_isbn_candidate=False, valid=False)

    if len(compact) == 13:
        valid13 = validate_isbn13(compact)
        if valid13:
            return IsbnQueryResult(is_isbn_candidate=True, valid=True, isbn_13=valid13)
        return IsbnQueryResult(
            is_isbn_candidate=True,
            valid=False,
            error="Codice ISBN-13 non valido: controlla il prefisso (978/979) e la cifra finale.",
        )

    if len(compact) == 10:
        valid10 = validate_isbn10(compact)
        if valid10:
            return IsbnQueryResult(
                is_isbn_candidate=True,
                valid=True,
                isbn_10=valid10,
                isbn_13=isbn10_to_isbn13(valid10),
            )
        return IsbnQueryResult(
            is_isbn_candidate=True,
            valid=False,
            error="Codice ISBN-10 non valido: controlla la cifra finale.",
        )

    return IsbnQueryResult(
        is_isbn_candidate=True,
        valid=False,
        error="Lunghezza ISBN non valida: inserisci un codice ISBN-10 (10 caratteri) o ISBN-13 (13 cifre).",
    )


def sanitize_secret_from_text(text: str, secret: Optional[str]) -> str:
    """Rimuove qualsiasi occorrenza di un segreto da messaggi di log o errore."""
    if not text or not secret:
        return text
    return text.replace(secret, "***")


def parse_year(date_str: Optional[str]) -> Optional[int]:
    """Estrae un anno plausibile (1000..2100) da una stringa data bibliografica."""
    if not date_str:
        return None
    match = re.search(r"(\d{4})", str(date_str))
    if not match:
        return None
    year = int(match.group(1))
    return year if 1000 <= year <= 2100 else None


def parse_iso_date(raw: Optional[str]) -> Optional[date]:
    """Converte una stringa ISO (`YYYY-MM-DD` o timestamp ISO) in `date`, altrimenti None."""
    if not raw:
        return None
    txt = str(raw).strip()
    try:
        if "T" in txt:
            return datetime.fromisoformat(txt.replace("Z", "+00:00")).date()
        if len(txt) == 10 and txt[4] == "-" and txt[7] == "-":
            return date.fromisoformat(txt)
    except ValueError:
        return None
    return None
