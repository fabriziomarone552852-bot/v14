"""
Helper di verifica permessi (tramite OID su `pg_class` / `pg_namespace` / `pg_database`),
prove di isolamento e confronto 1:1 tabelle per `setup_test_smart_proxmox.py`.

NOTA IMPORTANTE SU POSTGRESQL:
Usare SEMPRE gli overload basati su OID:
  - `has_table_privilege(r.oid, c.oid, ...)` su `pg_class c JOIN pg_namespace n`
  - `has_schema_privilege(r.oid, n.oid, ...)` su `pg_namespace n`
  - `has_database_privilege(r.oid, d.oid, ...)` su `pg_database d`
MAI costruire nomi testuali come `format('public.%I', tablename)` su viste come `pg_tables`,
perche' l'ottimizzatore di PostgreSQL puo' valutare la funzione sulle righe di `pg_catalog`
prima del filtro `schemaname = 'public'`, sollevando `UndefinedTable` (es. `public.pg_statistic`).
"""
from __future__ import annotations

from typing import Any

from sqlalchemy import create_engine, pool, text
from sqlalchemy.engine import Engine, URL

from backend.scripts.setup_test_smart_dump import (
    ADMIN_USER,
    PG17_DOCKER_IMAGE,
    PROD_DB,
    PROD_HOST,
    PROD_PORT,
    TEST_DB,
    TEST_USER,
    RestoreClassification,
    classify_pg_restore_stderr,
    dump_prod_and_restore_to_test,
    scrub_secrets,
)

SQL_ROLE_ATTRS = """
SELECT rolsuper, rolinherit, rolcreaterole, rolcreatedb,
       rolcanlogin, rolreplication, rolbypassrls
FROM pg_catalog.pg_roles
WHERE rolname = :u
"""

SQL_DB_PRIVS_BY_OID = """
SELECT
    has_database_privilege(r.oid, d.oid, 'CONNECT') AS can_connect,
    has_database_privilege(r.oid, d.oid, 'CREATE') AS can_create,
    has_database_privilege(r.oid, d.oid, 'TEMPORARY') AS can_temp
FROM pg_catalog.pg_database d
CROSS JOIN pg_catalog.pg_roles r
WHERE d.datname = :db
  AND r.rolname = :u
"""

SQL_SCHEMA_PRIVS_BY_OID = """
SELECT
    has_schema_privilege(r.oid, n.oid, 'USAGE') AS can_usage,
    has_schema_privilege(r.oid, n.oid, 'CREATE') AS can_create
FROM pg_catalog.pg_namespace n
CROSS JOIN pg_catalog.pg_roles r
WHERE n.nspname = :schema_name
  AND r.rolname = :u
"""

SQL_TABLE_PRIVS_SNAPSHOT_BY_OID = """
SELECT
    c.relname AS tablename,
    pg_catalog.pg_get_userbyid(c.relowner) AS tableowner,
    has_table_privilege(r.oid, c.oid, 'SELECT') AS can_sel,
    has_table_privilege(r.oid, c.oid, 'INSERT') AS can_ins,
    has_table_privilege(r.oid, c.oid, 'UPDATE') AS can_upd,
    has_table_privilege(r.oid, c.oid, 'DELETE') AS can_del
FROM pg_catalog.pg_class c
JOIN pg_catalog.pg_namespace n ON n.oid = c.relnamespace
CROSS JOIN pg_catalog.pg_roles r
WHERE n.nspname = 'public'
  AND c.relkind IN ('r', 'p')
  AND r.rolname = :u
ORDER BY c.relname
"""

