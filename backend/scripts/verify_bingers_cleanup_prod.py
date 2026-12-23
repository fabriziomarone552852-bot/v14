"""
Verifica post-pulizia IN SOLA LETTURA per `v15.9.12.1` (Produzione & `test-smart`).

Uso da PuTTY:
    docker exec vita_backend python -m backend.scripts.verify_bingers_cleanup_prod

Garanzie:
- Imposta `SET TRANSACTION READ ONLY` a livello PostgreSQL e chiude con `rollback()` (zero scritture).
- Stampa in chiaro:
  1. Schema (`alembic_version = d2e3f4a5b6c7` + indice `uq_tmdb_episodes_series_season_ep`);
  2. Stati e contatori di `fap_distro` su *The Office (US)* (`186/186`), *Brooklyn Nine-Nine* (`152/152`) e *Mew Mew* (`0/52`);
  3. `coherence_mismatches`, `dirty` e `shadow_new_mismatches`;
  4. Esito finale `"TUTTO OK"` (exit 0) oppure elenco esplicito delle anomalie (exit 1).
"""
from __future__ import annotations

import sys
from datetime import datetime, timezone
from typing import Dict, List, Tuple

from sqlalchemy import func, select, text
from sqlalchemy.engine import make_url

from backend.core.models import import_all_models

import_all_models()

from backend.core.database import SessionLocal, engine  # noqa: E402
from backend.domains.trackers.models import (  # noqa: E402
    TMDBEpisode,
    TMDBSeries,
    UserSeriesTracking,
)
from backend.domains.trackers.progress_models import (  # noqa: E402
    UserSeriesProgressDirty,
)
from backend.domains.trackers.series_progress import (  # noqa: E402
    SeriesMetaInput,
    load_progress_and_watch_counts_for_metas,
)
from backend.domains.trackers.series_progress_diagnostics import (  # noqa: E402
    compare_progress_maps,
)
from backend.domains.trackers.series_progress_jobs import (  # noqa: E402
    _compare_stored_rows,
)
from backend.domains.trackers.series_progress_reader import (  # noqa: E402
    _query_stored_rows_for_user,
    load_progress_from_table,
)
from backend.domains.trackers.series_progress_store import (  # noqa: E402
    batch_compute_stored_rows,
    get_series_progress_mode,
)
from backend.domains.users.models import User  # noqa: E402

EXPECTED_FAP_SERIES: Tuple[Tuple[int, str, str, int, int], ...] = (
    (2316, "The Office (US)", "watched", 186, 186),
    (48891, "Brooklyn Nine-Nine", "watched", 152, 152),
    (46345, "Mew Mew - Amiche vincenti", "to_watch", 0, 52),
)


def _masked_target() -> str:
    url = make_url(str(engine.url))
    host = url.host or "local"
    port = f":{url.port}" if url.port else ""
    return f"postgresql://{url.username or '?' }:***@{host}{port}/{url.database or '?'}"


