"""
Unit (SQLite) & PostgreSQL 17 (`test-smart`) tests for `v15.9.13` Block (b) (`TRACKERS-069`):
1. `Europe/Rome` timezone across `by_hour`, `by_day`, `time_trend`, `personal_records`,
   `movies_watched_this_year`, `rome_day_bounds_utc` period filtering, and `watch-calendar`
   (22:30 winter/summer, 00:30 on 1st of month/year, March & October DST transitions).
2. Exact synthetic midnights (`00:00:00.000 UTC` and `00:00:00.000 Europe/Rome`) excluded
   ONLY from `viewing_habits.by_hour`, preserved everywhere else.
3. Orphaned `UserMovieLog` rows of movies removed from `user_movie_tracking` excluded from
   `/movies/stats`, `/movies/full-stats`, and `/movies/watch-calendar`.
4. Constant `O(1)` SQL query count (2 queries for `full-stats`, 1 for `watch-calendar`)
   + PostgreSQL 17 `test-smart` verification on `dana.darc` and `fap_distro`.
"""
from __future__ import annotations

import os
from datetime import date, datetime, timezone
from pathlib import Path

import pytest
from dotenv import dotenv_values
from sqlalchemy import create_engine, event, func, select
from sqlalchemy.orm import Session, sessionmaker

from backend.core.database import Base
from backend.core.models import import_all_models

import_all_models()

from backend.domains.trackers import movie_stats_service
from backend.domains.trackers.models import (
    TMDBMovie,
    UserMovieLog,
    UserMovieTracking,
    UserTVPlatform,
)
from backend.domains.trackers.movie_stats_service import ROME_TZ
from backend.domains.users.models import User
from backend.scripts.stress_env_guard import assert_test_smart_only

_ENV_TEST_PATH = Path(__file__).resolve().parents[1] / ".env.test"


def _make_sqlite_session() -> tuple[Session, list[str]]:
    eng = create_engine("sqlite:///:memory:", connect_args={"check_same_thread": False})
    executed_sql: list[str] = []

    @event.listens_for(eng, "before_cursor_execute")
    def _count(_conn, _cur, stmt: str, _params, _ctx, _many) -> None:
        if not stmt.lstrip().upper().startswith("PRAGMA"):
            executed_sql.append(stmt)

    Base.metadata.create_all(bind=eng)
    db = sessionmaker(bind=eng, autoflush=False, autocommit=False)()
    return db, executed_sql


