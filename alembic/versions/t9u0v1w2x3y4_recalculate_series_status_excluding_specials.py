"""recalculate tv series completion status excluding season 0 specials

Revision ID: t9u0v1w2x3y4
Revises: s8t9u0v1w2x3
Create Date: 2026-11-29 19:42:00

"""
from typing import Sequence, Union
from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = "t9u0v1w2x3y4"
down_revision: Union[str, None] = "s8t9u0v1w2x3"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    bind = op.get_bind()
    inspector = sa.inspect(bind)
    existing_tables = set(inspector.get_table_names())
    required_tables = {"user_series_tracking", "tmdb_episodes", "tv_user_episode_logs"}
    if not required_tables.issubset(existing_tables):
        return

    # 1. Promuovi a 'watched' le serie in 'watching'/'to_watch' che hanno tutti gli episodi regolari (Stagione >= 1) già visti
    op.execute(
        sa.text(
            """
            UPDATE user_series_tracking AS ust
            SET status = 'watched'
            WHERE ust.status IN ('watching', 'to_watch')
              AND EXISTS (
                  SELECT 1
                  FROM tmdb_episodes te
                  WHERE te.series_tmdb_id = ust.series_tmdb_id
                    AND te.season_number > 0
              )
              AND NOT EXISTS (
                  SELECT 1
                  FROM tmdb_episodes te
                  WHERE te.series_tmdb_id = ust.series_tmdb_id
                    AND te.season_number > 0
                    AND NOT EXISTS (
                        SELECT 1
                        FROM tv_user_episode_logs uel
                        WHERE uel.episode_id = te.id
                          AND uel.user_id = ust.user_id
                    )
              )
            """
        )
    )

    # 2. Chiudi il rewatch se tutti gli episodi regolari (Stagione >= 1) hanno lo stesso numero di visioni (> 0)
    op.execute(
        sa.text(
            """
            UPDATE user_series_tracking
            SET is_rewatching = FALSE
            WHERE id IN (
                SELECT ust_id
                FROM (
                    SELECT
                        ust.id AS ust_id,
                        te.id AS ep_id,
                        COUNT(uel.id) AS cnt
                    FROM user_series_tracking ust
                    JOIN tmdb_episodes te
                      ON te.series_tmdb_id = ust.series_tmdb_id
                     AND te.season_number > 0
                    LEFT JOIN tv_user_episode_logs uel
                      ON uel.episode_id = te.id
                     AND uel.user_id = ust.user_id
                    WHERE ust.status IN ('watched', 'completed')
                      AND ust.is_rewatching = TRUE
                    GROUP BY ust.id, te.id
                ) per_ep
                GROUP BY ust_id
                HAVING MIN(cnt) > 0 AND MIN(cnt) = MAX(cnt)
            )
            """
        )
    )

    # 3. Riporta a 'to_watch' eventuali serie rimaste in 'watching' solo per aver visto uno speciale (Stagione 0) senza episodi regolari visti
    op.execute(
        sa.text(
            """
            UPDATE user_series_tracking AS ust
            SET status = 'to_watch', is_rewatching = FALSE
            WHERE ust.status = 'watching'
              AND NOT EXISTS (
                  SELECT 1
                  FROM tv_user_episode_logs uel
                  JOIN tmdb_episodes te ON te.id = uel.episode_id
                  WHERE uel.user_id = ust.user_id
                    AND te.series_tmdb_id = ust.series_tmdb_id
                    AND te.season_number > 0
              )
              AND EXISTS (
                  SELECT 1
                  FROM tv_user_episode_logs uel
                  JOIN tmdb_episodes te ON te.id = uel.episode_id
                  WHERE uel.user_id = ust.user_id
                    AND te.series_tmdb_id = ust.series_tmdb_id
                    AND te.season_number <= 0
              )
            """
        )
    )


def downgrade() -> None:
    # Migrazione di puro riallineamento dati: nessun rollback distruttivo necessario.
    pass
