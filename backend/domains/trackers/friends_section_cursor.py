"""
Cursore keyset opaco cifrato per la paginazione del dettaglio amico (Livello 2, Blocco 4D).

Usa una sotto-chiave dedicata derivata da `SECRET_KEY` via `HKDF-SHA256` + `Fernet`
(mai `SECRET_KEY` grezza), così dal token non è possibile leggere né dedurre la data
di eventuali recensioni private.

Ordine a 3 bucket (Parte 1 Blocco 5):
- `bucket = 0`: log visibili con data -> `(sort_val DESC, id DESC)`
- `bucket = 1`: log visibili senza data -> `(id DESC)`
- `bucket = 2`: log privati, SEMPRE in fondo -> `(priv_rank ASC, id ASC)` dove `priv_rank`
  è una permutazione deterministica non cronologica di `id` (zero legame con data o ordine inserimento).
"""
from __future__ import annotations

import base64
from datetime import date, datetime, timezone
import json
from typing import Optional, Tuple, Union

from cryptography.fernet import Fernet, InvalidToken
from cryptography.hazmat.primitives import hashes
from cryptography.hazmat.primitives.kdf.hkdf import HKDF

from backend.core.settings import get_settings

CURSOR_MAX_AGE_SECONDS = 30 * 86400
_CURSOR_HKDF_SALT = b"vita-friends-section-cursor-salt-v1"
_CURSOR_HKDF_INFO = b"friends-section-cursor-key-v1"

CursorSortVal = Union[date, datetime]
DecodedDetailCursor = Tuple[int, Optional[CursorSortVal], Optional[int], int]


def _get_cursor_fernet() -> Fernet:
    raw_secret = get_settings().secret_key
    secret_str = (
        raw_secret.get_secret_value()
        if hasattr(raw_secret, "get_secret_value")
        else str(raw_secret or "")
    ) or "fallback-dev-secret"
    derived = HKDF(
        algorithm=hashes.SHA256(),
        length=32,
        salt=_CURSOR_HKDF_SALT,
        info=_CURSOR_HKDF_INFO,
    ).derive(secret_str.encode("utf-8"))
    return Fernet(base64.urlsafe_b64encode(derived))


def encode_detail_cursor(
    *,
    media_type: str,
    target_id: int,
    friend_id: int,
    bucket: int,
    sort_val: Optional[CursorSortVal],
    priv_rank: Optional[int],
    log_id: int,
) -> str:
    """Cifra la tupla keyset `(bucket, sort_val/priv_rank, log_id)` legata al contesto."""
    kind: Optional[str] = None
    iso_val: Optional[str] = None
    if bucket == 0:
        if isinstance(sort_val, datetime):
            dt_utc = sort_val if sort_val.tzinfo is not None else sort_val.replace(tzinfo=timezone.utc)
            kind = "dt"
            iso_val = dt_utc.astimezone(timezone.utc).isoformat()
        elif isinstance(sort_val, date):
            kind = "d"
            iso_val = sort_val.isoformat()
    payload = {
        "m": media_type,
        "t": int(target_id),
        "f": int(friend_id),
        "b": int(bucket),
        "k": kind,
        "d": iso_val,
        "r": int(priv_rank) if (bucket == 2 and priv_rank is not None) else None,
        "id": int(log_id),
    }
    raw = json.dumps(payload, separators=(",", ":")).encode("utf-8")
    return _get_cursor_fernet().encrypt(raw).decode("ascii")


def decode_detail_cursor(
    cursor: Optional[str],
    *,
    media_type: str,
    target_id: int,
    friend_id: int,
) -> Tuple[Optional[DecodedDetailCursor], bool]:
    """Decodifica il cursore cifrato; se alterato, di altro contesto o scaduto -> `(None, True)`."""
    if not cursor:
        return None, False
    try:
        raw = _get_cursor_fernet().decrypt(cursor.encode("ascii"), ttl=CURSOR_MAX_AGE_SECONDS)
        data = json.loads(raw.decode("utf-8"))
        if not isinstance(data, dict):
            return None, True
        if (
            data.get("m") != media_type
            or int(data.get("t", -1)) != int(target_id)
            or int(data.get("f", -1)) != int(friend_id)
        ):
            return None, True
        bucket = int(data.get("b", -1))
        log_id = int(data.get("id", 0))
        if bucket not in (0, 1, 2) or log_id <= 0:
            return None, True

        parsed_val: Optional[CursorSortVal] = None
        parsed_rank: Optional[int] = None
        if bucket == 0:
            d_raw = data.get("d")
            kind = data.get("k")
            if not isinstance(d_raw, str):
                return None, True
            if kind == "d":
                parsed_val = date.fromisoformat(d_raw)
            elif kind == "dt":
                dt_val = datetime.fromisoformat(d_raw)
                parsed_val = dt_val if dt_val.tzinfo is not None else dt_val.replace(tzinfo=timezone.utc)
            else:
                return None, True
        elif bucket == 2:
            r_raw = data.get("r")
            if r_raw is None:
                return None, True
            parsed_rank = int(r_raw)
        return (bucket, parsed_val, parsed_rank, log_id), False
    except (InvalidToken, ValueError, TypeError, KeyError):
        return None, True
