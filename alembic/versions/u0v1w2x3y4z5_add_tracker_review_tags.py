"""add tracker_review_tags table for series and movie review tags

Revision ID: u0v1w2x3y4z5
Revises: t9u0v1w2x3y4
Create Date: 2026-12-06 16:28:00

"""
from typing import Sequence, Union
from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = "u0v1w2x3y4z5"
down_revision: Union[str, None] = "t9u0v1w2x3y4"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    bind = op.get_bind()
    inspector = sa.inspect(bind)
    tables = set(inspector.get_table_names())

    if "tracker_review_tags" not in tables:
        op.create_table(
            "tracker_review_tags",
            sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
            sa.Column("user_id", sa.Integer(), nullable=False),
            sa.Column("category_id", sa.Integer(), nullable=False),
            sa.Column("series_log_id", sa.Integer(), nullable=True),
            sa.Column("movie_log_id", sa.Integer(), nullable=True),
            sa.Column(
                "created_at",
                sa.DateTime(timezone=True),
                nullable=False,
                server_default=sa.text("NOW()"),
            ),
            sa.ForeignKeyConstraint(["user_id"], ["users.id"], ondelete="CASCADE"),
            sa.ForeignKeyConstraint(["category_id"], ["user_categories.id"], ondelete="CASCADE"),
            sa.ForeignKeyConstraint(["series_log_id"], ["tv_user_series_logs.id"], ondelete="CASCADE"),
            sa.ForeignKeyConstraint(["movie_log_id"], ["movie_user_logs.id"], ondelete="CASCADE"),
            sa.CheckConstraint(
                "(series_log_id IS NOT NULL AND movie_log_id IS NULL) OR "
                "(series_log_id IS NULL AND movie_log_id IS NOT NULL)",
                name="ck_tracker_review_tag_single_target",
            ),
            sa.UniqueConstraint(
                "series_log_id",
                "category_id",
                name="uq_tracker_review_tag_series",
            ),
            sa.UniqueConstraint(
                "movie_log_id",
                "category_id",
                name="uq_tracker_review_tag_movie",
            ),
            sa.PrimaryKeyConstraint("id"),
        )

    existing_indexes = {
        idx["name"]
        for idx in sa.inspect(op.get_bind()).get_indexes("tracker_review_tags")
    }
    index_specs = [
        ("ix_tracker_review_tags_user_id", ["user_id"]),
        ("ix_tracker_review_tags_category_id", ["category_id"]),
        ("ix_tracker_review_tags_series_log_id", ["series_log_id"]),
        ("ix_tracker_review_tags_movie_log_id", ["movie_log_id"]),
    ]
    for index_name, cols in index_specs:
        if index_name not in existing_indexes:
            op.create_index(index_name, "tracker_review_tags", cols)


def downgrade() -> None:
    for index_name in (
        "ix_tracker_review_tags_movie_log_id",
        "ix_tracker_review_tags_series_log_id",
        "ix_tracker_review_tags_category_id",
        "ix_tracker_review_tags_user_id",
    ):
        op.drop_index(index_name, table_name="tracker_review_tags", if_exists=True)

    op.drop_table("tracker_review_tags", if_exists=True)
