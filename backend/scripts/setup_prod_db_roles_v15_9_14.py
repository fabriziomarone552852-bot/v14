"""
Configurazione sicura e **idempotente** dei ruoli PostgreSQL 17 di produzione (`192.168.11.15:5432`) — `v15.9.14`.

Modalita' 1 (prima del deploy della `v15.9.14`, zero fermo sul container attuale, rilanciabile in sicurezza):
    python -m backend.scripts.setup_prod_db_roles_v15_9_14
  - Crea o riallinea (`CREATE/ALTER ROLE`) `vita_app` (non-superuser, owner degli oggetti in `public` di `"family-smart"`).
  - Crea o riallinea `vita_readonly` (`default_transaction_read_only = on`, `GRANT CONNECT` esplicito).
  - Verifica il ruolo inutilizzato `postgre` (minuscolo) e, se vuoto, imposta `ALTER ROLE postgre NOLOGIN`.
  - Esegue le prove reali di isolamento senza ancora cambiare la password di `"PostGre"`.

Modalita' 2 (dopo il deploy e la verifica `"TUTTO OK"` della `v15.9.14`):
    python -m backend.scripts.setup_prod_db_roles_v15_9_14 --rotate-postgres-superuser
  - Ruota la password dell'account amministrativo `"PostGre"` (rendendo inutile quella storica di Git).

Sicurezza:
  - Tutte le password sono lette solo tramite `getpass` (invisibili, zero CLI args, zero cronologia).
  - Tutte le DDL usano `exec_raw_sql` direttamente sul cursore DBAPI senza parsing `%` di psycopg
    (sicuro anche se una password contiene caratteri `%`, `$`, `'`, `@`, ecc.).
"""
from __future__ import annotations

import argparse
import getpass
import sys

from sqlalchemy import text

from backend.scripts.prod_db_roles_helpers import (
    ADMIN_USER,
    APP_USER,
    PROD_DB,
    PROD_HOST,
    PROD_PORT,
    READONLY_USER,
    TEST_DB,
    UNUSED_LOWER_ROLE,
    exec_raw_sql,
    inspect_unused_lowercase_role,
    run_prod_roles_live_probes,
    transfer_public_ownership_to_app_role,
)
from backend.scripts.setup_test_smart_helpers import make_pg_engine, scrub_secrets


def _prompt_confirmed_password(role_label: str, *, min_len: int = 12) -> str:
    first = getpass.getpass(f"Nuova password per '{role_label}' (min {min_len} caratteri, input nascosto): ").strip()
    if len(first) < min_len:
        raise ValueError(f"La password per '{role_label}' deve avere almeno {min_len} caratteri.")
    second = getpass.getpass(f"Ripeti nuova password per '{role_label}' (conferma): ").strip()
    if first != second:
        raise ValueError(f"Le due password inserite per '{role_label}' non coincidono.")
    return first


def _print_prepare_sql_preview() -> None:
    print("=" * 76)
    print(f" PIANO COMANDI SQL — SICUREZZA RUOLI PRODUZIONE v15.9.14 ({PROD_HOST}:{PROD_PORT})")
    print("=" * 76)
    print(f"\n1) Creazione/riallineamento idempotente ruolo applicativo non-superuser '{APP_USER}':")
    print(
        f"   CREATE/ALTER ROLE {APP_USER} WITH LOGIN PASSWORD '***' "
        "NOSUPERUSER NOCREATEDB NOCREATEROLE NOINHERIT NOREPLICATION NOBYPASSRLS;"
    )
    print(f'   REVOKE ALL PRIVILEGES ON DATABASE "{TEST_DB}" FROM {APP_USER};')
    print(f'   GRANT CONNECT, TEMPORARY ON DATABASE "{PROD_DB}" TO {APP_USER};')
    print(f'   ALTER DATABASE "{PROD_DB}" OWNER TO {APP_USER};')
    print("   -- ALTER SCHEMA/TABLE/SEQUENCE/VIEW/FUNCTION/TYPE ... OWNER TO vita_app (solo schema public)")

    print(f"\n2) Creazione/riallineamento idempotente ruolo di sola lettura '{READONLY_USER}' (INFRA-005):")
    print(
        f"   CREATE/ALTER ROLE {READONLY_USER} WITH LOGIN PASSWORD '***' "
        "NOSUPERUSER NOCREATEDB NOCREATEROLE NOINHERIT NOREPLICATION NOBYPASSRLS;"
    )
    print(f"   ALTER ROLE {READONLY_USER} SET default_transaction_read_only = on;")
    print(f"   ALTER ROLE {READONLY_USER} SET statement_timeout = '300s';")
    print(f'   REVOKE ALL PRIVILEGES ON DATABASE "{TEST_DB}" FROM {READONLY_USER};')
    print(f'   GRANT CONNECT ON DATABASE "{PROD_DB}" TO {READONLY_USER};')
    print(f"   GRANT USAGE ON SCHEMA public TO {READONLY_USER};")
    print(f"   GRANT SELECT ON ALL TABLES IN SCHEMA public TO {READONLY_USER};")
    print(f"   GRANT SELECT ON ALL SEQUENCES IN SCHEMA public TO {READONLY_USER};")
    print(f"   ALTER DEFAULT PRIVILEGES FOR ROLE {APP_USER}, \"{ADMIN_USER}\" IN SCHEMA public GRANT SELECT ...;")

    print(f"\n3) Verifica ruolo inutilizzato '{UNUSED_LOWER_ROLE}' (minuscolo):")
    print("   -- Se confermato con 0 sessioni attive e 0 oggetti posseduti su tutti i DB:")
    print(f"   ALTER ROLE {UNUSED_LOWER_ROLE} NOLOGIN;")
    print("\n4) Nota: la password di 'PostGre' NON viene ancora modificata in questo passo")
    print("   (cosi' il container v15.9.13.2 attivo continua a funzionare senza interruzioni).")
    print("=" * 76)


