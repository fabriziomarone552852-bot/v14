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
        "keystore.properties",
        "frontend/android/keystore.properties",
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
        "frontend/android/keystore.properties.example",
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
    assert scanner.scan_line("frontend/android/keystore.properties.example", 3, "storePassword=CHANGE_ME_KEYSTORE_PASSWORD") == []

    fake_ks_pwd = "RealKeystoreSecret_987654!"
    hits_ks = scanner.scan_line("custom_signing.properties", 2, f"storePassword={fake_ks_pwd}")
    assert len(hits_ks) >= 1
    assert all(fake_ks_pwd not in h.redacted_preview for h in hits_ks)


def test_all_tracked_scan_currently_passes_with_zero_new_secrets():
    scanner = _load_scanner()
    assert len(scanner.LEGACY_TRACKED_ALLOWLIST) == 0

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
    assert "Avviso legacy" not in proc.stdout
    assert "frontend/android/app/build.gradle" not in proc.stdout
    assert "frontend/android/app/smartagenda.keystore" not in proc.stdout
    assert "backups/" not in proc.stdout

    # Dopo INFRA-008 (v15.9.15) anche --all-tracked --strict deve passare con returncode == 0 e 0 eccezioni!
    strict_proc = subprocess.run(
        [sys.executable, str(REPO_ROOT / "scripts" / "scan_secrets.py"), "--all-tracked", "--strict"],
        cwd=str(REPO_ROOT),
        capture_output=True,
        text=True,
        encoding="utf-8",
        check=False,
    )
    assert strict_proc.returncode == 0, f"scan_secrets --strict fallito:\n{strict_proc.stdout}\n{strict_proc.stderr}"
    assert "0 nuovi segreti" in strict_proc.stdout
    assert strict_proc.stderr.strip() == ""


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


def test_pre_commit_hook_allows_git_rm_cached_of_forbidden_files_and_secret_removal(tmp_path: Path):
    """
    Verifica esplicita Punto 2: il pre-commit hook deve LASCIAR PASSARE la rimozione
    dall'indice Git (`git rm --cached`) di file vietati gia' tracciati (`backups/`,
    `smartagenda.keystore`, `.env`) e la rimozione di password hardcoded da `build.gradle`,
    senza cancellare i file dal disco locale.
    """
    subprocess.run(["git", "init", str(tmp_path)], check=True, capture_output=True)
    subprocess.run(["git", "-C", str(tmp_path), "config", "user.email", "test@vita.local"], check=True)
    subprocess.run(["git", "-C", str(tmp_path), "config", "user.name", "Vita Test"], check=True)

    (tmp_path / ".githooks").mkdir()
    (tmp_path / "scripts").mkdir()
    (tmp_path / ".githooks" / "pre-commit").write_bytes((REPO_ROOT / ".githooks" / "pre-commit").read_bytes())
    (tmp_path / ".gitleaks.toml").write_bytes((REPO_ROOT / ".gitleaks.toml").read_bytes())
    (tmp_path / "scripts" / "scan_secrets.py").write_bytes((REPO_ROOT / "scripts" / "scan_secrets.py").read_bytes())

    # Simula file storici preesistenti gia' committati prima dell'attivazione dell'hook (--no-verify)
    (tmp_path / "backups" / "database").mkdir(parents=True)
    bkp_file = tmp_path / "backups" / "database" / "backup_old.json.gz"
    bkp_file.write_bytes(b"fake-gzip-backup")

    (tmp_path / "frontend" / "android" / "app").mkdir(parents=True)
    ks_file = tmp_path / "frontend" / "android" / "app" / "smartagenda.keystore"
    ks_file.write_bytes(b"fake-keystore-binary")

    gradle_file = tmp_path / "frontend" / "android" / "app" / "build.gradle"
    gradle_file.write_text("signingConfigs { appSign { storePassword 'legacysecret' } }\n", encoding="utf-8")

    env_legacy = tmp_path / ".env.legacy"
    env_legacy.write_text("SECRET_KEY=legacy_real_secret_value_123456\n", encoding="utf-8")

    subprocess.run(["git", "-C", str(tmp_path), "add", "."], check=True)
    subprocess.run(
        ["git", "-C", str(tmp_path), "commit", "--no-verify", "-m", "historical commit with tracked secrets"],
        check=True,
        capture_output=True,
    )

    # Ora attiva l'hook pre-commit reale (come in VS Code) ed esegui git rm --cached + bonifica build.gradle
    subprocess.run(["git", "-C", str(tmp_path), "config", "core.hooksPath", ".githooks"], check=True)
    subprocess.run(["git", "-C", str(tmp_path), "rm", "-r", "--cached", "backups/"], check=True, capture_output=True)
    subprocess.run(
        ["git", "-C", str(tmp_path), "rm", "--cached", "frontend/android/app/smartagenda.keystore"],
        check=True,
        capture_output=True,
    )
    subprocess.run(["git", "-C", str(tmp_path), "rm", "--cached", ".env.legacy"], check=True, capture_output=True)
    gradle_file.write_text(
        "signingConfigs { appSign { storePassword System.getenv('KEYSTORE_PASSWORD') } }\n",
        encoding="utf-8",
    )
    subprocess.run(["git", "-C", str(tmp_path), "add", "frontend/android/app/build.gradle"], check=True)

    rm_commit = subprocess.run(
        ["git", "-C", str(tmp_path), "commit", "-m", "chore: untrack legacy backups and keystore"],
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
    )
    assert rm_commit.returncode == 0, f"Il pre-commit doveva lasciar passare git rm --cached!\n{rm_commit.stderr}"

    # Verifica che i file siano ancora intatti sul disco locale ma non piu' tracciati da Git
    assert bkp_file.is_file()
    assert ks_file.is_file()
    assert env_legacy.is_file()
    tracked_after = subprocess.check_output(
        ["git", "-C", str(tmp_path), "ls-files"],
        text=True,
        encoding="utf-8",
    ).splitlines()
    assert "backups/database/backup_old.json.gz" not in tracked_after
    assert "frontend/android/app/smartagenda.keystore" not in tracked_after
    assert ".env.legacy" not in tracked_after


