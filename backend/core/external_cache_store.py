"""
Storage sincrono su RAM + tabella PostgreSQL `external_service_cache` con upsert sicuro
(`SAVEPOINT`), potatura LRU per namespace e cancellazione puntuale (`v15.9.19`, `PERF-005`).
"""
from __future__ import annotations

import copy
from dataclasses import dataclass
from datetime import date, datetime, timezone
import hashlib
import json
import logging
import threading
from typing import Any, Optional
from zoneinfo import ZoneInfo

import httpx
from fastapi import HTTPException
from sqlalchemy import delete, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from backend.core.external_cache_models import ExternalServiceCache

logger = logging.getLogger(__name__)

ROME_TZ = ZoneInfo("Europe/Rome")

EXTERNAL_HTTP_TIMEOUT = httpx.Timeout(connect=5.0, read=12.0, write=5.0, pool=5.0)
GOOGLE_HTTP_TIMEOUT = httpx.Timeout(connect=5.0, read=10.0, write=5.0, pool=5.0)
DEFAULT_MAX_NAMESPACE_ENTRIES = 100


@dataclass
class CachedPayload:
    payload: Any
    cached_at: datetime
    valid_for_date: Optional[date] = None
    from_cache: bool = False
    stale: bool = False


_ram_lock = threading.Lock()
_ram_cache: dict[str, CachedPayload] = {}


def now_utc() -> datetime:
    return datetime.now(timezone.utc)


def now_rome(reference_utc: Optional[datetime] = None) -> datetime:
    base = reference_utc if reference_utc is not None else now_utc()
    if base.tzinfo is None:
        base = base.replace(tzinfo=timezone.utc)
    return base.astimezone(ROME_TZ)


def today_rome(reference_utc: Optional[datetime] = None) -> date:
    return now_rome(reference_utc).date()


def ensure_aware_utc(dt: datetime) -> datetime:
    if dt.tzinfo is None:
        return dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(timezone.utc)


def format_external_error(exc: BaseException) -> str:
    cls_name = type(exc).__name__
    if isinstance(exc, HTTPException):
        return f"HTTPException({exc.status_code}): {exc.detail}"
    msg = str(exc).strip()
    if msg:
        return f"{cls_name}: {msg}"
    rep = repr(exc).strip()
    return rep if rep else cls_name


def make_storage_key(namespace: str, raw_key: str) -> str:
    clean_ns = namespace.strip()[:40]
    full = f"{clean_ns}:{raw_key.strip()}"
    if len(full) <= 160:
        return full
    digest = hashlib.sha256(full.encode("utf-8")).hexdigest()[:24]
    prefix_budget = 160 - len(clean_ns) - 1 - len(digest) - 1
    trimmed = raw_key.strip()[: max(8, prefix_budget)]
    return f"{clean_ns}:{trimmed}:{digest}"


def get_ram_entry(storage_key: str) -> Optional[CachedPayload]:
    with _ram_lock:
        return _ram_cache.get(storage_key)


def set_ram_entry(storage_key: str, entry: CachedPayload) -> None:
    with _ram_lock:
        _ram_cache[storage_key] = entry


def clear_external_ram_cache(namespace: Optional[str] = None) -> None:
    """Svuota la cache in RAM (tutto o solo uno specifico namespace; usato nei test)."""
    with _ram_lock:
        if namespace is None:
            _ram_cache.clear()
            return
        prefix = f"{namespace.strip()}:"
        for k in [key for key in _ram_cache if key.startswith(prefix)]:
            _ram_cache.pop(k, None)


def _prune_namespace_lru_sync(db: Session, namespace: str, max_entries: int) -> None:
    if max_entries <= 0:
        return
    keys_asc = list(
        db.execute(
            select(ExternalServiceCache.cache_key)
            .where(ExternalServiceCache.namespace == namespace)
            .order_by(
                ExternalServiceCache.cached_at.asc(),
                ExternalServiceCache.cache_key.asc(),
            )
        ).scalars().all()
    )
    overflow = len(keys_asc) - max_entries
    if overflow <= 0:
        return
    to_delete = keys_asc[:overflow]
    db.execute(
        delete(ExternalServiceCache).where(ExternalServiceCache.cache_key.in_(to_delete))
    )
    with _ram_lock:
        for old_key in to_delete:
            _ram_cache.pop(old_key, None)


