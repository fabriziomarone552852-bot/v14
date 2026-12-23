"""
Verifica post-deploy e post-pulizia IN SOLA LETTURA per `v15.9.13` (Produzione & `test-smart`).

Uso da PuTTY:
    docker exec vita_backend python -m backend.scripts.verify_movies_cleanup_prod

Garanzie:
- Imposta `SET TRANSACTION READ ONLY` a livello PostgreSQL e chiude sempre con `rollback()`.
- Verifica:
  1. Schema Alembic `e3f4a5b6c7d8` e indice `ix_interactions_recipient_created_id`;
  2. `0` film segnaposto in `tmdb_movies` (e assenza di `1638523`, `1717644`, `1729698`);
  3. Presenza di `42949` (*Arthur e la guerra dei due mondi*) con metadati TMDB completi;
  4. Libreria di `dana.darc`: `42949` (`watched`, log >= 1) e `127585` (*X-Men - Giorni di un futuro passato*, `watched`, log >= 1);
  5. Endpoint `movies/summary` e `movies/full-stats` operativi su `dana.darc` e `fap_distro`, e `user_series_progress_dirty = 0`;
  6. Stampa esito finale `"✅ TUTTO OK"` (exit 0) oppure le anomalie riscontrate (exit 1).
"""
from __future__ import annotations

import sys
from datetime import datetime, timezone
from typing import List

from sqlalchemy import func, select, text
from sqlalchemy.engine import make_url

from backend.core.models import import_all_models

import_all_models()

from backend.core.database import SessionLocal, engine  # noqa: E402
from backend.domains.trackers import movie_stats_service, movie_summary_loader  # noqa: E402
from backend.domains.trackers.models import (  # noqa: E402
    TMDBMovie,
    UserMovieLog,
    UserMovieTracking,
)
from backend.domains.trackers.movie_placeholder_cleanup import (  # noqa: E402
    KNOWN_PLACEHOLDER_IDS,
    find_all_placeholder_movies,
)
from backend.domains.trackers.progress_models import UserSeriesProgressDirty  # noqa: E402
from backend.domains.users.models import User  # noqa: E402

EXPECTED_ALEMBIC_REV = "e3f4a5b6c7d8"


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
        print(
            f"[Verify v15.9.13 | READ-ONLY] Target={_masked_target()} "
            f"(db={db_name}, user={db_user})"
        )

        # 1. Schema & Notifications cursor index
        rev = conn.execute(text("SELECT version_num FROM alembic_version")).scalar_one_or_none()
        notif_idx = conn.execute(
            text(
                "SELECT indexname FROM pg_indexes "
                "WHERE schemaname='public' AND tablename='interactions' "
                "AND indexname='ix_interactions_recipient_created_id'"
            )
        ).scalar_one_or_none()
        print(f"[Schema] alembic_version={rev} | interactions_cursor_idx={notif_idx or 'MANCANTE'}")
        if rev != EXPECTED_ALEMBIC_REV:
            issues.append(f"alembic_version attesa {EXPECTED_ALEMBIC_REV!r}, trovata {rev!r}")
        if notif_idx != "ix_interactions_recipient_created_id":
            issues.append("Indice ix_interactions_recipient_created_id mancante su interactions")

        # 2. Zero placeholder movies & old IDs removed
        remaining_known = (
            db.execute(
                select(TMDBMovie.tmdb_id).where(
                    TMDBMovie.tmdb_id.in_(sorted(KNOWN_PLACEHOLDER_IDS))
                )
            )
            .scalars()
            .all()
        )
        all_placeholders = find_all_placeholder_movies(db)
        print(
            f"[Catalogo Film] vecchi_id_residui={list(remaining_known)} | "
            f"segnaposto_totali_in_tmdb_movies={len(all_placeholders)}"
        )
        if remaining_known:
            issues.append(f"ID segnaposto non ancora rimossi da tmdb_movies: {list(remaining_known)}")
        if all_placeholders:
            issues.append(f"Trovati film segnaposto in tmdb_movies: {all_placeholders}")

        # 3. Real Arthur 3 (42949) metadata check
        arthur = db.get(TMDBMovie, 42949)
        if arthur is None or not arthur.poster_path or not arthur.runtime:
            issues.append("Film TMDB 42949 (Arthur e la guerra dei due mondi) mancante o privo di metadati")
        else:
            print(
                f"[TMDB 42949] title={arthur.title!r} | release_date={arthur.release_date} | "
                f"runtime={arthur.runtime} min"
            )

        # 4. dana.darc & fap_distro verification
        now_utc = datetime.now(timezone.utc)
        dana = db.scalar(select(User).where(User.username == "dana.darc"))
        if dana is None:
            issues.append("Utente 'dana.darc' non trovato")
        else:
            for target_mid, label in (
                (42949, "Arthur e la guerra dei due mondi"),
                (127585, "X-Men - Giorni di un futuro passato"),
            ):
                trk = db.scalar(
                    select(UserMovieTracking).where(
                        UserMovieTracking.user_id == dana.id,
                        UserMovieTracking.movie_tmdb_id == target_mid,
                    )
                )
                log_cnt = int(
                    db.scalar(
                        select(func.count(UserMovieLog.id)).where(
                            UserMovieLog.user_id == dana.id,
                            UserMovieLog.movie_tmdb_id == target_mid,
                        )
                    )
                    or 0
                )
                st_str = trk.status if trk is not None else "MANCANTE"
                ok = st_str == "watched" and log_cnt >= 1
                print(
                    f"[dana.darc] [{target_mid:6d}] {label:36s}: "
                    f"status={st_str:8s} | logs={log_cnt} [{'OK' if ok else 'ERRORE'}]"
                )
                if not ok:
                    issues.append(
                        f"dana.darc [{target_mid}] {label}: status={st_str}, logs={log_cnt} (atteso watched, >=1)"
                    )

            dana_sum = movie_summary_loader.load_user_movie_summary_batch(db, dana)
            dana_stats = movie_stats_service.get_movie_full_stats(db, dana, now_utc=now_utc)
            print(
                f"[dana.darc] summary_count={len(dana_sum)} | "
                f"record_giorno={dana_stats.personal_records.get('max_movies_day')} "
                f"({dana_stats.personal_records.get('max_movies_in_day')} film)"
            )

        fap = db.scalar(select(User).where(User.username == "fap_distro"))
        if fap is not None:
            fap_sum = movie_summary_loader.load_user_movie_summary_batch(db, fap)
            fap_stats = movie_stats_service.get_movie_full_stats(db, fap, now_utc=now_utc)
            print(
                f"[fap_distro] summary_count={len(fap_sum)} | "
                f"by_hour_count={sum(int(v) for v in fap_stats.viewing_habits['by_hour'].values())}"
            )

        # 5. Confirm v15.9.11 series progress untouched
        dirty_series = int(
            db.scalar(select(func.count()).select_from(UserSeriesProgressDirty)) or 0
        )
        print(f"[Serie TV Progress] user_series_progress_dirty={dirty_series}")
        if dirty_series != 0:
            issues.append(f"user_series_progress_dirty non vuota: {dirty_series}")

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
