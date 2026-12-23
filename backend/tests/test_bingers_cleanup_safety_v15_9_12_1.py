"""
Safety tests for Hotfix `v15.9.12.1` cleanup & runtime backfill:
1. `HYDRATE_IN_PLACE` pre-fetches all TMDB data BEFORE opening any write transaction;
   on TMDB timeout or partial season response, raises `TMDBCleanupPrefetchError` with 0 DB writes.
2. `find_series_ids_needing_runtime_backfill` never re-syncs series whose remaining `runtime IS NULL`
   rows are `KEEP_UNMATCHED_S00` specials or `UNSAFE_SKIP` extra-season placeholders (`6618` / `114695`).
3. `export_cleanup_plan_snapshot` + `verify_plans_against_snapshot` enforces 1:1 action parity while
   allowing new user watch logs added after the `test-smart` snapshot.
"""
from __future__ import annotations

import asyncio
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from unittest.mock import AsyncMock, MagicMock

import httpx
import pytest
from sqlalchemy import create_engine, select
from sqlalchemy.orm import Session, sessionmaker

from backend.core.database import Base
from backend.core.models import import_all_models

import_all_models()

from backend.domains.trackers import service
from backend.domains.trackers.bingers_episode_matcher import TMDBCleanupPrefetchError
from backend.domains.trackers.bingers_phantom_cleanup import (
    EpisodeActionPlan,
    SeriesCleanupPlan,
    UserSeriesImpact,
    apply_bingers_phantom_cleanup,
)
from backend.domains.trackers.bingers_phantom_plan_diff import (
    export_cleanup_plan_snapshot,
    verify_plans_against_snapshot,
)
from backend.domains.trackers.bingers_phantom_tmdb_loader import fetch_live_series_bundle
from backend.domains.trackers.models import (
    TMDBEpisode,
    TMDBSeries,
    UserSeriesTracking,
)
from backend.domains.users.models import User


def _make_sqlite_session() -> Session:
    eng = create_engine("sqlite:///:memory:")
    Base.metadata.create_all(eng)
    return sessionmaker(bind=eng)()


def test_hydrate_prefetch_aborts_on_timeout_or_partial_tmdb_season_with_zero_writes() -> None:
    sem = asyncio.Semaphore(2)
    headers = {"Authorization": "Bearer test"}

    # 1) Timeout on /tv/{id} raises TMDBCleanupPrefetchError when strict_complete=True
    timeout_client = MagicMock(spec=httpx.AsyncClient)
    timeout_client.get = AsyncMock(side_effect=httpx.ConnectTimeout("TMDB unreachable"))
    with pytest.raises(TMDBCleanupPrefetchError, match="Timeout/errore TMDB"):
        asyncio.run(
            fetch_live_series_bundle(timeout_client, sem, 37508, {1}, headers, strict_complete=True)
        )

    # 2) Partial response: /tv/37508 declares Season 1 has 49 episodes, but /season/1 returns only 2
    def _partial_get(url: str, **_kwargs: object) -> httpx.Response:
        if url.endswith("/tv/37508"):
            return httpx.Response(200, json={"id": 37508, "seasons": [{"season_number": 1, "episode_count": 49}]})
        if url.endswith("/tv/37508/season/1"):
            return httpx.Response(
                200,
                json={"episodes": [{"episode_number": 1, "name": "Ep 1"}, {"episode_number": 2, "name": "Ep 2"}]},
            )
        return httpx.Response(200, json={"results": []})

    partial_client = MagicMock(spec=httpx.AsyncClient)
    partial_client.get = AsyncMock(side_effect=_partial_get)
    with pytest.raises(TMDBCleanupPrefetchError, match="Risposta TMDB parziale"):
        asyncio.run(
            fetch_live_series_bundle(partial_client, sem, 37508, {1}, headers, strict_complete=True)
        )

    # 3) apply_bingers_phantom_cleanup refuses to open/commit write transaction if HYDRATE_IN_PLACE lacks metadata
    db = _make_sqlite_session()
    try:
        db.add(TMDBSeries(tmdb_id=37508, title="Pretty Cure", tmdb_status="Ended"))
        ep = TMDBEpisode(series_tmdb_id=37508, season_number=1, episode_number=1, title="Episodio 1")
        db.add(ep)
        db.commit()

        bad_plan = SeriesCleanupPlan(
            series_tmdb_id=37508,
            series_title="Pretty Cure",
            tmdb_status="Ended",
            series_classification="HYDRATE_IN_PLACE",
            unsafe_reason=None,
            episode_actions=[
                EpisodeActionPlan(
                    phantom_ep_id=ep.id,
                    src_coord=(1, 1),
                    action="HYDRATE_IN_PLACE",
                    hydrate_meta=None,
                )
            ],
            user_impacts=[],
        )
        with pytest.raises(TMDBCleanupPrefetchError, match="Dati TMDB mancanti"):
            apply_bingers_phantom_cleanup(db, [bad_plan], run_coherence_check=False)

        unchanged = db.execute(select(TMDBEpisode).where(TMDBEpisode.id == ep.id)).scalar_one()
        assert unchanged.title == "Episodio 1"
    finally:
        db.close()


