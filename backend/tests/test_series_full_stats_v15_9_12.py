"""
Test completi per la `v15.9.12` (`TRACKERS-066`):
1. Fuso orario `Europe/Rome` senza `AT TIME ZONE` in SQL:
   - 22:30 ora italiana d'inverno (CET +1) e d'estate (CEST +2) -> ora 22 (`Sera (18-24)`);
   - 00:30 del 1° del mese -> mese nuovo + filtro periodo `rome_day_bounds_utc`;
   - Giorni del cambio d'ora di marzo (salto 02->03) e ottobre (doppia ora 02:00 CEST/CET).
2. Esclusione mezzanotti sintetiche (`00:00:00.000` `Europe/Rome` e `00:00:00.000` `UTC`)
   da `viewing_habits.by_time`, preservandole in giorni, mesi, totali e record.
3. Esclusione serie rimosse dalla libreria ("caso Silo & Ghosts") da `/series/stats` e
   `/series/full-stats`, con verifica puntuale di tutti i delta rispetto al legacy.
4. Query SQL a numero costante `O(1)` (`<= 8` query) e parita' 100% su libreria mista
   e sui profili reali PostgreSQL 17 (`dana.darc`, `fap_distro` su `test-smart`).
"""
from __future__ import annotations

import os
from datetime import date, datetime, timezone
from pathlib import Path
from typing import Any

import pytest
from dotenv import dotenv_values
from sqlalchemy import create_engine, event
from sqlalchemy.orm import Session, sessionmaker

from backend.core.database import Base
from backend.core.models import import_all_models

import_all_models()

from backend.domains.trackers import service as trackers_service
from backend.domains.trackers.models import (
    TMDBEpisode,
    TMDBSeries,
    UserEpisodeLog,
    UserSeriesLog,
    UserSeriesTracking,
    UserTVPlatform,
)
from backend.domains.trackers.series_progress import ROME_TZ
from backend.domains.users.models import User
from backend.scripts.stress_env_guard import (
    DAYTIME_END_HOUR,
    DAYTIME_START_HOUR,
    DEFAULT_REAL_BENCH_USER,
    STRESS_USERNAME,
    assert_test_smart_only,
)
from backend.tests.series_full_stats_legacy_ref import (
    compute_legacy_orm_full_stats,
    compute_rome_orm_reference_full_stats,
)

_ENV_TEST_PATH = Path(__file__).resolve().parents[1] / ".env.test"


def _make_sqlite_db() -> tuple[Any, Session]:
    eng = create_engine("sqlite:///:memory:")
    Base.metadata.create_all(bind=eng)
    return eng, sessionmaker(bind=eng)()


def _build_pg17_session_If_configured() -> tuple[Any, Session]:
    cfg = dotenv_values(_ENV_TEST_PATH) if _ENV_TEST_PATH.exists() else {}
    url = os.environ.get("TEST_SMART_DATABASE_URL") or cfg.get("DATABASE_URL")
    if not url or not str(url).startswith("postgresql"):
        pytest.skip("PostgreSQL 17 test-smart non configurato")
    eng = create_engine(str(url), pool_pre_ping=True)
    db = sessionmaker(bind=eng)()
    try:
        assert_test_smart_only(db)
    except Exception:
        db.close()
        eng.dispose()
        raise
    return eng, db


