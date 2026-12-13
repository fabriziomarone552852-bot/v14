"""
Genre-Overlap Cascade Recommendations Engine (zero Big Book API quota usage):
Ranks recommended books strictly by genre intersection count:
1. All target genres together (e.g., X + Y + Z)
2. All 2-genre combinations interleaved (X + Y, X + Z, Y + Z)
3. Single genres interleaved (X, Y, Z)
Used for:
- Untracked books opened in preview before adding to the catalog (0 Big Book API calls)
- Automatic fallback when Big Book API has no key, misses a title, or hits daily quota (HTTP 402)
"""
from __future__ import annotations

import asyncio
import logging
import re
import time
import unicodedata
from collections import defaultdict
from typing import Dict, List, Optional, Sequence, Tuple

from backend.domains.trackers import book_external_client as ext_client
from backend.domains.trackers.book_schemas import BookRecommendationItem, BookSearchResult

logger = logging.getLogger(__name__)

_STOP_GENRES = {
    "libri",
    "libro",
    "books",
    "book",
    "ebook",
    "ebooks",
    "general",
    "generale",
    "generali",
}

_STOP_GENRE_TOKENS = {
    "libri",
    "libro",
    "books",
    "book",
    "ebook",
    "romanzi",
    "romanzo",
    "narrativa",
    "letteratura",
    "fiction",
    "general",
    "generale",
    "della",
    "dello",
    "delle",
    "degli",
    "altri",
    "altre",
    "stories",
    "novels",
}


def norm_text(value: Optional[str]) -> str:
    if not value:
        return ""
    decomposed = unicodedata.normalize("NFKD", value)
    ascii_only = "".join(ch for ch in decomposed if not unicodedata.combining(ch))
    return re.sub(r"[^a-z0-9]", "", ascii_only.lower())


def _genre_stems(value: Optional[str]) -> set[str]:
    """Extracts meaningful word stems (ignoring generic stopwords) to match Italian/EN genre variants."""
    if not value:
        return set()
    decomposed = unicodedata.normalize("NFKD", value)
    ascii_only = "".join(ch for ch in decomposed if not unicodedata.combining(ch)).lower()
    tokens = re.findall(r"[a-z0-9]{4,}", ascii_only)
    return {t[:6] for t in tokens if t not in _STOP_GENRE_TOKENS}


def titles_overlap(a: str, b: str) -> bool:
    na, nb = norm_text(a), norm_text(b)
    if not na or not nb:
        return False
    return na == nb or (len(na) >= 4 and na in nb) or (len(nb) >= 4 and nb in na)


def parse_genres(raw: Optional[str], max_genres: int = 4) -> List[str]:
    if not raw:
        return []
    parts = re.split(r"[,/|;]", raw)
    out: List[str] = []
    seen: set[str] = set()
    for part in parts:
        cleaned = part.strip()
        norm = norm_text(cleaned)
        if not norm or norm in _STOP_GENRES or norm in seen:
            continue
        seen.add(norm)
        out.append(cleaned)
        if len(out) >= max_genres:
            break
    return out


def _matches_genre(
    target_norm: str,
    target_stems: set[str],
    cand_entries: Sequence[Tuple[str, set[str]]],
) -> bool:
    for cg_norm, cg_stems in cand_entries:
        if cg_norm == target_norm:
            return True
        if len(target_norm) >= 4 and target_norm in cg_norm:
            return True
        if len(cg_norm) >= 4 and cg_norm in target_norm:
            return True
        if target_stems and cg_stems and (target_stems & cg_stems):
            return True
    return False


def _is_same_candidate(
    cand: BookSearchResult,
    *,
    title: str,
    original_title: Optional[str] = None,
    google_books_id: Optional[str] = None,
    isbn_13: Optional[str] = None,
) -> bool:
    if google_books_id and cand.google_books_id and google_books_id == cand.google_books_id:
        return True
    if isbn_13 and cand.isbn_13 and isbn_13 == cand.isbn_13:
        return True
    cand_norm = norm_text(cand.title)
    if not cand_norm:
        return True
    if cand_norm == norm_text(title):
        return True
    if original_title and cand_norm == norm_text(original_title):
        return True
    return False


