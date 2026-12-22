"""
Suite veloce SQLite (`v15.9.11`) per `user_series_progress`:
- 10 scenari trigger minimali (incluso 0 dirty su sync TMDB invariata, spostamenti OLD+NEW,
  rinomina/cancellazione piattaforme, interruttore d'emergenza e DELETE CASCADE);
- Passaggio mezzanotte `Europe/Rome` (`23:59:50 -> 00:00:10`) senza scritture DB;
- Modalita' `shadow` a `now_utc` condiviso + deduplicazione giornaliera mismatch log;
- Fallback automatico anti-500 in modalita' `table` (nessun 500 + contatore Admin);
- Pulizia immediata e notturna di righe orfane per serie rimosse (anche sull'ultima serie);
- Simulazione rollback Expand/Contract a `v15.9.10.1`;
- Controllo notturno `04:15 Europe/Rome` + endpoint Admin e checklist `Shadow -> Table`.
"""
from __future__ import annotations

from datetime import date, datetime, timezone
from typing import Any

import pytest
from sqlalchemy import create_engine, delete, event, func, select
from sqlalchemy.orm import Session, sessionmaker

from backend.core.database import Base
from backend.core.models import import_all_models

import_all_models()

from backend.domains.admin.series_progress_router import (
    AdminUpdateProgressModePayload,
    build_admin_series_progress_status,
    patch_admin_series_progress_mode,
    run_admin_series_progress_check_now,
)
from backend.domains.trackers import diary_service, series_progress_reader, series_summary_loader
from backend.domains.trackers.models import (
    TMDBEpisode,
    TMDBSeries,
    UserEpisodeLog,
    UserSeriesTracking,
)
from backend.domains.trackers.progress_models import (
    SeriesProgressMismatchLog,
    UserSeriesProgress,
    UserSeriesProgressDirty,
)
from backend.domains.trackers.progress_triggers_ddl import install_progress_dirty_triggers
from backend.domains.trackers.series_progress_diagnostics import (
    reset_daily_warning_limiter_for_tests,
)
from backend.domains.trackers.series_progress_jobs import (
    maybe_run_nightly_series_progress_check,
    reset_nightly_progress_gate_for_tests,
    run_series_progress_consistency_check,
)
from backend.domains.trackers.series_progress_store import (
    invalidate_series_progress_mode_cache,
    set_series_progress_mode,
)
from backend.domains.users.models import User
from backend.tests.series_progress_trigger_scenarios import (
    run_ten_trigger_equivalence_scenarios,
)


def _make_sqlite_db() -> Session:
    eng = create_engine("sqlite:///:memory:")

    @event.listens_for(eng, "connect")
    def _enable_fk(dbapi_conn: Any, _rec: Any) -> None:
        cur = dbapi_conn.cursor()
        cur.execute("PRAGMA foreign_keys=ON")
        cur.close()

    Base.metadata.create_all(bind=eng)
    with eng.begin() as conn:
        install_progress_dirty_triggers(conn)
    invalidate_series_progress_mode_cache()
    reset_daily_warning_limiter_for_tests()
    reset_nightly_progress_gate_for_tests()
    return sessionmaker(bind=eng)()


def test_ten_trigger_scenarios_on_sqlite() -> None:
    db = _make_sqlite_db()
    try:
        res = run_ten_trigger_equivalence_scenarios(db)
        assert res["01_tracking_insert"] == [(1, 1), (1, 2), (2, 2)]
        assert res["02a_tracking_update_noop"] == []
        assert res["02b_tracking_update_rewatch"] == [(1, 1)]
        assert res["03a_eplog_insert"] == [(1, 1)]
        assert res["03b_eplog_update_noop"] == []
        assert res["04_eplog_move_old_and_new"] == [(1, 1), (2, 2)]
        assert res["05_tmdb_sync_unchanged_noop"] == []
        assert res["06_tmdb_ep_runtime_changed"] == [(1, 2), (2, 2)]
        assert res["07_tmdb_ep_move_series"] == [(1, 1), (1, 2), (2, 2)]
        assert res["08a_platform_rename_noop"] == []
        assert res["08b_platform_renamed"] == [(1, 1)]
        assert res["09_platform_deleted_set_null"] == [(1, 1)]
        assert res["10a_killswitch_disabled_noop"] == []
        assert res["10b_killswitch_reenabled"] == [(1, 1)]
    finally:
        db.close()