def test_rome_timezone_winter_summer_month_boundary_and_dst() -> None:
    _eng, db = _make_sqlite_db()
    try:
        u = User(username="rome_tz_u", email="rome@test.local", password_hash="x")
        s = TMDBSeries(tmdb_id=101, title="Rome TZ Show", tmdb_status="Ended", genres="Drama", first_air_date=date(2025, 1, 1))
        db.add_all([u, s])
        db.flush()
        eps = [
            TMDBEpisode(series_tmdb_id=101, season_number=1, episode_number=i, title=f"E{i}", air_date=date(2025, 1, i), runtime=60)
            for i in range(1, 9)
        ]
        db.add_all(eps)
        db.flush()
        db.add(UserSeriesTracking(user_id=u.id, series_tmdb_id=101, status="watching", added_at=datetime(2026, 1, 1, tzinfo=timezone.utc)))

        watches_rome = [
            # 1) 22:30 ora italiana d'inverno (CET +01:00 -> 21:30 UTC) -> Sera (18-24)
            datetime(2026, 1, 15, 22, 30, 12, tzinfo=ROME_TZ),
            # 2) 22:30 ora italiana d'estate (CEST +02:00 -> 20:30 UTC) -> Sera (18-24)
            datetime(2026, 7, 15, 22, 30, 45, tzinfo=ROME_TZ),
            # 3) 00:30 del 1° maggio (CEST +02:00 -> 2026-04-30 22:30 UTC!) -> Maggio, Notte (0-6)
            datetime(2026, 5, 1, 0, 30, 10, tzinfo=ROME_TZ),
            # 4) Cambio ora legale marzo (domenica 2026-03-29: 01:30 CET + 03:30 CEST + 23:30 CEST)
            datetime(2026, 3, 29, 1, 30, 5, tzinfo=ROME_TZ),
            datetime(2026, 3, 29, 3, 30, 5, tzinfo=ROME_TZ),
            datetime(2026, 3, 29, 23, 30, 5, tzinfo=ROME_TZ),
            # 5) Cambio ora solare ottobre (domenica 2026-10-25: doppia ora 02:30 CEST e 02:30 CET)
            datetime(2026, 10, 25, 0, 30, 15, tzinfo=timezone.utc),  # 02:30 CEST (+02)
            datetime(2026, 10, 25, 1, 30, 15, tzinfo=timezone.utc),  # 02:30 CET  (+01)
        ]
        for ep, dt_val in zip(eps, watches_rome):
            db.add(UserEpisodeLog(user_id=u.id, episode_id=ep.id, watched_at=dt_val.astimezone(timezone.utc)))
        db.commit()

        ref_now = datetime(2026, 10, 26, 12, 0, 0, tzinfo=timezone.utc)
        st = trackers_service.get_full_stats(db, u, now_utc=ref_now)
        ref = compute_rome_orm_reference_full_stats(db, u, now_utc=ref_now)
        assert st.model_dump() == ref.model_dump()

        # 3 visioni serali (22:30 inverno, 22:30 estate, 23:30 marzo) e 5 notturne (00:30 mag, 01:30/03:30 mar, 2x 02:30 ott)
        assert st.viewing_habits.by_time == {
            "Mattina (6-12)": 0,
            "Pomeriggio (12-18)": 0,
            "Sera (18-24)": 3,
            "Notte (0-6)": 5,
        }
        # 00:30 del 1° maggio -> 0 in Aprile, 1 in Maggio!
        trend_2026 = {m.period: m.episodes for m in st.time_trend["2026"]}
        assert trend_2026["Apr"] == 0
        assert trend_2026["Mag"] == 1
        assert trend_2026["Mar"] == 3
        assert trend_2026["Ott"] == 2
        # Record giorno: 2026-03-29 con tutte e 3 le visioni (inclusa 23:30 CEST = 21:30 UTC)
        assert st.personal_records.max_episodes_day == "2026-03-29"
        assert st.personal_records.max_episodes_in_day == 3
        # Ieri (2026-10-25, cambio d'ora ottobre) ha esattamente 2 episodi (120 min)
        assert st.viewing_habits.by_day_episodes is not None
        assert st.viewing_habits.by_day_episodes["Ieri"] == 2

        # Filtro periodo: Aprile = 0 episodi; Maggio = 1 episodio (00:30 del 1° maggio incluso!)
        apr_st = trackers_service.get_full_stats(db, u, start_date=date(2026, 4, 1), end_date=date(2026, 4, 30), now_utc=ref_now)
        may_st = trackers_service.get_full_stats(db, u, start_date=date(2026, 5, 1), end_date=date(2026, 5, 31), now_utc=ref_now)
        assert apr_st.total_watch_time.hours == 0 and apr_st.total_watch_time.minutes == 0
        assert may_st.total_watch_time.hours == 1 and may_st.total_watch_time.minutes == 0
    finally:
        db.close()


