"""
Centralized TMDB HTTP resilience helpers (`v15.9.13`, `TRACKERS-068`):
1. Uniform `TMDB_TIMEOUT` (`connect=5s, read=12s, write=5s, pool=5s`) across all TMDB HTTP calls.
2. `format_tmdb_error(exc)`: always produces a non-empty diagnostic message (even when `str(exc)`
   is empty, as with `httpx.ConnectTimeout("")`).
3. `raise_tmdb_unavailable(exc, context)`: converts foreground `httpx.HTTPError` / network timeouts
   into a controlled `503 Service Unavailable` with a clear Italian message instead of an unhandled `500`.
4. `get_cached_tmdb_static_catalog(...)`: 24h TTL dual-layer cache (in-memory RAM + persistent JSON
   copy in `config` table under `tmdb_cache:<name>`) with stale-on-error fallback for TMDB genres
   and watch providers (Movies & TV Series), guaranteeing zero HTTP `500` even if TMDB is down
   across container restarts.
"""
from __future__ import annotations

import copy
import json
import logging
import threading
import time
from typing import Any, Awaitable, Callable, Dict, NoReturn, Optional, Tuple, TypeVar

import httpx
from fastapi import HTTPException, status
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from backend.core.concurrency import KeyedAsyncLocks, run_with_db_in_thread
from backend.domains.config.models import Config

logger = logging.getLogger(__name__)

T = TypeVar("T")

TMDB_TIMEOUT = httpx.Timeout(connect=5.0, read=12.0, write=5.0, pool=5.0)
TMDB_STATIC_CATALOG_TTL_SECONDS = 24.0 * 60.0 * 60.0  # 24 ore
TMDB_CACHE_KEY_PREFIX = "tmdb_cache:"

_ram_lock = threading.Lock()
_ram_static_cache: Dict[str, Tuple[float, Any]] = {}
_static_catalog_fetch_locks: KeyedAsyncLocks[str] = KeyedAsyncLocks()


def clear_tmdb_static_ram_cache() -> None:
    """Clear in-memory TMDB static catalog cache (used in tests to simulate container restarts)."""
    with _ram_lock:
        _ram_static_cache.clear()


def format_tmdb_error(exc: BaseException) -> str:
    """
    Format any TMDB / httpx exception into a guaranteed non-empty human-readable string.
    Example: `httpx.ConnectTimeout("")` -> `"ConnectTimeout('')"`.
    """
    cls_name = type(exc).__name__
    msg = str(exc).strip()
    if msg:
        return f"{cls_name}: {msg}"
    rep = repr(exc).strip()
    return rep if rep else cls_name


def raise_tmdb_unavailable(exc: BaseException, context: str = "TMDB") -> NoReturn:
    """Raise a clean HTTP 503 instead of an unhandled 500 when TMDB is unreachable or times out."""
    reason = format_tmdb_error(exc)
    logger.warning("TMDB non raggiungibile (%s): %s", context, reason)
    raise HTTPException(
        status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
        detail=(
            f"Servizio TMDB temporaneamente non raggiungibile ({context}). "
            "Riprova tra qualche istante."
        ),
    ) from exc


def _read_db_cache_entry(
    db: Optional[Session], cfg_key: str
) -> Optional[Tuple[float, Any]]:
    if db is None:
        return None
    try:
        raw_str = db.execute(
            select(Config.value).where(Config.key == cfg_key)
        ).scalar_one_or_none()
        if not raw_str:
            return None
        parsed = json.loads(raw_str)
        if not isinstance(parsed, dict) or "payload" not in parsed:
            return None
        cached_at = float(parsed.get("cached_at_epoch") or 0.0)
        return cached_at, parsed["payload"]
    except Exception as exc:
        logger.warning(
            "Lettura cache persistente TMDB (%s) fallita: %s",
            cfg_key,
            format_tmdb_error(exc),
        )
        return None