def test_runtime_backfill_skips_remaining_s00_kept_and_unsafe_skip_6618_114695_series() -> None:
    db = _make_sqlite_session()
    try:
        u = User(username="dana_rt", email="danart@test.local", password_hash="x")
        db.add(u)
        stale = datetime.now(timezone.utc) - timedelta(days=5)
        db.add_all(
            [
                # 6618 style: UNSAFE_SKIP extra season S02 placeholders (runtime=None) + real S01 (runtime=22)
                TMDBSeries(tmdb_id=6618, title="A tutto reality", tmdb_status="Ended", last_sync_at=stale),
                # 114695 style: UNSAFE_SKIP S02E21 & S03E01..02 placeholders (runtime=None) + real S01/S02 (runtime=8)
                TMDBSeries(tmdb_id=114695, title="Marvel Legends", tmdb_status="Canceled", last_sync_at=stale),
                # KEEP_UNMATCHED_S00 style: S00 placeholders (runtime=None) + real S01 (runtime=45)
                TMDBSeries(tmdb_id=83867, title="Andor", tmdb_status="Returning Series", last_sync_at=stale),
            ]
        )
        db.flush()
        for sid in (6618, 114695, 83867):
            db.add(UserSeriesTracking(user_id=u.id, series_tmdb_id=sid, status="watched"))

        # Real episodes already have runtime populated
        db.add_all(
            [
                TMDBEpisode(series_tmdb_id=6618, season_number=1, episode_number=1, title="Isola 1", air_date=date(2007, 7, 8), runtime=22),
                TMDBEpisode(series_tmdb_id=114695, season_number=1, episode_number=1, title="Wanda", air_date=date(2021, 1, 8), runtime=8),
                TMDBEpisode(series_tmdb_id=83867, season_number=1, episode_number=1, title="Kassa", air_date=date(2022, 9, 21), runtime=45),
                # Remaining UNSAFE_SKIP S>0 placeholders (runtime=None, no TMDB metadata)
                TMDBEpisode(series_tmdb_id=6618, season_number=2, episode_number=1, title="Episodio 1", runtime=None),
                TMDBEpisode(series_tmdb_id=114695, season_number=2, episode_number=21, title="Episodio 21", runtime=None),
                TMDBEpisode(series_tmdb_id=114695, season_number=3, episode_number=1, title="Episodio 1", runtime=None),
                # Remaining KEEP_UNMATCHED_S00 placeholder (season 0, runtime=None)
                TMDBEpisode(series_tmdb_id=83867, season_number=0, episode_number=19, title="Episodio 19", runtime=None),
            ]
        )
        db.commit()

        assert service.find_series_ids_needing_runtime_backfill(db, u.id) == []
    finally:
        db.close()


