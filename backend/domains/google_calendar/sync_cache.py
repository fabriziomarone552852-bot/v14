"""
Persistenza e fallback cache (`external_service_cache`) per la sincronizzazione
Google Calendar (`v15.9.19`, `PERF-005`, Precisazione 9).
"""
from __future__ import annotations

from typing import Any, Optional

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from backend.core.external_cache import (
    delete_cache_entry_sync,
    read_db_cache_entry_sync,
    write_db_cache_entry_sync,
)
from backend.domains.events.models import Event
from backend.domains.google_calendar.event_mapper import format_rome_label

GCAL_SYNC_CACHE_NS = "gcal_sync"


def _gcal_cache_key(user_id: int) -> str:
    return f"user:{int(user_id)}"


def count_synced_events(db: Session, user_id: int) -> int:
    return int(
        db.execute(
            select(func.count(Event.id)).where(
                Event.user_id == user_id,
                Event.google_event_id.is_not(None),
            )
        ).scalar()
        or 0
    )


def get_sync_cache_status(db: Session, user_id: int) -> Optional[dict[str, Any]]:
    """Legge i metadati dell'ultima sincronizzazione valida da `external_service_cache`."""
    entry = read_db_cache_entry_sync(db, GCAL_SYNC_CACHE_NS, _gcal_cache_key(user_id))
    if entry is None or not isinstance(entry.payload, dict):
        return None
    payload = dict(entry.payload)
    payload.setdefault("last_synced_at", entry.cached_at.isoformat())
    return payload


def save_sync_cache_status(
    db: Session,
    user_id: int,
    payload: dict[str, Any],
    *,
    cached_at: Any,
) -> None:
    write_db_cache_entry_sync(
        db,
        GCAL_SYNC_CACHE_NS,
        _gcal_cache_key(user_id),
        payload,
        cached_at=cached_at,
        commit=True,
    )


def clear_sync_cache_for_user(
    db: Session,
    user_id: int,
    *,
    commit: bool = False,
) -> bool:
    """Rimuove la riga `gcal_sync` dell'utente (usato su disconnect e cancellazione account)."""
    return delete_cache_entry_sync(
        db,
        GCAL_SYNC_CACHE_NS,
        _gcal_cache_key(user_id),
        commit=commit,
    )


def build_unavailable_fallback(
    db: Session,
    user_id: int,
    last_cache: Optional[dict[str, Any]],
) -> dict[str, Any]:
    last_synced_at = last_cache.get("last_synced_at") if last_cache else None
    cached_count = (
        int(last_cache["cached_events_count"])
        if last_cache and isinstance(last_cache.get("cached_events_count"), int)
        else count_synced_events(db, user_id)
    )
    rome_label = format_rome_label(last_synced_at)
    warning = (
        f"Google Calendar non risponde. Mostrati i dati dell'ultima sincronizzazione valida ({rome_label})."
        if rome_label
        else "Google Calendar non raggiungibile in questo momento. Gli eventi locali restano al sicuro."
    )
    return {
        "success": False,
        "imported_count": 0,
        "updated_count": 0,
        "deleted_count": 0,
        "pushed_count": 0,
        "from_cache": True,
        "stale": True,
        "last_synced_at": last_synced_at,
        "cached_events_count": cached_count,
        "warning": warning,
        "message": warning,
    }
