#!/usr/bin/env python3
"""
Inizializzazione sicura di `/opt/vita/.env` e `/opt/vita/firebase-service-account.json` (`chmod 600`)
sull'LXC App di Proxmox (`192.168.11.14`) — `v15.9.14` (usa SOLO la standard library di Python 3).

Esecuzione in PuTTY sull'LXC App (`192.168.11.14`):
    python3 /opt/docker-apps/vita/init_proxmox_env_v15_9_14.py

Garanzie di sicurezza:
  1. Estrae `SECRET_KEY` (e le API key esterne) direttamente dalla memoria del container `vita_backend`
     in esecuzione senza MAI stamparle a terminale, verificando il match bit-per-bit via SHA-256.
  2. Estrae `/app/firebase-service-account.json` dal container attivo in `/opt/vita/firebase-service-account.json`
     con permessi `600` (se non gia' presente in `/opt/vita/`).
  3. Chiede tramite `getpass` (invisibile, zero cronologia shell, zero argomenti CLI) la nuova password
     del ruolo DB `vita_app` e la nuova `NAS_PASSWORD` del QNAP.
  4. Costruisce `DATABASE_URL` con URL-encoding automatico e scrive `/opt/vita/.env` atomico con `0600`.
"""
from __future__ import annotations

import getpass
import hashlib
import json
import os
import shutil
import stat
import subprocess
import sys
from pathlib import Path
from urllib.parse import quote

OPT_VITA_DIR = Path(os.environ.get("OPT_VITA_DIR", "/opt/vita"))
ENV_PATH = OPT_VITA_DIR / ".env"
FIREBASE_PATH = OPT_VITA_DIR / "firebase-service-account.json"
DEPLOY_DIR = Path(os.environ.get("VITA_DEPLOY_DIR", "/opt/docker-apps/vita"))
OLD_COMPOSE = DEPLOY_DIR / "docker-compose.proxmox.yml"
COMPOSE_BACKUP = OPT_VITA_DIR / "docker-compose.proxmox.yml.pre_15_9_14.bak"
CONTAINER_NAME = os.environ.get("VITA_CONTAINER_NAME", "vita_backend")

CARRIED_KEYS: tuple[str, ...] = (
    "SECRET_KEY",
    "GOOGLE_CLIENT_ID",
    "GOOGLE_CLIENT_SECRET",
    "GOOGLE_REDIRECT_URI",
    "TMDB_API_KEY",
    "TMDB_READ_ACCESS_TOKEN",
    "BIG_BOOK_API_KEY",
    "GOOGLE_BOOKS_API_KEY",
)


def _single_quote_dotenv(value: str) -> str:
    """Racchiude il valore in apici singoli per Docker Compose / dotenv senza espansione di `$`."""
    if "\n" in value or "\r" in value:
        raise ValueError("Valore non valido: contiene caratteri di ritorno a capo.")
    if "'" in value:
        escaped = value.replace("\\", "\\\\").replace('"', '\\"').replace("$", "$$")
        return f'"{escaped}"'
    return f"'{value}'"


def _parse_written_dotenv(path: Path) -> dict[str, str]:
    parsed: dict[str, str] = {}
    for raw in path.read_text(encoding="utf-8").splitlines():
        line = raw.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        k, v = line.split("=", 1)
        k = k.strip()
        v = v.strip()
        if len(v) >= 2 and v[0] == "'" and v[-1] == "'":
            v = v[1:-1]
        elif len(v) >= 2 and v[0] == '"' and v[-1] == '"':
            v = v[1:-1].replace("$$", "$").replace('\\"', '"').replace("\\\\", "\\")
        parsed[k] = v
    return parsed


def _inspect_live_container_env(container_name: str) -> dict[str, str]:
    proc = subprocess.run(
        ["docker", "inspect", "-f", "{{json .Config.Env}}", container_name],
        capture_output=True,
        text=True,
        check=False,
    )
    if proc.returncode != 0:
        raise RuntimeError(
            f"Impossibile leggere l'ambiente del container attivo '{container_name}'. "
            "Assicurati che 'vita_backend' sia in esecuzione prima di lanciare questo script."
        )
    env_list = json.loads(proc.stdout.strip() or "[]")
    result: dict[str, str] = {}
    for item in env_list:
        if isinstance(item, str) and "=" in item:
            k, v = item.split("=", 1)
            result[k] = v
    return result


