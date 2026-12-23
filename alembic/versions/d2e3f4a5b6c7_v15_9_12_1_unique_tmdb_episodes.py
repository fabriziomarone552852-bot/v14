"""Add v15.9.12.1 UNIQUE index on tmdb_episodes(series_tmdb_id, season_number, episode_number).

Verifies zero duplicate `(series_tmdb_id, season_number, episode_number)` tuples exist in
`tmdb_episodes` before creating the UNIQUE index, aborting cleanly without modifying anything
if any duplicate is detected. Keeps `ix_tmdb_episodes_series_season_ep` intact for
Expand/Contract rollback compatibility with `v15.9.12`.

Revision ID: d2e3f4a5b6c7
Revises: c1d2e3f4a5b6
Create Date: 2026-12-22 23:05:00.000000
"""
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

from backend.domains.trackers.progress_triggers_ddl import (
    install_progress_dirty_triggers,
)

# revision identifiers, used by Alembic.
revision: str = "d2e3f4a5b6c7"
down_revision: Union[str, None] = "c1d2e3f4a5b6"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def assert_no_tmdb_episodes_duplicates(conn: sa.Connection) -> None:
    """
    Pre-flight check: abort immediately without executing any DDL if duplicate
    `(series_tmdb_id, season_number, episode_number)` rows exist in `tmdb_episodes`.
    """
    dup_rows = conn.execute(
        sa.text(
            """
            SELECT series_tmdb_id, season_number, episode_number, COUNT(*) AS cnt
            FROM tmdb_episodes
            GROUP BY series_tmdb_id, season_number, episode_number
            HAVING COUNT(*) > 1
            ORDER BY cnt DESC, series_tmdb_id ASC, season_number ASC, episode_number ASC
            LIMIT 20
            """
        )
    ).fetchall()
    if dup_rows:
        sample = ", ".join(
            f"(series_tmdb_id={row[0]}, S{int(row[1]):02d}E{int(row[2]):02d}, count={row[3]})"
            for row in dup_rows
        )
        raise RuntimeError(
            "MIGRAZIONE INTERROTTA (nessuna modifica applicata): rilevati duplicati in "
            f"tmdb_episodes(series_tmdb_id, season_number, episode_number): {sample}. "
            "Rimuovere i duplicati prima di rieseguire 'alembic upgrade head'."
        )


def upgrade() -> None:
    conn = op.get_bind()
    assert_no_tmdb_episodes_duplicates(conn)

    op.execute(
        "CREATE UNIQUE INDEX IF NOT EXISTS uq_tmdb_episodes_series_season_ep "
        "ON tmdb_episodes (series_tmdb_id, season_number, episode_number)"
    )
    # Refresh PG17 dirty-marking trigger functions so clock_timestamp() is evaluated once
    # per trigger invocation (preventing ON CONFLICT cardinality errors on multi-row updates).
    install_progress_dirty_triggers(conn)


def downgrade() -> None:
    op.drop_index(
        "uq_tmdb_episodes_series_season_ep",
        table_name="tmdb_episodes",
        if_exists=True,
    )
