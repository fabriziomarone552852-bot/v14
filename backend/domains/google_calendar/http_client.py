"""
Client HTTP controllato (httpx.Client con timeout espliciti) per Google Calendar API
(`v15.9.19`, `PERF-005`). Sostituisce `urllib.request.urlopen` senza dipendenze legacy.
"""
from __future__ import annotations

import logging
from typing import Any, Optional

import httpx

from backend.core.external_cache import GOOGLE_HTTP_TIMEOUT, format_external_error

logger = logging.getLogger(__name__)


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
