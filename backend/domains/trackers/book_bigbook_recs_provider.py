"""
Provider on-demand Big Book API per i Consigliati Libri (`POST /trackers/books/works/{work_id}/similar-live`).

Conformità rigorosa ai termini `bigbookapi.com/terms` e ai requisiti del Blocco 3:
- Parte SOLO su azione esplicita "Altri libri simili" (MAI in apertura scheda, ricerca o prefetch).
- ZERO salvataggi dei risultati Big Book in DB, `external_service_cache`, RAM condivisa o log.
- Unico dato Big Book persistibile: `book_works.big_book_id` (ID numerico dell'Opera aperta).
- Quota persistente UTC (`45/giorno`) + rate-limit `1 req/s` in `book_bigbook_quota.py`.
- Chiave API passata SOLO nell'header `x-api-key` (MAI in URL, log, errori o risposte).
- Match stretto titolo + autore (prova `original_title` solo se noto); fallback al Motore di Vita.
"""
from __future__ import annotations

from datetime import datetime, timezone
import logging
import re
from typing import Any, Callable, Dict, List, Optional, Sequence, Set, Tuple

import httpx

from backend.core.concurrency import run_with_db_in_thread
from backend.core.settings import get_settings
from backend.domains.trackers.book_bigbook_quota import (
    BIG_BOOK_DAILY_UTC_LIMIT,
    BIG_BOOK_MIN_INTERVAL_SECONDS,
    BIG_BOOK_QUOTA_NAMESPACE,
    reset_bigbook_runtime_for_tests,
    save_work_big_book_id_sync,
    try_consume_bigbook_quota_sync,
    wait_bigbook_rate_limit_slot,
)
from backend.domains.trackers.book_provider_runtime import VITA_BOOK_USER_AGENT
from backend.domains.trackers.book_recs_provider_base import (
    BookRecommendationContext,
    BookWorkRecommendationItem,
    BookWorkRecommendationsResponse,
    CatalogEligibilitySnapshot,
    REASON_BIG_BOOK_SIMILAR,
    build_local_work_rec_item,
    find_local_work_by_meta,
    load_catalog_and_user_eligibility_sync,
)
from backend.domains.trackers.book_text_utils import (
    extract_primary_author_norm,
    normalize_book_text,
    sanitize_secret_from_text,
)
from backend.domains.trackers.book_vita_recs_provider import VitaBookRecommendationProvider
from backend.domains.trackers.book_work_models import BookWork

logger = logging.getLogger(__name__)

BIG_BOOK_BASE_URL = "https://api.bigbookapi.com"
BIG_BOOK_ATTRIBUTION_URL = "https://bigbookapi.com"
BIG_BOOK_ATTRIBUTION_LABEL = "Consigli simili da Big Book API"
BIG_BOOK_HTTP_TIMEOUT = httpx.Timeout(connect=3.5, read=6.0, write=4.0, pool=4.0)

__all__ = [
    "BIG_BOOK_ATTRIBUTION_LABEL",
    "BIG_BOOK_ATTRIBUTION_URL",
    "BIG_BOOK_DAILY_UTC_LIMIT",
    "BIG_BOOK_MIN_INTERVAL_SECONDS",
    "BIG_BOOK_QUOTA_NAMESPACE",
    "BigBookOnDemandRecommendationProvider",
    "reset_bigbook_runtime_for_tests",
    "try_consume_bigbook_quota_sync",
]


_TRAILING_SERIES_PAREN_RE = re.compile(r"\s*\(([^()]{2,90})\)\s*$")
_SERIES_HINT_RE = re.compile(
    r"(?:\d|\b(?:book|vol|volume|series|trilogy|saga|group|cycle|part|edition|chronicles|novel|novels|mystery|mysteries|murderers)\b)",
    re.IGNORECASE,
)


def strip_trailing_series_parentheses(title: str) -> str:
    """
    Rimuove eventuali parentesi finali di serie/volume (es. `'House of Shadows (Medieval Murderers Group 3)'`
    -> `'House of Shadows'`) SOLO ai fini della deduplica Big Book, senza unire titoli davvero diversi.
    """
    cleaned = title.strip()
    m = _TRAILING_SERIES_PAREN_RE.search(cleaned)
    if not m:
        return cleaned
    inner = m.group(1).strip()
    prefix = cleaned[: m.start()].strip()
    norm_prefix = normalize_book_text(prefix, 250)
    if not norm_prefix:
        return cleaned
    # Rimuovi solo se la parentesi contiene indizi di serie/volume/numero o se il titolo base è abbastanza lungo (>=2 parole e >=6 char)
    if _SERIES_HINT_RE.search(inner) and len(norm_prefix) >= 4:
        return prefix
    return cleaned


