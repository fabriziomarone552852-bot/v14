"""
Guardia esplicita per i test di carico PostgreSQL 17 (`load100` e `shadow100`).

Questi due test sono OBBLIGATORI ma vanno eseguiti in un processo Python pulito e separato
subito dopo la suite normale per evitare interferenze di memoria/pool residue della suite.
Nella suite normale NON spariscono in silenzio: vengono segnalati esplicitamente come SKIPPED
con il comando esatto da lanciare.
"""
from __future__ import annotations

import os

import pytest

PG17_LOAD_ENV_VAR = "RUN_PG17_LOAD_TESTS"
PG17_LOAD_COMMAND = (
    "$env:APP_ENV='test'; $env:RUN_PG17_LOAD_TESTS='1'; "
    "python -m pytest backend/tests/test_pg17_load_100_v15_9_16.py "
    "backend/tests/test_pg17_shadow_repeatable_read_v15_9_19.py "
    "backend/tests/test_books_read_block4a_v15_10_0.py "
    "backend/tests/test_books_stats_oracle_pg17_block5_v15_10_0.py "
    "-k \"100_concurrent or 500_books_5000_sessions_benchmark\" -v"
)


def require_pg17_load_process() -> None:
    raw = os.getenv(PG17_LOAD_ENV_VAR, "").strip().lower()
    if raw not in ("1", "true", "yes"):
        pytest.skip(
            "Test di carico/velocità PG17 obbligatorio da eseguire in processo separato subito dopo la suite normale: "
            f"{PG17_LOAD_COMMAND}"
        )
