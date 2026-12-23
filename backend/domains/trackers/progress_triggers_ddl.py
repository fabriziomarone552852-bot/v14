"""
DDL dialetto-consapevole (PostgreSQL 17 + SQLite 3) per i trigger minimali di Dirty Marking
su `user_series_progress_dirty` e controlli d'emergenza (`DISABLE/ENABLE TRIGGER` + GUC).

Garanzie:
1. Ogni funzione trigger esegue SOLO `INSERT INTO user_series_progress_dirty ... ON CONFLICT`.
2. Interruttore d'emergenza istantaneo in RAM (`current_setting('vita.progress_triggers_enabled', true)`)
   senza alcuna lettura di tabella, piu' supporto `ALTER TABLE ... DISABLE/ENABLE TRIGGER`.
3. `IS DISTINCT FROM` sulle sole colonne rilevanti (`0` dirty su sync TMDB invariata).
4. Sugli spostamenti (`UPDATE` di `user_id`/`episode_id`/`series_tmdb_id`) marca SIA vecchia SIA nuova coppia.
5. Nessun `BEFORE DELETE` ridondante su `tv_user_platforms` (`ON DELETE SET NULL` attiva `AFTER UPDATE` su log).
"""
from __future__ import annotations

from typing import Any

from sqlalchemy import Connection, text

from backend.domains.trackers.progress_triggers_sqlite import (
    sqlite_progress_dirty_ddl_statements,
)

PROGRESS_DIRTY_TRIGGERS: tuple[tuple[str, str, str], ...] = (
    ("user_series_tracking", "trg_ust_progress_dirty_ins", "fn_ust_progress_dirty_ins"),
    ("user_series_tracking", "trg_ust_progress_dirty_upd", "fn_ust_progress_dirty_upd"),
    ("user_series_tracking", "trg_ust_progress_dirty_del", "fn_ust_progress_dirty_del"),
    ("tv_user_episode_logs", "trg_ep_logs_progress_dirty_ins", "fn_ep_logs_progress_dirty_ins"),
    ("tv_user_episode_logs", "trg_ep_logs_progress_dirty_upd", "fn_ep_logs_progress_dirty_upd"),
    ("tv_user_episode_logs", "trg_ep_logs_progress_dirty_del", "fn_ep_logs_progress_dirty_del"),
    ("tmdb_episodes", "trg_tmdb_ep_progress_dirty_ins", "fn_tmdb_ep_progress_dirty_ins"),
    ("tmdb_episodes", "trg_tmdb_ep_progress_dirty_upd", "fn_tmdb_ep_progress_dirty_upd"),
    ("tmdb_episodes", "trg_tmdb_ep_progress_dirty_del", "fn_tmdb_ep_progress_dirty_del"),
    ("tv_user_platforms", "trg_platforms_progress_dirty_upd", "fn_platforms_progress_dirty_upd"),
)

_PG_GUARD = """
    IF COALESCE(current_setting('vita.progress_triggers_enabled', true), 'on') = 'off' THEN
        RETURN NULL;
    END IF;
"""

_PG_UPSERT_TAIL = """
    WHERE EXISTS (SELECT 1 FROM public.users u WHERE u.id = pairs.uid)
      AND EXISTS (SELECT 1 FROM public.tmdb_series ts WHERE ts.tmdb_id = pairs.sid)
    ON CONFLICT (user_id, series_tmdb_id) DO UPDATE
        SET marked_at = EXCLUDED.marked_at;
    RETURN NULL;
"""


