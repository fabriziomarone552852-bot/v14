"""
Servizio trama Google Books on-demand (`GET /trackers/books/{work_id}/google-overview`, Blocco 4A).

Conformità Google Books ToS §5e:
- Richiesta live all'apertura della scheda; MAI salvata in `book_works.overview` né nel DB permanente.
- Chiave passata solo nell'header `X-Goog-Api-Key` (mai nell'URL/log/risposte); funziona anche senza chiave.
- Rispetta strettamente `Cache-Control` / `Expires` della risposta Google (o `no-store`).
- Nessuna sessione DB aperta durante la chiamata HTTP; mai `500` se Google non risponde.
"""
from __future__ import annotations

import html
import re
from typing import Dict, Optional, Tuple

from sqlalchemy import desc, select
from sqlalchemy.orm import Session

from backend.core.concurrency import run_with_db_in_thread
from backend.core.settings import get_settings
from backend.domains.trackers.book_cover_utils import parse_http_cache_ttl_seconds
from backend.domains.trackers.book_detail_service import resolve_canonical_work_sync
from backend.domains.trackers.book_provider_runtime import (
    PROVIDER_HTTP_TIMEOUT,
    VITA_BOOK_USER_AGENT,
    acquire_book_http_client,
)
from backend.domains.trackers.book_read_schemas import BookGoogleOverviewResponse
from backend.domains.trackers.book_work_models import BookEdition

GOOGLE_VOLUME_BY_ID_URL = "https://www.googleapis.com/books/v1/volumes/{gb_id}"
_HTML_TAG_RE = re.compile(r"<[^>]+>")


def _lookup_google_id_for_work_sync(db: Session, *, work_id: int) -> Tuple[int, Optional[str], Optional[str]]:
    work, _ = resolve_canonical_work_sync(db, work_id)
    eds = list(
        db.execute(
            select(BookEdition)
            .where(BookEdition.work_id == work.id, BookEdition.google_books_id.is_not(None))
            .order_by(desc(BookEdition.is_default_italian), BookEdition.id.asc())
            .limit(1)
        ).scalars().all()
    )
    if not eds:
        return work.id, None, None
    return work.id, eds[0].google_books_id, eds[0].source_url


async def fetch_google_volume_description_by_id(
    gb_id: str,
    *,
    fallback_url: Optional[str] = None,
) -> Tuple[Optional[str], Optional[str], str, Optional[str]]:
    """
    Richiede la descrizione live di un volume Google Books dato il suo ID (MAI salvata nel DB).
    Restituisce `(clean_description, info_link, cache_control, error_message)`.
    """
    settings = get_settings()
    api_key = settings.google_books_api_key.get_secret_value().strip() if settings.google_books_api_key else ""
    headers: Dict[str, str] = {"User-Agent": VITA_BOOK_USER_AGENT}
    if api_key:
        headers["X-Goog-Api-Key"] = api_key

    url = GOOGLE_VOLUME_BY_ID_URL.format(gb_id=gb_id)
    try:
        async with acquire_book_http_client() as client:
            resp = await client.get(url, headers=headers, timeout=PROVIDER_HTTP_TIMEOUT)
        resp.raise_for_status()
        data = resp.json()
    except Exception:
        return None, fallback_url, "no-store", "Trama non disponibile senza connessione."

    ttl_s = parse_http_cache_ttl_seconds(resp.headers)
    cc_header = f"private, max-age={int(ttl_s)}" if (ttl_s is not None and ttl_s > 0) else "no-store"

    vol = data.get("volumeInfo") if isinstance(data, dict) else None
    raw_desc = vol.get("description") if isinstance(vol, dict) else None
    clean_desc: Optional[str] = None
    if isinstance(raw_desc, str) and raw_desc.strip():
        clean_desc = html.unescape(_HTML_TAG_RE.sub("", raw_desc)).strip() or None
    info_link = (vol.get("infoLink") or vol.get("canonicalVolumeLink") or fallback_url) if isinstance(vol, dict) else fallback_url
    err_msg = None if clean_desc else "Trama non disponibile su Google Books per questa edizione."
    return clean_desc, info_link, cc_header, err_msg


async def fetch_google_book_overview_live(
    db: Optional[Session],
    *,
    work_id: int,
) -> Tuple[BookGoogleOverviewResponse, str]:
    """Richiede la trama Google live senza salvarla nel DB e restituisce `(payload, cache_control)`."""
    cid, gb_id, stored_url = await run_with_db_in_thread(
        _lookup_google_id_for_work_sync, work_id=work_id, db=db
    )
    if not gb_id:
        return (
            BookGoogleOverviewResponse(
                work_id=cid,
                google_books_id=None,
                overview=None,
                source_url=None,
                available=False,
                message="Nessun volume Google Books collegato a questa Opera.",
            ),
            "no-store",
        )

    clean_desc, info_link, cc_header, err_msg = await fetch_google_volume_description_by_id(
        gb_id, fallback_url=stored_url
    )
    return (
        BookGoogleOverviewResponse(
            work_id=cid,
            google_books_id=gb_id,
            overview=clean_desc,
            source_url=info_link,
            available=bool(clean_desc),
            message=err_msg,
        ),
        cc_header,
    )
