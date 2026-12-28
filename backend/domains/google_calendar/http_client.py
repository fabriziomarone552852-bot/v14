"""
Client HTTP controllato (`httpx.Client` con timeout espliciti) e raccolta paginata
sicura degli eventi per Google Calendar API (`v15.9.19`, `PERF-005`).
"""
from __future__ import annotations

import logging
from typing import Any, Optional
from urllib.parse import urlencode

import httpx

from backend.core.external_cache import GOOGLE_HTTP_TIMEOUT, format_external_error

logger = logging.getLogger(__name__)

GOOGLE_CALENDAR_API_BASE = "https://www.googleapis.com/calendar/v3"
MAX_GCAL_LIST_PAGES = 20


def _http_request(
    url: str,
    method: str = "GET",
    data: Optional[dict[str, Any] | bytes] = None,
    headers: Optional[dict[str, str]] = None,
    is_json: bool = False,
    timeout: Optional[float | httpx.Timeout] = None,
) -> tuple[int, Any]:
    """Esegue una chiamata HTTP sincrona verso Google API con timeout controllati."""
    req_headers = headers.copy() if headers else {}
    eff_timeout: httpx.Timeout | float = (
        GOOGLE_HTTP_TIMEOUT
        if timeout is None
        else (
            timeout
            if isinstance(timeout, httpx.Timeout)
            else httpx.Timeout(connect=5.0, read=float(timeout), write=5.0, pool=5.0)
        )
    )

    request_kwargs: dict[str, Any] = {
        "method": method,
        "url": url,
        "headers": req_headers,
    }
    if data is not None:
        if isinstance(data, bytes):
            request_kwargs["content"] = data
        elif is_json:
            request_kwargs["json"] = data
        else:
            request_kwargs["data"] = data

    try:
        with httpx.Client(timeout=eff_timeout) as client:
            response = client.request(**request_kwargs)
        status_code = response.status_code
        if not response.content:
            return status_code, {}
        try:
            return status_code, response.json()
        except Exception:
            return status_code, response.text
    except httpx.HTTPError as err:
        reason = format_external_error(err)
        logger.error("Errore HTTP/timeout verso %s: %s", url, reason)
        return 0, reason
    except Exception as exc:
        reason = format_external_error(exc)
        logger.exception("Eccezione durante chiamata HTTP verso %s: %s", url, reason)
        return 0, reason


def fetch_all_calendar_events(
    access_token: str,
    calendar_id: str = "primary",
    *,
    max_pages: int = MAX_GCAL_LIST_PAGES,
) -> Optional[list[dict[str, Any]]]:
    """
    Scarica l'intero elenco paginato degli eventi da Google Calendar prima di applicare
    qualsiasi modifica locale.

    Garanzia anti-eliminazione parziale/errore:
    - se una qualunque pagina risponde con status != 200, errore di rete/timeout, payload
      non valido, chiave `"error"` nel body, chiave `"items"` assente o non lista;
    - oppure se si raggiunge `max_pages` con `nextPageToken` ancora attivo (elenco troncato)
      o un `nextPageToken` ripetuto in loop;
    restituisce `None` così il chiamante annulla l'intera sincronizzazione senza eliminare nulla.
    """
    all_items: list[dict[str, Any]] = []
    page_token: Optional[str] = None
    seen_tokens: set[str] = set()
    auth_headers = {"Authorization": f"Bearer {access_token}"}

    for _ in range(max_pages):
        params: dict[str, str] = {
            "maxResults": "250",
            "showDeleted": "true",
            "singleEvents": "false",
        }
        if page_token:
            params["pageToken"] = page_token

        url = f"{GOOGLE_CALENDAR_API_BASE}/calendars/{calendar_id}/events?{urlencode(params)}"
        status_code, g_data = _http_request(url, method="GET", headers=auth_headers)

        if status_code != 200 or not isinstance(g_data, dict):
            logger.warning(
                "Google Calendar elenco eventi non valido (status=%s, page_token=%s): %s",
                status_code,
                bool(page_token),
                g_data,
            )
            return None

        if "error" in g_data or "items" not in g_data or not isinstance(g_data["items"], list):
            logger.warning(
                "Google Calendar payload eventi incompleto o con errore (keys=%s).",
                sorted(g_data.keys()),
            )
            return None

        page_items = g_data["items"]
        if any(not isinstance(it, dict) for it in page_items):
            logger.warning("Google Calendar payload eventi corrotto: elementi non oggetto.")
            return None

        all_items.extend(page_items)

        next_token = g_data.get("nextPageToken")
        if not next_token:
            return all_items

        token_str = str(next_token)
        if token_str in seen_tokens:
            logger.warning("Google Calendar nextPageToken ripetuto: elenco interrotto per sicurezza.")
            return None
        seen_tokens.add(token_str)
        page_token = token_str

    logger.warning(
        "Google Calendar elenco eventi troncato oltre %s pagine: annullata sincronizzazione per sicurezza.",
        max_pages,
    )
    return None
