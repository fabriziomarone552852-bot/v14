"""
Unit tests for `v15.9.13` Block (e):
1. Bingers Movie import (`process_bingers_import`):
   - Never inserts synthetic placeholder `TMDBMovie` rows on HTTP 404 or timeout;
   - Resolves stale 404 Bingers movie IDs via deterministic `/search/movie` exact title + year (`±1`)
     (e.g. `1638523` *Arthur and the Great Adventure* 2010 -> `42949`);
   - Skips unresolvable 404 extras (e.g. `1717644` *Kitchen Sequence*) and reports them in
     `skipped_unmatched_movies` / `skipped_unmatched_movies_count`;
   - `resolve_missing_tmdb_ids_by_tvdb` picks `movie_results` when `type == "movie"` and
     `tv_results` when `type == "show"`;
   - `import_movie_rating_row` updates an existing reviewed log (`notes` populated) in place
     without inserting a fake rewatch `UserMovieLog`.
2. Letterboxd import (`process_letterboxd_import`):
   - If `/movie/{id}` detail fetch times out after `/search/movie` matched an ID not yet in DB,
     does NOT keep `tid` in `resolved` (zero ForeignKey `IntegrityError` 500) and reports the
     title in `unmatched_titles`.
3. Option 5A placeholder cleanup (`analyze_placeholder_movies_cleanup` + `apply_placeholder_movies_cleanup`):
   - Remaps `1638523 -> 42949`, deletes `1717644` & `1729698` when `127585` is `watched`,
     and aborts atomically if an extra unexpectedly carries a rating or review note.
"""
from __future__ import annotations

import asyncio
import io
from datetime import date, datetime, timezone
from typing import Any, Dict

import httpx
import pytest
from fastapi import UploadFile
from sqlalchemy import create_engine, event, select
from sqlalchemy.orm import Session, sessionmaker

from backend.core.database import Base
from backend.core.models import import_all_models

import_all_models()

from backend.domains.trackers import (
    bingers_prefetch,
    bingers_sync,
    letterboxd_resolver,
    letterboxd_sync,
    movie_service,
    service as trackers_service,
)
from backend.domains.trackers.models import (
    TMDBMovie,
    UserMovieLog,
    UserMovieTracking,
)
from backend.domains.trackers.movie_placeholder_cleanup import (
    analyze_placeholder_movies_cleanup,
    apply_placeholder_movies_cleanup,
)
from backend.domains.users.models import User


def _make_sqlite_session() -> Session:
    eng = create_engine("sqlite:///:memory:", connect_args={"check_same_thread": False})

    @event.listens_for(eng, "connect")
    def _fk(dbapi_conn, _rec) -> None:
        cur = dbapi_conn.cursor()
        cur.execute("PRAGMA foreign_keys=ON")
        cur.close()

    Base.metadata.create_all(bind=eng)
    return sessionmaker(bind=eng, autoflush=False, autocommit=False)()


def _upload_csv(name: str, text: str) -> UploadFile:
    return UploadFile(filename=name, file=io.BytesIO(text.encode("utf-8")))


