"""Lettore dinamico per il file base quotes.csv con cache basata su mtime."""
from __future__ import annotations

import csv
import io
from dataclasses import dataclass
from pathlib import Path
from threading import Lock
from typing import List, Optional, Tuple


@dataclass(frozen=True)
class BaseQuoteEntry:
    """Rappresenta una singola citazione base letta dal file quotes.csv."""

    ref_id: str
    author: str
    text: str


_FALLBACK_QUOTES: Tuple[BaseQuoteEntry, ...] = (
    BaseQuoteEntry(
        ref_id="1",
        author="Lucio Anneo Seneca",
        text="Non è perché le cose sono difficili che non osiamo, è perché non osiamo che sono difficili.",
    ),
)

_cache_lock = Lock()
_cached_path: Optional[Path] = None
_cached_mtime_ns: Optional[int] = None
_cached_entries: Optional[Tuple[BaseQuoteEntry, ...]] = None


def _resolve_quotes_csv_path() -> Optional[Path]:
    """Individua il file quotes.csv sia in sviluppo locale sia nei container Docker."""
    domain_dir = Path(__file__).resolve().parent
    repo_root = domain_dir.parents[2]
    candidates = [
        repo_root / "frontend" / "public" / "quotes.csv",
        Path.cwd() / "frontend" / "public" / "quotes.csv",
        Path.cwd() / "public" / "quotes.csv",
        Path("/app/frontend/public/quotes.csv"),
    ]
    for candidate in candidates:
        if candidate.is_file():
            return candidate
    return None


def _parse_csv_content(raw_text: str) -> Tuple[BaseQuoteEntry, ...]:
    clean_text = raw_text.lstrip("\ufeff").strip()
    if not clean_text:
        return ()

    lines = [line for line in clean_text.splitlines() if line.strip()]
    if not lines:
        return ()

    header_line = lines[0]
    delimiter = ";" if ";" in header_line else ","
    reader = csv.reader(io.StringIO("\n".join(lines)), delimiter=delimiter, quotechar='"')
    rows = list(reader)
    if not rows:
        return ()

    first_row = [cell.strip().lower() for cell in rows[0]]
    id_idx = first_row.index("id") if "id" in first_row else -1
    author_idx = first_row.index("author") if "author" in first_row else -1
    text_idx = first_row.index("text") if "text" in first_row else -1

    has_header = id_idx != -1 or author_idx != -1 or text_idx != -1
    start_idx = 1 if has_header else 0

    if id_idx == -1:
        id_idx = 0
    if author_idx == -1:
        author_idx = 1
    if text_idx == -1:
        text_idx = 2

    parsed: List[BaseQuoteEntry] = []
    seen_ids: set[str] = set()

    for row_index, fields in enumerate(rows[start_idx:], start=1):
        if len(fields) < 2:
            continue

        raw_id = fields[id_idx].strip() if id_idx < len(fields) else ""
        ref_id = raw_id if raw_id else f"row-{row_index}"
        if ref_id in seen_ids:
            ref_id = f"{ref_id}-{row_index}"
        seen_ids.add(ref_id)

        raw_author = fields[author_idx].strip() if author_idx < len(fields) else ""
        author = raw_author or "Anonimo"
        text = fields[text_idx].strip() if text_idx < len(fields) else ""

        if text:
            parsed.append(BaseQuoteEntry(ref_id=ref_id, author=author, text=text))

    return tuple(parsed)


def load_base_quotes() -> Tuple[BaseQuoteEntry, ...]:
    """Restituisce tutte le citazioni base leggendo quotes.csv (ricaricandolo se modificato)."""
    global _cached_path, _cached_mtime_ns, _cached_entries

    csv_path = _resolve_quotes_csv_path()
    if csv_path is None:
        return _FALLBACK_QUOTES

    try:
        mtime_ns = csv_path.stat().st_mtime_ns
    except OSError:
        return _FALLBACK_QUOTES

    with _cache_lock:
        if (
            _cached_entries is not None
            and _cached_path == csv_path
            and _cached_mtime_ns == mtime_ns
        ):
            return _cached_entries

        try:
            content = csv_path.read_text(encoding="utf-8-sig")
            parsed = _parse_csv_content(content)
            entries = parsed if parsed else _FALLBACK_QUOTES
        except OSError:
            entries = _FALLBACK_QUOTES

        _cached_path = csv_path
        _cached_mtime_ns = mtime_ns
        _cached_entries = entries
        return entries