def search_result_to_recommendation(r: BookSearchResult) -> BookRecommendationItem:
    if r.source == "apple_books":
        prefix = "ab"
    elif r.source == "google_books":
        prefix = "gb"
    else:
        prefix = "ol"
    return BookRecommendationItem(
        id=f"{prefix}:{r.external_id}",
        google_books_id=r.google_books_id,
        open_library_key=r.open_library_key,
        isbn_10=r.isbn_10,
        isbn_13=r.isbn_13,
        title=r.title,
        subtitle=r.subtitle,
        authors=r.authors,
        overview=r.overview,
        publisher=r.publisher,
        published_date=r.published_date,
        published_year=r.published_year,
        page_count=r.page_count,
        language=r.language,
        genres=r.genres,
        cover_url=r.cover_url,
        average_rating=r.average_rating,
        source=r.source,
        existing_book_id=r.existing_book_id,
    )


_GENRE_CACHE_TTL_SECONDS = 7200.0  # 2 hours
_GENRE_CACHE_MAX_ENTRIES = 160
_genre_query_cache: Dict[Tuple[str, str], Tuple[float, List[BookSearchResult]]] = {}


def _cache_get(provider: str, query: str) -> Optional[List[BookSearchResult]]:
    key = (provider, norm_text(query))
    if not key[1]:
        return None
    entry = _genre_query_cache.get(key)
    if not entry:
        return None
    expires_at, results = entry
    if time.monotonic() >= expires_at:
        _genre_query_cache.pop(key, None)
        return None
    return results


def _cache_set(provider: str, query: str, results: List[BookSearchResult]) -> None:
    if not results:
        return
    key = (provider, norm_text(query))
    if not key[1]:
        return
    now = time.monotonic()
    if len(_genre_query_cache) >= _GENRE_CACHE_MAX_ENTRIES:
        expired = [k for k, (exp, _) in _genre_query_cache.items() if now >= exp]
        for k in expired:
            _genre_query_cache.pop(k, None)
        while len(_genre_query_cache) >= _GENRE_CACHE_MAX_ENTRIES:
            oldest_key = next(iter(_genre_query_cache))
            _genre_query_cache.pop(oldest_key, None)
    _genre_query_cache[key] = (now + _GENRE_CACHE_TTL_SECONDS, list(results))


async def _safe_apple_query(query: str, page_size: int = 35) -> List[BookSearchResult]:
    cached = _cache_get("apple", query)
    if cached is not None:
        return cached
    try:
        res = await ext_client.search_apple_books_it(query=query, page=1, page_size=page_size)
        _cache_set("apple", query, res.results)
        return res.results
    except Exception as exc:
        logger.debug("[BookGenreRecs] Apple Books query '%s' failed: %s", query, exc)
        return []


async def _safe_google_subject_query(genre: str, page_size: int = 16) -> List[BookSearchResult]:
    cached = _cache_get("google", genre)
    if cached is not None:
        return cached
    try:
        res = await ext_client.search_google_books(
            query=f'subject:"{genre}"', page=1, page_size=page_size, lang="it"
        )
        _cache_set("google", genre, res.results)
        return res.results
    except Exception as exc:
        logger.debug("[BookGenreRecs] Google Books subject '%s' failed: %s", genre, exc)
        return []


