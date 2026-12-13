"""add book tracker tables and extend media_list_items and tracker_review_tags

Revision ID: x3y4z5a6b7c8
Revises: w2x3y4z5a6b7
Create Date: 2026-12-12 15:25:00

"""
from typing import Sequence, Union
from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = "x3y4z5a6b7c8"
down_revision: Union[str, None] = "w2x3y4z5a6b7"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def _ensure_index(table_name: str, index_name: str, cols: list[str], unique: bool = False) -> None:
    existing = {idx["name"] for idx in sa.inspect(op.get_bind()).get_indexes(table_name)}
    if index_name not in existing:
        op.create_index(index_name, table_name, cols, unique=unique)


def upgrade() -> None:
    bind = op.get_bind()
    inspector = sa.inspect(bind)
    tables = set(inspector.get_table_names())

    # 1. book_catalog
    if "book_catalog" not in tables:
        op.create_table(
            "book_catalog",
            sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
            sa.Column("google_books_id", sa.String(length=64), nullable=True),
            sa.Column("open_library_key", sa.String(length=64), nullable=True),
            sa.Column("isbn_10", sa.String(length=20), nullable=True),
            sa.Column("isbn_13", sa.String(length=20), nullable=True),
            sa.Column("source", sa.String(length=30), nullable=False, server_default="google_books"),
            sa.Column("title", sa.String(length=300), nullable=False),
            sa.Column("subtitle", sa.String(length=300), nullable=True),
            sa.Column("original_title", sa.String(length=300), nullable=True),
            sa.Column("authors", sa.JSON(), nullable=True),
            sa.Column("authors_text", sa.String(length=500), nullable=True),
            sa.Column("overview", sa.Text(), nullable=True),
            sa.Column("publisher", sa.String(length=255), nullable=True),
            sa.Column("published_date", sa.String(length=20), nullable=True),
            sa.Column("italy_release_date", sa.Date(), nullable=True),
            sa.Column("published_year", sa.Integer(), nullable=True),
            sa.Column("page_count", sa.Integer(), nullable=True),
            sa.Column("language", sa.String(length=16), nullable=True),
            sa.Column("genres", sa.String(length=255), nullable=True),
            sa.Column("cover_url", sa.String(length=500), nullable=True),
            sa.Column("average_rating", sa.Float(), nullable=True),
            sa.Column("series_name", sa.String(length=255), nullable=True),
            sa.Column("series_position", sa.Float(), nullable=True),
            sa.Column("created_by_user_id", sa.Integer(), nullable=True),
            sa.Column("last_sync_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.text("NOW()")),
            sa.ForeignKeyConstraint(["created_by_user_id"], ["users.id"], ondelete="SET NULL"),
            sa.PrimaryKeyConstraint("id"),
        )
    _ensure_index("book_catalog", "ix_book_catalog_google_books_id", ["google_books_id"], unique=True)
    _ensure_index("book_catalog", "ix_book_catalog_open_library_key", ["open_library_key"])
    _ensure_index("book_catalog", "ix_book_catalog_isbn_10", ["isbn_10"])
    _ensure_index("book_catalog", "ix_book_catalog_isbn_13", ["isbn_13"])
    _ensure_index("book_catalog", "ix_book_catalog_title", ["title"])
    _ensure_index("book_catalog", "ix_book_catalog_italy_release_date", ["italy_release_date"])
    _ensure_index("book_catalog", "ix_book_catalog_published_year", ["published_year"])
    _ensure_index("book_catalog", "ix_book_catalog_series_name", ["series_name"])
    _ensure_index("book_catalog", "ix_book_catalog_created_by_user_id", ["created_by_user_id"])

    # 2. user_book_tracking
    if "user_book_tracking" not in tables:
        op.create_table(
            "user_book_tracking",
            sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
            sa.Column("user_id", sa.Integer(), nullable=False),
            sa.Column("book_id", sa.Integer(), nullable=False),
            sa.Column("status", sa.String(length=50), nullable=False, server_default="to_read"),
            sa.Column("current_page", sa.Integer(), nullable=False, server_default="0"),
            sa.Column("progress_percent", sa.Float(), nullable=False, server_default="0"),
            sa.Column("progress_unit", sa.String(length=16), nullable=False, server_default="pages"),
            sa.Column("total_pages_override", sa.Integer(), nullable=True),
            sa.Column("preferred_format", sa.String(length=30), nullable=True),
            sa.Column("is_rereading", sa.Boolean(), nullable=False, server_default=sa.text("false")),
            sa.Column("obtained_at", sa.DateTime(timezone=True), nullable=True),
            sa.Column("custom_poster_path", sa.String(length=255), nullable=True),
            sa.Column("custom_backdrop_path", sa.String(length=255), nullable=True),
            sa.Column("custom_series_name", sa.String(length=255), nullable=True),
            sa.Column("custom_series_position", sa.Float(), nullable=True),
            sa.Column("started_at", sa.DateTime(timezone=True), nullable=True),
            sa.Column("added_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.text("NOW()")),
            sa.Column("updated_at", sa.DateTime(timezone=True), nullable=True),
            sa.ForeignKeyConstraint(["user_id"], ["users.id"], ondelete="CASCADE"),
            sa.ForeignKeyConstraint(["book_id"], ["book_catalog.id"], ondelete="CASCADE"),
            sa.UniqueConstraint("user_id", "book_id", name="ux_user_book_tracking"),
            sa.PrimaryKeyConstraint("id"),
        )
    _ensure_index("user_book_tracking", "ix_user_book_tracking_user_id", ["user_id"])
    _ensure_index("user_book_tracking", "ix_user_book_tracking_book_id", ["book_id"])
    _ensure_index("user_book_tracking", "ix_user_book_tracking_status", ["status"])

    # 3. book_user_logs
    if "book_user_logs" not in tables:
        op.create_table(
            "book_user_logs",
            sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
            sa.Column("user_id", sa.Integer(), nullable=False),
            sa.Column("book_id", sa.Integer(), nullable=False),
            sa.Column("rating", sa.Float(), nullable=True),
            sa.Column("notes", sa.Text(), nullable=True),
            sa.Column("review_visibility", sa.String(length=50), nullable=False, server_default="friends_only"),
            sa.Column("reading_format", sa.String(length=30), nullable=True),
            sa.Column("started_at", sa.DateTime(timezone=True), nullable=True),
            sa.Column("finished_at", sa.DateTime(timezone=True), nullable=True),
            sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.text("NOW()")),
            sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.text("NOW()")),
            sa.ForeignKeyConstraint(["user_id"], ["users.id"], ondelete="CASCADE"),
            sa.ForeignKeyConstraint(["book_id"], ["book_catalog.id"], ondelete="CASCADE"),
            sa.PrimaryKeyConstraint("id"),
        )
    _ensure_index("book_user_logs", "ix_book_user_logs_user_id", ["user_id"])
    _ensure_index("book_user_logs", "ix_book_user_logs_book_id", ["book_id"])

    # 4. book_reading_sessions
    if "book_reading_sessions" not in tables:
        op.create_table(
            "book_reading_sessions",
            sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
            sa.Column("user_id", sa.Integer(), nullable=False),
            sa.Column("book_id", sa.Integer(), nullable=False),
            sa.Column("session_date", sa.DateTime(timezone=True), nullable=False, server_default=sa.text("NOW()")),
            sa.Column("from_page", sa.Integer(), nullable=True),
            sa.Column("to_page", sa.Integer(), nullable=True),
            sa.Column("pages_read", sa.Integer(), nullable=False, server_default="0"),
            sa.Column("from_percent", sa.Float(), nullable=True),
            sa.Column("to_percent", sa.Float(), nullable=True),
            sa.Column("percent_delta", sa.Float(), nullable=True),
            sa.Column("duration_minutes", sa.Integer(), nullable=True),
            sa.Column("note", sa.Text(), nullable=True),
            sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.text("NOW()")),
            sa.ForeignKeyConstraint(["user_id"], ["users.id"], ondelete="CASCADE"),
            sa.ForeignKeyConstraint(["book_id"], ["book_catalog.id"], ondelete="CASCADE"),
            sa.PrimaryKeyConstraint("id"),
        )
    _ensure_index("book_reading_sessions", "ix_book_reading_sessions_user_id", ["user_id"])
    _ensure_index("book_reading_sessions", "ix_book_reading_sessions_book_id", ["book_id"])
    _ensure_index("book_reading_sessions", "ix_book_reading_sessions_session_date", ["session_date"])
    _ensure_index("book_reading_sessions", "ix_book_reading_sessions_user_date", ["user_id", "session_date"])

    # 5. tracker_book_quotes
    if "tracker_book_quotes" not in tables:
        op.create_table(
            "tracker_book_quotes",
            sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
            sa.Column("user_id", sa.Integer(), nullable=False),
            sa.Column("book_id", sa.Integer(), nullable=False),
            sa.Column("quote_text", sa.Text(), nullable=False),
            sa.Column("page_number", sa.Integer(), nullable=True),
            sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.text("NOW()")),
            sa.Column("updated_at", sa.DateTime(timezone=True), nullable=True),
            sa.ForeignKeyConstraint(["user_id"], ["users.id"], ondelete="CASCADE"),
            sa.ForeignKeyConstraint(["book_id"], ["book_catalog.id"], ondelete="CASCADE"),
            sa.PrimaryKeyConstraint("id"),
        )
    _ensure_index("tracker_book_quotes", "ix_tracker_book_quotes_user_id", ["user_id"])
    _ensure_index("tracker_book_quotes", "ix_tracker_book_quotes_book_id", ["book_id"])

    # 6. Extend media_list_items with book_id
    mli_cols = {col["name"] for col in sa.inspect(bind).get_columns("media_list_items")}
    if "book_id" not in mli_cols:
        op.add_column("media_list_items", sa.Column("book_id", sa.Integer(), nullable=True))
        op.create_foreign_key(
            "fk_media_list_items_book_id",
            "media_list_items",
            "book_catalog",
            ["book_id"],
            ["id"],
            ondelete="CASCADE",
        )
    _ensure_index("media_list_items", "ix_media_list_items_book_id", ["book_id"])

    # 7. Extend tracker_review_tags with book_log_id and 3-way check constraint
    trt_cols = {col["name"] for col in sa.inspect(bind).get_columns("tracker_review_tags")}
    if "book_log_id" not in trt_cols:
        op.add_column("tracker_review_tags", sa.Column("book_log_id", sa.Integer(), nullable=True))
        op.create_foreign_key(
            "fk_tracker_review_tags_book_log_id",
            "tracker_review_tags",
            "book_user_logs",
            ["book_log_id"],
            ["id"],
            ondelete="CASCADE",
        )
    _ensure_index("tracker_review_tags", "ix_tracker_review_tags_book_log_id", ["book_log_id"])

    # Update check constraint & add unique constraint safely
    op.execute(
        "ALTER TABLE tracker_review_tags DROP CONSTRAINT IF EXISTS ck_tracker_review_tag_single_target;"
    )
    op.execute(
        """
        ALTER TABLE tracker_review_tags
        ADD CONSTRAINT ck_tracker_review_tag_single_target CHECK (
            (series_log_id IS NOT NULL AND movie_log_id IS NULL AND book_log_id IS NULL) OR
            (series_log_id IS NULL AND movie_log_id IS NOT NULL AND book_log_id IS NULL) OR
            (series_log_id IS NULL AND movie_log_id IS NULL AND book_log_id IS NOT NULL)
        );
        """
    )
    existing_uqs = {uq["name"] for uq in sa.inspect(bind).get_unique_constraints("tracker_review_tags")}
    if "uq_tracker_review_tag_book" not in existing_uqs:
        op.create_unique_constraint(
            "uq_tracker_review_tag_book",
            "tracker_review_tags",
            ["book_log_id", "category_id"],
        )


