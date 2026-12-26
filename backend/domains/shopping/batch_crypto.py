"""
Derivazione crittografica separata (`HKDF-SHA256`), permutazione Feistel biunivoca (`0` collisioni,
`|id| <= Number.MAX_SAFE_INTEGER`) per gli ID negativi degli acquisti altrui e cifratura Fernet dei
cursori keyset dello storico scontrini (`v15.9.17`, Blocco B2-fix).

Isolamento delle chiavi:
- Non usa MAI `SECRET_KEY` grezza come chiave HMAC o Fernet.
- Deriva due sotto-chiavi da 256 bit crittograficamente indipendenti tramite `HKDF-SHA256` (con `salt`
  e `info` distinti da JWT `HS256`, OAuth Google e Time Capsules `vita-time-capsule-salt-v1`), partendo
  da `SHOPPING_ANON_ENCRYPTION_KEY` se configurata, altrimenti da `SECRET_KEY`.
- Poiché gli ID anonimi e i cursori di paginazione sono effimeri (mai salvati nel DB) e un cursore non
  più valido fa ripartire automaticamente dalla prima pagina (`200 OK`), un'eventuale rotazione di
  `SHOPPING_ANON_ENCRYPTION_KEY` ha impatto zero sui dati persistenti.
"""
from __future__ import annotations

import base64
from functools import lru_cache
import hmac
import json
import struct
from typing import Dict, Optional

from cryptography.fernet import Fernet, InvalidToken
from cryptography.hazmat.primitives import hashes
from cryptography.hazmat.primitives.kdf.hkdf import HKDF

from backend.core.settings import get_settings

JS_MAX_SAFE_INTEGER = (1 << 53) - 1  # 9_007_199_254_740_991

_ANON_ID_HKDF_SALT = b"vita-shopping-anon-id-salt-v1"
_ANON_ID_HKDF_INFO = b"shopping-anon-batch-id-feistel-v1"

_CURSOR_HKDF_SALT = b"vita-shopping-cursor-salt-v1"
_CURSOR_HKDF_INFO = b"shopping-paged-cursor-fernet-v1"
_CURSOR_VIEWER_HKDF_SALT = b"vita-shopping-cursor-viewer-salt-v1"

_FEISTEL_ROUNDS = 6
_TIER1_LIMIT = 1 << 32  # 4_294_967_296 (disgiunto da -Date.now() ~ -1.76e12)
_TIER2_SPAN = 1 << 48   # 281_474_976_710_656 (<< Number.MAX_SAFE_INTEGER)


def _root_ikm_bytes() -> bytes:
    settings = get_settings()
    custom = (
        settings.shopping_anon_encryption_key.get_secret_value().strip()
        if settings.shopping_anon_encryption_key
        else ""
    )
    source = custom if custom else settings.secret_key.get_secret_value()
    return source.encode("utf-8")


@lru_cache(maxsize=16)
def _derive_anon_id_master_key_from_ikm(ikm: bytes) -> bytes:
    return HKDF(
        algorithm=hashes.SHA256(),
        length=32,
        salt=_ANON_ID_HKDF_SALT,
        info=_ANON_ID_HKDF_INFO,
    ).derive(ikm)


@lru_cache(maxsize=16)
def _derive_cursor_master_key_from_ikm(ikm: bytes) -> bytes:
    return HKDF(
        algorithm=hashes.SHA256(),
        length=32,
        salt=_CURSOR_HKDF_SALT,
        info=_CURSOR_HKDF_INFO,
    ).derive(ikm)


def derive_shopping_anon_id_master_key() -> bytes:
    """Restituisce la sotto-chiave HKDF a 256 bit dedicata agli ID anonimi (separata da `SECRET_KEY`)."""
    return _derive_anon_id_master_key_from_ikm(_root_ikm_bytes())


def derive_shopping_cursor_master_key() -> bytes:
    """Restituisce la sotto-chiave HKDF a 256 bit dedicata ai cursori paginati (separata da `SECRET_KEY`)."""
    return _derive_cursor_master_key_from_ikm(_root_ikm_bytes())


@lru_cache(maxsize=512)
def _viewer_feistel_subkey(master_key: bytes, viewer_user_id: int, tier: int) -> bytes:
    return HKDF(
        algorithm=hashes.SHA256(),
        length=32,
        salt=b"vita-shopping-anon-viewer-v1",
        info=f"viewer:{int(viewer_user_id)}:tier:{int(tier)}".encode("utf-8"),
    ).derive(master_key)


def _feistel_round_prf(subkey: bytes, round_idx: int, right_val: int, mask: int) -> int:
    digest = hmac.digest(subkey, struct.pack(">BQ", round_idx, right_val), "sha256")
    return int.from_bytes(digest[:8], "big") & mask


def _feistel_permute(subkey: bytes, value: int, half_bits: int) -> int:
    mask = (1 << half_bits) - 1
    left = (value >> half_bits) & mask
    right = value & mask
    for r in range(_FEISTEL_ROUNDS):
        left, right = right, left ^ _feistel_round_prf(subkey, r, right, mask)
    return (left << half_bits) | right


