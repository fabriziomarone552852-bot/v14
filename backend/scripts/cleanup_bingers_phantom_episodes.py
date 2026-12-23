"""
CLI di bonifica (dry-run di default) per gli episodi segnaposto creati da vecchi import Bingers (`v15.9.12.1`).

Uso:
- Anteprima completa in sola lettura (default):
    $env:APP_ENV="test"; python -m backend.scripts.cleanup_bingers_phantom_episodes
- Anteprima singola serie:
    $env:APP_ENV="test"; python -m backend.scripts.cleanup_bingers_phantom_episodes --series 2316
- Applicazione atomica (richiede conferma interattiva `SI`):
    $env:APP_ENV="test"; python -m backend.scripts.cleanup_bingers_phantom_episodes --apply
"""
from __future__ import annotations

import argparse
import asyncio
import os
import sys
from collections import Counter
from pathlib import Path
from typing import List, Sequence

os.environ.setdefault("APP_ENV", "test")

import backend.main  # noqa: F401, E402
from sqlalchemy import text  # noqa: E402
from sqlalchemy.engine import make_url  # noqa: E402

from backend.core.database import SessionLocal, engine  # noqa: E402
from backend.domains.trackers.bingers_phantom_cleanup import (  # noqa: E402
    EpisodeActionPlan,
    SeriesCleanupPlan,
    analyze_bingers_phantom_cleanup,
    apply_bingers_phantom_cleanup,
)
from backend.domains.trackers.bingers_phantom_plan_diff import (  # noqa: E402
    export_cleanup_plan_snapshot,
    verify_plans_against_snapshot,
)


def _masked_target_banner() -> str:
    url = make_url(str(engine.url))
    host = url.host or "local"
    port = f":{url.port}" if url.port else ""
    dbname = url.database or "?"
    user = url.username or "?"
    return f"postgresql://{user}:***@{host}{port}/{dbname}"


