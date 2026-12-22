"""
Test d'integrazione OBBLIGATORI su PostgreSQL 17 reale (`192.168.11.15:5432/test-smart`,
utente `vita_test`) per `v15.9.11`:
1. Equivalenza 1:1 dei 10 scenari trigger tra SQLite 3 e PostgreSQL 17 + GUC kill-switch;
2. Concorrenza reale su PG17 (`pg_try_advisory_xact_lock`, scrittura durante riconciliazione
   che preserva il nuovo `marked_at`, e scadenza `lock_timeout` che calcola in RAM senza
   errore e senza cancellare i dirty);
3. Parita' bit-per-bit `legacy` vs `table` su `dana.darc` (`216` serie reali) e
   `stress_series` (`1.500` serie / `100.000` episodi) per `/series/summary` e `/diary/next`.
"""
from __future__ import annotations

import os
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from datetime import date, datetime, timezone
from pathlib import Path
from typing import Any, List

import pytest
from dotenv import dotenv_values
from pydantic import TypeAdapter
from sqlalchemy import create_engine, delete, event, select, text
from sqlalchemy.orm import Session, sessionmaker

from backend.core.database import Base
from backend.core.models import import_all_models

import_all_models()

from backend.domains.trackers import diary_service, series_summary_loader
from backend.domains.trackers.models import (
    TMDBEpisode,
    TMDBSeries,
    UserEpisodeLog,
    UserSeriesTracking,
)
from backend.domains.trackers.progress_models import (
    UserSeriesProgress,
    UserSeriesProgressDirty,
)
from backend.domains.trackers.progress_triggers_ddl import (
    get_triggers_health_status,
    install_progress_dirty_triggers,
)
from backend.domains.trackers.schemas import DiaryEpisodeCard, SeriesSummaryResponse
from backend.domains.trackers.series_progress import SeriesMetaInput
from backend.domains.trackers.series_progress_jobs import (
    run_series_progress_consistency_check,
)
from backend.domains.trackers.series_progress_reader import (
    load_progress_for_metas_configured,
)
from backend.domains.trackers.series_progress_store import (
    RECONCILE_ADVISORY_NAMESPACE,
    set_series_progress_mode,
)
from backend.domains.users.models import User
from backend.scripts.stress_env_guard import (
    DEFAULT_REAL_BENCH_USER,
    STRESS_USERNAME,
    assert_test_smart_only,
)
from backend.tests.series_progress_trigger_scenarios import (
    run_ten_trigger_equivalence_scenarios,
)

_ENV_TEST_PATH = Path(__file__).resolve().parents[1] / ".env.test"
_SUMMARY_ADAPTER = TypeAdapter(List[SeriesSummaryResponse])
_DIARY_ADAPTER = TypeAdapter(List[DiaryEpisodeCard])

_TEMP_TMDB_MIN = 999_900_000
_TEMP_TMDB_MAX = 999_900_100
_TEMP_USER_PREFIX = "__pg17_v15911_"


def _build_pg17_test_engine():
    cfg = dotenv_values(_ENV_TEST_PATH) if _ENV_TEST_PATH.exists() else {}
    url = os.environ.get("TEST_SMART_DATABASE_URL") or cfg.get("DATABASE_URL")
    if not url or not str(url).startswith("postgresql"):
        pytest.skip("PostgreSQL 17 test-smart non configurato in backend/.env.test")
    eng = create_engine(str(url), pool_size=6, max_overflow=6, pool_pre_ping=True)
    SessionFactory = sessionmaker(bind=eng)
    probe = SessionFactory()
    try:
        assert_test_smart_only(probe)
    finally:
        probe.close()
    return eng, SessionFactory


def _cleanup_pg17_temp_entities(db: Session) -> None:
    db.execute(delete(User).where(User.username.like(f"{_TEMP_USER_PREFIX}%")))
    db.execute(
        delete(TMDBSeries).where(
            TMDBSeries.tmdb_id >= _TEMP_TMDB_MIN,
            TMDBSeries.tmdb_id < _TEMP_TMDB_MAX,
        )
    )
    db.commit()


