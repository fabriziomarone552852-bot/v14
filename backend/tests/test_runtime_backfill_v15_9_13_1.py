"""
Test unitari e d'integrazione per `v15.9.13.1`:
- Cooldown 6h per utente sul check backfill runtime in `GET /trackers/series/full-stats`;
- Guardia anti-duplicato in memoria per singola `series_tmdb_id`;
- Esecuzione non bloccante su worker thread (`asyncio.to_thread`) delle scritture DB;
- Serializzazione JSON `TypeAdapter` su `/trackers/series/full-stats` e `/trackers/movies/full-stats`.
"""
from __future__ import annotations

import asyncio
import json
import threading
import time
from datetime import date
from typing import List
from unittest.mock import MagicMock

import pytest
from fastapi import BackgroundTasks

from backend.core.models import import_all_models
from backend.domains.trackers import movie_router, runtime_backfill_guard, service
from backend.domains.trackers.router import get_full_stats as series_get_full_stats

import_all_models()
from backend.domains.trackers.models import TMDBEpisode, TMDBSeries
from backend.domains.trackers.movie_schemas import MovieFullStats
from backend.domains.trackers.schemas import (
    CompletionRate,
    GeneralStats,
    PersonalRecords,
    RewatchComparison,
    TotalWatchTime,
    TVFullStats,
    ViewingHabits,
    WatchlistForecast,
)


@pytest.fixture(autouse=True)
def _reset_guard():
    runtime_backfill_guard.reset_runtime_backfill_guard_state()
    yield
    runtime_backfill_guard.reset_runtime_backfill_guard_state()


def _sample_tv_full_stats() -> TVFullStats:
    return TVFullStats(
        general_stats=GeneralStats(
            episodes_last_month=10,
            episodes_last_year=54,
            series_completed_last_month=1,
            series_completed_last_year=4,
            series_watching_last_month=2,
            series_watching_last_year=3,
            series_to_watch_last_month=1,
            series_to_watch_last_year=5,
            series_dropped_last_month=0,
            series_dropped_last_year=0,
        ),
        total_watch_time=TotalWatchTime(days=1, hours=12, minutes=30),
        completion_rate=CompletionRate(completed=4, dropped=0, percentage=100.0),
        watchlist_forecast=WatchlistForecast(
            estimated_date="2027-03-01",
            remaining_minutes=600,
            daily_pace=15.0,
        ),
        viewing_habits=ViewingHabits(
            by_time={"Sera": 20},
            by_day={"Lun": 45},
            by_day_episodes={"Lun": 1},
        ),
        personal_records=PersonalRecords(
            max_episodes_in_day=8,
            max_episodes_day="2026-12-10",
            fastest_binge_series=None,
            fastest_binge_days=None,
        ),
        time_trend={"2026": []},
        genres_distribution=[],
        genres_completed_distribution=[],
        platform_distribution=[],
        series_ratings_distribution=[],
        episode_ratings_distribution=[],
        ratings_by_genre=[],
        top_10_series=[],
        satisfaction_index=[],
        most_rewatched=[],
        most_rewatched_episodes=[],
        guilty_pleasures=[],
        rewatch_comparison=RewatchComparison(first_watch_hours=10.0, rewatch_hours=2.0),
        graveyard=[],
        is_period_filtered=False,
    )


def test_user_backfill_cooldown_6_hours():
    fake_clock = [1000.0]
    clock = lambda: fake_clock[0]

    assert runtime_backfill_guard.try_claim_user_backfill_check(2, clock_fn=clock) is True
    # Entro 6 ore: bloccato per user 2, ma consentito per user 4
    fake_clock[0] += 3600.0
    assert runtime_backfill_guard.try_claim_user_backfill_check(2, clock_fn=clock) is False
    assert runtime_backfill_guard.try_claim_user_backfill_check(4, clock_fn=clock) is True

    # Dopo 6 ore esatte: consentito di nuovo per user 2
    fake_clock[0] = 1000.0 + runtime_backfill_guard.RUNTIME_BACKFILL_USER_COOLDOWN_SECONDS + 1.0
    assert runtime_backfill_guard.try_claim_user_backfill_check(2, clock_fn=clock) is True


