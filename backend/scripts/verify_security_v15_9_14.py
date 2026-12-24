"""
Verifica finale post-deploy **in sola lettura** per `v15.9.14` (sicurezza server, ruoli DB,
assenza file `.env*` nell'immagine, mount Firebase e integrita' decifratura Time Capsules).

Esecuzione in PuTTY sull'LXC App (`192.168.11.14`):
    docker exec vita_backend python -m backend.scripts.verify_security_v15_9_14
"""
from __future__ import annotations

import hashlib
import json
from pathlib import Path
import sys

from cryptography.fernet import InvalidToken
from sqlalchemy import text

import backend.main  # noqa: F401 - registra modelli
from backend.core.database import SessionLocal
from backend.core.settings import get_settings
from backend.domains.time_capsules.crypto import _ENC_PREFIX, _get_fernet


def find_leaked_secret_files(app_root: Path) -> list[str]:
    """Restituisce eventuali file `.env*` reali trovati dentro l'immagine (esclusi `.example`)."""
    candidates = (
        list(app_root.glob(".env*"))
        + list(app_root.glob("backend/.env*"))
        + list(app_root.glob("frontend/.env*"))
    )
    return sorted(
        str(p.relative_to(app_root))
        for p in candidates
        if p.is_file() and not p.name.endswith(".example")
    )


def verify_time_capsules_decryption(db) -> tuple[int, int]:
    """
    Decifra in RAM tutte le righe `enc:v1:` in `time_capsules` (senza MAI stampare titoli/contenuti).
    Restituisce `(encrypted_fields_checked, invalid_token_errors)`.
    """
    rows = db.execute(text("SELECT id, title, content FROM public.time_capsules")).fetchall()
    fernet = _get_fernet()
    checked = 0
    failures = 0
    for _cid, title_val, content_val in rows:
        for field_val in (title_val, content_val):
            if isinstance(field_val, str) and field_val.startswith(_ENC_PREFIX):
                checked += 1
                token = field_val[len(_ENC_PREFIX) :]
                try:
                    _ = fernet.decrypt(token.encode("ascii"))
                except (InvalidToken, Exception):
                    failures += 1
    return checked, failures