def _feistel_unpermute(subkey: bytes, perm_value: int, half_bits: int) -> int:
    mask = (1 << half_bits) - 1
    left = (perm_value >> half_bits) & mask
    right = perm_value & mask
    for r in range(_FEISTEL_ROUNDS - 1, -1, -1):
        prev_right = left
        prev_left = right ^ _feistel_round_prf(subkey, r, prev_right, mask)
        left, right = prev_left, prev_right
    return (left << half_bits) | right


def opaque_anon_batch_id(viewer_user_id: int, batch_id: int) -> int:
    """
    Permutazione pseudocasuale biunivoca (6-round balanced Feistel PRP) per `(viewer_user_id, batch_id)`:
    - Biunivoca (`0` collisioni matematicamente garantite su `[0, 2^32 + 2^48 - 1]`);
    - Stabile tra richieste successive per lo stesso utente, non correlabile tra utenti diversi;
    - Sempre `< 0` (`<= 41` per compatibilità `v15.9.15`) e `|id| <= Number.MAX_SAFE_INTEGER`;
    - Tier 1 (`batch_id < 2^32`): range `[-4_294_967_296, -1]`, disgiunto da `-Date.now()` (`~ -1.76e12`).
    """
    bid = int(batch_id)
    if bid < 0:
        raise ValueError("batch_id reale deve essere >= 0")
    master = derive_shopping_anon_id_master_key()
    if bid < _TIER1_LIMIT:
        subkey = _viewer_feistel_subkey(master, int(viewer_user_id), 1)
        perm = _feistel_permute(subkey, bid, half_bits=16)
        anon_id = -(1 + perm)
    elif bid < _TIER1_LIMIT + _TIER2_SPAN:
        subkey = _viewer_feistel_subkey(master, int(viewer_user_id), 2)
        perm = _feistel_permute(subkey, bid - _TIER1_LIMIT, half_bits=24)
        anon_id = -(_TIER1_LIMIT + 1 + perm)
    else:
        raise ValueError("batch_id fuori dal dominio supportato per Number.MAX_SAFE_INTEGER")
    return anon_id


def invert_anon_batch_id_for_test(viewer_user_id: int, anon_id: int) -> int:
    """Inversa esatta della Feistel PRP (usata esclusivamente nei test automatici di biunivocità)."""
    aid = int(anon_id)
    if aid >= 0:
        raise ValueError("anon_id deve essere < 0")
    master = derive_shopping_anon_id_master_key()
    pos = (-aid) - 1
    if pos < _TIER1_LIMIT:
        subkey = _viewer_feistel_subkey(master, int(viewer_user_id), 1)
        return _feistel_unpermute(subkey, pos, half_bits=16)
    pos2 = pos - _TIER1_LIMIT
    if pos2 < _TIER2_SPAN:
        subkey = _viewer_feistel_subkey(master, int(viewer_user_id), 2)
        return _TIER1_LIMIT + _feistel_unpermute(subkey, pos2, half_bits=24)
    raise ValueError("anon_id fuori dal dominio Feistel")


@lru_cache(maxsize=512)
def _cursor_fernet_cached(cursor_master_key: bytes, viewer_user_id: int, admin_view: bool) -> Fernet:
    scope = "admin" if admin_view else "pool"
    derived = HKDF(
        algorithm=hashes.SHA256(),
        length=32,
        salt=_CURSOR_VIEWER_HKDF_SALT,
        info=f"cursor:{scope}:{int(viewer_user_id)}".encode("utf-8"),
    ).derive(cursor_master_key)
    return Fernet(base64.urlsafe_b64encode(derived))


def encrypt_batch_cursor(viewer_user_id: int, admin_view: bool, payload: Dict[str, object]) -> str:
    """Cifra il cursore keyset con chiave Fernet derivata tramite HKDF-SHA256 per utente e scope."""
    fernet = _cursor_fernet_cached(derive_shopping_cursor_master_key(), int(viewer_user_id), bool(admin_view))
    raw = json.dumps(payload, separators=(",", ":")).encode("utf-8")
    return fernet.encrypt(raw).decode("ascii")


def decrypt_batch_cursor(
    viewer_user_id: int,
    admin_view: bool,
    token: str,
) -> Optional[Dict[str, object]]:
    """Decifra il cursore keyset; restituisce `None` (senza eccezioni) se scaduto, manomesso o di altro utente."""
    if not token or not isinstance(token, str):
        return None
    try:
        fernet = _cursor_fernet_cached(
            derive_shopping_cursor_master_key(), int(viewer_user_id), bool(admin_view)
        )
        raw = fernet.decrypt(token.encode("ascii"))
        parsed = json.loads(raw.decode("utf-8"))
        return parsed if isinstance(parsed, dict) else None
    except (InvalidToken, ValueError, TypeError, UnicodeEncodeError):
        return None