def _postgresql_ddl_statements() -> list[str]:
    stmts: list[str] = [
        f"DROP TRIGGER IF EXISTS {trg} ON public.{tbl};"
        for tbl, trg, _fn in PROGRESS_DIRTY_TRIGGERS
    ]

    # 1. user_series_tracking (INSERT / UPDATE / DELETE)
    stmts.extend([
        f"""
        CREATE OR REPLACE FUNCTION public.fn_ust_progress_dirty_ins() RETURNS trigger LANGUAGE plpgsql AS $$
        DECLARE
            v_now timestamptz := clock_timestamp();
        BEGIN
            {_PG_GUARD}
            INSERT INTO public.user_series_progress_dirty (user_id, series_tmdb_id, marked_at)
            SELECT DISTINCT pairs.uid, pairs.sid, v_now
            FROM (SELECT n.user_id AS uid, n.series_tmdb_id AS sid FROM new_rows n) pairs
            {_PG_UPSERT_TAIL}
        END; $$;
        """,
        f"""
        CREATE OR REPLACE FUNCTION public.fn_ust_progress_dirty_upd() RETURNS trigger LANGUAGE plpgsql AS $$
        DECLARE
            v_now timestamptz := clock_timestamp();
        BEGIN
            {_PG_GUARD}
            INSERT INTO public.user_series_progress_dirty (user_id, series_tmdb_id, marked_at)
            SELECT DISTINCT pairs.uid, pairs.sid, v_now
            FROM (
                SELECT n.user_id AS uid, n.series_tmdb_id AS sid
                FROM old_rows o JOIN new_rows n ON n.id = o.id
                WHERE o.user_id IS DISTINCT FROM n.user_id
                   OR o.series_tmdb_id IS DISTINCT FROM n.series_tmdb_id
                   OR o.status IS DISTINCT FROM n.status
                   OR o.is_rewatching IS DISTINCT FROM n.is_rewatching
                UNION
                SELECT o.user_id AS uid, o.series_tmdb_id AS sid
                FROM old_rows o JOIN new_rows n ON n.id = o.id
                WHERE o.user_id IS DISTINCT FROM n.user_id
                   OR o.series_tmdb_id IS DISTINCT FROM n.series_tmdb_id
            ) pairs
            {_PG_UPSERT_TAIL}
        END; $$;
        """,
        f"""
        CREATE OR REPLACE FUNCTION public.fn_ust_progress_dirty_del() RETURNS trigger LANGUAGE plpgsql AS $$
        DECLARE
            v_now timestamptz := clock_timestamp();
        BEGIN
            {_PG_GUARD}
            INSERT INTO public.user_series_progress_dirty (user_id, series_tmdb_id, marked_at)
            SELECT DISTINCT pairs.uid, pairs.sid, v_now
            FROM (SELECT o.user_id AS uid, o.series_tmdb_id AS sid FROM old_rows o) pairs
            {_PG_UPSERT_TAIL}
        END; $$;
        """,
        "CREATE TRIGGER trg_ust_progress_dirty_ins AFTER INSERT ON public.user_series_tracking REFERENCING NEW TABLE AS new_rows FOR EACH STATEMENT EXECUTE FUNCTION public.fn_ust_progress_dirty_ins();",
        "CREATE TRIGGER trg_ust_progress_dirty_upd AFTER UPDATE ON public.user_series_tracking REFERENCING OLD TABLE AS old_rows NEW TABLE AS new_rows FOR EACH STATEMENT EXECUTE FUNCTION public.fn_ust_progress_dirty_upd();",
        "CREATE TRIGGER trg_ust_progress_dirty_del AFTER DELETE ON public.user_series_tracking REFERENCING OLD TABLE AS old_rows FOR EACH STATEMENT EXECUTE FUNCTION public.fn_ust_progress_dirty_del();",
    ])

    # 2. tv_user_episode_logs (INSERT / UPDATE / DELETE)
    stmts.extend([
        f"""
        CREATE OR REPLACE FUNCTION public.fn_ep_logs_progress_dirty_ins() RETURNS trigger LANGUAGE plpgsql AS $$
        DECLARE
            v_now timestamptz := clock_timestamp();
        BEGIN
            {_PG_GUARD}
            INSERT INTO public.user_series_progress_dirty (user_id, series_tmdb_id, marked_at)
            SELECT DISTINCT pairs.uid, pairs.sid, v_now
            FROM (
                SELECT n.user_id AS uid, e.series_tmdb_id AS sid
                FROM new_rows n JOIN public.tmdb_episodes e ON e.id = n.episode_id
            ) pairs
            {_PG_UPSERT_TAIL}
        END; $$;
        """,
        f"""
        CREATE OR REPLACE FUNCTION public.fn_ep_logs_progress_dirty_upd() RETURNS trigger LANGUAGE plpgsql AS $$
        DECLARE
            v_now timestamptz := clock_timestamp();
        BEGIN
            {_PG_GUARD}
            INSERT INTO public.user_series_progress_dirty (user_id, series_tmdb_id, marked_at)
            SELECT DISTINCT pairs.uid, pairs.sid, v_now
            FROM (
                SELECT raw_p.uid, e.series_tmdb_id AS sid
                FROM (
                    SELECT n.user_id AS uid, n.episode_id AS eid
                    FROM old_rows o JOIN new_rows n ON n.id = o.id
                    WHERE o.user_id IS DISTINCT FROM n.user_id
                       OR o.episode_id IS DISTINCT FROM n.episode_id
                       OR o.watched_at IS DISTINCT FROM n.watched_at
                       OR o.viewing_platform_id IS DISTINCT FROM n.viewing_platform_id
                    UNION
                    SELECT o.user_id AS uid, o.episode_id AS eid
                    FROM old_rows o JOIN new_rows n ON n.id = o.id
                    WHERE o.user_id IS DISTINCT FROM n.user_id
                       OR o.episode_id IS DISTINCT FROM n.episode_id
                ) raw_p
                JOIN public.tmdb_episodes e ON e.id = raw_p.eid
            ) pairs
            {_PG_UPSERT_TAIL}
        END; $$;
        """,
        f"""
        CREATE OR REPLACE FUNCTION public.fn_ep_logs_progress_dirty_del() RETURNS trigger LANGUAGE plpgsql AS $$
        DECLARE
            v_now timestamptz := clock_timestamp();
        BEGIN
            {_PG_GUARD}
            INSERT INTO public.user_series_progress_dirty (user_id, series_tmdb_id, marked_at)
            SELECT DISTINCT pairs.uid, pairs.sid, v_now
            FROM (
                SELECT o.user_id AS uid, e.series_tmdb_id AS sid
                FROM old_rows o JOIN public.tmdb_episodes e ON e.id = o.episode_id
            ) pairs
            {_PG_UPSERT_TAIL}
        END; $$;
        """,
        "CREATE TRIGGER trg_ep_logs_progress_dirty_ins AFTER INSERT ON public.tv_user_episode_logs REFERENCING NEW TABLE AS new_rows FOR EACH STATEMENT EXECUTE FUNCTION public.fn_ep_logs_progress_dirty_ins();",
        "CREATE TRIGGER trg_ep_logs_progress_dirty_upd AFTER UPDATE ON public.tv_user_episode_logs REFERENCING OLD TABLE AS old_rows NEW TABLE AS new_rows FOR EACH STATEMENT EXECUTE FUNCTION public.fn_ep_logs_progress_dirty_upd();",
        "CREATE TRIGGER trg_ep_logs_progress_dirty_del AFTER DELETE ON public.tv_user_episode_logs REFERENCING OLD TABLE AS old_rows FOR EACH STATEMENT EXECUTE FUNCTION public.fn_ep_logs_progress_dirty_del();",
    ])

    # 3. tmdb_episodes (INSERT / UPDATE / DELETE)
    stmts.extend([
        f"""
        CREATE OR REPLACE FUNCTION public.fn_tmdb_ep_progress_dirty_ins() RETURNS trigger LANGUAGE plpgsql AS $$
        DECLARE
            v_now timestamptz := clock_timestamp();
        BEGIN
            {_PG_GUARD}
            INSERT INTO public.user_series_progress_dirty (user_id, series_tmdb_id, marked_at)
            SELECT DISTINCT pairs.uid, pairs.sid, v_now
            FROM (
                SELECT ust.user_id AS uid, ust.series_tmdb_id AS sid
                FROM (SELECT DISTINCT series_tmdb_id FROM new_rows) s
                JOIN public.user_series_tracking ust ON ust.series_tmdb_id = s.series_tmdb_id
            ) pairs
            {_PG_UPSERT_TAIL}
        END; $$;
        """,
        f"""
        CREATE OR REPLACE FUNCTION public.fn_tmdb_ep_progress_dirty_upd() RETURNS trigger LANGUAGE plpgsql AS $$
        DECLARE
            v_now timestamptz := clock_timestamp();
        BEGIN
            {_PG_GUARD}
            INSERT INTO public.user_series_progress_dirty (user_id, series_tmdb_id, marked_at)
            SELECT DISTINCT pairs.uid, pairs.sid, v_now
            FROM (
                SELECT ust.user_id AS uid, ust.series_tmdb_id AS sid
                FROM (
                    SELECT n.series_tmdb_id AS sid
                    FROM old_rows o JOIN new_rows n ON n.id = o.id
                    WHERE o.series_tmdb_id IS DISTINCT FROM n.series_tmdb_id
                       OR o.season_number IS DISTINCT FROM n.season_number
                       OR o.episode_number IS DISTINCT FROM n.episode_number
                       OR o.air_date IS DISTINCT FROM n.air_date
                       OR o.runtime IS DISTINCT FROM n.runtime
                    UNION
                    SELECT o.series_tmdb_id AS sid
                    FROM old_rows o JOIN new_rows n ON n.id = o.id
                    WHERE o.series_tmdb_id IS DISTINCT FROM n.series_tmdb_id
                ) s
                JOIN public.user_series_tracking ust ON ust.series_tmdb_id = s.sid
            ) pairs
            {_PG_UPSERT_TAIL}
        END; $$;
        """,
        f"""
        CREATE OR REPLACE FUNCTION public.fn_tmdb_ep_progress_dirty_del() RETURNS trigger LANGUAGE plpgsql AS $$
        DECLARE
            v_now timestamptz := clock_timestamp();
        BEGIN
            {_PG_GUARD}
            INSERT INTO public.user_series_progress_dirty (user_id, series_tmdb_id, marked_at)
            SELECT DISTINCT pairs.uid, pairs.sid, v_now
            FROM (
                SELECT ust.user_id AS uid, ust.series_tmdb_id AS sid
                FROM (SELECT DISTINCT series_tmdb_id FROM old_rows) s
                JOIN public.user_series_tracking ust ON ust.series_tmdb_id = s.series_tmdb_id
            ) pairs
            {_PG_UPSERT_TAIL}
        END; $$;
        """,
        "CREATE TRIGGER trg_tmdb_ep_progress_dirty_ins AFTER INSERT ON public.tmdb_episodes REFERENCING NEW TABLE AS new_rows FOR EACH STATEMENT EXECUTE FUNCTION public.fn_tmdb_ep_progress_dirty_ins();",
        "CREATE TRIGGER trg_tmdb_ep_progress_dirty_upd AFTER UPDATE ON public.tmdb_episodes REFERENCING OLD TABLE AS old_rows NEW TABLE AS new_rows FOR EACH STATEMENT EXECUTE FUNCTION public.fn_tmdb_ep_progress_dirty_upd();",
        "CREATE TRIGGER trg_tmdb_ep_progress_dirty_del AFTER DELETE ON public.tmdb_episodes REFERENCING OLD TABLE AS old_rows FOR EACH STATEMENT EXECUTE FUNCTION public.fn_tmdb_ep_progress_dirty_del();",
    ])

    # 4. tv_user_platforms (ONLY AFTER UPDATE — ON DELETE SET NULL already fires tv_user_episode_logs AFTER UPDATE)
    stmts.extend([
        f"""
        CREATE OR REPLACE FUNCTION public.fn_platforms_progress_dirty_upd() RETURNS trigger LANGUAGE plpgsql AS $$
        DECLARE
            v_now timestamptz := clock_timestamp();
        BEGIN
            {_PG_GUARD}
            INSERT INTO public.user_series_progress_dirty (user_id, series_tmdb_id, marked_at)
            SELECT DISTINCT pairs.uid, pairs.sid, v_now
            FROM (
                SELECT l.user_id AS uid, e.series_tmdb_id AS sid
                FROM old_rows o
                JOIN new_rows n ON n.id = o.id
                JOIN public.tv_user_episode_logs l ON l.viewing_platform_id = n.id
                JOIN public.tmdb_episodes e ON e.id = l.episode_id
                WHERE o.name IS DISTINCT FROM n.name
            ) pairs
            {_PG_UPSERT_TAIL}
        END; $$;
        """,
        "CREATE TRIGGER trg_platforms_progress_dirty_upd AFTER UPDATE ON public.tv_user_platforms REFERENCING OLD TABLE AS old_rows NEW TABLE AS new_rows FOR EACH STATEMENT EXECUTE FUNCTION public.fn_platforms_progress_dirty_upd();",
    ])
    return stmts


