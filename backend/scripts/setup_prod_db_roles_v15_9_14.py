"""
Configurazione sicura dei ruoli PostgreSQL 17 di produzione (`192.168.11.15:5432`) — `v15.9.14`.

Modalita' 1 (prima del deploy della `v15.9.14`, zero fermo sul container attuale):
    python -m backend.scripts.setup_prod_db_roles_v15_9_14
  - Crea/aggiorna `vita_app` (non-superuser, owner degli oggetti in `public` di `"family-smart"`).
  - Crea/aggiorna `vita_readonly` (`default_transaction_read_only = on`, `GRANT CONNECT` esplicito).
  - Verifica il ruolo inutilizzato `postgre` (minuscolo) e, se vuoto, imposta `ALTER ROLE postgre NOLOGIN`.
  - Esegue le prove reali di isolamento senza ancora cambiare la password di `"PostGre"`.

Modalita' 2 (dopo il deploy e la verifica `"TUTTO OK"` della `v15.9.14`):
    python -m backend.scripts.setup_prod_db_roles_v15_9_14 --rotate-postgres-superuser
  - Ruota la password dell'account amministrativo `"PostGre"` (rendendo inutile quella storica di Git).

Sicurezza:
  - Tutte le password sono lette solo tramite `getpass` (invisibili, zero CLI args, zero cronologia).
  - Anteprima completa dei comandi SQL con `***` e richiesta di conferma esplicita `SI`.
"""
from __future__ import annotations

import argparse
import getpass
import sys

from sqlalchemy import text

