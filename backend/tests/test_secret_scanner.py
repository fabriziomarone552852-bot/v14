"""
Test unitari e d'integrazione per la guardia anti-segreti `scripts/scan_secrets.py`
e per la configurazione pre-commit (`.githooks/pre-commit` + `.gitleaks.toml`).
"""
from __future__ import annotations

import importlib.util
from pathlib import Path
import subprocess
import sys

REPO_ROOT = Path(__file__).resolve().parents[2]


def _load_scanner():
    spec = importlib.util.spec_from_file_location(
        "scan_secrets",
        REPO_ROOT / "scripts" / "scan_secrets.py",
    )
    assert spec and spec.loader
    mod = importlib.util.module_from_spec(spec)
    sys.modules["scan_secrets"] = mod
    spec.loader.exec_module(mod)
    return mod


def test_forbidden_paths_block_env_keystores_dumps_and_backups_but_allow_examples():
    scanner = _load_scanner()

    for bad_path in (
        ".env",
        "backend/.env.prod",
        "frontend/.env.local",
        "frontend/android/app/my_release.keystore",
        "certs/server.pem",
        "certs/client.p12",
        "signing/release.jks",
        "pre_v15_9_14.dump",
        "backups/database/dump.json.gz",
        "firebase-service-account.json",
        "vita-firebase-adminsdk-1234.json",
        "scripts/client_secret_999.json",
        "token.json",
    ):
        hit = scanner.check_forbidden_path(bad_path)
        assert hit is not None, f"Il percorso vietato doveva essere bloccato: {bad_path}"

    for allowed_path in (
        ".env.example",
        "backend/.env.example",
        "frontend/.env.example",
        "docs/ENVIRONMENTS.md",
        "docker-compose.proxmox.yml",
    ):
        assert scanner.check_forbidden_path(allowed_path) is None


def test_scan_line_detects_real_secrets_and_redacts_values_never_printing_raw_secret():
    scanner = _load_scanner()

    fake_db_pwd = "MyRealDbPass_998877!"
    hits_db = scanner.scan_line(
        "docker-compose.proxmox.yml",
        12,
        f"DATABASE_URL=postgresql+psycopg://vita_app:{fake_db_pwd}@192.168.11.15:5432/family-smart",
    )
    assert len(hits_db) >= 1
    assert all(fake_db_pwd not in h.redacted_preview for h in hits_db)
    assert "***" in hits_db[0].redacted_preview

    fake_gsecret = "GOCSPX-" + "AbCdEfGhIjKlMnOpQrStUv1234"
    hits_go = scanner.scan_line("deploy.sh", 5, f"GOOGLE_CLIENT_SECRET={fake_gsecret}")
    assert len(hits_go) >= 1
    assert all(fake_gsecret not in h.redacted_preview for h in hits_go)

    fake_tmdb_jwt = (
        "eyJhbGciOiJIUzI1NiJ9."
        + "eyJhdWQiOiIxMjM0NTY3ODkwMTIzNDU2Nzg5MCIsInN1YiI6InRlc3QifQ."
        + "SflKxwRJSMeKKF2QT4fwpMeJf36POk6yJV_adQssw5c"
    )
    hits_jwt = scanner.scan_line("config.yml", 8, f"TMDB_READ_ACCESS_TOKEN={fake_tmdb_jwt}")
    assert len(hits_jwt) >= 1
    assert all(fake_tmdb_jwt not in h.redacted_preview for h in hits_jwt)

    # I riferimenti ${NOME_VARIABILE} e i file .env.example NON devono mai essere bloccati
    assert (
        scanner.scan_line(
            "docker-compose.proxmox.yml",
            10,
            "DATABASE_URL=postgresql+psycopg://vita_app:${DB_PASSWORD}@192.168.11.15:5432/family-smart",
        )
        == []
    )
    assert scanner.scan_line("auto_backup.sh", 20, 'NAS_PASSWORD="${NAS_PASSWORD:-}"') == []
    assert scanner.scan_line(".env.example", 3, "GOOGLE_CLIENT_SECRET='CHANGE_ME_GOOGLE_SECRET'") == []


