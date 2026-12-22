"""
CLI una tantum post-deploy per popolare e verificare `user_series_progress` (`v15.9.11`).

Esecuzione in produzione sull'LXC App (`192.168.11.14`):
    docker exec vita_backend python -m backend.scripts.backfill_series_progress
"""
from __future__ import annotations

import sys
import time

import backend.main  # noqa: F401
from backend.core.database import SessionLocal
from backend.domains.trackers.series_progress_jobs import (
    run_series_progress_consistency_check,
)


def main() -> int:
    print("[Backfill Progressi Serie TV] Avvio controllo e popolamento completo...", flush=True)
    t0 = time.perf_counter()
    db = SessionLocal()
    try:
        res = run_series_progress_consistency_check(db, trigger_source="backfill_cli")
        if res is None:
            print(
                "[Backfill Progressi Serie TV] ATTENZIONE: un altro controllo di coerenza e' gia' in esecuzione.",
                file=sys.stderr,
                flush=True,
            )
            return 1
        elapsed = time.perf_counter() - t0
        print(
            f"[Backfill Progressi Serie TV] Completato in {elapsed:.2f} s | "
            f"Utenti: {res.checked_users} | "
            f"Serie controllate/popolate: {res.checked_series} (scritte: {res.reconciled_or_populated}) | "
            f"Discrepanze corrette: {res.mismatches_fixed} | "
            f"Orfani rimossi: {res.orphans_cleaned}",
            flush=True,
        )
        print(
            "[Backfill Progressi Serie TV] OK (esito registrato in series_progress_check_runs).",
            flush=True,
        )
        return 0
    finally:
        db.close()


if __name__ == "__main__":
    raise SystemExit(main())