def _ensure_firebase_secret(container_name: str) -> None:
    if FIREBASE_PATH.is_file() and FIREBASE_PATH.stat().st_size > 0:
        os.chmod(FIREBASE_PATH, 0o600)
    else:
        tmp_fb = OPT_VITA_DIR / ".firebase.tmp.json"
        if tmp_fb.exists():
            tmp_fb.unlink()
        proc = subprocess.run(
            ["docker", "cp", f"{container_name}:/app/firebase-service-account.json", str(tmp_fb)],
            capture_output=True,
            text=True,
            check=False,
        )
        if proc.returncode != 0 or not tmp_fb.is_file():
            tmp_fb.unlink(missing_ok=True)
            raise RuntimeError(
                f"File Firebase non trovato in '{FIREBASE_PATH}' ne' estraibile da '{container_name}:/app/firebase-service-account.json'. "
                "Copialo prima in /opt/vita/firebase-service-account.json con scp."
            )
        os.chmod(tmp_fb, 0o600)
        tmp_fb.replace(FIREBASE_PATH)

    data = json.loads(FIREBASE_PATH.read_text(encoding="utf-8"))
    if data.get("type") != "service_account":
        raise RuntimeError(f"{FIREBASE_PATH} non sembra un JSON service_account Firebase valido!")
    os.chmod(FIREBASE_PATH, 0o600)


