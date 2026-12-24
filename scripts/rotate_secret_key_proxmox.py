#!/usr/bin/env python3
"""
Rotazione sicura una-tantum di `SECRET_KEY` in `/opt/vita/.env` su Proxmox (`192.168.11.14`)
(usa SOLO la standard library di Python 3 — zero segreti stampati, zero tracce in cronologia).

Garanzie obbligatorie:
  1. Interroga in SOLA LETTURA (`SET TRANSACTION READ ONLY`) il DB di produzione tramite
     `docker exec vita_backend` e verifica che `SELECT COUNT(*) FROM public.time_capsules` sia **0**.
     Se esistono Time Capsules (anche 1 sola) o la verifica fallisce, SI FERMA SUBITO (`exit 1`)
     senza modificare nulla.
  2. Salva una copia protetta `chmod 600` del vecchio file:
       `/opt/vita/.env.pre_secret_rotation_<YYYYMMDD_HHMMSS>.bak`
  3. Genera una nuova `SECRET_KEY` crittografica a 384 bit (`secrets.token_urlsafe(48)`, 64 caratteri)
     SENZA MAI MOSTRARLA a schermo, aggiorna atomicamente `/opt/vita/.env` (`chmod 600`) mantenendo
     intatte tutte le altre variabili e stampa solo le impronte `SHA-256[:12]` prima/dopo.
  4. Ricorda di ricreare **sia `backend` sia `frontend`** (`up -d --force-recreate backend frontend`)
     cosi' Nginx aggiorna anche l'IP interno del container `vita_backend`.
"""
from __future__ import annotations

import argparse
from datetime import datetime
import hashlib
import os
from pathlib import Path
import re
import secrets
import shutil
import stat
import subprocess
import sys

OPT_VITA_DIR = Path(os.environ.get("OPT_VITA_DIR", "/opt/vita"))
ENV_PATH = OPT_VITA_DIR / ".env"
CONTAINER_NAME = os.environ.get("VITA_CONTAINER_NAME", "vita_backend")

READONLY_CAPSULE_COUNT_PY = (
    "from sqlalchemy import text; "
    "from backend.core.database import engine; "
    "c = engine.connect(); "
    "c.exec_driver_sql('SET TRANSACTION READ ONLY'); "
    "cnt = int(c.execute(text('SELECT COUNT(*) FROM public.time_capsules')).scalar_one()); "
    "c.close(); "
    "print(f'CAPSULE_COUNT={cnt}')"
)


def _sha12(value: str) -> str:
    return hashlib.sha256(value.encode("utf-8")).hexdigest()[:12]


def _extract_secret_key(env_text: str) -> str:
    m = re.search(r"^SECRET_KEY=(.+)$", env_text, flags=re.MULTILINE)
    if not m:
        raise RuntimeError(f"Riga SECRET_KEY=... non trovata in {ENV_PATH}")
    raw = m.group(1).strip()
    if len(raw) >= 2 and raw[0] == raw[-1] and raw[0] in ("'", '"'):
        return raw[1:-1]
    return raw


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


def query_live_time_capsule_count(container_name: str = CONTAINER_NAME) -> int:
    proc = subprocess.run(
        ["docker", "exec", container_name, "python", "-c", READONLY_CAPSULE_COUNT_PY],
        capture_output=True,
        text=True,
        check=False,
    )
    if proc.returncode != 0:
        raise RuntimeError(
            f"Impossibile verificare time_capsules nel container '{container_name}' (rc={proc.returncode}): "
            f"{proc.stderr.strip() or proc.stdout.strip()}"
        )
    m = re.search(r"CAPSULE_COUNT=(\d+)", proc.stdout)
    if not m:
        raise RuntimeError(f"Output inatteso dal controllo time_capsules: {proc.stdout.strip()!r}")
    return int(m.group(1))


