"""
Test unitari per le guardie di sicurezza dell'ambiente `test-smart` (Piano Opzione D):
1. `assert_test_smart_only`: blocca `family-smart`, blocca utenti diversi da `vita_test`
   (es. `PostGre`), blocca `APP_ENV != 'test'` e accetta solo `('test-smart', 'vita_test')`.
2. `enforce_evening_window_confirmation`: richiede conferma `'SI'` tra le `08:00` e le `22:00`
   (`Europe/Rome`), procede senza blocco in fascia serale/notturna (`22:00-08:00`).
3. `classify_pg_restore_stderr`: gestisce senza blocchi il warning innocuo di `pg_restore`
   su `COMMENT ON EXTENSION plpgsql` (non-superuser) ma blocca errori reali sulle tabelle.
"""
from __future__ import annotations

from datetime import datetime
from unittest.mock import MagicMock

import pytest

from backend.scripts.setup_test_smart_helpers import (
    SQL_DB_PRIVS_BY_OID,
    SQL_PUBLIC_INDEXES_COUNT,
    SQL_PUBLIC_TABLES_AND_OWNERS,
    SQL_PUBLIC_TABLE_GRANT_COUNTS_BY_OID,
    SQL_SCHEMA_PRIVS_BY_OID,
    SQL_TABLE_PRIVS_SNAPSHOT_BY_OID,
    classify_pg_restore_stderr,
)
from backend.scripts.stress_env_guard import (
    ROME_TZ,
    assert_test_smart_only,
    enforce_evening_window_confirmation,
)


def _mock_db_returning(db_name: str, user_name: str) -> MagicMock:
    db = MagicMock()
    db.execute.return_value.one.return_value = (db_name, user_name)
    return db