def _format_remap_lines(actions: Sequence[EpisodeActionPlan], max_lines: int = 12) -> List[str]:
    remaps = [a for a in actions if a.action == "REMAP_TO_REAL_TMDB"]
    lines: List[str] = []
    if not remaps:
        return lines

    show_items = (
        remaps
        if len(remaps) <= max_lines
        else [*remaps[: max_lines // 2], *remaps[-(max_lines // 2) :]]
    )
    inserted_ellipsis = False
    for act in remaps:
        if act not in show_items:
            if not inserted_ellipsis:
                lines.append(
                    f"      ... ({len(remaps) - len(show_items)} episodi intermedi rimappati 1:1 con la stessa regola) ..."
                )
                inserted_ellipsis = True
            continue
        sc = act.src_coord
        tc = act.target_coord or (0, 0)
        rules_str = ", ".join(f"{u}:{r}" for u, r in sorted(act.user_merge_rules.items())) or "nessun log"
        lines.append(
            f"      S{sc[0]:02d}E{sc[1]:02d} (id={act.phantom_ep_id}) -> "
            f"S{tc[0]:02d}E{tc[1]:02d} (id={act.target_ep_id}, {act.target_title!r}) "
            f"[{act.remap_method}] | logs: {rules_str}"
        )
    return lines


def print_cleanup_preview(plans: Sequence[SeriesCleanupPlan], *, show_all_remaps: bool = False) -> None:
    reg_plans = [p for p in plans if any(a.src_coord[0] > 0 for a in p.episode_actions)]
    s0_only_plans = [p for p in plans if not any(a.src_coord[0] > 0 for a in p.episode_actions)]

    print(f"\n{'=' * 92}")
    print(f"ANTEPRIMA PULIZIA EPISODI SEGNAPOSTO BINGERS — Target: {_masked_target_banner()}")
    print(f"Serie con segnaposto regolari (S>0): {len(reg_plans)} | Serie con soli segnaposto S00: {len(s0_only_plans)}")
    print(f"{'=' * 92}")

    global_counts: Counter[str] = Counter()
    for p in plans:
        for a in p.episode_actions:
            key = f"{a.action} ({'S>0' if a.src_coord[0] > 0 else 'S00'})"
            global_counts[key] += 1

    print("\n[1] SERIE CON EPISODI REGOLARI SEGNAPOSTO (S > 0):")
    for p in reg_plans:
        by_act = Counter(a.action for a in p.episode_actions if a.src_coord[0] > 0)
        s0_act = Counter(a.action for a in p.episode_actions if a.src_coord[0] == 0)
        s0_note = f" | S00={dict(s0_act)}" if s0_act else ""
        print(
            f"\n  • [{p.series_tmdb_id}] {p.series_title} (TMDB: {p.tmdb_status}) "
            f"=> {p.series_classification} | Regolari={dict(by_act)}{s0_note}"
        )
        if p.unsafe_reason:
            print(f"    ⚠️ Motivo UNSAFE_SKIP: {p.unsafe_reason}")

        drops = [a for a in p.episode_actions if a.action == "DUPLICATE_OVERFLOW_DROP"]
        if drops:
            coords_s = ", ".join(f"S{a.src_coord[0]:02d}E{a.src_coord[1]:02d}" for a in drops[:16])
            more = f" (+{len(drops) - 16} altri)" if len(drops) > 16 else ""
            print(f"    Doppioni eliminabili ({len(drops)}): {coords_s}{more}")

        hyds = [a for a in p.episode_actions if a.action == "HYDRATE_IN_PLACE" and a.src_coord[0] > 0]
        if hyds:
            print(
                f"    Idratazione in-place da TMDB ({len(hyds)} ep.): "
                f"es. S{hyds[0].src_coord[0]:02d}E{hyds[0].src_coord[1]:02d} -> {hyds[0].target_title!r}"
            )

        for rline in _format_remap_lines(p.episode_actions, max_lines=(9999 if show_all_remaps else 10)):
            print(rline)

        for ui in p.user_impacts:
            st_arrow = (
                f"{ui.status_before} -> {ui.status_after}"
                if ui.status_before != ui.status_after
                else ui.status_before
            )
            log_delta = ui.logs_after - ui.logs_before
            print(
                f"    Utente {ui.username:11s}: stato [{st_arrow}] | "
                f"regolari {ui.reg_watched_before}/{ui.reg_total_before} -> {ui.reg_watched_after}/{ui.reg_total_after} | "
                f"log totali {ui.logs_before} -> {ui.logs_after} ({log_delta:+d})"
            )

    if s0_only_plans:
        print(f"\n[2] SERIE CON SOLI SPECIALI S00 SEGNAPOSTO ({len(s0_only_plans)} serie):")
        hydrated_s0_series = [
            p for p in s0_only_plans if any(a.action != "KEEP_UNMATCHED_S00" for a in p.episode_actions)
        ]
        kept_only_series = [
            p for p in s0_only_plans if all(a.action == "KEEP_UNMATCHED_S00" for a in p.episode_actions)
        ]
        for p in hydrated_s0_series:
            c_act = Counter(a.action for a in p.episode_actions)
            print(f"  • [{p.series_tmdb_id}] {p.series_title}: {dict(c_act)}")
            for rline in _format_remap_lines(p.episode_actions, max_lines=10):
                print(rline)
        if kept_only_series:
            total_kept = sum(len(p.episode_actions) for p in kept_only_series)
            sample_names = ", ".join(
                f"{p.series_title} ({len(p.episode_actions)})" for p in kept_only_series[:10]
            )
            more_s = f" ... (+{len(kept_only_series) - 10} serie)" if len(kept_only_series) > 10 else ""
            print(
                f"  • Mantenuti intatti per prudenza (`KEEP_UNMATCHED_S00`, 0 visioni perse): "
                f"{total_kept} speciali su {len(kept_only_series)} serie — es. {sample_names}{more_s}"
            )

    print("\n[3] RIEPILOGO GLOBALE AZIONI PREVISTE:")
    for k, v in sorted(global_counts.items()):
        print(f"  - {k:34s}: {v}")


def main(argv: List[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Pulizia episodi segnaposto Bingers (v15.9.12.1)")
    parser.add_argument("--series", type=int, default=None, help="Analizza/pulisci solo questo tmdb_id")
    parser.add_argument("--all-remaps", action="store_true", help="Stampa ogni singola riga di rimappatura senza abbreviazioni")
    parser.add_argument("--export-plan", type=str, default=None, help="Esporta il piano rilevato in un file JSON di riferimento")
    parser.add_argument("--verify-plan", type=str, default=None, help="Verifica che il piano coincida 1:1 con lo snapshot JSON approvato")
    parser.add_argument("--apply", action="store_true", help="Applica le modifiche (richiede conferma SI)")
    args = parser.parse_args(argv)

    db = SessionLocal()
    try:
        db_info = db.execute(text("SELECT current_database(), current_user")).fetchone()
        print(
            f"[Cleanup Bingers v15.9.12.1] Connesso a {_masked_target_banner()} (db={db_info[0]}, user={db_info[1]})",
            flush=True,
        )
        print("[Cleanup Bingers v15.9.12.1] Pre-fetch metadati TMDB (fuori transazione DB)...", flush=True)

        plans = asyncio.run(analyze_bingers_phantom_cleanup(db, only_series_id=args.series))
        if not plans:
            print("Nessun episodio segnaposto Bingers rilevato.", flush=True)
            return 0

        print_cleanup_preview(plans, show_all_remaps=args.all_remaps or (args.series is not None))

        if args.export_plan:
            out_p = Path(args.export_plan)
            export_cleanup_plan_snapshot(plans, out_p)
            print(f"\n[EXPORT] Piano salvato in: {out_p}")

        if args.verify_plan:
            snap_p = Path(args.verify_plan)
            if not snap_p.exists():
                print(f"\n❌ [VERIFY FALLITO] File snapshot non trovato: {snap_p}", file=sys.stderr)
                return 3
            ok, fatal_diffs, notes = verify_plans_against_snapshot(plans, snap_p)
            for n in notes:
                print(f"  ℹ️ Nota nuove visioni ammesse: {n}")
            if not ok:
                print("\n❌ [VERIFY FALLITO] Il piano corrente NON coincide con lo snapshot approvato:", file=sys.stderr)
                for fd in fatal_diffs:
                    print(f"  - {fd}", file=sys.stderr)
                print("Nessuna modifica applicata.", file=sys.stderr)
                return 3
            print(f"\n✅ [VERIFY OK] Tutte le {len(plans)} serie e tutte le azioni episodi coincidono 1:1 con {snap_p}!")

        if not args.apply:
            print("\n[DRY-RUN] Nessuna modifica scritta sul database. Passare --apply per eseguire.")
            return 0

        print(f"\n⚠️ Stai per applicare la pulizia su {_masked_target_banner()} (db={db_info[0]}).")
        ans = input("Digita esattamente SI per confermare: ").strip()
        if ans != "SI":
            print("Operazione annullata dall'utente.")
            return 1

        res = apply_bingers_phantom_cleanup(db, plans, run_coherence_check=True)
        changed_st = {k: v for k, v in res.status_transitions.items() if v[0] != v[1]}
        print("\n[APPLICATO CON SUCCESSO]")
        print(
            f"  Idratati in-place={res.hydrated_episodes} | Rimappati={res.remapped_episodes} | "
            f"Doppioni eliminati={res.dropped_overflow_episodes} | S00 mantenuti={res.kept_s00_episodes} | "
            f"Unsafe saltati={res.skipped_unsafe_episodes}"
        )
        print(
            f"  Log spostati={res.moved_logs} | Log doppi fusi={res.merged_duplicate_logs_dropped} | "
            f"Stati serie aggiornati={len(changed_st)}"
        )
        if res.coherence_verify_pass is not None:
            vp = res.coherence_verify_pass
            print(
                f"  Verifica coerenza user_series_progress: utenti={vp.checked_users}, "
                f"serie={vp.checked_series}, discrepanze_residue={vp.mismatches_fixed}"
            )
            if vp.mismatches_fixed != 0:
                print("❌ ATTENZIONE: rilevate discrepanze residue dopo la verifica!", file=sys.stderr)
                return 2
        return 0
    finally:
        db.close()


if __name__ == "__main__":
    raise SystemExit(main())