SQL_PUBLIC_TABLE_GRANT_COUNTS_BY_OID = """
SELECT
    COUNT(*) AS total_tables,
    COUNT(*) FILTER (
        WHERE has_table_privilege(r.oid, c.oid, 'SELECT')
           OR has_table_privilege(r.oid, c.oid, 'INSERT')
           OR has_table_privilege(r.oid, c.oid, 'UPDATE')
           OR has_table_privilege(r.oid, c.oid, 'DELETE')
           OR has_table_privilege(r.oid, c.oid, 'TRUNCATE')
    ) AS granted_tables
FROM pg_catalog.pg_class c
JOIN pg_catalog.pg_namespace n ON n.oid = c.relnamespace
CROSS JOIN pg_catalog.pg_roles r
WHERE n.nspname = 'public'
  AND c.relkind IN ('r', 'p')
  AND r.rolname = :u
"""

SQL_PUBLIC_TABLES_AND_OWNERS = """
SELECT
    c.relname AS tablename,
    pg_catalog.pg_get_userbyid(c.relowner) AS tableowner
FROM pg_catalog.pg_class c
JOIN pg_catalog.pg_namespace n ON n.oid = c.relnamespace
WHERE n.nspname = 'public'
  AND c.relkind IN ('r', 'p')
ORDER BY c.relname
"""

SQL_PUBLIC_INDEXES_COUNT = """
SELECT COUNT(*)
FROM pg_catalog.pg_index ix
JOIN pg_catalog.pg_class ic ON ic.oid = ix.indexrelid
JOIN pg_catalog.pg_namespace n ON n.oid = ic.relnamespace
WHERE n.nspname = 'public'
"""


def make_pg_engine(
    *,
    username: str,
    password: str,
    database: str,
    autocommit: bool = False,
) -> Engine:
    url = URL.create(
        drivername="postgresql+psycopg",
        username=username,
        password=password,
        host=PROD_HOST,
        port=PROD_PORT,
        database=database,
        query={"client_encoding": "utf8", "connect_timeout": "10"},
    )
    kwargs: dict[str, Any] = {"poolclass": pool.NullPool, "echo": False}
    if autocommit:
        kwargs["isolation_level"] = "AUTOCOMMIT"
    return create_engine(url, **kwargs)


def snapshot_admin_permissions_on_prod(admin_password: str) -> dict[str, Any]:
    """Fotografa in sola lettura tutti gli attributi e permessi di `"PostGre"` su `"family-smart"` usando solo OID."""
    eng = make_pg_engine(username=ADMIN_USER, password=admin_password, database=PROD_DB)
    try:
        with eng.connect() as conn:
            conn.execute(text("SET TRANSACTION READ ONLY"))
            role_row = conn.execute(text(SQL_ROLE_ATTRS), {"u": ADMIN_USER}).one()

            db_row = conn.execute(
                text(SQL_DB_PRIVS_BY_OID),
                {"u": ADMIN_USER, "db": PROD_DB},
            ).one()
            db_privs = {
                "CONNECT": bool(db_row[0]),
                "CREATE": bool(db_row[1]),
                "TEMPORARY": bool(db_row[2]),
            }

            schema_row = conn.execute(
                text(SQL_SCHEMA_PRIVS_BY_OID),
                {"u": ADMIN_USER, "schema_name": "public"},
            ).one()
            schema_privs = {
                "USAGE": bool(schema_row[0]),
                "CREATE": bool(schema_row[1]),
            }

            tables = conn.execute(
                text(SQL_TABLE_PRIVS_SNAPSHOT_BY_OID),
                {"u": ADMIN_USER},
            ).fetchall()

            return {
                "role_attrs": tuple(role_row),
                "db_privs": db_privs,
                "schema_privs": schema_privs,
                "tables": [tuple(r) for r in tables],
            }
    finally:
        eng.dispose()