def test_plan_snapshot_diff_allows_new_watches_but_blocks_action_mismatch(tmp_path: Path) -> None:
    snap_file = tmp_path / "approved_plan.json"
    base_plan = SeriesCleanupPlan(
        series_tmdb_id=2316,
        series_title="The Office (US)",
        tmdb_status="Ended",
        series_classification="DUPLICATE_OVERFLOW_DROP",
        unsafe_reason=None,
        episode_actions=[
            EpisodeActionPlan(phantom_ep_id=11802, src_coord=(4, 15), action="DUPLICATE_OVERFLOW_DROP")
        ],
        user_impacts=[
            UserSeriesImpact(2, "fap_distro", "watched", "watched", 186, 195, 186, 186, 186, 186)
        ],
    )
    export_cleanup_plan_snapshot([base_plan], snap_file)

    # 1) Exact match + new watch added on real episode (186 -> 187) => allowed!
    prod_with_new_watch = SeriesCleanupPlan(
        series_tmdb_id=2316,
        series_title="The Office (US)",
        tmdb_status="Ended",
        series_classification="DUPLICATE_OVERFLOW_DROP",
        unsafe_reason=None,
        episode_actions=[
            EpisodeActionPlan(phantom_ep_id=11802, src_coord=(4, 15), action="DUPLICATE_OVERFLOW_DROP")
        ],
        user_impacts=[
            UserSeriesImpact(2, "fap_distro", "watched", "watched", 186, 195, 186, 186, 187, 187)
        ],
    )
    ok, fatal, notes = verify_plans_against_snapshot([prod_with_new_watch], snap_file)
    assert ok is True and fatal == [] and len(notes) == 1

    # 2) Changed action => blocked!
    prod_changed = SeriesCleanupPlan(
        series_tmdb_id=2316,
        series_title="The Office (US)",
        tmdb_status="Ended",
        series_classification="UNSAFE_SKIP",
        unsafe_reason="mismatch",
        episode_actions=[
            EpisodeActionPlan(phantom_ep_id=11802, src_coord=(4, 15), action="UNSAFE_SKIP")
        ],
        user_impacts=[
            UserSeriesImpact(2, "fap_distro", "watched", "watched", 186, 195, 186, 195, 186, 186)
        ],
    )
    ok2, fatal2, _notes2 = verify_plans_against_snapshot([prod_changed], snap_file)
    assert ok2 is False and len(fatal2) >= 1


def test_pg17_triggers_handle_multirow_and_intra_series_episode_move_without_cardinality_error() -> None:
    import os
    from dotenv import dotenv_values
    from sqlalchemy import delete, insert, update
    from backend.domains.trackers.models import UserEpisodeLog
    from backend.domains.trackers.progress_triggers_ddl import install_progress_dirty_triggers
    from backend.scripts.stress_env_guard import assert_test_smart_only

    env_path = Path(__file__).resolve().parents[1] / ".env.test"
    cfg = dotenv_values(env_path) if env_path.exists() else {}
    url = os.environ.get("TEST_SMART_DATABASE_URL") or cfg.get("DATABASE_URL")
    if not url or not str(url).startswith("postgresql"):
        pytest.skip("PostgreSQL 17 test-smart non configurato")

    eng = create_engine(str(url), pool_pre_ping=True)
    conn = eng.connect()
    trans = conn.begin()
    db = Session(bind=conn)
    try:
        assert_test_smart_only(db)
        install_progress_dirty_triggers(conn)

        u = db.execute(select(User)).scalars().first()
        eps = db.execute(select(TMDBEpisode).where(TMDBEpisode.series_tmdb_id == 2316).limit(3)).scalars().all()
        assert u is not None and len(eps) >= 2

        # 1) Multi-row INSERT for the same (user_id, series_tmdb_id) in one statement
        ins_res = conn.execute(
            insert(UserEpisodeLog)
            .values(
                [
                    {"user_id": u.id, "episode_id": eps[0].id, "review_visibility": "private"},
                    {"user_id": u.id, "episode_id": eps[1].id, "review_visibility": "private"},
                ]
            )
            .returning(UserEpisodeLog.id)
        ).fetchall()
        inserted_ids = [int(r[0]) for r in ins_res]

        # 2) Intra-series UPDATE moving episode_id from eps[0] -> eps[1] (same series_tmdb_id!)
        conn.execute(
            update(UserEpisodeLog)
            .where(UserEpisodeLog.id == inserted_ids[0])
            .values(episode_id=eps[1].id)
        )

        # 3) Multi-row DELETE for the same (user_id, series_tmdb_id) in one statement
        conn.execute(delete(UserEpisodeLog).where(UserEpisodeLog.id.in_(inserted_ids)))
    finally:
        trans.rollback()
        db.close()
        conn.close()
        eng.dispose()