def test_parallel_backfill_deduplicates_same_series_and_uses_worker_thread(monkeypatch):
    main_thread_id = threading.get_ident()
    fetch_calls: List[int] = []
    persist_threads: List[int] = []

    async def fake_fetch_details(tmdb_id: int) -> dict:
        fetch_calls.append(tmdb_id)
        await asyncio.sleep(0.06)
        return {
            "id": tmdb_id,
            "name": f"Serie {tmdb_id}",
            "seasons": [{"season_number": 1}],
            "genres": [],
            "networks": [],
            "created_by": [],
        }

    async def fake_fetch_seasons(tmdb_id: int, seasons: list, fallback_episode_runtime=None):
        await asyncio.sleep(0.02)
        return [
            TMDBEpisode(
                series_tmdb_id=tmdb_id,
                season_number=1,
                episode_number=1,
                title="Ep 1",
                runtime=42,
            )
        ]

    def fake_persist(series_obj: TMDBSeries, episodes: List[TMDBEpisode]) -> None:
        persist_threads.append(threading.get_ident())
        # Simula I/O DB sincrono da 60 ms: NON deve bloccare l'event loop principale!
        time.sleep(0.06)

    monkeypatch.setattr(service, "fetch_tmdb_series_details", fake_fetch_details)
    monkeypatch.setattr(service, "fetch_tmdb_seasons_episodes_payload", fake_fetch_seasons)

    async def _scenario():
        loop_ticks = 0

        async def _ticker():
            nonlocal loop_ticks
            for _ in range(8):
                await asyncio.sleep(0.015)
                loop_ticks += 1

        res1, res2, _ = await asyncio.gather(
            runtime_backfill_guard.backfill_series_episode_runtimes_nonblocking(
                [107113, 250670], persist_fn=fake_persist
            ),
            runtime_backfill_guard.backfill_series_episode_runtimes_nonblocking(
                [107113], persist_fn=fake_persist
            ),
            _ticker(),
        )
        return res1, res2, loop_ticks

    res1, res2, ticks = asyncio.run(_scenario())

    # La serie 107113 non deve MAI essere scaricata o salvata due volte in parallelo
    assert fetch_calls.count(107113) == 1
    assert fetch_calls.count(250670) == 1
    assert sorted(res1 + res2) == [107113, 250670]

    # Tutte le scritture sincrone sono avvenute su worker thread diversi dal main thread
    assert len(persist_threads) == 2
    assert all(tid != main_thread_id for tid in persist_threads)

    # L'event loop principale ha continuato a macinare tick durante il time.sleep(0.06) sincrono
    assert ticks == 8
    assert runtime_backfill_guard.get_in_flight_backfill_series_ids() == set()


def test_series_and_movie_full_stats_router_typeadapter_and_cooldown(monkeypatch):
    monkeypatch.setattr(service, "get_full_stats", lambda *a, **kw: _sample_tv_full_stats())

    user = MagicMock()
    user.id = 42
    db = MagicMock()

    # 1) Richiesta filtrata per periodo: NON consuma né pianifica backfill
    bg_period = BackgroundTasks()
    resp_period = series_get_full_stats(
        background_tasks=bg_period,
        start_date=date(2026, 12, 1),
        end_date=date(2026, 12, 31),
        db=db,
        current_user=user,
    )
    assert resp_period.media_type == "application/json"
    assert len(bg_period.tasks) == 0
    parsed = json.loads(resp_period.body.decode("utf-8"))
    assert parsed["general_stats"]["episodes_last_year"] == 54

    # 2) Prima richiesta generale: pianifica 1 background task
    bg_first = BackgroundTasks()
    resp_first = series_get_full_stats(
        background_tasks=bg_first,
        start_date=None,
        end_date=None,
        db=db,
        current_user=user,
    )
    assert resp_first.media_type == "application/json"
    assert len(bg_first.tasks) == 1

    # 3) Seconda richiesta generale entro 6h: 0 background task e 0 query backfill
    bg_second = BackgroundTasks()
    series_get_full_stats(
        background_tasks=bg_second,
        start_date=None,
        end_date=None,
        db=db,
        current_user=user,
    )
    assert len(bg_second.tasks) == 0

    # 4) Verifica simmetrica TypeAdapter su /trackers/movies/full-stats
    sample_movie_stats = MovieFullStats(
        total_watch_time={"days": 2, "hours": 2, "minutes": 0, "total_minutes": 3000},
        completion_rate={"watched": 25.0, "to_watch": 10.0, "percentage": 71.4},
        watchlist_forecast={"estimated_date": "2027-02-01"},
        personal_records={"max_movies_in_day": "3", "max_movies_day": "2026-08-07"},
        general_stats={
            "movies_last_month": 3.0,
            "movies_last_year": 25.0,
            "hours_last_month": 6.0,
            "hours_last_year": 50.0,
            "minutes_last_month": 360.0,
            "minutes_last_year": 3000.0,
        },
        ratings_distribution=[],
        ratings_by_genre=[],
        top_10_movies=[],
        most_rewatched=[],
        rewatch_comparison=None,
        guilty_pleasures=[],
        platform_distribution=[],
        viewing_habits={"by_day": {"Sab": 10.0}, "by_hour": {"Sera": 15.0}},
    )
    monkeypatch.setattr(
        movie_router.service, "get_movie_full_stats", lambda *a, **kw: sample_movie_stats
    )
    m_resp = movie_router.get_full_stats(db=db, current_user=user)
    assert m_resp.media_type == "application/json"
    assert json.loads(m_resp.body.decode("utf-8"))["general_stats"]["movies_last_year"] == 25