def test_bingers_movie_import_no_placeholders_404_remap_tvdb_type_and_rating_in_place(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    db = _make_sqlite_session()
    try:
        user = User(username="bing_u", email="bing@test.local", password_hash="x")
        # Pre-existing movie 550 (Fight Club) with an existing review note & rating 7.0
        m550 = TMDBMovie(tmdb_id=550, title="Fight Club", runtime=139, release_date=date(1999, 10, 15))
        db.add_all([user, m550])
        db.commit()
        db.refresh(user)

        watched_ts = datetime(2026, 8, 7, 20, 0, tzinfo=timezone.utc)
        db.add(UserMovieTracking(user_id=user.id, movie_tmdb_id=550, status="watched", added_at=watched_ts))
        db.add(
            UserMovieLog(
                user_id=user.id,
                movie_tmdb_id=550,
                rating=7.0,
                notes="Recensione scritta su Vita da preservare",
                watched_at=watched_ts,
            )
        )
        db.commit()

        monkeypatch.setattr(trackers_service, "get_tmdb_headers", lambda: {"Authorization": "Bearer test"})
        monkeypatch.setattr(movie_service, "get_tmdb_headers", lambda: {"Authorization": "Bearer test"})

        class _MockBingersTMDBClient:
            def __init__(self, *args: Any, **kwargs: Any) -> None:
                pass

            async def __aenter__(self) -> "_MockBingersTMDBClient":
                return self

            async def __aexit__(self, *args: Any) -> None:
                return None

            async def get(self, url: str, **kwargs: Any) -> httpx.Response:
                params = kwargs.get("params") or {}
                req = httpx.Request("GET", url)
                if "/find/7777" in url:
                    # Returns BOTH tv_results (9999) and movie_results (603 Matrix) -> movie row must pick 603!
                    return httpx.Response(
                        200,
                        json={"tv_results": [{"id": 9999}], "movie_results": [{"id": 603}]},
                        request=req,
                    )
                if url.endswith("/movie/1638523") or url.endswith("/movie/1717644"):
                    return httpx.Response(404, json={"status_message": "Not found"}, request=req)
                if url.endswith("/movie/42949"):
                    return httpx.Response(
                        200,
                        json={
                            "id": 42949,
                            "title": "Arthur e la guerra dei due mondi",
                            "original_title": "Arthur 3: la guerre des deux mondes",
                            "overview": "Terzo capitolo di Arthur.",
                            "poster_path": "/arthur3.jpg",
                            "release_date": "2010-08-22",
                            "runtime": 101,
                            "genres": [{"id": 16, "name": "Animazione"}],
                        },
                        request=req,
                    )
                if url.endswith("/movie/603"):
                    return httpx.Response(
                        200,
                        json={
                            "id": 603,
                            "title": "Matrix",
                            "original_title": "The Matrix",
                            "poster_path": "/matrix.jpg",
                            "release_date": "1999-03-31",
                            "runtime": 136,
                        },
                        request=req,
                    )
                if "/search/movie" in url:
                    q = str(params.get("query") or "")
                    if "Arthur and the Great Adventure" in q:
                        return httpx.Response(
                            200,
                            json={
                                "results": [
                                    {
                                        "id": 42949,
                                        "title": "Arthur and the Great Adventure",
                                        "original_title": "Arthur 3: la guerre des deux mondes",
                                        "release_date": "2010-08-22",
                                        "popularity": 18.5,
                                    }
                                ]
                            },
                            request=req,
                        )
                    return httpx.Response(200, json={"results": []}, request=req)
                return httpx.Response(404, json={}, request=req)

        monkeypatch.setattr(bingers_prefetch.httpx, "AsyncClient", _MockBingersTMDBClient)

        library_csv = (
            "type,tmdb_id,tvdb_id,title,year,list_status,added_at\n"
            "movie,1638523,,Arthur and the Great Adventure,2010,following,2026-08-07T18:00:00Z\n"
            "movie,1717644,,X-Men: Days of Future Past - Kitchen Sequence,2014,following,2026-08-07T18:00:00Z\n"
            "movie,,7777,The Matrix,1999,completed,2026-08-07T18:00:00Z\n"
        )
        watches_csv = (
            "type,tmdb_id,title,year,plays,first_watched_at,last_watched_at\n"
            "movie,1638523,Arthur and the Great Adventure,2010,1,2026-08-07T19:00:00Z,2026-08-07T19:00:00Z\n"
            "movie,1717644,X-Men: Days of Future Past - Kitchen Sequence,2014,1,2026-08-07T19:05:00Z,2026-08-07T19:05:00Z\n"
        )
        ratings_csv = (
            "type,tmdb_id,title,year,rating\n"
            "movie,550,Fight Club,1999,4.5\n"
        )

        report = asyncio.run(
            bingers_sync.process_bingers_import(
                db,
                user,
                [
                    _upload_csv("library.csv", library_csv),
                    _upload_csv("watches.csv", watches_csv),
                    _upload_csv("ratings.csv", ratings_csv),
                ],
            )
        )
        assert report["success"] is True

        # 1) ZERO placeholder rows for 1638523 or 1717644!
        assert db.get(TMDBMovie, 1638523) is None
        assert db.get(TMDBMovie, 1717644) is None

        # 2) 1638523 deterministically remapped to real 42949 (Arthur e la guerra dei due mondi) as 'watched'!
        arthur = db.get(TMDBMovie, 42949)
        assert arthur is not None and arthur.title == "Arthur e la guerra dei due mondi"
        arthur_trk = db.scalar(
            select(UserMovieTracking).where(
                UserMovieTracking.user_id == user.id, UserMovieTracking.movie_tmdb_id == 42949
            )
        )
        assert arthur_trk is not None and arthur_trk.status == "watched"

        # 3) tvdb_id 7777 with type='movie' picked movie_results (603 Matrix), NOT tv_results (9999)!
        assert db.get(TMDBMovie, 603) is not None

        # 4) Unmatched 1717644 reported cleanly in `skipped_unmatched_movies`
        assert report["movies_skipped"] == 1
        assert report["skipped_unmatched_movies_count"] == 2  # library.csv + watches.csv
        assert {m["tmdb_id"] for m in report["skipped_unmatched_movies"]} == {1717644}

        # 5) Fight Club (550) rating updated in place to 9.0 (4.5 * 2) preserving note and 1 single log!
        fc_logs = db.execute(
            select(UserMovieLog).where(UserMovieLog.user_id == user.id, UserMovieLog.movie_tmdb_id == 550)
        ).scalars().all()
        assert len(fc_logs) == 1
        assert fc_logs[0].rating == 9.0
        assert fc_logs[0].notes == "Recensione scritta su Vita da preservare"
    finally:
        db.close()


def test_letterboxd_detail_timeout_does_not_raise_fk_integrity_error(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    db = _make_sqlite_session()
    try:
        user = User(username="lb_u", email="lb@test.local", password_hash="x")
        db.add(user)
        db.commit()
        db.refresh(user)

        monkeypatch.setattr(movie_service, "get_tmdb_headers", lambda: {"Authorization": "Bearer test"})

        class _SearchOkDetailTimeoutClient:
            def __init__(self, *args: Any, **kwargs: Any) -> None:
                pass

            async def __aenter__(self) -> "_SearchOkDetailTimeoutClient":
                return self

            async def __aexit__(self, *args: Any) -> None:
                return None

            async def get(self, url: str, **kwargs: Any) -> httpx.Response:
                req = httpx.Request("GET", url)
                if "/search/movie" in url:
                    return httpx.Response(
                        200,
                        json={
                            "results": [
                                {"id": 27205, "title": "Inception", "release_date": "2010-07-16", "popularity": 50.0}
                            ]
                        },
                        request=req,
                    )
                raise httpx.ConnectTimeout("")

        monkeypatch.setattr(letterboxd_resolver.httpx, "AsyncClient", _SearchOkDetailTimeoutClient)

        watched_csv = "Date,Name,Year,Letterboxd URI\n2026-12-01,Inception,2010,https://boxd.it/1skk\n"
        res = asyncio.run(
            letterboxd_sync.process_letterboxd_import(db, user, [_upload_csv("watched.csv", watched_csv)])
        )
        # Zero FK IntegrityError! Reported cleanly in unmatched_titles because detail could not be persisted
        assert res["success"] is True
        assert res["movies_imported"] == 0
        assert res["unmatched_titles"] == ["Inception (2010)"]
    finally:
        db.close()


def test_option_5a_placeholder_movies_cleanup_remap_drop_and_safety_guard() -> None:
    db = _make_sqlite_session()
    try:
        dana = User(username="dana.darc", email="dana@test.local", password_hash="x")
        db.add(dana)
        db.flush()

        ts = datetime(2026, 8, 7, 19, 0, tzinfo=timezone.utc)
        db.add_all([
            TMDBMovie(tmdb_id=127585, title="X-Men - Giorni di un futuro passato", poster_path="/xmen.jpg", overview="Ok", genres="Azione", runtime=132, vote_average=7.9),
            TMDBMovie(tmdb_id=1638523, title="Arthur and the Great Adventure", release_date=date(2010, 1, 1)),
            TMDBMovie(tmdb_id=1717644, title="X-Men: Days of Future Past - Kitchen Sequence", release_date=date(2014, 1, 1)),
            TMDBMovie(tmdb_id=1729698, title="X-Men: Days of Future Past - The Rogue Cut", release_date=date(2015, 1, 1)),
        ])
        db.flush()
        for mid in (127585, 1638523, 1717644, 1729698):
            db.add(UserMovieTracking(user_id=dana.id, movie_tmdb_id=mid, status="watched", added_at=ts))
            db.add(UserMovieLog(user_id=dana.id, movie_tmdb_id=mid, watched_at=ts))
        db.commit()

        # Safety guard test: if 1717644 had a rating, plan marks it UNSAFE and apply refuses to run!
        extra_log = db.scalar(select(UserMovieLog).where(UserMovieLog.movie_tmdb_id == 1717644))
        assert extra_log is not None
        extra_log.rating = 8.0
        db.commit()

        unsafe_plan = analyze_placeholder_movies_cleanup(db)
        assert not unsafe_plan.is_safe_to_apply
        with pytest.raises(RuntimeError):
            apply_placeholder_movies_cleanup(db, {})

        # Clear rating -> matches real production state (0 ratings, 0 notes) -> atomic apply succeeds!
        extra_log.rating = None
        db.commit()

        safe_plan = analyze_placeholder_movies_cleanup(db)
        assert safe_plan.is_safe_to_apply
        prefetched: Dict[int, Dict[str, Any]] = {
            42949: {
                "id": 42949,
                "title": "Arthur e la guerra dei due mondi",
                "original_title": "Arthur 3: la guerre des deux mondes",
                "overview": "Capitolo finale della trilogia.",
                "poster_path": "/arthur3.jpg",
                "release_date": "2010-08-22",
                "runtime": 101,
                "vote_average": 5.8,
                "genres": [{"id": 16, "name": "Animazione"}],
            }
        }
        summary = apply_placeholder_movies_cleanup(db, prefetched)
        assert summary == {"remapped_movies": 1, "remapped_logs": 1, "deleted_extras": 2}
        assert analyze_placeholder_movies_cleanup(db).is_already_clean
        assert db.get(TMDBMovie, 42949) is not None
        assert db.scalar(
            select(UserMovieTracking.status).where(
                UserMovieTracking.user_id == dana.id, UserMovieTracking.movie_tmdb_id == 42949
            )
        ) == "watched"
    finally:
        db.close()
