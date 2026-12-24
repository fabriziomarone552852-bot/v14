"""
Helper SQL (basati su OID) e prove di isolamento reali per i ruoli PostgreSQL 17 di produzione
(`vita_app`, `vita_readonly`, verifica `postgre` minuscolo e rotazione `"PostGre"`) — `v15.9.14`.
"""
from __future__ import annotations

from typing import Any

from sqlalchemy import text

from backend.scripts.setup_test_smart_helpers import (
    ADMIN_USER,
    PROD_DB,
    PROD_HOST,
    PROD_PORT,
    SQL_ROLE_ATTRS,
    TEST_DB,
    make_pg_engine,
    scrub_secrets,
)

APP_USER = "vita_app"
READONLY_USER = "vita_readonly"
UNUSED_LOWER_ROLE = "postgre"

# Trasferisce a `vita_app` esclusivamente gli oggetti utente nello schema `public` del DB corrente
# ("family-smart"), evitando `REASSIGN OWNED` globale che fallirebbe se "PostGre" e' il bootstrap superuser (oid=10).
PLPGSQL_TRANSFER_PUBLIC_OWNERSHIP = """
DO $$
DECLARE
    rec RECORD;
BEGIN
    ALTER SCHEMA public OWNER TO vita_app;

    -- 1. Tabelle ordinarie e partizionate (trasferisce automaticamente anche indici, trigger e sequenze owned-by)
    FOR rec IN
        SELECT c.relname
        FROM pg_catalog.pg_class c
        JOIN pg_catalog.pg_namespace n ON n.oid = c.relnamespace
        WHERE n.nspname = 'public'
          AND c.relkind IN ('r', 'p')
          AND pg_catalog.pg_get_userbyid(c.relowner) <> 'vita_app'
    LOOP
        EXECUTE format('ALTER TABLE public.%I OWNER TO vita_app', rec.relname);
    END LOOP;

    -- 2. Sequenze standalone residue
    FOR rec IN
        SELECT c.relname
        FROM pg_catalog.pg_class c
        JOIN pg_catalog.pg_namespace n ON n.oid = c.relnamespace
        WHERE n.nspname = 'public'
          AND c.relkind = 'S'
          AND pg_catalog.pg_get_userbyid(c.relowner) <> 'vita_app'
    LOOP
        EXECUTE format('ALTER SEQUENCE public.%I OWNER TO vita_app', rec.relname);
    END LOOP;

    -- 3. Viste e viste materializzate
    FOR rec IN
        SELECT c.relname, c.relkind
        FROM pg_catalog.pg_class c
        JOIN pg_catalog.pg_namespace n ON n.oid = c.relnamespace
        WHERE n.nspname = 'public'
          AND c.relkind IN ('v', 'm')
          AND pg_catalog.pg_get_userbyid(c.relowner) <> 'vita_app'
    LOOP
        IF rec.relkind = 'm' THEN
            EXECUTE format('ALTER MATERIALIZED VIEW public.%I OWNER TO vita_app', rec.relname);
        ELSE
            EXECUTE format('ALTER VIEW public.%I OWNER TO vita_app', rec.relname);
        END IF;
    END LOOP;

    -- 4. Funzioni e procedure utente nello schema public (es. funzioni trigger user_series_progress)
    FOR rec IN
        SELECT p.oid::regprocedure AS proc_sig, p.prokind
        FROM pg_catalog.pg_proc p
        JOIN pg_catalog.pg_namespace n ON n.oid = p.pronamespace
        WHERE n.nspname = 'public'
          AND pg_catalog.pg_get_userbyid(p.proowner) <> 'vita_app'
          AND NOT EXISTS (
              SELECT 1 FROM pg_catalog.pg_depend dep
              WHERE dep.classid = 'pg_proc'::regclass
                AND dep.objid = p.oid
                AND dep.deptype = 'e'
          )
    LOOP
        IF rec.prokind = 'p' THEN
            EXECUTE format('ALTER PROCEDURE %s OWNER TO vita_app', rec.proc_sig);
        ELSE
            EXECUTE format('ALTER FUNCTION %s OWNER TO vita_app', rec.proc_sig);
        END IF;
    END LOOP;

    -- 5. Tipi custom/enum standalone nello schema public (escludendo i row-type automatici delle tabelle)
    FOR rec IN
        SELECT t.typname
        FROM pg_catalog.pg_type t
        JOIN pg_catalog.pg_namespace n ON n.oid = t.typnamespace
        WHERE n.nspname = 'public'
          AND t.typtype IN ('e', 'd')
          AND pg_catalog.pg_get_userbyid(t.typowner) <> 'vita_app'
    LOOP
        EXECUTE format('ALTER TYPE public.%I OWNER TO vita_app', rec.typname);
    END LOOP;
END $$;
"""