def test_assert_test_smart_only_enforces_db_and_vita_test_user(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("APP_ENV", "test")

    # Caso valido: test-smart + vita_test
    ok_db = _mock_db_returning("test-smart", "vita_test")
    assert assert_test_smart_only(ok_db) == "test-smart"

    # Caso bloccato 1: database di produzione family-smart
    prod_db = _mock_db_returning("family-smart", "vita_test")
    with pytest.raises(RuntimeError, match="SAFETY ABORT"):
        assert_test_smart_only(prod_db)

    # Caso bloccato 2: test-smart ma con utente admin PostGre anziche' vita_test
    admin_on_test = _mock_db_returning("test-smart", "PostGre")
    with pytest.raises(RuntimeError, match="vita_test"):
        assert_test_smart_only(admin_on_test)

    # Caso bloccato 3: APP_ENV diverso da test
    monkeypatch.setenv("APP_ENV", "prod")
    with pytest.raises(RuntimeError, match="APP_ENV must be 'test'"):
        assert_test_smart_only(ok_db)


def test_evening_window_confirmation_blocks_daytime_and_allows_evening(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("STRESS_ALLOW_DAYTIME", raising=False)

    # Fascia serale (22:15 Europe/Rome) -> nessun prompt, nessun blocco
    evening_dt = datetime(2026, 12, 21, 22, 15, tzinfo=ROME_TZ)
    enforce_evening_window_confirmation(
        "stress_seed_series",
        argv=[],
        now_rome=evening_dt,
        is_tty=False,
        input_fn=lambda _p: (_ for _ in ()).throw(AssertionError("non deve chiedere conferma di sera")),
    )

    # Fascia diurna (14:30) non interattiva -> blocco automatico
    daytime_dt = datetime(2026, 12, 21, 14, 30, tzinfo=ROME_TZ)
    with pytest.raises(SystemExit):
        enforce_evening_window_confirmation(
            "stress_seed_series",
            argv=[],
            now_rome=daytime_dt,
            is_tty=False,
        )

    # Fascia diurna (14:30) interattiva con risposta 'NO' -> blocco
    with pytest.raises(SystemExit):
        enforce_evening_window_confirmation(
            "stress_seed_series",
            argv=[],
            now_rome=daytime_dt,
            is_tty=True,
            input_fn=lambda _p: "no",
        )

    # Fascia diurna (14:30) interattiva con risposta 'SI' -> consentito
    enforce_evening_window_confirmation(
        "stress_seed_series",
        argv=[],
        now_rome=daytime_dt,
        is_tty=True,
        input_fn=lambda _p: "SI",
    )


def test_classify_pg_restore_handles_plpgsql_comment_and_catches_table_errors() -> None:
    benign_stderr = (
        "pg_restore: error: could not execute query: ERROR:  must be owner of extension plpgsql\n"
        "Command was: COMMENT ON EXTENSION plpgsql IS 'PL/pgSQL procedural language';\n"
        "pg_restore: warning: errors ignored on restore: 1\n"
    )
    res_ok = classify_pg_restore_stderr(benign_stderr)
    assert len(res_ok.benign_warnings) == 1
    assert res_ok.fatal_errors == []

    real_failure_stderr = (
        "pg_restore: error: COPY failed for table \"users\": ERROR:  invalid input syntax\n"
        "pg_restore: warning: errors ignored on restore: 1\n"
    )
    res_bad = classify_pg_restore_stderr(real_failure_stderr)
    assert len(res_bad.fatal_errors) == 1


def _simulate_pg_planner_early_privilege_eval(sql_query: str) -> None:
    """
    Riproduce il comportamento dell'ottimizzatore di PostgreSQL 17 che valuta
    `has_*_privilege(...)` anche sulle righe di `pg_catalog` (es. `pg_statistic`)
    prima di applicare il filtro `schemaname = 'public'`.
    Se una query costruisce nomi testuali (`format('public.%I', ...)` o viste `pg_tables`)
    anziche' passare gli OID (`r.oid`, `c.oid`, `n.oid`, `d.oid`), solleva `UndefinedTable`.
    """
    import re

    low = sql_query.lower()
    if "pg_tables" in low or "pg_indexes" in low or "format(" in low:
        raise RuntimeError('UndefinedTable: relation "public.pg_statistic" does not exist')

    for fn_name, expected_oid_arg in (
        ("has_table_privilege", "c.oid"),
        ("has_schema_privilege", "n.oid"),
        ("has_database_privilege", "d.oid"),
    ):
        for match in re.finditer(rf"{fn_name}\s*\(([^)]+)\)", low):
            args = [a.strip() for a in match.group(1).split(",")]
            if len(args) != 3 or args[0] != "r.oid" or args[1] != expected_oid_arg:
                raise RuntimeError(
                    f"Chiamata non basata su OID rilevata in {fn_name}({match.group(1)}) -> "
                    'rischio UndefinedTable su "public.pg_statistic"'
                )


def test_privilege_queries_use_oids_and_prevent_pg_statistic_undefined_table() -> None:
    # 1) Verifica che la vecchia query testuale venga effettivamente intercettata dal simulatore
    broken_legacy_sql = """
    SELECT COUNT(*) FROM pg_tables
    WHERE schemaname = 'public'
      AND has_table_privilege(:u, format('public.%I', tablename), 'SELECT')
    """
    with pytest.raises(RuntimeError, match="public.pg_statistic"):
        _simulate_pg_planner_early_privilege_eval(broken_legacy_sql)

    # 2) Tutte le query reali di setup_test_smart_helpers devono usare esclusivamente OID
    for sql_const in (
        SQL_DB_PRIVS_BY_OID,
        SQL_SCHEMA_PRIVS_BY_OID,
        SQL_TABLE_PRIVS_SNAPSHOT_BY_OID,
        SQL_PUBLIC_TABLE_GRANT_COUNTS_BY_OID,
        SQL_PUBLIC_TABLES_AND_OWNERS,
        SQL_PUBLIC_INDEXES_COUNT,
    ):
        _simulate_pg_planner_early_privilege_eval(sql_const)

