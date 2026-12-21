"""
Entrypoint sicuro del container Docker `vxame14_backend`.

Responsabilita':
1. Mascherare sempre le credenziali del database (`***`) in ogni riga di log.
2. Attendere fino a 60s (ogni 3s) se il database non e' ancora raggiungibile all'avvio
   (es. riavvio Proxmox con LXC PostgreSQL che parte dopo l'LXC applicativo), SOLO su
   errori di connessione e MAI su migrazioni fallite.
3. Verificare stato revisione `alembic_version` ed eseguire `alembic upgrade head` PRIMA
   di avviare Uvicorn, senza mai fare `stamp head` su errore.
4. Consentire il rollback sicuro a un'immagine backend precedente quando il DB si trova
   a una revisione additiva piu' recente (`[BOOT][COMPAT]`).
5. Supportare `--migrate-only` per il pre-flight zero-downtime in `deploy_proxmox.sh`.
"""
from __future__ import annotations

import argparse
import os
import sys
import time
from collections.abc import Callable
from pathlib import Path
from typing import TextIO

from alembic import command
from alembic.config import Config as AlembicConfig
from alembic.runtime.migration import MigrationContext
from alembic.script import ScriptDirectory
from alembic.script.revision import ResolutionError
from alembic.util.exc import CommandError
from sqlalchemy import create_engine, inspect as sa_inspect, pool, text
from sqlalchemy.engine import Engine
from sqlalchemy.exc import InterfaceError, OperationalError

from backend.scripts.boot_utils import (
    ROOT_DIR,
    build_alembic_config,
    mask_database_url,
    sanitize_secret_text,
)

CORE_SCHEMA_TABLES: tuple[str, ...] = ("config", "config_codes", "users")
DEFAULT_DB_WAIT_SECONDS: float = 60.0
DEFAULT_DB_RETRY_INTERVAL_SECONDS: float = 3.0


def _emit(line: str, stream: TextIO) -> None:
    print(line, file=stream, flush=True)


def _ping_database(engine: Engine) -> None:
    with engine.connect() as conn:
        conn.execute(text("SELECT 1"))


def wait_for_database_connection(
    engine: Engine,
    *,
    raw_url: str,
    host_port: str,
    db_name: str,
    max_wait_seconds: float = DEFAULT_DB_WAIT_SECONDS,
    retry_interval_seconds: float = DEFAULT_DB_RETRY_INTERVAL_SECONDS,
    connect_check_fn: Callable[[Engine], None] = _ping_database,
    sleep_fn: Callable[[float], None] = time.sleep,
    clock_fn: Callable[[], float] = time.monotonic,
    out_stream: TextIO | None = None,
) -> None:
    """
    Attende che il database accetti connessioni (`SELECT 1`) fino a `max_wait_seconds`.
    Riprova esclusivamente su errori di connessione (`OperationalError`, `InterfaceError`, `OSError`).
    """
    stdout = out_stream if out_stream is not None else sys.stdout
    started_at = clock_fn()

    while True:
        try:
            connect_check_fn(engine)
            return
        except (OperationalError, InterfaceError, OSError) as conn_exc:
            elapsed = max(0.0, clock_fn() - started_at)
            remaining = max_wait_seconds - elapsed
            if remaining <= 0:
                raise
            step = min(retry_interval_seconds, remaining) if retry_interval_seconds > 0 else remaining
            safe_reason = sanitize_secret_text(f"{type(conn_exc).__name__}: {conn_exc}", raw_url)
            _emit(
                f"[BOOT] Database non raggiungibile ({host_port}/{db_name}), attendo il database... "
                f"nuovo tentativo tra {step:.0f}s ({elapsed:.0f}s/{max_wait_seconds:.0f}s): {safe_reason}",
                stdout,
            )
            sleep_fn(step)


