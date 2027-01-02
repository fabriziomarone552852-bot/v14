"""v15.10.0 Blocco 7C: colonne facoltative per correzioni Admin su saghe, opere ed edizioni Libri

Revision ID: p3d4e5f6a7b8
Revises: n2c3d4e5f6a7
Create Date: 2027-01-01 23:58:00.000000

Aggiunge esclusivamente 3 colonne JSON nullable (100% additive, zero privilegi elevati DB,
pienamente compatibili con rollback v15.9.20 e backup/ripristino .json.gz):
- `book_sagas.admin_overrides`: volumi nascosti, numeri corretti, volumi aggiunti dall'Admin.
- `book_works.admin_locked_fields`: elenco campi corretti/svuotati dall'Admin (protetti dall'auto-arricchimento).
- `book_editions.admin_locked_fields`: elenco campi corretti/svuotati dall'Admin (protetti dall'auto-arricchimento).

Downgrade sicuro: si blocca con errore esplicito se esistono correzioni Admin salvate
in una delle 3 colonne per evitare perdite silenziose di dati.
"""
from __future__ import annotations

from alembic import op
import sqlalchemy as sa


revision = "p3d4e5f6a7b8"
down_revision = "n2c3d4e5f6a7"
branch_labels = None
depends_on = None


def _has_column(bind, table_name: str, col_name: str) -> bool:
    insp = sa.inspect(bind)
    return any(c["name"] == col_name for c in insp.get_columns(table_name))


def upgrade() -> None:
    bind = op.get_bind()
    dialect = bind.dialect.name

    specs = (
        ("book_sagas", "admin_overrides"),
        ("book_works", "admin_locked_fields"),
        ("book_editions", "admin_locked_fields"),
    )
    if dialect == "postgresql":
        for table_name, col_name in specs:
            op.execute(sa.text(f"ALTER TABLE {table_name} ADD COLUMN IF NOT EXISTS {col_name} JSON"))
    else:
        for table_name, col_name in specs:
            if not _has_column(bind, table_name, col_name):
                op.add_column(table_name, sa.Column(col_name, sa.JSON(), nullable=True))


def downgrade() -> None:
    bind = op.get_bind()

    checks = (
        ("book_sagas", "admin_overrides"),
        ("book_works", "admin_locked_fields"),
        ("book_editions", "admin_locked_fields"),
    )
    for table_name, col_name in checks:
        if _has_column(bind, table_name, col_name):
            cnt = int(
                bind.execute(
                    sa.text(
                        f"SELECT COUNT(*) FROM {table_name} "
                        f"WHERE {col_name} IS NOT NULL AND CAST({col_name} AS TEXT) NOT IN ('null', '[]', '{{}}')"
                    )
                ).scalar()
                or 0
            )
            if cnt > 0:
                raise RuntimeError(
                    f"Downgrade p3d4e5f6a7b8 bloccato per sicurezza: esistono {cnt} righe con correzioni Admin "
                    f"in {table_name}.{col_name} che andrebbero perse."
                )

    dialect = bind.dialect.name
    if dialect == "postgresql":
        for table_name, col_name in checks:
            op.execute(sa.text(f"ALTER TABLE {table_name} DROP COLUMN IF EXISTS {col_name}"))
    else:
        for table_name, col_name in checks:
            if _has_column(bind, table_name, col_name):
                op.drop_column(table_name, col_name)