def test_synthetic_midnights_excluded_only_from_by_time() -> None:
    _eng, db = _make_sqlite_db()
    try:
        u = User(username="mid_only_u", email="midonly@test.local", password_hash="x")
        s = TMDBSeries(tmdb_id=202, title="Midnight Import Show", tmdb_status="Ended", first_air_date=date(2024, 1, 1))
        db.add_all([u, s])
        db.flush()
        eps = [
            TMDBEpisode(series_tmdb_id=202, season_number=1, episode_number=i, title=f"E{i}", air_date=date(2024, 1, i), runtime=30)
            for i in range(1, 6)
        ]
        db.add_all(eps)
        db.flush()
        db.add(UserSeriesTracking(user_id=u.id, series_tmdb_id=202, status="watching", added_at=datetime(2026, 11, 1, tzinfo=timezone.utc)))

        db.add_all([
            # 1) Mezzanotte esatta UTC (es. data passata YYYY-MM-DD / import fap_distro) -> ESCLUSA da by_time
            UserEpisodeLog(user_id=u.id, episode_id=eps[0].id, watched_at=datetime(2026, 11, 28, 0, 0, 0, 0, tzinfo=timezone.utc)),
            # 2) Mezzanotte esatta Europe/Rome invernale (23:00:00.000 UTC del 27/11) -> ESCLUSA da by_time
            UserEpisodeLog(user_id=u.id, episode_id=eps[1].id, watched_at=datetime(2026, 11, 28, 0, 0, 0, 0, tzinfo=ROME_TZ).astimezone(timezone.utc)),
            # 3) Mezzanotte esatta Europe/Rome estiva (22:00:00.000 UTC del 14/08) -> ESCLUSA da by_time
            UserEpisodeLog(user_id=u.id, episode_id=eps[2].id, watched_at=datetime(2026, 8, 15, 0, 0, 0, 0, tzinfo=ROME_TZ).astimezone(timezone.utc)),
            # 4) Spunta reale dall'app a 00:00:00.000450 UTC (microsecondi != 0!) -> INCLUSA in Notte (01:00 Rome)
            UserEpisodeLog(user_id=u.id, episode_id=eps[3].id, watched_at=datetime(2026, 11, 28, 0, 0, 0, 450, tzinfo=timezone.utc)),
            # 5) Spunta reale dall'app a 00:18:42.120 Europe/Rome nella stessa ora della #2 -> INCLUSA in Notte
            UserEpisodeLog(user_id=u.id, episode_id=eps[4].id, watched_at=datetime(2026, 11, 28, 0, 18, 42, 120000, tzinfo=ROME_TZ).astimezone(timezone.utc)),
        ])
        db.commit()

        ref_now = datetime(2026, 11, 29, 10, 0, 0, tzinfo=timezone.utc)
        st = trackers_service.get_full_stats(db, u, now_utc=ref_now)
        ref = compute_rome_orm_reference_full_stats(db, u, now_utc=ref_now)
        assert st.model_dump() == ref.model_dump()

        # Solo le 2 spunte reali (#4 e #5) contano in by_time; tutte e 5 contano in totali, mesi, giorni e record!
        assert sum(st.viewing_habits.by_time.values()) == 2
        assert st.viewing_habits.by_time["Notte (0-6)"] == 2
        assert st.general_stats.episodes_last_year == 5
        assert st.total_watch_time.hours == 2 and st.total_watch_time.minutes == 30  # 5 * 30m = 150m
        assert st.personal_records.max_episodes_day == "2026-11-28"
        assert st.personal_records.max_episodes_in_day == 4
        assert st.viewing_habits.by_day_episodes is not None
        assert st.viewing_habits.by_day_episodes["Ieri"] == 4
    finally:
        db.close()


