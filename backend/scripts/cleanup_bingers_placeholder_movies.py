"""
CLI di bonifica (dry-run di default) per i 3 film segnaposto Bingers (`v15.9.13` — Opzione 5A).

Uso su `test-smart` (da PowerShell):
    $env:APP_ENV="test"; python -m backend.scripts.cleanup_bingers_placeholder_movies
    $env:APP_ENV="test"; python -m backend.scripts.cleanup_bingers_placeholder_movies --apply

Uso in Produzione (da PuTTY):
    docker exec vita_backend python -m backend.scripts.cleanup_bingers_placeholder_movies
    docker exec -it vita_backend python -m backend.scripts.cleanup_bingers_placeholder_movies --apply
"""
from __future__ import annotations

import argparse
import asyncio
import sys

from sqlalchemy import text
from sqlalchemy.engine import make_url

from backend.core.models import import_all_models

import_all_models()

from backend.core.database import SessionLocal, engine  # noqa: E402
from backend.domains.trackers.movie_placeholder_cleanup import (  # noqa: E402
    MoviePlaceholderCleanupPlan,
    analyze_placeholder_movies_cleanup,
    apply_placeholder_movies_cleanup,
    prefetch_missing_remap_targets,
)


def _masked_target() -> str:
    url = make_url(str(engine.url))
    host = url.host or "local"
    port = f":{url.port}" if url.port else ""
    return f"postgresql://{url.username or '?' }:***@{host}{port}/{url.database or '?'}"


def _print_plan(plan: MoviePlaceholderCleanupPlan, db_name: str, db_user: str) -> None:
    print(f"\n{'=' * 88}")
    print(
        f"ANTEPRIMA PULIZIA FILM SEGNAPOSTO BINGERS (v15.9.13 Opzione 5A)\n"
        f"Target: {_masked_target()} (db={db_name}, user={db_user})"
    )
    print(f"{'=' * 88}")

    if plan.is_already_clean:
        print("\n✅ Nessun film segnaposto presente in tmdb_movies (database già pulito).")
        return

    for it in plan.items:
        users_str = ", ".join(it.affected_usernames) or "nessuno"
        if it.action == "REMAP_TO_REAL_TMDB":
            target_note = "già in DB" if it.target_already_in_db else "da scaricare da TMDB prima della transazione"
            print(
                f"\n  • [{it.placeholder_tmdb_id}] {it.placeholder_title!r}\n"
                f"    Azione: RIMAPPA -> TMDB [{it.target_tmdb_id}] ({target_note})\n"
                f"    Utenti coinvolti: {users_str} | tracking={it.trackings_count}, "
                f"log={it.logs_count} (voti={it.rated_logs_count}, note={it.noted_logs_count}), "
                f"citazioni={it.quotes_count}, liste={it.list_items_count}"
            )
        else:
            print(
                f"\n  • [{it.placeholder_tmdb_id}] {it.placeholder_title!r}\n"
                f"    Azione: ELIMINA EXTRA CANCELLATO DA TMDB (film principale [{it.target_tmdb_id}] già 'watched')\n"
                f"    Utenti coinvolti: {users_str} | tracking={it.trackings_count}, "
                f"log={it.logs_count} (voti={it.rated_logs_count}, note={it.noted_logs_count}), "
                f"citazioni={it.quotes_count}, liste={it.list_items_count}"
            )
        for err in it.safety_errors:
            print(f"    ❌ BLOCCO SICUREZZA: {err}")

    if plan.unexpected_placeholders:
        print("\n  ❌ SEGNAPOSTO IMPREVISTI RILEVATI (blocco automatico):")
        for mid, title in plan.unexpected_placeholders:
            print(f"    - [{mid}] {title!r}")


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Bonifica Opzione 5A dei 3 film segnaposto Bingers (dry-run di default)."
    )
    parser.add_argument(
        "--apply",
        action="store_true",
        help="Applica le modifiche in un'unica transazione atomica dopo conferma 'SI'.",
    )
    parser.add_argument(
        "--confirm-si",
        action="store_true",
        help=argparse.SUPPRESS,
    )
    args = parser.parse_args()

    db = SessionLocal()
    try:
        db_name, db_user = db.execute(text("SELECT current_database(), current_user")).one()
        plan = analyze_placeholder_movies_cleanup(db)
        _print_plan(plan, str(db_name), str(db_user))
        # Chiude la transazione di sola lettura prima di qualsiasi chiamata HTTP a TMDB
        db.rollback()
    finally:
        db.close()

    if plan.is_already_clean:
        return 0

    if not plan.is_safe_to_apply:
        print("\n❌ Piano NON sicuro: nessuna modifica applicata.", file=sys.stderr)
        return 1

    if not args.apply:
        print("\n[DRY-RUN] Nessuna modifica scritta. Usa --apply per eseguire la pulizia.")
        return 0

    print("\nPre-caricamento metadati TMDB fuori transazione...")
    prefetched = asyncio.run(prefetch_missing_remap_targets(plan))
    for tid, raw in prefetched.items():
        print(
            f"  [TMDB OK] [{tid}] {raw.get('title')!r} "
            f"(uscita={raw.get('release_date')}, runtime={raw.get('runtime')} min)"
        )

    if not args.confirm_si:
        answer = input("\nDigita esattamente 'SI' per applicare in un'unica transazione atomica: ").strip()
        if answer != "SI":
            print("Operazione annullata dall'utente (nessuna modifica scritta).")
            return 1

    write_db = SessionLocal()
    try:
        summary = apply_placeholder_movies_cleanup(write_db, prefetched)
    finally:
        write_db.close()

    print(
        f"\n✅ PULIZIA COMPLETATA: film rimappati={summary['remapped_movies']}, "
        f"visioni rimappate={summary['remapped_logs']}, extra eliminati={summary['deleted_extras']}."
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