def _write_db_cache_entry(
    db: Optional[Session], cfg_key: str, cached_at: float, payload: Any
) -> None:
    if db is None:
        return
    try:
        serialized = json.dumps(
            {"cached_at_epoch": cached_at, "payload": payload},
            ensure_ascii=False,
        )
        desc = f"Cache automatica 24h catalogo statico TMDB ({cfg_key})"
        existing = db.get(Config, cfg_key)
        if existing is None:
            try:
                with db.begin_nested():
                    db.add(Config(key=cfg_key, value=serialized, descrizione=desc))
                    db.flush()
            except IntegrityError:
                existing = db.get(Config, cfg_key)
                if existing is not None:
                    existing.value = serialized
                    if not existing.descrizione:
                        existing.descrizione = desc
        else:
            existing.value = serialized
            if not existing.descrizione:
                existing.descrizione = desc
        db.commit()
    except Exception as exc:
        db.rollback()
        logger.warning(
            "Salvataggio cache persistente TMDB (%s) fallito: %s",
            cfg_key,
            format_tmdb_error(exc),
        )


async def get_cached_tmdb_static_catalog(
    *,
    cache_name: str,
    fetcher: Callable[[], Awaitable[T]],
    empty_fallback: T,
    db: Optional[Session] = None,
    use_persistent_db: bool = True,
    ttl_seconds: float = TMDB_STATIC_CATALOG_TTL_SECONDS,
    now_epoch: Optional[float] = None,
) -> T:
    """
    Return a TMDB static catalog (`genres` / `providers`) using:
      1. Fresh RAM entry (`< ttl_seconds`) -> 0ms, 0 HTTP, 0 SQL.
      2. Single-flight lock per `cache_name` so concurrent cold calls hit TMDB only once.
      3. Fresh `config` DB entry (`< ttl_seconds`, read in thread) -> 0 HTTP.
      4. Live TMDB fetch (0 DB connections held during HTTP) -> updates RAM + `config` DB in thread.
      5. On ANY live fetch error / timeout / non-200 -> returns last saved copy from RAM or DB
         (stale-on-error), or `empty_fallback` (`200 OK`) on absolute cold first boot.
    """
    eff_now = time.time() if now_epoch is None else float(now_epoch)

    with _ram_lock:
        ram_entry = _ram_static_cache.get(cache_name)
    if ram_entry is not None:
        ram_ts, ram_val = ram_entry
        if (eff_now - ram_ts) < ttl_seconds:
            return copy.deepcopy(ram_val)

    async with _static_catalog_fetch_locks.acquire(cache_name):
        eff_now = time.time() if now_epoch is None else float(now_epoch)
        cfg_key = f"{TMDB_CACHE_KEY_PREFIX}{cache_name}"
        stale_candidate: Optional[T] = None

        with _ram_lock:
            ram_entry = _ram_static_cache.get(cache_name)
        if ram_entry is not None:
            ram_ts, ram_val = ram_entry
            if (eff_now - ram_ts) < ttl_seconds:
                return copy.deepcopy(ram_val)
            stale_candidate = ram_val

        db_entry: Optional[Tuple[float, Any]] = None
        if db is not None:
            db_entry = await run_with_db_in_thread(_read_db_cache_entry, cfg_key, db=db)
        elif use_persistent_db:
            db_entry = await run_with_db_in_thread(_read_db_cache_entry, cfg_key)

        if db_entry is not None:
            db_ts, db_val = db_entry
            if (eff_now - db_ts) < ttl_seconds:
                with _ram_lock:
                    _ram_static_cache[cache_name] = (db_ts, copy.deepcopy(db_val))
                return copy.deepcopy(db_val)
            if stale_candidate is None:
                stale_candidate = db_val

        try:
            fresh_val = await fetcher()
        except Exception as exc:
            reason = format_tmdb_error(exc)
            if stale_candidate is not None:
                logger.warning(
                    "TMDB catalogo '%s' non disponibile (%s): servita ultima copia salvata.",
                    cache_name,
                    reason,
                )
                with _ram_lock:
                    if cache_name not in _ram_static_cache:
                        _ram_static_cache[cache_name] = (0.0, copy.deepcopy(stale_candidate))
                return copy.deepcopy(stale_candidate)

            logger.warning(
                "TMDB catalogo '%s' non disponibile al primo avvio (%s): restituito fallback vuoto.",
                cache_name,
                reason,
            )
            return copy.deepcopy(empty_fallback)

        with _ram_lock:
            _ram_static_cache[cache_name] = (eff_now, copy.deepcopy(fresh_val))

        if db is not None:
            await run_with_db_in_thread(_write_db_cache_entry, cfg_key, eff_now, fresh_val, db=db)
        elif use_persistent_db:
            await run_with_db_in_thread(_write_db_cache_entry, cfg_key, eff_now, fresh_val)

        return copy.deepcopy(fresh_val)