def _extract_candidate_authors(raw: Dict[str, Any]) -> List[str]:
    out: List[str] = []
    for entry in raw.get("authors") or []:
        if isinstance(entry, dict) and entry.get("name"):
            out.append(str(entry["name"]).strip())
        elif isinstance(entry, str) and entry.strip():
            out.append(entry.strip())
    return out


def _is_confident_bigbook_match(
    query_title: str,
    query_authors: Sequence[str],
    candidate: Dict[str, Any],
) -> bool:
    """Accetta una corrispondenza Big Book SOLO se titolo E autore combaciano con sicurezza."""
    cand_title = normalize_book_text(str(candidate.get("title") or ""), 250)
    q_title = normalize_book_text(query_title, 250)
    if not cand_title or not q_title:
        return False

    q_tokens = {t for t in q_title.split() if len(t) >= 2}
    c_tokens = {t for t in cand_title.split() if len(t) >= 2}
    if not q_tokens or not c_tokens:
        return False
    overlap = len(q_tokens & c_tokens) / max(len(q_tokens), len(c_tokens))
    title_ok = (cand_title == q_title) or (overlap >= 0.8) or (q_title in cand_title and len(q_title) >= 6)
    if not title_ok:
        return False

    norm_q_authors = [normalize_book_text(a, 150) for a in query_authors if normalize_book_text(a, 150)]
    if not norm_q_authors:
        return cand_title == q_title

    cand_authors = [normalize_book_text(a, 150) for a in _extract_candidate_authors(candidate) if normalize_book_text(a, 150)]
    if not cand_authors:
        return False

    primary_tokens = [tok for tok in norm_q_authors[0].split() if len(tok) >= 3]
    surname = primary_tokens[-1] if primary_tokens else norm_q_authors[0]
    return any(surname in ca or ca in norm_q_authors[0] for ca in cand_authors)


