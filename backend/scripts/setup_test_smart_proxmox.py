"""
Setup & Refresh sicuro del database isolato `"test-smart"` e dell'utente `"vita_test"`
sul server PostgreSQL 17 di Proxmox (`192.168.11.15:5432`) — Piano Opzione D.

Uso (dalla cartella principale `c:\\Users\\Fabrizio\\Desktop\\app\\smart\\v14`):
  - Prima creazione:
      python -m backend.scripts.setup_test_smart_proxmox
  - Ricreazione futura da copia aggiornata della produzione:
      python -m backend.scripts.setup_test_smart_proxmox --refresh

Sicurezza:
  - Legge la password di `vita_test` da `backend/.env.test` (non tracciato da Git).
  - Chiede la password admin di `"PostGre"` tramite `getpass` (input invisibile, zero history).
  - Stampa prima tutti i comandi SQL con password `***` e attende conferma esplicita `SI`.
"""
from __future__ import annotations

import argparse
import getpass
import subprocess
import sys
from pathlib import Path

from dotenv import dotenv_values
from sqlalchemy import text
from sqlalchemy.engine.url import make_url

from backend.core.env import BACKEND_DIR
from backend.scripts.boot_utils import mask_database_url
from backend.scripts.setup_test_smart_helpers import (
    ADMIN_USER,
    PG17_DOCKER_IMAGE,
    PROD_DB,
    PROD_HOST,
    PROD_PORT,
    TEST_DB,
    TEST_USER,
    dump_prod_and_restore_to_test,
    make_pg_engine,
    run_level1_table_isolation_probes,
    run_level2_connect_isolation_probe,
    scrub_secrets,
    snapshot_admin_permissions_on_prod,
    verify_one_to_one_parity_and_ownership,
)

KEY_SUMMARY_TABLES: tuple[str, ...] = (
    "users",
    "tmdb_series",
    "tmdb_episodes",
    "user_series_tracking",
    "tv_user_episode_logs",
    "tmdb_movies",
    "user_movie_tracking",
    "tasks",
    "events",
    "shopping_lists",
    "shopping_products",
    "interactions",
)


def _load_and_validate_env_test(env_test_path: Path) -> tuple[str, str]:
    if not env_test_path.is_file():
        raise RuntimeError(f"File non trovato: {env_test_path}")

    values = dotenv_values(env_test_path)
    raw_url = str(values.get("DATABASE_URL") or "").strip()
    if not raw_url:
        raise RuntimeError(f"DATABASE_URL mancante in {env_test_path}")

    url_obj = make_url(raw_url)
    masked_url, _, _ = mask_database_url(raw_url)

    if url_obj.host != PROD_HOST or (url_obj.port or 5432) != PROD_PORT:
        raise RuntimeError(
            f"backend/.env.test deve puntare a {PROD_HOST}:{PROD_PORT} (rilevato: {masked_url})"
        )
    if url_obj.database != TEST_DB:
        raise RuntimeError(
            f"backend/.env.test deve avere database '{TEST_DB}' (rilevato: {url_obj.database!r})"
        )
    if url_obj.username != TEST_USER:
        raise RuntimeError(
            f"backend/.env.test deve avere utente '{TEST_USER}' (rilevato: {url_obj.username!r})"
        )
    if not url_obj.password or url_obj.password == "***":
        raise RuntimeError(
            f"Inserisci prima la password scelta per '{TEST_USER}' in {env_test_path} (trovato placeholder o vuota)."
        )
    return url_obj.password, masked_url


def _check_docker_available() -> None:
    res = subprocess.run(["docker", "info"], capture_output=True, text=True, check=False)
    if res.returncode != 0:
        raise RuntimeError(
            "Docker Desktop non risulta attivo su questo PC. Avvia Docker Desktop prima di procedere "
            f"(serve il client {PG17_DOCKER_IMAGE} per pg_dump/pg_restore)."
        )