def _write_atomic_600(target: Path, content: str) -> None:
    tmp_path = target.parent / f".{target.name}.tmp.{os.getpid()}"
    fd = os.open(str(tmp_path), os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as fh:
            fh.write(content)
            fh.flush()
            os.fsync(fh.fileno())
        os.chmod(tmp_path, 0o600)
        tmp_path.replace(target)
        os.chmod(target, 0o600)
    finally:
        if tmp_path.exists():
            tmp_path.unlink(missing_ok=True)


def main() -> int:
    os.umask(0o077)
    print("=" * 72)
    print(" PREPARAZIONE SEGRETI /opt/vita — Vita v15.9.14")
    print("=" * 72)

    OPT_VITA_DIR.mkdir(parents=True, exist_ok=True)
    os.chmod(OPT_VITA_DIR, 0o700)

    if OLD_COMPOSE.is_file() and not COMPOSE_BACKUP.exists():
        shutil.copy2(OLD_COMPOSE, COMPOSE_BACKUP)
        os.chmod(COMPOSE_BACKUP, 0o600)
        print(f"  ✅ Backup compose precedente salvato in {COMPOSE_BACKUP} (chmod 600)")

    live_env = _inspect_live_container_env(CONTAINER_NAME)
    live_secret = live_env.get("SECRET_KEY", "").strip()
    if len(live_secret) < 16:
        print("❌ SECRET_KEY non trovata o troppo corta nel container attivo!", file=sys.stderr)
        return 1

    _ensure_firebase_secret(CONTAINER_NAME)
    fb_mode = oct(stat.S_IMODE(FIREBASE_PATH.stat().st_mode))
    print(f"  ✅ Firebase service account pronto: {FIREBASE_PATH} (mode={fb_mode})")

    db_user = input("\nUtente DB per l'app [invio per 'vita_app']: ").strip() or "vita_app"
    db_host = input("Host PostgreSQL 17 [invio per '192.168.11.15']: ").strip() or "192.168.11.15"
    db_pwd = getpass.getpass(f"Inserisci la NUOVA password DB per '{db_user}' (input nascosto): ").strip()
    if not db_pwd:
        print("❌ Password DB vuota. Operazione annullata.", file=sys.stderr)
        return 1
    db_pwd_confirm = getpass.getpass(f"Ripeti la password DB per '{db_user}' (conferma): ").strip()
    if db_pwd != db_pwd_confirm:
        print("❌ Le due password DB non coincidono.", file=sys.stderr)
        return 1

    nas_protocol = (
        input("\nProtocollo replica backup NAS QNAP ('smb' utente dedicato non-admin | 'ssh') [invio per 'smb']: ")
        .strip()
        .lower()
        or "smb"
    )
    if nas_protocol not in ("smb", "ssh"):
        print("❌ Protocollo NAS non valido (usa 'smb' o 'ssh').", file=sys.stderr)
        return 1
    nas_host = input("Host NAS QNAP per replica backup [invio per '192.168.11.20']: ").strip() or "192.168.11.20"
    default_nas_user = "vita_backup" if nas_protocol == "smb" else "admin"
    nas_share = ""
    if nas_protocol == "smb":
        nas_share = (
            input("Nome Cartella Condivisa SMB dedicata sul QNAP [invio per 'VitaBackups']: ").strip()
            or "VitaBackups"
        )
    nas_user = input(f"Utente NAS QNAP [invio per '{default_nas_user}']: ").strip() or default_nas_user
    nas_pwd = getpass.getpass(f"Inserisci la password NAS per '{nas_user}@{nas_host}' (input nascosto): ").strip()
    if not nas_pwd:
        print("❌ NAS_PASSWORD vuota. Operazione annullata.", file=sys.stderr)
        return 1
    nas_pwd_confirm = getpass.getpass(f"Ripeti la password NAS per '{nas_user}' (conferma): ").strip()
    if nas_pwd != nas_pwd_confirm:
        print("❌ Le due NAS_PASSWORD non coincidono.", file=sys.stderr)
        return 1

    encoded_db_pwd = quote(db_pwd, safe="")
    encoded_db_user = quote(db_user, safe="")
    database_url = (
        f"postgresql+psycopg://{encoded_db_user}:{encoded_db_pwd}@{db_host}:5432/family-smart?client_encoding=utf8"
    )

    lines: list[str] = [
        "# Generato da init_proxmox_env_v15_9_14.py — Permessi obbligatori: chmod 600",
        "APP_ENV='prod'",
        f"DATABASE_URL={_single_quote_dotenv(database_url)}",
    ]
    for key in CARRIED_KEYS:
        val = live_env.get(key, "")
        if val:
            lines.append(f"{key}={_single_quote_dotenv(val)}")

    lines.extend(
        [
            f"NAS_PROTOCOL={_single_quote_dotenv(nas_protocol)}",
            f"NAS_HOST={_single_quote_dotenv(nas_host)}",
        ]
    )
    if nas_share:
        lines.append(f"NAS_SHARE={_single_quote_dotenv(nas_share)}")
    lines.extend(
        [
            f"NAS_USER={_single_quote_dotenv(nas_user)}",
            f"NAS_PASSWORD={_single_quote_dotenv(nas_pwd)}",
            "ENABLE_API_DOCS='false'",
            "",
        ]
    )

    _write_atomic_600(ENV_PATH, "\n".join(lines))
    parsed_back = _parse_written_dotenv(ENV_PATH)

    live_fp = hashlib.sha256(live_secret.encode("utf-8")).hexdigest()[:12]
    file_fp = hashlib.sha256(parsed_back.get("SECRET_KEY", "").encode("utf-8")).hexdigest()[:12]
    if live_fp != file_fp:
        print(
            f"❌ ERRORE CRITICO: impronta SHA-256 di SECRET_KEY non coincide ({live_fp} != {file_fp})!",
            file=sys.stderr,
        )
        return 1

    env_mode = oct(stat.S_IMODE(ENV_PATH.stat().st_mode))
    print("\n" + "=" * 72)
    print(f" ✅ File segreti scritto: {ENV_PATH} (mode={env_mode})")
    print(f" ✅ Chiavi registrate ({len(parsed_back)}): {', '.join(parsed_back.keys())}")
    print(f" ✅ SECRET_KEY_FINGERPRINT: MATCH OK ({live_fp} == {file_fp})")
    print("=" * 72)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
