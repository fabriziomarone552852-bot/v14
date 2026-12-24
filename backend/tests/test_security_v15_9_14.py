"""
Test di sicurezza, igiene repository e controllo salute per `v15.9.14`
(`INFRA-003`, `INFRA-005`, `INFRA-006`, `INFRA-007`).
"""
from __future__ import annotations

import importlib.util
from pathlib import Path
import re

from fastapi import FastAPI
from fastapi.testclient import TestClient
import pytest

from backend.core.settings import Settings
from backend.domains.system_boot.guards import BOOT_PUBLIC_PATHS, _is_public_boot_path
import backend.main as main_mod
from backend.scripts.verify_security_v15_9_14 import find_leaked_secret_files

REPO_ROOT = Path(__file__).resolve().parents[2]


def test_health_endpoint_ok_and_degraded_without_leaking_details(monkeypatch):
    assert "/health" in BOOT_PUBLIC_PATHS
    assert _is_public_boot_path("/health") is True

    client = TestClient(main_mod.app)
    resp = client.get("/health")
    assert resp.status_code == 200
    assert resp.json() == {"status": "ok"}
    assert "no-store" in resp.headers.get("Cache-Control", "")

    # Simula un guasto DB con messaggio contenente un segreto fittizio: /health non deve MAI esporlo
    class _BrokenSession:
        def execute(self, *_args, **_kwargs):
            raise RuntimeError("psycopg fatal: password=SUPER_SECRET_SHOULD_NEVER_LEAK host=192.168.11.15")

        def close(self):
            pass

    import backend.core.database as db_mod

    monkeypatch.setattr(db_mod, "SessionLocal", lambda: _BrokenSession())
    resp_err = client.get("/health")
    assert resp_err.status_code == 503
    assert resp_err.json() == {"status": "degraded"}
    assert "SUPER_SECRET_SHOULD_NEVER_LEAK" not in resp_err.text
    assert "192.168.11.15" not in resp_err.text


def test_docs_closed_by_default_in_prod_and_open_in_dev_test():
    prod_settings = Settings(
        app_env="prod",
        database_url="postgresql+psycopg://vita_app:***@127.0.0.1:5432/family-smart",
        secret_key="a" * 32,
    )
    assert prod_settings.docs_enabled is False

    prod_override = Settings(
        app_env="prod",
        database_url="postgresql+psycopg://vita_app:***@127.0.0.1:5432/family-smart",
        secret_key="a" * 32,
        enable_api_docs=True,
    )
    assert prod_override.docs_enabled is True

    test_settings = Settings(
        app_env="test",
        database_url="postgresql+psycopg://vita_test:***@127.0.0.1:5432/test-smart",
        secret_key="b" * 32,
    )
    assert test_settings.docs_enabled is True

    # Verifica che FastAPI configurato come in prod risponda 404 su /docs, /redoc e /openapi.json
    prod_app = FastAPI(
        docs_url="/docs" if prod_settings.docs_enabled else None,
        redoc_url="/redoc" if prod_settings.docs_enabled else None,
        openapi_url="/openapi.json" if prod_settings.docs_enabled else None,
    )
    c = TestClient(prod_app)
    for path in ("/docs", "/redoc", "/openapi.json"):
        assert c.get(path).status_code == 404


def test_tracked_configs_contain_zero_secrets_and_dockerignore_blocks_env_and_firebase():
    compose_prod = (REPO_ROOT / "docker-compose.proxmox.yml").read_text(encoding="utf-8")
    assert "/opt/vita/.env" in compose_prod
    assert "${VITA_FIREBASE_FILE:-/opt/vita/firebase-service-account.json}:/app/firebase-service-account.json:ro" in compose_prod
    for forbidden in (
        "DATABASE_URL=",
        "SECRET_KEY=",
        "GOOGLE_CLIENT_SECRET=",
        "TMDB_API_KEY=",
        "TMDB_READ_ACCESS_TOKEN=",
        "BIG_BOOK_API_KEY=",
        "GOOGLE_BOOKS_API_KEY=",
    ):
        assert forbidden not in compose_prod, f"Trovata chiave sensibile in docker-compose.proxmox.yml: {forbidden}"

    for rel_file in (
        "docker-compose.yml",
        "auto_backup.sh",
        "alembic.proxmox.ini",
        "alembic-proxmox.bat",
        "alembic.localhost.ini",
        "cutover_sync_finale.sh",
        "migrate_data_qnap_to_proxmox.sh",
        "backend/SEEDDB.py",
        ".env.example",
    ):
        content = (REPO_ROOT / rel_file).read_text(encoding="utf-8")
        assert "GOCSPX-" not in content, f"Google client secret rilevato in {rel_file}"
        assert "AIzaSy" not in content, f"Google API key rilevata in {rel_file}"
        assert "eyJhbGciOiJIUzI1NiJ9." not in content, f"JWT token rilevato in {rel_file}"
        assert "PostGre-Server:5432/family-smart" not in content, f"Fallback password legacy rilevato in {rel_file}"
        assert "192.168.11.15:5432/family-smart" not in content or "CHANGE_ME" in content, (
            f"URL produzione non sanitizzato in {rel_file}"
        )

    dockerignore = (REPO_ROOT / ".dockerignore").read_text(encoding="utf-8")
    for required_pattern in (
        ".env",
        ".env.*",
        "backend/.env",
        "backend/.env.*",
        "frontend/.env",
        "frontend/.env.*",
        "firebase-service-account.json",
    ):
        assert required_pattern in dockerignore

    nginx_conf = "\n".join(
        line
        for line in (REPO_ROOT / "frontend" / "nginx.conf").read_text(encoding="utf-8").splitlines()
        if not line.strip().startswith("#")
    )
    assert "|health|" in nginx_conf
    assert "docs" not in nginx_conf
    assert "openapi" not in nginx_conf
    assert "redoc" not in nginx_conf


