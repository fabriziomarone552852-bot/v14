"""v15.10.0 Blocco 1: schema Libri Opera + Edizioni, tentativi abbandonati, saghe e possesso.

Migrazione puramente additiva, idempotente, compatibile con rollback Expand/Contract
ed eseguibile da ruoli applicativi ordinari (`vita_test` / `vita_app`):
- Guardia pre-upgrade: verifica che tutte le 7 tabelle/query Libri siano vuote (0 righe)
  e si ferma PRIMA di eseguire qualsiasi DDL se trova righe esistenti.
- Crea `book_works`, `book_editions`, `book_abandoned_attempts`, `book_sagas`,
  `book_work_sagas`, `user_media_ownerships`, `book_work_merge_proposals`,
  `book_work_merge_ledger` con indici UNIQUE parziali anti-doppioni.
- Aggiunge colonne additive (e rende `book_id` nullable) su `user_book_tracking`,
  `book_user_logs`, `book_reading_sessions`, `tracker_book_quotes` e `media_list_items`.
- Guardia pre-downgrade: rifiuta il downgrade distruttivo se esistono dati nuovi
  (`book_works`, altre nuove tabelle, o righe con `book_id IS NULL` / `work_id IS NOT NULL`).
"""
from __future__ import annotations

from typing import Dict, List, Sequence, Tuple, Union

from alembic import op
import sqlalchemy as sa


revision: str = "k9f0a1b2c3d4"
down_revision: Union[str, Sequence[str], None] = "j8e9f0a1b2c3"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

NEW_TABLES_DROP_ORDER: Tuple[str, ...] = (
    "book_work_merge_ledger",
    "book_work_merge_proposals",
    "user_media_ownerships",
    "book_work_sagas",
    "book_sagas",
    "book_abandoned_attempts",
    "book_editions",
    "book_works",
)


def _assert_legacy_book_tables_empty(conn: sa.Connection, existing_tables: set[str]) -> None:
    """Interrompe upgrade() PRIMA di qualsiasi DDL se esistono righe Libri."""
    checks: List[Tuple[str, str, str]] = [
        ("book_catalog", "book_catalog", "SELECT COUNT(*) FROM book_catalog"),
        ("user_book_tracking", "user_book_tracking", "SELECT COUNT(*) FROM user_book_tracking"),
        ("book_user_logs", "book_user_logs", "SELECT COUNT(*) FROM book_user_logs"),
        ("book_reading_sessions", "book_reading_sessions", "SELECT COUNT(*) FROM book_reading_sessions"),
        ("tracker_book_quotes", "tracker_book_quotes", "SELECT COUNT(*) FROM tracker_book_quotes"),
        (
            "media_list_items (book)",
            "media_list_items",
            "SELECT COUNT(*) FROM media_list_items WHERE media_type = 'book' OR book_id IS NOT NULL",
        ),
        (
            "tracker_review_tags (book)",
            "tracker_review_tags",
            "SELECT COUNT(*) FROM tracker_review_tags WHERE book_log_id IS NOT NULL",
        ),
    ]
    non_empty: Dict[str, int] = {}
    for label, table_name, sql in checks:
        if table_name not in existing_tables:
            continue
        cnt = int(conn.execute(sa.text(sql)).scalar() or 0)
        if cnt > 0:
            non_empty[label] = cnt

    if non_empty:
        summary = ", ".join(f"{k}={v}" for k, v in non_empty.items())
        raise RuntimeError(
            "Migrazione v15.10.0 Blocco 1 interrotta PRIMA di modificare lo schema: "
            f"trovate righe Libri preesistenti ({summary}). "
            "Verificare ed esportare i dati prima di procedere."
        )


def _assert_no_v15_10_book_data_before_downgrade(
    conn: sa.Connection,
    existing_tables: set[str],
    inspector: sa.Inspector,
) -> None:
    """Rifiuta il downgrade se esistono dati Libri creati con il nuovo schema v15.10.0."""
    non_empty: Dict[str, int] = {}
    for tbl in NEW_TABLES_DROP_ORDER:
        if tbl in existing_tables:
            cnt = int(conn.execute(sa.text(f"SELECT COUNT(*) FROM {tbl}")).scalar() or 0)
            if cnt > 0:
                non_empty[tbl] = cnt

    for tbl in ("user_book_tracking", "book_user_logs", "book_reading_sessions", "tracker_book_quotes"):
        if tbl not in existing_tables:
            continue
        cols = {c["name"] for c in inspector.get_columns(tbl)}
        preds = []
        if "book_id" in cols:
            preds.append("book_id IS NULL")
        if "work_id" in cols:
            preds.append("work_id IS NOT NULL")
        if preds:
            cnt = int(conn.execute(sa.text(f"SELECT COUNT(*) FROM {tbl} WHERE {' OR '.join(preds)}")).scalar() or 0)
            if cnt > 0:
                non_empty[f"{tbl} (v15.10)"] = cnt

    if "media_list_items" in existing_tables:
        cols = {c["name"] for c in inspector.get_columns("media_list_items")}
        if "book_work_id" in cols:
            cnt = int(
                conn.execute(sa.text("SELECT COUNT(*) FROM media_list_items WHERE book_work_id IS NOT NULL")).scalar()
                or 0
            )
            if cnt > 0:
                non_empty["media_list_items (book_work_id)"] = cnt

    if non_empty:
        summary = ", ".join(f"{k}={v}" for k, v in non_empty.items())
        raise RuntimeError(
            "Downgrade v15.10.0 bloccato per prevenire perdita dati: esistono dati Libri nel nuovo schema "
            f"({summary}). Per tornare temporaneamente alla v15.9.20 senza perdere dati usare rollback_proxmox.sh "
            "(avvio [BOOT][COMPAT])."
        )