from backend.scripts.prod_db_roles_helpers import (
    ADMIN_USER,
    APP_USER,
    PLPGSQL_TRANSFER_PUBLIC_OWNERSHIP,
    PROD_DB,
    PROD_HOST,
    PROD_PORT,
    READONLY_USER,
    TEST_DB,
    UNUSED_LOWER_ROLE,
    inspect_unused_lowercase_role,
    run_prod_roles_live_probes,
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
    print(f"\n1) Creazione/allineamento ruolo applicativo non-superuser '{APP_USER}':")
    print(
        f"   CREATE/ALTER ROLE {APP_USER} WITH LOGIN PASSWORD '***' "
        "NOSUPERUSER NOCREATEDB NOCREATEROLE NOINHERIT NOREPLICATION NOBYPASSRLS;"
    )
    print(f'   REVOKE ALL PRIVILEGES ON DATABASE "{TEST_DB}" FROM {APP_USER};')
    print(f'   GRANT CONNECT, TEMPORARY ON DATABASE "{PROD_DB}" TO {APP_USER};')
    print(f'   ALTER DATABASE "{PROD_DB}" OWNER TO {APP_USER};')
    print("   -- Trasferimento OWNER a vita_app dei soli oggetti nello schema public di \"family-smart\"")

    print(f"\n2) Creazione/allineamento ruolo di sola lettura '{READONLY_USER}' (INFRA-005):")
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

    secrets = [admin_pwd, app_pwd, ro_pwd]
    pg_eng = make_pg_engine(username=ADMIN_USER, password=admin_pwd, database="postgres", autocommit=True)
    prod_eng = make_pg_engine(username=ADMIN_USER, password=admin_pwd, database=PROD_DB, autocommit=True)
    try:
        print(f"\n[1/5] Creazione/allineamento ruoli '{APP_USER}' e '{READONLY_USER}'...")
        with pg_eng.connect() as conn:
            for role_name, role_pwd in ((APP_USER, app_pwd), (READONLY_USER, ro_pwd)):
                q_pwd = str(conn.execute(text("SELECT quote_literal(:p)"), {"p": role_pwd}).scalar_one())
                exists = bool(
                    conn.execute(text("SELECT EXISTS (SELECT 1 FROM pg_roles WHERE rolname = :u)"), {"u": role_name}).scalar_one()
                )
                verb = "ALTER ROLE" if exists else "CREATE ROLE"
                conn.exec_driver_sql(
                    f"{verb} {role_name} WITH LOGIN PASSWORD {q_pwd} "
                    "NOSUPERUSER NOCREATEDB NOCREATEROLE NOINHERIT NOREPLICATION NOBYPASSRLS"
                )

            conn.exec_driver_sql(f"ALTER ROLE {READONLY_USER} SET default_transaction_read_only = on")
            conn.exec_driver_sql(f"ALTER ROLE {READONLY_USER} SET statement_timeout = '300s'")

            test_exists = bool(
                conn.execute(text("SELECT EXISTS (SELECT 1 FROM pg_database WHERE datname = :d)"), {"d": TEST_DB}).scalar_one()
            )
            if test_exists:
                conn.exec_driver_sql(f'REVOKE ALL PRIVILEGES ON DATABASE "{TEST_DB}" FROM {APP_USER}')
                conn.exec_driver_sql(f'REVOKE ALL PRIVILEGES ON DATABASE "{TEST_DB}" FROM {READONLY_USER}')

            conn.exec_driver_sql('REVOKE CONNECT, TEMPORARY ON DATABASE "postgres" FROM PUBLIC')
            conn.exec_driver_sql(f'GRANT ALL PRIVILEGES ON DATABASE "postgres" TO "{ADMIN_USER}"')
            conn.exec_driver_sql(f'REVOKE ALL PRIVILEGES ON DATABASE "postgres" FROM {APP_USER}')
            conn.exec_driver_sql(f'REVOKE ALL PRIVILEGES ON DATABASE "postgres" FROM {READONLY_USER}')

            conn.exec_driver_sql(f'GRANT CONNECT, TEMPORARY ON DATABASE "{PROD_DB}" TO {APP_USER}')
            conn.exec_driver_sql(f'ALTER DATABASE "{PROD_DB}" OWNER TO {APP_USER}')
            conn.exec_driver_sql(f'REVOKE ALL PRIVILEGES ON DATABASE "{PROD_DB}" FROM {READONLY_USER}')
            conn.exec_driver_sql(f'GRANT CONNECT ON DATABASE "{PROD_DB}" TO {READONLY_USER}')
        print(f"  ✅ Ruoli '{APP_USER}' e '{READONLY_USER}' creati e permessi CONNECT blindati")

        print(f"\n[2/5] Trasferimento proprieta' oggetti schema 'public' di '{PROD_DB}' a '{APP_USER}'...")
        with prod_eng.connect() as pconn:
            assert pconn.execute(text("SELECT current_database()")).scalar_one() == PROD_DB
            pconn.exec_driver_sql(PLPGSQL_TRANSFER_PUBLIC_OWNERSHIP)
            pconn.exec_driver_sql(f"GRANT USAGE, CREATE ON SCHEMA public TO {APP_USER}")
            pconn.exec_driver_sql(f"GRANT USAGE ON SCHEMA public TO {READONLY_USER}")
            pconn.exec_driver_sql(f"GRANT SELECT ON ALL TABLES IN SCHEMA public TO {READONLY_USER}")
            pconn.exec_driver_sql(f"GRANT SELECT ON ALL SEQUENCES IN SCHEMA public TO {READONLY_USER}")
            for grantor in (APP_USER, f'"{ADMIN_USER}"'):
                pconn.exec_driver_sql(
                    f"ALTER DEFAULT PRIVILEGES FOR ROLE {grantor} IN SCHEMA public "
                    f"GRANT SELECT ON TABLES TO {READONLY_USER}"
                )
                pconn.exec_driver_sql(
                    f"ALTER DEFAULT PRIVILEGES FOR ROLE {grantor} IN SCHEMA public "
                    f"GRANT SELECT ON SEQUENCES TO {READONLY_USER}"
                )
        print(f"  ✅ Schema 'public' di '{PROD_DB}' posseduto da '{APP_USER}' e grant SELECT applicati a '{READONLY_USER}'")

        print(f"\n[3/5] Verifica in sola lettura del ruolo minuscolo '{UNUSED_LOWER_ROLE}'...")
        lower_info = inspect_unused_lowercase_role(admin_pwd)
        if not lower_info["exists"]:
            print(f"  ℹ️  Il ruolo '{UNUSED_LOWER_ROLE}' non esiste sul server (nessuna azione necessaria).")
        elif lower_info["is_completely_unused"]:
            with pg_eng.connect() as conn:
                conn.exec_driver_sql(f"ALTER ROLE {UNUSED_LOWER_ROLE} NOLOGIN")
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
    if new_pwd == old_pwd:
        print("❌ La nuova password di 'PostGre' deve essere diversa da quella vecchia presente nella storia Git!")
        return 1

    secrets = [old_pwd, new_pwd]
    old_eng = make_pg_engine(username=ADMIN_USER, password=old_pwd, database="postgres", autocommit=True)
    try:
        with old_eng.connect() as conn:
            q_new = str(conn.execute(text("SELECT quote_literal(:p)"), {"p": new_pwd}).scalar_one())
            conn.exec_driver_sql(f'ALTER ROLE "{ADMIN_USER}" WITH PASSWORD {q_new}')
    except Exception as exc:
        print(f"\n❌ [ERRORE ROTAZIONE] {scrub_secrets(str(exc), secrets)}", file=sys.stderr)
        return 1
    finally:
        old_eng.dispose()

    verify_eng = make_pg_engine(username=ADMIN_USER, password=new_pwd, database="postgres")
    try:
        with verify_eng.connect() as vconn:
            who = vconn.execute(text("SELECT current_user")).scalar_one()
            assert who == ADMIN_USER
        print(f"\n✅ Password del superuser '{ADMIN_USER}' ruotata e verificata con successo!")
        return 0
    except Exception as exc:
        print(f"\n❌ [ERRORE VERIFICA NUOVA PASSWORD] {scrub_secrets(str(exc), secrets)}", file=sys.stderr)
        return 1
    finally:
        verify_eng.dispose()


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
