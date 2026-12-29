"""
Quota giornaliera persistente UTC (`45 req/giorno` condivise fra tutti gli utenti) e
rate-limiter globale (`1 req/s`) per Big Book API (v15.10.0 Blocco 3).

Conformità ToS `bigbookapi.com/terms`:
- In `external_service_cache` salva ESCLUSIVAMENTE il contatore intero `{"used": N}`,
  MAI titoli, autori, trame o risultati Big Book.
- Sopravvive ai riavvii del server, si azzera al cambio giorno UTC e impedisce sforamenti
  concorrenti tramite `KeyedThreadLocks` + `pg_advisory_xact_lock` su PostgreSQL.
- Su `book_works` consente di salvare SOLO `big_book_id` (ID numerico esente per i ToS).
"""
from __future__ import annotations

import asyncio
from datetime import datetime, timezone
import json
import time
from typing import Optional, Tuple
from weakref import WeakKeyDictionary

from sqlalchemy import select, text
from sqlalchemy.orm import Session

from backend.core.concurrency import KeyedThreadLocks
from backend.core.external_cache_models import ExternalServiceCache
from backend.domains.trackers.book_work_models import BookWork

BIG_BOOK_DAILY_UTC_LIMIT = 45
BIG_BOOK_MIN_INTERVAL_SECONDS = 1.0
BIG_BOOK_QUOTA_NAMESPACE = "books_bigbook_quota"

_quota_thread_locks: KeyedThreadLocks[str] = KeyedThreadLocks()
_rate_locks_by_loop: WeakKeyDictionary[asyncio.AbstractEventLoop, asyncio.Lock] = WeakKeyDictionary()
_last_call_monotonic: float = 0.0


def reset_bigbook_runtime_for_tests() -> None:
    """Resetta solo il timestamp RAM del rate-limit `1 req/s` (NON tocca la quota persistita in DB)."""
    global _last_call_monotonic
    _last_call_monotonic = 0.0


def _get_rate_lock() -> asyncio.Lock:
    loop = asyncio.get_running_loop()
    lock = _rate_locks_by_loop.get(loop)
    if lock is None:
        lock = asyncio.Lock()
        _rate_locks_by_loop[loop] = lock
    return lock


async def wait_bigbook_rate_limit_slot(min_interval_seconds: float = BIG_BOOK_MIN_INTERVAL_SECONDS) -> None:
    global _last_call_monotonic
    async with _get_rate_lock():
        now = time.monotonic()
        wait = (_last_call_monotonic + min_interval_seconds) - now
        if wait > 0:
            await asyncio.sleep(wait)
        _last_call_monotonic = time.monotonic()


def _quota_cache_key_for_utc_day(now_utc: datetime) -> str:
    day = now_utc.astimezone(timezone.utc).date().isoformat()
    return f"{BIG_BOOK_QUOTA_NAMESPACE}:utc:{day}"


def try_consume_bigbook_quota_sync(
    db: Session,
    *,
    now_utc: Optional[datetime] = None,
    daily_limit: int = BIG_BOOK_DAILY_UTC_LIMIT,
) -> Tuple[bool, int, int]:
    """Consuma atomicamente 1 slot della quota giornaliera UTC (conta anche ricerche ed errori)."""
    ref = (now_utc or datetime.now(timezone.utc)).astimezone(timezone.utc)
    storage_key = _quota_cache_key_for_utc_day(ref)

    with _quota_thread_locks.acquire(storage_key):
        bind = db.get_bind()
        if bind is not None and bind.dialect.name == "postgresql":
            db.execute(text("SELECT pg_advisory_xact_lock(hashtext(:k))"), {"k": storage_key})

        row = db.execute(
            select(ExternalServiceCache).where(ExternalServiceCache.cache_key == storage_key)
        ).scalar_one_or_none()
        used = 0
        if row is not None and row.payload_json:
            try:
                parsed = json.loads(row.payload_json) if isinstance(row.payload_json, str) else row.payload_json
                if isinstance(parsed, dict):
                    used = int(parsed.get("used", 0))
            except Exception:
                used = 0
        if used >= daily_limit:
            return False, used, daily_limit

        new_used = used + 1
        serialized = json.dumps({"used": new_used}, separators=(",", ":"))
        if row is None:
            row = ExternalServiceCache(
                cache_key=storage_key,
                namespace=BIG_BOOK_QUOTA_NAMESPACE,
                payload_json=serialized,
                cached_at=ref,
                valid_for_date=ref.date(),
                updated_at=ref,
            )
            db.add(row)
        else:
            row.payload_json = serialized
            row.updated_at = ref
        db.commit()
        return True, new_used, daily_limit


def save_work_big_book_id_sync(db: Session, *, work_id: int, big_book_id: int) -> None:
    """Persiste ESCLUSIVAMENTE l'ID numerico `big_book_id` sull'Opera (unico campo ammesso dai ToS)."""
    work = db.get(BookWork, work_id)
    if work is not None and work.big_book_id != big_book_id:
        work.big_book_id = int(big_book_id)
        db.commit()
