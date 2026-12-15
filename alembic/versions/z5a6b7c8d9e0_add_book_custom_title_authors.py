"""add custom_title and custom_authors to user_book_tracking

Revision ID: z5a6b7c8d9e0
Revises: y4z5a6b7c8d9
Create Date: 2026-12-13 12:38:00

"""
from typing import Sequence, Union
from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = "z5a6b7c8d9e0"
down_revision: Union[str, None] = "y4z5a6b7c8d9"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    bind = op.get_bind()
    inspector = sa.inspect(bind)
    tables = set(inspector.get_table_names())
    if "user_book_tracking" not in tables:
        return

    existing_cols = {col["name"] for col in inspector.get_columns("user_book_tracking")}
    if "custom_title" not in existing_cols:
        op.add_column("user_book_tracking", sa.Column("custom_title", sa.String(length=300), nullable=True))
    if "custom_authors" not in existing_cols:
        op.add_column("user_book_tracking", sa.Column("custom_authors", sa.JSON(), nullable=True))


def downgrade() -> None:
    bind = op.get_bind()
    inspector = sa.inspect(bind)
    tables = set(inspector.get_table_names())
    if "user_book_tracking" not in tables:
        return

    existing_cols = {col["name"] for col in inspector.get_columns("user_book_tracking")}
    for col_name in ("custom_authors", "custom_title"):
        if col_name in existing_cols:
            op.drop_column("user_book_tracking", col_name)
