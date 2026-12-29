"""
Risoluzione canonica Opere unite (`A -> B -> C`) e paginazione a cursore keyset (`0 OFFSET`)
per le sessioni di lettura Libri (`GET /trackers/books/{work_id}/sessions`, Blocco 4A).
"""
from __future__ import annotations

import base64
from datetime import datetime, timezone
import json
from typing import Optional, Set, Tuple

from fastapi import HTTPException
from sqlalchemy import and_, desc, or_, select
from sqlalchemy.orm import Session

from backend.domains.trackers.book_models import UserBookReadingSession
from backend.domains.trackers.book_read_schemas import (
    BookSessionPageItem,
    BookSessionsPageResponse,
)
from backend.domains.trackers.book_work_models import BookWork

SESSIONS_CURSOR_MAX_AGE_DAYS = 30


def resolve_canonical_work_sync(db: Session, requested_work_id: int) -> Tuple[BookWork, Optional[int]]:
    """Risolve catene `merged_into_work_id` (`A -> B -> C`) o alza `404` chiaro."""
    cur = db.get(BookWork, requested_work_id)
    if cur is None:
        raise HTTPException(status_code=404, detail="Opera non trovata.")
    seen: Set[int] = {cur.id}
    while cur.merged_into_work_id is not None:
        nxt_id = int(cur.merged_into_work_id)
        if nxt_id in seen:
            break
        nxt = db.get(BookWork, nxt_id)
        if nxt is None:
            break
        seen.add(nxt.id)
        cur = nxt
    redirected_from = requested_work_id if cur.id != requested_work_id else None
    return cur, redirected_from


def encode_session_cursor(session_date: datetime, session_id: int) -> str:
    sd = session_date if session_date.tzinfo is not None else session_date.replace(tzinfo=timezone.utc)
    payload = {
        "sd": sd.isoformat(),
        "id": int(session_id),
        "ts": int(datetime.now(timezone.utc).timestamp()),
    }
    return base64.urlsafe_b64encode(json.dumps(payload, separators=(",", ":")).encode("utf-8")).decode("ascii")


def decode_session_cursor(cursor: Optional[str]) -> Tuple[Optional[Tuple[datetime, int]], bool]:
    """Decodifica il cursore; se alterato o scaduto (> 30gg) ritorna `(None, True)` -> `cursor_reset: true`."""
    if not cursor:
        return None, False
    try:
        raw = base64.urlsafe_b64decode(cursor.encode("ascii")).decode("utf-8")
        data = json.loads(raw)
        if not isinstance(data, dict):
            return None, True
        sd_raw = data.get("sd")
        sid = int(data.get("id", 0))
        ts = int(data.get("ts", 0))
        if not isinstance(sd_raw, str) or sid <= 0 or ts <= 0:
            return None, True
        now_ts = int(datetime.now(timezone.utc).timestamp())
        if now_ts - ts > SESSIONS_CURSOR_MAX_AGE_DAYS * 86400 or ts > now_ts + 3600:
            return None, True
        sd = datetime.fromisoformat(sd_raw)
        if sd.tzinfo is None:
            sd = sd.replace(tzinfo=timezone.utc)
        return (sd, sid), False
    except Exception:
        return None, True


def get_book_sessions_page_sync(
    db: Session,
    *,
    user_id: int,
    work_id: int,
    cursor: Optional[str] = None,
    limit: int = 30,
    canonical_work_id: Optional[int] = None,
) -> BookSessionsPageResponse:
    """Restituisce una pagina di sessioni a cursore (`30/pagina`, ordine stabile `(session_date DESC, id DESC)`)."""
    if canonical_work_id is None:
        work, _ = resolve_canonical_work_sync(db, work_id)
        cid = work.id
    else:
        cid = canonical_work_id

    safe_limit = max(1, min(limit, 50))
    decoded, cursor_reset = decode_session_cursor(cursor)

    stmt = select(UserBookReadingSession).where(
        UserBookReadingSession.user_id == user_id,
        UserBookReadingSession.work_id == cid,
    )
    if decoded is not None:
        c_sd, c_id = decoded
        bind = db.get_bind()
        cmp_sd = c_sd.replace(tzinfo=None) if (bind is not None and bind.dialect.name == "sqlite") else c_sd
        stmt = stmt.where(
            or_(
                UserBookReadingSession.session_date < cmp_sd,
                and_(
                    UserBookReadingSession.session_date == cmp_sd,
                    UserBookReadingSession.id < c_id,
                ),
            )
        )
    stmt = stmt.order_by(
        desc(UserBookReadingSession.session_date),
        desc(UserBookReadingSession.id),
    ).limit(safe_limit + 1)

    rows = list(db.execute(stmt).scalars().all())
    has_more = len(rows) > safe_limit
    page_rows = rows[:safe_limit]

    items = [BookSessionPageItem.model_validate(r) for r in page_rows]
    next_cursor = (
        encode_session_cursor(page_rows[-1].session_date, page_rows[-1].id)
        if has_more and page_rows
        else None
    )
    return BookSessionsPageResponse(
        work_id=cid,
        items=items,
        next_cursor=next_cursor,
        has_more=has_more,
        cursor_reset=cursor_reset,
        total_returned=len(items),
    )
