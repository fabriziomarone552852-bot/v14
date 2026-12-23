"""
Unit tests for `v15.9.13` Block (d) (`TRACKERS-068` — TMDB Resilience):
1. 24h dual-layer cache (RAM + persistent `config` DB row `tmdb_cache:<name>`) for
   movie & TV genres/providers, including container-restart recovery and stale-on-error
   fallback after 24h expiry when TMDB times out (`httpx.ConnectTimeout("")`), plus
   cold-boot empty fallback without caching transient failures.
2. `format_tmdb_error(httpx.ConnectTimeout(""))` non-empty reason in runtime backfill logs.
3. Controlled `503 Service Unavailable` on foreground TMDB search timeout (never unhandled 500)
   and non-fatal `/collection/{id}` failure inside `get_tmdb_movie_extras`.
"""
from __future__ import annotations

import asyncio
import logging
from typing import Any, List

import httpx
import pytest
from fastapi import HTTPException
from sqlalchemy import create_engine, select
from sqlalchemy.orm import Session, sessionmaker

from backend.core.database import Base
from backend.core.models import import_all_models

import_all_models()

from backend.domains.config.models import Config
from backend.domains.trackers import movie_service, service as trackers_service
from backend.domains.trackers.tmdb_resilience import (
    TMDB_TIMEOUT,
    clear_tmdb_static_ram_cache,
    format_tmdb_error,
    get_cached_tmdb_static_catalog,
)


def _make_sqlite_session() -> Session:
    eng = create_engine("sqlite:///:memory:", connect_args={"check_same_thread": False})
    Base.metadata.create_all(bind=eng)
    return sessionmaker(bind=eng, autoflush=False, autocommit=False)()


def test_format_tmdb_error_and_runtime_backfill_non_empty_log(
    monkeypatch: pytest.MonkeyPatch,
    caplog: pytest.LogCaptureFixture,
) -> None:
    empty_timeout = httpx.ConnectTimeout("")
    assert str(empty_timeout) == ""
    formatted = format_tmdb_error(empty_timeout)
    assert "ConnectTimeout" in formatted and len(formatted) >= len("ConnectTimeout")
    assert TMDB_TIMEOUT.connect == 5.0 and TMDB_TIMEOUT.read == 12.0

    db = _make_sqlite_session()
    try:
        import backend.core.database as core_db

        monkeypatch.setattr(core_db, "SessionLocal", lambda: db)
        monkeypatch.setattr(db, "close", lambda: None)

        async def _boom(_db: Session, _tid: int):
            raise httpx.ConnectTimeout("")

        monkeypatch.setattr(trackers_service, "sync_tmdb_series_metadata_only", _boom)

        with caplog.at_level(logging.WARNING):
            asyncio.run(trackers_service.background_sync_missing_episode_runtimes([1395]))

        matching = [r.getMessage() for r in caplog.records if "Backfill runtime fallito per serie 1395" in r.getMessage()]
        assert len(matching) == 1
        assert "ConnectTimeout" in matching[0]
    finally:
        clear_tmdb_static_ram_cache()