def _add_column_if_missing(table_name: str, column: sa.Column, existing_cols: set[str]) -> None:
    if column.name not in existing_cols:
        if op.get_bind().dialect.name == "sqlite" and column.foreign_keys:
            sqlite_col = sa.Column(
                column.name,
                column.type,
                nullable=column.nullable,
                server_default=column.server_default,
            )
            op.add_column(table_name, sqlite_col)
        else:
            op.add_column(table_name, column)
        existing_cols.add(column.name)


def _drop_column_if_present(table_name: str, col_name: str, existing_cols: set[str]) -> None:
    if col_name in existing_cols:
        op.drop_column(table_name, col_name)
        existing_cols.discard(col_name)


def _set_book_id_nullable(table_name: str, nullable: bool, dialect_name: str) -> None:
    if dialect_name == "sqlite":
        with op.batch_alter_table(table_name) as batch_op:
            batch_op.alter_column("book_id", existing_type=sa.Integer(), nullable=nullable)
    else:
        op.alter_column(table_name, "book_id", existing_type=sa.Integer(), nullable=nullable)


def upgrade() -> None:
    conn = op.get_bind()
    dialect_name = conn.dialect.name
    inspector = sa.inspect(conn)
    existing_tables = set(inspector.get_table_names())

    # 0. Guardia rigorosa: 0 modifiche se una qualsiasi tabella Libri contiene righe
    _assert_legacy_book_tables_empty(conn, existing_tables)

    # 1. book_works
    if "book_works" not in existing_tables:
        op.create_table(
            "book_works",
            sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
            sa.Column("canonical_title", sa.String(length=300), nullable=False),
            sa.Column("subtitle", sa.String(length=300), nullable=True),
            sa.Column("original_title", sa.String(length=300), nullable=True),
            sa.Column("normalized_title", sa.String(length=300), nullable=False),
            sa.Column("authors", sa.JSON(), nullable=False),
            sa.Column("authors_text", sa.String(length=500), nullable=True),
            sa.Column("primary_author_norm", sa.String(length=200), nullable=True),
            sa.Column("overview", sa.Text(), nullable=True),
            sa.Column("overview_source", sa.String(length=32), nullable=True),
            sa.Column("genres", sa.String(length=255), nullable=True),
            sa.Column("first_published_year", sa.Integer(), nullable=True),
            sa.Column("italy_release_date", sa.Date(), nullable=True),
            sa.Column("default_cover_url", sa.String(length=500), nullable=True),
            sa.Column("cover_source", sa.String(length=32), nullable=True),
            sa.Column("average_rating", sa.Float(), nullable=True),
            sa.Column("openlibrary_work_id", sa.String(length=64), nullable=True),
            sa.Column("big_book_id", sa.Integer(), nullable=True),
            sa.Column("goodreads_work_id", sa.String(length=64), nullable=True),
            sa.Column(
                "merged_into_work_id",
                sa.Integer(),
                sa.ForeignKey("book_works.id", ondelete="SET NULL"),
                nullable=True,
            ),
            sa.Column(
                "created_by_user_id",
                sa.Integer(),
                sa.ForeignKey("users.id", ondelete="SET NULL"),
                nullable=True,
            ),
            sa.Column(
                "created_at",
                sa.DateTime(timezone=True),
                nullable=False,
                server_default=sa.text("CURRENT_TIMESTAMP"),
            ),
            sa.Column("updated_at", sa.DateTime(timezone=True), nullable=True),
        )
    for sql in (
        "CREATE INDEX IF NOT EXISTS ix_book_works_canonical_title ON book_works (canonical_title)",
        "CREATE INDEX IF NOT EXISTS ix_book_works_normalized_title ON book_works (normalized_title)",
        "CREATE INDEX IF NOT EXISTS ix_book_works_primary_author_norm ON book_works (primary_author_norm)",
        "CREATE INDEX IF NOT EXISTS ix_book_works_overview_source ON book_works (overview_source)",
        "CREATE INDEX IF NOT EXISTS ix_book_works_first_published_year ON book_works (first_published_year)",
        "CREATE INDEX IF NOT EXISTS ix_book_works_italy_release_date ON book_works (italy_release_date)",
        "CREATE INDEX IF NOT EXISTS ix_book_works_cover_source ON book_works (cover_source)",
        "CREATE INDEX IF NOT EXISTS ix_book_works_big_book_id ON book_works (big_book_id)",
        "CREATE INDEX IF NOT EXISTS ix_book_works_goodreads_work_id ON book_works (goodreads_work_id)",
        "CREATE INDEX IF NOT EXISTS ix_book_works_merged_into_work_id ON book_works (merged_into_work_id)",
        "CREATE INDEX IF NOT EXISTS ix_book_works_created_by_user_id ON book_works (created_by_user_id)",
        "CREATE INDEX IF NOT EXISTS ix_book_works_norm_title_author ON book_works (normalized_title, primary_author_norm)",
        "CREATE UNIQUE INDEX IF NOT EXISTS uq_book_works_openlibrary_work_id ON book_works (openlibrary_work_id) WHERE openlibrary_work_id IS NOT NULL",
    ):
        op.execute(sql)

    # 2. book_editions
    if "book_editions" not in existing_tables:
        op.create_table(
            "book_editions",
            sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
            sa.Column("work_id", sa.Integer(), sa.ForeignKey("book_works.id", ondelete="CASCADE"), nullable=False),
            sa.Column("title", sa.String(length=300), nullable=False),
            sa.Column("subtitle", sa.String(length=300), nullable=True),
            sa.Column("authors", sa.JSON(), nullable=True),
            sa.Column("publisher", sa.String(length=255), nullable=True),
            sa.Column("published_date", sa.String(length=32), nullable=True),
            sa.Column("published_year", sa.Integer(), nullable=True),
            sa.Column("language", sa.String(length=16), nullable=True),
            sa.Column("format", sa.String(length=20), nullable=False, server_default="paper"),
            sa.Column("binding_detail", sa.String(length=30), nullable=True),
            sa.Column("page_count", sa.Integer(), nullable=True),
            sa.Column("audio_duration_minutes", sa.Integer(), nullable=True),
            sa.Column("isbn_10", sa.String(length=20), nullable=True),
            sa.Column("isbn_13", sa.String(length=20), nullable=True),
            sa.Column("cover_url", sa.String(length=500), nullable=True),
            sa.Column("cover_source", sa.String(length=32), nullable=True),
            sa.Column("openlibrary_cover_id", sa.Integer(), nullable=True),
            sa.Column("source", sa.String(length=32), nullable=False, server_default="manual"),
            sa.Column("source_url", sa.String(length=500), nullable=True),
            sa.Column("apple_track_id", sa.String(length=64), nullable=True),
            sa.Column("google_books_id", sa.String(length=64), nullable=True),
            sa.Column("openlibrary_edition_key", sa.String(length=64), nullable=True),
            sa.Column("goodreads_book_id", sa.String(length=64), nullable=True),
            sa.Column("storygraph_book_uid", sa.String(length=64), nullable=True),
            sa.Column("is_default_italian", sa.Boolean(), nullable=False, server_default=sa.text("false")),
            sa.Column(
                "created_by_user_id",
                sa.Integer(),
                sa.ForeignKey("users.id", ondelete="SET NULL"),
                nullable=True,
            ),
            sa.Column(
                "created_at",
                sa.DateTime(timezone=True),
                nullable=False,
                server_default=sa.text("CURRENT_TIMESTAMP"),
            ),
            sa.Column("updated_at", sa.DateTime(timezone=True), nullable=True),
        )
    for sql in (
        "CREATE INDEX IF NOT EXISTS ix_book_editions_work_id ON book_editions (work_id)",
        "CREATE INDEX IF NOT EXISTS ix_book_editions_published_year ON book_editions (published_year)",
        "CREATE INDEX IF NOT EXISTS ix_book_editions_isbn_10 ON book_editions (isbn_10)",
        "CREATE INDEX IF NOT EXISTS ix_book_editions_cover_source ON book_editions (cover_source)",
        "CREATE INDEX IF NOT EXISTS ix_book_editions_created_by_user_id ON book_editions (created_by_user_id)",
        "CREATE UNIQUE INDEX IF NOT EXISTS uq_book_editions_isbn_13 ON book_editions (isbn_13) WHERE isbn_13 IS NOT NULL",
        "CREATE UNIQUE INDEX IF NOT EXISTS uq_book_editions_google_books_id ON book_editions (google_books_id) WHERE google_books_id IS NOT NULL",
        "CREATE UNIQUE INDEX IF NOT EXISTS uq_book_editions_apple_track_id ON book_editions (apple_track_id) WHERE apple_track_id IS NOT NULL",
        "CREATE UNIQUE INDEX IF NOT EXISTS uq_book_editions_openlibrary_key ON book_editions (openlibrary_edition_key) WHERE openlibrary_edition_key IS NOT NULL",
        "CREATE UNIQUE INDEX IF NOT EXISTS uq_book_editions_goodreads_id ON book_editions (goodreads_book_id) WHERE goodreads_book_id IS NOT NULL",
        "CREATE UNIQUE INDEX IF NOT EXISTS uq_book_editions_storygraph_uid ON book_editions (storygraph_book_uid) WHERE storygraph_book_uid IS NOT NULL",
    ):
        op.execute(sql)

    # 3. book_abandoned_attempts
    if "book_abandoned_attempts" not in existing_tables:
        op.create_table(
            "book_abandoned_attempts",
            sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
            sa.Column("user_id", sa.Integer(), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
            sa.Column("work_id", sa.Integer(), sa.ForeignKey("book_works.id", ondelete="CASCADE"), nullable=False),
            sa.Column("edition_id", sa.Integer(), sa.ForeignKey("book_editions.id", ondelete="SET NULL"), nullable=True),
            sa.Column("cycle_number", sa.Integer(), nullable=False),
            sa.Column("reading_format", sa.String(length=20), nullable=False, server_default="paper"),
            sa.Column("started_rome_date", sa.Date(), nullable=True),
            sa.Column("dropped_rome_date", sa.Date(), nullable=True),
            sa.Column("stopped_page", sa.Integer(), nullable=False, server_default="0"),
            sa.Column("stopped_percent", sa.Float(), nullable=False, server_default="0"),
            sa.Column("stopped_minutes", sa.Integer(), nullable=False, server_default="0"),
            sa.Column("unlogged_pages", sa.Integer(), nullable=False, server_default="0"),
            sa.Column("unlogged_audio_minutes", sa.Integer(), nullable=False, server_default="0"),
            sa.Column(
                "created_at",
                sa.DateTime(timezone=True),
                nullable=False,
                server_default=sa.text("CURRENT_TIMESTAMP"),
            ),
            sa.UniqueConstraint("user_id", "work_id", "cycle_number", name="ux_book_abandoned_attempt_cycle"),
        )
    for sql in (
        "CREATE INDEX IF NOT EXISTS ix_book_abandoned_attempts_user_id ON book_abandoned_attempts (user_id)",
        "CREATE INDEX IF NOT EXISTS ix_book_abandoned_attempts_work_id ON book_abandoned_attempts (work_id)",
        "CREATE INDEX IF NOT EXISTS ix_book_abandoned_attempts_user_dropped ON book_abandoned_attempts (user_id, dropped_rome_date)",
    ):
        op.execute(sql)

    # 4. book_sagas & book_work_sagas
    if "book_sagas" not in existing_tables:
        op.create_table(
            "book_sagas",
            sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
            sa.Column("name", sa.String(length=255), nullable=False),
            sa.Column("normalized_name", sa.String(length=255), nullable=False),
            sa.Column("description", sa.Text(), nullable=True),
            sa.Column("total_planned_volumes", sa.Integer(), nullable=True),
            sa.Column("source", sa.String(length=32), nullable=False, server_default="manual"),
            sa.Column("external_saga_key", sa.String(length=120), nullable=True),
            sa.Column(
                "created_by_user_id",
                sa.Integer(),
                sa.ForeignKey("users.id", ondelete="SET NULL"),
                nullable=True,
            ),
            sa.Column(
                "created_at",
                sa.DateTime(timezone=True),
                nullable=False,
                server_default=sa.text("CURRENT_TIMESTAMP"),
            ),
            sa.Column("updated_at", sa.DateTime(timezone=True), nullable=True),
            sa.UniqueConstraint("normalized_name", name="ux_book_sagas_normalized_name"),
        )
    for sql in (
        "CREATE UNIQUE INDEX IF NOT EXISTS ix_book_sagas_normalized_name ON book_sagas (normalized_name)",
        "CREATE INDEX IF NOT EXISTS ix_book_sagas_external_saga_key ON book_sagas (external_saga_key)",
        "CREATE INDEX IF NOT EXISTS ix_book_sagas_created_by_user_id ON book_sagas (created_by_user_id)",
    ):
        op.execute(sql)

    if "book_work_sagas" not in existing_tables:
        op.create_table(
            "book_work_sagas",
            sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
            sa.Column("saga_id", sa.Integer(), sa.ForeignKey("book_sagas.id", ondelete="CASCADE"), nullable=False),
            sa.Column("work_id", sa.Integer(), sa.ForeignKey("book_works.id", ondelete="CASCADE"), nullable=False),
            sa.Column("position", sa.Numeric(6, 2), nullable=True),
            sa.Column("position_label", sa.String(length=32), nullable=True),
            sa.Column(
                "created_by_user_id",
                sa.Integer(),
                sa.ForeignKey("users.id", ondelete="SET NULL"),
                nullable=True,
            ),
            sa.Column(
                "created_at",
                sa.DateTime(timezone=True),
                nullable=False,
                server_default=sa.text("CURRENT_TIMESTAMP"),
            ),
            sa.UniqueConstraint("saga_id", "work_id", name="ux_book_work_sagas_saga_work"),
        )
    for sql in (
        "CREATE INDEX IF NOT EXISTS ix_book_work_sagas_saga_id ON book_work_sagas (saga_id)",
        "CREATE INDEX IF NOT EXISTS ix_book_work_sagas_work_id ON book_work_sagas (work_id)",
        "CREATE INDEX IF NOT EXISTS ix_book_work_sagas_saga_pos ON book_work_sagas (saga_id, position, work_id)",
    ):
        op.execute(sql)

    # 5. user_media_ownerships
    if "user_media_ownerships" not in existing_tables:
        op.create_table(
            "user_media_ownerships",
            sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
            sa.Column("user_id", sa.Integer(), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
            sa.Column("media_type", sa.String(length=20), nullable=False, server_default="book"),
            sa.Column("book_work_id", sa.Integer(), sa.ForeignKey("book_works.id", ondelete="CASCADE"), nullable=True),
            sa.Column("book_edition_id", sa.Integer(), sa.ForeignKey("book_editions.id", ondelete="SET NULL"), nullable=True),
            sa.Column("movie_tmdb_id", sa.Integer(), sa.ForeignKey("tmdb_movies.tmdb_id", ondelete="CASCADE"), nullable=True),
            sa.Column("owned_format", sa.String(length=30), nullable=False),
            sa.Column("copies_count", sa.Integer(), nullable=False, server_default="1"),
            sa.Column("location_label", sa.String(length=120), nullable=True),
            sa.Column("loaned_to", sa.String(length=120), nullable=True),
            sa.Column("loaned_at", sa.Date(), nullable=True),
            sa.Column("loan_notes", sa.Text(), nullable=True),
            sa.Column(
                "obtained_at",
                sa.DateTime(timezone=True),
                nullable=False,
                server_default=sa.text("CURRENT_TIMESTAMP"),
            ),
            sa.Column(
                "created_at",
                sa.DateTime(timezone=True),
                nullable=False,
                server_default=sa.text("CURRENT_TIMESTAMP"),
            ),
        )
    for sql in (
        "CREATE INDEX IF NOT EXISTS ix_user_media_ownerships_user_id ON user_media_ownerships (user_id)",
        "CREATE INDEX IF NOT EXISTS ix_user_media_ownerships_media_type ON user_media_ownerships (media_type)",
        "CREATE INDEX IF NOT EXISTS ix_user_media_ownerships_book_work_id ON user_media_ownerships (book_work_id)",
        "CREATE INDEX IF NOT EXISTS ix_user_media_ownerships_movie_tmdb_id ON user_media_ownerships (movie_tmdb_id)",
        "CREATE UNIQUE INDEX IF NOT EXISTS uq_user_book_ownership_format ON user_media_ownerships (user_id, book_work_id, owned_format) WHERE media_type = 'book' AND book_work_id IS NOT NULL",
    ):
        op.execute(sql)

    # 6. book_work_merge_proposals & book_work_merge_ledger
    if "book_work_merge_proposals" not in existing_tables:
        op.create_table(
            "book_work_merge_proposals",
            sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
            sa.Column("left_work_id", sa.Integer(), sa.ForeignKey("book_works.id", ondelete="CASCADE"), nullable=False),
            sa.Column("right_work_id", sa.Integer(), sa.ForeignKey("book_works.id", ondelete="CASCADE"), nullable=False),
            sa.Column("match_reason", sa.String(length=64), nullable=False),
            sa.Column("status", sa.String(length=20), nullable=False, server_default="pending"),
            sa.Column("resolved_by_user_id", sa.Integer(), sa.ForeignKey("users.id", ondelete="SET NULL"), nullable=True),
            sa.Column("resolved_at", sa.DateTime(timezone=True), nullable=True),
            sa.Column(
                "created_at",
                sa.DateTime(timezone=True),
                nullable=False,
                server_default=sa.text("CURRENT_TIMESTAMP"),
            ),
            sa.UniqueConstraint("left_work_id", "right_work_id", name="ux_book_merge_proposal_pair"),
            sa.CheckConstraint("left_work_id < right_work_id", name="ck_book_merge_proposal_ordered"),
        )
    for sql in (
        "CREATE INDEX IF NOT EXISTS ix_book_work_merge_proposals_left_work_id ON book_work_merge_proposals (left_work_id)",
        "CREATE INDEX IF NOT EXISTS ix_book_work_merge_proposals_right_work_id ON book_work_merge_proposals (right_work_id)",
        "CREATE INDEX IF NOT EXISTS ix_book_work_merge_proposals_status ON book_work_merge_proposals (status)",
        "CREATE INDEX IF NOT EXISTS ix_book_merge_proposals_status_id ON book_work_merge_proposals (status, id)",
    ):
        op.execute(sql)

    if "book_work_merge_ledger" not in existing_tables:
        op.create_table(
            "book_work_merge_ledger",
            sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
            sa.Column("operation_type", sa.String(length=20), nullable=False),
            sa.Column("target_work_id", sa.Integer(), sa.ForeignKey("book_works.id", ondelete="CASCADE"), nullable=False),
            sa.Column("source_work_id", sa.Integer(), sa.ForeignKey("book_works.id", ondelete="SET NULL"), nullable=True),
            sa.Column("affected_edition_ids", sa.JSON(), nullable=False),
            sa.Column("reversal_snapshot", sa.JSON(), nullable=False),
            sa.Column("performed_by_user_id", sa.Integer(), sa.ForeignKey("users.id", ondelete="SET NULL"), nullable=True),
            sa.Column(
                "performed_at",
                sa.DateTime(timezone=True),
                nullable=False,
                server_default=sa.text("CURRENT_TIMESTAMP"),
            ),
            sa.Column("reverted_at", sa.DateTime(timezone=True), nullable=True),
            sa.Column("reverted_by_user_id", sa.Integer(), sa.ForeignKey("users.id", ondelete="SET NULL"), nullable=True),
        )
    for sql in (
        "CREATE INDEX IF NOT EXISTS ix_book_work_merge_ledger_target_work_id ON book_work_merge_ledger (target_work_id)",
        "CREATE INDEX IF NOT EXISTS ix_book_work_merge_ledger_source_work_id ON book_work_merge_ledger (source_work_id)",
        "CREATE INDEX IF NOT EXISTS ix_book_work_merge_ledger_performed_by_user_id ON book_work_merge_ledger (performed_by_user_id)",
    ):
        op.execute(sql)

    # 7. Colonne additive su user_book_tracking
    if "user_book_tracking" in existing_tables:
        _set_book_id_nullable("user_book_tracking", True, dialect_name)
        cols = {c["name"] for c in inspector.get_columns("user_book_tracking")}
        for col in (
            sa.Column("work_id", sa.Integer(), sa.ForeignKey("book_works.id", ondelete="CASCADE"), nullable=True),
            sa.Column("edition_id", sa.Integer(), sa.ForeignKey("book_editions.id", ondelete="SET NULL"), nullable=True),
            sa.Column("current_cycle_number", sa.Integer(), nullable=False, server_default="1"),
            sa.Column("current_minutes", sa.Integer(), nullable=False, server_default="0"),
            sa.Column("total_minutes_override", sa.Integer(), nullable=True),
            sa.Column("current_segment_number", sa.Integer(), nullable=False, server_default="1"),
            sa.Column("segment_start_page", sa.Integer(), nullable=False, server_default="0"),
            sa.Column("segment_start_minutes", sa.Integer(), nullable=False, server_default="0"),
            sa.Column("prior_segments_unlogged_pages", sa.Integer(), nullable=False, server_default="0"),
            sa.Column("prior_segments_unlogged_audio_minutes", sa.Integer(), nullable=False, server_default="0"),
            sa.Column("personal_italy_release_date", sa.Date(), nullable=True),
            sa.Column("started_rome_date", sa.Date(), nullable=True),
            sa.Column("dropped_rome_date", sa.Date(), nullable=True),
            sa.Column("dropped_unlogged_pages", sa.Integer(), nullable=False, server_default="0"),
            sa.Column("dropped_unlogged_audio_minutes", sa.Integer(), nullable=False, server_default="0"),
        ):
            _add_column_if_missing("user_book_tracking", col, cols)
        op.execute("CREATE INDEX IF NOT EXISTS ix_user_book_tracking_work_id ON user_book_tracking (work_id)")
        op.execute("CREATE INDEX IF NOT EXISTS ix_user_book_tracking_edition_id ON user_book_tracking (edition_id)")
        op.execute(
            "CREATE UNIQUE INDEX IF NOT EXISTS ux_user_book_tracking_work "
            "ON user_book_tracking (user_id, work_id)"
        )

    # 8. Colonne additive su book_user_logs
    if "book_user_logs" in existing_tables:
        _set_book_id_nullable("book_user_logs", True, dialect_name)
        cols = {c["name"] for c in inspector.get_columns("book_user_logs")}
        for col in (
            sa.Column("work_id", sa.Integer(), sa.ForeignKey("book_works.id", ondelete="CASCADE"), nullable=True),
            sa.Column("edition_id", sa.Integer(), sa.ForeignKey("book_editions.id", ondelete="SET NULL"), nullable=True),
            sa.Column("cycle_number", sa.Integer(), nullable=False, server_default="1"),
            sa.Column("private_notes", sa.Text(), nullable=True),
            sa.Column("started_rome_date", sa.Date(), nullable=True),
            sa.Column("finished_date_precision", sa.String(length=16), nullable=False, server_default="day"),
            sa.Column("finished_rome_date", sa.Date(), nullable=True),
            sa.Column("finished_year", sa.Integer(), nullable=True),
            sa.Column("has_reading_sessions", sa.Boolean(), nullable=False, server_default=sa.text("false")),
            sa.Column("residual_pages", sa.Integer(), nullable=False, server_default="0"),
            sa.Column("residual_audio_minutes", sa.Integer(), nullable=False, server_default="0"),
            sa.Column("raw_imported_rating", sa.Numeric(4, 2), nullable=True),
            sa.Column("import_source", sa.String(length=32), nullable=True),
            sa.Column("import_external_key", sa.String(length=120), nullable=True),
        ):
            _add_column_if_missing("book_user_logs", col, cols)
        for sql in (
            "CREATE INDEX IF NOT EXISTS ix_book_user_logs_work_id ON book_user_logs (work_id)",
            "CREATE INDEX IF NOT EXISTS ix_book_user_logs_finished_rome_date ON book_user_logs (finished_rome_date)",
            "CREATE INDEX IF NOT EXISTS ix_book_user_logs_finished_year ON book_user_logs (finished_year)",
            "CREATE INDEX IF NOT EXISTS ix_book_user_logs_import_external_key ON book_user_logs (import_external_key)",
        ):
            op.execute(sql)

    # 9. Colonne additive su book_reading_sessions
    if "book_reading_sessions" in existing_tables:
        _set_book_id_nullable("book_reading_sessions", True, dialect_name)
        cols = {c["name"] for c in inspector.get_columns("book_reading_sessions")}
        for col in (
            sa.Column("work_id", sa.Integer(), sa.ForeignKey("book_works.id", ondelete="CASCADE"), nullable=True),
            sa.Column("edition_id", sa.Integer(), sa.ForeignKey("book_editions.id", ondelete="SET NULL"), nullable=True),
            sa.Column("reading_log_id", sa.Integer(), sa.ForeignKey("book_user_logs.id", ondelete="SET NULL"), nullable=True),
            sa.Column("cycle_number", sa.Integer(), nullable=False, server_default="1"),
            sa.Column("segment_number", sa.Integer(), nullable=False, server_default="1"),
            sa.Column("reading_format", sa.String(length=20), nullable=False, server_default="paper"),
            sa.Column("input_unit", sa.String(length=16), nullable=False, server_default="pages"),
            sa.Column("session_rome_date", sa.Date(), nullable=False, server_default=sa.text("CURRENT_DATE")),
            sa.Column("session_rome_hour", sa.SmallInteger(), nullable=True),
            sa.Column("from_minutes", sa.Integer(), nullable=True),
            sa.Column("to_minutes", sa.Integer(), nullable=True),
            sa.Column("audio_minutes_delta", sa.Integer(), nullable=False, server_default="0"),
        ):
            _add_column_if_missing("book_reading_sessions", col, cols)
        for sql in (
            "CREATE INDEX IF NOT EXISTS ix_book_reading_sessions_work_id ON book_reading_sessions (work_id)",
            "CREATE INDEX IF NOT EXISTS ix_book_reading_sessions_reading_log_id ON book_reading_sessions (reading_log_id)",
            "CREATE INDEX IF NOT EXISTS ix_book_reading_sessions_user_rome_date ON book_reading_sessions (user_id, session_rome_date)",
            "CREATE INDEX IF NOT EXISTS ix_book_reading_sessions_work_cycle ON book_reading_sessions (user_id, work_id, cycle_number, id)",
        ):
            op.execute(sql)

    # 10. Colonne additive su tracker_book_quotes e media_list_items
    if "tracker_book_quotes" in existing_tables:
        _set_book_id_nullable("tracker_book_quotes", True, dialect_name)
        cols = {c["name"] for c in inspector.get_columns("tracker_book_quotes")}
        _add_column_if_missing(
            "tracker_book_quotes",
            sa.Column("work_id", sa.Integer(), sa.ForeignKey("book_works.id", ondelete="CASCADE"), nullable=True),
            cols,
        )
        op.execute("CREATE INDEX IF NOT EXISTS ix_tracker_book_quotes_work_id ON tracker_book_quotes (work_id)")

    if "media_list_items" in existing_tables:
        cols = {c["name"] for c in inspector.get_columns("media_list_items")}
        _add_column_if_missing(
            "media_list_items",
            sa.Column("book_work_id", sa.Integer(), sa.ForeignKey("book_works.id", ondelete="CASCADE"), nullable=True),
            cols,
        )
        op.execute("CREATE INDEX IF NOT EXISTS ix_media_list_items_book_work_id ON media_list_items (book_work_id)")
        op.execute(
            "CREATE UNIQUE INDEX IF NOT EXISTS uq_media_list_items_list_book_work "
            "ON media_list_items (list_id, book_work_id) WHERE book_work_id IS NOT NULL"
        )


def downgrade() -> None:
    conn = op.get_bind()
    dialect_name = conn.dialect.name
    inspector = sa.inspect(conn)
    existing_tables = set(inspector.get_table_names())

    # 0. Guardia anti-perdita dati: rifiuta il downgrade se esistono dati nel nuovo schema
    _assert_no_v15_10_book_data_before_downgrade(conn, existing_tables, inspector)

    # 1. Rimozione colonne/indici dalle tabelle esistenti
    if "media_list_items" in existing_tables:
        op.execute("DROP INDEX IF EXISTS uq_media_list_items_list_book_work")
        op.execute("DROP INDEX IF EXISTS ix_media_list_items_book_work_id")
        cols = {c["name"] for c in inspector.get_columns("media_list_items")}
        _drop_column_if_present("media_list_items", "book_work_id", cols)

    if "tracker_book_quotes" in existing_tables:
        op.execute("DROP INDEX IF EXISTS ix_tracker_book_quotes_work_id")
        cols = {c["name"] for c in inspector.get_columns("tracker_book_quotes")}
        _drop_column_if_present("tracker_book_quotes", "work_id", cols)
        _set_book_id_nullable("tracker_book_quotes", False, dialect_name)

    if "book_reading_sessions" in existing_tables:
        for idx in (
            "ix_book_reading_sessions_work_cycle",
            "ix_book_reading_sessions_user_rome_date",
            "ix_book_reading_sessions_reading_log_id",
            "ix_book_reading_sessions_work_id",
        ):
            op.execute(f"DROP INDEX IF EXISTS {idx}")
        cols = {c["name"] for c in inspector.get_columns("book_reading_sessions")}
        for col_name in (
            "audio_minutes_delta",
            "to_minutes",
            "from_minutes",
            "session_rome_hour",
            "session_rome_date",
            "input_unit",
            "reading_format",
            "segment_number",
            "cycle_number",
            "reading_log_id",
            "edition_id",
            "work_id",
        ):
            _drop_column_if_present("book_reading_sessions", col_name, cols)
        _set_book_id_nullable("book_reading_sessions", False, dialect_name)

    if "book_user_logs" in existing_tables:
        for idx in (
            "ix_book_user_logs_import_external_key",
            "ix_book_user_logs_finished_year",
            "ix_book_user_logs_finished_rome_date",
            "ix_book_user_logs_work_id",
        ):
            op.execute(f"DROP INDEX IF EXISTS {idx}")
        cols = {c["name"] for c in inspector.get_columns("book_user_logs")}
        for col_name in (
            "import_external_key",
            "import_source",
            "raw_imported_rating",
            "residual_audio_minutes",
            "residual_pages",
            "has_reading_sessions",
            "finished_year",
            "finished_rome_date",
            "finished_date_precision",
            "started_rome_date",
            "private_notes",
            "cycle_number",
            "edition_id",
            "work_id",
        ):
            _drop_column_if_present("book_user_logs", col_name, cols)
        _set_book_id_nullable("book_user_logs", False, dialect_name)

    if "user_book_tracking" in existing_tables:
        for idx in (
            "ux_user_book_tracking_work",
            "ix_user_book_tracking_edition_id",
            "ix_user_book_tracking_work_id",
        ):
            op.execute(f"DROP INDEX IF EXISTS {idx}")
        cols = {c["name"] for c in inspector.get_columns("user_book_tracking")}
        for col_name in (
            "dropped_unlogged_audio_minutes",
            "dropped_unlogged_pages",
            "dropped_rome_date",
            "started_rome_date",
            "personal_italy_release_date",
            "prior_segments_unlogged_audio_minutes",
            "prior_segments_unlogged_pages",
            "segment_start_minutes",
            "segment_start_page",
            "current_segment_number",
            "total_minutes_override",
            "current_minutes",
            "current_cycle_number",
            "edition_id",
            "work_id",
        ):
            _drop_column_if_present("user_book_tracking", col_name, cols)
        _set_book_id_nullable("user_book_tracking", False, dialect_name)

    # 2. Rimozione delle 8 nuove tabelle in ordine inverso di dipendenza FK
    for tbl in NEW_TABLES_DROP_ORDER:
        if tbl in existing_tables:
            op.drop_table(tbl)
