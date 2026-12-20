"""
Safety guardrail and shared constants for TV Series 100k stress test scripts.
HARD-BLOCKS execution on any environment or database other than `test-smart`.
"""
from __future__ import annotations

import os
from sqlalchemy import text
from sqlalchemy.orm import Session

STRESS_SEED = 20261216
STRESS_USERNAME = "stress_series"
STRESS_EMAIL = "stress_series@test.local"
STRESS_PASSWORD = "StressSeries2026!"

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
    Abort immediately with RuntimeError if APP_ENV != 'test' or if the live
    PostgreSQL `current_database()` is not strictly 'test-smart'.
    """
    app_env = os.environ.get("APP_ENV", "").strip().lower()
    if app_env != "test":
        raise RuntimeError(
            f"SAFETY ABORT: APP_ENV must be 'test' (got {app_env!r}). "
            "Stress test scripts NEVER run on prod/dev."
        )

    current_db = db.execute(text("SELECT current_database()")).scalar_one()
    if current_db != "test-smart":
        raise RuntimeError(
            f"SAFETY ABORT: Connected database is {current_db!r}, expected 'test-smart'!"
        )
    return str(current_db)