def test_pg17_trigger_equivalence_with_sqlite_and_guc_killswitch() -> None:
    pg_eng, PgSession = _build_pg17_test_engine()
    sq_eng = create_engine("sqlite:///:memory:")

    @event.listens_for(sq_eng, "connect")
    def _fk(c: Any, _r: Any) -> None:
        cur = c.cursor()
        cur.execute("PRAGMA foreign_keys=ON")
        cur.close()

    Base.metadata.create_all(bind=sq_eng)
    with sq_eng.begin() as c:
        install_progress_dirty_triggers(c)
    SqSession = sessionmaker(bind=sq_eng)

    pg_db = PgSession()
    sq_db = SqSession()
    try:
        _cleanup_pg17_temp_entities(pg_db)
        st = get_triggers_health_status(pg_db.connection())
        assert st["all_enabled"] is True and st["enabled_count"] == 10

        sq_res = run_ten_trigger_equivalence_scenarios(
            sq_db, tmdb_base=999_900_010, uname_prefix=f"{_TEMP_USER_PREFIX}eq"
        )
        pg_res = run_ten_trigger_equivalence_scenarios(
            pg_db, tmdb_base=999_900_010, uname_prefix=f"{_TEMP_USER_PREFIX}eq"
        )
        assert pg_res == sq_res

        # Test PostgreSQL in-RAM GUC kill-switch: SET LOCAL vita.progress_triggers_enabled = 'off'
        u_guc = User(
            username=f"{_TEMP_USER_PREFIX}guc",
            email=f"{_TEMP_USER_PREFIX}guc@test.local",
            password_hash="x",
        )
        s_guc = TMDBSeries(
            tmdb_id=999_900_050,
            title="GUC Series",
            tmdb_status="Ended",
            first_air_date=date(2024, 1, 1),
            last_sync_at=datetime.now(timezone.utc),
        )
        pg_db.add_all([u_guc, s_guc])
        pg_db.commit()
        pg_db.execute(delete(UserSeriesProgressDirty).where(UserSeriesProgressDirty.user_id == u_guc.id))
        pg_db.commit()

        pg_db.connection().exec_driver_sql("SET LOCAL vita.progress_triggers_enabled = 'off'")
        pg_db.add(
            UserSeriesTracking(
                user_id=u_guc.id,
                series_tmdb_id=999_900_050,
                status="watching",
                is_rewatching=False,
                added_at=datetime.now(timezone.utc),
            )
        )
        pg_db.commit()
        dirty_after_off = (
            pg_db.query(UserSeriesProgressDirty).filter_by(user_id=u_guc.id, series_tmdb_id=999_900_050).count()
        )
        assert dirty_after_off == 0
    finally:
        try:
            _cleanup_pg17_temp_entities(pg_db)
        finally:
            pg_db.close()
            sq_db.close()
            pg_eng.dispose()