def test_tmdb_24h_dual_cache_restart_recovery_and_stale_on_error() -> None:
    clear_tmdb_static_ram_cache()
    db = _make_sqlite_session()
    try:
        calls = 0

        async def _cold_fail() -> List[dict[str, Any]]:
            nonlocal calls
            calls += 1
            raise httpx.ConnectTimeout("")

        # 1) Cold first boot with TMDB down -> returns empty_fallback ([]), does NOT persist empty error!
        cold_res = asyncio.run(
            get_cached_tmdb_static_catalog(
                cache_name="movie_genres",
                fetcher=_cold_fail,
                empty_fallback=[],
                db=db,
                now_epoch=1000.0,
            )
        )
        assert cold_res == []
        assert calls == 1
        assert db.scalar(select(Config).where(Config.key == "tmdb_cache:movie_genres")) is None

        # 2) TMDB recovers -> populates RAM + Config table
        sample_genres = [{"id": 28, "name": "Azione"}, {"id": 878, "name": "Fantascienza"}]

        async def _fetch_ok() -> List[dict[str, Any]]:
            nonlocal calls
            calls += 1
            return sample_genres

        ok_res = asyncio.run(
            get_cached_tmdb_static_catalog(
                cache_name="movie_genres",
                fetcher=_fetch_ok,
                empty_fallback=[],
                db=db,
                now_epoch=1010.0,
            )
        )
        assert ok_res == sample_genres
        assert calls == 2
        stored_cfg = db.scalar(select(Config).where(Config.key == "tmdb_cache:movie_genres"))
        assert stored_cfg is not None and "Fantascienza" in stored_cfg.value

        # 3) Within 24h: RAM hit -> 0 network calls
        hit_ram = asyncio.run(
            get_cached_tmdb_static_catalog(
                cache_name="movie_genres",
                fetcher=_cold_fail,
                empty_fallback=[],
                db=db,
                now_epoch=1010.0 + 3600.0,
            )
        )
        assert hit_ram == sample_genres
        assert calls == 2

        # 4) Simulated container restart within 24h (RAM cleared) -> DB Config hit, 0 network calls!
        clear_tmdb_static_ram_cache()
        hit_db = asyncio.run(
            get_cached_tmdb_static_catalog(
                cache_name="movie_genres",
                fetcher=_cold_fail,
                empty_fallback=[],
                db=db,
                now_epoch=1010.0 + 7200.0,
            )
        )
        assert hit_db == sample_genres
        assert calls == 2

        # 5) After 25h (> 24h TTL) AND simulated container restart + TMDB ConnectTimeout -> serves stale saved copy!
        clear_tmdb_static_ram_cache()
        stale_res = asyncio.run(
            get_cached_tmdb_static_catalog(
                cache_name="movie_genres",
                fetcher=_cold_fail,
                empty_fallback=[],
                db=db,
                now_epoch=1010.0 + 25.0 * 3600.0,
            )
        )
        assert stale_res == sample_genres
        assert calls == 3
    finally:
        clear_tmdb_static_ram_cache()
        db.close()


def test_foreground_503_on_timeout_and_nonfatal_collection_in_movie_extras(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    db = _make_sqlite_session()
    try:
        monkeypatch.setattr(movie_service, "get_tmdb_headers", lambda: {"Authorization": "Bearer test"})

        class _TimeoutClient:
            def __init__(self, *args: Any, **kwargs: Any) -> None:
                pass

            async def __aenter__(self) -> "_TimeoutClient":
                return self

            async def __aexit__(self, *args: Any) -> None:
                return None

            async def get(self, url: str, **kwargs: Any) -> httpx.Response:
                raise httpx.ConnectTimeout("")

        monkeypatch.setattr(movie_service.httpx, "AsyncClient", _TimeoutClient)

        with pytest.raises(HTTPException) as exc_info:
            asyncio.run(movie_service.search_tmdb_movies(query="Matrix", page=1, db=db))
        assert exc_info.value.status_code == 503
        assert "TMDB" in str(exc_info.value.detail)

        # Movie extras: primary movie detail already fetched, /collection/{id} times out -> returns cast/directors/recs!
        async def _fake_raw(_tid: int) -> dict[str, Any]:
            return {
                "id": 603,
                "title": "Matrix",
                "belongs_to_collection": {"id": 2344, "name": "Matrix - Collezione"},
                "credits": {
                    "cast": [{"id": 6384, "name": "Keanu Reeves", "character": "Neo"}],
                    "crew": [{"id": 9340, "name": "Lana Wachowski", "job": "Director"}],
                },
                "recommendations": {
                    "results": [{"id": 604, "title": "Matrix Reloaded"}]
                },
            }

        monkeypatch.setattr(movie_service, "fetch_tmdb_movie_detail_raw", _fake_raw)
        extras = asyncio.run(movie_service.get_tmdb_movie_extras(db, current_user_id=1, tmdb_id=603))
        assert len(extras.cast) == 1 and extras.cast[0].name == "Keanu Reeves"
        assert extras.director == "Lana Wachowski"
        assert len(extras.recommendations) == 1
        assert extras.collection is None
    finally:
        clear_tmdb_static_ram_cache()
        db.close()