def rotate_secret_key(
    *,
    env_path: Path = ENV_PATH,
    container_name: str = CONTAINER_NAME,
    skip_interactive_confirm: bool = False,
) -> tuple[int, Path | None]:
    os.umask(0o077)
    print("=" * 74)
    print(" ROTAZIONE SICURA SECRET_KEY (GUARDIA 0 TIME CAPSULES) — Vita")
    print("=" * 74)

    if not env_path.is_file():
        print(f"❌ File {env_path} non trovato!", file=sys.stderr)
        return 1, None

    print(f"[1/4] Controllo in SOLA LETTURA di public.time_capsules tramite '{container_name}'...")
    try:
        capsule_count = query_live_time_capsule_count(container_name)
    except Exception as exc:
        print(f"❌ BLOCCO DI SICUREZZA: {exc}", file=sys.stderr)
        return 1, None

    print(f"  -> Righe presenti in public.time_capsules: {capsule_count}")
    if capsule_count != 0:
        print(
            f"❌ OPERAZIONE ANNULLATA: trovate {capsule_count} Time Capsules nel database!\n"
            "   Non e' consentito ruotare SECRET_KEY senza uno script dedicato di ricifratura.",
            file=sys.stderr,
        )
        return 1, None
    print("  ✅ Verificato: 0 Time Capsules presenti nel database.")

    if not skip_interactive_confirm:
        print("\nEffetto atteso della rotazione:")
        print("  - Tutti i token JWT attivi (PC e APK Android) scadranno e chiederanno un nuovo login.")
        print("  - Assicurati che i telefoni siano online (nessuna spunta offline in attesa nell'outbox).")
        confirm = input("\nConfermi la rotazione di SECRET_KEY? Scrivi esattamente 'SI': ").strip()
        if confirm != "SI":
            print("❌ Operazione annullata dall'utente. Nessuna modifica eseguita.")
            return 1, None

    old_text = env_path.read_text(encoding="utf-8")
    old_secret = _extract_secret_key(old_text)
    old_fp = _sha12(old_secret)

    ts = datetime.now().strftime("%Y%m%d_%H%M%S")
    backup_path = env_path.parent / f".env.pre_secret_rotation_{ts}.bak"
    print(f"\n[2/4] Salvataggio backup protetto in {backup_path} (chmod 600)...")
    shutil.copy2(env_path, backup_path)
    os.chmod(backup_path, 0o600)
    assert _sha12(_extract_secret_key(backup_path.read_text(encoding="utf-8"))) == old_fp
    bkp_mode = oct(stat.S_IMODE(backup_path.stat().st_mode))
    print(f"  ✅ Backup verificato (mode={bkp_mode}, OLD_SECRET_KEY_SHA256[:12]={old_fp})")

    print("\n[3/4] Generazione nuova SECRET_KEY crittografica (384 bit, mai mostrata a video)...")
    # token_urlsafe(48) produce 64 caratteri [A-Za-z0-9_-], privi di $, apici o backslash
    new_secret = secrets.token_urlsafe(48)
    assert len(new_secret) >= 64 and new_secret != old_secret
    new_text, replaced_cnt = re.subn(
        r"^SECRET_KEY=.*$",
        f"SECRET_KEY='{new_secret}'",
        old_text,
        flags=re.MULTILINE,
    )
    if replaced_cnt != 1:
        raise RuntimeError(f"Attesa esattamente 1 riga SECRET_KEY, trovate {replaced_cnt}")

    _write_atomic_600(env_path, new_text)
    re_read_secret = _extract_secret_key(env_path.read_text(encoding="utf-8"))
    new_fp = _sha12(re_read_secret)
    assert re_read_secret == new_secret and new_fp != old_fp
    env_mode = oct(stat.S_IMODE(env_path.stat().st_mode))
    print(f"  ✅ {env_path} aggiornato (mode={env_mode})")
    print(f"  ✅ OLD_SECRET_KEY_SHA256[:12]={old_fp} -> NEW_SECRET_KEY_SHA256[:12]={new_fp}")

    print("\n[4/4] Passi successivi obbligatori (ricrea SIA backend SIA frontend per aggiornare Nginx):")
    print("  cd /opt/docker-apps/vita")
    print("  docker compose -f docker-compose.proxmox.yml up -d --force-recreate backend frontend")
    print("  curl -i http://127.0.0.1:8000/health")
    print("  docker exec vita_backend python -m backend.scripts.verify_security_v15_9_14")
    print("\nPer tornare indietro (rollback istantaneo alla vecchia SECRET_KEY):")
    print(f"  cp -p {backup_path} {env_path} && chmod 600 {env_path}")
    print("  cd /opt/docker-apps/vita && docker compose -f docker-compose.proxmox.yml up -d --force-recreate backend frontend")
    print("=" * 74)
    return 0, backup_path


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Rotazione sicura SECRET_KEY in /opt/vita/.env (solo se 0 Time Capsules).")
    parser.add_argument("--yes", action="store_true", help="Salta la richiesta interattiva 'SI' (usato nei test automatici).")
    args = parser.parse_args(argv)
    rc, _ = rotate_secret_key(skip_interactive_confirm=bool(args.yes))
    return rc


if __name__ == "__main__":
    raise SystemExit(main())
