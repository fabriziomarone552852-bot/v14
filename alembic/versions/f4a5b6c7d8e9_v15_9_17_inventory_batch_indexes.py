"""Add v15.9.17 partial indexes on inventory_batch for cursor pagination & product/supplier stats.

Purely additive and backward-compatible migration (Expand/Contract safe for v15.9.15/v15.9.16 rollback).
Uses `CREATE INDEX IF NOT EXISTS` and `if_exists=True` on downgrade, executable by ordinary app roles (`vita_test` / `vita_app`).

Revision ID: f4a5b6c7d8e9
Revises: e3f4a5b6c7d8
Create Date: 2026-12-26 11:55:00.000000
"""
from typing import Sequence, Union

from alembic import op

revision: str = "f4a5b6c7d8e9"
down_revision: Union[str, None] = "e3f4a5b6c7d8"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.execute(
        "CREATE INDEX IF NOT EXISTS ix_inventory_batch_active_date_id "
        "ON inventory_batch (purchase_date DESC, id DESC) "
        "WHERE deleted_at IS NULL"
    )
    op.execute(
        "CREATE INDEX IF NOT EXISTS ix_inventory_batch_active_product_date "
        "ON inventory_batch (product_id, purchase_date DESC, id DESC) "
        "WHERE deleted_at IS NULL"
    )
    op.execute(
        "CREATE INDEX IF NOT EXISTS ix_inventory_batch_active_supplier_date "
        "ON inventory_batch (supplier_id, purchase_date DESC, id DESC) "
        "WHERE deleted_at IS NULL"
    )


def downgrade() -> None:
    op.drop_index(
        "ix_inventory_batch_active_supplier_date",
        table_name="inventory_batch",
        if_exists=True,
    )
    op.drop_index(
        "ix_inventory_batch_active_product_date",
        table_name="inventory_batch",
        if_exists=True,
    )
    op.drop_index(
        "ix_inventory_batch_active_date_id",
        table_name="inventory_batch",
        if_exists=True,
    )