def test_movie_stats_rome_tz_winter_summer_month_year_boundary_and_dst() -> None:
    db, executed_sql = _make_sqlite_session()
    try:
        u = User(username="rome_movie_u", email="romemovie@test.local", password_hash="x")
        db.add(u)
        db.flush()

        movies = [
            TMDBMovie(tmdb_id=100 + i, title=f"Film {i}", genres="Dramma", runtime=120 if i != 9 else 0)
            for i in range(1, 10)
        ]
        db.add_all(movies)
        db.flush()
        for m in movies:
            db.add(
                UserMovieTracking(
                    user_id=u.id,
                    movie_tmdb_id=m.tmdb_id,
                    status="watched",
                    added_at=datetime(2026, 1, 1, tzinfo=timezone.utc),
                )
            )

        watches_rome = [
            # 1) 22:30 ora italiana d'inverno (CET +01:00 -> 21:30 UTC) -> by_hour["22"]
            datetime(2026, 1, 15, 22, 30, 12, tzinfo=ROME_TZ),
            # 2) 22:30 ora italiana d'estate (CEST +02:00 -> 20:30 UTC) -> by_hour["22"]
            datetime(2026, 7, 15, 22, 30, 45, tzinfo=ROME_TZ),
            # 3) 00:30 del 1° maggio (CEST +02:00 -> 2026-04-30 22:30 UTC!) -> Maggio, by_hour["0"]
            datetime(2026, 5, 1, 0, 30, 10, tzinfo=ROME_TZ),
            # 4) 00:30 del 1° gennaio 2026 (CET +01:00 -> 2025-12-31 23:30 UTC!) -> Gennaio 2026 + watched_this_year!
            datetime(2026, 1, 1, 0, 30, 15, tzinfo=ROME_TZ),
            # 5) Cambio ora legale marzo (domenica 2026-03-29: 01:30 CET, 03:30 CEST, 23:30 CEST)
            datetime(2026, 3, 29, 1, 30, 5, tzinfo=ROME_TZ),
            datetime(2026, 3, 29, 3, 30, 5, tzinfo=ROME_TZ),
            datetime(2026, 3, 29, 23, 30, 5, tzinfo=ROME_TZ),
            # 6) Cambio ora solare ottobre (domenica 2026-10-25: doppia ora 02:30 CEST e 02:30 CET)
            datetime(2026, 10, 25, 0, 30, 15, tzinfo=timezone.utc),  # 02:30 CEST (+02)
            datetime(2026, 10, 25, 1, 30, 15, tzinfo=timezone.utc),  # 02:30 CET  (+01), runtime=0 -> 100m!
        ]
        for m, dt_val in zip(movies, watches_rome):
            db.add(
                UserMovieLog(
                    user_id=u.id,
                    movie_tmdb_id=m.tmdb_id,
                    watched_at=dt_val.astimezone(timezone.utc),
                )
            )
        db.commit()
        db.refresh(u)

        ref_now = datetime(2026, 10, 26, 12, 0, 0, tzinfo=timezone.utc)
        executed_sql.clear()
        st = movie_stats_service.get_movie_full_stats(db, u, now_utc=ref_now)
        assert len(executed_sql) == 2, f"Expected 2 O(1) SQL queries, got {len(executed_sql)}"

        # 22:30 winter + 22:30 summer -> both in hour 22
        assert st.viewing_habits["by_hour"]["22"] == 2
        assert st.viewing_habits["by_hour"]["23"] == 1
        assert st.viewing_habits["by_hour"]["0"] == 2  # 00:30 May 1 + 00:30 Jan 1
        assert st.viewing_habits["by_hour"]["1"] == 1  # 01:30 Mar 29
        assert st.viewing_habits["by_hour"]["2"] == 2  # double 02:30 Oct 25
        assert st.viewing_habits["by_hour"]["3"] == 1  # 03:30 Mar 29

        # Month & Year boundary: 00:30 May 1 is in May (0 in Apr), 00:30 Jan 1 is in Jan 2026 (0 in 2025)
        assert "2025" not in (st.time_trend or {})
        trend_2026 = {m.period: m.movies for m in (st.time_trend or {})["2026"]}
        assert trend_2026["Gen"] == 2
        assert trend_2026["Apr"] == 0
        assert trend_2026["Mag"] == 1
        assert trend_2026["Mar"] == 3
        assert trend_2026["Ott"] == 2

        # Runtime=0 treated as 100m -> 8 * 120 + 100 = 1060m
        assert st.total_watch_time["total_minutes"] == 1060
        assert st.personal_records == {"max_movies_in_day": "3", "max_movies_day": "2026-03-29"}

        # Dashboard stats: all 9 watches (including 2025-12-31 23:30 UTC = 2026-01-01 00:30 CET!) count in 2026
        dash = movie_stats_service.get_movie_dashboard_stats(db, u, now_utc=ref_now)
        assert dash.movies_watched_this_year == 9

        # Period filter & Watch Calendar on May 2026 include 2026-04-30 22:30 UTC (00:30 CEST May 1)
        apr_st = movie_stats_service.get_movie_full_stats(
            db, u, start_date=date(2026, 4, 1), end_date=date(2026, 4, 30), now_utc=ref_now
        )
        may_st = movie_stats_service.get_movie_full_stats(
            db, u, start_date=date(2026, 5, 1), end_date=date(2026, 5, 31), now_utc=ref_now
        )
        assert apr_st.total_watch_time["total_minutes"] == 0
        assert may_st.total_watch_time["total_minutes"] == 120

        executed_sql.clear()
        cal_may = movie_stats_service.get_movie_watch_calendar(
            db, u, start_date=date(2026, 5, 1), end_date=date(2026, 5, 31)
        )
        assert len(executed_sql) == 1
        assert len(cal_may) == 1
        assert cal_may[0].date_str == "2026-05-01"
    finally:
        db.close()


