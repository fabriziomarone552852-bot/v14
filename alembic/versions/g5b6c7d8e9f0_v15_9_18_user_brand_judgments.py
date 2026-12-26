"""Add shopping_user_brand_judgments table for per-user personal brand judgments (v15.9.18, PRIV-001).

Purely additive and rollback-compatible migration (Expand/Contract safe for v15.9.17.1 rollback):
- Creates `shopping_user_brand_judgments` with `UNIQUE (user_id, product_id, brand_id)` and
  composite index `(user_id, product_id)` for O(1) catalog/detail lookups.
- Keeps legacy `shopping_product_brands.notes` column untouched for rollback safety.
- Uses `IF NOT EXISTS` and standard DDL executable by ordinary app roles (`vita_test` / `vita_app`).

Revision ID: g5b6c7d8e9f0
Revises: f4a5b6c7d8e9
Create Date: 2026-12-26 23:55:00.000000
"""
from typing import Sequence, Union

from alembic import op

revision: str = "g5b6c7d8e9f0"
down_revision: Union[str, None] = "f4a5b6c7d8e9"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.execute(
        """
        CREATE TABLE IF NOT EXISTS shopping_user_brand_judgments (
            id SERIAL PRIMARY KEY,
            user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
            product_id INTEGER NOT NULL REFERENCES shopping_products(id) ON DELETE CASCADE,
            brand_id INTEGER NOT NULL REFERENCES shopping_suppliers(id) ON DELETE CASCADE,
            sentiment VARCHAR(20) NOT NULL DEFAULT 'neutral',
            notes TEXT,
            created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
            updated_at TIMESTAMPTZ DEFAULT NOW(),
            CONSTRAINT uq_shopping_user_brand_judgment UNIQUE (user_id, product_id, brand_id),
            CONSTRAINT ck_shopping_user_brand_judgments_sentiment CHECK (
                sentiment IN ('positive', 'negative', 'neutral')
            )
        )
        """
    )
    op.execute(
        "CREATE INDEX IF NOT EXISTS ix_shopping_user_brand_judgments_user_id "
        "ON shopping_user_brand_judgments (user_id)"
    )
    op.execute(
        "CREATE INDEX IF NOT EXISTS ix_shopping_user_brand_judgments_product_id "
        "ON shopping_user_brand_judgments (product_id)"
    )
    op.execute(
        "CREATE INDEX IF NOT EXISTS ix_shopping_user_brand_judgments_brand_id "
        "ON shopping_user_brand_judgments (brand_id)"
    )
    op.execute(
        "CREATE INDEX IF NOT EXISTS ix_shopping_user_brand_judgments_user_product "
        "ON shopping_user_brand_judgments (user_id, product_id)"
    )
    # Belt-and-suspenders per vita_readonly (oltre ad ALTER DEFAULT PRIVILEGES gia' attivo in prod):
    # il proprietario della tabella puo' concedere SELECT con il normale ruolo applicativo.
    op.execute(
        """
        DO $$
        BEGIN
            IF EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'vita_readonly') THEN
                IF has_database_privilege('vita_readonly', current_database(), 'CONNECT') THEN
                    GRANT SELECT ON TABLE public.shopping_user_brand_judgments TO vita_readonly;
                    GRANT USAGE, SELECT ON SEQUENCE public.shopping_user_brand_judgments_id_seq TO vita_readonly;
                END IF;
            END IF;
        END $$;
        """
    )


def downgrade() -> None:
    op.execute("DROP TABLE IF EXISTS shopping_user_brand_judgments")