def _print_sql_preview(*, refresh: bool, masked_test_url: str) -> None:
    mode_label = "REFRESH (DROP + CREATE solo di 'test-smart')" if refresh else "PRIMA CREAZIONE"
    print("=" * 74)
    print(f" PIANO COMANDI SQL — OPZIONE D ({mode_label})")
    print(f" Destinazione .env.test: {masked_test_url}")
    print("=" * 74)
    print("\n1) Creazione/allineamento ruolo isolato 'vita_test' (su DB 'postgres'):")
    print(
        "   CREATE ROLE vita_test WITH LOGIN PASSWORD '***' "
        "NOSUPERUSER NOCREATEDB NOCREATEROLE NOINHERIT NOREPLICATION NOBYPASSRLS;"
    )
    print("   -- (oppure ALTER ROLE vita_test ... con gli stessi identici attributi se gia' presente)")

    print("\n2) Prove reali di isolamento Livello 1 (tabelle/schema) su \"family-smart\" come 'vita_test':")
    print("   SELECT COUNT(*) FROM public.users;                    -- atteso: permission denied")
    print("   DELETE FROM public.users WHERE 1 = 0;                 -- atteso: permission denied")
    print("   CREATE TABLE public._probe_forbidden (id INT);        -- atteso: permission denied")

    print("\n3) Blindatura CONNECT su \"family-smart\" (ruolo minuscolo 'postgre' invariato):")
    print('   GRANT ALL PRIVILEGES ON DATABASE "family-smart" TO "PostGre";')
    print('   REVOKE CONNECT, TEMPORARY ON DATABASE "family-smart" FROM PUBLIC;')
    print('   REVOKE ALL PRIVILEGES ON DATABASE "family-smart" FROM vita_test;')

    print("\n4) Creazione database \"test-smart\" (stessa codifica SQL_ASCII di produzione):")
    if refresh:
        print(
            "   SELECT pg_terminate_backend(pid) FROM pg_stat_activity "
            "WHERE datname = 'test-smart' AND pid <> pg_backend_pid();"
        )
        print('   DROP DATABASE IF EXISTS "test-smart";   -- [GUARDIA: MAI "family-smart"]')
    print(
        '   CREATE DATABASE "test-smart" WITH OWNER = vita_test '
        "TEMPLATE = template0 ENCODING = 'SQL_ASCII' LC_COLLATE = 'C' LC_CTYPE = 'C';"
    )
    print('   GRANT ALL PRIVILEGES ON DATABASE "test-smart" TO vita_test;')
    print('   REVOKE CONNECT, TEMPORARY ON DATABASE "test-smart" FROM PUBLIC;')

    print(f"\n5) Copia dati senza fermare l'app ({PG17_DOCKER_IMAGE}):")
    print(
        '   pg_dump -h 192.168.11.15 -p 5432 -U PostGre -d "family-smart" '
        "--format=custom --no-owner --no-privileges"
    )
    print(
        '   pg_restore -h 192.168.11.15 -p 5432 -U vita_test -d "test-smart" '
        "--no-owner --no-privileges"
    )
    print("   ANALYZE;  -- su \"test-smart\" come vita_test")
    print("=" * 74)


