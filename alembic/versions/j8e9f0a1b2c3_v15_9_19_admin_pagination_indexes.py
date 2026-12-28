"""v15.9.19 Blocco 4 (PERF-007): indici compositi keyset per Admin Eventi e Segnalazioni.

Migrazione puramente additiva, idempotente, compatibile con rollback (Expand/Contract)
ed eseguibile da ruoli applicativi ordinari (`vita_test` / `vita_app`):
- `ix_events_data_inizio_id` su `events (data_inizio DESC, id DESC)` per paginazione
  keyset O(1) di `GET /admin/events/page`.
- `ix_feedback_reports_created_id` su `feedback_reports (created_at DESC, id DESC)`
  per paginazione keyset O(1) di `GET /feedback/reports/page`.
"""
from __future__ import annotations

from typing import Sequence, Union

from alembic import op


revision: str = "j8e9f0a1b2c3"
down_revision: Union[str, Sequence[str], None] = "i7d8e9f0a1b2"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.execute(
        """
        CREATE INDEX IF NOT EXISTS ix_events_data_inizio_id
        ON events (data_inizio DESC, id DESC)
        """
    )
    op.execute(
        """
        CREATE INDEX IF NOT EXISTS ix_feedback_reports_created_id
        ON feedback_reports (created_at DESC, id DESC)
        """
    )


def downgrade() -> None:
    op.execute("DROP INDEX IF EXISTS ix_feedback_reports_created_id")
    op.execute("DROP INDEX IF EXISTS ix_events_data_inizio_id")