def test_removed_series_silo_and_ghosts_excluded_from_stats_and_full_stats() -> None:
    eng, db = _make_sqlite_db()
    try:
        u = User(username="silo_ghosts_u", email="sg@test.local", password_hash="x")
        s_kept = TMDBSeries(tmdb_id=301, title="Severance", tmdb_status="Returning Series", genres="Sci-Fi, Drama", first_air_date=date(2022, 2, 18))
        s_silo = TMDBSeries(tmdb_id=302, title="Silo", tmdb_status="Returning Series", genres="Sci-Fi", first_air_date=date(2023, 5, 5))
        s_ghosts = TMDBSeries(tmdb_id=303, title="Ghosts", tmdb_status="Ended", genres="Comedy", first_air_date=date(2021, 10, 7))
        db.add_all([u, s_kept, s_silo, s_ghosts])
        db.flush()

        plat_apple = UserTVPlatform(user_id=u.id, name="Apple TV+")
        plat_paramount = UserTVPlatform(user_id=u.id, name="Paramount+")
        db.add_all([plat_apple, plat_paramount])
        db.flush()

        ep_sev1 = TMDBEpisode(series_tmdb_id=301, season_number=1, episode_number=1, title="Good News", air_date=date(2022, 2, 18), runtime=55)
        ep_sev2 = TMDBEpisode(series_tmdb_id=301, season_number=1, episode_number=2, title="Half Loop", air_date=date(2022, 2, 25), runtime=55)
        ep_silo1 = TMDBEpisode(series_tmdb_id=302, season_number=1, episode_number=1, title="Freedom Day", air_date=date(2023, 5, 5), runtime=50)
        ep_silo2 = TMDBEpisode(series_tmdb_id=302, season_number=1, episode_number=2, title="Holston", air_date=date(2023, 5, 5), runtime=50)
        ep_ghost1 = TMDBEpisode(series_tmdb_id=303, season_number=1, episode_number=1, title="Pilot", air_date=date(2021, 10, 7), runtime=30)
        db.add_all([ep_sev1, ep_sev2, ep_silo1, ep_silo2, ep_ghost1])
        db.flush()

        # Solo Severance e' in user_series_tracking; Silo (2 ep x 50m) e Ghosts (1 ep x 30m, ultima visione assoluta!) sono state rimosse
        db.add(UserSeriesTracking(user_id=u.id, series_tmdb_id=301, status="watching", added_at=datetime(2026, 10, 1, tzinfo=timezone.utc), updated_at=datetime(2026, 12, 10, tzinfo=timezone.utc)))
        db.add_all([
            UserEpisodeLog(user_id=u.id, episode_id=ep_sev1.id, watched_at=datetime(2026, 12, 10, 19, 15, 10, tzinfo=timezone.utc), rating=9, viewing_platform_id=plat_apple.id),
            UserEpisodeLog(user_id=u.id, episode_id=ep_silo1.id, watched_at=datetime(2026, 12, 11, 19, 10, 5, tzinfo=timezone.utc), rating=8, viewing_platform_id=plat_apple.id),
            UserEpisodeLog(user_id=u.id, episode_id=ep_silo2.id, watched_at=datetime(2026, 12, 11, 20, 5, 5, tzinfo=timezone.utc), rating=8, viewing_platform_id=plat_apple.id),
            UserEpisodeLog(user_id=u.id, episode_id=ep_ghost1.id, watched_at=datetime(2026, 12, 12, 20, 20, 20, tzinfo=timezone.utc), rating=7, viewing_platform_id=plat_paramount.id),
            UserSeriesLog(user_id=u.id, series_tmdb_id=302, rating=8, watched_at=datetime(2026, 12, 11, 21, 0, tzinfo=timezone.utc)),
        ])
        db.commit()

        ref_now = datetime(2026, 12, 20, 12, 0, 0, tzinfo=timezone.utc)

        # 1) /series/stats: esclude le 3 visioni rimosse e mostra Severance (non Ghosts!) come ultimo episodio
        dash = trackers_service.get_dashboard_stats(db, u, now_utc=ref_now)
        assert dash.episodes_watched_this_year == 1  # invece di 4 (-3!)
        assert dash.last_watched_episode == "Severance S01E01"  # invece di Ghosts S01E01!

        # 2) /series/full-stats: verifica O(1) query count costante (9 query SQL fisse) e tutti i delta rispetto al legacy ORM
        _ = u.id  # assicura che l'istanza User non sia expired prima del conteggio query di get_full_stats
        queries_executed = 0

        def _count_q(*_a: Any) -> None:
            nonlocal queries_executed
            queries_executed += 1

        event.listen(eng, "before_cursor_execute", _count_q)
        try:
            new_st = trackers_service.get_full_stats(db, u, now_utc=ref_now)
        finally:
            event.remove(eng, "before_cursor_execute", _count_q)

        assert queries_executed == 8
        leg_st = compute_legacy_orm_full_stats(db, u, now_utc=ref_now)
        rome_ref = compute_rome_orm_reference_full_stats(db, u, now_utc=ref_now)
        assert new_st.model_dump() == rome_ref.model_dump()

        # Delta esatti (3 visioni rimosse = 130 minuti)
        assert leg_st.general_stats.episodes_last_year - new_st.general_stats.episodes_last_year == 3
        assert leg_st.general_stats.episodes_last_month - new_st.general_stats.episodes_last_month == 3
        leg_mins = leg_st.total_watch_time.days * 1440 + leg_st.total_watch_time.hours * 60 + leg_st.total_watch_time.minutes
        new_mins = new_st.total_watch_time.days * 1440 + new_st.total_watch_time.hours * 60 + new_st.total_watch_time.minutes
        assert leg_mins - new_mins == 130  # 185m -> 55m
        assert new_st.watchlist_forecast.remaining_minutes == leg_st.watchlist_forecast.remaining_minutes == 55
        assert new_st.watchlist_forecast.daily_pace < leg_st.watchlist_forecast.daily_pace
        assert [p.platform for p in new_st.platform_distribution] == ["Apple TV+"]
        assert new_st.platform_distribution[0].count == 1
        assert sum(b.count for b in new_st.episode_ratings_distribution) == 1
        assert new_st.personal_records.max_episodes_in_day == 1
        assert new_st.rewatch_comparison.first_watch_hours == round(55 / 60, 1)

        # 3) Aggiungendo 10 ulteriori serie con episodi, visioni e voti il numero di query SQL resta identico (9 = O(1))
        for k in range(10):
            sid_k = 400 + k
            db.add(TMDBSeries(tmdb_id=sid_k, title=f"Extra {k}", tmdb_status="Ended", genres="Action", first_air_date=date(2020, 1, 1)))
            db.flush()
            ep_k = TMDBEpisode(series_tmdb_id=sid_k, season_number=1, episode_number=1, title="E1", air_date=date(2020, 1, 1), runtime=42)
            db.add(ep_k)
            db.flush()
            db.add(UserSeriesTracking(user_id=u.id, series_tmdb_id=sid_k, status="watched", added_at=ref_now, updated_at=ref_now))
            db.add(UserEpisodeLog(user_id=u.id, episode_id=ep_k.id, watched_at=ref_now, rating=8, viewing_platform_id=plat_apple.id))
        db.commit()
        _ = u.id
        queries_executed = 0
        event.listen(eng, "before_cursor_execute", _count_q)
        try:
            st_11 = trackers_service.get_full_stats(db, u, now_utc=ref_now)
        finally:
            event.remove(eng, "before_cursor_execute", _count_q)
        assert queries_executed == 8
        assert st_11.model_dump() == compute_rome_orm_reference_full_stats(db, u, now_utc=ref_now).model_dump()
    finally:
        db.close()


