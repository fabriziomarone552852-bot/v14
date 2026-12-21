"""
Helper programmatico per l'esecuzione automatica delle migrazioni Alembic.
"""
from __future__ import annotations

import logging
from pathlib import Path

from alembic import command
from alembic.config import Config as AlembicConfig

from backend.core.env import BACKEND_DIR
from backend.core.settings import get_settings
from backend.scripts.container_entrypoint import build_alembic_config, mask_database_url

logger = logging.getLogger(__name__)

ROOT_DIR: Path = BACKEND_DIR.parent


def _resolve_alembic_config(target_url: str | None = None) -> tuple[AlembicConfig, str]:
    url = (target_url or get_settings().database_url).strip()
    masked_url, _, _ = mask_database_url(url)
    alembic_cfg = build_alembic_config(
        url,
        ini_path=ROOT_DIR / "alembic.ini",
        script_location=ROOT_DIR / "alembic",
    )
    return alembic_cfg, masked_url


def run_alembic_upgrade(target_url: str | None = None) -> None:
    """
    Esegue la migrazione Alembic al livello 'head' in modo programmatico.

    Non maschera mai gli errori con `stamp('head')`: se una migrazione fallisce,
    propaga l'eccezione reale chiamante.
    """
    alembic_cfg, masked_url = _resolve_alembic_config(target_url)
    logger.info("Esecuzione migrazione programmatica Alembic su URL %s...", masked_url)
    command.upgrade(alembic_cfg, "head")
    logger.info("Migrazione programmatica Alembic (upgrade) completata con successo.")


def stamp_alembic_head(target_url: str | None = None) -> None:
    """
    Registra esplicitamente la revisione 'head' su un database appena creato da zero
    tramite `Base.metadata.create_all()` durante il bootstrap iniziale (`system_boot`).
    """
    alembic_cfg, masked_url = _resolve_alembic_config(target_url)
    logger.info("Registrazione revisione Alembic 'head' (stamp) su nuovo DB %s...", masked_url)
    command.stamp(alembic_cfg, "head")
    logger.info("Alembic versione 'head' registrata con successo (stamp).")


__all__ = ["run_alembic_upgrade", "stamp_alembic_head"]
