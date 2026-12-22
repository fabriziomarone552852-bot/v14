"""
Interruttore CLI d'emergenza per abilitare/disabilitare/verificare i 10 trigger DB
di Dirty Marking (`user_series_progress_dirty`) su tutte le connessioni del pool.

Uso:
    python -m backend.scripts.series_progress_triggers_ctl --status
    python -m backend.scripts.series_progress_triggers_ctl --disable
    python -m backend.scripts.series_progress_triggers_ctl --enable
"""
from __future__ import annotations

import argparse
import sys

import backend.main  # noqa: F401
from backend.core.database import SessionLocal
from backend.domains.trackers.progress_triggers_ddl import (
    get_triggers_health_status,
    set_progress_triggers_enabled,
)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Controllo trigger DB user_series_progress_dirty")
    group = parser.add_mutually_exclusive_group(required=True)
    group.add_argument("--status", action="store_true", help="Mostra stato attuale dei 10 trigger")
    group.add_argument("--disable", action="store_true", help="Disabilita tutti i 10 trigger (ALTER TABLE DISABLE TRIGGER)")
    group.add_argument("--enable", action="store_true", help="Riabilita i 10 trigger e marca dirty le serie tracciate")
    parser.add_argument(
        "--no-mark-dirty",
        action="store_true",
        help="Con --enable, non marcare tutte le coppie tracciate come dirty",
    )
    args = parser.parse_args(argv)

    db = SessionLocal()
    try:
        conn = db.connection()
        if args.status:
            st = get_triggers_health_status(conn)
            print(
                f"[Triggers Progressi Serie TV] Installati: {st['installed_count']}/{st['total_expected']} | "
                f"Abilitati: {st['enabled_count']}/{st['total_expected']} | "
                f"Tutti attivi: {st['all_enabled']}"
            )
            return 0

        target_enabled = bool(args.enable)
        set_progress_triggers_enabled(
            conn,
            enabled=target_enabled,
            mark_all_dirty_on_enable=not args.no_mark_dirty,
        )
        db.commit()
        st = get_triggers_health_status(db.connection())
        action_lbl = "ABILITATI" if target_enabled else "DISABILITATI"
        print(
            f"[Triggers Progressi Serie TV] {action_lbl} con successo -> "
            f"Abilitati: {st['enabled_count']}/{st['total_expected']} (all_enabled={st['all_enabled']})"
        )
        return 0
    finally:
        db.close()


if __name__ == "__main__":
    raise SystemExit(main())
