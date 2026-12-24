"""
Helper dedicati a `pg_dump` / `pg_restore` tramite container `postgres:17-alpine`
e classificazione dei warning di sistema (es. `COMMENT ON EXTENSION plpgsql`).
"""
from __future__ import annotations

import os
import shutil
import subprocess
import tempfile
from dataclasses import dataclass
from pathlib import Path

PROD_HOST = os.environ.get("VITA_PG_HOST", "192.168.11.15")
PROD_PORT = int(os.environ.get("VITA_PG_PORT", "5432"))
PROD_DB = "family-smart"
TEST_DB = "test-smart"
ADMIN_USER = "PostGre"
TEST_USER = "vita_test"
PG17_DOCKER_IMAGE = "postgres:17-alpine"

_BENIGN_RESTORE_PATTERNS: tuple[str, ...] = (
    'extension "plpgsql"',
    "extension plpgsql",
    'schema "public" already exists',
    "must be owner of extension plpgsql",
    "must be owner of schema public",
)


def scrub_secrets(text_msg: str, secrets: list[str]) -> str:
    cleaned = text_msg
    for s in sorted({x for x in secrets if x}, key=len, reverse=True):
        cleaned = cleaned.replace(s, "***")
    return cleaned


@dataclass
class RestoreClassification:
    benign_warnings: list[str]
    fatal_errors: list[str]


def classify_pg_restore_stderr(stderr_text: str) -> RestoreClassification:
    """
    Separa eventuali warning innocui di sistema (es. `COMMENT ON EXTENSION plpgsql`
    quando `pg_restore` gira come utente non-superuser `vita_test`) da errori reali.
    """
    if not stderr_text.strip():
        return RestoreClassification(benign_warnings=[], fatal_errors=[])

    blocks: list[str] = []
    current: list[str] = []
    for raw_line in stderr_text.splitlines():
        line = raw_line.strip()
        if not line:
            continue
        if line.startswith("pg_restore: warning: errors ignored on restore:"):
            continue
        if line.startswith("pg_restore: error:"):
            if current:
                blocks.append(" | ".join(current))
            current = [line]
        elif current:
            current.append(line)
        else:
            blocks.append(line)
    if current:
        blocks.append(" | ".join(current))

    benign: list[str] = []
    fatal: list[str] = []
    for blk in blocks:
        low = blk.lower()
        if any(pat in low for pat in _BENIGN_RESTORE_PATTERNS):
            benign.append(blk)
        elif low.startswith("pg_restore: error:") or "fatal:" in low or "error:" in low:
            fatal.append(blk)
    return RestoreClassification(benign_warnings=benign, fatal_errors=fatal)


def dump_prod_and_restore_to_test(
    *,
    admin_password: str,
    test_password: str,
    secrets: list[str],
) -> list[str]:
    """
    Esegue `pg_dump` in sola lettura da `"family-smart"` e `pg_restore` in `"test-smart"`
    come `vita_test` usando il container `postgres:17-alpine` (password solo in env di processo).
    """
    tmp_dir = Path(tempfile.mkdtemp(prefix="vita_pg17_sync_"))
    dump_mount = tmp_dir.as_posix()
    try:
        dump_env = {**os.environ, "PGPASSWORD": admin_password}
        dump_cmd = [
            "docker",
            "run",
            "--rm",
            "-e",
            "PGPASSWORD",
            "-v",
            f"{dump_mount}:/dump",
            PG17_DOCKER_IMAGE,
            "pg_dump",
            "-h",
            PROD_HOST,
            "-p",
            str(PROD_PORT),
            "-U",
            ADMIN_USER,
            "-d",
            PROD_DB,
            "--format=custom",
            "--no-owner",
            "--no-privileges",
            "--file=/dump/family_smart.dump",
        ]
        dump_res = subprocess.run(dump_cmd, env=dump_env, capture_output=True, text=True, check=False)
        if dump_res.returncode != 0:
            err = scrub_secrets(dump_res.stderr or dump_res.stdout, secrets)
            raise RuntimeError(f"pg_dump fallito (exit {dump_res.returncode}): {err}")

        restore_env = {**os.environ, "PGPASSWORD": test_password}
        restore_cmd = [
            "docker",
            "run",
            "--rm",
            "-e",
            "PGPASSWORD",
            "-v",
            f"{dump_mount}:/dump",
            PG17_DOCKER_IMAGE,
            "pg_restore",
            "-h",
            PROD_HOST,
            "-p",
            str(PROD_PORT),
            "-U",
            TEST_USER,
            "-d",
            TEST_DB,
            "--no-owner",
            "--no-privileges",
            "/dump/family_smart.dump",
        ]
        restore_res = subprocess.run(restore_cmd, env=restore_env, capture_output=True, text=True, check=False)
        classified = classify_pg_restore_stderr(scrub_secrets(restore_res.stderr or "", secrets))

        if restore_res.returncode >= 2 or classified.fatal_errors:
            details = "\n  ".join(classified.fatal_errors) or scrub_secrets(
                restore_res.stderr or restore_res.stdout, secrets
            )
            raise RuntimeError(f"pg_restore fallito (exit {restore_res.returncode}):\n  {details}")

        return classified.benign_warnings
    finally:
        shutil.rmtree(tmp_dir, ignore_errors=True)
