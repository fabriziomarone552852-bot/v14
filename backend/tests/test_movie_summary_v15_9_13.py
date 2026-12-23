"""
Unit (SQLite) & PostgreSQL 17 (`test-smart`) parity tests for `v15.9.13` Block (a):
- `GET /trackers/movies/summary` (`movie_summary_loader.load_user_movie_summary_batch`)
- `my_rating` as exact average of rated logs
- `viewing_platforms`, `review_tags` with counts, compacted `credits_summary` (`None` vs `[]` vs `[{id, name}]`)
- `GET /trackers/tags/{tag_id}/reviews` (`tag_reviews_service.get_grouped_reviews_for_tag`)
- O(1) constant SQL query count (<= 3 queries regardless of catalog size)
"""
from __future__ import annotations

import json
import os
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from typing import List

import pytest
from dotenv import dotenv_values
from fastapi import HTTPException
from pydantic import TypeAdapter
from sqlalchemy import create_engine, event, select
from sqlalchemy.orm import Session, sessionmaker

from backend.core.database import Base
from backend.core.models import import_all_models

import_all_models()

from backend.domains.categories.models import CategoryGenre, UserCategory
from backend.domains.trackers import (
    movie_service,
    movie_summary_loader,
    review_tag_service,
    tag_reviews_service,
)
from backend.domains.trackers.models import (
    TMDBMovie,
    TMDBSeries,
    UserMovieLog,
    UserMovieTracking,
    UserSeriesLog,
    UserSeriesTracking,
    UserTVPlatform,
)
from backend.domains.trackers.movie_schemas import MovieSummaryResponse
from backend.domains.users.models import User
from backend.scripts.stress_env_guard import assert_test_smart_only

_ENV_TEST_PATH = Path(__file__).resolve().parents[1] / ".env.test"
_SUMMARY_ADAPTER = TypeAdapter(List[MovieSummaryResponse])


def _make_sqlite_session() -> tuple[Session, list[str]]:
    eng = create_engine("sqlite:///:memory:", connect_args={"check_same_thread": False})
    executed_sql: list[str] = []

    @event.listens_for(eng, "connect")
    def _fk(dbapi_conn, _rec) -> None:
        cur = dbapi_conn.cursor()
        cur.execute("PRAGMA foreign_keys=ON")
        cur.close()

    @event.listens_for(eng, "before_cursor_execute")
    def _count(_conn, _cur, stmt: str, _params, _ctx, _many) -> None:
        if not stmt.lstrip().upper().startswith("PRAGMA"):
            executed_sql.append(stmt)

    Base.metadata.create_all(bind=eng)
    db = sessionmaker(bind=eng, autoflush=False, autocommit=False)()
    return db, executed_sql


