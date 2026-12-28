"""
Helper puri di serializzazione/parsing eventi tra Vita (`Event`) e Google Calendar v3.
Estratti da `sync_service.py` per mantenere i moduli snelli (< 350 righe).
"""
from __future__ import annotations

from datetime import date, datetime, timedelta, timezone
from typing import Any, Optional
from zoneinfo import ZoneInfo

from backend.core.external_cache import now_rome
from backend.domains.events.models import Event


def format_rome_label(iso_utc: Optional[str]) -> Optional[str]:
    if not iso_utc:
        return None
    try:
        parsed = datetime.fromisoformat(iso_utc.replace("Z", "+00:00"))
        return now_rome(parsed).strftime("%d/%m/%Y %H:%M")
    except Exception:
        return None


def parse_google_datetime(dt_str: str, default_tz_name: str = "Europe/Rome") -> datetime:
    """Converte una stringa dateTime RFC3339 da Google in un datetime locale naive."""
    clean_str = dt_str.replace("Z", "+00:00") if dt_str.endswith("Z") else dt_str
    parsed = datetime.fromisoformat(clean_str)
    try:
        target_tz = ZoneInfo(default_tz_name)
    except Exception:
        target_tz = ZoneInfo("Europe/Rome")

    if parsed.tzinfo is not None:
        return parsed.astimezone(target_tz).replace(tzinfo=None)
    return parsed


def format_event_payload(event: Event, time_zone: str = "Europe/Rome") -> dict[str, Any]:
    """Costruisce il payload JSON Google Calendar v3 con `vita_event_id` idempotente."""
    payload: dict[str, Any] = {
        "summary": event.titolo,
        "description": event.descrizione or "",
        "extendedProperties": {
            "private": {
                "vita_event_id": str(event.id),
            }
        },
    }
    if event.luogo:
        payload["location"] = event.luogo

    if event.tutto_il_giorno:
        start_date_str = event.data_inizio.strftime("%Y-%m-%d")
        end_base = event.data_fine if event.data_fine else event.data_inizio
        end_date_str = (end_base + timedelta(days=1)).strftime("%Y-%m-%d")
        payload["start"] = {"date": start_date_str}
        payload["end"] = {"date": end_date_str}
    else:
        start_dt_str = event.data_inizio.replace(tzinfo=None).strftime("%Y-%m-%dT%H:%M:%S")
        end_dt = event.data_fine if event.data_fine else (event.data_inizio + timedelta(hours=1))
        end_dt_str = end_dt.replace(tzinfo=None).strftime("%Y-%m-%dT%H:%M:%S")
        payload["start"] = {"dateTime": start_dt_str, "timeZone": time_zone}
        payload["end"] = {"dateTime": end_dt_str, "timeZone": time_zone}

    if event.rrule:
        rrule_clean = event.rrule.strip()
        if not rrule_clean.startswith("RRULE:"):
            rrule_clean = f"RRULE:{rrule_clean}"
        payload["recurrence"] = [rrule_clean]

    return payload


def extract_vita_event_id(item: dict[str, Any]) -> Optional[int]:
    ext = item.get("extendedProperties")
    if not isinstance(ext, dict):
        return None
    priv = ext.get("private")
    if not isinstance(priv, dict):
        return None
    raw_id = priv.get("vita_event_id")
    if raw_id is None:
        return None
    try:
        val = int(str(raw_id).strip())
        return val if val > 0 else None
    except (TypeError, ValueError):
        return None


def parse_google_item_dates(
    item: dict[str, Any],
    time_zone: str,
) -> Optional[tuple[bool, datetime, Optional[datetime]]]:
    start_obj = item.get("start") or {}
    end_obj = item.get("end") or {}
    if "date" in start_obj:
        try:
            d_start = date.fromisoformat(start_obj["date"])
            data_inizio = datetime(
                d_start.year, d_start.month, d_start.day, 0, 0, 0, tzinfo=timezone.utc
            )
        except Exception:
            return None
        data_fine = data_inizio
        if "date" in end_obj:
            try:
                d_end = date.fromisoformat(end_obj["date"]) - timedelta(days=1)
                data_fine = datetime(
                    d_end.year, d_end.month, d_end.day, 23, 59, 59, tzinfo=timezone.utc
                )
            except Exception:
                data_fine = data_inizio
        return True, data_inizio, data_fine

    if "dateTime" in start_obj:
        try:
            data_inizio = parse_google_datetime(start_obj["dateTime"], default_tz_name=time_zone)
        except Exception:
            return None
        data_fine = None
        if "dateTime" in end_obj:
            try:
                data_fine = parse_google_datetime(end_obj["dateTime"], default_tz_name=time_zone)
            except Exception:
                data_fine = None
        return False, data_inizio, data_fine

    return None
