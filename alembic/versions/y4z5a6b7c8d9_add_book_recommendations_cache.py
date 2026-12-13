"""add cached recommendations columns to book_catalog

Revision ID: y4z5a6b7c8d9
Revises: x3y4z5a6b7c8
Create Date: 2026-12-12 21:50:00

"""
from typing import Sequence, Union
from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = "y4z5a6b7c8d9"
down_revision: Union[str, None] = "x3y4z5a6b7c8"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    bind = op.get_bind()
    inspector = sa.inspect(bind)
    tables = set(inspector.get_table_names())
    if "book_catalog" not in tables:
        return

    existing_cols = {col["name"] for col in inspector.get_columns("book_catalog")}
    if "big_book_id" not in existing_cols:
        op.add_column("book_catalog", sa.Column("big_book_id", sa.Integer(), nullable=True))
    if "cached_recommendations" not in existing_cols:
        op.add_column("book_catalog", sa.Column("cached_recommendations", sa.JSON(), nullable=True))
    if "recommendations_provider" not in existing_cols:
        op.add_column("book_catalog", sa.Column("recommendations_provider", sa.String(length=32), nullable=True))
    if "recommendations_updated_at" not in existing_cols:
        op.add_column(
            "book_catalog",
            sa.Column("recommendations_updated_at", sa.DateTime(timezone=True), nullable=True),
        )

    existing_indexes = {idx["name"] for idx in inspector.get_indexes("book_catalog")}
    if "ix_book_catalog_big_book_id" not in existing_indexes:
        op.create_index("ix_book_catalog_big_book_id", "book_catalog", ["big_book_id"], unique=False)


def downgrade() -> None:
    bind = op.get_bind()
    inspector = sa.inspect(bind)
    tables = set(inspector.get_table_names())
    if "book_catalog" not in tables:
        return

    op.drop_index("ix_book_catalog_big_book_id", table_name="book_catalog", if_exists=True)
    existing_cols = {col["name"] for col in inspector.get_columns("book_catalog")}
    for col_name in (
        "recommendations_updated_at",
        "recommendations_provider",
        "cached_recommendations",
        "big_book_id",
    ):
        if col_name in existing_cols:
            op.drop_column("book_catalog", col_name)