def test_movie_summary_o1_queries_avg_rating_platforms_tags_and_tag_endpoint() -> None:
    db, executed_sql = _make_sqlite_session()
    try:
        user = User(username="alice", email="alice@test.local", password_hash="h")
        other = User(username="bob", email="bob@test.local", password_hash="h")
        db.add_all([user, other])
        db.commit()
        db.refresh(user)
        db.refresh(other)

        tag_cult = UserCategory(
            user_id=user.id, category_name="Cult", colore="#ff0055", genre=CategoryGenre.MEDIA_TAG
        )
        tag_scifi = UserCategory(
            user_id=user.id, category_name="SciFi", colore="#0088ff", genre=CategoryGenre.MEDIA_TAG
        )
        other_tag = UserCategory(
            user_id=other.id, category_name="PrivatoBob", colore="#111111", genre=CategoryGenre.MEDIA_TAG
        )
        plat_cinema = UserTVPlatform(user_id=user.id, name="Sala IMAX")
        plat_bluray = UserTVPlatform(user_id=user.id, name="Blu-ray 4K")
        db.add_all([tag_cult, tag_scifi, other_tag, plat_cinema, plat_bluray])
        db.flush()

        now = datetime(2026, 12, 20, 21, 0, tzinfo=timezone.utc)

        # Movie 1: 2 rated logs (8.0 and 5.0 -> avg 6.5) + 1 undated unrated log, 2 platforms, 2 tags, credits list
        m1 = TMDBMovie(
            tmdb_id=101,
            title="Blade Runner",
            original_title="Blade Runner",
            overview="Trama lunghissima che NON deve finire nel summary",
            poster_path="/p1.jpg",
            backdrop_path="/b1.jpg",
            genres="Fantascienza, Thriller",
            runtime=117,
            release_date=date(1982, 6, 25),
            credits_summary=[
                {"id": 1, "name": "Harrison Ford", "role": "Rick Deckard", "department": "Acting", "profile_path": "/hf.jpg"},
                {"id": 2, "name": "Ridley Scott", "role": "Director", "department": "Directing", "profile_path": "/rs.jpg"},
            ],
            watch_providers=[{"provider_id": 8, "provider_name": "Netflix", "logo_path": "/nf.png"}],
            providers_synced_at=now,
        )
        # Movie 2: credits_summary = [] (404/empty on TMDB -> must stay [], NOT None!)
        m2 = TMDBMovie(
            tmdb_id=102,
            title="Corto Raro",
            overview="Altra trama",
            credits_summary=[],
        )
        # Movie 3..15: credits_summary = None (never synced -> must stay None), verifies O(1) query count
        extra_movies = [
            TMDBMovie(tmdb_id=200 + i, title=f"Extra {i}", overview=f"Ov {i}", credits_summary=None)
            for i in range(13)
        ]
        db.add_all([m1, m2, *extra_movies])
        db.flush()

        db.add_all([
            UserMovieTracking(user_id=user.id, movie_tmdb_id=101, status="watched", added_at=now),
            UserMovieTracking(user_id=user.id, movie_tmdb_id=102, status="to_watch", added_at=now - timedelta(days=1)),
            *[
                UserMovieTracking(
                    user_id=user.id,
                    movie_tmdb_id=200 + i,
                    status="to_watch",
                    added_at=now - timedelta(days=2 + i),
                )
                for i in range(13)
            ],
        ])
        l1 = UserMovieLog(
            user_id=user.id,
            movie_tmdb_id=101,
            rating=8.0,
            notes="Capolavoro visivo assoluto",
            viewing_platform_id=plat_cinema.id,
            watched_at=now - timedelta(days=10),
        )
        l2 = UserMovieLog(
            user_id=user.id,
            movie_tmdb_id=101,
            rating=5.0,
            notes="Rivisto in versione Final Cut",
            viewing_platform_id=plat_bluray.id,
            watched_at=now,
        )
        l3_historic = UserMovieLog(
            user_id=user.id,
            movie_tmdb_id=101,
            rating=None,
            notes=None,
            watched_at=None,
        )
        db.add_all([l1, l2, l3_historic])
        db.flush()

        review_tag_service.sync_review_tags(db, user.id, [tag_cult.id, tag_scifi.id], movie_log_id=l1.id)
        review_tag_service.sync_review_tags(db, user.id, [tag_cult.id], movie_log_id=l2.id)

        # Add a TV series review with the same tag_cult to test cross-media tag endpoint
        s1 = TMDBSeries(tmdb_id=501, title="Severance", tmdb_status="Returning Series", first_air_date=date(2022, 2, 18))
        db.add(s1)
        db.flush()
        db.add(UserSeriesTracking(user_id=user.id, series_tmdb_id=501, status="watching", added_at=now))
        sl1 = UserSeriesLog(user_id=user.id, series_tmdb_id=501, rating=9.0, notes="Regia ipnotica", watched_at=now)
        db.add(sl1)
        db.flush()
        review_tag_service.sync_review_tags(db, user.id, [tag_cult.id], series_log_id=sl1.id)

        # Measure exact SQL query count of `load_user_movie_summary_batch` across 15 tracked movies
        db.refresh(user)
        executed_sql.clear()
        summaries = movie_summary_loader.load_user_movie_summary_batch(db, user)
        assert len(executed_sql) == 3, f"Expected exactly 3 O(1) SQL queries, got {len(executed_sql)}"
        assert len(summaries) == 15

        raw_json = _SUMMARY_ADAPTER.dump_json(summaries).decode("utf-8")
        parsed = json.loads(raw_json)
        assert "Trama lunghissima" not in raw_json
        assert "Capolavoro visivo" not in raw_json
        assert "overview" not in parsed[0]
        assert "logs" not in parsed[0]
        assert "quotes" not in parsed[0]

        s_101 = next(x for x in summaries if x.tmdb_id == 101)
        assert s_101.watch_count == 3
        assert s_101.reviews_count == 3
        assert s_101.my_rating == pytest.approx(6.5)
        assert s_101.viewing_platforms == ["Blu-ray 4K", "Sala IMAX"]
        assert [(t.category_name, t.count) for t in s_101.review_tags] == [("cult", 2), ("scifi", 1)]
        assert [c.model_dump() for c in (s_101.credits_summary or [])] == [
            {"id": 1, "name": "Harrison Ford"},
            {"id": 2, "name": "Ridley Scott"},
        ]

        # Full detail endpoint must compute the exact same average my_rating (6.5)
        full_list = movie_service.list_user_movies(db, user)
        f_101 = next(x for x in full_list if x.tmdb_id == 101)
        assert f_101.my_rating == pytest.approx(6.5)

        # Distinguish [] vs None on credits_summary
        s_102 = next(x for x in summaries if x.tmdb_id == 102)
        s_200 = next(x for x in summaries if x.tmdb_id == 200)
        assert s_102.credits_summary == []
        assert s_200.credits_summary is None

        # On-demand `/trackers/tags/{tag_id}/reviews`
        grouped = tag_reviews_service.get_grouped_reviews_for_tag(db, user, tag_cult.id)
        assert grouped.total_reviews_count == 3
        assert len(grouped.movie_groups) == 1
        assert grouped.movie_groups[0].tmdb_id == 101
        assert len(grouped.movie_groups[0].reviews) == 2
        assert {r.notes for r in grouped.movie_groups[0].reviews} == {
            "Capolavoro visivo assoluto",
            "Rivisto in versione Final Cut",
        }
        assert len(grouped.series_groups) == 1
        assert grouped.series_groups[0].tmdb_id == 501

        # Foreign user's tag -> 404
        with pytest.raises(HTTPException) as exc_info:
            tag_reviews_service.get_grouped_reviews_for_tag(db, user, other_tag.id)
        assert exc_info.value.status_code == 404
    finally:
        db.close()


