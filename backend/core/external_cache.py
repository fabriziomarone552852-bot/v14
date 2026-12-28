"""
Orchestratore asincrono cache a 2 livelli (RAM + PostgreSQL `external_service_cache`)
con single-flight lock per chiave e fallback stale-on-error (`v15.9.19`, `PERF-005`).
"""
from __future__ import annotations

import copy
from datetime import date, datetime
import logging
from typing import Any, Awaitable, Callable, Optional

from fastapi import HTTPException, status
from sqlalchemy.orm import Session

from backend.core.concurrency import KeyedAsyncLocks, run_with_db_in_thread
from backend.core.external_cache_store import (
    CachedPayload,
    DEFAULT_MAX_NAMESPACE_ENTRIES,
    EXTERNAL_HTTP_TIMEOUT,
    GOOGLE_HTTP_TIMEOUT,
    ROME_TZ,
    clear_external_ram_cache,
    delete_cache_entry_sync,
    ensure_aware_utc,
    format_external_error,
    get_ram_entry,
    make_storage_key,
    now_rome,
    now_utc,
    read_db_cache_entry_sync,
    set_ram_entry,
    today_rome,
    write_db_cache_entry_sync,
)

logger = logging.getLogger(__name__)
_single_flight_locks: KeyedAsyncLocks[str] = KeyedAsyncLocks()

__all__ = [
    "CachedPayload",
    "DEFAULT_MAX_NAMESPACE_ENTRIES",
    "EXTERNAL_HTTP_TIMEOUT",
    "GOOGLE_HTTP_TIMEOUT",
    "ROME_TZ",
    "clear_external_ram_cache",
    "delete_cache_entry_sync",
    "format_external_error",
    "get_or_fetch_cached",
    "make_storage_key",
    "now_rome",
    "now_utc",
    "read_db_cache_entry_sync",
    "today_rome",
    "write_db_cache_entry_sync",
]


def _matches_valid_date(entry: CachedPayload, required_valid_date: Optional[date]) -> bool:
    return True if required_valid_date is None else entry.valid_for_date == required_valid_date


def _is_eligible_stale(
    entry: CachedPayload,
    eff_now: datetime,
    *,
    required_valid_date: Optional[date],
    max_stale_age_seconds: Optional[float],
) -> bool:
    if not _matches_valid_date(entry, required_valid_date):
        return False
    if max_stale_age_seconds is None:
        return True
    age_s = (eff_now - ensure_aware_utc(entry.cached_at)).total_seconds()
    return age_s <= max_stale_age_seconds


def _is_fresh(
    entry: CachedPayload,
    eff_now: datetime,
    *,
    ttl_seconds: float,
    required_valid_date: Optional[date],
) -> bool:
    if not _matches_valid_date(entry, required_valid_date):
        return False
    age_s = (eff_now - ensure_aware_utc(entry.cached_at)).total_seconds()
    return 0.0 <= age_s < ttl_seconds


def _clone_cached(entry: CachedPayload, *, from_cache: bool, stale: bool) -> CachedPayload:
    return CachedPayload(
        payload=copy.deepcopy(entry.payload),
        cached_at=entry.cached_at,
        valid_for_date=entry.valid_for_date,
        from_cache=from_cache,
        stale=stale,
    )