def read_db_cache_entry_sync(
    db: Session,
    namespace: str,
    raw_key: str,
) -> Optional[CachedPayload]:
    """Legge un elemento da `external_service_cache` (sicuro anche se la tabella manca)."""
    storage_key = make_storage_key(namespace, raw_key)
    try:
        row = db.get(ExternalServiceCache, storage_key)
        if row is None:
            return None
        return CachedPayload(
            payload=json.loads(row.payload_json),
            cached_at=ensure_aware_utc(row.cached_at),
            valid_for_date=row.valid_for_date,
            from_cache=True,
            stale=False,
        )
    except Exception as exc:
        logger.warning(
            "Lettura external_service_cache (%s) fallita: %s",
            storage_key,
            format_external_error(exc),
        )
        return None


def write_db_cache_entry_sync(
    db: Session,
    namespace: str,
    raw_key: str,
    payload: Any,
    *,
    cached_at: Optional[datetime] = None,
    valid_for_date: Optional[date] = None,
    max_entries: int = DEFAULT_MAX_NAMESPACE_ENTRIES,
    commit: bool = True,
) -> CachedPayload:
    """Persiste un payload JSON in `external_service_cache` con upsert sicuro e potatura LRU."""
    storage_key = make_storage_key(namespace, raw_key)
    eff_ns = namespace.strip()[:40]
    eff_cached_at = ensure_aware_utc(cached_at or now_utc())
    eff_updated_at = now_utc()
    serialized = json.dumps(payload, ensure_ascii=False, separators=(",", ":"))

    try:
        existing = db.get(ExternalServiceCache, storage_key)
        if existing is None:
            try:
                with db.begin_nested():
                    db.add(
                        ExternalServiceCache(
                            cache_key=storage_key,
                            namespace=eff_ns,
                            payload_json=serialized,
                            cached_at=eff_cached_at,
                            valid_for_date=valid_for_date,
                            updated_at=eff_updated_at,
                        )
                    )
                    db.flush()
            except IntegrityError:
                existing = db.get(ExternalServiceCache, storage_key)
                if existing is not None:
                    existing.namespace = eff_ns
                    existing.payload_json = serialized
                    existing.cached_at = eff_cached_at
                    existing.valid_for_date = valid_for_date
                    existing.updated_at = eff_updated_at
        else:
            existing.namespace = eff_ns
            existing.payload_json = serialized
            existing.cached_at = eff_cached_at
            existing.valid_for_date = valid_for_date
            existing.updated_at = eff_updated_at

        _prune_namespace_lru_sync(db, eff_ns, max_entries)
        if commit:
            db.commit()
    except Exception as exc:
        if commit:
            db.rollback()
        logger.warning(
            "Salvataggio external_service_cache (%s) fallito: %s",
            storage_key,
            format_external_error(exc),
        )

    set_ram_entry(
        storage_key,
        CachedPayload(
            payload=copy.deepcopy(payload),
            cached_at=eff_cached_at,
            valid_for_date=valid_for_date,
            from_cache=True,
            stale=False,
        ),
    )
    return CachedPayload(
        payload=copy.deepcopy(payload),
        cached_at=eff_cached_at,
        valid_for_date=valid_for_date,
        from_cache=False,
        stale=False,
    )


def delete_cache_entry_sync(
    db: Session,
    namespace: str,
    raw_key: str,
    *,
    commit: bool = False,
) -> bool:
    """Rimuove una voce da RAM e da `external_service_cache` (idempotente)."""
    storage_key = make_storage_key(namespace, raw_key)
    with _ram_lock:
        _ram_cache.pop(storage_key, None)

    try:
        res = db.execute(
            delete(ExternalServiceCache).where(
                ExternalServiceCache.cache_key == storage_key
            )
        )
        if commit:
            db.commit()
        return bool(res.rowcount and res.rowcount > 0)
    except Exception as exc:
        if commit:
            db.rollback()
        logger.warning(
            "Eliminazione external_service_cache (%s) fallita: %s",
            storage_key,
            format_external_error(exc),
        )
        return False