def test_movie_stats_synthetic_midnights_and_removed_movies_exclusion() -> None:
    db, executed_sql = _make_sqlite_session()
    try:
        u = User(username="mid_rem_u", email="midrem@test.local", password_hash="x")
        plat = UserTVPlatform(user_id=u.id, name="Netflix")
        db.add(u)
        db.flush()
        plat.user_id = u.id
        db.add(plat)

        kept = [
            TMDBMovie(tmdb_id=200 + i, title=f"Kept {i}", genres="Azione", runtime=90)
            for i in range(1, 6)
        ]
        removed = TMDBMovie(tmdb_id=999, title="Film Rimosso", genres="Horror", runtime=150)
        db.add_all([*kept, removed])
        db.flush()

        for m in kept:
            db.add(
                UserMovieTracking(
                    user_id=u.id,
                    movie_tmdb_id=m.tmdb_id,
                    status="watched",
                    added_at=datetime(2026, 11, 1, tzinfo=timezone.utc),
                )
            )
        # Note: `removed` (999) has NO row in `user_movie_tracking`, simulating deletion from library!

        db.add_all([
            # 1) Exact 00:00:00.000 UTC -> excluded from by_hour
            UserMovieLog(user_id=u.id, movie_tmdb_id=201, watched_at=datetime(2026, 11, 28, 0, 0, 0, 0, tzinfo=timezone.utc)),
            # 2) Exact 00:00:00.000 Europe/Rome winter (23:00 UTC Nov 27) -> excluded from by_hour
            UserMovieLog(user_id=u.id, movie_tmdb_id=202, watched_at=datetime(2026, 11, 28, 0, 0, 0, 0, tzinfo=ROME_TZ).astimezone(timezone.utc)),
            # 3) Exact 00:00:00.000 Europe/Rome summer (22:00 UTC Aug 14) -> excluded from by_hour
            UserMovieLog(user_id=u.id, movie_tmdb_id=203, watched_at=datetime(2026, 8, 15, 0, 0, 0, 0, tzinfo=ROME_TZ).astimezone(timezone.utc)),
            # 4) Real app tap at 00:00:00.000450 UTC (microsecond != 0) -> INCLUDED in by_hour["1"] (01:00 CET)
            UserMovieLog(user_id=u.id, movie_tmdb_id=204, watched_at=datetime(2026, 11, 28, 0, 0, 0, 450, tzinfo=timezone.utc), rating=8.0, viewing_platform_id=plat.id),
            # 5) Real app tap at 00:18:42.120 Europe/Rome -> INCLUDED in by_hour["0"]
            UserMovieLog(user_id=u.id, movie_tmdb_id=205, watched_at=datetime(2026, 11, 28, 0, 18, 42, 120000, tzinfo=ROME_TZ).astimezone(timezone.utc)),
            # 6) Orphaned log of removed movie 999 (latest date, Horror, 150m, rating 10) -> MUST BE COMPLETELY EXCLUDED!
            UserMovieLog(user_id=u.id, movie_tmdb_id=999, watched_at=datetime(2026, 11, 29, 21, 15, 10, tzinfo=timezone.utc), rating=10.0, viewing_platform_id=plat.id),
        ])
        db.commit()
        db.refresh(u)

        ref_now = datetime(2026, 11, 30, 10, 0, 0, tzinfo=timezone.utc)
        st = movie_stats_service.get_movie_full_stats(db, u, now_utc=ref_now)
        dash = movie_stats_service.get_movie_dashboard_stats(db, u, now_utc=ref_now)
        cal = movie_stats_service.get_movie_watch_calendar(
            db, u, start_date=date(2026, 11, 1), end_date=date(2026, 11, 30)
        )

        # Only 2 real timestamps (#4 and #5) in by_hour; all 5 kept logs (5 * 90 = 450m) in totals/days/records; 0 from removed 999!
        assert st.viewing_habits["by_hour"] == {"1": 1, "0": 1}
        assert st.total_watch_time["total_minutes"] == 450
        assert st.personal_records == {"max_movies_in_day": "4", "max_movies_day": "2026-11-28"}
        assert [g.genre for g in (st.genres_distribution or [])] == ["Azione"]
        assert dash.movies_watched_this_year == 5
        assert dash.last_watched_movie == "Kept 4"  # 01:00 CET > 00:18 CET on Nov 28; NOT "Film Rimosso"!
        assert len(cal) == 4
        assert all(item.movie_tmdb_id != 999 for item in cal)

        # Adding 12 extra movies + logs keeps O(1) query count at 2
        for k in range(12):
            mid = 300 + k
            db.add(TMDBMovie(tmdb_id=mid, title=f"Bulk {k}", genres="Thriller", runtime=100))
            db.flush()
            db.add(UserMovieTracking(user_id=u.id, movie_tmdb_id=mid, status="watched", added_at=ref_now))
            db.add(UserMovieLog(user_id=u.id, movie_tmdb_id=mid, watched_at=ref_now, rating=7.0))
        db.commit()
        db.refresh(u)

        executed_sql.clear()
        _ = movie_stats_service.get_movie_full_stats(db, u, now_utc=ref_now)
        assert len(executed_sql) == 2
    finally:
        db.close()