def run_setup(*, refresh: bool = False) -> int:
    env_test_path = BACKEND_DIR / ".env.test"
    vita_test_pwd, masked_test_url = _load_and_validate_env_test(env_test_path)
    _check_docker_available()

    _print_sql_preview(refresh=refresh, masked_test_url=masked_test_url)
    confirm = input("\nConfermi l'esecuzione dei comandi sopra? Scrivi esattamente 'SI' per procedere: ").strip()
    if confirm != "SI":
        print("❌ Operazione annullata dall'utente. Nessuna connessione o modifica eseguita.")
        return 1

    admin_pwd = getpass.getpass(
        f"\nInserisci la password admin per '{ADMIN_USER}' su {PROD_HOST}:{PROD_PORT} (input nascosto): "
    ).strip()
    if not admin_pwd:
        print("❌ Password admin vuota. Operazione annullata.")
        return 1

    secrets = [admin_pwd, vita_test_pwd]
    admin_eng = make_pg_engine(username=ADMIN_USER, password=admin_pwd, database="postgres", autocommit=True)
    try:
        print("\n[1/7] Snapshot iniziale permessi di 'PostGre' su 'family-smart' (sola lettura)...")
        perm_before = snapshot_admin_permissions_on_prod(admin_pwd)
        print(f"  ✅ Snapshot acquisito ({len(perm_before['tables'])} tabelle di proprieta' PostGre)")

        print("\n[2/7] Creazione/allineamento ruolo isolato 'vita_test'...")
        with admin_eng.connect() as conn:
            assert conn.execute(text("SELECT current_database()")).scalar_one() == "postgres"
            quoted_pwd = str(conn.execute(text("SELECT quote_literal(:p)"), {"p": vita_test_pwd}).scalar_one())
            role_exists = bool(
                conn.execute(text("SELECT EXISTS (SELECT 1 FROM pg_roles WHERE rolname = :u)"), {"u": TEST_USER}).scalar_one()
            )
            verb = "ALTER ROLE" if role_exists else "CREATE ROLE"
            conn.exec_driver_sql(
                f"{verb} {TEST_USER} WITH LOGIN PASSWORD {quoted_pwd} "
                "NOSUPERUSER NOCREATEDB NOCREATEROLE NOINHERIT NOREPLICATION NOBYPASSRLS"
            )
            attrs = conn.execute(
                text(
                    "SELECT rolsuper, rolcreatedb, rolcreaterole, rolcanlogin "
                    "FROM pg_roles WHERE rolname = :u"
                ),
                {"u": TEST_USER},
            ).one()
            assert tuple(attrs) == (False, False, False, True), f"Attributi ruolo inattesi: {attrs}"
        print("  ✅ Ruolo 'vita_test' attivo (SUPERUSER=False, CREATEDB=False, CREATEROLE=False, LOGIN=True)")

        print("\n[3/7] Prova reale isolamento Livello 1 (tabelle e schema di 'family-smart')...")
        lvl1_evidence = run_level1_table_isolation_probes(
            test_password=vita_test_pwd,
            admin_password=admin_pwd,
            secrets=secrets,
        )
        for line in lvl1_evidence:
            print(f"  🔒 {line}")

        print("\n[4/7] Blindatura CONNECT su 'family-smart' e prova reale isolamento Livello 2...")
        with admin_eng.connect() as conn:
            conn.exec_driver_sql(f'GRANT ALL PRIVILEGES ON DATABASE "{PROD_DB}" TO "{ADMIN_USER}"')
            conn.exec_driver_sql(f'REVOKE CONNECT, TEMPORARY ON DATABASE "{PROD_DB}" FROM PUBLIC')
            conn.exec_driver_sql(f'REVOKE ALL PRIVILEGES ON DATABASE "{PROD_DB}" FROM {TEST_USER}')
        lvl2_evidence = run_level2_connect_isolation_probe(vita_test_pwd, secrets)
        print(f"  🔒 {lvl2_evidence}")

        print(f"\n[5/7] Preparazione database '{TEST_DB}' (SQL_ASCII, owner={TEST_USER})...")
        with admin_eng.connect() as conn:
            db_exists = bool(
                conn.execute(text("SELECT EXISTS (SELECT 1 FROM pg_database WHERE datname = :d)"), {"d": TEST_DB}).scalar_one()
            )
            if db_exists and not refresh:
                raise RuntimeError(
                    f"Il database '{TEST_DB}' esiste gia'! Usa --refresh per ricrearlo da una copia fresca di produzione."
                )
            if db_exists and refresh:
                # Guardia esplicita anti-produzione prima di qualsiasi DROP DATABASE
                target_to_drop = TEST_DB
                if target_to_drop != "test-smart" or target_to_drop == PROD_DB:
                    raise RuntimeError(f"SAFETY ABORT: nome DB non valido per DROP: {target_to_drop!r}")
                conn.execute(
                    text(
                        "SELECT pg_terminate_backend(pid) FROM pg_stat_activity "
                        "WHERE datname = :d AND pid <> pg_backend_pid()"
                    ),
                    {"d": target_to_drop},
                )
                conn.exec_driver_sql(f'DROP DATABASE IF EXISTS "{target_to_drop}"')
                print(f"  ♻️  Vecchio database '{target_to_drop}' rimosso (--refresh)")

            conn.exec_driver_sql(
                f'CREATE DATABASE "{TEST_DB}" WITH OWNER = {TEST_USER} '
                "TEMPLATE = template0 ENCODING = 'SQL_ASCII' LC_COLLATE = 'C' LC_CTYPE = 'C'"
            )
            conn.exec_driver_sql(f'GRANT ALL PRIVILEGES ON DATABASE "{TEST_DB}" TO {TEST_USER}')
            conn.exec_driver_sql(f'REVOKE CONNECT, TEMPORARY ON DATABASE "{TEST_DB}" FROM PUBLIC')
        print(f"  ✅ Database '{TEST_DB}' creato (ENCODING=SQL_ASCII, OWNER={TEST_USER}, PUBLIC CONNECT revocato)")

        print(f"\n[6/7] Copia dati '{PROD_DB}' -> '{TEST_DB}' con {PG17_DOCKER_IMAGE} (zero fermo app)...")
        benign_warnings = dump_prod_and_restore_to_test(
            admin_password=admin_pwd,
            test_password=vita_test_pwd,
            secrets=secrets,
        )
        print("  ✅ pg_dump e pg_restore completati")
        if benign_warnings:
            print(f"  ℹ️  Oggetti di sistema ignorati (non-superuser, atteso: {len(benign_warnings)}):")
            for w in benign_warnings:
                print(f"     - {w}")

        print("\n[7/7] Verifica permessi 'PostGre' invariati e parita' 1:1 tra produzione e test-smart...")
        perm_after = snapshot_admin_permissions_on_prod(admin_pwd)
        if perm_before != perm_after:
            raise RuntimeError("ATTENZIONE: rilevata differenza nello snapshot permessi di 'PostGre'!")
        print("  ✅ Permessi dell'utente app 'PostGre' su 'family-smart': INVARIATI AL 100% (prima == dopo)")

        parity = verify_one_to_one_parity_and_ownership(admin_password=admin_pwd, test_password=vita_test_pwd)
        print(f"  ✅ alembic_version: family-smart={parity['prod_rev']} | test-smart={parity['test_rev']}")
        print(
            f"  ✅ Tabelle pubbliche: {parity['table_count']}/{parity['table_count']} "
            f"(tutte di proprieta' '{TEST_USER}') | Indici: {parity['test_idx_count']}/{parity['prod_idx_count']}"
        )
        print("  📊 Confronto conteggi tabelle principali (family-smart vs test-smart):")
        for tbl in KEY_SUMMARY_TABLES:
            if tbl in parity["prod_counts"]:
                p_cnt = parity["prod_counts"][tbl]
                t_cnt = parity["test_counts"][tbl]
                print(f"     - {tbl:<24} : {p_cnt:>8}  ->  {t_cnt:>8}")

        if parity["mismatched_counts"]:
            print(
                "  ℹ️  Differenze minime dovute ad attivita' live durante il dump senza fermo: "
                f"{parity['mismatched_counts']}"
            )
        else:
            print(f"  ✅ Parita' esatta 1:1 dei conteggi su tutte le {parity['table_count']} tabelle!")

        print("\n" + "=" * 74)
        print(" 🎉 SETUP COMPLETATO CON SUCCESSO — 'test-smart' PRONTO SU PROXMOX PG17")
        print(" Puoi verificare subito con: .\\alembic-test.bat current")
        print("=" * 74)
        return 0
    except Exception as exc:
        safe_msg = scrub_secrets(f"{type(exc).__name__}: {exc}", secrets)
        print(f"\n❌ [ERRORE SETUP] {safe_msg}", file=sys.stderr)
        return 1
    finally:
        admin_eng.dispose()


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Setup/Refresh sicuro di test-smart su PostgreSQL 17 Proxmox.")
    parser.add_argument(
        "--refresh",
        action="store_true",
        help="Ricrea test-smart da una copia aggiornata di family-smart (DROP + CREATE solo di test-smart).",
    )
    args = parser.parse_args(argv)
    return run_setup(refresh=args.refresh)


if __name__ == "__main__":
    raise SystemExit(main())
