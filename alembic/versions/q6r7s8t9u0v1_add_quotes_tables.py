"""add user_quotes and daily_quote_selections tables

Revision ID: q6r7s8t9u0v1
Revises: p5q6r7s8t9u0
Create Date: 2026-11-28 12:40:00

"""
from typing import Sequence, Union
from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = "q6r7s8t9u0v1"
down_revision: Union[str, None] = "p5q6r7s8t9u0"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    bind = op.get_bind()
    inspector = sa.inspect(bind)
    tables = inspector.get_table_names()

    if "user_quotes" not in tables:
        op.create_table(
            "user_quotes",
            sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
            sa.Column(
                "user_id",
                sa.Integer(),
                sa.ForeignKey("users.id", ondelete="CASCADE"),
                nullable=False,
            ),
            sa.Column("text", sa.Text(), nullable=False),
            sa.Column("author", sa.Text(), nullable=True),
            sa.Column(
                "created_at",
                sa.DateTime(timezone=True),
                nullable=False,
                server_default=sa.text("NOW()"),
            ),
            sa.Column("updated_at", sa.DateTime(timezone=True), nullable=True),
            sa.PrimaryKeyConstraint("id"),
        )

    uq_indexes = {idx["name"] for idx in inspector.get_indexes("user_quotes")}
    if "ix_user_quotes_user_id" not in uq_indexes:
        op.create_index("ix_user_quotes_user_id", "user_quotes", ["user_id"])
    if "ix_user_quotes_user_created" not in uq_indexes:
        op.create_index(
            "ix_user_quotes_user_created", "user_quotes", ["user_id", "created_at"]
        )

    if "daily_quote_selections" not in tables:
        op.create_table(
            "daily_quote_selections",
            sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
            sa.Column("scope_key", sa.String(length=64), nullable=False),
            sa.Column("quote_date", sa.Date(), nullable=False),
            sa.Column("quote_source", sa.String(length=16), nullable=False),
            sa.Column("quote_ref_id", sa.String(length=64), nullable=False),
            sa.Column("quote_text", sa.Text(), nullable=False),
            sa.Column("quote_author", sa.Text(), nullable=False),
            sa.Column(
                "created_at",
                sa.DateTime(timezone=True),
                nullable=False,
                server_default=sa.text("NOW()"),
            ),
            sa.PrimaryKeyConstraint("id"),
            sa.UniqueConstraint(
                "scope_key",
                "quote_date",
                name="uq_daily_quote_selections_scope_date",
            ),
        )

    dqs_indexes = {
        idx["name"] for idx in inspector.get_indexes("daily_quote_selections")
    }
    if "ix_daily_quote_selections_scope_key" not in dqs_indexes:
        op.create_index(
            "ix_daily_quote_selections_scope_key",
            "daily_quote_selections",
            ["scope_key"],
        )
    if "ix_daily_quote_selections_quote_date" not in dqs_indexes:
        op.create_index(
            "ix_daily_quote_selections_quote_date",
            "daily_quote_selections",
            ["quote_date"],
        )
    if "ix_daily_quote_selections_scope_ref" not in dqs_indexes:
        op.create_index(
            "ix_daily_quote_selections_scope_ref",
            "daily_quote_selections",
            ["scope_key", "quote_source", "quote_ref_id"],
        )


def downgrade() -> None:
    op.drop_index(
        "ix_daily_quote_selections_scope_ref",
        table_name="daily_quote_selections",
        if_exists=True,
    )
    op.drop_index(
        "ix_daily_quote_selections_quote_date",
        table_name="daily_quote_selections",
        if_exists=True,
    )
    op.drop_index(
        "ix_daily_quote_selections_scope_key",
        table_name="daily_quote_selections",
        if_exists=True,
    )
    op.drop_table("daily_quote_selections", if_exists=True)

    op.drop_index(
        "ix_user_quotes_user_created", table_name="user_quotes", if_exists=True
    )
    op.drop_index(
        "ix_user_quotes_user_id", table_name="user_quotes", if_exists=True
    )
    op.drop_table("user_quotes", if_exists=True)