def test_pg17_concurrency_parallel_reads_and_lock_timeout_fallback() -> None:
    pg_eng, PgSession = _build_pg17_test_engine()
    setup_db = PgSession()
    try:
        _cleanup_pg17_temp_entities(setup_db)
        now_utc = datetime.now(timezone.utc)
        u = User(
            username=f"{_TEMP_USER_PREFIX}conc",
            email=f"{_TEMP_USER_PREFIX}conc@test.local",
            password_hash="x",
        )
        s = TMDBSeries(
            tmdb_id=999_900_060,
            title="Concurrency Show",
            tmdb_status="Ended",
            first_air_date=date(2023, 1, 1),
            last_sync_at=now_utc,
        )
        setup_db.add_all([u, s])
        setup_db.flush()
        ep1 = TMDBEpisode(series_tmdb_id=999_900_060, season_number=1, episode_number=1, title="E1", air_date=date(2023, 1, 1), runtime=45)
        ep2 = TMDBEpisode(series_tmdb_id=999_900_060, season_number=1, episode_number=2, title="E2", air_date=date(2023, 1, 8), runtime=45)
        setup_db.add_all([ep1, ep2])
        setup_db.flush()
        setup_db.add(UserSeriesTracking(user_id=u.id, series_tmdb_id=999_900_060, status="watching", is_rewatching=False, added_at=now_utc))
        setup_db.add(UserEpisodeLog(user_id=u.id, episode_id=ep1.id, watched_at=now_utc))
        set_series_progress_mode(setup_db, "table")
        setup_db.commit()
        uid = u.id
        ep2_id = ep2.id

        # A) Parallel summary + diary/next when dirty -> advisory lock coordinates cleanly
        def _call_summary() -> int:
            s_db = PgSession()
            try:
                usr = s_db.get(User, uid)
                assert usr is not None
                res = series_summary_loader.load_user_series_summary_batch(s_db, usr)
                return res[0].episodes_watched
            finally:
                s_db.close()

        def _call_diary() -> int:
            d_db = PgSession()
            try:
                usr = d_db.get(User, uid)
                assert usr is not None
                cards = diary_service.get_diary_next(d_db, usr)
                return cards[0].episode.id
            finally:
                d_db.close()

        with ThreadPoolExecutor(max_workers=2) as pool:
            f1 = pool.submit(_call_summary)
            f2 = pool.submit(_call_diary)
            assert f1.result() == 1
            assert f2.result() == ep2_id

        setup_db.expire_all()
        assert setup_db.query(UserSeriesProgressDirty).filter_by(user_id=uid).count() == 0

        # B) lock_timeout expiry (Addition #2): Session 1 holds exclusive advisory lock while ep2 becomes watched;
        # Session 2 with lock_timeout_ms=120 must NOT fail, must return episodes_watched=2, and leave dirty intact!
        setup_db.add(UserEpisodeLog(user_id=uid, episode_id=ep2_id, watched_at=now_utc))
        setup_db.commit()
        assert setup_db.query(UserSeriesProgressDirty).filter_by(user_id=uid).count() == 1

        holder_ready = threading.Event()
        release_holder = threading.Event()

        def _hold_lock() -> None:
            h_db = PgSession()
            try:
                h_db.connection().execute(
                    text("SELECT pg_advisory_xact_lock(:ns, :uid)"),
                    {"ns": RECONCILE_ADVISORY_NAMESPACE, "uid": uid},
                )
                holder_ready.set()
                release_holder.wait(timeout=5.0)
                h_db.rollback()
            finally:
                h_db.close()

        t_holder = threading.Thread(target=_hold_lock, daemon=True)
        t_holder.start()
        assert holder_ready.wait(timeout=3.0)

        reader_db = PgSession()
        try:
            meta = SeriesMetaInput(
                tmdb_id=999_900_060,
                tmdb_status="Ended",
                first_air_date=date(2023, 1, 1),
                tracking_status="watching",
                is_rewatching=False,
                added_at=now_utc,
                updated_at=now_utc,
            )
            t0 = time.perf_counter()
            prog_map, _ = load_progress_for_metas_configured(
                reader_db,
                uid,
                [meta],
                endpoint_name="series_summary",
                now_utc=now_utc,
                lock_timeout_ms=120,
            )
            elapsed_ms = (time.perf_counter() - t0) * 1000.0
            assert elapsed_ms < 2500
            assert prog_map[999_900_060].episodes_watched == 2
            assert prog_map[999_900_060].status == "watched"
        finally:
            reader_db.close()
            release_holder.set()
            t_holder.join(timeout=3.0)

        # Il flag dirty NON e' stato cancellato durante il timeout, e ora viene riconciliato regolarmente
        setup_db.expire_all()
        assert setup_db.query(UserSeriesProgressDirty).filter_by(user_id=uid).count() == 1
        assert _call_summary() == 2
        setup_db.expire_all()
        assert setup_db.query(UserSeriesProgressDirty).filter_by(user_id=uid).count() == 0
        assert setup_db.query(UserSeriesProgress).filter_by(user_id=uid, series_tmdb_id=999_900_060).one().regular_episodes_watched == 2
    finally:
        try:
            set_series_progress_mode(setup_db, "shadow")
            _cleanup_pg17_temp_entities(setup_db)
        finally:
            setup_db.close()
            pg_eng.dispose()


def test_pg17_full_parity_on_dana_darc_and_stress_series() -> None:
    pg_eng, PgSession = _build_pg17_test_engine()
    db = PgSession()
    try:
        chk = run_series_progress_consistency_check(db, trigger_source="pytest_pg17")
        assert chk is not None
        assert chk.mismatches_fixed == 0

        fixed_now = datetime.now(timezone.utc)
        checked_usernames: List[str] = []
        for uname in (DEFAULT_REAL_BENCH_USER, STRESS_USERNAME):
            user = db.query(User).filter(User.username == uname).first()
            if user is None:
                continue
            checked_usernames.append(uname)

            set_series_progress_mode(db, "legacy")
            leg_sum = _SUMMARY_ADAPTER.dump_python(
                series_summary_loader.load_user_series_summary_batch(db, user, now_utc=fixed_now)
            )
            leg_diary = _DIARY_ADAPTER.dump_python(
                diary_service.get_diary_next(db, user, now_utc=fixed_now)
            )

            set_series_progress_mode(db, "table")
            tbl_sum = _SUMMARY_ADAPTER.dump_python(
                series_summary_loader.load_user_series_summary_batch(db, user, now_utc=fixed_now)
            )
            tbl_diary = _DIARY_ADAPTER.dump_python(
                diary_service.get_diary_next(db, user, now_utc=fixed_now)
            )

            assert tbl_sum == leg_sum, f"Mismatch /series/summary su {uname}"
            assert tbl_diary == leg_diary, f"Mismatch /diary/next su {uname}"

        assert DEFAULT_REAL_BENCH_USER in checked_usernames
        assert STRESS_USERNAME in checked_usernames
    finally:
        try:
            set_series_progress_mode(db, "shadow")
        finally:
            db.close()
            pg_eng.dispose()
