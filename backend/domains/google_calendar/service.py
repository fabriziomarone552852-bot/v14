"""
Facciata pubblica del dominio Google Calendar (`v15.9.19`, `PERF-005`).
Mantiene retrocompatibili tutti gli import storici delegando ai moduli snelli:
- `http_client.py`: chiamate HTTP controllate `httpx.Client` (zero `urllib.request.urlopen`);
- `oauth_service.py`: OAuth 2.0, stato JWT e refresh token;
- `sync_service.py`: sincronizzazione bidirezionale atomica/idempotente, lock per utente e cache persistente.
"""
from __future__ import annotations

from backend.domains.google_calendar.http_client import _http_request
from backend.domains.google_calendar.oauth_service import (
    GOOGLE_AUTH_URL,
    GOOGLE_TOKEN_URL,
    GOOGLE_USERINFO_URL,
    SCOPES,
    _get_client_credentials,
    generate_auth_url,
    get_valid_access_token,
    handle_oauth_callback,
    verify_oauth_state,
)
from backend.domains.google_calendar.sync_service import (
    GCAL_SYNC_CACHE_NS,
    GOOGLE_CALENDAR_API_BASE,
    _format_event_payload,
    _parse_google_datetime,
    clear_sync_cache_for_user,
    delete_event_from_google,
    disconnect_google,
    get_calendar_timezone,
    get_sync_cache_status,
    sync_all_events,
    sync_bidirectional,
    sync_event_to_google,
    toggle_sync,
)

__all__ = [
    "GOOGLE_AUTH_URL",
    "GOOGLE_TOKEN_URL",
    "GOOGLE_USERINFO_URL",
    "GOOGLE_CALENDAR_API_BASE",
    "GCAL_SYNC_CACHE_NS",
    "SCOPES",
    "_http_request",
    "_get_client_credentials",
    "_format_event_payload",
    "_parse_google_datetime",
    "generate_auth_url",
    "verify_oauth_state",
    "handle_oauth_callback",
    "get_valid_access_token",
    "get_calendar_timezone",
    "sync_event_to_google",
    "delete_event_from_google",
    "sync_all_events",
    "sync_bidirectional",
    "disconnect_google",
    "toggle_sync",
    "get_sync_cache_status",
    "clear_sync_cache_for_user",
]
