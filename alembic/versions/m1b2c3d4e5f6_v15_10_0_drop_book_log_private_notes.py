"""v15.10.0 Blocco 7B-3-BIS: rimuove `book_user_logs.private_notes`.

La colonna `private_notes` non è mai stata pubblicata (v15.9.20 non la conosce).
Prima della rimozione verifica che non esistano righe con testo non vuoto:
se ne trova in qualunque ambiente, si ferma con errore esplicito senza toccare i dati.
Il downgrade ricrea la colonna vuota (`TEXT NULLABLE`).
"""
from __future__ import annotations

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = "m1b2c3d4e5f6"
down_revision: Union[str, Sequence[str], None] = "l0a1b2c3d4e5"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def _has_column(conn: sa.Connection, table_name: str, column_name: str) -> bool:
    inspector = sa.inspect(conn)
    if table_name not in inspector.get_table_names():
        return False
    return any(col["name"] == column_name for col in inspector.get_columns(table_name))


def upgrade() -> None:
    conn = op.get_bind()
    if not _has_column(conn, "book_user_logs", "private_notes"):
        return
    non_empty_count = int(
        conn.execute(
            sa.text(
                "SELECT COUNT(*) FROM book_user_logs "
                "WHERE private_notes IS NOT NULL AND TRIM(private_notes) <> ''"
            )
        ).scalar()
        or 0
    )
    if non_empty_count > 0:
        raise RuntimeError(
            f"Migrazione m1b2c3d4e5f6 bloccata: trovate {non_empty_count} righe in "
            "book_user_logs.private_notes con testo non vuoto. Esportare o svuotare prima di procedere."
        )
    op.drop_column("book_user_logs", "private_notes")


def downgrade() -> None:
    conn = op.get_bind()
    if not _has_column(conn, "book_user_logs", "private_notes"):
        op.add_column(
            "book_user_logs",
            sa.Column("private_notes", sa.Text(), nullable=True),
        )
