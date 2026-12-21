"""
Safety guardrail and shared constants for TV Series 100k stress test scripts.
HARD-BLOCKS execution unless connected strictly to `current_database() == 'test-smart'`
AS isolated non-superuser `current_user == 'vita_test'`.
"""
from __future__ import annotations

import os
import sys
from collections.abc import Callable
from datetime import datetime
from zoneinfo import ZoneInfo

from sqlalchemy import text
from sqlalchemy.orm import Session

ROME_TZ = ZoneInfo("Europe/Rome")
DAYTIME_START_HOUR = 8
DAYTIME_END_HOUR = 22

STRESS_SEED = 20261216
STRESS_USERNAME = "stress_series"
STRESS_EMAIL = "stress_series@test.local"
STRESS_PASSWORD = "StressSeries2026!"
DEFAULT_REAL_BENCH_USER = "dana.darc"

TMDB_ID_MIN = 900_000_000
TMDB_ID_MAX = 900_010_000
LONG_ANIME_TMDB_ID = 900_000_001

GIANT_IMPORT_DAY_ISO = "2025-08-15"
MEDIUM_IMPORT_DAYS = [
    ("2024-11-10", 2500),
    ("2025-02-02", 3500),
    ("2025-05-18", 5000),
]


def assert_test_smart_only(db: Session) -> str:
    """
    Abort immediately with RuntimeError if:
      - `APP_ENV != 'test'`
      - `current_database() != 'test-smart'`
      - `current_user != 'vita_test'`
    """
    app_env = os.environ.get("APP_ENV", "").strip().lower()
    if app_env != "test":
        raise RuntimeError(
            f"SAFETY ABORT: APP_ENV must be 'test' (got {app_env!r}). "
            "Stress test scripts NEVER run on prod/dev."
        )

    row = db.execute(text("SELECT current_database(), current_user")).one()
    current_db = str(row[0])
    current_usr = str(row[1])

    if current_db != "test-smart" or current_usr != "vita_test":
        raise RuntimeError(
            "SAFETY ABORT: Stress test scripts require current_database()='test-smart' "
            f"and current_user='vita_test' (got database={current_db!r}, user={current_usr!r})!"
        )
    return current_db


def enforce_evening_window_confirmation(
    script_name: str,
    *,
    argv: list[str] | None = None,
    now_rome: datetime | None = None,
    is_tty: bool | None = None,
    input_fn: Callable[[str], str] = input,
) -> None:
    """
    Since `test-smart` shares the PostgreSQL 17 server (`192.168.11.15`) with production,
    heavy seeding and benchmarks should run in the evening (`22:00-08:00` Europe/Rome).
    Between `08:00` and `22:00`, prints a warning and requires explicit `'SI'` confirmation
    (or `--allow-daytime` / `STRESS_ALLOW_DAYTIME=1` in non-interactive runs).
    """
    effective_argv = argv if argv is not None else sys.argv[1:]
    local_dt = now_rome.astimezone(ROME_TZ) if now_rome is not None else datetime.now(ROME_TZ)
    time_str = local_dt.strftime("%H:%M")

    print(
        f"[Stress Guard | {script_name}] Promemoria: 'test-smart' condivide PostgreSQL 17 "
        "(192.168.11.15) con la produzione -> lanciare seed e benchmark pesanti preferibilmente di sera (22:00-08:00)."
    )

    is_daytime = DAYTIME_START_HOUR <= local_dt.hour < DAYTIME_END_HOUR
    if not is_daytime:
        return

    if "--allow-daytime" in effective_argv or os.environ.get("STRESS_ALLOW_DAYTIME", "").strip() == "1":
        print(f"[Stress Guard | {script_name}] Fascia diurna ({time_str}) autorizzata esplicitamente.")
        return

    interactive = sys.stdin.isatty() if is_tty is None else is_tty
    if not interactive:
        raise SystemExit(
            f"[BLOCCO FASCIA DIURNA] Sono le {time_str} (fascia 08:00-22:00 Europe/Rome). "
            f"Rilancia '{script_name}' dopo le 22:00 oppure conferma da terminale interattivo (o --allow-daytime)."
        )

    answer = input_fn(
        f"⚠️  Sono le {time_str} (fascia diurna 08:00-22:00). "
        f"Vuoi avviare comunque '{script_name}' adesso? Digita 'SI' per continuare: "
    ).strip()
    if answer != "SI":
        print("Operazione annullata (fascia diurna).")
        raise SystemExit(1)