def inspect_db_migration_state(engine: Engine) -> tuple[tuple[str, ...], bool]:
    """
    Legge le revisioni correnti da `alembic_version` (senza risolverle sullo `ScriptDirectory`)
    e verifica se le tabelle core dell'app esistono.
    """
    with engine.connect() as conn:
        mig_ctx = MigrationContext.configure(conn)
        current_heads = tuple(sorted(mig_ctx.get_current_heads()))
        existing_tables = set(sa_inspect(conn).get_table_names())
        core_present = all(tbl in existing_tables for tbl in CORE_SCHEMA_TABLES)
        return current_heads, core_present


def are_revisions_known(script_dir: ScriptDirectory, revisions: tuple[str, ...]) -> bool:
    """Restituisce `True` solo se tutte le revisioni del DB esistono nell'immagine corrente."""
    for rev in revisions:
        try:
            if script_dir.get_revision(rev) is None:
                return False
        except (ResolutionError, CommandError):
            return False
    return True


def _resolve_database_url(explicit_url: str | None) -> str:
    if explicit_url and explicit_url.strip():
        return explicit_url.strip()
    env_url = os.environ.get("DATABASE_URL", "").strip()
    if env_url:
        return env_url
    from backend.core.settings import get_settings

    return get_settings().database_url.strip()


def _resolve_float_env(name: str, default: float) -> float:
    raw = os.environ.get(name, "").strip()
    if not raw:
        return default
    try:
        return max(0.0, float(raw))
    except ValueError:
        return default


