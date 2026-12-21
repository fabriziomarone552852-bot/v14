"""
Test automatici per `backend/scripts/container_entrypoint.py` e `system_boot/migrations.py`
(Piano `v15.9.10.1` — Installazione & Avvio Sicuro Backend):

1. Mascheramento password (`***`) in tutti i log `[BOOT]`, `[BOOT][COMPAT]` e `[BOOT][FATAL]`.
2. Upgrade normale `rev_a -> rev_b` eseguito PRIMA di `execvp("uvicorn")`.
3. Migrazione fallita -> `SystemExit(1)`, nessun `uvicorn` avviato, nessun `stamp("head")`,
   nessun retry e log `[BOOT][FATAL]` + `[BOOT][AZIONE RICHIESTA]`.
4. Rollback a immagine vecchia con DB piu' avanti (`DB_Rev` sconosciuta nello `ScriptDirectory`)
   -> log `[BOOT][COMPAT]` e avvio regolare sia in modalita' server sia con `--migrate-only`.
5. Database vuoto iniziale (`EMPTY`) -> nessuna migrazione forzata, delega pulita a `system_boot`.
6. Attesa del database all'avvio (fino a 60s ogni 3s con log `"attendo il database..."`) SOLO su
   errori di connessione e MAI su migrazioni fallite.
"""
from __future__ import annotations

import io
from pathlib import Path
from unittest.mock import patch

import pytest
from sqlalchemy import create_engine, inspect as sa_inspect, text
from sqlalchemy.engine import Engine
from sqlalchemy.exc import OperationalError

from backend.domains.system_boot import migrations as boot_migrations
from backend.scripts.container_entrypoint import (
    build_alembic_config,
    mask_database_url,
    run_boot_sequence,
    sanitize_secret_text,
)


def _create_isolated_alembic_env(base_dir: Path, *, include_broken_c: bool = False) -> tuple[Path, Path]:
    script_dir = base_dir / "alembic"
    versions_dir = script_dir / "versions"
    versions_dir.mkdir(parents=True)

    ini_path = base_dir / "alembic.ini"
    ini_path.write_text(
        f"[alembic]\nscript_location = {script_dir.as_posix()}\nsqlalchemy.url = sqlite:///:memory:\n",
        encoding="utf-8",
    )

    (script_dir / "env.py").write_text(
        "from alembic import context\n"
        "from sqlalchemy import engine_from_config, pool\n"
        "config = context.config\n"
        "url = config.attributes.get('target_url') or config.get_main_option('sqlalchemy.url')\n"
        "cfg_section = config.get_section(config.config_ini_section) or {}\n"
        "cfg_section['sqlalchemy.url'] = str(url)\n"
        "connectable = engine_from_config(cfg_section, prefix='sqlalchemy.', poolclass=pool.NullPool)\n"
        "with connectable.connect() as connection:\n"
        "    context.configure(connection=connection)\n"
        "    with context.begin_transaction():\n"
        "        context.run_migrations()\n",
        encoding="utf-8",
    )

    (versions_dir / "001_rev_a.py").write_text(
        "from alembic import op\nimport sqlalchemy as sa\n"
        "revision = 'rev_a'\ndown_revision = None\nbranch_labels = None\ndepends_on = None\n"
        "def upgrade() -> None:\n"
        "    op.create_table('sample_items', sa.Column('id', sa.Integer, primary_key=True))\n"
        "def downgrade() -> None:\n    op.drop_table('sample_items')\n",
        encoding="utf-8",
    )

    (versions_dir / "002_rev_b.py").write_text(
        "from alembic import op\nimport sqlalchemy as sa\n"
        "revision = 'rev_b'\ndown_revision = 'rev_a'\nbranch_labels = None\ndepends_on = None\n"
        "def upgrade() -> None:\n"
        "    op.add_column('sample_items', sa.Column('label', sa.String(50), nullable=True))\n"
        "def downgrade() -> None:\n    pass\n",
        encoding="utf-8",
    )

    if include_broken_c:
        (versions_dir / "003_rev_c_broken.py").write_text(
            "revision = 'rev_c'\ndown_revision = 'rev_b'\nbranch_labels = None\ndepends_on = None\n"
            "def upgrade() -> None:\n"
            "    raise RuntimeError('MIGRAZIONE INTERROTTA: duplicati rilevati nel pre-flight')\n"
            "def downgrade() -> None:\n    pass\n",
            encoding="utf-8",
        )

    return ini_path, script_dir