def downgrade() -> None:
    bind = op.get_bind()

    op.execute("ALTER TABLE tracker_review_tags DROP CONSTRAINT IF EXISTS uq_tracker_review_tag_book;")
    op.execute("ALTER TABLE tracker_review_tags DROP CONSTRAINT IF EXISTS ck_tracker_review_tag_single_target;")
    op.execute("DELETE FROM tracker_review_tags WHERE book_log_id IS NOT NULL;")
    op.execute(
        """
        ALTER TABLE tracker_review_tags
        ADD CONSTRAINT ck_tracker_review_tag_single_target CHECK (
            (series_log_id IS NOT NULL AND movie_log_id IS NULL) OR
            (series_log_id IS NULL AND movie_log_id IS NOT NULL)
        );
        """
    )
    op.drop_index("ix_tracker_review_tags_book_log_id", table_name="tracker_review_tags", if_exists=True)
    trt_cols = {col["name"] for col in sa.inspect(bind).get_columns("tracker_review_tags")}
    if "book_log_id" in trt_cols:
        op.execute("ALTER TABLE tracker_review_tags DROP CONSTRAINT IF EXISTS fk_tracker_review_tags_book_log_id;")
        op.drop_column("tracker_review_tags", "book_log_id")

    op.drop_index("ix_media_list_items_book_id", table_name="media_list_items", if_exists=True)
    mli_cols = {col["name"] for col in sa.inspect(bind).get_columns("media_list_items")}
    if "book_id" in mli_cols:
        op.execute("ALTER TABLE media_list_items DROP CONSTRAINT IF EXISTS fk_media_list_items_book_id;")
        op.drop_column("media_list_items", "book_id")

    for table_name in (
        "tracker_book_quotes",
        "book_reading_sessions",
        "book_user_logs",
        "user_book_tracking",
        "book_catalog",
    ):
        op.drop_table(table_name, if_exists=True)