def test_pg17_dana_darc_and_fap_distro_parity() -> None:
    eng, db = _build_pg17_session_If_configured()
    try:
        ref_now = datetime(2026, 12, 21, 15, 0, 0, tzinfo=timezone.utc)

        dana = db.query(User).filter_by(username=DEFAULT_REAL_BENCH_USER).first()
        assert dana is not None

        # A) Parita' 100% con il riferimento Europe/Rome su tutti i 21 campi (globale + filtro agosto 2026)
        dana_new = trackers_service.get_full_stats(db, dana, now_utc=ref_now)
        dana_rome_ref = compute_rome_orm_reference_full_stats(db, dana, now_utc=ref_now)
        assert dana_new.model_dump() == dana_rome_ref.model_dump()

        dana_aug_new = trackers_service.get_full_stats(
            db, dana, start_date=date(2026, 8, 1), end_date=date(2026, 8, 31), now_utc=ref_now
        )
        dana_aug_ref = compute_rome_orm_reference_full_stats(
            db, dana, start_date=date(2026, 8, 1), end_date=date(2026, 8, 31), now_utc=ref_now
        )
        assert dana_aug_new.model_dump() == dana_aug_ref.model_dump()

        # B) Confronto con il vecchio ORM UTC: 0 diff sui campi invarianti + giorno record ora italiana 2026-08-07 (2207 ep)
        dana_legacy = compute_legacy_orm_full_stats(db, dana, now_utc=ref_now)
        for inv_field in (
            "general_stats",
            "genres_distribution",
            "genres_completed_distribution",
            "total_watch_time",
            "completion_rate",
            "platform_distribution",
            "satisfaction_index",
            "series_ratings_distribution",
            "episode_ratings_distribution",
            "ratings_by_genre",
            "top_10_series",
            "most_rewatched",
            "most_rewatched_episodes",
            "rewatch_comparison",
            "guilty_pleasures",
        ):
            assert getattr(dana_new, inv_field) == getattr(dana_legacy, inv_field), f"Diff inattesa su {inv_field}"

        assert dana_new.personal_records == dana_rome_ref.personal_records
        assert dana_new.personal_records.max_episodes_day == "2026-08-07"
        assert dana_new.personal_records.max_episodes_in_day >= 2190

        # C) fap_distro: parita' 21/21 + almeno 20 mezzanotti sintetiche 00:00:00 UTC escluse da by_time
        fap = db.query(User).filter_by(username="fap_distro").first()
        if fap is not None:
            fap_new = trackers_service.get_full_stats(db, fap, now_utc=ref_now)
            fap_ref = compute_rome_orm_reference_full_stats(db, fap, now_utc=ref_now)
            fap_legacy = compute_legacy_orm_full_stats(db, fap, now_utc=ref_now)
            assert fap_new.model_dump() == fap_ref.model_dump()
            excluded_midnights = sum(fap_legacy.viewing_habits.by_time.values()) - sum(
                fap_new.viewing_habits.by_time.values()
            )
            assert excluded_midnights >= 20
    finally:
        db.close()
        eng.dispose()