def _seed_core_tables(db_url: str, *, alembic_rev: str | None = None, create_sample_items: bool = False) -> None:
    engine = create_engine(db_url)
    try:
        with engine.begin() as conn:
            for tbl in ("config", "config_codes", "users"):
                conn.execute(text(f"CREATE TABLE {tbl} (id INTEGER PRIMARY KEY)"))
            if create_sample_items:
                conn.execute(text("CREATE TABLE sample_items (id INTEGER PRIMARY KEY)"))
            if alembic_rev is not None:
                conn.execute(text("CREATE TABLE alembic_version (version_num VARCHAR(32) NOT NULL)"))
                conn.execute(text("INSERT INTO alembic_version (version_num) VALUES (:rev)"), {"rev": alembic_rev})
    finally:
        engine.dispose()


def _read_current_rev(db_url: str) -> list[str]:
    engine = create_engine(db_url)
    try:
        with engine.connect() as conn:
            if "alembic_version" not in set(sa_inspect(conn).get_table_names()):
                return []
            return [str(r[0]) for r in conn.execute(text("SELECT version_num FROM alembic_version")).fetchall()]
    finally:
        engine.dispose()


def test_password_masked_in_url_and_fatal_logs(tmp_path: Path) -> None:
    secret_pwd = "SegretoTop2026%23!"
    raw_url = f"postgresql+psycopg://PostGre:{secret_pwd}@192.168.11.15:5432/family-smart?client_encoding=utf8"

    masked_url, host_port, db_name = mask_database_url(raw_url)
    assert "***" in masked_url
    assert "SegretoTop2026" not in masked_url
    assert host_port == "192.168.11.15:5432"
    assert db_name == "family-smart"

    leaked_exc_msg = f"OperationalError: failed auth for {raw_url} with pwd=SegretoTop2026#! and {secret_pwd}"
    cleaned_msg = sanitize_secret_text(leaked_exc_msg, raw_url)
    assert "SegretoTop2026" not in cleaned_msg
    assert "***" in cleaned_msg

    ini_path, script_dir = _create_isolated_alembic_env(tmp_path)
    out_buf, err_buf = io.StringIO(), io.StringIO()
    unreachable_url = "postgresql+psycopg://PostGre:SuperSecretPwd99@127.0.0.1:1/family-smart?connect_timeout=1"

    with pytest.raises(SystemExit) as exc_info:
        run_boot_sequence(
            migrate_only=True,
            target_url=unreachable_url,
            ini_path=ini_path,
            script_location=script_dir,
            max_wait_seconds=0.0,
            out_stream=out_buf,
            err_stream=err_buf,
        )

    assert exc_info.value.code == 1
    assert "SuperSecretPwd99" not in (out_buf.getvalue() + "\n" + err_buf.getvalue())
    assert "[BOOT][FATAL]" in err_buf.getvalue()
    assert "[BOOT][AZIONE RICHIESTA]" in err_buf.getvalue()


def test_normal_upgrade_runs_before_uvicorn_exec(tmp_path: Path) -> None:
    ini_path, script_dir = _create_isolated_alembic_env(tmp_path)
    db_url = f"sqlite:///{(tmp_path / 'upgrade_test.sqlite').as_posix()}"
    _seed_core_tables(db_url, alembic_rev="rev_a", create_sample_items=True)

    exec_calls: list[tuple[str, list[str], list[str]]] = []

    def fake_exec(file: str, args: list[str]) -> None:
        exec_calls.append((file, args, _read_current_rev(db_url)))

    out_buf, err_buf = io.StringIO(), io.StringIO()
    rc = run_boot_sequence(
        migrate_only=False,
        target_url=db_url,
        ini_path=ini_path,
        script_location=script_dir,
        exec_fn=fake_exec,
        out_stream=out_buf,
        err_stream=err_buf,
    )

    assert rc == 0
    assert err_buf.getvalue() == ""
    assert exec_calls == [("uvicorn", ["uvicorn", "backend.main:app", "--host", "0.0.0.0", "--port", "8000"], ["rev_b"])]

    engine = create_engine(db_url)
    try:
        with engine.connect() as conn:
            assert "label" in {c["name"] for c in sa_inspect(conn).get_columns("sample_items")}
    finally:
        engine.dispose()

    # Secondo avvio a schema gia' allineato: nessuna migrazione rieseguita
    upgrade_called = False
    out_buf_2 = io.StringIO()
    rc2 = run_boot_sequence(
        migrate_only=True,
        target_url=db_url,
        ini_path=ini_path,
        script_location=script_dir,
        upgrade_fn=lambda *_a, **_k: setattr(pytest, "_unused", None) or (_ for _ in ()).throw(AssertionError("unexpected upgrade")),
        out_stream=out_buf_2,
    )
    assert rc2 == 0
    assert not upgrade_called
    assert "Schema gia' allineato a Image_Head (rev_b)" in out_buf_2.getvalue()