async def get_or_fetch_cached(
    *,
    namespace: str,
    raw_key: str,
    ttl_seconds: float,
    fetcher: Callable[[], Awaitable[Any]],
    db: Optional[Session] = None,
    use_persistent_db: bool = True,
    max_stale_age_seconds: Optional[float] = None,
    required_valid_date: Optional[date] = None,
    valid_for_date_on_write: Optional[date] = None,
    now_override_utc: Optional[datetime] = None,
    max_entries: int = DEFAULT_MAX_NAMESPACE_ENTRIES,
    unavailable_detail: str = "Servizio esterno temporaneamente non disponibile.",
) -> CachedPayload:
    """
    Flusso a 2 livelli RAM + `external_service_cache` (0 connessioni DB trattenute
    durante le chiamate HTTP esterne, lock single-flight e fallback stale-on-error).
    """
    storage_key = make_storage_key(namespace, raw_key)
    eff_now = ensure_aware_utc(now_override_utc or now_utc())

    ram_hit = get_ram_entry(storage_key)
    if ram_hit is not None and _is_fresh(
        ram_hit, eff_now, ttl_seconds=ttl_seconds, required_valid_date=required_valid_date
    ):
        return _clone_cached(ram_hit, from_cache=True, stale=False)

    async with _single_flight_locks.acquire(storage_key):
        eff_now = ensure_aware_utc(now_override_utc or now_utc())
        stale_candidate: Optional[CachedPayload] = None

        ram_hit = get_ram_entry(storage_key)
        if ram_hit is not None:
            if _is_fresh(
                ram_hit, eff_now, ttl_seconds=ttl_seconds, required_valid_date=required_valid_date
            ):
                return _clone_cached(ram_hit, from_cache=True, stale=False)
            if _is_eligible_stale(
                ram_hit,
                eff_now,
                required_valid_date=required_valid_date,
                max_stale_age_seconds=max_stale_age_seconds,
            ):
                stale_candidate = ram_hit

        db_hit: Optional[CachedPayload] = None
        if db is not None:
            db_hit = await run_with_db_in_thread(
                read_db_cache_entry_sync, namespace, raw_key, db=db
            )
        elif use_persistent_db:
            db_hit = await run_with_db_in_thread(
                read_db_cache_entry_sync, namespace, raw_key
            )

        if db_hit is not None:
            if _is_fresh(
                db_hit, eff_now, ttl_seconds=ttl_seconds, required_valid_date=required_valid_date
            ):
                set_ram_entry(storage_key, _clone_cached(db_hit, from_cache=True, stale=False))
                return _clone_cached(db_hit, from_cache=True, stale=False)
            if _is_eligible_stale(
                db_hit,
                eff_now,
                required_valid_date=required_valid_date,
                max_stale_age_seconds=max_stale_age_seconds,
            ):
                if stale_candidate is None or db_hit.cached_at > stale_candidate.cached_at:
                    stale_candidate = db_hit

        try:
            fresh_payload = await fetcher()
        except Exception as exc:
            reason = format_external_error(exc)
            if stale_candidate is not None:
                logger.warning(
                    "Servizio esterno '%s' non disponibile (%s): servita ultima copia valida del %s.",
                    storage_key,
                    reason,
                    stale_candidate.cached_at.isoformat(),
                )
                return _clone_cached(stale_candidate, from_cache=True, stale=True)

            logger.warning(
                "Servizio esterno '%s' non disponibile senza copia valida (%s).",
                storage_key,
                reason,
            )
            raise HTTPException(
                status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                detail=unavailable_detail,
            ) from exc

        write_valid_date = (
            valid_for_date_on_write
            if valid_for_date_on_write is not None
            else required_valid_date
        )

        if db is not None:
            await run_with_db_in_thread(
                write_db_cache_entry_sync,
                namespace,
                raw_key,
                fresh_payload,
                cached_at=eff_now,
                valid_for_date=write_valid_date,
                max_entries=max_entries,
                commit=True,
                db=db,
            )
        elif use_persistent_db:
            await run_with_db_in_thread(
                write_db_cache_entry_sync,
                namespace,
                raw_key,
                fresh_payload,
                cached_at=eff_now,
                valid_for_date=write_valid_date,
                max_entries=max_entries,
                commit=True,
            )
        else:
            set_ram_entry(
                storage_key,
                CachedPayload(
                    payload=copy.deepcopy(fresh_payload),
                    cached_at=eff_now,
                    valid_for_date=write_valid_date,
                    from_cache=True,
                    stale=False,
                ),
            )

        return CachedPayload(
            payload=copy.deepcopy(fresh_payload),
            cached_at=eff_now,
            valid_for_date=write_valid_date,
            from_cache=False,
            stale=False,
        )