def run_level1_table_isolation_probes(
    *,
    test_password: str,
    admin_password: str,
    secrets: list[str],
) -> list[str]:
    """
    Prova Reale Livello 1 (prima del REVOKE CONNECT o verifica catalogo):
    verifica via OID `0` permessi su tutte le tabelle pubbliche di `"family-smart"`
    e tenta realmente SELECT, DELETE e CREATE TABLE su `"family-smart"` come `vita_test`.
    """
    evidence: list[str] = []

    admin_eng = make_pg_engine(username=ADMIN_USER, password=admin_password, database=PROD_DB)
    try:
        with admin_eng.connect() as conn:
            conn.execute(text("SET TRANSACTION READ ONLY"))
            counts_row = conn.execute(
                text(SQL_PUBLIC_TABLE_GRANT_COUNTS_BY_OID),
                {"u": TEST_USER},
            ).one()
            total_tbls = int(counts_row[0])
            any_granted = int(counts_row[1])
            if any_granted != 0:
                raise RuntimeError(
                    f"ERRORE ISOLAMENTO: {TEST_USER} risulta avere permessi su {any_granted} tabelle di {PROD_DB}!"
                )
            evidence.append(
                f"Catalogo permessi OID su '{PROD_DB}': 0/{total_tbls} tabelle leggibili o scrivibili da {TEST_USER}."
            )
    finally:
        admin_eng.dispose()

    test_eng = make_pg_engine(username=TEST_USER, password=test_password, database=PROD_DB)
    try:
        try:
            with test_eng.connect() as conn:
                probes = [
                    ("SELECT su public.users", "SELECT COUNT(*) FROM public.users"),
                    ("WRITE (DELETE) su public.users", "DELETE FROM public.users WHERE 1 = 0"),
                    ("DDL (CREATE TABLE) su schema public", "CREATE TABLE public._probe_forbidden (id INT)"),
                ]
                for label, sql_stmt in probes:
                    tx = conn.begin()
                    try:
                        conn.execute(text(sql_stmt))
                        tx.rollback()
                        raise RuntimeError(
                            f"ERRORE CRITICO DI SICUREZZA: '{label}' su {PROD_DB} NON e' stato bloccato!"
                        )
                    except RuntimeError:
                        raise
                    except Exception as exc:
                        tx.rollback()
                        first_line = scrub_secrets(str(exc).splitlines()[0], secrets)
                        evidence.append(f"Prova reale {label} -> BLOCCATO ({first_line})")
        except RuntimeError:
            raise
        except Exception as conn_exc:
            first_line = scrub_secrets(str(conn_exc).splitlines()[0], secrets)
            if "permission denied for database" in first_line.lower():
                evidence.append(f"Connessione a '{PROD_DB}' gia' bloccata a monte -> BLOCCATO ({first_line})")
            else:
                raise
    finally:
        test_eng.dispose()

    return evidence


def run_level2_connect_isolation_probe(test_password: str, secrets: list[str]) -> str:
    """
    Prova Reale Livello 2 (dopo REVOKE CONNECT da PUBLIC su `"family-smart"`):
    verifica che `vita_test` venga respinto gia' alla connessione con `permission denied for database`.
    """
    test_eng = make_pg_engine(username=TEST_USER, password=test_password, database=PROD_DB)
    try:
        with test_eng.connect() as conn:
            conn.execute(text("SELECT 1"))
        raise RuntimeError(
            f"ERRORE CRITICO DI SICUREZZA: {TEST_USER} e' riuscito a connettersi a '{PROD_DB}' dopo REVOKE CONNECT!"
        )
    except RuntimeError:
        raise
    except Exception as exc:
        first_line = scrub_secrets(str(exc).splitlines()[0], secrets)
        if "permission denied for database" not in first_line.lower():
            raise RuntimeError(f"Errore inatteso nella prova CONNECT su '{PROD_DB}': {first_line}") from exc
        return f"Tentativo connessione a '{PROD_DB}' come {TEST_USER} -> BLOCCATO ({first_line})"
    finally:
        test_eng.dispose()


