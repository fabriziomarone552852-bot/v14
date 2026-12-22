"""Add v15.9.11 user_series_progress tables and minimal dirty-marking triggers.

Additive Expand/Contract migration:
- Creates `user_series_progress`, `user_series_progress_dirty`,
  `series_progress_mismatch_log`, and `series_progress_check_runs` (`IF NOT EXISTS`).
- Installs minimal dirty-marking triggers (`INSERT ... ON CONFLICT` into
  `user_series_progress_dirty` only, with GUC kill-switch and `IS DISTINCT FROM`).
- 100% backward-compatible with `v15.9.10.1` on rollback (`[BOOT][COMPAT]`).

Revision ID: c1d2e3f4a5b6
Revises: 9f10b2c4e6a8
Create Date: 2026-12-21 23:15:00.000000
"""
from typing import Sequence, Union

from alembic import op

from backend.domains.trackers.progress_triggers_ddl import (
    drop_progress_dirty_triggers,
    install_progress_dirty_triggers,
)

# revision identifiers, used by Alembic.
revision: str = "c1d2e3f4a5b6"
down_revision: Union[str, None] = "9f10b2c4e6a8"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    conn = op.get_bind()
    is_pg = conn.dialect.name == "postgresql"
    json_type = "JSON"
    ts_type = "TIMESTAMPTZ" if is_pg else "TIMESTAMP"
    now_default = "NOW()" if is_pg else "CURRENT_TIMESTAMP"
    dirty_now = "clock_timestamp()" if is_pg else "CURRENT_TIMESTAMP"
    json_arr_def = "'[]'::json" if is_pg else "'[]'"
    json_obj_def = "'{}'::json" if is_pg else "'{}'"
    pk_serial = "SERIAL PRIMARY KEY" if is_pg else "INTEGER PRIMARY KEY AUTOINCREMENT"

    op.execute(
        f"""
        CREATE TABLE IF NOT EXISTS user_series_progress (
            user_id                     INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
            series_tmdb_id              INTEGER NOT NULL REFERENCES tmdb_series(tmdb_id) ON DELETE CASCADE,
            regular_episodes_total      INTEGER NOT NULL DEFAULT 0,
            regular_episodes_watched    INTEGER NOT NULL DEFAULT 0,
            watched_minutes             INTEGER NOT NULL DEFAULT 0,
            last_watched_at             {ts_type} NULL,
            first_unwatched_ep_id       INTEGER NULL REFERENCES tmdb_episodes(id) ON DELETE SET NULL,
            first_unwatched_air_date    DATE NULL,
            next_rewatch_ep_id          INTEGER NULL REFERENCES tmdb_episodes(id) ON DELETE SET NULL,
            rewatch_remaining_in_cycle  INTEGER NOT NULL DEFAULT 0,
            regular_max_air_date        DATE NULL,
            regular_undated_count       INTEGER NOT NULL DEFAULT 0,
            episode_platforms           {json_type} NOT NULL DEFAULT {json_arr_def},
            computed_at                 {ts_type} NOT NULL DEFAULT {now_default},
            PRIMARY KEY (user_id, series_tmdb_id)
        )
        """
    )

    op.execute(
        f"""
        CREATE TABLE IF NOT EXISTS user_series_progress_dirty (
            user_id         INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
            series_tmdb_id  INTEGER NOT NULL REFERENCES tmdb_series(tmdb_id) ON DELETE CASCADE,
            marked_at       {ts_type} NOT NULL DEFAULT {dirty_now},
            PRIMARY KEY (user_id, series_tmdb_id)
        )
        """
    )

    op.execute(
        f"""
        CREATE TABLE IF NOT EXISTS series_progress_mismatch_log (
            rome_day        DATE NOT NULL,
            user_id         INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
            series_tmdb_id  INTEGER NOT NULL REFERENCES tmdb_series(tmdb_id) ON DELETE CASCADE,
            endpoint        VARCHAR(32) NOT NULL,
            occurrences     INTEGER NOT NULL DEFAULT 1,
            diff_sample     {json_type} NOT NULL DEFAULT {json_obj_def},
            first_seen_at   {ts_type} NOT NULL DEFAULT {now_default},
            last_seen_at    {ts_type} NOT NULL DEFAULT {now_default},
            PRIMARY KEY (rome_day, user_id, series_tmdb_id)
        )
        """
    )
    op.execute(
        "CREATE INDEX IF NOT EXISTS ix_series_prog_mismatch_seen "
        "ON series_progress_mismatch_log (last_seen_at)"
    )

    op.execute(
        f"""
        CREATE TABLE IF NOT EXISTS series_progress_check_runs (
            id                  {pk_serial},
            started_at          {ts_type} NOT NULL,
            finished_at         {ts_type} NOT NULL,
            trigger_source      VARCHAR(20) NOT NULL,
            checked_users       INTEGER NOT NULL DEFAULT 0,
            checked_series      INTEGER NOT NULL DEFAULT 0,
            mismatches_fixed    INTEGER NOT NULL DEFAULT 0,
            orphans_cleaned     INTEGER NOT NULL DEFAULT 0,
            details_sample      {json_type} NOT NULL DEFAULT {json_arr_def}
        )
        """
    )

    install_progress_dirty_triggers(conn)


def downgrade() -> None:
    conn = op.get_bind()
    drop_progress_dirty_triggers(conn)
    op.drop_index("ix_series_prog_mismatch_seen", table_name="series_progress_mismatch_log", if_exists=True)
    op.drop_table("series_progress_check_runs", if_exists=True)
    op.drop_table("series_progress_mismatch_log", if_exists=True)
    op.drop_table("user_series_progress_dirty", if_exists=True)
    op.drop_table("user_series_progress", if_exists=True)
