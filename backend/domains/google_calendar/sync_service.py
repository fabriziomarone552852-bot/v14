"""
Sincronizzazione bidirezionale Google Calendar con resilienza, lock per utente,
pull atomico, push idempotente anti-duplicati (`vita_event_id`) e cache persistente
dell'ultima sincronizzazione (`v15.9.19`, `PERF-005`, Precisazione 9).
"""
from __future__ import annotations

import logging
from typing import Any, Optional

from sqlalchemy import select
from sqlalchemy.orm import Session

from backend.core.concurrency import KeyedThreadLocks
from backend.core.external_cache import now_utc
from backend.domains.events.models import Event
from backend.domains.google_calendar import http_client
from backend.domains.google_calendar import oauth_service
from backend.domains.google_calendar import repository as repo
from backend.domains.google_calendar.event_mapper import (
    extract_vita_event_id,
    format_event_payload as _format_event_payload,
    parse_google_datetime as _parse_google_datetime,
    parse_google_item_dates,
)
from backend.domains.google_calendar.models import UserGoogleAuth
from backend.domains.google_calendar.sync_cache import (
    GCAL_SYNC_CACHE_NS,
    build_unavailable_fallback,
    clear_sync_cache_for_user,
    count_synced_events,
    get_sync_cache_status,
    save_sync_cache_status,
)
from backend.domains.users.models import User

logger = logging.getLogger(__name__)

GOOGLE_CALENDAR_API_BASE = "https://www.googleapis.com/calendar/v3"
_GCAL_SYNC_LOCKS: KeyedThreadLocks[int] = KeyedThreadLocks()


def get_calendar_timezone(access_token: str, calendar_id: str = "primary") -> str:
    """Recupera il fuso orario del calendario Google dell'utente o fallback su Europe/Rome."""
    url = f"{GOOGLE_CALENDAR_API_BASE}/calendars/{calendar_id}"
    try:
        status_code, data = http_client._http_request(
            url,
            method="GET",
            headers={"Authorization": f"Bearer {access_token}"},
        )
        if status_code == 200 and isinstance(data, dict) and data.get("timeZone"):
            return str(data["timeZone"])
    except Exception as exc:
        logger.debug("Fallback fuso orario Europe/Rome per Google Calendar: %s", exc)
    return "Europe/Rome"


def sync_event_to_google(
    db: Session,
    user: User,
    event: Event,
    time_zone: Optional[str] = None,
) -> Optional[str]:
    """Sincronizza un singolo evento verso Google Calendar (PUT se collegato, altrimenti POST)."""
    with _GCAL_SYNC_LOCKS.acquire(user.id):
        auth = repo.get_user_auth(db, user.id)
        if not auth or not auth.sync_enabled:
            return None

        # Se un'altra sync concorrente ha appena collegato l'evento su Google mentre
        # attendevamo il lock, riusiamo quell'ID (PUT) evitando un secondo POST duplicato.
        if event.id is not None and not event.google_event_id:
            fresh_gid = db.execute(
                select(Event.google_event_id).where(Event.id == event.id)
            ).scalar_one_or_none()
            if fresh_gid:
                event.google_event_id = str(fresh_gid)

        access_token = oauth_service.get_valid_access_token(db, auth)
        if not access_token:
            return None

        calendar_id = auth.calendar_id or "primary"
        calendar_tz = time_zone or get_calendar_timezone(access_token, calendar_id)
        payload = _format_event_payload(event, time_zone=calendar_tz)

        try:
            if event.google_event_id:
                url = f"{GOOGLE_CALENDAR_API_BASE}/calendars/{calendar_id}/events/{event.google_event_id}"
                status_code, res_data = http_client._http_request(
                    url,
                    method="PUT",
                    headers={"Authorization": f"Bearer {access_token}"},
                    data=payload,
                    is_json=True,
                )
                if status_code == 200:
                    return event.google_event_id
                if status_code not in (404, 410):
                    logger.warning("Fallito aggiornamento evento Google (%s): %s", status_code, res_data)
                    return None

            url = f"{GOOGLE_CALENDAR_API_BASE}/calendars/{calendar_id}/events"
            status_code, res_data = http_client._http_request(
                url,
                method="POST",
                headers={"Authorization": f"Bearer {access_token}"},
                data=payload,
                is_json=True,
            )
            if status_code in (200, 201) and isinstance(res_data, dict):
                google_id = res_data.get("id")
                if google_id:
                    event.google_event_id = str(google_id)
                    repo.update_event_google_id(db, event.id, str(google_id))
                    return str(google_id)
            else:
                logger.error("Errore creazione evento su Google (%s): %s", status_code, res_data)
        except Exception as exc:
            logger.exception("Eccezione durante sync singolo evento Google Calendar: %s", exc)

        return None


