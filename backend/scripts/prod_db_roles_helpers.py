"""
Helper SQL (basati su OID, senza placeholder `%` di psycopg) e prove di isolamento reali
per i ruoli PostgreSQL 17 di produzione (`vita_app`, `vita_readonly`, verifica `postgre`
minuscolo e rotazione `"PostGre"`) — `v15.9.14`.
"""
from __future__ import annotations

from typing import Any

from sqlalchemy import text
from sqlalchemy.engine import Connection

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


def exec_raw_sql(conn: Connection, sql: str) -> None:
    """
    Esegue uno statement DDL/SQL grezzo direttamente sul cursore DBAPI psycopg **senza passare
    l'argomento `params`**.

    Motivo critico: in SQLAlchemy + `psycopg` v3, `conn.exec_driver_sql(sql)` passa `()` come
    parametri al cursore e attiva il parser dei placeholder di psycopg (`%s`, `%b`, `%t`),
    che solleva `ProgrammingError: only '%s', '%b', '%t' are allowed as placeholders` se la
    stringa SQL contiene un carattere `%` (es. dentro `format('%I')` o dentro una password quotata!).
    Chiamando `cur.execute(sql)` con un solo argomento, psycopg invia la query pura senza parsing `%`.
    """
    dbapi_conn = conn.connection.dbapi_connection
    assert dbapi_conn is not None, "Connessione DBAPI non disponibile"
    cur = dbapi_conn.cursor()
    try:
        cur.execute(sql)
    finally:
        cur.close()


def transfer_public_ownership_to_app_role(
    pconn: Connection,
    target_role: str = APP_USER,
) -> dict[str, int]:
    """
    Trasferisce in modo idempotente a `target_role` esclusivamente gli oggetti utente nello schema
    `public` del DB corrente (`"family-smart"`), interrogando `pg_catalog` via OID/quote_ident
    ed eseguendo singoli `ALTER ... OWNER TO` tramite `exec_raw_sql` (zero `DO $$`, zero `%I`).
    """
    counts = {
        "schema": 0,
        "tables": 0,
        "sequences": 0,
        "views": 0,
        "routines": 0,
        "types": 0,
    }
    q_role = str(pconn.execute(text("SELECT pg_catalog.quote_ident(:r)"), {"r": target_role}).scalar_one())

    # 0. Schema public
    schema_owner = pconn.execute(
        text(
            "SELECT pg_catalog.pg_get_userbyid(nspowner) "
            "FROM pg_catalog.pg_namespace WHERE nspname = 'public'"
        )
    ).scalar_one()
    if schema_owner != target_role:
        exec_raw_sql(pconn, f"ALTER SCHEMA public OWNER TO {q_role}")
        counts["schema"] = 1

    # 1. Tabelle ordinarie e partizionate (trasferisce automaticamente anche indici, trigger e sequenze owned-by)
    tbl_rows = pconn.execute(
        text(
            "SELECT pg_catalog.quote_ident(c.relname) "
            "FROM pg_catalog.pg_class c "
            "JOIN pg_catalog.pg_namespace n ON n.oid = c.relnamespace "
            "WHERE n.nspname = 'public' "
            "  AND c.relkind IN ('r', 'p') "
            "  AND pg_catalog.pg_get_userbyid(c.relowner) <> :r "
            "ORDER BY c.relname"
        ),
        {"r": target_role},
    ).fetchall()
    for (q_tbl,) in tbl_rows:
        exec_raw_sql(pconn, f"ALTER TABLE public.{q_tbl} OWNER TO {q_role}")
        counts["tables"] += 1

    # 2. Sequenze standalone residue (non gia' trasferite con la tabella proprietaria)
    seq_rows = pconn.execute(
        text(
            "SELECT pg_catalog.quote_ident(c.relname) "
            "FROM pg_catalog.pg_class c "
            "JOIN pg_catalog.pg_namespace n ON n.oid = c.relnamespace "
            "WHERE n.nspname = 'public' "
            "  AND c.relkind = 'S' "
            "  AND pg_catalog.pg_get_userbyid(c.relowner) <> :r "
            "ORDER BY c.relname"
        ),
        {"r": target_role},
    ).fetchall()
    for (q_seq,) in seq_rows:
        exec_raw_sql(pconn, f"ALTER SEQUENCE public.{q_seq} OWNER TO {q_role}")
        counts["sequences"] += 1

    # 3. Viste e viste materializzate
    view_rows = pconn.execute(
        text(
            "SELECT pg_catalog.quote_ident(c.relname), c.relkind "
            "FROM pg_catalog.pg_class c "
            "JOIN pg_catalog.pg_namespace n ON n.oid = c.relnamespace "
            "WHERE n.nspname = 'public' "
            "  AND c.relkind IN ('v', 'm') "
            "  AND pg_catalog.pg_get_userbyid(c.relowner) <> :r "
            "ORDER BY c.relname"
        ),
        {"r": target_role},
    ).fetchall()
    for q_view, relkind in view_rows:
        kind_kw = "MATERIALIZED VIEW" if relkind == "m" else "VIEW"
        exec_raw_sql(pconn, f"ALTER {kind_kw} public.{q_view} OWNER TO {q_role}")
        counts["views"] += 1

    # 4. Funzioni e procedure utente nello schema public (escluse funzioni appartenenti a estensioni)
    proc_rows = pconn.execute(
        text(
            "SELECT p.oid::regprocedure::text, p.prokind "
            "FROM pg_catalog.pg_proc p "
            "JOIN pg_catalog.pg_namespace n ON n.oid = p.pronamespace "
            "WHERE n.nspname = 'public' "
            "  AND pg_catalog.pg_get_userbyid(p.proowner) <> :r "
            "  AND NOT EXISTS ("
            "      SELECT 1 FROM pg_catalog.pg_depend dep "
            "      WHERE dep.classid = 'pg_proc'::regclass "
            "        AND dep.objid = p.oid "
            "        AND dep.deptype = 'e'"
            "  ) "
            "ORDER BY 1"
        ),
        {"r": target_role},
    ).fetchall()
    for proc_sig, prokind in proc_rows:
        routine_kw = "PROCEDURE" if prokind == "p" else "FUNCTION"
        exec_raw_sql(pconn, f"ALTER {routine_kw} {proc_sig} OWNER TO {q_role}")
        counts["routines"] += 1

    # 5. Tipi custom/enum/domain standalone nello schema public
    type_rows = pconn.execute(
        text(
            "SELECT pg_catalog.quote_ident(t.typname) "
            "FROM pg_catalog.pg_type t "
            "JOIN pg_catalog.pg_namespace n ON n.oid = t.typnamespace "
            "WHERE n.nspname = 'public' "
            "  AND t.typtype IN ('e', 'd') "
            "  AND pg_catalog.pg_get_userbyid(t.typowner) <> :r "
            "ORDER BY t.typname"
        ),
        {"r": target_role},
    ).fetchall()
    for (q_typ,) in type_rows:
        exec_raw_sql(pconn, f"ALTER TYPE public.{q_typ} OWNER TO {q_role}")
        counts["types"] += 1

    return counts