def test_failed_migration_exits_immediately_without_retry_uvicorn_or_stamp(tmp_path: Path) -> None:
    ini_path, script_dir = _create_isolated_alembic_env(tmp_path, include_broken_c=True)
    db_url = f"sqlite:///{(tmp_path / 'broken_mig.sqlite').as_posix()}"
    _seed_core_tables(db_url, alembic_rev="rev_b", create_sample_items=True)

    exec_calls: list[str] = []
    sleeps: list[float] = []
    out_buf, err_buf = io.StringIO(), io.StringIO()

    with pytest.raises(SystemExit) as exc_info:
        run_boot_sequence(
            migrate_only=False,
            target_url=db_url,
            ini_path=ini_path,
            script_location=script_dir,
            sleep_fn=lambda s: sleeps.append(s),
            exec_fn=lambda f, _a: exec_calls.append(f),
            out_stream=out_buf,
            err_stream=err_buf,
        )

    assert exc_info.value.code == 1
    assert exec_calls == []
    assert sleeps == []  # Nessun retry sulle migrazioni fallite!
    assert _read_current_rev(db_url) == ["rev_b"]
    assert "[BOOT][FATAL]" in err_buf.getvalue()
    assert "[BOOT][AZIONE RICHIESTA]" in err_buf.getvalue()


def test_system_boot_run_alembic_upgrade_never_stamps_on_failure() -> None:
    with (
        patch.object(boot_migrations.command, "upgrade", side_effect=RuntimeError("DDL failure")),
        patch.object(boot_migrations.command, "stamp") as mock_stamp,
    ):
        with pytest.raises(RuntimeError, match="DDL failure"):
            boot_migrations.run_alembic_upgrade("sqlite:///:memory:")
        mock_stamp.assert_not_called()


def test_older_image_with_newer_db_starts_in_compat_mode(tmp_path: Path) -> None:
    ini_path, script_dir = _create_isolated_alembic_env(tmp_path)
    db_url = f"sqlite:///{(tmp_path / 'ahead_db.sqlite').as_posix()}"
    _seed_core_tables(db_url, alembic_rev="future_rev_v15_9_11", create_sample_items=True)

    def forbidden_upgrade(*_a: object, **_k: object) -> None:
        raise AssertionError("upgrade non deve essere invocato in modalita' [BOOT][COMPAT]")

    out_migrate, err_migrate = io.StringIO(), io.StringIO()
    assert (
        run_boot_sequence(
            migrate_only=True,
            target_url=db_url,
            ini_path=ini_path,
            script_location=script_dir,
            upgrade_fn=forbidden_upgrade,
            out_stream=out_migrate,
            err_stream=err_migrate,
        )
        == 0
    )
    assert "[BOOT][COMPAT] WARNING: DB alla revisione future_rev_v15_9_11" in out_migrate.getvalue()
    assert _read_current_rev(db_url) == ["future_rev_v15_9_11"]

    exec_calls: list[str] = []
    out_server = io.StringIO()
    assert (
        run_boot_sequence(
            migrate_only=False,
            target_url=db_url,
            ini_path=ini_path,
            script_location=script_dir,
            upgrade_fn=forbidden_upgrade,
            exec_fn=lambda f, _a: exec_calls.append(f),
            out_stream=out_server,
        )
        == 0
    )
    assert exec_calls == ["uvicorn"]


def test_empty_database_delegates_cleanly_to_system_boot(tmp_path: Path) -> None:
    ini_path, script_dir = _create_isolated_alembic_env(tmp_path)
    db_url = f"sqlite:///{(tmp_path / 'empty_fresh.sqlite').as_posix()}"

    exec_calls: list[str] = []
    out_buf, err_buf = io.StringIO(), io.StringIO()
    rc = run_boot_sequence(
        migrate_only=False,
        target_url=db_url,
        ini_path=ini_path,
        script_location=script_dir,
        upgrade_fn=lambda *_a, **_k: (_ for _ in ()).throw(AssertionError("no upgrade on EMPTY")),
        exec_fn=lambda f, _a: exec_calls.append(f),
        out_stream=out_buf,
        err_stream=err_buf,
    )
    assert rc == 0
    assert exec_calls == ["uvicorn"]
    assert "DB_Rev=EMPTY" in out_buf.getvalue()
    assert _read_current_rev(db_url) == []


