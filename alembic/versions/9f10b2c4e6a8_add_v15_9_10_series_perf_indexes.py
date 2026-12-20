"""Add v15.9.10 composite indexes for TV series progress, mutations, and dashboard stats.

Verifies zero duplicates on `user_series_tracking(user_id, series_tmdb_id)` before
creating the UNIQUE index, aborting cleanly without modifying anything if any
duplicates exist.

Revision ID: 9f10b2c4e6a8
Revises: a9f8e7d6c5b4
Create Date: 2026-12-20 18:30:00.000000
"""
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

# revision identifiers, used by Alembic.
revision: str = "9f10b2c4e6a8"
down_revision: Union[str, None] = "a9f8e7d6c5b4"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def assert_no_user_series_tracking_duplicates(conn: sa.Connection) -> None:
    """
    Pre-flight check: abort immediately without executing any DDL if duplicate
    `(user_id, series_tmdb_id)` pairs exist in `user_series_tracking`.
    """
    dup_rows = conn.execute(
        sa.text(
            """
            SELECT user_id, series_tmdb_id, COUNT(*) AS cnt
            FROM user_series_tracking
            GROUP BY user_id, series_tmdb_id
            HAVING COUNT(*) > 1
            ORDER BY cnt DESC, user_id ASC, series_tmdb_id ASC
            LIMIT 20
            """
        )
    ).fetchall()
    if dup_rows:
        sample = ", ".join(
            f"(user_id={row[0]}, series_tmdb_id={row[1]}, count={row[2]})"
            for row in dup_rows
        )
        raise RuntimeError(
            "MIGRAZIONE INTERROTTA (nessuna modifica applicata): rilevati duplicati in "
            f"user_series_tracking(user_id, series_tmdb_id): {sample}. "
            "Rimuovere i duplicati prima di rieseguire 'alembic upgrade head'."
        )


def upgrade() -> None:
    conn = op.get_bind()
    assert_no_user_series_tracking_duplicates(conn)

    op.execute(
        "CREATE UNIQUE INDEX IF NOT EXISTS uq_user_series_tracking_user_series "
        "ON user_series_tracking (user_id, series_tmdb_id)"
    )
    op.execute(
        "CREATE INDEX IF NOT EXISTS ix_tv_ep_logs_user_episode "
        "ON tv_user_episode_logs (user_id, episode_id, watched_at)"
    )
    op.execute(
        "CREATE INDEX IF NOT EXISTS ix_user_series_tracking_user_status_updated "
        "ON user_series_tracking (user_id, status, updated_at DESC, id DESC)"
    )
    op.execute(
        "CREATE INDEX IF NOT EXISTS ix_user_series_tracking_user_added "
        "ON user_series_tracking (user_id, added_at DESC, id DESC)"
    )


def downgrade() -> None:
    op.drop_index(
        "ix_user_series_tracking_user_added",
        table_name="user_series_tracking",
        if_exists=True,
    )
    op.drop_index(
        "ix_user_series_tracking_user_status_updated",
        table_name="user_series_tracking",
        if_exists=True,
    )
    op.drop_index(
        "ix_tv_ep_logs_user_episode",
        table_name="tv_user_episode_logs",
        if_exists=True,
    )
    op.drop_index(
        "uq_user_series_tracking_user_series",
        table_name="user_series_tracking",
        if_exists=True,
    )