def inspect_unused_lowercase_role(admin_password: str) -> dict[str, Any]:
    """Verifica in sola lettura se il ruolo `postgre` (minuscolo) esiste ed e' completamente inutilizzato."""
    pg_eng = make_pg_engine(username=ADMIN_USER, password=admin_password, database="postgres")
    try:
        with pg_eng.connect() as conn:
            conn.execute(text("SET TRANSACTION READ ONLY"))
            row = conn.execute(
                text("SELECT oid, rolcanlogin, rolsuper FROM pg_catalog.pg_roles WHERE rolname = :u"),
                {"u": UNUSED_LOWER_ROLE},
            ).one_or_none()
            if row is None:
                return {"exists": False}

            role_oid = int(row[0])
            active_conns = int(
                conn.execute(
                    text("SELECT COUNT(*) FROM pg_catalog.pg_stat_activity WHERE usename = :u"),
                    {"u": UNUSED_LOWER_ROLE},
                ).scalar_one()
            )
            memberships = int(
                conn.execute(
                    text(
                        "SELECT COUNT(*) FROM pg_catalog.pg_auth_members "
                        "WHERE roleid = :oid OR member = :oid"
                    ),
                    {"oid": role_oid},
                ).scalar_one()
            )
            owned_dbs = int(
                conn.execute(
                    text("SELECT COUNT(*) FROM pg_catalog.pg_database WHERE datdba = :oid"),
                    {"oid": role_oid},
                ).scalar_one()
            )
            dbs = [
                str(r[0])
                for r in conn.execute(
                    text("SELECT datname FROM pg_catalog.pg_database WHERE datallowconn AND NOT datistemplate")
                ).fetchall()
            ]
    finally:
        pg_eng.dispose()

    owned_objects_by_db: dict[str, int] = {}
    for db_name in dbs:
        db_eng = make_pg_engine(username=ADMIN_USER, password=admin_password, database=db_name)
        try:
            with db_eng.connect() as dconn:
                dconn.execute(text("SET TRANSACTION READ ONLY"))
                cnt = int(
                    dconn.execute(
                        text(
                            "SELECT "
                            "(SELECT COUNT(*) FROM pg_catalog.pg_class WHERE relowner = :oid) + "
                            "(SELECT COUNT(*) FROM pg_catalog.pg_proc WHERE proowner = :oid) + "
                            "(SELECT COUNT(*) FROM pg_catalog.pg_namespace WHERE nspowner = :oid)"
                        ),
                        {"oid": role_oid},
                    ).scalar_one()
                )
                if cnt > 0:
                    owned_objects_by_db[db_name] = cnt
        finally:
            db_eng.dispose()

    return {
        "exists": True,
        "can_login": bool(row[1]),
        "is_super": bool(row[2]),
        "active_connections": active_conns,
        "memberships": memberships,
        "owned_databases": owned_dbs,
        "owned_objects_by_db": owned_objects_by_db,
        "is_completely_unused": (
            active_conns == 0 and memberships == 0 and owned_dbs == 0 and not owned_objects_by_db
        ),
    }


