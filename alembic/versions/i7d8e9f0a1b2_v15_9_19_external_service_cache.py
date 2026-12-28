"""v15.9.19 Blocco 2 (PERF-005): tabella additiva external_service_cache.

Migrazione puramente additiva, idempotente, compatibile con rollback (Expand/Contract)
ed eseguibile da ruoli applicativi ordinari (`vita_test` / `vita_app`):
- Crea la tabella `external_service_cache` per la cache persistente a 2 livelli
  (RAM + PostgreSQL) dei servizi esterni (Meteo Open-Meteo, Cinema ComingSoon,
  stato sincronizzazione Google Calendar).
- Aggiunge l'indice composito `ix_external_service_cache_ns_cached (namespace, cached_at)`
  per potatura LRU O(1) per namespace.
"""
from __future__ import annotations

from typing import Sequence, Union

from alembic import op


revision: str = "i7d8e9f0a1b2"
down_revision: Union[str, Sequence[str], None] = "h6c7d8e9f0a1"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.execute(
        """
        CREATE TABLE IF NOT EXISTS external_service_cache (
            cache_key VARCHAR(160) PRIMARY KEY,
            namespace VARCHAR(40) NOT NULL,
            payload_json TEXT NOT NULL,
            cached_at TIMESTAMPTZ NOT NULL,
            valid_for_date DATE NULL,
            updated_at TIMESTAMPTZ NOT NULL
        )
        """
    )
    op.execute(
        """
        CREATE INDEX IF NOT EXISTS ix_external_service_cache_ns_cached
        ON external_service_cache (namespace, cached_at)
        """
    )


def downgrade() -> None:
    op.execute("DROP INDEX IF EXISTS ix_external_service_cache_ns_cached")
    op.execute("DROP TABLE IF EXISTS external_service_cache")