def install_progress_dirty_triggers(conn: Connection) -> None:
    stmts = (
        _postgresql_ddl_statements()
        if conn.dialect.name == "postgresql"
        else sqlite_progress_dirty_ddl_statements(PROGRESS_DIRTY_TRIGGERS)
    )
    for stmt in stmts:
        conn.exec_driver_sql(stmt)


def drop_progress_dirty_triggers(conn: Connection) -> None:
    if conn.dialect.name == "postgresql":
        for tbl, trg, fn in PROGRESS_DIRTY_TRIGGERS:
            conn.exec_driver_sql(f"DROP TRIGGER IF EXISTS {trg} ON public.{tbl};")
            conn.exec_driver_sql(f"DROP FUNCTION IF EXISTS public.{fn}();")
    else:
        for _tbl, trg, _fn in PROGRESS_DIRTY_TRIGGERS:
            conn.exec_driver_sql(f"DROP TRIGGER IF EXISTS {trg};")


def set_progress_triggers_enabled(conn: Connection, *, enabled: bool, mark_all_dirty_on_enable: bool = True) -> None:
    if conn.dialect.name == "postgresql":
        action = "ENABLE" if enabled else "DISABLE"
        for tbl, trg, _fn in PROGRESS_DIRTY_TRIGGERS:
            conn.exec_driver_sql(f"ALTER TABLE public.{tbl} {action} TRIGGER {trg};")
        if enabled and mark_all_dirty_on_enable:
            conn.exec_driver_sql(
                """
                INSERT INTO public.user_series_progress_dirty (user_id, series_tmdb_id, marked_at)
                SELECT user_id, series_tmdb_id, clock_timestamp()
                FROM public.user_series_tracking
                ON CONFLICT (user_id, series_tmdb_id) DO UPDATE SET marked_at = EXCLUDED.marked_at;
                """
            )
    else:
        conn.execute(
            text("UPDATE _sqlite_progress_triggers_ctl SET enabled = :v WHERE id = 1"),
            {"v": 1 if enabled else 0},
        )
        if enabled and mark_all_dirty_on_enable:
            conn.exec_driver_sql(
                """
                INSERT INTO user_series_progress_dirty (user_id, series_tmdb_id, marked_at)
                SELECT user_id, series_tmdb_id, STRFTIME('%Y-%m-%d %H:%M:%f+00:00', 'now')
                FROM user_series_tracking
                ON CONFLICT(user_id, series_tmdb_id) DO UPDATE SET marked_at = excluded.marked_at;
                """
            )


