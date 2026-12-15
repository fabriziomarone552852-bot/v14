"""Add composite indexes for TV series split and keyset diary pagination.

Revision ID: a9f8e7d6c5b4
Revises: z5a6b7c8d9e0
Create Date: 2026-12-15 23:05:00.000000
"""
from typing import Sequence, Union

from alembic import op


# revision identifiers, used by Alembic.
revision: str = "a9f8e7d6c5b4"
down_revision: Union[str, None] = "z5a6b7c8d9e0"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.execute(
        "CREATE INDEX IF NOT EXISTS ix_tv_ep_logs_user_watched "
        "ON tv_user_episode_logs (user_id, watched_at DESC, id DESC)"
    )
    op.execute(
        "CREATE INDEX IF NOT EXISTS ix_tv_ep_logs_episode_id "
        "ON tv_user_episode_logs (episode_id)"
    )
    op.execute(
        "CREATE INDEX IF NOT EXISTS ix_tmdb_episodes_series_season_ep "
        "ON tmdb_episodes (series_tmdb_id, season_number, episode_number)"
    )


def downgrade() -> None:
    op.drop_index("ix_tmdb_episodes_series_season_ep", table_name="tmdb_episodes", if_exists=True)
    op.drop_index("ix_tv_ep_logs_episode_id", table_name="tv_user_episode_logs", if_exists=True)
    op.drop_index("ix_tv_ep_logs_user_watched", table_name="tv_user_episode_logs", if_exists=True)
