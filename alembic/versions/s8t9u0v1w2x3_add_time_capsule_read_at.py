"""add read_at column to time_capsules

Revision ID: s8t9u0v1w2x3
Revises: r7s8t9u0v1w2
Create Date: 2026-11-28 17:18:00

"""
from typing import Sequence, Union
from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = "s8t9u0v1w2x3"
down_revision: Union[str, None] = "r7s8t9u0v1w2"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    bind = op.get_bind()
    inspector = sa.inspect(bind)
    if "time_capsules" not in inspector.get_table_names():
        return

    cols = {col["name"] for col in inspector.get_columns("time_capsules")}
    if "read_at" not in cols:
        op.add_column("time_capsules", sa.Column("read_at", sa.DateTime(timezone=True), nullable=True))


def downgrade() -> None:
    bind = op.get_bind()
    inspector = sa.inspect(bind)
    if "time_capsules" not in inspector.get_table_names():
        return

    cols = {col["name"] for col in inspector.get_columns("time_capsules")}
    if "read_at" in cols:
        op.drop_column("time_capsules", "read_at")
