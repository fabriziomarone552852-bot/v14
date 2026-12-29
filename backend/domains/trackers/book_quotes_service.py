"""
Servizio per le Citazioni Libri (`BookQuote`) — Blocco 4C-1 (Sezione C).

Regole vincolanti:
- Visibilità identica a Film (`MovieQuote`) e Serie TV (`TVQuote`): strettamente privata al proprietario
  (`user_id == current_user.id`); in Admin i testi altrui restano mascherati `'***'` con 403 sulle modifiche.
- Elenco generale paginato a cursore keyset (`0 OFFSET`, ordine `(created_at DESC, id DESC)`,
  `cursor_reset: true` su cursore alterato o scaduto > 30 giorni).
- Risposta leggera dedicata `GET /trackers/books/quotes/daily` (`O(1)`, zero `OFFSET`, giorno in `Europe/Rome`).
- Supporto completo UTF-8 (accenti, apostrofi, caratteri non latini) su `TEXT` in `SQL_ASCII`.
"""
from __future__ import annotations

import base64
from datetime import date, datetime, timedelta, timezone
import hashlib
import json
from typing import List, Optional, Tuple

from fastapi import HTTPException, status
from sqlalchemy import and_, desc, or_, select
from sqlalchemy.orm import Session

from backend.domains.trackers.book_models import BookQuote
from backend.domains.trackers.book_progress_helpers import acquire_user_work_lock, today_rome
from backend.domains.trackers.book_sessions_cursor_service import resolve_canonical_work_sync
from backend.domains.trackers.book_social_schemas import (
    BookDailyQuoteResponse,
    BookQuoteCreateRequest,
    BookQuoteFeedItem,
    BookQuoteMutationResponse,
    BookQuotesCursorPageResponse,
    BookQuoteUpdateRequest,
)
from backend.domains.trackers.book_stats_calendar_service import build_book_stats_delta_dict
from backend.domains.trackers.book_summary_service import get_user_book_summary_item_sync
from backend.domains.trackers.book_work_models import BookWork

_CURSOR_MAX_AGE_DAYS = 30


def _encode_quote_cursor(created_at: datetime, quote_id: int) -> str:
    payload = {
        "ts": created_at.astimezone(timezone.utc).isoformat() if created_at.tzinfo else created_at.replace(tzinfo=timezone.utc).isoformat(),
        "id": int(quote_id),
        "issued": datetime.now(timezone.utc).date().isoformat(),
    }
    raw = json.dumps(payload, separators=(",", ":")).encode("utf-8")
    return base64.urlsafe_b64encode(raw).decode("ascii")


def _decode_quote_cursor(raw_cursor: Optional[str]) -> Tuple[Optional[Tuple[datetime, int]], bool]:
    if not raw_cursor:
        return None, False
    try:
        padded = raw_cursor + "=" * (-len(raw_cursor) % 4)
        obj = json.loads(base64.urlsafe_b64decode(padded.encode("ascii")).decode("utf-8"))
        if not isinstance(obj, dict) or "ts" not in obj or "id" not in obj:
            return None, True
        issued_raw = obj.get("issued")
        if issued_raw:
            issued_d = date.fromisoformat(str(issued_raw))
            if (datetime.now(timezone.utc).date() - issued_d) > timedelta(days=_CURSOR_MAX_AGE_DAYS):
                return None, True
        ts = datetime.fromisoformat(str(obj["ts"]))
        if ts.tzinfo is None:
            ts = ts.replace(tzinfo=timezone.utc)
        qid = int(obj["id"])
        if qid <= 0:
            return None, True
        return (ts, qid), False
    except Exception:
        return None, True


def _to_feed_item(quote: BookQuote, work: Optional[BookWork]) -> BookQuoteFeedItem:
    return BookQuoteFeedItem(
        id=quote.id,
        work_id=int(quote.work_id or 0),
        book_title=work.canonical_title if work is not None else "Libro",
        authors=[str(a) for a in (work.authors or []) if str(a).strip()] if work is not None else [],
        cover_url=work.default_cover_url if work is not None else None,
        quote_text=quote.quote_text,
        page_number=quote.page_number,
        created_at=quote.created_at,
        updated_at=quote.updated_at,
    )


def list_book_quotes_cursor_sync(
    db: Session,
    *,
    user_id: int,
    cursor: Optional[str] = None,
    limit: int = 30,
    work_id: Optional[int] = None,
) -> BookQuotesCursorPageResponse:
    """Elenco citazioni personali a cursore keyset (`0 OFFSET`, `cursor_reset=True` se alterato/scaduto)."""
    safe_limit = max(1, min(int(limit), 50))
    parsed_cursor, cursor_reset = _decode_quote_cursor(cursor)

    filters = [BookQuote.user_id == user_id, BookQuote.work_id.is_not(None)]
    if work_id is not None:
        canonical_work, _ = resolve_canonical_work_sync(db, work_id)
        filters.append(BookQuote.work_id == canonical_work.id)

    if parsed_cursor is not None:
        c_ts, c_id = parsed_cursor
        if db.bind is not None and db.bind.dialect.name == "sqlite":
            c_ts = c_ts.replace(tzinfo=None)
        filters.append(
            or_(
                BookQuote.created_at < c_ts,
                and_(BookQuote.created_at == c_ts, BookQuote.id < c_id),
            )
        )

    rows = db.execute(
        select(BookQuote, BookWork)
        .outerjoin(BookWork, BookWork.id == BookQuote.work_id)
        .where(*filters)
        .order_by(desc(BookQuote.created_at), desc(BookQuote.id))
        .limit(safe_limit + 1)
    ).all()

    has_more = len(rows) > safe_limit
    page_rows = rows[:safe_limit]
    items = [_to_feed_item(q, w) for q, w in page_rows]
    next_cursor = _encode_quote_cursor(page_rows[-1][0].created_at, page_rows[-1][0].id) if (has_more and page_rows) else None

    return BookQuotesCursorPageResponse(
        items=items,
        next_cursor=next_cursor,
        has_more=has_more,
        cursor_reset=cursor_reset,
        total_returned=len(items),
    )