def test_pg17_movie_summary_parity_with_full_endpoint_on_real_users(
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

        for uname in ("dana.darc", "fap_distro"):
            user = db.scalar(select(User).where(User.username == uname))
            assert user is not None

            full_movies = movie_service.list_user_movies(db, user)
            executed_sql.clear()
            summaries = movie_summary_loader.load_user_movie_summary_batch(db, user)

            assert len(executed_sql) <= 3
            assert [s.tmdb_id for s in summaries] == [m.tmdb_id for m in full_movies]

            for s, f in zip(summaries, full_movies):
                assert s.id == f.id
                assert s.title == f.title
                assert s.status == f.status
                assert s.watch_count == f.watch_count
                assert s.reviews_count == len(f.logs)
                assert s.my_rating == pytest.approx(f.my_rating) if f.my_rating is not None else s.my_rating is None
                assert s.my_last_watched_at == f.my_last_watched_at
                assert s.obtained_at == f.obtained_at
                exp_plats = sorted({lg.viewing_platform_name.strip() for lg in f.logs if lg.viewing_platform_name and lg.viewing_platform_name.strip()})
                assert s.viewing_platforms == exp_plats
                if f.credits_summary is None:
                    assert s.credits_summary is None
                else:
                    exp_creds = [
                        {"id": c.id, "name": c.name}
                        for c in f.credits_summary
                        if c.name and c.name.strip()
                    ]
                    assert [c.model_dump() for c in (s.credits_summary or [])] == exp_creds
    finally:
        tx.rollback()
        db.close()
        conn.close()
        eng.dispose()
