"""add time_capsules table

Revision ID: n4o5p6q7r8s9
Revises: m9a0b1c2d3e4
Create Date: 2026-11-27 22:40:00

"""
from typing import Sequence, Union
from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = "n4o5p6q7r8s9"
down_revision: Union[str, None] = "m9a0b1c2d3e4"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    bind = op.get_bind()
    inspector = sa.inspect(bind)
    tables = inspector.get_table_names()

    if "time_capsules" not in tables:
        op.create_table(
            "time_capsules",
            sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
            sa.Column(
                "user_id",
                sa.Integer(),
                sa.ForeignKey("users.id", ondelete="CASCADE"),
                nullable=False,
            ),
            sa.Column("title", sa.String(length=200), nullable=True),
            sa.Column("content", sa.Text(), nullable=False),
            sa.Column(
                "created_at",
                sa.DateTime(timezone=True),
                nullable=False,
                server_default=sa.text("NOW()"),
            ),
            sa.Column("unlock_at", sa.DateTime(timezone=True), nullable=False),
            sa.Column("unlock_notified_at", sa.DateTime(timezone=True), nullable=True),
            sa.PrimaryKeyConstraint("id"),
        )

    existing_indexes = {idx["name"] for idx in inspector.get_indexes("time_capsules")}
    if "ix_time_capsules_user_id" not in existing_indexes:
        op.create_index("ix_time_capsules_user_id", "time_capsules", ["user_id"])
    if "ix_time_capsules_user_unlock" not in existing_indexes:
        op.create_index("ix_time_capsules_user_unlock", "time_capsules", ["user_id", "unlock_at"])
    if "ix_time_capsules_user_notify" not in existing_indexes:
        op.create_index(
            "ix_time_capsules_user_notify",
            "time_capsules",
            ["user_id", "unlock_notified_at", "unlock_at"],
        )


def downgrade() -> None:
    op.drop_index("ix_time_capsules_user_notify", table_name="time_capsules", if_exists=True)
    op.drop_index("ix_time_capsules_user_unlock", table_name="time_capsules", if_exists=True)
    op.drop_index("ix_time_capsules_user_id", table_name="time_capsules", if_exists=True)
    op.drop_table("time_capsules", if_exists=True)