def main() -> int:
    issues: List[str] = []
    db = SessionLocal()
    try:
        conn = db.connection()
        if conn.dialect.name == "postgresql":
            conn.execute(text("SET TRANSACTION READ ONLY"))

        db_name, db_user = conn.execute(text("SELECT current_database(), current_user")).one()
        eff_mode = get_series_progress_mode(conn)
        print(
            f"[Verify v15.9.12.1 | READ-ONLY] Target={_masked_target()} "
            f"(db={db_name}, user={db_user}, mode={eff_mode})"
        )

        # 1. Schema & UNIQUE index check
        rev = conn.execute(text("SELECT version_num FROM alembic_version")).scalar_one_or_none()
        uq_idx = conn.execute(
            text(
                "SELECT indexname FROM pg_indexes "
                "WHERE schemaname='public' AND tablename='tmdb_episodes' "
                "AND indexname='uq_tmdb_episodes_series_season_ep'"
            )
        ).scalar_one_or_none()
        print(f"[Schema] alembic_version={rev} | unique_index={uq_idx or 'MANCANTE'}")
        if rev != "d2e3f4a5b6c7":
            issues.append(f"alembic_version attesa 'd2e3f4a5b6c7', trovata {rev!r}")
        if uq_idx != "uq_tmdb_episodes_series_season_ep":
            issues.append("Indice UNIQUE uq_tmdb_episodes_series_season_ep mancante su tmdb_episodes")

        # 2. fap_distro target series check
        fap = db.scalar(select(User).where(User.username == "fap_distro"))
        if fap is None:
            issues.append("Utente 'fap_distro' non trovato")
        else:
            stored_fap = _query_stored_rows_for_user(conn, fap.id, datetime.now(timezone.utc))
            print("\n[Stati fap_distro]")
            for sid, label, exp_status, exp_watched, exp_total in EXPECTED_FAP_SERIES:
                tr = db.scalar(
                    select(UserSeriesTracking).where(
                        UserSeriesTracking.user_id == fap.id,
                        UserSeriesTracking.series_tmdb_id == sid,
                    )
                )
                live_reg_total = int(
                    db.scalar(
                        select(func.count(TMDBEpisode.id)).where(
                            TMDBEpisode.series_tmdb_id == sid,
                            TMDBEpisode.season_number > 0,
                        )
                    )
                    or 0
                )
                pr = stored_fap.get(sid)
                st_val = tr.status if tr is not None else "MANCANTE"
                pw = pr.regular_episodes_watched if pr is not None else -1
                pt = pr.regular_episodes_total if pr is not None else -1
                ok_row = (
                    st_val == exp_status
                    and pw == exp_watched
                    and pt == exp_total
                    and live_reg_total == exp_total
                )
                badge = "OK" if ok_row else "ERRORE"
                print(
                    f"  - [{sid:5d}] {label:28s}: status={st_val:8s} | "
                    f"progress={pw}/{pt} (tmdb_episodes regolari={live_reg_total}) [{badge}]"
                )
                if not ok_row:
                    issues.append(
                        f"fap_distro [{sid}] {label}: trovato status={st_val}, progress={pw}/{pt}, "
                        f"live_total={live_reg_total} (atteso {exp_status}, {exp_watched}/{exp_total})"
                    )

        # 3. Read-only coherence check + dirty count + read-only shadow comparison across all users
        now_utc = datetime.now(timezone.utc)
        dirty_count = int(
            db.scalar(select(func.count()).select_from(UserSeriesProgressDirty)) or 0
        )
        if dirty_count != 0:
            issues.append(f"user_series_progress_dirty non vuota: {dirty_count} righe residue")

        tracked_uids = [
            int(u_id)
            for u_id in conn.execute(
                select(UserSeriesTracking.user_id).distinct().order_by(UserSeriesTracking.user_id.asc())
            )
            .scalars()
            .all()
        ]

        coherence_mismatches = 0
        shadow_new_mismatches = 0

        for uid in tracked_uids:
            trk_rows = conn.execute(
                select(
                    UserSeriesTracking.series_tmdb_id,
                    TMDBSeries.tmdb_status,
                    TMDBSeries.first_air_date,
                    UserSeriesTracking.status,
                    UserSeriesTracking.is_rewatching,
                    UserSeriesTracking.added_at,
                    UserSeriesTracking.updated_at,
                )
                .join(TMDBSeries, TMDBSeries.tmdb_id == UserSeriesTracking.series_tmdb_id)
                .where(UserSeriesTracking.user_id == uid)
            ).all()
            if not trk_rows:
                continue

            sids = [int(r[0]) for r in trk_rows]
            stored_map = _query_stored_rows_for_user(conn, uid, now_utc)
            expected_map = batch_compute_stored_rows(conn, uid, sids, computed_at=now_utc)

            # Orphans or missing or field diffs in user_series_progress
            orphan_sids = set(stored_map.keys()) - set(sids)
            coherence_mismatches += len(orphan_sids)
            for sid in sids:
                cur_row = stored_map.get(sid)
                if cur_row is None or _compare_stored_rows(cur_row, expected_map[sid]):
                    coherence_mismatches += 1

            # Read-only shadow comparison (legacy vs table at identical now_utc) for summary & diary/next
            metas = [
                SeriesMetaInput(
                    tmdb_id=int(r[0]),
                    tmdb_status=r[1],
                    first_air_date=r[2],
                    tracking_status=str(r[3]),
                    is_rewatching=bool(r[4]),
                    added_at=r[5],
                    updated_at=r[6],
                )
                for r in trk_rows
            ]
            u_dirty = any(
                int(d_sid) in set(sids)
                for d_sid in conn.execute(
                    select(UserSeriesProgressDirty.series_tmdb_id).where(
                        UserSeriesProgressDirty.user_id == uid
                    )
                )
                .scalars()
                .all()
            )
            can_read_table_ro = (
                not u_dirty
                and not orphan_sids
                and all(sid in stored_map for sid in sids)
            )
            if can_read_table_ro:
                for inc_plat in (True, False):
                    leg_map, _ = load_progress_and_watch_counts_for_metas(
                        db, uid, metas, now_utc=now_utc, include_platforms=inc_plat
                    )
                    tbl_map = load_progress_from_table(
                        db,
                        uid,
                        metas,
                        effective_now=now_utc,
                        include_platforms=inc_plat,
                        is_full_library=True,
                    )
                    diffs: Dict[int, object] = compare_progress_maps(
                        leg_map, tbl_map, compare_platforms=inc_plat
                    )
                    shadow_new_mismatches += len(diffs)
            else:
                shadow_new_mismatches += 1

        if coherence_mismatches != 0:
            issues.append(f"coherence_mismatches = {coherence_mismatches} (atteso 0)")
        if shadow_new_mismatches != 0:
            issues.append(f"shadow_new_mismatches = {shadow_new_mismatches} (atteso 0)")

        print(
            f"\n[Diagnostica] coherence_mismatches={coherence_mismatches} | "
            f"dirty={dirty_count} | shadow_new_mismatches={shadow_new_mismatches}"
        )

        if not issues:
            print("\n✅ TUTTO OK")
            return 0

        print("\n❌ VERIFICA FALLITA:", file=sys.stderr)
        for item in issues:
            print(f"  - {item}", file=sys.stderr)
        return 1
    finally:
        db.rollback()
        db.close()


if __name__ == "__main__":
    raise SystemExit(main())
