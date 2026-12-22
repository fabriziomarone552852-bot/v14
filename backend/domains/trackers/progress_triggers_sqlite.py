"""
DDL SQLite 3 per i 10 trigger minimali di Dirty Marking su `user_series_progress_dirty`
(equivalenti ai trigger statement-level PostgreSQL 17 per la suite di test veloce).
"""
from __future__ import annotations


def sqlite_progress_dirty_ddl_statements(
    trigger_defs: tuple[tuple[str, str, str], ...],
) -> list[str]:
    now_expr = "STRFTIME('%Y-%m-%d %H:%M:%f+00:00', 'now')"
    enabled_chk = "(SELECT enabled FROM _sqlite_progress_triggers_ctl WHERE id = 1) = 1"
    stmts: list[str] = [
        "CREATE TABLE IF NOT EXISTS _sqlite_progress_triggers_ctl (id INTEGER PRIMARY KEY, enabled INTEGER NOT NULL DEFAULT 1);",
        "INSERT OR IGNORE INTO _sqlite_progress_triggers_ctl (id, enabled) VALUES (1, 1);",
    ]
    for _tbl, trg, _fn in trigger_defs:
        stmts.append(f"DROP TRIGGER IF EXISTS {trg};")

    stmts.extend([
        # 1. user_series_tracking
        f"""
        CREATE TRIGGER trg_ust_progress_dirty_ins AFTER INSERT ON user_series_tracking
        WHEN {enabled_chk}
        BEGIN
            INSERT INTO user_series_progress_dirty (user_id, series_tmdb_id, marked_at)
            SELECT NEW.user_id, NEW.series_tmdb_id, {now_expr}
            WHERE EXISTS (SELECT 1 FROM users WHERE id = NEW.user_id)
              AND EXISTS (SELECT 1 FROM tmdb_series WHERE tmdb_id = NEW.series_tmdb_id)
            ON CONFLICT(user_id, series_tmdb_id) DO UPDATE SET marked_at = excluded.marked_at;
        END;
        """,
        f"""
        CREATE TRIGGER trg_ust_progress_dirty_upd AFTER UPDATE ON user_series_tracking
        WHEN {enabled_chk} AND (
            OLD.user_id IS NOT NEW.user_id
            OR OLD.series_tmdb_id IS NOT NEW.series_tmdb_id
            OR OLD.status IS NOT NEW.status
            OR OLD.is_rewatching IS NOT NEW.is_rewatching
        )
        BEGIN
            INSERT INTO user_series_progress_dirty (user_id, series_tmdb_id, marked_at)
            SELECT NEW.user_id, NEW.series_tmdb_id, {now_expr}
            WHERE EXISTS (SELECT 1 FROM users WHERE id = NEW.user_id)
              AND EXISTS (SELECT 1 FROM tmdb_series WHERE tmdb_id = NEW.series_tmdb_id)
            ON CONFLICT(user_id, series_tmdb_id) DO UPDATE SET marked_at = excluded.marked_at;

            INSERT INTO user_series_progress_dirty (user_id, series_tmdb_id, marked_at)
            SELECT OLD.user_id, OLD.series_tmdb_id, {now_expr}
            WHERE (OLD.user_id IS NOT NEW.user_id OR OLD.series_tmdb_id IS NOT NEW.series_tmdb_id)
              AND EXISTS (SELECT 1 FROM users WHERE id = OLD.user_id)
              AND EXISTS (SELECT 1 FROM tmdb_series WHERE tmdb_id = OLD.series_tmdb_id)
            ON CONFLICT(user_id, series_tmdb_id) DO UPDATE SET marked_at = excluded.marked_at;
        END;
        """,
        f"""
        CREATE TRIGGER trg_ust_progress_dirty_del AFTER DELETE ON user_series_tracking
        WHEN {enabled_chk}
        BEGIN
            INSERT INTO user_series_progress_dirty (user_id, series_tmdb_id, marked_at)
            SELECT OLD.user_id, OLD.series_tmdb_id, {now_expr}
            WHERE EXISTS (SELECT 1 FROM users WHERE id = OLD.user_id)
              AND EXISTS (SELECT 1 FROM tmdb_series WHERE tmdb_id = OLD.series_tmdb_id)
            ON CONFLICT(user_id, series_tmdb_id) DO UPDATE SET marked_at = excluded.marked_at;
        END;
        """,
        # 2. tv_user_episode_logs
        f"""
        CREATE TRIGGER trg_ep_logs_progress_dirty_ins AFTER INSERT ON tv_user_episode_logs
        WHEN {enabled_chk}
        BEGIN
            INSERT INTO user_series_progress_dirty (user_id, series_tmdb_id, marked_at)
            SELECT NEW.user_id, e.series_tmdb_id, {now_expr}
            FROM tmdb_episodes e
            WHERE e.id = NEW.episode_id
              AND EXISTS (SELECT 1 FROM users WHERE id = NEW.user_id)
              AND EXISTS (SELECT 1 FROM tmdb_series WHERE tmdb_id = e.series_tmdb_id)
            ON CONFLICT(user_id, series_tmdb_id) DO UPDATE SET marked_at = excluded.marked_at;
        END;
        """,
        f"""
        CREATE TRIGGER trg_ep_logs_progress_dirty_upd AFTER UPDATE ON tv_user_episode_logs
        WHEN {enabled_chk} AND (
            OLD.user_id IS NOT NEW.user_id
            OR OLD.episode_id IS NOT NEW.episode_id
            OR OLD.watched_at IS NOT NEW.watched_at
            OR OLD.viewing_platform_id IS NOT NEW.viewing_platform_id
        )
        BEGIN
            INSERT INTO user_series_progress_dirty (user_id, series_tmdb_id, marked_at)
            SELECT NEW.user_id, e.series_tmdb_id, {now_expr}
            FROM tmdb_episodes e
            WHERE e.id = NEW.episode_id
              AND EXISTS (SELECT 1 FROM users WHERE id = NEW.user_id)
              AND EXISTS (SELECT 1 FROM tmdb_series WHERE tmdb_id = e.series_tmdb_id)
            ON CONFLICT(user_id, series_tmdb_id) DO UPDATE SET marked_at = excluded.marked_at;

            INSERT INTO user_series_progress_dirty (user_id, series_tmdb_id, marked_at)
            SELECT OLD.user_id, e.series_tmdb_id, {now_expr}
            FROM tmdb_episodes e
            WHERE (OLD.user_id IS NOT NEW.user_id OR OLD.episode_id IS NOT NEW.episode_id)
              AND e.id = OLD.episode_id
              AND EXISTS (SELECT 1 FROM users WHERE id = OLD.user_id)
              AND EXISTS (SELECT 1 FROM tmdb_series WHERE tmdb_id = e.series_tmdb_id)
            ON CONFLICT(user_id, series_tmdb_id) DO UPDATE SET marked_at = excluded.marked_at;
        END;
        """,
        f"""
        CREATE TRIGGER trg_ep_logs_progress_dirty_del AFTER DELETE ON tv_user_episode_logs
        WHEN {enabled_chk}
        BEGIN
            INSERT INTO user_series_progress_dirty (user_id, series_tmdb_id, marked_at)
            SELECT OLD.user_id, e.series_tmdb_id, {now_expr}
            FROM tmdb_episodes e
            WHERE e.id = OLD.episode_id
              AND EXISTS (SELECT 1 FROM users WHERE id = OLD.user_id)
              AND EXISTS (SELECT 1 FROM tmdb_series WHERE tmdb_id = e.series_tmdb_id)
            ON CONFLICT(user_id, series_tmdb_id) DO UPDATE SET marked_at = excluded.marked_at;
        END;
        """,
        # 3. tmdb_episodes
        f"""
        CREATE TRIGGER trg_tmdb_ep_progress_dirty_ins AFTER INSERT ON tmdb_episodes
        WHEN {enabled_chk}
        BEGIN
            INSERT INTO user_series_progress_dirty (user_id, series_tmdb_id, marked_at)
            SELECT ust.user_id, ust.series_tmdb_id, {now_expr}
            FROM user_series_tracking ust
            WHERE ust.series_tmdb_id = NEW.series_tmdb_id
              AND EXISTS (SELECT 1 FROM users WHERE id = ust.user_id)
              AND EXISTS (SELECT 1 FROM tmdb_series WHERE tmdb_id = ust.series_tmdb_id)
            ON CONFLICT(user_id, series_tmdb_id) DO UPDATE SET marked_at = excluded.marked_at;
        END;
        """,
        f"""
        CREATE TRIGGER trg_tmdb_ep_progress_dirty_upd AFTER UPDATE ON tmdb_episodes
        WHEN {enabled_chk} AND (
            OLD.series_tmdb_id IS NOT NEW.series_tmdb_id
            OR OLD.season_number IS NOT NEW.season_number
            OR OLD.episode_number IS NOT NEW.episode_number
            OR OLD.air_date IS NOT NEW.air_date
            OR OLD.runtime IS NOT NEW.runtime
        )
        BEGIN
            INSERT INTO user_series_progress_dirty (user_id, series_tmdb_id, marked_at)
            SELECT ust.user_id, ust.series_tmdb_id, {now_expr}
            FROM user_series_tracking ust
            WHERE ust.series_tmdb_id = NEW.series_tmdb_id
              AND EXISTS (SELECT 1 FROM users WHERE id = ust.user_id)
              AND EXISTS (SELECT 1 FROM tmdb_series WHERE tmdb_id = ust.series_tmdb_id)
            ON CONFLICT(user_id, series_tmdb_id) DO UPDATE SET marked_at = excluded.marked_at;

            INSERT INTO user_series_progress_dirty (user_id, series_tmdb_id, marked_at)
            SELECT ust.user_id, ust.series_tmdb_id, {now_expr}
            FROM user_series_tracking ust
            WHERE OLD.series_tmdb_id IS NOT NEW.series_tmdb_id
              AND ust.series_tmdb_id = OLD.series_tmdb_id
              AND EXISTS (SELECT 1 FROM users WHERE id = ust.user_id)
              AND EXISTS (SELECT 1 FROM tmdb_series WHERE tmdb_id = ust.series_tmdb_id)
            ON CONFLICT(user_id, series_tmdb_id) DO UPDATE SET marked_at = excluded.marked_at;
        END;
        """,
        f"""
        CREATE TRIGGER trg_tmdb_ep_progress_dirty_del AFTER DELETE ON tmdb_episodes
        WHEN {enabled_chk}
        BEGIN
            INSERT INTO user_series_progress_dirty (user_id, series_tmdb_id, marked_at)
            SELECT ust.user_id, ust.series_tmdb_id, {now_expr}
            FROM user_series_tracking ust
            WHERE ust.series_tmdb_id = OLD.series_tmdb_id
              AND EXISTS (SELECT 1 FROM users WHERE id = ust.user_id)
              AND EXISTS (SELECT 1 FROM tmdb_series WHERE tmdb_id = ust.series_tmdb_id)
            ON CONFLICT(user_id, series_tmdb_id) DO UPDATE SET marked_at = excluded.marked_at;
        END;
        """,
        # 4. tv_user_platforms (ONLY AFTER UPDATE)
        f"""
        CREATE TRIGGER trg_platforms_progress_dirty_upd AFTER UPDATE ON tv_user_platforms
        WHEN {enabled_chk} AND (OLD.name IS NOT NEW.name)
        BEGIN
            INSERT INTO user_series_progress_dirty (user_id, series_tmdb_id, marked_at)
            SELECT DISTINCT l.user_id, e.series_tmdb_id, {now_expr}
            FROM tv_user_episode_logs l
            JOIN tmdb_episodes e ON e.id = l.episode_id
            WHERE l.viewing_platform_id = NEW.id
              AND EXISTS (SELECT 1 FROM users WHERE id = l.user_id)
              AND EXISTS (SELECT 1 FROM tmdb_series WHERE tmdb_id = e.series_tmdb_id)
            ON CONFLICT(user_id, series_tmdb_id) DO UPDATE SET marked_at = excluded.marked_at;
        END;
        """,
    ])
    return stmts