def inspect_unused_lowercase_role(admin_password: str) -> dict[str, Any]:
    """Verifica in sola lettura se il ruolo `postgre` (minuscolo) esiste ed e' completamente inutilizzato."""
    pg_eng = make_pg_engine(username=ADMIN_USER, password=admin_password, database="postgres")
    try:
        with pg_eng.connect() as conn:
            exec_raw_sql(conn, "SET TRANSACTION READ ONLY")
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
                exec_raw_sql(dconn, "SET TRANSACTION READ ONLY")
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
            unowned_cls = conn.execute(
                text(
                    "SELECT c.relname, pg_catalog.pg_get_userbyid(c.relowner) "
                    "FROM pg_catalog.pg_class c "
                    "JOIN pg_catalog.pg_namespace n ON n.oid = c.relnamespace "
                    "WHERE n.nspname = 'public' AND c.relkind IN ('r','p','S','v','m') "
                    "AND pg_catalog.pg_get_userbyid(c.relowner) <> :u"
                ),
                {"u": APP_USER},
            ).fetchall()
            if unowned_cls:
                raise RuntimeError(f"Tabelle/sequenze/viste in public non di proprieta' {APP_USER}: {unowned_cls}")

            unowned_fns = conn.execute(
                text(
                    "SELECT p.proname, pg_catalog.pg_get_userbyid(p.proowner) "
                    "FROM pg_catalog.pg_proc p "
                    "JOIN pg_catalog.pg_namespace n ON n.oid = p.pronamespace "
                    "WHERE n.nspname = 'public' "
                    "  AND pg_catalog.pg_get_userbyid(p.proowner) <> :u "
                    "  AND NOT EXISTS ("
                    "      SELECT 1 FROM pg_catalog.pg_depend dep "
                    "      WHERE dep.classid = 'pg_proc'::regclass AND dep.objid = p.oid AND dep.deptype = 'e'"
                    "  )"
                ),
                {"u": APP_USER},
            ).fetchall()
            if unowned_fns:
                raise RuntimeError(f"Funzioni in public non di proprieta' {APP_USER}: {unowned_fns}")

            users_cnt = int(conn.execute(text("SELECT COUNT(*) FROM public.users")).scalar_one())
            conn.rollback()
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
                f"(users={users_cnt}, SUPERUSER=False, 0 oggetti/funzioni public non posseduti)"
            )
    finally:
        app_prod_eng.dispose()

    # 2) vita_app su test-smart: connessione deve essere NEGATA (se test-smart esiste sul cluster)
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
            conn.rollback()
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
    "PROD_DB",
    "PROD_HOST",
    "PROD_PORT",
    "READONLY_USER",
    "TEST_DB",
    "UNUSED_LOWER_ROLE",
    "exec_raw_sql",
    "inspect_unused_lowercase_role",
    "run_prod_roles_live_probes",
    "transfer_public_ownership_to_app_role",
]
