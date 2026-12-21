"""
Helper condivisi per mascheramento credenziali database e configurazione Alembic
usati da `container_entrypoint.py` e `backend/domains/system_boot/migrations.py`.
"""
from __future__ import annotations

import re
import urllib.parse
from pathlib import Path

from alembic.config import Config as AlembicConfig
from sqlalchemy.engine.url import make_url

ROOT_DIR: Path = Path(__file__).resolve().parents[2]
_URL_PASSWORD_FALLBACK_RE = re.compile(r"(://[^:/@\s]+:)([^@\s]+)(@)")


def mask_database_url(raw_url: str) -> tuple[str, str, str]:
    """
    Restituisce `(masked_url, host_port, db_name)` nascondendo sempre la password con `***`.
    """
    cleaned = raw_url.strip()
    try:
        url_obj = make_url(cleaned)
        masked_url = url_obj.render_as_string(hide_password=True)
        if url_obj.get_backend_name() == "sqlite":
            host_port = "sqlite"
            db_name = url_obj.database or ":memory:"
        else:
            host = url_obj.host or "localhost"
            host_port = f"{host}:{url_obj.port}" if url_obj.port else host
            db_name = url_obj.database or "<unknown>"
        return masked_url, host_port, db_name
    except Exception:
        masked_fallback = _URL_PASSWORD_FALLBACK_RE.sub(r"\1***\3", cleaned)
        return masked_fallback, "<unparsed-host>", "<unparsed-db>"


def sanitize_secret_text(message: str, raw_url: str) -> str:
    """
    Rimuove qualsiasi occorrenza della password (letterale nell'URL, decodificata o URL-encoded)
    da un messaggio di errore.
    """
    sanitized = _URL_PASSWORD_FALLBACK_RE.sub(r"\1***\3", message)
    cleaned_url = raw_url.strip()
    candidates: set[str] = set()

    raw_match = _URL_PASSWORD_FALLBACK_RE.search(cleaned_url)
    if raw_match and raw_match.group(2):
        candidates.add(raw_match.group(2))

    try:
        url_obj = make_url(cleaned_url)
        pwd = url_obj.password
        if pwd:
            candidates.add(pwd)
            candidates.add(urllib.parse.quote(pwd, safe=""))
    except Exception:
        pass

    for secret in sorted(candidates, key=len, reverse=True):
        if secret:
            sanitized = sanitized.replace(secret, "***")
    return sanitized


def build_alembic_config(
    target_url: str,
    ini_path: Path | None = None,
    script_location: Path | None = None,
) -> AlembicConfig:
    """Costruisce una `AlembicConfig` isolata puntata a `target_url`."""
    resolved_ini = ini_path if ini_path is not None else (ROOT_DIR / "alembic.ini")
    resolved_scripts = script_location if script_location is not None else (ROOT_DIR / "alembic")

    if not resolved_ini.is_file():
        raise FileNotFoundError(f"File di configurazione Alembic non trovato: {resolved_ini}")
    if not resolved_scripts.is_dir():
        raise FileNotFoundError(f"Cartella migrazioni Alembic non trovata: {resolved_scripts}")

    cfg = AlembicConfig(str(resolved_ini))
    cfg.set_main_option("script_location", str(resolved_scripts))
    cfg.set_main_option("sqlalchemy.url", target_url.replace("%", "%%"))
    cfg.attributes["target_url"] = target_url
    cfg.attributes["configure_logger"] = False
    return cfg


__all__ = [
    "ROOT_DIR",
    "build_alembic_config",
    "mask_database_url",
    "sanitize_secret_text",
]
