"""Utilità di cifratura simmetrica at-rest (Fernet) per le Time Capsules."""
from __future__ import annotations

import base64
import logging
from typing import Optional

from cryptography.fernet import Fernet, InvalidToken
from cryptography.hazmat.primitives import hashes
from cryptography.hazmat.primitives.kdf.hkdf import HKDF

from backend.core.settings import get_settings

logger = logging.getLogger(__name__)

_ENC_PREFIX = "enc:v1:"
_HKDF_SALT = b"vita-time-capsule-salt-v1"
_HKDF_INFO = b"time-capsule-fernet-v1"


def _derive_fernet_key(secret_material: str) -> bytes:
    hkdf = HKDF(
        algorithm=hashes.SHA256(),
        length=32,
        salt=_HKDF_SALT,
        info=_HKDF_INFO,
    )
    raw_key = hkdf.derive(secret_material.encode("utf-8"))
    return base64.urlsafe_b64encode(raw_key)


def _get_fernet() -> Fernet:
    settings = get_settings()
    custom_key = (
        settings.time_capsule_encryption_key.get_secret_value().strip()
        if settings.time_capsule_encryption_key
        else ""
    )
    if custom_key:
        try:
            return Fernet(custom_key.encode("utf-8"))
        except Exception:
            return Fernet(_derive_fernet_key(custom_key))

    return Fernet(_derive_fernet_key(settings.secret_key.get_secret_value()))


def encrypt_text(plaintext: str) -> str:
    """Cifra una stringa in chiaro con prefisso versionato."""
    token = _get_fernet().encrypt(plaintext.encode("utf-8")).decode("ascii")
    return f"{_ENC_PREFIX}{token}"


def encrypt_optional_text(plaintext: Optional[str]) -> Optional[str]:
    if plaintext is None:
        return None
    return encrypt_text(plaintext)


def decrypt_text(stored: str) -> str:
    """Decifra una stringa salvata nel DB (retrocompatibile con eventuali record non cifrati)."""
    if not stored.startswith(_ENC_PREFIX):
        return stored

    token = stored[len(_ENC_PREFIX):]
    try:
        return _get_fernet().decrypt(token.encode("ascii")).decode("utf-8")
    except InvalidToken:
        logger.warning("[TIME_CAPSULE] Impossibile decifrare la capsula con la chiave corrente.")
        return "[Contenuto cifrato non decifrabile con la chiave attuale]"


def decrypt_optional_text(stored: Optional[str]) -> Optional[str]:
    if stored is None:
        return None
    return decrypt_text(stored)
