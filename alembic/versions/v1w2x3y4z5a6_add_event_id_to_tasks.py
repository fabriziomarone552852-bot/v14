"""add event_id column to tasks for event-linked task trees

Revision ID: v1w2x3y4z5a6
Revises: u0v1w2x3y4z5
Create Date: 2026-12-06 23:40:00

"""
from typing import Sequence, Union
from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = "v1w2x3y4z5a6"
down_revision: Union[str, None] = "u0v1w2x3y4z5"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    bind = op.get_bind()
    inspector = sa.inspect(bind)

    columns = {col["name"] for col in inspector.get_columns("tasks")}
    if "event_id" not in columns:
        op.add_column("tasks", sa.Column("event_id", sa.Integer(), nullable=True))

    existing_fks = {fk.get("name") for fk in inspector.get_foreign_keys("tasks")}
    if "fk_tasks_event_id_events" not in existing_fks:
        has_event_fk = any(
            fk.get("referred_table") == "events" and fk.get("constrained_columns") == ["event_id"]
            for fk in inspector.get_foreign_keys("tasks")
        )
        if not has_event_fk:
            op.create_foreign_key(
                "fk_tasks_event_id_events",
                "tasks",
                "events",
                ["event_id"],
                ["id"],
                ondelete="CASCADE",
            )

    existing_indexes = {idx["name"] for idx in inspector.get_indexes("tasks")}
    if "ix_tasks_event_id" not in existing_indexes:
        op.create_index("ix_tasks_event_id", "tasks", ["event_id"])

    if "uq_tasks_event_id" not in existing_indexes:
        op.execute(
            sa.text(
                "CREATE UNIQUE INDEX IF NOT EXISTS uq_tasks_event_id "
                "ON tasks (event_id) WHERE event_id IS NOT NULL"
            )
        )


def downgrade() -> None:
    op.drop_index("uq_tasks_event_id", table_name="tasks", if_exists=True)
    op.drop_index("ix_tasks_event_id", table_name="tasks", if_exists=True)

    bind = op.get_bind()
    inspector = sa.inspect(bind)
    for fk in inspector.get_foreign_keys("tasks"):
        if fk.get("referred_table") == "events" and fk.get("constrained_columns") == ["event_id"]:
            if fk.get("name"):
                op.drop_constraint(fk["name"], "tasks", type_="foreignkey")

    columns = {col["name"] for col in inspector.get_columns("tasks")}
    if "event_id" in columns:
        op.drop_column("tasks", "event_id")
