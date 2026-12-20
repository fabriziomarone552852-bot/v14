"""
Tests for `v15.9.10` TV Series performance & SQL index migration improvements:
- Pre-flight duplicate guard on `user_series_tracking(user_id, series_tmdb_id)`
- Index-friendly `get_dashboard_stats` (`/series/stats`), including historic `NULL` fallback
- Lightweight scalar `get_series_watch_calendar` (`notes=None`, exact item parity)
- Direct Pydantic v2 `TypeAdapter.dump_json` responses on `/series/summary`, `/diary/next`,
  and `/series/watch-calendar`.
"""
from __future__ import annotations

import importlib.util
import json
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

import pytest
from sqlalchemy import create_engine, event
from sqlalchemy.orm import sessionmaker

from backend.core.database import Base
from backend.core.models import import_all_models

import_all_models()

from backend.domains.trackers import repository
from backend.domains.trackers.models import (
    TMDBEpisode,
    TMDBSeries,
    UserEpisodeLog,
    UserSeriesLog,
    UserSeriesTracking,
)
from backend.domains.trackers.router import (
    get_diary_history_endpoint,
    get_diary_next_endpoint,
    get_my_series_summary,
    get_series_watch_calendar_endpoint,
)
from backend.domains.users.models import User

MIGRATION_PATH = (
    Path(__file__).resolve().parents[2]
    / "alembic"
    / "versions"
    / "9f10b2c4e6a8_add_v15_9_10_series_perf_indexes.py"
)


def _load_migration_module():
    spec = importlib.util.spec_from_file_location("mig_9f10b2c4e6a8", MIGRATION_PATH)
    assert spec and spec.loader
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def _make_sqlite_session():
    eng = create_engine("sqlite:///:memory:")
    Base.metadata.create_all(eng)
    return eng, sessionmaker(bind=eng)()


def test_duplicate_guard_aborts_cleanly_when_duplicates_exist() -> None:
    eng, db = _make_sqlite_session()
    try:
        u = User(username="dup_u", email="dup@test.local", password_hash="x")
        s = TMDBSeries(tmdb_id=101, title="Dup Show", last_sync_at=datetime.now(timezone.utc))
        db.add_all([u, s])
        db.flush()

        # Pass with single tracking row
        db.add(UserSeriesTracking(user_id=u.id, series_tmdb_id=101, status="watching"))
        db.commit()

        mig = _load_migration_module()
        with eng.connect() as conn:
            mig.assert_no_user_series_tracking_duplicates(conn)

        # Insert duplicate (user_id, series_tmdb_id) and verify clean RuntimeError abort
        db.add(UserSeriesTracking(user_id=u.id, series_tmdb_id=101, status="watched"))
        db.commit()

        with eng.connect() as conn:
            with pytest.raises(RuntimeError, match="MIGRAZIONE INTERROTTA"):
                mig.assert_no_user_series_tracking_duplicates(conn)
    finally:
        db.close()
        eng.dispose()


def test_dashboard_stats_and_historic_null_fallback() -> None:
    eng, db = _make_sqlite_session()
    try:
        now_utc = datetime.now(timezone.utc)
        u = User(username="stats_u", email="stats@test.local", password_hash="x")
        s1 = TMDBSeries(tmdb_id=201, title="Alpha", last_sync_at=now_utc)
        s2 = TMDBSeries(tmdb_id=202, title="Beta", last_sync_at=now_utc)
        db.add_all([u, s1, s2])
        db.flush()

        ep1 = TMDBEpisode(series_tmdb_id=201, season_number=1, episode_number=1, title="Pilot")
        ep2 = TMDBEpisode(series_tmdb_id=202, season_number=2, episode_number=5, title="Mid")
        db.add_all([ep1, ep2])
        db.flush()

        db.add_all([
            UserSeriesTracking(user_id=u.id, series_tmdb_id=201, status="watching", added_at=now_utc),
            UserSeriesTracking(
                user_id=u.id, series_tmdb_id=202, status="watched", added_at=now_utc, updated_at=now_utc
            ),
        ])
        # Historic-only log first (`watched_at=None`)
        db.add(UserEpisodeLog(user_id=u.id, episode_id=ep1.id, watched_at=None))
        db.commit()

        st_null = repository.get_dashboard_stats(db, u.id)
        assert st_null["ep_count"] == 0
        assert st_null["total_series"] == 2
        assert st_null["series_comp"] == 1
        assert st_null["last_ep"] == "Alpha S01E01"
        assert st_null["last_completed"] == "Beta"

        # Add dated log -> must supersede NULL log
        db.add(UserEpisodeLog(user_id=u.id, episode_id=ep2.id, watched_at=now_utc))
        db.commit()

        st_dated = repository.get_dashboard_stats(db, u.id)
        assert st_dated["ep_count"] == 1
        assert st_dated["last_ep"] == "Beta S02E05"
    finally:
        db.close()
        eng.dispose()