def test_rotate_secret_key_aborts_if_capsules_exist_and_rotates_safely_when_zero(
    tmp_path: Path, monkeypatch, capsys
):
    """
    Verifica Punto 4 (`scripts/rotate_secret_key_proxmox.py`):
      - Se `time_capsules` > 0: si ferma subito (rc=1) senza modificare `.env` ne' creare backup.
      - Se `time_capsules` == 0: salva backup `.bak`, genera nuova `SECRET_KEY` >= 64 char senza MAI
        stamparla su stdout/stderr, lascia intatte tutte le altre chiavi e indica `backend frontend`.
    """
    spec = importlib.util.spec_from_file_location(
        "rotate_secret_key_proxmox",
        REPO_ROOT / "scripts" / "rotate_secret_key_proxmox.py",
    )
    assert spec and spec.loader
    rot = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(rot)

    old_secret = "OldHistoricalSecretKeyFromGit_MustNeverBePrinted_998877"
    env_file = tmp_path / ".env"
    initial_content = (
        "APP_ENV='prod'\n"
        "DATABASE_URL='postgresql+psycopg://vita_app:enc_pwd@192.168.11.15:5432/family-smart'\n"
        f"SECRET_KEY='{old_secret}'\n"
        "GOOGLE_BOOKS_API_KEY='AIzaSyFakeTestBookKey_123456789012345'\n"
        "BIG_BOOK_API_KEY='fake_big_book_key_abcdef123456'\n"
    )
    env_file.write_text(initial_content, encoding="utf-8")

    # Caso A: 2 Time Capsules presenti in produzione -> BLOCCO IMMEDIATO!
    monkeypatch.setattr(rot, "query_live_time_capsule_count", lambda _c="": 2)
    rc_blocked, bkp_none = rot.rotate_secret_key(env_path=env_file, skip_interactive_confirm=True)
    captured_blocked = capsys.readouterr()
    assert rc_blocked == 1
    assert bkp_none is None
    assert env_file.read_text(encoding="utf-8") == initial_content
    assert old_secret not in captured_blocked.out and old_secret not in captured_blocked.err

    # Caso B: 0 Time Capsules -> rotazione sicura + backup + 0 segreti stampati!
    monkeypatch.setattr(rot, "query_live_time_capsule_count", lambda _c="": 0)
    rc_ok, bkp_path = rot.rotate_secret_key(env_path=env_file, skip_interactive_confirm=True)
    captured_ok = capsys.readouterr()
    assert rc_ok == 0
    assert bkp_path is not None and bkp_path.is_file()
    assert bkp_path.read_text(encoding="utf-8") == initial_content

    updated_text = env_file.read_text(encoding="utf-8")
    new_secret = rot._extract_secret_key(updated_text)
    assert len(new_secret) >= 64
    assert new_secret != old_secret
    assert "GOOGLE_BOOKS_API_KEY='AIzaSyFakeTestBookKey_123456789012345'" in updated_text
    assert "BIG_BOOK_API_KEY='fake_big_book_key_abcdef123456'" in updated_text
    assert "up -d --force-recreate backend frontend" in captured_ok.out
    # NESSUNA delle due chiavi (ne' vecchia ne' nuova) deve mai apparire nell'output a terminale!
    for stream in (captured_ok.out, captured_ok.err):
        assert old_secret not in stream
        assert new_secret not in stream