def test_waits_for_db_up_to_60s_on_connection_errors_only(tmp_path: Path) -> None:
    ini_path, script_dir = _create_isolated_alembic_env(tmp_path)
    db_url = f"sqlite:///{(tmp_path / 'wait_db.sqlite').as_posix()}"
    _seed_core_tables(db_url, alembic_rev="rev_b", create_sample_items=True)

    # Caso A: DB non raggiungibile per i primi 3 tentativi (9s), poi risponde al 4° -> avvio regolare
    now = 0.0
    sleeps_ok: list[float] = []
    attempts = 0

    def flaky_connect(eng: Engine) -> None:
        nonlocal attempts
        attempts += 1
        if attempts <= 3:
            raise OperationalError("SELECT 1", {}, ConnectionRefusedError("connection refused"))
        with eng.connect() as conn:
            conn.execute(text("SELECT 1"))

    def fake_sleep_ok(sec: float) -> None:
        nonlocal now
        sleeps_ok.append(sec)
        now += sec

    exec_calls: list[str] = []
    out_ok, err_ok = io.StringIO(), io.StringIO()
    rc = run_boot_sequence(
        migrate_only=False,
        target_url=db_url,
        ini_path=ini_path,
        script_location=script_dir,
        max_wait_seconds=60.0,
        retry_interval_seconds=3.0,
        connect_check_fn=flaky_connect,
        sleep_fn=fake_sleep_ok,
        clock_fn=lambda: now,
        exec_fn=lambda f, _a: exec_calls.append(f),
        out_stream=out_ok,
        err_stream=err_ok,
    )
    assert rc == 0
    assert attempts == 4
    assert sleeps_ok == [3.0, 3.0, 3.0]
    assert out_ok.getvalue().count("attendo il database...") == 3
    assert exec_calls == ["uvicorn"]

    # Caso B: DB irraggiungibile per tutti i 60s -> [BOOT][FATAL] + exit 1 dopo 20 retry da 3s
    now_fail = 0.0
    sleeps_fail: list[float] = []

    def fake_sleep_fail(sec: float) -> None:
        nonlocal now_fail
        sleeps_fail.append(sec)
        now_fail += sec

    out_fail, err_fail = io.StringIO(), io.StringIO()
    with pytest.raises(SystemExit) as exc_info:
        run_boot_sequence(
            migrate_only=False,
            target_url=db_url,
            ini_path=ini_path,
            script_location=script_dir,
            max_wait_seconds=60.0,
            retry_interval_seconds=3.0,
            connect_check_fn=lambda _e: (_ for _ in ()).throw(
                OperationalError("SELECT 1", {}, ConnectionRefusedError("DB LXC down"))
            ),
            sleep_fn=fake_sleep_fail,
            clock_fn=lambda: now_fail,
            out_stream=out_fail,
            err_stream=err_fail,
        )
    assert exc_info.value.code == 1
    assert sum(sleeps_fail) == 60.0
    assert len(sleeps_fail) == 20
    assert "attendo il database..." in out_fail.getvalue()
    assert "[BOOT][FATAL]" in err_fail.getvalue()

    # Caso C: DB raggiungibile subito, ma la migrazione stessa lancia OperationalError -> ZERO retry!
    sleeps_mig: list[float] = []
    out_mig, err_mig = io.StringIO(), io.StringIO()
    db_mig_url = f"sqlite:///{(tmp_path / 'wait_mig_err.sqlite').as_posix()}"
    _seed_core_tables(db_mig_url, alembic_rev="rev_a", create_sample_items=True)
    with pytest.raises(SystemExit) as exc_mig:
        run_boot_sequence(
            migrate_only=False,
            target_url=db_mig_url,
            ini_path=ini_path,
            script_location=script_dir,
            max_wait_seconds=60.0,
            retry_interval_seconds=3.0,
            sleep_fn=lambda s: sleeps_mig.append(s),
            upgrade_fn=lambda *_a, **_k: (_ for _ in ()).throw(
                OperationalError("ALTER TABLE", {}, RuntimeError("syntax/DDL error"))
            ),
            out_stream=out_mig,
            err_stream=err_mig,
        )
    assert exc_mig.value.code == 1
    assert sleeps_mig == []
    assert "attendo il database..." not in out_mig.getvalue()
    assert "[BOOT][FATAL]" in err_mig.getvalue()


def test_real_repo_alembic_config_handles_percent_in_password() -> None:
    cfg = build_alembic_config("postgresql+psycopg://user:p%40ss%25word@127.0.0.1:5432/testdb")
    assert cfg.attributes["target_url"] == "postgresql+psycopg://user:p%40ss%25word@127.0.0.1:5432/testdb"
    assert cfg.get_main_option("sqlalchemy.url") == "postgresql+psycopg://user:p%40ss%25word@127.0.0.1:5432/testdb"
