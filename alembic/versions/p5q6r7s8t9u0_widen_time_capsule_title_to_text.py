"""widen time_capsules.title to TEXT for encrypted payloads

Revision ID: p5q6r7s8t9u0
Revises: n4o5p6q7r8s9
Create Date: 2026-11-27 23:43:00

"""
from typing import Sequence, Union
from alembic import op
import sqlalchemy as sa


revision: str = "p5q6r7s8t9u0"
down_revision: Union[str, None] = "n4o5p6q7r8s9"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    bind = op.get_bind()
    inspector = sa.inspect(bind)
    if "time_capsules" not in inspector.get_table_names():
        return

    cols = {col["name"]: col for col in inspector.get_columns("time_capsules")}
    title_col = cols.get("title")
    if title_col is not None and not isinstance(title_col["type"], sa.Text):
        op.alter_column(
            "time_capsules",
            "title",
            existing_type=sa.String(length=200),
            type_=sa.Text(),
            existing_nullable=True,
        )


def downgrade() -> None:
    bind = op.get_bind()
    inspector = sa.inspect(bind)
    if "time_capsules" not in inspector.get_table_names():
        return

    op.alter_column(
        "time_capsules",
        "title",
        existing_type=sa.Text(),
        type_=sa.String(length=200),
        existing_nullable=True,
    )