def execute_prepare_roles(
    *,
    admin_pwd: str,
    app_pwd: str,
    ro_pwd: str,
) -> int:
    """Logica core idempotente di preparazione ruoli (richiamabile anche dai test d'integrazione PG17)."""
    secrets = [admin_pwd, app_pwd, ro_pwd]
    pg_eng = make_pg_engine(username=ADMIN_USER, password=admin_pwd, database="postgres", autocommit=True)
    prod_eng = make_pg_engine(username=ADMIN_USER, password=admin_pwd, database=PROD_DB, autocommit=True)
    try:
        print(f"\n[1/5] Creazione/riallineamento ruoli '{APP_USER}' e '{READONLY_USER}'...")
        with pg_eng.connect() as conn:
            for role_name, role_pwd in ((APP_USER, app_pwd), (READONLY_USER, ro_pwd)):
                q_pwd = str(conn.execute(text("SELECT pg_catalog.quote_literal(:p)"), {"p": role_pwd}).scalar_one())
                exists = bool(
                    conn.execute(
                        text("SELECT EXISTS (SELECT 1 FROM pg_catalog.pg_roles WHERE rolname = :u)"),
                        {"u": role_name},
                    ).scalar_one()
                )
                verb = "ALTER ROLE" if exists else "CREATE ROLE"
                exec_raw_sql(
                    conn,
                    f"{verb} {role_name} WITH LOGIN PASSWORD {q_pwd} "
                    "NOSUPERUSER NOCREATEDB NOCREATEROLE NOINHERIT NOREPLICATION NOBYPASSRLS",
                )

            exec_raw_sql(conn, f"ALTER ROLE {READONLY_USER} SET default_transaction_read_only = on")
            exec_raw_sql(conn, f"ALTER ROLE {READONLY_USER} SET statement_timeout = '300s'")

            test_exists = bool(
                conn.execute(
                    text("SELECT EXISTS (SELECT 1 FROM pg_catalog.pg_database WHERE datname = :d)"),
                    {"d": TEST_DB},
                ).scalar_one()
            )
            if test_exists:
                exec_raw_sql(conn, f'REVOKE ALL PRIVILEGES ON DATABASE "{TEST_DB}" FROM {APP_USER}')
                exec_raw_sql(conn, f'REVOKE ALL PRIVILEGES ON DATABASE "{TEST_DB}" FROM {READONLY_USER}')

            exec_raw_sql(conn, 'REVOKE CONNECT, TEMPORARY ON DATABASE "postgres" FROM PUBLIC')
            exec_raw_sql(conn, f'GRANT ALL PRIVILEGES ON DATABASE "postgres" TO "{ADMIN_USER}"')
            exec_raw_sql(conn, f'REVOKE ALL PRIVILEGES ON DATABASE "postgres" FROM {APP_USER}')
            exec_raw_sql(conn, f'REVOKE ALL PRIVILEGES ON DATABASE "postgres" FROM {READONLY_USER}')

            exec_raw_sql(conn, f'GRANT CONNECT, TEMPORARY ON DATABASE "{PROD_DB}" TO {APP_USER}')
            exec_raw_sql(conn, f'ALTER DATABASE "{PROD_DB}" OWNER TO {APP_USER}')
            exec_raw_sql(conn, f'REVOKE ALL PRIVILEGES ON DATABASE "{PROD_DB}" FROM {READONLY_USER}')
            exec_raw_sql(conn, f'GRANT CONNECT ON DATABASE "{PROD_DB}" TO {READONLY_USER}')
        print(f"  ✅ Ruoli '{APP_USER}' e '{READONLY_USER}' allineati e permessi CONNECT blindati")

        print(f"\n[2/5] Trasferimento proprieta' oggetti schema 'public' di '{PROD_DB}' a '{APP_USER}'...")
        with prod_eng.connect() as pconn:
            assert pconn.execute(text("SELECT current_database()")).scalar_one() == PROD_DB
            moved = transfer_public_ownership_to_app_role(pconn, target_role=APP_USER)
            exec_raw_sql(pconn, f"GRANT USAGE, CREATE ON SCHEMA public TO {APP_USER}")
            exec_raw_sql(pconn, f"GRANT USAGE ON SCHEMA public TO {READONLY_USER}")
            exec_raw_sql(pconn, f"GRANT SELECT ON ALL TABLES IN SCHEMA public TO {READONLY_USER}")
            exec_raw_sql(pconn, f"GRANT SELECT ON ALL SEQUENCES IN SCHEMA public TO {READONLY_USER}")
            for grantor in (APP_USER, f'"{ADMIN_USER}"'):
                exec_raw_sql(
                    pconn,
                    f"ALTER DEFAULT PRIVILEGES FOR ROLE {grantor} IN SCHEMA public "
                    f"GRANT SELECT ON TABLES TO {READONLY_USER}",
                )
                exec_raw_sql(
                    pconn,
                    f"ALTER DEFAULT PRIVILEGES FOR ROLE {grantor} IN SCHEMA public "
                    f"GRANT SELECT ON SEQUENCES TO {READONLY_USER}",
                )
        print(
            f"  ✅ Schema 'public' di '{PROD_DB}' posseduto da '{APP_USER}' "
            f"(trasferiti ora: schema={moved['schema']}, tabelle={moved['tables']}, "
            f"sequenze={moved['sequences']}, viste={moved['views']}, funzioni={moved['routines']}, tipi={moved['types']})"
        )

        print(f"\n[3/5] Verifica in sola lettura del ruolo minuscolo '{UNUSED_LOWER_ROLE}'...")
        lower_info = inspect_unused_lowercase_role(admin_pwd)
        if not lower_info["exists"]:
            print(f"  ℹ️  Il ruolo '{UNUSED_LOWER_ROLE}' non esiste sul server (nessuna azione necessaria).")
        elif lower_info["is_completely_unused"]:
            with pg_eng.connect() as conn:
                exec_raw_sql(conn, f"ALTER ROLE {UNUSED_LOWER_ROLE} NOLOGIN")
            print(f"  ✅ '{UNUSED_LOWER_ROLE}' verificato vuoto (0 oggetti, 0 sessioni) -> impostato NOLOGIN (reversibile)")
        else:
            print(f"  ⚠️  '{UNUSED_LOWER_ROLE}' NON modificato (trovate dipendenze): {lower_info}")

        print("\n[4/5] Prove reali di funzionamento e isolamento dei nuovi ruoli...")
        probes = run_prod_roles_live_probes(
            app_password=app_pwd,
            readonly_password=ro_pwd,
            secrets=secrets,
        )
        for line in probes:
            print(f"  🔒 {line}")

        print("\n[5/5] Riepilogo finale:")
        print("  ✅ Ruoli 'vita_app' e 'vita_readonly' pronti e verificati.")
        print("  ➡️  Ora puoi generare /opt/vita/.env su Proxmox e lanciare deploy_proxmox.sh.")
        print("  ➡️  Subito dopo la verifica post-deploy, ruota la password di 'PostGre' con:")
        print("     python -m backend.scripts.setup_prod_db_roles_v15_9_14 --rotate-postgres-superuser")
        return 0
    except Exception as exc:
        safe_msg = scrub_secrets(f"{type(exc).__name__}: {exc}", secrets)
        print(f"\n❌ [ERRORE RUOLI DB] {safe_msg}", file=sys.stderr)
        return 1
    finally:
        pg_eng.dispose()
        prod_eng.dispose()


