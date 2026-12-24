"""
Ispezione **100% IN SOLA LETTURA** dello stato attuale di ruoli, database e proprietari oggetti
su PostgreSQL 17 (`192.168.11.15:5432`) — diagnostica pre/post Passo 3 della `v15.9.14`.

Uso (in PowerShell sul PC):
    C:\\Users\\Fabrizio\\AppData\\Local\\Programs\\Python\\Python314\\python.exe -m backend.scripts.inspect_prod_db_state_v15_9_14

Garanzie:
  - Ogni connessione imposta immediatamente `SET SESSION CHARACTERISTICS AS TRANSACTION READ ONLY`.
  - La password di `"PostGre"` viene letta solo con `getpass` (invisibile, zero cronologia, zero file).
"""
from __future__ import annotations

import getpass
import sys

from sqlalchemy import text
from sqlalchemy.engine import Connection

from backend.scripts.setup_test_smart_helpers import (
    ADMIN_USER,
    PROD_DB,
    PROD_HOST,
    PROD_PORT,
    TEST_DB,
    make_pg_engine,
    scrub_secrets,
)

ROLES_TO_CHECK: tuple[str, ...] = ("PostGre", "vita_app", "vita_readonly", "vita_test", "postgre")
DBS_TO_CHECK: tuple[str, ...] = (PROD_DB, TEST_DB, "postgres")


def _open_readonly(conn: Connection) -> None:
    conn.exec_driver_sql("SET SESSION CHARACTERISTICS AS TRANSACTION READ ONLY")
    conn.exec_driver_sql("SET TRANSACTION READ ONLY")