def run_prod_roles_live_probes(
    *,
    app_password: str,
    readonly_password: str,
    secrets: list[str],
) -> list[str]:
    """Esegue prove reali di funzionamento e isolamento per `vita_app` e `vita_readonly`."""
    evidence: list[str] = []

    # 1) vita_app su family-smart: non-superuser, owner completo di public, lettura e transazione rollbackata OK
    app_prod_eng = make_pg_engine(username=APP_USER, password=app_password, database=PROD_DB)
    try:
        with app_prod_eng.connect() as conn:
            attrs = conn.execute(text(SQL_ROLE_ATTRS), {"u": APP_USER}).one()
            if tuple(attrs) != (False, False, False, False, True, False, False):
                raise RuntimeError(f"Attributi inattesi per {APP_USER}: {tuple(attrs)}")
            unowned = conn.execute(
                text(
                    "SELECT c.relname, pg_catalog.pg_get_userbyid(c.relowner) "
                    "FROM pg_catalog.pg_class c "
                    "JOIN pg_catalog.pg_namespace n ON n.oid = c.relnamespace "
                    "WHERE n.nspname = 'public' AND c.relkind IN ('r','p','S','v','m') "
                    "AND pg_catalog.pg_get_userbyid(c.relowner) <> :u"
                ),
                {"u": APP_USER},
            ).fetchall()
            if unowned:
                raise RuntimeError(f"Oggetti in public non di proprieta' {APP_USER}: {unowned}")

            users_cnt = int(conn.execute(text("SELECT COUNT(*) FROM public.users")).scalar_one())
            tx = conn.begin()
            try:
                conn.execute(
                    text(
                        "INSERT INTO public.config (key, value) VALUES ('__v15_9_14_probe__', 'ok') "
                        "ON CONFLICT (key) DO NOTHING"
                    )
                )
            finally:
                tx.rollback()
            evidence.append(
                f"{APP_USER} -> '{PROD_DB}': LOGIN/SELECT/WRITE(rollback) OK "
                f"(users={users_cnt}, SUPERUSER=False, 0 oggetti public non posseduti)"
            )
    finally:
        app_prod_eng.dispose()

    # 2) vita_app su test-smart: connessione deve essere NEGATA
    app_test_eng = make_pg_engine(username=APP_USER, password=app_password, database=TEST_DB)
    try:
        try:
            with app_test_eng.connect() as conn:
                conn.execute(text("SELECT 1"))
            raise RuntimeError(f"ERRORE ISOLAMENTO: {APP_USER} si e' connesso a '{TEST_DB}'!")
        except RuntimeError:
            raise
        except Exception as exc:
            msg = scrub_secrets(str(exc).splitlines()[0], secrets)
            if "permission denied for database" not in msg.lower():
                raise RuntimeError(f"Errore inatteso connessione {APP_USER} -> '{TEST_DB}': {msg}") from exc
            evidence.append(f"{APP_USER} -> '{TEST_DB}': BLOCCATO ({msg})")
    finally:
        app_test_eng.dispose()

    # 3) vita_readonly su family-smart: SELECT OK, scritture e DDL BLOCCATE
    ro_prod_eng = make_pg_engine(username=READONLY_USER, password=readonly_password, database=PROD_DB)
    try:
        with ro_prod_eng.connect() as conn:
            u_cnt = int(conn.execute(text("SELECT COUNT(*) FROM public.users")).scalar_one())
            evidence.append(f"{READONLY_USER} -> '{PROD_DB}' SELECT: OK (users={u_cnt})")

            for label, stmt in (
                ("DELETE", "DELETE FROM public.config WHERE 1 = 0"),
                ("DDL", "CREATE TABLE public._ro_forbidden (id INT)"),
            ):
                tx = conn.begin()
                try:
                    conn.execute(text(stmt))
                    tx.rollback()
                    raise RuntimeError(f"ERRORE SICUREZZA: {READONLY_USER} ha eseguito {label} su '{PROD_DB}'!")
                except RuntimeError:
                    raise
                except Exception as exc:
                    tx.rollback()
                    msg = scrub_secrets(str(exc).splitlines()[0], secrets)
                    evidence.append(f"{READONLY_USER} -> '{PROD_DB}' {label}: BLOCCATO ({msg})")
    finally:
        ro_prod_eng.dispose()

    # 4) vita_readonly su test-smart: connessione deve essere NEGATA
    ro_test_eng = make_pg_engine(username=READONLY_USER, password=readonly_password, database=TEST_DB)
    try:
        try:
            with ro_test_eng.connect() as conn:
                conn.execute(text("SELECT 1"))
            raise RuntimeError(f"ERRORE ISOLAMENTO: {READONLY_USER} si e' connesso a '{TEST_DB}'!")
        except RuntimeError:
            raise
        except Exception as exc:
            msg = scrub_secrets(str(exc).splitlines()[0], secrets)
            if "permission denied for database" not in msg.lower():
                raise RuntimeError(f"Errore inatteso connessione {READONLY_USER} -> '{TEST_DB}': {msg}") from exc
            evidence.append(f"{READONLY_USER} -> '{TEST_DB}': BLOCCATO ({msg})")
    finally:
        ro_test_eng.dispose()

    return evidence


__all__ = [
    "ADMIN_USER",
    "APP_USER",
    "PLPGSQL_TRANSFER_PUBLIC_OWNERSHIP",
    "PROD_DB",
    "PROD_HOST",
    "PROD_PORT",
    "READONLY_USER",
    "TEST_DB",
    "UNUSED_LOWER_ROLE",
    "inspect_unused_lowercase_role",
    "run_prod_roles_live_probes",
]
