"""add reminders columns to tasks and events and reminder_dispatches table

Revision ID: r7s8t9u0v1w2
Revises: q6r7s8t9u0v1
Create Date: 2026-11-28 15:58:00

"""
from typing import Sequence, Union
from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = "r7s8t9u0v1w2"
down_revision: Union[str, None] = "q6r7s8t9u0v1"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    bind = op.get_bind()
    inspector = sa.inspect(bind)
    tables = inspector.get_table_names()

    task_cols = {col["name"] for col in inspector.get_columns("tasks")} if "tasks" in tables else set()
    if "tasks" in tables and "reminders" not in task_cols:
        op.add_column("tasks", sa.Column("reminders", sa.JSON(), nullable=True))

    event_cols = {col["name"] for col in inspector.get_columns("events")} if "events" in tables else set()
    if "events" in tables and "reminders" not in event_cols:
        op.add_column("events", sa.Column("reminders", sa.JSON(), nullable=True))

    if "reminder_dispatches" not in tables:
        op.create_table(
            "reminder_dispatches",
            sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
            sa.Column("entity_type", sa.String(length=20), nullable=False),
            sa.Column("entity_id", sa.Integer(), nullable=False),
            sa.Column("occurrence_key", sa.String(length=120), nullable=False),
            sa.Column("target_at", sa.DateTime(timezone=True), nullable=False),
            sa.Column("sent_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.text("NOW()")),
            sa.PrimaryKeyConstraint("id"),
            sa.UniqueConstraint("entity_type", "entity_id", "occurrence_key", name="uq_reminder_dispatch_key"),
        )
        op.create_index("ix_reminder_dispatches_entity_type", "reminder_dispatches", ["entity_type"])
        op.create_index("ix_reminder_dispatches_entity_id", "reminder_dispatches", ["entity_id"])


def downgrade() -> None:
    op.drop_index("ix_reminder_dispatches_entity_id", table_name="reminder_dispatches", if_exists=True)
    op.drop_index("ix_reminder_dispatches_entity_type", table_name="reminder_dispatches", if_exists=True)
    op.drop_table("reminder_dispatches", if_exists=True)

    bind = op.get_bind()
    inspector = sa.inspect(bind)
    tables = inspector.get_table_names()
    if "events" in tables:
        event_cols = {col["name"] for col in inspector.get_columns("events")}
        if "reminders" in event_cols:
            op.drop_column("events", "reminders")
    if "tasks" in tables:
        task_cols = {col["name"] for col in inspector.get_columns("tasks")}
        if "reminders" in task_cols:
            op.drop_column("tasks", "reminders")
