"""
Utility pure Python per normalizzazione testo e troncamento sicuro UTF-8 (`SQL_ASCII`).

Sia `family-smart` sia `test-smart` su PostgreSQL 17 usano `server_encoding = SQL_ASCII`:
- `VARCHAR(N)` su `SQL_ASCII` conta i **byte**, non i caratteri Unicode.
- `LOWER()` / `UPPER()` / `ILIKE` in SQL non normalizzano i caratteri accentati in `SQL_ASCII`.
Tutte le normalizzazioni (titoli, autori, saghe) e i tagli `VARCHAR` avvengono quindi
interamente in Python tramite questi helper.
"""
from __future__ import annotations

import re
import unicodedata
from typing import Optional

_NON_ALNUM_RE = re.compile(r"[^a-z0-9]+")
_ISBN_CLEAN_RE = re.compile(r"[^0-9Xx]")


def utf8_safe_truncate(value: Optional[str], max_bytes: int) -> Optional[str]:
    """
    Tronca `value` affinché la sua codifica UTF-8 occupi al massimo `max_bytes` byte,
    senza mai tagliare a metà un carattere multi-byte (accenti, emoji, simboli).
    """
    if value is None:
        return None
    if max_bytes <= 0:
        return ""
    raw = value.encode("utf-8")
    if len(raw) <= max_bytes:
        return value
    cut = raw[:max_bytes]
    # Scarta eventuali byte di continuazione/lead incompleti a fine fetta UTF-8
    return cut.decode("utf-8", errors="ignore")


def normalize_book_text(value: Optional[str], max_bytes: int = 300) -> str:
    """
    Normalizza un titolo, autore o nome saga in puro Python:
    NFKC -> casefold -> rimozione diacritici -> solo `[a-z0-9 ]` compattato.
    """
    if not value:
        return ""
    nfkc = unicodedata.normalize("NFKC", value).casefold()
    decomposed = unicodedata.normalize("NFKD", nfkc)
    ascii_only = "".join(ch for ch in decomposed if not unicodedata.combining(ch))
    compact = _NON_ALNUM_RE.sub(" ", ascii_only).strip()
    return utf8_safe_truncate(compact, max_bytes) or ""


def clean_isbn(raw: Optional[str]) -> Optional[str]:
    """Pulisce un ISBN rimuovendo trattini e spazi; restituisce None se vuoto."""
    if not raw:
        return None
    cleaned = _ISBN_CLEAN_RE.sub("", raw).upper()
    return cleaned if len(cleaned) in (10, 13) else None


def isbn10_to_isbn13(isbn_10: Optional[str]) -> Optional[str]:
    """Converte un ISBN-10 valido in ISBN-13 (prefisso 978 + cifra di controllo)."""
    cleaned = clean_isbn(isbn_10)
    if not cleaned or len(cleaned) != 10:
        return None
    core = cleaned[:9]
    if not core.isdigit():
        return None
    prefix12 = "978" + core
    total = sum(int(ch) * (1 if idx % 2 == 0 else 3) for idx, ch in enumerate(prefix12))
    check = (10 - (total % 10)) % 10
    return f"{prefix12}{check}"


def normalize_isbn13(isbn_13: Optional[str], isbn_10: Optional[str] = None) -> Optional[str]:
    """Restituisce ISBN-13 normalizzato (da `isbn_13` o convertendo `isbn_10`)."""
    c13 = clean_isbn(isbn_13)
    if c13 and len(c13) == 13 and c13.isdigit():
        return c13
    return isbn10_to_isbn13(isbn_10)