def run_verification(*, app_root: Path = Path("/app")) -> int:
    errors: list[str] = []
    settings = get_settings()

    print("[Verifica Sicurezza v15.9.14] Avvio controlli in sola lettura...")
    secret_fp = hashlib.sha256(settings.secret_key.get_secret_value().encode("utf-8")).hexdigest()[:12]
    print(f"  1) APP_ENV={settings.app_env} | docs_enabled={settings.docs_enabled} | SECRET_KEY_SHA256[:12]={secret_fp}")
    if settings.app_env != "prod":
        errors.append(f"APP_ENV atteso 'prod', trovato {settings.app_env!r}")
    if settings.docs_enabled:
        errors.append("/docs risulta abilitato in produzione (atteso docs_enabled=False)")

    leaked = find_leaked_secret_files(app_root) if app_root.exists() else []
    print(f"  2) File .env* presenti dentro {app_root}: {len(leaked)}")
    if leaked:
        errors.append(f"Trovati file .env dentro il container: {leaked}")

    fb_path = Path(settings.firebase_credentials_path)
    fb_ok = fb_path.is_file() and fb_path.stat().st_size > 0
    if fb_ok:
        try:
            fb_ok = json.loads(fb_path.read_text(encoding="utf-8")).get("type") == "service_account"
        except Exception:
            fb_ok = False
    print(f"  3) Mount Firebase ({fb_path}): {'OK' if fb_ok else 'MANCANTE/INVALIDO'}")
    if not fb_ok:
        errors.append(f"Credenziali Firebase non valide o mancanti in {fb_path}")

    db = SessionLocal()
    try:
        db.execute(text("SET TRANSACTION READ ONLY"))
        db_name, db_user = db.execute(text("SELECT current_database(), current_user")).one()
        role_row = db.execute(
            text(
                "SELECT rolsuper, rolcreatedb, rolcreaterole, rolinherit "
                "FROM pg_catalog.pg_roles WHERE rolname = current_user"
            )
        ).one()
        print(
            f"  4) Connessione DB: database={db_name} | user={db_user} | "
            f"superuser={role_row[0]} | createdb={role_row[1]} | createrole={role_row[2]}"
        )
        if db_name != "family-smart":
            errors.append(f"Database atteso 'family-smart', trovato {db_name!r}")
        if db_user != "vita_app":
            errors.append(f"Utente DB atteso 'vita_app', trovato {db_user!r}")
        if any(bool(flag) for flag in role_row):
            errors.append(f"Il ruolo '{db_user}' ha ancora privilegi elevati: {tuple(role_row)}")

        unowned_cnt = int(
            db.execute(
                text(
                    "SELECT "
                    "(SELECT COUNT(*) FROM pg_catalog.pg_class c "
                    " JOIN pg_catalog.pg_namespace n ON n.oid = c.relnamespace "
                    " WHERE n.nspname = 'public' AND c.relkind IN ('r','p','S','v','m') "
                    " AND pg_catalog.pg_get_userbyid(c.relowner) <> 'vita_app') + "
                    "(SELECT COUNT(*) FROM pg_catalog.pg_proc p "
                    " JOIN pg_catalog.pg_namespace n ON n.oid = p.pronamespace "
                    " WHERE n.nspname = 'public' "
                    " AND pg_catalog.pg_get_userbyid(p.proowner) <> 'vita_app' "
                    " AND NOT EXISTS ("
                    "     SELECT 1 FROM pg_catalog.pg_depend dep "
                    "     WHERE dep.classid = 'pg_proc'::regclass AND dep.objid = p.oid AND dep.deptype = 'e'"
                    " ))"
                )
            ).scalar_one()
        )
        print(f"  5) Oggetti in public non posseduti da 'vita_app': {unowned_cnt}")
        if unowned_cnt != 0:
            errors.append(f"Ci sono {unowned_cnt} oggetti in public non di proprieta' vita_app")

        ro_row = db.execute(
            text("SELECT rolsuper, rolcanlogin, rolconfig FROM pg_catalog.pg_roles WHERE rolname = 'vita_readonly'")
        ).one_or_none()
        ro_cfg = list(ro_row[2] or []) if ro_row is not None else []
        ro_ok = (
            ro_row is not None
            and not bool(ro_row[0])
            and bool(ro_row[1])
            and any("default_transaction_read_only=on" in str(item) for item in ro_cfg)
        )
        print(f"  6) Ruolo 'vita_readonly': {'OK (read-only attivo)' if ro_ok else 'MANCANTE/NON PROTETTO'}")
        if not ro_ok:
            errors.append("Ruolo 'vita_readonly' mancante o privo di default_transaction_read_only=on")

        lower_pg = db.execute(
            text("SELECT rolcanlogin FROM pg_catalog.pg_roles WHERE rolname = 'postgre'")
        ).one_or_none()
        if lower_pg is not None and bool(lower_pg[0]):
            errors.append("Il ruolo inutilizzato 'postgre' (minuscolo) ha ancora LOGIN attivo (atteso NOLOGIN)")
        print(
            "  7) Ruolo minuscolo 'postgre': "
            + ("assente" if lower_pg is None else ("NOLOGIN OK" if not lower_pg[0] else "LOGIN ANCORA ATTIVO!"))
        )

        enc_checked, enc_failures = verify_time_capsules_decryption(db)
        print(f"  8) Decifratura Time Capsules (SECRET_KEY): campi cifrati verificati={enc_checked} | errori={enc_failures}")
        if enc_failures != 0:
            errors.append(f"Fallita la decifratura di {enc_failures} campi Time Capsule (SECRET_KEY non allineata!)")
    finally:
        db.close()

    if errors:
        print("\n❌ VERIFICA FALLITA:")
        for err in errors:
            print(f"   - {err}")
        return 1

    print("\nTUTTO OK")
    return 0


if __name__ == "__main__":
    raise SystemExit(run_verification())