def test_pg17_stress_series_100k_parity_and_sub_2s_when_evening_or_forced() -> None:
    now_rome = datetime.now(ROME_TZ)
    is_daytime = DAYTIME_START_HOUR <= now_rome.hour < DAYTIME_END_HOUR
    if is_daytime and os.environ.get("RUN_STRESS_PG17_BENCH") != "1":
        pytest.skip("Fascia diurna 08:00-22:00: stress_series 100k viene eseguito dopo le 22:00 (o con RUN_STRESS_PG17_BENCH=1)")

    import time

    eng, db = _build_pg17_session_If_configured()
    try:
        stress_u = db.query(User).filter_by(username=STRESS_USERNAME).first()
        if stress_u is None:
            pytest.skip("Utente stress_series non presente su test-smart")
        ref_now = datetime(2026, 12, 21, 22, 30, 0, tzinfo=timezone.utc)
        t0 = time.perf_counter()
        st_new = trackers_service.get_full_stats(db, stress_u, now_utc=ref_now)
        elapsed_ms = (time.perf_counter() - t0) * 1000.0
        st_ref = compute_rome_orm_reference_full_stats(db, stress_u, now_utc=ref_now)
        assert st_new.model_dump() == st_ref.model_dump()
        assert elapsed_ms < 2000.0, f"full-stats su stress_series ha impiegato {elapsed_ms:.1f} ms (>= 2000 ms)"
    finally:
        db.close()
        eng.dispose()