def get_triggers_health_status(conn: Connection) -> dict[str, Any]:
    expected_names = [trg for _tbl, trg, _fn in PROGRESS_DIRTY_TRIGGERS]
    total = len(expected_names)
    if conn.dialect.name == "postgresql":
        rows = conn.execute(
            text(
                """
                SELECT tg.tgname, tg.tgenabled
                FROM pg_catalog.pg_trigger tg
                JOIN pg_catalog.pg_class c ON c.oid = tg.tgrelid
                JOIN pg_catalog.pg_namespace n ON n.oid = c.relnamespace
                WHERE n.nspname = 'public'
                  AND NOT tg.tgisinternal
                  AND tg.tgname = ANY(:names)
                """
            ),
            {"names": expected_names},
        ).fetchall()
        enabled_count = sum(1 for _name, state in rows if str(state) != "D")
        installed_count = len(rows)
    else:
        rows = conn.execute(text("SELECT name FROM sqlite_master WHERE type = 'trigger'")).fetchall()
        installed_set = {str(r[0]) for r in rows}
        installed_count = sum(1 for n in expected_names if n in installed_set)
        ctl = conn.execute(
            text("SELECT name FROM sqlite_master WHERE type = 'table' AND name = '_sqlite_progress_triggers_ctl'")
        ).first()
        is_on = True
        if ctl is not None:
            is_on = bool(conn.execute(text("SELECT enabled FROM _sqlite_progress_triggers_ctl WHERE id = 1")).scalar())
        enabled_count = installed_count if is_on else 0

    return {
        "total_expected": total,
        "installed_count": installed_count,
        "enabled_count": enabled_count,
        "all_enabled": installed_count == total and enabled_count == total,
    }