class BigBookOnDemandRecommendationProvider:
    """Provider effimero Big Book API con quota persistente UTC 45/giorno e fallback al Motore di Vita."""

    provider_id = "big_book"

    def __init__(
        self,
        *,
        daily_limit: int = BIG_BOOK_DAILY_UTC_LIMIT,
        min_interval_seconds: float = BIG_BOOK_MIN_INTERVAL_SECONDS,
        now_utc_fn: Optional[Callable[[], datetime]] = None,
        vita_fallback: Optional[VitaBookRecommendationProvider] = None,
    ) -> None:
        self.daily_limit = daily_limit
        self.min_interval_seconds = min_interval_seconds
        self.now_utc_fn = now_utc_fn or (lambda: datetime.now(timezone.utc))
        self.vita_fallback = vita_fallback or VitaBookRecommendationProvider()

    async def _fallback_to_vita(
        self,
        ctx: BookRecommendationContext,
        *,
        message: str,
        quota_used: Optional[int] = None,
    ) -> BookWorkRecommendationsResponse:
        vita_res = await self.vita_fallback.recommend(ctx)
        vita_res.fallback_used = True
        vita_res.message = message
        vita_res.quota_used_today_utc = quota_used
        vita_res.quota_daily_limit_utc = self.daily_limit
        return vita_res

    async def _call_bigbook_get(
        self,
        ctx: BookRecommendationContext,
        *,
        path: str,
        params: Dict[str, Any],
        api_key: str,
    ) -> Tuple[Optional[Dict[str, Any]], Optional[str], Optional[int]]:
        """Consuma 1 slot UTC PRIMA della chiamata HTTP, applica `1 req/s` e passa `x-api-key` solo in header."""
        allowed, used, _ = await run_with_db_in_thread(
            try_consume_bigbook_quota_sync,
            now_utc=self.now_utc_fn(),
            daily_limit=self.daily_limit,
            db=ctx.db,
        )
        if not allowed:
            return None, "Quota giornaliera Big Book esaurita: mostrati i consigli del motore di Vita.", used

        await wait_bigbook_rate_limit_slot(self.min_interval_seconds)
        url = f"{BIG_BOOK_BASE_URL}{path}"
        headers = {"x-api-key": api_key, "User-Agent": VITA_BOOK_USER_AGENT}
        try:
            async with httpx.AsyncClient(timeout=BIG_BOOK_HTTP_TIMEOUT) as client:
                resp = await client.get(url, params=params, headers=headers)
        except httpx.TimeoutException:
            logger.warning("[BigBook] Timeout HTTP su %s", path)
            return None, "Big Book non ha risposto in tempo: mostrati i consigli del motore di Vita.", used
        except Exception as exc:
            safe_exc = sanitize_secret_from_text(type(exc).__name__, api_key)
            logger.warning("[BigBook] Errore di rete su %s (%s)", path, safe_exc)
            return None, "Big Book temporaneamente non raggiungibile: mostrati i consigli del motore di Vita.", used

        if resp.status_code == 402:
            logger.warning("[BigBook] HTTP 402 quota/crediti esauriti su %s", path)
            return None, "Quota Big Book esaurita sul servizio remoto: mostrati i consigli del motore di Vita.", used
        if resp.status_code == 429:
            logger.warning("[BigBook] HTTP 429 rate-limit su %s", path)
            return None, "Big Book ha limitato temporaneamente le richieste: mostrati i consigli del motore di Vita.", used
        if resp.status_code >= 400:
            logger.warning("[BigBook] HTTP %d su %s", resp.status_code, path)
            return None, "Big Book temporaneamente non disponibile: mostrati i consigli del motore di Vita.", used

        try:
            data = resp.json()
        except Exception:
            logger.warning("[BigBook] Risposta JSON non valida su %s", path)
            return None, "Risposta Big Book non valida: mostrati i consigli del motore di Vita.", used

        if not isinstance(data, dict):
            logger.warning("[BigBook] Struttura JSON inattesa su %s", path)
            return None, "Risposta Big Book inattesa: mostrati i consigli del motore di Vita.", used

        return data, None, used

    async def _resolve_big_book_id(
        self,
        ctx: BookRecommendationContext,
        work: BookWork,
        api_key: str,
    ) -> Tuple[Optional[int], Optional[str], Optional[int]]:
        if work.big_book_id is not None:
            return int(work.big_book_id), None, None

        authors = [str(a).strip() for a in (work.authors or []) if str(a).strip()]
        primary_author = authors[0] if authors else ""

        search_titles: List[str] = [work.canonical_title]
        if work.original_title and work.original_title.strip():
            orig = work.original_title.strip()
            if normalize_book_text(orig, 250) != normalize_book_text(work.canonical_title, 250):
                search_titles.append(orig)

        last_used: Optional[int] = None
        for candidate_title in search_titles:
            q_str = f"{candidate_title} {primary_author}".strip()
            data, err_msg, used = await self._call_bigbook_get(
                ctx, path="/search-books", params={"query": q_str, "number": 5}, api_key=api_key
            )
            if used is not None:
                last_used = used
            if err_msg is not None:
                return None, err_msg, last_used
            raw_books = (data or {}).get("books") or []
            candidates: List[Dict[str, Any]] = []
            for group in raw_books:
                if isinstance(group, list):
                    candidates.extend(c for c in group if isinstance(c, dict))
                elif isinstance(group, dict):
                    candidates.append(group)

            for cand in candidates:
                raw_id = cand.get("id")
                if not isinstance(raw_id, int):
                    continue
                if _is_confident_bigbook_match(candidate_title, authors, cand):
                    await run_with_db_in_thread(
                        save_work_big_book_id_sync,
                        work_id=work.id,
                        big_book_id=raw_id,
                        db=ctx.db,
                    )
                    return raw_id, None, last_used

        return None, "Nessuna corrispondenza sicura trovata su Big Book: mostrati i consigli del motore di Vita.", last_used

    async def recommend(self, ctx: BookRecommendationContext) -> BookWorkRecommendationsResponse:
        snap: CatalogEligibilitySnapshot = await run_with_db_in_thread(
            load_catalog_and_user_eligibility_sync,
            user_id=ctx.user_id,
            open_work_id=ctx.work_id,
            db=ctx.db,
        )
        open_work = snap.canonical_open_work
        settings = get_settings()
        api_key = settings.big_book_api_key.get_secret_value().strip() if settings.big_book_api_key else ""
        if not api_key:
            return await self._fallback_to_vita(
                ctx, message="Chiave Big Book non configurata: mostrati i consigli del motore di Vita."
            )

        bb_id, err_msg, last_used = await self._resolve_big_book_id(ctx, open_work, api_key)
        if bb_id is None:
            return await self._fallback_to_vita(
                ctx,
                message=err_msg or "Nessun risultato Big Book: mostrati i consigli del motore di Vita.",
                quota_used=last_used,
            )

        limit = max(1, min(ctx.limit, 20))
        sim_data, sim_err, sim_used = await self._call_bigbook_get(
            ctx, path=f"/{bb_id}/similar", params={"number": min(limit + 6, 20)}, api_key=api_key
        )
        final_used = sim_used if sim_used is not None else last_used
        if sim_err is not None or sim_data is None:
            return await self._fallback_to_vita(
                ctx,
                message=sim_err or "Big Book non disponibile: mostrati i consigli del motore di Vita.",
                quota_used=final_used,
            )

        raw_similar = sim_data.get("similar_books")
        if not isinstance(raw_similar, list):
            return await self._fallback_to_vita(
                ctx,
                message="Risposta Big Book malformata: mostrati i consigli del motore di Vita.",
                quota_used=final_used,
            )

        seen_work_ids: Set[int] = {open_work.id}
        open_titles_norm = {open_work.normalized_title}
        if open_work.original_title:
            ot = normalize_book_text(open_work.original_title, 300)
            if ot:
                open_titles_norm.add(ot)
        seen_ext_sigs: Set[str] = set()
        items: List[BookWorkRecommendationItem] = []

        for raw in raw_similar:
            if len(items) >= limit:
                break
            if not isinstance(raw, dict):
                continue
            title = str(raw.get("title") or "").strip()
            if not title:
                continue
            dedup_title = strip_trailing_series_parentheses(title)
            norm_title = normalize_book_text(dedup_title, 300)
            if not norm_title:
                continue
            authors = _extract_candidate_authors(raw)
            cand_bb_id = raw.get("id") if isinstance(raw.get("id"), int) else None
            if cand_bb_id is not None and open_work.big_book_id == cand_bb_id:
                continue
            cand_author_norm = extract_primary_author_norm(authors, 200)
            if norm_title in open_titles_norm and (
                not cand_author_norm
                or not open_work.primary_author_norm
                or cand_author_norm == open_work.primary_author_norm
            ):
                continue

            local_work = find_local_work_by_meta(
                snap, big_book_id=cand_bb_id, title=title, authors=authors
            )
            if local_work is not None:
                if local_work.id in seen_work_ids:
                    continue
                eligible, user_tr = snap.evaluate_work_eligibility(local_work.id)
                seen_work_ids.add(local_work.id)
                if not eligible:
                    continue
                items.append(
                    build_local_work_rec_item(
                        local_work,
                        snap,
                        reason_code="big_book_similar",
                        reason_label=REASON_BIG_BOOK_SIMILAR,
                        user_tracking=user_tr,
                        source="big_book_api",
                        big_book_id=cand_bb_id,
                    )
                )
                continue

            sig = f"ta:{norm_title}|{cand_author_norm or ''}"
            if sig in seen_ext_sigs:
                continue
            seen_ext_sigs.add(sig)
            primary_a = authors[0] if authors else ""
            raw_img = raw.get("image")
            cover_url = raw_img.strip() if isinstance(raw_img, str) and raw_img.strip().startswith(("http://", "https://")) else None
            items.append(
                BookWorkRecommendationItem(
                    item_key=f"bigbook:{cand_bb_id or sig}",
                    title=title,
                    authors=authors,
                    cover_url=cover_url,
                    cover_source="big_book_ephemeral" if cover_url else None,
                    reason_code="big_book_similar",
                    reason_label=REASON_BIG_BOOK_SIMILAR,
                    source="big_book_api",
                    source_url=BIG_BOOK_ATTRIBUTION_URL,
                    big_book_id=cand_bb_id,
                    in_user_library=False,
                    user_status=None,
                    in_library_badge=None,
                    show_add_button=True,
                    open_work_id=None,
                    edition_id=None,
                    action_mode="search_in_vita",
                    search_query=f"{title} {primary_a}".strip(),
                )
            )

        if not items:
            return await self._fallback_to_vita(
                ctx,
                message="Nessun libro simile nuovo trovato su Big Book: mostrati i consigli del motore di Vita.",
                quota_used=final_used,
            )

        return BookWorkRecommendationsResponse(
            work_id=open_work.id,
            provider=self.provider_id,
            recommendations=items,
            fallback_used=False,
            message=None,
            attribution_label=BIG_BOOK_ATTRIBUTION_LABEL,
            attribution_url=BIG_BOOK_ATTRIBUTION_URL,
            quota_used_today_utc=final_used,
            quota_daily_limit_utc=self.daily_limit,
        )