def run_boot_sequence(
    *,
    migrate_only: bool = False,
    target_url: str | None = None,
    ini_path: Path | None = None,
    script_location: Path | None = None,
    uvicorn_host: str = "0.0.0.0",
    uvicorn_port: str = "8000",
    max_wait_seconds: float | None = None,
    retry_interval_seconds: float | None = None,
    connect_check_fn: Callable[[Engine], None] = _ping_database,
    sleep_fn: Callable[[float], None] = time.sleep,
    clock_fn: Callable[[], float] = time.monotonic,
    upgrade_fn: Callable[[AlembicConfig, str], None] = command.upgrade,
    exec_fn: Callable[[str, list[str]], object] = os.execvp,
    out_stream: TextIO | None = None,
    err_stream: TextIO | None = None,
) -> int:
    """
    Esegue attesa DB (max 60s), verifica/migrazione Alembic e (se `migrate_only=False`) avvia Uvicorn.
    """
    stdout = out_stream if out_stream is not None else sys.stdout
    stderr = err_stream if err_stream is not None else sys.stderr
    resolved_wait = (
        max_wait_seconds
        if max_wait_seconds is not None
        else _resolve_float_env("BOOT_DB_WAIT_SECONDS", DEFAULT_DB_WAIT_SECONDS)
    )
    resolved_interval = (
        retry_interval_seconds
        if retry_interval_seconds is not None
        else _resolve_float_env("BOOT_DB_RETRY_INTERVAL_SECONDS", DEFAULT_DB_RETRY_INTERVAL_SECONDS)
    )

    raw_url = _resolve_database_url(target_url)
    masked_url, host_port, db_name = mask_database_url(raw_url)
    db_rev_label = "UNKNOWN"
    img_head_label = "UNKNOWN"

    engine: Engine | None = None
    try:
        alembic_cfg = build_alembic_config(raw_url, ini_path=ini_path, script_location=script_location)
        script_dir = ScriptDirectory.from_config(alembic_cfg)
        image_heads = tuple(sorted(script_dir.get_heads()))
        img_head_label = ",".join(image_heads) if image_heads else "NONE"

        engine = create_engine(raw_url, poolclass=pool.NullPool)
        wait_for_database_connection(
            engine,
            raw_url=raw_url,
            host_port=host_port,
            db_name=db_name,
            max_wait_seconds=resolved_wait,
            retry_interval_seconds=resolved_interval,
            connect_check_fn=connect_check_fn,
            sleep_fn=sleep_fn,
            clock_fn=clock_fn,
            out_stream=stdout,
        )
        db_revs, core_schema_present = inspect_db_migration_state(engine)

        if not db_revs and not core_schema_present:
            db_rev_label = "EMPTY"
        elif not db_revs:
            db_rev_label = "UNVERSIONED"
        else:
            db_rev_label = ",".join(db_revs)

        _emit(
            f"[BOOT] Host={host_port} | DB={db_name} | URL={masked_url} "
            f"| DB_Rev={db_rev_label} | Image_Head={img_head_label}",
            stdout,
        )

        if not db_revs and not core_schema_present:
            _emit(
                "[BOOT] Database vuoto rilevato (nessuno schema core presente): "
                "migrazioni Alembic saltate, delega bootstrap iniziale a system_boot.",
                stdout,
            )
        elif db_revs and set(db_revs) == set(image_heads):
            _emit(
                f"[BOOT] Schema gia' allineato a Image_Head ({img_head_label}). "
                "Nessuna migrazione da eseguire.",
                stdout,
            )
        elif db_revs and not are_revisions_known(script_dir, db_revs):
            _emit(
                f"[BOOT][COMPAT] WARNING: DB alla revisione {db_rev_label} piu' recente "
                f"dell'immagine ({img_head_label}), avvio in compatibilita' additiva.",
                stdout,
            )
        else:
            # Nessun retry qui: se una migrazione fallisce, si interrompe immediatamente.
            _emit(f"[BOOT] Avvio migrazione Alembic: {db_rev_label} -> {img_head_label}...", stdout)
            upgrade_fn(alembic_cfg, "head")
            post_revs, _ = inspect_db_migration_state(engine)
            post_label = ",".join(post_revs) if post_revs else img_head_label
            _emit(f"[BOOT] Migrazione Alembic completata con successo: DB_Rev={post_label}.", stdout)
    except BaseException as exc:
        if isinstance(exc, (KeyboardInterrupt, SystemExit)):
            raise
        safe_err = sanitize_secret_text(f"{type(exc).__name__}: {exc}", raw_url)
        _emit(
            f"[BOOT][FATAL] Avvio/migrazione backend fallita "
            f"(DB={host_port}/{db_name}, DB_Rev={db_rev_label}, Target={img_head_label}): {safe_err}",
            stderr,
        )
        _emit(
            "[BOOT][AZIONE RICHIESTA] Il backend NON e' stato avviato per proteggere "
            "l'integrita' dei dati (Docker riprovera' in automatico).\n"
            "  1) Ispeziona i log completi:   docker logs --tail 100 vita_backend\n"
            "  2) Verifica stato DB/Alembic:  docker compose -f docker-compose.proxmox.yml "
            "run --rm --no-deps backend python -m backend.scripts.container_entrypoint --migrate-only\n"
            "  3) Ripristino rapido versione precedente: bash rollback_proxmox.sh (modalita' [BOOT][COMPAT]).",
            stderr,
        )
        raise SystemExit(1) from exc
    finally:
        if engine is not None:
            engine.dispose()

    if migrate_only:
        _emit("[BOOT] Modalita' --migrate-only completata con successo.", stdout)
        return 0

    _emit(f"[BOOT] Avvio Uvicorn su {uvicorn_host}:{uvicorn_port}...", stdout)
    stdout.flush()
    stderr.flush()
    exec_fn("uvicorn", ["uvicorn", "backend.main:app", "--host", uvicorn_host, "--port", str(uvicorn_port)])
    return 0


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Entrypoint container Vita Backend con pre-flight Alembic sicuro.")
    parser.add_argument("--migrate-only", action="store_true", help="Verifica DB e migra Alembic senza avviare Uvicorn.")
    parser.add_argument("--host", default=os.environ.get("UVICORN_HOST", "0.0.0.0"))
    parser.add_argument("--port", default=os.environ.get("UVICORN_PORT", "8000"))
    return parser.parse_args(argv)


def main(argv: list[str] | None = None) -> int:
    args = parse_args(argv)
    return run_boot_sequence(migrate_only=args.migrate_only, uvicorn_host=args.host, uvicorn_port=str(args.port))


__all__ = [
    "ROOT_DIR",
    "are_revisions_known",
    "build_alembic_config",
    "inspect_db_migration_state",
    "main",
    "mask_database_url",
    "parse_args",
    "run_boot_sequence",
    "sanitize_secret_text",
    "wait_for_database_connection",
]


if __name__ == "__main__":
    raise SystemExit(main())