async def fetch_genre_cascade_recommendations(
    *,
    title: str,
    genres_raw: Optional[str],
    authors: Optional[Sequence[str]] = None,
    original_title: Optional[str] = None,
    google_books_id: Optional[str] = None,
    isbn_13: Optional[str] = None,
    limit: int = 12,
) -> List[BookRecommendationItem]:
    """
    Fetches and ranks candidates strictly by genre overlap:
    Tier N (all target genres) -> Tier N-1 -> ... -> Tier 1 (single genre).
    Within each tier, distinct genre combinations are round-robin interleaved
    so every combo (e.g. X+Y, X+Z, Y+Z) is fairly represented.
    """
    target_genres = parse_genres(genres_raw, max_genres=4)
    target_entries = [(norm_text(g), _genre_stems(g)) for g in target_genres]
    clean_authors = [str(a).strip() for a in (authors or []) if str(a).strip()]

    # Pool keyed by normalized title -> (BookSearchResult, fallback_matched_indices)
    pool: Dict[str, Tuple[BookSearchResult, set[int]]] = {}

    def _ingest(results: Sequence[BookSearchResult], query_genre_idxs: Sequence[int]) -> None:
        for cand in results:
            if _is_same_candidate(
                cand,
                title=title,
                original_title=original_title,
                google_books_id=google_books_id,
                isbn_13=isbn_13,
            ):
                continue
            nt = norm_text(cand.title)
            if not nt:
                continue
            if nt not in pool:
                pool[nt] = (cand, set(query_genre_idxs))
            else:
                existing_cand, existing_hints = pool[nt]
                existing_hints.update(query_genre_idxs)
                # Prefer candidate with richer genres or HD cover
                if (not existing_cand.cover_url and cand.cover_url) or (
                    len(cand.genres or "") > len(existing_cand.genres or "")
                ):
                    pool[nt] = (cand, existing_hints)

    if target_genres:
        query_tasks: List[Tuple[List[int], asyncio.Future[List[BookSearchResult]]]] = []
        # Query top 3 genres individually on Apple Books IT in parallel
        for idx, g in enumerate(target_genres[:3]):
            query_tasks.append(([idx], asyncio.ensure_future(_safe_apple_query(g, page_size=35))))
        # Plus a combined pair query when 2+ genres exist to boost full-combo overlap
        if len(target_genres) >= 2:
            pair_q = f"{target_genres[0]} {target_genres[1]}"
            query_tasks.append(([0, 1], asyncio.ensure_future(_safe_apple_query(pair_q, page_size=25))))

        apple_batches = await asyncio.gather(*(t for _, t in query_tasks))
        for (idxs, _), batch in zip(query_tasks, apple_batches):
            _ingest(batch, idxs)

        # If Apple returned sparse candidates (e.g., English-only genres), supplement with Google Books
        if len(pool) < limit:
            gb_tasks = [
                ([idx], asyncio.ensure_future(_safe_google_subject_query(g, page_size=16)))
                for idx, g in enumerate(target_genres[:2])
            ]
            gb_batches = await asyncio.gather(*(t for _, t in gb_tasks))
            for (idxs, _), batch in zip(gb_tasks, gb_batches):
                _ingest(batch, idxs)

    # Last-resort fallback when book has no genres or genre searches yielded nothing
    if not pool:
        fallback_q = clean_authors[0] if clean_authors else title.strip()
        if fallback_q:
            try:
                res = await ext_client.search_external_books(
                    query=fallback_q, page=1, page_size=max(16, limit + 4), lang="it"
                )
                _ingest(res.results, [])
            except Exception as exc:
                logger.warning("[BookGenreRecs] Author/title fallback failed: %s", exc)

    if not pool:
        return []

    # Score every candidate strictly by matched target genres
    tiers: Dict[int, Dict[Tuple[int, ...], List[BookSearchResult]]] = defaultdict(
        lambda: defaultdict(list)
    )

    for cand, hint_idxs in pool.values():
        cand_entries = [(norm_text(g), _genre_stems(g)) for g in parse_genres(cand.genres, max_genres=8)]
        matched: List[int] = []
        if cand_entries and target_entries:
            for idx, (tg_norm, tg_stems) in enumerate(target_entries):
                if _matches_genre(tg_norm, tg_stems, cand_entries):
                    matched.append(idx)
        elif hint_idxs and target_entries:
            # Candidate lacked genre metadata: credit at most 1 single-genre hint
            matched = [min(hint_idxs)]

        combo_key = tuple(sorted(matched))
        tiers[len(combo_key)][combo_key].append(cand)

    def _quality_key(r: BookSearchResult) -> Tuple[int, int, float]:
        return (
            0 if r.cover_url else 1,
            0 if (r.language or "").lower().startswith("it") else 1,
            -(r.average_rating or 0.0),
        )

    ranked: List[BookRecommendationItem] = []
    for tier_size in sorted(tiers.keys(), reverse=True):
        if len(ranked) >= limit:
            break
        combos = tiers[tier_size]
        sorted_combo_keys = sorted(combos.keys())
        for ck in sorted_combo_keys:
            combos[ck].sort(key=_quality_key)

        # Round-robin interleave across combos inside the same tier (e.g. X+Y, X+Z, Y+Z)
        pos = 0
        while len(ranked) < limit:
            added_in_round = False
            for ck in sorted_combo_keys:
                bucket = combos[ck]
                if pos < len(bucket):
                    ranked.append(search_result_to_recommendation(bucket[pos]))
                    added_in_round = True
                    if len(ranked) >= limit:
                        break
            if not added_in_round:
                break
            pos += 1

    return ranked