def verify_one_to_one_parity_and_ownership(
    *,
    admin_password: str,
    test_password: str,
) -> dict[str, Any]:
    """
    Confronta `alembic_version`, numero tabelle, proprietario `vita_test`, indici e `COUNT(*)`
    tra `"family-smart"` (sola lettura) e `"test-smart"` (`ANALYZE` + lettura come `vita_test`).
    """
    prod_eng = make_pg_engine(username=ADMIN_USER, password=admin_password, database=PROD_DB)
    test_eng = make_pg_engine(username=TEST_USER, password=test_password, database=TEST_DB, autocommit=True)
    try:
        with test_eng.connect() as tconn:
            tconn.execute(text("ANALYZE"))

        with prod_eng.connect() as pconn, test_eng.connect() as tconn:
            pconn.execute(text("SET TRANSACTION READ ONLY"))
            prod_rev = [r[0] for r in pconn.execute(text("SELECT version_num FROM alembic_version")).fetchall()]
            test_rev = [r[0] for r in tconn.execute(text("SELECT version_num FROM alembic_version")).fetchall()]

            prod_tbls = {
                str(r[0]): str(r[1])
                for r in pconn.execute(text(SQL_PUBLIC_TABLES_AND_OWNERS)).fetchall()
            }
            test_tbls = {
                str(r[0]): str(r[1])
                for r in tconn.execute(text(SQL_PUBLIC_TABLES_AND_OWNERS)).fetchall()
            }

            if set(prod_tbls.keys()) != set(test_tbls.keys()):
                missing = sorted(set(prod_tbls.keys()) - set(test_tbls.keys()))
                extra = sorted(set(test_tbls.keys()) - set(prod_tbls.keys()))
                raise RuntimeError(f"Tabelle non allineate! Mancanti in test-smart={missing}, extra={extra}")

            wrong_owners = {t: o for t, o in test_tbls.items() if o != TEST_USER}
            if wrong_owners:
                raise RuntimeError(f"Tabelle in test-smart non di proprieta' {TEST_USER}: {wrong_owners}")

            prod_counts: dict[str, int] = {}
            test_counts: dict[str, int] = {}
            for tbl in sorted(prod_tbls.keys()):
                safe_ident = tbl.replace('"', '""')
                q = text(f'SELECT COUNT(*) FROM public."{safe_ident}"')
                prod_counts[tbl] = int(pconn.execute(q).scalar_one())
                test_counts[tbl] = int(tconn.execute(q).scalar_one())

            prod_idx_count = int(pconn.execute(text(SQL_PUBLIC_INDEXES_COUNT)).scalar_one())
            test_idx_count = int(tconn.execute(text(SQL_PUBLIC_INDEXES_COUNT)).scalar_one())

            return {
                "prod_rev": prod_rev,
                "test_rev": test_rev,
                "table_count": len(test_tbls),
                "prod_idx_count": prod_idx_count,
                "test_idx_count": test_idx_count,
                "prod_counts": prod_counts,
                "test_counts": test_counts,
                "mismatched_counts": {
                    t: (prod_counts[t], test_counts[t])
                    for t in prod_counts
                    if prod_counts[t] != test_counts[t]
                },
            }
    finally:
        prod_eng.dispose()
        test_eng.dispose()


__all__ = [
    "ADMIN_USER",
    "PG17_DOCKER_IMAGE",
    "PROD_DB",
    "PROD_HOST",
    "PROD_PORT",
    "RestoreClassification",
    "SQL_DB_PRIVS_BY_OID",
    "SQL_PUBLIC_INDEXES_COUNT",
    "SQL_PUBLIC_TABLES_AND_OWNERS",
    "SQL_PUBLIC_TABLE_GRANT_COUNTS_BY_OID",
    "SQL_ROLE_ATTRS",
    "SQL_SCHEMA_PRIVS_BY_OID",
    "SQL_TABLE_PRIVS_SNAPSHOT_BY_OID",
    "TEST_DB",
    "TEST_USER",
    "classify_pg_restore_stderr",
    "dump_prod_and_restore_to_test",
    "make_pg_engine",
    "run_level1_table_isolation_probes",
    "run_level2_connect_isolation_probe",
    "scrub_secrets",
    "snapshot_admin_permissions_on_prod",
    "verify_one_to_one_parity_and_ownership",
]