def run_prepare_roles() -> int:
    _print_prepare_sql_preview()
    confirm = input("\nConfermi l'esecuzione dei comandi sopra? Scrivi esattamente 'SI' per procedere: ").strip()
    if confirm != "SI":
        print("❌ Operazione annullata dall'utente. Nessuna modifica eseguita.")
        return 1

    admin_pwd = getpass.getpass(
        f"\nPassword ATTUALE di '{ADMIN_USER}' su {PROD_HOST}:{PROD_PORT} (input nascosto): "
    ).strip()
    if not admin_pwd:
        print("❌ Password admin vuota. Operazione annullata.")
        return 1

    try:
        app_pwd = _prompt_confirmed_password(APP_USER)
        ro_pwd = _prompt_confirmed_password(READONLY_USER)
        if app_pwd == ro_pwd or app_pwd == admin_pwd or ro_pwd == admin_pwd:
            print("❌ Le password di 'vita_app', 'vita_readonly' e 'PostGre' devono essere tutte diverse tra loro.")
            return 1
    except ValueError as val_err:
        print(f"❌ {val_err}")
        return 1

    return execute_prepare_roles(admin_pwd=admin_pwd, app_pwd=app_pwd, ro_pwd=ro_pwd)


def execute_rotate_superuser(*, old_pwd: str, new_pwd: str, role_name: str = ADMIN_USER) -> int:
    """Logica core rotazione superuser (usando `exec_raw_sql` immune a `%` nella password)."""
    if new_pwd == old_pwd:
        print(f"❌ La nuova password di '{role_name}' deve essere diversa da quella attuale!")
        return 1

    secrets = [old_pwd, new_pwd]
    old_eng = make_pg_engine(username=role_name, password=old_pwd, database="postgres", autocommit=True)
    try:
        with old_eng.connect() as conn:
            q_role = str(conn.execute(text("SELECT pg_catalog.quote_ident(:r)"), {"r": role_name}).scalar_one())
            q_new = str(conn.execute(text("SELECT pg_catalog.quote_literal(:p)"), {"p": new_pwd}).scalar_one())
            exec_raw_sql(conn, f"ALTER ROLE {q_role} WITH PASSWORD {q_new}")
    except Exception as exc:
        print(f"\n❌ [ERRORE ROTAZIONE] {scrub_secrets(str(exc), secrets)}", file=sys.stderr)
        return 1
    finally:
        old_eng.dispose()

    verify_eng = make_pg_engine(username=role_name, password=new_pwd, database="postgres")
    try:
        with verify_eng.connect() as vconn:
            who = vconn.execute(text("SELECT current_user")).scalar_one()
            assert who == role_name
        print(f"\n✅ Password del superuser '{role_name}' ruotata e verificata con successo!")
        return 0
    except Exception as exc:
        print(f"\n❌ [ERRORE VERIFICA NUOVA PASSWORD] {scrub_secrets(str(exc), secrets)}", file=sys.stderr)
        return 1
    finally:
        verify_eng.dispose()