def test_rome_midnight_crossing_zero_writes_and_shadow_parity() -> None:
    db = _make_sqlite_db()
    try:
        u = User(username="mid_user", email="mid@test.local", password_hash="x")
        s = TMDBSeries(
            tmdb_id=5001,
            title="Midnight Show",
            tmdb_status="Returning Series",
            first_air_date=date(2026, 12, 1),
            last_sync_at=datetime(2026, 12, 20, 10, 0, tzinfo=timezone.utc),
        )
        db.add_all([u, s])
        db.flush()
        ep1 = TMDBEpisode(series_tmdb_id=5001, season_number=1, episode_number=1, title="E1", air_date=date(2026, 12, 10), runtime=42)
        ep2 = TMDBEpisode(series_tmdb_id=5001, season_number=1, episode_number=2, title="E2", air_date=date(2026, 12, 21), runtime=42)
        db.add_all([ep1, ep2])
        db.flush()
        db.add(UserSeriesTracking(user_id=u.id, series_tmdb_id=5001, status="watching", is_rewatching=False, added_at=datetime(2026, 12, 10, 12, 0, tzinfo=timezone.utc)))
        db.add(UserEpisodeLog(user_id=u.id, episode_id=ep1.id, watched_at=datetime(2026, 12, 10, 20, 0, tzinfo=timezone.utc)))
        db.commit()

        # 2026-12-20 23:59:50 Rome == 2026-12-20 22:59:50 UTC (E2 non ancora uscito -> status 'watched', 0 card nel diario)
        before_midnight = datetime(2026, 12, 20, 22, 59, 50, tzinfo=timezone.utc)
        # 2026-12-21 00:00:10 Rome == 2026-12-20 23:00:10 UTC (E2 appena uscito -> status 'watching', E2 in 'next'!)
        after_midnight = datetime(2026, 12, 20, 23, 0, 10, tzinfo=timezone.utc)

        set_series_progress_mode(db, "shadow")
        sum_before = series_summary_loader.load_user_series_summary_batch(db, u, now_utc=before_midnight)
        diary_before = diary_service.get_diary_next(db, u, now_utc=before_midnight)
        assert sum_before[0].status == "watched"
        assert sum_before[0].episodes_aired == 1
        assert diary_before == []

        # Ora passiamo a modalita' table dopo la mezzanotte SENZA alcuna scrittura sul DB!
        set_series_progress_mode(db, "table")
        sum_after_tbl = series_summary_loader.load_user_series_summary_batch(db, u, now_utc=after_midnight)
        diary_after_tbl = diary_service.get_diary_next(db, u, now_utc=after_midnight)
        assert sum_after_tbl[0].status == "watching"
        assert sum_after_tbl[0].episodes_aired == 2
        assert len(diary_after_tbl) == 1
        assert diary_after_tbl[0].episode.id == ep2.id
        assert diary_after_tbl[0].section == "next"

        # 0 differenze registrate in shadow
        mismatches = db.query(SeriesProgressMismatchLog).count()
        assert mismatches == 0
    finally:
        db.close()