def delete_event_from_google(db: Session, user: User, google_event_id: Optional[str]) -> None:
    """Elimina l'evento da Google Calendar se associato."""
    if not google_event_id:
        return
    with _GCAL_SYNC_LOCKS.acquire(user.id):
        auth = repo.get_user_auth(db, user.id)
        if not auth:
            return
        access_token = oauth_service.get_valid_access_token(db, auth)
        if not access_token:
            return

        calendar_id = auth.calendar_id or "primary"
        url = f"{GOOGLE_CALENDAR_API_BASE}/calendars/{calendar_id}/events/{google_event_id}"
        try:
            status_code, _ = http_client._http_request(
                url,
                method="DELETE",
                headers={"Authorization": f"Bearer {access_token}"},
            )
            if status_code not in (200, 204, 404, 410):
                logger.warning("Eliminazione evento Google fallita (status=%s)", status_code)
        except Exception as exc:
            logger.exception("Eccezione eliminazione evento Google Calendar: %s", exc)


def _apply_google_pull_atomic(
    db: Session,
    user_id: int,
    google_items: list[dict[str, Any]],
    time_zone: str,
) -> tuple[int, int, int]:
    deleted_count = 0
    imported_count = 0
    updated_count = 0

    try:
        local_events = list(
            db.execute(select(Event).where(Event.user_id == user_id)).scalars().all()
        )
        local_by_google_id = {ev.google_event_id: ev for ev in local_events if ev.google_event_id}
        local_by_id = {ev.id: ev for ev in local_events}

        for item in google_items:
            google_id = item.get("id")
            if not google_id:
                continue

            if item.get("status") == "cancelled":
                if google_id in local_by_google_id:
                    ev_to_delete = local_by_google_id.pop(google_id)
                    local_by_id.pop(ev_to_delete.id, None)
                    db.delete(ev_to_delete)
                    deleted_count += 1
                continue

            parsed_dates = parse_google_item_dates(item, time_zone)
            if parsed_dates is None:
                continue
            tutto_il_giorno, data_inizio, data_fine = parsed_dates

            summary = item.get("summary") or "Senza titolo"
            description = item.get("description")
            location = item.get("location")
            rrule = next(
                (
                    r[6:]
                    for r in (item.get("recurrence") or [])
                    if isinstance(r, str) and r.startswith("RRULE:")
                ),
                None,
            )

            existing_ev = local_by_google_id.get(google_id)
            if existing_ev is None:
                vita_id = extract_vita_event_id(item)
                if vita_id is not None and vita_id in local_by_id:
                    candidate = local_by_id[vita_id]
                    if not candidate.google_event_id:
                        candidate.google_event_id = str(google_id)
                        local_by_google_id[str(google_id)] = candidate
                        existing_ev = candidate

            if existing_ev is not None:
                existing_ev.titolo = summary
                existing_ev.descrizione = description
                existing_ev.luogo = location
                existing_ev.data_inizio = data_inizio
                existing_ev.data_fine = data_fine
                existing_ev.tutto_il_giorno = tutto_il_giorno
                existing_ev.rrule = rrule
                updated_count += 1
            else:
                new_ev = Event(
                    titolo=summary,
                    descrizione=description,
                    luogo=location,
                    data_inizio=data_inizio,
                    data_fine=data_fine,
                    tutto_il_giorno=tutto_il_giorno,
                    rrule=rrule,
                    google_event_id=str(google_id),
                    user_id=user_id,
                )
                db.add(new_ev)
                local_by_google_id[str(google_id)] = new_ev
                imported_count += 1

        db.commit()
    except Exception:
        db.rollback()
        raise

    return deleted_count, imported_count, updated_count