def test_all_tracked_scan_currently_passes_with_zero_new_secrets():
    proc = subprocess.run(
        [sys.executable, str(REPO_ROOT / "scripts" / "scan_secrets.py"), "--all-tracked"],
        cwd=str(REPO_ROOT),
        capture_output=True,
        text=True,
        encoding="utf-8",
        check=False,
    )
    assert proc.returncode == 0, f"scan_secrets --all-tracked fallito:\n{proc.stdout}\n{proc.stderr}"
    assert "0 nuovi segreti" in proc.stdout


def test_pre_commit_hook_blocks_staged_secret_in_isolated_temp_git_repo(tmp_path: Path):
    """
    Simula esattamente cio' che esegue VS Code quando si preme 'Commit':
    un vero repository Git con `core.hooksPath` puntato a `.githooks`, dove:
      1) un commit con segreto viene BLOCCATO con exit code != 0 e messaggio oscurato (`***`);
      2) un commit pulito con `${NOME_VARIABILE}` passa regolarmente.
    """
    subprocess.run(["git", "init", str(tmp_path)], check=True, capture_output=True)
    subprocess.run(["git", "-C", str(tmp_path), "config", "user.email", "test@vita.local"], check=True)
    subprocess.run(["git", "-C", str(tmp_path), "config", "user.name", "Vita Test"], check=True)

    # Copia .githooks/pre-commit, .gitleaks.toml e scripts/scan_secrets.py nel repo temporaneo
    (tmp_path / ".githooks").mkdir()
    (tmp_path / "scripts").mkdir()
    (tmp_path / ".githooks" / "pre-commit").write_bytes((REPO_ROOT / ".githooks" / "pre-commit").read_bytes())
    (tmp_path / ".gitleaks.toml").write_bytes((REPO_ROOT / ".gitleaks.toml").read_bytes())
    (tmp_path / "scripts" / "scan_secrets.py").write_bytes((REPO_ROOT / "scripts" / "scan_secrets.py").read_bytes())
    subprocess.run(["git", "-C", str(tmp_path), "config", "core.hooksPath", ".githooks"], check=True)

    # 1) Tentativo di commit con un GOOGLE_CLIENT_SECRET reale fittizio -> DEVE FALLIRE!
    leaked_secret = "GOCSPX-" + "SimulatedLeakForPreCommitHook99"
    bad_yml = tmp_path / "docker-compose.yml"
    bad_yml.write_text(f"environment:\n  - GOOGLE_CLIENT_SECRET={leaked_secret}\n", encoding="utf-8")
    subprocess.run(["git", "-C", str(tmp_path), "add", "docker-compose.yml"], check=True)

    blocked = subprocess.run(
        ["git", "-C", str(tmp_path), "commit", "-m", "should be blocked"],
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
    )
    assert blocked.returncode != 0, "Il pre-commit hook doveva bloccare il commit con segreto!"
    assert "BLOCCO SICUREZZA SEGRETI" in blocked.stderr
    assert leaked_secret not in blocked.stderr, "L'errore non deve MAI stampare il segreto in chiaro!"
    assert "***" in blocked.stderr

    # 2) Correzione con ${GOOGLE_CLIENT_SECRET} -> il commit DEVE PASSARE!
    bad_yml.write_text("environment:\n  - GOOGLE_CLIENT_SECRET=${GOOGLE_CLIENT_SECRET}\n", encoding="utf-8")
    subprocess.run(["git", "-C", str(tmp_path), "add", "docker-compose.yml"], check=True)
    allowed = subprocess.run(
        ["git", "-C", str(tmp_path), "commit", "-m", "clean commit with env placeholder"],
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
    )
    assert allowed.returncode == 0, f"Il commit pulito doveva passare:\n{allowed.stderr}"