def test_no_alembic_migration_requires_postgresql_superuser():
    versions_dir = REPO_ROOT / "alembic" / "versions"
    migration_files = sorted(versions_dir.glob("*.py"))
    assert len(migration_files) >= 60

    forbidden_re = re.compile(
        r"\b(CREATE\s+EXTENSION|ALTER\s+SYSTEM|COPY\s+.+\s+PROGRAM|SUPERUSER)\b",
        re.IGNORECASE,
    )
    offenders: list[str] = []
    for mf in migration_files:
        txt = mf.read_text(encoding="utf-8")
        if forbidden_re.search(txt):
            offenders.append(mf.name)
    assert offenders == [], f"Migrazioni con istruzioni riservate a SUPERUSER: {offenders}"


def test_init_proxmox_env_dotenv_roundtrip_with_special_chars_and_leak_detector(tmp_path: Path):
    spec = importlib.util.spec_from_file_location(
        "init_proxmox_env_v15_9_14",
        REPO_ROOT / "scripts" / "init_proxmox_env_v15_9_14.py",
    )
    assert spec and spec.loader
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)

    tricky_secret = "s3cr$t#Key!With$Dollar_and'SingleQuote\"Double\\Backslash==12345"
    other_secret = "plain$Dollar#Hash@At:Colon/Slash?Query"
    env_file = tmp_path / ".env"
    env_file.write_text(
        "\n".join(
            [
                f"SECRET_KEY={mod._single_quote_dotenv(tricky_secret)}",
                f"NAS_PASSWORD={mod._single_quote_dotenv(other_secret)}",
            ]
        )
        + "\n",
        encoding="utf-8",
    )
    parsed = mod._parse_written_dotenv(env_file)
    assert parsed["SECRET_KEY"] == tricky_secret
    assert parsed["NAS_PASSWORD"] == other_secret

    # Verifica rilevatore file .env trapelati dentro /app
    (tmp_path / ".env.example").write_text("APP_ENV='prod'\n", encoding="utf-8")
    (tmp_path / "backend").mkdir()
    (tmp_path / "backend" / ".env.test").write_text("DATABASE_URL=***\n", encoding="utf-8")
    leaked = find_leaked_secret_files(tmp_path)
    assert ".env" in leaked
    assert str(Path("backend") / ".env.test") in leaked
    assert ".env.example" not in leaked


def test_notify_backup_failure_creates_permanent_system_alert_for_superusers(tmp_path: Path):
    from sqlalchemy import create_engine
    from sqlalchemy.orm import sessionmaker
    from backend.core.database import Base
    from backend.domains.notifications.models import Interaction
    from backend.domains.users.models import User
    from backend.scripts.notify_backup_failure import create_backup_failure_admin_alerts

    eng = create_engine(f"sqlite:///{tmp_path / 'notif_bkp.sqlite'}")
    Base.metadata.create_all(bind=eng)
    Session = sessionmaker(bind=eng)
    db = Session()
    try:
        admin = User(id=1, username="admin_su", email="admin@test.local", password_hash="***", is_superuser=True)
        normal = User(id=2, username="user_std", email="user@test.local", password_hash="***", is_superuser=False)
        db.add_all([admin, normal])
        db.commit()

        cnt = create_backup_failure_admin_alerts(db, freq="daily", reason="NT_STATUS_CONNECTION_REFUSED")
        assert cnt == 1

        alerts = db.query(Interaction).all()
        assert len(alerts) == 1
        assert alerts[0].recipient_id == 1
        assert alerts[0].interaction_type == "SYSTEM_ALERT"
        assert alerts[0].read_at is None
        assert "daily" in alerts[0].content
        assert "NT_STATUS_CONNECTION_REFUSED" in alerts[0].content
    finally:
        db.close()
        eng.dispose()