def get_daily_book_quote_sync(
    db: Session,
    *,
    user_id: int,
    now_utc: Optional[datetime] = None,
) -> BookDailyQuoteResponse:
    """Risposta leggera `O(1)` per la Citazione del Giorno (deterministica sul giorno `Europe/Rome`, zero `OFFSET`)."""
    today_d = today_rome(now_utc)
    quote_ids = list(
        db.execute(
            select(BookQuote.id)
            .where(BookQuote.user_id == user_id, BookQuote.work_id.is_not(None))
            .order_by(BookQuote.id.asc())
        ).scalars().all()
    )
    if not quote_ids:
        return BookDailyQuoteResponse(quote=None, rome_date=today_d, total_quotes=0)

    digest = hashlib.blake2b(f"{user_id}:{today_d.isoformat()}".encode("utf-8"), digest_size=8).digest()
    chosen_id = quote_ids[int.from_bytes(digest, "big") % len(quote_ids)]
    row = db.execute(
        select(BookQuote, BookWork)
        .outerjoin(BookWork, BookWork.id == BookQuote.work_id)
        .where(BookQuote.id == chosen_id, BookQuote.user_id == user_id)
    ).first()
    if row is None:
        return BookDailyQuoteResponse(quote=None, rome_date=today_d, total_quotes=len(quote_ids))
    return BookDailyQuoteResponse(quote=_to_feed_item(row[0], row[1]), rome_date=today_d, total_quotes=len(quote_ids))


def create_book_quote_sync(
    db: Session,
    *,
    user_id: int,
    work_id: int,
    payload: BookQuoteCreateRequest,
) -> BookQuoteMutationResponse:
    """Crea una citazione personale per un'Opera (segue redirect Opere unite, zero troncamenti UTF-8 su TEXT)."""
    clean_text = payload.quote_text.strip()
    if not clean_text:
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_CONTENT, detail="Il testo della citazione non può essere vuoto.")

    work, redirected_from = resolve_canonical_work_sync(db, work_id)
    cid = work.id
    acquire_user_work_lock(db, user_id=user_id, work_id=cid)

    now_utc = datetime.now(timezone.utc)
    quote = BookQuote(
        user_id=user_id,
        work_id=cid,
        quote_text=clean_text,
        page_number=payload.page_number,
        created_at=now_utc,
        updated_at=now_utc,
    )
    db.add(quote)
    db.commit()
    db.refresh(quote)

    return BookQuoteMutationResponse(
        work_id=cid,
        redirected_from_work_id=redirected_from,
        quote=_to_feed_item(quote, work),
        summary_item=get_user_book_summary_item_sync(db, user_id=user_id, work_id=cid),
        stats_delta=build_book_stats_delta_dict(db, user_id=user_id),
    )


def update_book_quote_sync(
    db: Session,
    *,
    user_id: int,
    quote_id: int,
    payload: BookQuoteUpdateRequest,
) -> BookQuoteMutationResponse:
    """Modifica una propria citazione (`403` sui dati di altri utenti, `404` se inesistente)."""
    quote = db.execute(select(BookQuote).where(BookQuote.id == quote_id)).scalar_one_or_none()
    if quote is None or quote.work_id is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Citazione non trovata.")
    if quote.user_id != user_id:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Non puoi modificare le citazioni di un altro utente.")

    cid = int(quote.work_id)
    acquire_user_work_lock(db, user_id=user_id, work_id=cid)
    fields = payload.model_fields_set
    if "quote_text" in fields and payload.quote_text is not None:
        clean_text = payload.quote_text.strip()
        if not clean_text:
            raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_CONTENT, detail="Il testo della citazione non può essere vuoto.")
        quote.quote_text = clean_text
    if "page_number" in fields:
        quote.page_number = payload.page_number
    quote.updated_at = datetime.now(timezone.utc)
    db.commit()
    db.refresh(quote)

    work = db.get(BookWork, cid)
    return BookQuoteMutationResponse(
        work_id=cid,
        quote=_to_feed_item(quote, work),
        summary_item=get_user_book_summary_item_sync(db, user_id=user_id, work_id=cid),
        stats_delta=build_book_stats_delta_dict(db, user_id=user_id),
    )


def delete_book_quote_sync(
    db: Session,
    *,
    user_id: int,
    quote_id: int,
) -> BookQuoteMutationResponse:
    """Elimina una propria citazione (`403` sui dati di altri utenti, `404` se inesistente)."""
    quote = db.execute(select(BookQuote).where(BookQuote.id == quote_id)).scalar_one_or_none()
    if quote is None or quote.work_id is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Citazione non trovata.")
    if quote.user_id != user_id:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Non puoi eliminare le citazioni di un altro utente.")

    cid = int(quote.work_id)
    acquire_user_work_lock(db, user_id=user_id, work_id=cid)
    db.delete(quote)
    db.commit()

    return BookQuoteMutationResponse(
        work_id=cid,
        deleted_quote_id=quote_id,
        summary_item=get_user_book_summary_item_sync(db, user_id=user_id, work_id=cid),
        stats_delta=build_book_stats_delta_dict(db, user_id=user_id),
    )