def sync_bidirectional(db: Session, user: User) -> dict[str, Any]:
    """Sincronizzazione bidirezionale atomica, idempotente e protetta da lock per utente."""
    with _GCAL_SYNC_LOCKS.acquire(user.id):
        # Assicura che una sessione rimasta in attesa sul lock legga lo stato appena
        # committato da un'eventuale sincronizzazione concorrente (es. telefono + PC).
        db.expire_all()

        auth = repo.get_user_auth(db, user.id)
        if not auth:
            raise ValueError("Google Calendar non è collegato a questo account.")

        last_cache = get_sync_cache_status(db, user.id)
        access_token = oauth_service.get_valid_access_token(db, auth)
        if not access_token:
            return build_unavailable_fallback(db, user.id, last_cache)

        calendar_id = auth.calendar_id or "primary"
        time_zone = get_calendar_timezone(access_token, calendar_id)

        google_items = http_client.fetch_all_calendar_events(access_token, calendar_id)
        if google_items is None:
            return build_unavailable_fallback(db, user.id, last_cache)

        deleted_count, imported_count, updated_count = _apply_google_pull_atomic(
            db, user.id, google_items, time_zone
        )

        unsynced_events = list(
            db.execute(
                select(Event).where(Event.user_id == user.id, Event.google_event_id.is_(None))
            ).scalars().all()
        )
        pushed_count = 0
        push_failed_count = 0
        for ev in unsynced_events:
            try:
                if sync_event_to_google(db, user, ev, time_zone=time_zone):
                    pushed_count += 1
                else:
                    push_failed_count += 1
            except Exception:
                push_failed_count += 1

        synced_at = now_utc()
        synced_at_iso = synced_at.isoformat()
        total_synced = count_synced_events(db, user.id)
        warning = (
            f"{push_failed_count} eventi locali non ancora inviati a Google: verranno riprovati alla prossima sincronizzazione."
            if push_failed_count > 0
            else None
        )

        save_sync_cache_status(
            db,
            user.id,
            {
                "last_synced_at": synced_at_iso,
                "cached_events_count": total_synced,
                "last_sync_warning": warning,
                "imported_count": imported_count,
                "updated_count": updated_count,
                "deleted_count": deleted_count,
                "pushed_count": pushed_count,
            },
            cached_at=synced_at,
        )

        details = [
            f"{count} {label}"
            for count, label in (
                (deleted_count, "rimossi"),
                (imported_count, "importati"),
                (updated_count, "aggiornati"),
                (pushed_count, "inviati a Google"),
            )
            if count > 0
        ]
        summary_str = ", ".join(details) if details else "tutti gli eventi sono già sincronizzati"
        msg = f"Sincronizzazione completata: {summary_str}."
        if warning:
            msg = f"{msg} {warning}"

        return {
            "success": True,
            "imported_count": imported_count,
            "updated_count": updated_count,
            "deleted_count": deleted_count,
            "pushed_count": pushed_count,
            "from_cache": False,
            "stale": push_failed_count > 0,
            "last_synced_at": synced_at_iso,
            "cached_events_count": total_synced,
            "warning": warning,
            "message": msg,
        }


def sync_all_events(db: Session, user: User) -> dict[str, Any]:
    return sync_bidirectional(db, user)


def disconnect_google(db: Session, user: User) -> bool:
    """Disconnette Google Calendar ed elimina subito la relativa riga cache dell'utente."""
    clear_sync_cache_for_user(db, user.id, commit=False)
    removed = repo.delete_user_auth(db, user.id)
    if not removed:
        db.commit()
    return removed


def toggle_sync(db: Session, user: User, sync_enabled: bool) -> Optional[UserGoogleAuth]:
    return repo.update_sync_enabled(db, user.id, sync_enabled)
