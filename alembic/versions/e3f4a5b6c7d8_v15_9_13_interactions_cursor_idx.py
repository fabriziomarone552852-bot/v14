"""Add v15.9.13 keyset cursor index on interactions(recipient_id, created_at DESC, id DESC).

Purely additive and backward-compatible migration (Expand/Contract safe for v15.9.12.1 rollback).
Uses `CREATE INDEX IF NOT EXISTS` and `if_exists=True` on downgrade.

Revision ID: e3f4a5b6c7d8
Revises: d2e3f4a5b6c7
Create Date: 2026-12-23 12:28:00.000000
"""
from typing import Sequence, Union

from alembic import op

# revision identifiers, used by Alembic.
revision: str = "e3f4a5b6c7d8"
down_revision: Union[str, None] = "d2e3f4a5b6c7"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.execute(
        "CREATE INDEX IF NOT EXISTS ix_interactions_recipient_created_id "
        "ON interactions (recipient_id, created_at DESC, id DESC)"
    )


def downgrade() -> None:
    op.drop_index(
        "ix_interactions_recipient_created_id",
        table_name="interactions",
        if_exists=True,
    )
