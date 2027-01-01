"""v15.10.0 Blocco 7B-4: multi-edizione posseduta su user_media_ownerships (Libri)

Revision ID: n2c3d4e5f6a7
Revises: m1b2c3d4e5f6
Create Date: 2027-01-01 15:30:00.000000

Cambia esclusivamente il vincolo di unicità del possesso per i Libri:
- Prima: 1 riga per `(user_id, book_work_id, owned_format)`.
- Dopo: 1 riga per `(user_id, book_work_id, owned_format, book_edition_id)` quando `book_edition_id IS NOT NULL`,
  e 1 riga per `(user_id, book_work_id, owned_format)` quando `book_edition_id IS NULL`.
- Film e altre tabelle non vengono toccati.
- Downgrade sicuro: si blocca con errore esplicito se esistono più edizioni possedute nello stesso formato
  che andrebbero perse ricreando il vecchio vincolo.
- Zero privilegi elevati, compatibile con rollback `v15.9.20`.
"""
from __future__ import annotations

from alembic import op
import sqlalchemy as sa


revision = "n2c3d4e5f6a7"
down_revision = "m1b2c3d4e5f6"
branch_labels = None
depends_on = None


def upgrade() -> None:
    bind = op.get_bind()
    dialect = bind.dialect.name

    # 1. Crea i nuovi indici parziali in modo idempotente
    if dialect == "postgresql":
        op.execute(
            sa.text(
                "CREATE UNIQUE INDEX IF NOT EXISTS uq_user_book_ownership_edition "
                "ON user_media_ownerships (user_id, book_work_id, owned_format, book_edition_id) "
                "WHERE media_type = 'book' AND book_work_id IS NOT NULL AND book_edition_id IS NOT NULL"
            )
        )
        op.execute(
            sa.text(
                "CREATE UNIQUE INDEX IF NOT EXISTS uq_user_book_ownership_no_edition "
                "ON user_media_ownerships (user_id, book_work_id, owned_format) "
                "WHERE media_type = 'book' AND book_work_id IS NOT NULL AND book_edition_id IS NULL"
            )
        )
        op.execute(sa.text("DROP INDEX IF EXISTS uq_user_book_ownership_format"))
    else:
        op.execute(
            sa.text(
                "CREATE UNIQUE INDEX IF NOT EXISTS uq_user_book_ownership_edition "
                "ON user_media_ownerships (user_id, book_work_id, owned_format, book_edition_id) "
                "WHERE media_type = 'book' AND book_work_id IS NOT NULL AND book_edition_id IS NOT NULL"
            )
        )
        op.execute(
            sa.text(
                "CREATE UNIQUE INDEX IF NOT EXISTS uq_user_book_ownership_no_edition "
                "ON user_media_ownerships (user_id, book_work_id, owned_format) "
                "WHERE media_type = 'book' AND book_work_id IS NOT NULL AND book_edition_id IS NULL"
            )
        )
        op.execute(sa.text("DROP INDEX IF EXISTS uq_user_book_ownership_format"))


def downgrade() -> None:
    bind = op.get_bind()

    # Guardia anti-perdita dati: se esistono più righe con stesso (user, work, format), fermati!
    dup_count = bind.execute(
        sa.text(
            "SELECT COUNT(*) FROM ("
            "  SELECT user_id, book_work_id, owned_format "
            "  FROM user_media_ownerships "
            "  WHERE media_type = 'book' AND book_work_id IS NOT NULL "
            "  GROUP BY user_id, book_work_id, owned_format "
            "  HAVING COUNT(*) > 1"
            ") AS dups"
        )
    ).scalar()
    if int(dup_count or 0) > 0:
        raise RuntimeError(
            f"Downgrade n2c3d4e5f6a7 bloccato per sicurezza: esistono {dup_count} gruppi "
            "(utente, opera, formato) con più edizioni possedute che andrebbero persi."
        )

    op.execute(
        sa.text(
            "CREATE UNIQUE INDEX IF NOT EXISTS uq_user_book_ownership_format "
            "ON user_media_ownerships (user_id, book_work_id, owned_format) "
            "WHERE media_type = 'book' AND book_work_id IS NOT NULL"
        )
    )
    op.execute(sa.text("DROP INDEX IF EXISTS uq_user_book_ownership_edition"))
    op.execute(sa.text("DROP INDEX IF EXISTS uq_user_book_ownership_no_edition"))