def inspect_cluster_state(admin_password: str) -> int:
    secrets = [admin_password]
    pg_eng = make_pg_engine(username=ADMIN_USER, password=admin_password, database="postgres")
    prod_eng = make_pg_engine(username=ADMIN_USER, password=admin_password, database=PROD_DB)
    try:
        print("=" * 78)
        print(f" STATO ATTUALE POSTGRESQL 17 (SOLA LETTURA) — {PROD_HOST}:{PROD_PORT}")
        print("=" * 78)

        with pg_eng.connect() as conn:
            _open_readonly(conn)

            print("\n1) RUOLI PRESENTI SUL SERVER:")
            for rname in ROLES_TO_CHECK:
                row = conn.execute(
                    text(
                        "SELECT rolcanlogin, rolsuper, rolcreatedb, rolcreaterole, rolinherit, rolconfig "
                        "FROM pg_catalog.pg_roles WHERE rolname = :u"
                    ),
                    {"u": rname},
                ).one_or_none()
                if row is None:
                    print(f"   - {rname:<15}: NON ESISTE")
                else:
                    cfg = ", ".join(row[5]) if row[5] else "-"
                    print(
                        f"   - {rname:<15}: ESISTE | LOGIN={row[0]} | SUPER={row[1]} | "
                        f"CREATEDB={row[2]} | CREATEROLE={row[3]} | INHERIT={row[4]} | config=[{cfg}]"
                    )

            print("\n2) DATABASE, PROPRIETARIO (OWNER) E PERMESSI CONNECT:")
            for dname in DBS_TO_CHECK:
                drow = conn.execute(
                    text(
                        "SELECT d.oid, pg_catalog.pg_get_userbyid(d.datdba) AS owner, "
                        "has_database_privilege('public', d.oid, 'CONNECT') AS pub_connect "
                        "FROM pg_catalog.pg_database d WHERE d.datname = :d"
                    ),
                    {"d": dname},
                ).one_or_none()
                if drow is None:
                    print(f"   - {dname:<15}: NON ESISTE")
                    continue
                d_oid, owner, pub_conn = int(drow[0]), str(drow[1]), bool(drow[2])
                role_conns: list[str] = []
                for rname in ("vita_app", "vita_readonly", "vita_test"):
                    rc = conn.execute(
                        text(
                            "SELECT has_database_privilege(r.oid, :doid, 'CONNECT') "
                            "FROM pg_catalog.pg_roles r WHERE r.rolname = :u"
                        ),
                        {"doid": d_oid, "u": rname},
                    ).scalar_one_or_none()
                    if rc is not None:
                        role_conns.append(f"{rname}={'SI' if rc else 'NO'}")
                print(
                    f"   - {dname:<15}: OWNER={owner:<12} | PUBLIC_CONNECT={'SI' if pub_conn else 'NO'} | "
                    + ", ".join(role_conns)
                )

        with prod_eng.connect() as pconn:
            _open_readonly(pconn)
            print(f"\n3) OGGETTI NELLO SCHEMA 'public' DI '{PROD_DB}' (Ripartizione per OWNER):")
            schema_owner = pconn.execute(
                text(
                    "SELECT pg_catalog.pg_get_userbyid(nspowner) "
                    "FROM pg_catalog.pg_namespace WHERE nspname = 'public'"
                )
            ).scalar_one()
            print(f"   - Schema 'public' OWNER : {schema_owner}")

            for label, kinds in (
                ("Tabelle ('r','p')", ("r", "p")),
                ("Sequenze ('S')", ("S",)),
                ("Viste ('v','m')", ("v", "m")),
            ):
                rows = pconn.execute(
                    text(
                        "SELECT pg_catalog.pg_get_userbyid(c.relowner) AS owner, COUNT(*) "
                        "FROM pg_catalog.pg_class c "
                        "JOIN pg_catalog.pg_namespace n ON n.oid = c.relnamespace "
                        "WHERE n.nspname = 'public' AND c.relkind = ANY(:kinds) "
                        "GROUP BY 1 ORDER BY 1"
                    ),
                    {"kinds": list(kinds)},
                ).fetchall()
                summary = ", ".join(f"{r[0]}={r[1]}" for r in rows) if rows else "nessuno"
                print(f"   - {label:<22}: {summary}")

            fn_rows = pconn.execute(
                text(
                    "SELECT pg_catalog.pg_get_userbyid(p.proowner) AS owner, COUNT(*) "
                    "FROM pg_catalog.pg_proc p "
                    "JOIN pg_catalog.pg_namespace n ON n.oid = p.pronamespace "
                    "WHERE n.nspname = 'public' "
                    "GROUP BY 1 ORDER BY 1"
                )
            ).fetchall()
            fn_summary = ", ".join(f"{r[0]}={r[1]}" for r in fn_rows) if fn_rows else "nessuna"
            print(f"   - {'Funzioni/Procedure':<22}: {fn_summary}")

            ro_exists = bool(
                pconn.execute(
                    text("SELECT EXISTS (SELECT 1 FROM pg_catalog.pg_roles WHERE rolname = 'vita_readonly')")
                ).scalar_one()
            )
            if ro_exists:
                ro_counts = pconn.execute(
                    text(
                        "SELECT COUNT(*) AS tot, "
                        "COUNT(*) FILTER (WHERE has_table_privilege(r.oid, c.oid, 'SELECT')) AS sel_ok "
                        "FROM pg_catalog.pg_class c "
                        "JOIN pg_catalog.pg_namespace n ON n.oid = c.relnamespace "
                        "CROSS JOIN pg_catalog.pg_roles r "
                        "WHERE n.nspname = 'public' AND c.relkind IN ('r','p') AND r.rolname = 'vita_readonly'"
                    )
                ).one()
                print(f"   - Grant SELECT a 'vita_readonly': {ro_counts[1]}/{ro_counts[0]} tabelle pubbliche")

        print("\n" + "=" * 78)
        print(" ✅ Ispezione in sola lettura completata (nessuna modifica eseguita).")
        print("=" * 78)
        return 0
    except Exception as exc:
        print(f"\n❌ [ERRORE ISPEZIONE] {scrub_secrets(str(exc), secrets)}", file=sys.stderr)
        return 1
    finally:
        pg_eng.dispose()
        prod_eng.dispose()


def main() -> int:
    pwd = getpass.getpass(
        f"Inserisci la password di '{ADMIN_USER}' su {PROD_HOST}:{PROD_PORT} (sola lettura, input nascosto): "
    ).strip()
    if not pwd:
        print("❌ Password vuota.")
        return 1
    return inspect_cluster_state(pwd)


if __name__ == "__main__":
    raise SystemExit(main())