def test_table_mode_automatic_fallback_never_500_and_records_admin_counter(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    db = _make_sqlite_db()
    try:
        u = User(username="fb_admin", email="fb@test.local", password_hash="x", is_superuser=True)
        s = TMDBSeries(tmdb_id=6001, title="Fallback Show", tmdb_status="Ended", first_air_date=date(2020, 1, 1), last_sync_at=datetime.now(timezone.utc))
        db.add_all([u, s])
        db.flush()
        ep = TMDBEpisode(series_tmdb_id=6001, season_number=1, episode_number=1, title="Pilot", air_date=date(2020, 1, 1), runtime=50)
        db.add(ep)
        db.flush()
        db.add(UserSeriesTracking(user_id=u.id, series_tmdb_id=6001, status="to_watch", is_rewatching=False, added_at=datetime.now(timezone.utc)))
        db.commit()

        set_series_progress_mode(db, "table")

        def _broken_reader(*_args: Any, **_kwargs: Any) -> Any:
            raise RuntimeError("Simulated table read failure")

        monkeypatch.setattr(series_progress_reader, "load_progress_from_table", _broken_reader)

        # Sia summary sia diary/next devono rispondere con legacy senza eccezioni!
        summaries = series_summary_loader.load_user_series_summary_batch(db, u)
        cards = diary_service.get_diary_next(db, u)
        assert len(summaries) == 1
        assert summaries[0].episodes_total == 1
        assert len(cards) == 1
        assert cards[0].episode.id == ep.id

        admin_status = build_admin_series_progress_status(db)
        assert admin_status.mode == "table"
        assert admin_status.fallback_errors_total == 1
        assert admin_status.fallback_errors_last_7d == 1
        assert admin_status.shadow_mismatches_total == 0
    finally:
        db.close()


def test_removed_series_orphan_cleanup_on_read_and_nightly_check() -> None:
    db = _make_sqlite_db()
    try:
        u = User(username="orphan_user", email="orphan@test.local", password_hash="x", is_superuser=True)
        s1 = TMDBSeries(tmdb_id=7001, title="Keep Me", tmdb_status="Ended", first_air_date=date(2021, 1, 1), last_sync_at=datetime.now(timezone.utc))
        s2 = TMDBSeries(tmdb_id=7002, title="Remove Me", tmdb_status="Ended", first_air_date=date(2021, 1, 1), last_sync_at=datetime.now(timezone.utc))
        db.add_all([u, s1, s2])
        db.flush()
        db.add_all([
            TMDBEpisode(series_tmdb_id=7001, season_number=1, episode_number=1, title="E1", air_date=date(2021, 1, 1), runtime=30),
            TMDBEpisode(series_tmdb_id=7002, season_number=1, episode_number=1, title="E1", air_date=date(2021, 1, 1), runtime=30),
            UserSeriesTracking(user_id=u.id, series_tmdb_id=7001, status="to_watch", is_rewatching=False, added_at=datetime.now(timezone.utc)),
            UserSeriesTracking(user_id=u.id, series_tmdb_id=7002, status="to_watch", is_rewatching=False, added_at=datetime.now(timezone.utc)),
        ])
        db.commit()

        set_series_progress_mode(db, "table")
        assert len(series_summary_loader.load_user_series_summary_batch(db, u)) == 2
        assert db.query(UserSeriesProgress).count() == 2

        # Rimuovi s2 dalla libreria -> alla lettura successiva l'orfano sparisce da progress e dirty!
        db.execute(delete(UserSeriesTracking).where(UserSeriesTracking.series_tmdb_id == 7002))
        db.commit()
        assert db.query(UserSeriesProgressDirty).count() == 1

        assert len(series_summary_loader.load_user_series_summary_batch(db, u)) == 1
        assert db.query(UserSeriesProgress).count() == 1
        assert db.query(UserSeriesProgressDirty).count() == 0

        # Rimuovi ANCHE l'ultima serie rimasta (7001) -> anche a libreria vuota l'orfano viene pulito alla lettura!
        db.execute(delete(UserSeriesTracking).where(UserSeriesTracking.series_tmdb_id == 7001))
        db.commit()
        assert series_summary_loader.load_user_series_summary_batch(db, u) == []
        assert db.query(UserSeriesProgress).count() == 0
        assert db.query(UserSeriesProgressDirty).count() == 0

        # Inserisci un orfano artificiale e verifica che il job 04:15 lo rimuova contando orphans_cleaned=1
        db.add(UserSeriesProgress(user_id=u.id, series_tmdb_id=7002, regular_episodes_total=1))
        db.commit()

        # Alle 03:15 Europe/Rome (02:15 UTC invernale) NON deve partire (finestra backup)
        assert maybe_run_nightly_series_progress_check(db, now_utc=datetime(2026, 12, 21, 2, 15, tzinfo=timezone.utc)) is None
        # Alle 04:16 Europe/Rome (03:16 UTC invernale) DEVE partire e pulire l'orfano
        nightly_res = maybe_run_nightly_series_progress_check(db, now_utc=datetime(2026, 12, 21, 3, 16, tzinfo=timezone.utc))
        assert nightly_res is not None
        assert nightly_res.orphans_cleaned == 1
        assert db.query(UserSeriesProgress).count() == 0
        # Seconda chiamata alle 04:20 dello stesso giorno -> ignorata
        assert maybe_run_nightly_series_progress_check(db, now_utc=datetime(2026, 12, 21, 3, 20, tzinfo=timezone.utc)) is None
    finally:
        db.close()


def test_expand_contract_rollback_simulation_and_admin_endpoints() -> None:
    db = _make_sqlite_db()
    try:
        u = User(username="compat_su", email="compat@test.local", password_hash="x", is_superuser=True)
        s = TMDBSeries(tmdb_id=8001, title="Compat Show", tmdb_status="Ended", first_air_date=date(2022, 1, 1), last_sync_at=datetime.now(timezone.utc))
        db.add_all([u, s])
        db.flush()
        ep1 = TMDBEpisode(series_tmdb_id=8001, season_number=1, episode_number=1, title="E1", air_date=date(2022, 1, 1), runtime=40)
        ep2 = TMDBEpisode(series_tmdb_id=8001, season_number=1, episode_number=2, title="E2", air_date=date(2022, 1, 8), runtime=40)
        db.add_all([ep1, ep2])
        db.flush()
        db.add(UserSeriesTracking(user_id=u.id, series_tmdb_id=8001, status="watching", is_rewatching=False, added_at=datetime.now(timezone.utc)))
        db.commit()

        # Simula rollback a v15.9.10.1 (modalita' legacy: il backend non legge/pulisce mai user_series_progress*)
        patch_admin_series_progress_mode(AdminUpdateProgressModePayload(mode="legacy"), db=db, current_user=u)
        for _ in range(5):
            log = UserEpisodeLog(user_id=u.id, episode_id=ep1.id, watched_at=datetime.now(timezone.utc))
            db.add(log)
            db.commit()
            db.delete(log)
            db.commit()
        db.add(UserEpisodeLog(user_id=u.id, episode_id=ep1.id, watched_at=datetime.now(timezone.utc)))
        db.commit()

        # La PK (user_id, series_tmdb_id) limita user_series_progress_dirty a <= COUNT(tracking)
        dirty_cnt = int(db.connection().execute(select(func.count()).select_from(UserSeriesProgressDirty)).scalar_one())
        trk_cnt = int(db.connection().execute(select(func.count()).select_from(UserSeriesTracking)).scalar_one())
        assert dirty_cnt == 1 and dirty_cnt <= trk_cnt

        # Passa a table + verifica manuale da Admin + corruzione silenziosa riparata dal check
        run_resp = run_admin_series_progress_check_now(db=db, current_user=u)
        assert run_resp.status.dirty_rows_count == 0
        assert run_resp.status.progress_rows_count == 1
        assert len(run_resp.status.promotion_checklist) == 5

        # Corrompi silenziosamente watched_minutes senza marcare dirty e verifica che il check ripari
        prog_row = db.query(UserSeriesProgress).filter_by(user_id=u.id, series_tmdb_id=8001).one()
        prog_row.watched_minutes = 99999
        db.commit()

        fix_res = run_series_progress_consistency_check(db, trigger_source="manual_admin")
        assert fix_res is not None
        assert fix_res.mismatches_fixed == 1
        db.expire_all()
        assert db.query(UserSeriesProgress).filter_by(user_id=u.id, series_tmdb_id=8001).one().watched_minutes == 40
    finally:
        db.close()
