"""v15.10.0 Blocco 7B-3: aggiunge `saga_auto_link_blocked` su `book_works`.

Migrazione puramente additiva, idempotente, compatibile con rollback Expand/Contract
ed eseguibile da ruoli applicativi ordinari (`vita_test` / `vita_app`, senza privilegi elevati).
"""
from __future__ import annotations

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = "l0a1b2c3d4e5"
down_revision: Union[str, Sequence[str], None] = "k9f0a1b2c3d4"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def _has_column(conn: sa.Connection, table_name: str, column_name: str) -> bool:
    inspector = sa.inspect(conn)
    if table_name not in inspector.get_table_names():
        return False
    return any(col["name"] == column_name for col in inspector.get_columns(table_name))


def upgrade() -> None:
    conn = op.get_bind()
    if not _has_column(conn, "book_works", "saga_auto_link_blocked"):
        op.add_column(
            "book_works",
            sa.Column(
                "saga_auto_link_blocked",
                sa.Boolean(),
                nullable=False,
                server_default=sa.text("false"),
            ),
        )


def downgrade() -> None:
    conn = op.get_bind()
    if _has_column(conn, "book_works", "saga_auto_link_blocked"):
        op.drop_column("book_works", "saga_auto_link_blocked")
