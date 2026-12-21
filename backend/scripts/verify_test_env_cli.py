"""
Pre-flight CLI guard invocata da `alembic-test.bat`.
Blocca immediatamente l'esecuzione se `current_database() != 'test-smart'`
oppure `current_user != 'vita_test'`.
"""
from __future__ import annotations

import os
import sys

os.environ["APP_ENV"] = "test"

from sqlalchemy import create_engine, pool, text  # noqa: E402

from backend.core.settings import get_settings  # noqa: E402
from backend.scripts.boot_utils import mask_database_url, sanitize_secret_text  # noqa: E402


def verify_test_alembic_target(target_url: str | None = None) -> int:
    raw_url = (target_url or get_settings().database_url).strip()
    masked_url, _, _ = mask_database_url(raw_url)
    print(f"[Alembic TEST Guard] Target: {masked_url}")

    engine = create_engine(raw_url, poolclass=pool.NullPool)
    try:
        with engine.connect() as conn:
            row = conn.execute(text("SELECT current_database(), current_user")).one()
            current_db = str(row[0])
            current_usr = str(row[1])
    except Exception as exc:
        safe_err = sanitize_secret_text(f"{type(exc).__name__}: {exc}", raw_url)
        print(f"[SAFETY ABORT] Impossibile connettersi al DB di test: {safe_err}", file=sys.stderr)
        return 1
    finally:
        engine.dispose()

    if current_db != "test-smart" or current_usr != "vita_test":
        print(
            "[SAFETY ABORT] Rifiuto di avviare Alembic TEST! "
            f"Richiesti current_database()='test-smart' e current_user='vita_test', "
            f"rilevati current_database()={current_db!r} e current_user={current_usr!r}.",
            file=sys.stderr,
        )
        return 1

    print(f"[Alembic TEST Guard] OK: database='{current_db}', user='{current_usr}'")
    return 0


if __name__ == "__main__":
    raise SystemExit(verify_test_alembic_target())