def test_typeadapter_endpoints_and_lightweight_watch_calendar() -> None:
    eng, db = _make_sqlite_session()
    try:
        now_utc = datetime(2026, 8, 15, 14, 30, 0, tzinfo=timezone.utc)
        u = User(username="cal_u", email="cal@test.local", password_hash="x")
        s = TMDBSeries(
            tmdb_id=301,
            title="Severance",
            poster_path="/sev.jpg",
            tmdb_status="Returning Series",
            first_air_date=date(2022, 2, 18),
            watch_providers=[{"provider_id": 350, "provider_name": "Apple TV+", "logo_path": "/a.jpg", "type": "flatrate"}],
            credits_summary=[{"id": 10, "name": "Adam Scott", "role": "Mark", "department": "Acting"}],
            last_sync_at=now_utc,
        )
        db.add_all([u, s])
        db.flush()

        ep1 = TMDBEpisode(
            series_tmdb_id=301, season_number=1, episode_number=1, title="Good News", air_date=date(2022, 2, 18)
        )
        ep2 = TMDBEpisode(
            series_tmdb_id=301, season_number=1, episode_number=2, title="Half Loop", air_date=date(2022, 2, 18)
        )
        db.add_all([ep1, ep2])
        db.flush()

        db.add(UserSeriesTracking(user_id=u.id, series_tmdb_id=301, status="watching", added_at=now_utc))
        db.add(
            UserEpisodeLog(
                user_id=u.id,
                episode_id=ep1.id,
                rating=9.0,
                notes="Long review note omitted from calendar payload",
                watched_at=now_utc,
            )
        )
        db.add(
            UserSeriesLog(
                user_id=u.id,
                series_tmdb_id=301,
                rating=9.5,
                notes="Series review",
                watched_at=datetime(2026, 8, 20, 18, 0, 0, tzinfo=timezone.utc),
            )
        )
        db.commit()

        sum_resp = get_my_series_summary(db=db, current_user=u)
        sum_json = json.loads(sum_resp.body.decode("utf-8"))
        assert len(sum_json) == 1
        assert sum_json[0]["tmdb_id"] == 301
        assert sum_json[0]["episodes_watched"] == 1
        assert sum_json[0]["credits_summary"] == [{"id": 10, "name": "Adam Scott"}]
        assert sum_json[0]["watch_providers"] == [
            {"provider_id": 350, "provider_name": "Apple TV+", "logo_path": "/a.jpg"}
        ]

        next_resp = get_diary_next_endpoint(db=db, current_user=u)
        next_json = json.loads(next_resp.body.decode("utf-8"))
        assert len(next_json) == 1
        assert next_json[0]["episode"]["episode_number"] == 2

        cal_resp = get_series_watch_calendar_endpoint(
            start_date=date(2026, 8, 1), end_date=date(2026, 8, 31), db=db, current_user=u
        )
        cal_json = json.loads(cal_resp.body.decode("utf-8"))
        assert len(cal_json) == 2
        assert cal_json[0]["date_str"] == "2026-08-15"
        assert cal_json[0]["notes"] is None
        assert cal_json[0]["rating"] == 9.0
        assert cal_json[1]["date_str"] == "2026-08-20"
        assert cal_json[1]["episode_id"] == 0
    finally:
        db.close()
        eng.dispose()


def test_diary_history_constant_queries_across_25_distinct_days() -> None:
    eng, db = _make_sqlite_session()
    try:
        base_utc = datetime(2026, 10, 1, 18, 0, 0, tzinfo=timezone.utc)
        u = User(username="hist_o1", email="histo1@test.local", password_hash="x")
        s = TMDBSeries(tmdb_id=401, title="Daily Show", last_sync_at=base_utc)
        db.add_all([u, s])
        db.flush()

        eps = [
            TMDBEpisode(series_tmdb_id=401, season_number=1, episode_number=i + 1, title=f"Ep {i + 1}")
            for i in range(40)
        ]
        db.add_all(eps)
        db.flush()
        db.add(UserSeriesTracking(user_id=u.id, series_tmdb_id=401, status="watching", added_at=base_utc))
        for i, ep in enumerate(eps):
            db.add(
                UserEpisodeLog(
                    user_id=u.id,
                    episode_id=ep.id,
                    watched_at=base_utc + timedelta(days=i),
                )
            )
        db.commit()

        queries_executed = 0

        def _before_cursor_execute(*_args) -> None:
            nonlocal queries_executed
            queries_executed += 1

        event.listen(eng, "before_cursor_execute", _before_cursor_execute)
        resp = get_diary_history_endpoint(cursor=None, limit=30, db=db, current_user=u)
        event.remove(eng, "before_cursor_execute", _before_cursor_execute)

        payload = json.loads(resp.body.decode("utf-8"))
        assert len(payload["items"]) == 30
        assert payload["next_cursor"] is not None
        # Even across 30 distinct calendar days, query count must be constant O(1) <= 8 (actually 5)
        assert queries_executed <= 8, f"Expected <= 8 queries, got {queries_executed}"
    finally:
        db.close()
        eng.dispose()
