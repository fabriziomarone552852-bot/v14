"""
Helper puri di parsing e formattazione dei giudizi personali sulle marche (`v15.9.18`).

Specchio 1:1 di `parseBrandPreference` e `formatBrandPreference` in
`frontend/src/utils/shoppingBrandPreference.ts`, usati per la retrocompatibilita' con
client `v15.9.17` e precedenti.
"""
from __future__ import annotations

import re
from typing import Optional, Tuple

VALID_BRAND_SENTIMENTS = frozenset({"positive", "negative", "neutral"})

_POSITIVE_PREFIX_RE = re.compile(r"^(?:👍|\[\+\]|consigliato:?|gradito:?)\s*", re.IGNORECASE)
_NEGATIVE_PREFIX_RE = re.compile(
    r"^(?:👎|\[-\]|sconsigliato:?|da evitare:?|non comprare:?|non ricomprare:?)\s*",
    re.IGNORECASE,
)
_LEADING_SEP_RE = re.compile(r"^[-–—:]\s*")

_NEGATIVE_KEYWORDS = (
    "non ricomprare",
    "non comprare",
    "non buono",
    "pessimo",
    "sconsigliato",
    "da evitare",
    "sgradevole",
    "troppo acido",
    "scadente",
)
_POSITIVE_KEYWORDS = (
    "da ricomprare",
    "buono",
    "buona",
    "ottimo",
    "ottima",
    "consigliato",
    "consigliata",
    "preferito",
    "gradito",
)


def parse_legacy_brand_notes(raw_notes: Optional[str]) -> Optional[Tuple[str, Optional[str]]]:
    """Estrae `(sentiment, testo_pulito)` da una stringa `notes` legacy o restituisce `None` se vuota."""
    if not raw_notes or not raw_notes.strip():
        return None
    raw = raw_notes.strip()
    low = raw.lower()

    if (
        raw.startswith("👍")
        or raw.startswith("[+]")
        or low.startswith("consigliato")
        or low.startswith("gradito")
    ):
        cleaned = _LEADING_SEP_RE.sub("", _POSITIVE_PREFIX_RE.sub("", raw)).strip()
        if cleaned.lower() in ("", "consigliato", "gradito"):
            return ("positive", None)
        return ("positive", cleaned)

    if (
        raw.startswith("👎")
        or raw.startswith("[-]")
        or low.startswith("sconsigliato")
        or low.startswith("da evitare")
        or low.startswith("non comprare")
        or low.startswith("non ricomprare")
    ):
        cleaned = _LEADING_SEP_RE.sub("", _NEGATIVE_PREFIX_RE.sub("", raw)).strip()
        if cleaned.lower() in ("", "da evitare", "sconsigliato", "non comprare", "non ricomprare"):
            return ("negative", None)
        return ("negative", cleaned)

    if any(kw in low for kw in _NEGATIVE_KEYWORDS):
        return ("negative", raw)

    if any(kw in low for kw in _POSITIVE_KEYWORDS):
        return ("positive", raw)

    return ("neutral", raw)


def format_legacy_brand_notes(sentiment: str, notes: Optional[str]) -> Optional[str]:
    """Compone la stringa formattata `👍/👎 ...` per retrocompatibilita' con i client vecchi."""
    clean = (notes or "").strip()
    if sentiment == "positive":
        return f"👍 {clean}" if clean else "👍 Consigliato"
    if sentiment == "negative":
        return f"👎 {clean}" if clean else "👎 Da evitare"
    return clean or None
