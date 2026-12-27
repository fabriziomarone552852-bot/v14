"""v15.9.18 Commit C: dismissed_by_recipient_at e parent_interaction_id su interactions.

Migrazione puramente additiva, idempotente e compatibile con rollback (Expand/Contract)
ed eseguibile da ruoli ordinari dell'applicazione (`vita_test` / `vita_app`):
- `dismissed_by_recipient_at`: permette al destinatario di rimuovere dalla campanella
  una notifica di commento recensione senza eliminare il commento da sotto la recensione.
- `parent_interaction_id`: collega le notifiche `*_MENTION` al commento recensione padre
  (`ON DELETE CASCADE`), così l'eliminazione del commento elimina automaticamente anche
  le relative notifiche di menzione.
"""
from __future__ import annotations

from typing import Sequence, Union

from alembic import op


revision: str = "h6c7d8e9f0a1"
down_revision: Union[str, Sequence[str], None] = "g5b6c7d8e9f0"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.execute(
        """
        ALTER TABLE interactions
        ADD COLUMN IF NOT EXISTS dismissed_by_recipient_at TIMESTAMPTZ NULL
        """
    )
    op.execute(
        """
        ALTER TABLE interactions
        ADD COLUMN IF NOT EXISTS parent_interaction_id INTEGER NULL
            REFERENCES interactions(id) ON DELETE CASCADE
        """
    )
    op.execute(
        """
        CREATE INDEX IF NOT EXISTS ix_interactions_recipient_active_id
        ON interactions (recipient_id, created_at DESC, id DESC)
        WHERE dismissed_by_recipient_at IS NULL
        """
    )
    op.execute(
        """
        CREATE INDEX IF NOT EXISTS ix_interactions_parent_interaction_id
        ON interactions (parent_interaction_id)
        WHERE parent_interaction_id IS NOT NULL
        """
    )


def downgrade() -> None:
    op.execute("DROP INDEX IF EXISTS ix_interactions_parent_interaction_id")
    op.execute("DROP INDEX IF EXISTS ix_interactions_recipient_active_id")
    op.execute("ALTER TABLE interactions DROP COLUMN IF EXISTS parent_interaction_id")
    op.execute("ALTER TABLE interactions DROP COLUMN IF EXISTS dismissed_by_recipient_at")