def test_pg17_movie_stats_and_calendar_on_dana_darc_and_fap_distro(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    cfg = dotenv_values(_ENV_TEST_PATH) if _ENV_TEST_PATH.exists() else {}
    url = os.environ.get("TEST_SMART_DATABASE_URL") or cfg.get("DATABASE_URL")
    if not url or not str(url).startswith("postgresql"):
        pytest.skip("PostgreSQL 17 test-smart non configurato")
    monkeypatch.setenv("APP_ENV", "test")

    eng = create_engine(str(url), pool_pre_ping=True)
    executed_sql: list[str] = []

    @event.listens_for(eng, "before_cursor_execute")
    def _count(_conn, _cur, stmt: str, _params, _ctx, _many) -> None:
        if not stmt.lstrip().upper().startswith("SET "):
            executed_sql.append(stmt)

    conn = eng.connect()
    tx = conn.begin()
    db = Session(bind=conn)
    try:
        assert_test_smart_only(db)
        conn.exec_driver_sql("SET TRANSACTION READ ONLY")
        ref_now = datetime(2026, 12, 23, 12, 0, 0, tzinfo=timezone.utc)

        dana = db.scalar(select(User).where(User.username == "dana.darc"))
        assert dana is not None
        extras_cleaned = db.get(TMDBMovie, 1717644) is None
        exp_total_dated_tracked = int(
            db.scalar(
                select(func.count(UserMovieLog.id))
                .join(
                    UserMovieTracking,
                    (UserMovieTracking.user_id == UserMovieLog.user_id)
                    & (UserMovieTracking.movie_tmdb_id == UserMovieLog.movie_tmdb_id),
                )
                .where(UserMovieLog.user_id == dana.id, UserMovieLog.watched_at.is_not(None))
            )
            or 0
        )
        exp_aug_cnt = 690 if extras_cleaned else 692
        exp_aug7_cnt = 268 if extras_cleaned else 270

        executed_sql.clear()
        dana_st = movie_stats_service.get_movie_full_stats(db, dana, now_utc=ref_now)
        assert len(executed_sql) == 2
        assert dana_st.personal_records["max_movies_day"] == "2026-08-07"
        assert int(dana_st.personal_records["max_movies_in_day"] or "0") == exp_aug7_cnt
        assert sum(int(v) for v in dana_st.viewing_habits["by_day"].values()) == exp_total_dated_tracked
        assert sum(int(v) for v in dana_st.viewing_habits["by_hour"].values()) == exp_total_dated_tracked

        executed_sql.clear()
        dana_cal_aug = movie_stats_service.get_movie_watch_calendar(
            db, dana, start_date=date(2026, 8, 1), end_date=date(2026, 8, 31)
        )
        assert len(executed_sql) == 1
        assert len(dana_cal_aug) == exp_aug_cnt
        assert sum(1 for c in dana_cal_aug if c.date_str == "2026-08-07") == exp_aug7_cnt

        fap = db.scalar(select(User).where(User.username == "fap_distro"))
        assert fap is not None
        fap_st = movie_stats_service.get_movie_full_stats(db, fap, now_utc=ref_now)
        # 47 exact 00:00:00.000 UTC midnights excluded from by_hour -> only 1 genuine watch at 00:xx Rome remains
        assert sum(int(v) for v in fap_st.viewing_habits["by_hour"].values()) == 1
        assert sum(int(v) for v in fap_st.viewing_habits["by_day"].values()) == 48
    finally:
        tx.rollback()
        db.close()
        conn.close()
        eng.dispose()