def run_rotate_superuser() -> int:
    print("=" * 76)
    print(f" ROTAZIONE PASSWORD SUPERUSER '{ADMIN_USER}' SU {PROD_HOST}:{PROD_PORT}")
    print(" (Eseguire SOLO dopo che vita_backend v15.9.14 gira regolarmente come 'vita_app')")
    print("=" * 76)
    print(f'Comando previsto: ALTER ROLE "{ADMIN_USER}" WITH PASSWORD \'***\';')
    confirm = input("\nConfermi la rotazione della password di 'PostGre'? Scrivi 'SI': ").strip()
    if confirm != "SI":
        print("❌ Operazione annullata.")
        return 1

    old_pwd = getpass.getpass(f"\nPassword ATTUALE di '{ADMIN_USER}' (input nascosto): ").strip()
    if not old_pwd:
        print("❌ Password attuale vuota.")
        return 1
    try:
        new_pwd = _prompt_confirmed_password(ADMIN_USER)
    except ValueError as val_err:
        print(f"❌ {val_err}")
        return 1

    return execute_rotate_superuser(old_pwd=old_pwd, new_pwd=new_pwd, role_name=ADMIN_USER)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Setup ruoli PostgreSQL produzione v15.9.14.")
    parser.add_argument(
        "--rotate-postgres-superuser",
        action="store_true",
        help="Ruota la password amministrativa del ruolo superuser 'PostGre' (passo finale post-deploy).",
    )
    args = parser.parse_args(argv)
    if args.rotate_postgres_superuser:
        return run_rotate_superuser()
    return run_prepare_roles()


if __name__ == "__main__":
    raise SystemExit(main())
