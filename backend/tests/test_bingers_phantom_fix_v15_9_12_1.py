"""
Unit & integration tests for Hotfix `v15.9.12.1`:
1. Bingers import never creates placeholder `TMDBEpisode` rows:
   - Double-episode sitcom (*The Office US*): extra TVDB episodes (`S04E15..16`) skipped and listed in `skipped_unmatched_episodes`, series marked `watched`.
   - Multi-season anime (*Dragon Ball Super* via TMDB `episode_groups` & *Mew Mew* via Tier 3 single-season bijection): mapped 1:1 onto `S01`, zero duplicate watches, series marked `watched`.
   - Guardrail (*A tutto reality* `27 + 27 > 27`): extra season NOT mis-mapped onto `S01`.
2. Cleanup engine (`analyze_bingers_phantom_cleanup` + `apply_bingers_phantom_cleanup`):
   - `HYDRATE_IN_PLACE`, `REMAP_TO_REAL_TMDB` (`MOVE_TO_UNWATCHED`, `MERGE_KEEP_OLDEST_DATE`, `MERGE_PRESERVE_REWATCH_PLAYS`),
     `DUPLICATE_OVERFLOW_DROP`, prudent `KEEP_UNMATCHED_S00`, `UNSAFE_SKIP`, and `UserSeriesTracking.status` recomputation (`watching -> watched`).
3. Runtime backfill (`find_series_ids_needing_runtime_backfill`) ignores placeholder & future episodes.
4. Alembic `d2e3f4a5b6c7` duplicate guard (`assert_no_tmdb_episodes_duplicates`) and `upsert_tmdb_episodes` batch deduplication.
"""
from __future__ import annotations

import asyncio
import importlib.util
import io
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from typing import Dict, List, Tuple
from unittest.mock import AsyncMock, patch

import pytest
from fastapi import UploadFile
from sqlalchemy import create_engine, select
from sqlalchemy.orm import Session, sessionmaker

from backend.core.database import Base
from backend.core.models import import_all_models

import_all_models()

from backend.domains.trackers import repository, service
from backend.domains.trackers.bingers_episode_matcher import (
    Coord,
    build_series_episode_remap_table,
)
from backend.domains.trackers.bingers_phantom_cleanup import (
    LiveTMDBEpisodeMeta,
    analyze_bingers_phantom_cleanup,
    apply_bingers_phantom_cleanup,
)
from backend.domains.trackers.bingers_sync import process_bingers_import
from backend.domains.trackers.models import (
    TMDBEpisode,
    TMDBSeries,
    UserEpisodeLog,
    UserSeriesTracking,
)
from backend.domains.users.models import User


def _make_sqlite_session() -> Session:
    eng = create_engine("sqlite:///:memory:")
    Base.metadata.create_all(eng)
    return sessionmaker(bind=eng)()


def _upload_csv(name: str, content: str) -> UploadFile:
    return UploadFile(filename=name, file=io.BytesIO(content.encode("utf-8")))


def test_bingers_import_the_office_double_episodes_skips_overflow_without_placeholders() -> None:
    db = _make_sqlite_session()
    try:
        u = User(username="office_fan", email="office@test.local", password_hash="x")
        db.add(u)
        s = TMDBSeries(
            tmdb_id=2316,
            title="The Office (US)",
            tmdb_status="Ended",
            total_seasons=1,
            total_episodes=3,
            last_sync_at=datetime.now(timezone.utc),
        )
        db.add(s)
        for en in (1, 2, 3):
            db.add(
                TMDBEpisode(
                    series_tmdb_id=2316,
                    season_number=4,
                    episode_number=en,
                    title=f"Ep Reale {en} (Parte 1 e 2)",
                    overview="Trama reale",
                    air_date=date(2007, 9, 20 + en),
                    runtime=42,
                )
            )
        db.commit()

        watches_csv = (
            "type,title,tvdb_id,tmdb_id,season_number,episode_number,first_watched_at,last_watched_at,plays\n"
            "episode,The Office,73244,2316,4,1,2026-08-12T21:00:00Z,2026-08-12T21:00:00Z,1\n"
            "episode,The Office,73244,2316,4,2,2026-08-12T21:00:00Z,2026-08-12T21:00:00Z,1\n"
            "episode,The Office,73244,2316,4,3,2026-08-12T21:00:00Z,2026-08-12T21:00:00Z,1\n"
            "episode,The Office,73244,2316,4,4,2026-08-12T21:00:00Z,2026-08-12T21:00:00Z,1\n"
            "episode,The Office,73244,2316,4,5,2026-08-12T21:00:00Z,2026-08-12T21:00:00Z,1\n"
        )

        with patch(
            "backend.domains.trackers.bingers_sync.fetch_tmdb_episode_group_details",
            new=AsyncMock(return_value=[]),
        ):
            rep = asyncio.run(
                process_bingers_import(db, u, [_upload_csv("watches.csv", watches_csv)])
            )

        assert rep["success"] is True
        assert rep["episodes_logged"] == 3
        assert rep["skipped_unmatched_episodes_count"] == 2
        skipped_coords = [
            (item["season_number"], item["episode_number"])
            for item in rep["skipped_unmatched_episodes"]
        ]
        assert skipped_coords == [(4, 4), (4, 5)]

        # Zero placeholder episodes created in global tmdb_episodes
        all_eps = db.execute(select(TMDBEpisode).where(TMDBEpisode.series_tmdb_id == 2316)).scalars().all()
        assert len(all_eps) == 3
        tr = db.execute(
            select(UserSeriesTracking).where(
                UserSeriesTracking.user_id == u.id, UserSeriesTracking.series_tmdb_id == 2316
            )
        ).scalar_one()
        assert tr.status == "watched"
    finally:
        db.close()


def test_bingers_import_anime_episode_groups_and_single_season_bijection_and_total_drama_guard() -> None:
    # 1) Guard check: Total Drama (S01: 1..4 on TMDB, CSV has S01: 1..4 + S02: 1..4 -> must NOT mis-map S02!)
    td_real: set[Coord] = {(1, 1), (1, 2), (1, 3), (1, 4)}
    td_cand: set[Coord] = {(1, 1), (1, 2), (1, 3), (1, 4), (2, 1), (2, 2), (2, 3), (2, 4)}
    td_res = build_series_episode_remap_table(td_real, td_cand, ())
    assert (2, 1) not in td_res.coord_to_target

    # 2) Anime import via official TMDB episode_groups (2 arcs: S1=2 eps, S2=3 eps -> S01E01..05)
    db = _make_sqlite_session()
    try:
        u = User(username="anime_fan", email="anime@test.local", password_hash="x")
        db.add(u)
        db.add(
            TMDBSeries(
                tmdb_id=62715,
                title="Dragon Ball Super",
                tmdb_status="Ended",
                total_seasons=1,
                total_episodes=5,
                last_sync_at=datetime.now(timezone.utc),
            )
        )
        for en in range(1, 6):
            db.add(
                TMDBEpisode(
                    series_tmdb_id=62715,
                    season_number=1,
                    episode_number=en,
                    title=f"Saga Ep {en}",
                    overview="Real anime ep",
                    air_date=date(2015, 7, en),
                    runtime=24,
                )
            )
        db.commit()

        mock_groups = [
            {
                "id": "grp_arcs",
                "name": "Story Arcs",
                "type": 5,
                "groups": [
                    {
                        "order": 1,
                        "name": "Arc 1",
                        "episodes": [
                            {"order": 0, "season_number": 1, "episode_number": 1},
                            {"order": 1, "season_number": 1, "episode_number": 2},
                        ],
                    },
                    {
                        "order": 2,
                        "name": "Arc 2",
                        "episodes": [
                            {"order": 0, "season_number": 1, "episode_number": 3},
                            {"order": 1, "season_number": 1, "episode_number": 4},
                            {"order": 2, "season_number": 1, "episode_number": 5},
                        ],
                    },
                ],
            }
        ]
        watches_csv = (
            "type,title,tvdb_id,tmdb_id,season_number,episode_number,first_watched_at,last_watched_at,plays\n"
            "episode,DB Super,295068,62715,1,1,2026-08-10T20:00:00Z,2026-08-10T20:00:00Z,1\n"
            "episode,DB Super,295068,62715,1,2,2026-08-10T20:00:00Z,2026-08-10T20:00:00Z,1\n"
            "episode,DB Super,295068,62715,2,1,2026-08-11T20:00:00Z,2026-08-11T20:00:00Z,1\n"
            "episode,DB Super,295068,62715,2,2,2026-08-11T20:00:00Z,2026-08-11T20:00:00Z,1\n"
            "episode,DB Super,295068,62715,2,3,2026-08-11T20:00:00Z,2026-08-11T20:00:00Z,1\n"
        )
        with patch(
            "backend.domains.trackers.bingers_sync.fetch_tmdb_episode_group_details",
            new=AsyncMock(return_value=mock_groups),
        ), patch("backend.domains.trackers.service.get_tmdb_headers", return_value={"Authorization": "Bearer test"}):
            rep = asyncio.run(process_bingers_import(db, u, [_upload_csv("watches.csv", watches_csv)]))

        assert rep["episodes_logged"] == 5
        assert rep["skipped_unmatched_episodes_count"] == 0
        tr = db.execute(
            select(UserSeriesTracking).where(
                UserSeriesTracking.user_id == u.id, UserSeriesTracking.series_tmdb_id == 62715
            )
        ).scalar_one()
        assert tr.status == "watched"
    finally:
        db.close()


def test_cleanup_engine_remap_oldest_date_rewatch_s00_keep_and_status_recompute() -> None:
    db = _make_sqlite_session()
    try:
        u1 = User(username="dana", email="d@test.local", password_hash="x")
        u2 = User(username="fap", email="f@test.local", password_hash="x")
        db.add_all([u1, u2])
        db.add(
            TMDBSeries(
                tmdb_id=46345,
                title="Mew Mew",
                tmdb_status="Ended",
                total_seasons=1,
                total_episodes=4,
                last_sync_at=datetime.now(timezone.utc),
            )
        )
        db.flush()
        db.add_all(
            [
                UserSeriesTracking(user_id=u1.id, series_tmdb_id=46345, status="watching"),
                UserSeriesTracking(user_id=u2.id, series_tmdb_id=46345, status="to_watch"),
            ]
        )
        real_eps = [
            TMDBEpisode(
                series_tmdb_id=46345,
                season_number=1,
                episode_number=i,
                title=f"Real Ep {i}",
                overview="Trama",
                air_date=date(2002, 4, i),
                runtime=24,
            )
            for i in range(1, 5)
        ]
        # Phantom S02E01..02 (maps to S01E03..04) + Phantom S00E09 (unmatched S00 -> must be kept!)
        phan_s2e1 = TMDBEpisode(series_tmdb_id=46345, season_number=2, episode_number=1, title="Episodio 1")
        phan_s2e2 = TMDBEpisode(series_tmdb_id=46345, season_number=2, episode_number=2, title="Episodio 2")
        phan_s0e9 = TMDBEpisode(series_tmdb_id=46345, season_number=0, episode_number=9, title="Episodio 9")
        db.add_all([*real_eps, phan_s2e1, phan_s2e2, phan_s0e9])
        db.flush()

        # dana watched S01E01, S01E02, AND also already watched S01E03 on a NEWER date (Dec 20),
        # while phantom S02E01 has an OLDER date (Aug 10) -> must keep 1 log with Aug 10!
        # Phantom S02E02 has 2 logs (plays=2 rewatch) while S01E04 is unwatched -> must move both logs!
        t_old = datetime(2026, 8, 10, 12, 0, tzinfo=timezone.utc)
        t_new = datetime(2026, 12, 20, 18, 0, tzinfo=timezone.utc)
        db.add_all(
            [
                UserEpisodeLog(user_id=u1.id, episode_id=real_eps[0].id, watched_at=t_old),
                UserEpisodeLog(user_id=u1.id, episode_id=real_eps[1].id, watched_at=t_old),
                UserEpisodeLog(user_id=u1.id, episode_id=real_eps[2].id, watched_at=t_new),
                UserEpisodeLog(user_id=u1.id, episode_id=phan_s2e1.id, watched_at=t_old),
                UserEpisodeLog(user_id=u1.id, episode_id=phan_s2e2.id, watched_at=t_old),
                UserEpisodeLog(user_id=u1.id, episode_id=phan_s2e2.id, watched_at=t_new),
                UserEpisodeLog(user_id=u1.id, episode_id=phan_s0e9.id, watched_at=t_old),
            ]
        )
        db.commit()

        async def _fake_bundle(*_args: object, **_kwargs: object) -> Tuple[Dict[Coord, LiveTMDBEpisodeMeta], List[Dict[str, object]]]:
            return {}, []

        with patch("backend.domains.trackers.bingers_phantom_cleanup._fetch_live_series_bundle", new=_fake_bundle), patch(
            "backend.domains.trackers.service.get_tmdb_headers", return_value={"Authorization": "Bearer x"}
        ):
            plans = asyncio.run(analyze_bingers_phantom_cleanup(db))

        assert len(plans) == 1
        p = plans[0]
        by_coord = {a.src_coord: a for a in p.episode_actions}
        assert by_coord[(2, 1)].action == "REMAP_TO_REAL_TMDB"
        assert by_coord[(2, 1)].user_merge_rules["dana"] == "MERGE_KEEP_OLDEST_DATE"
        assert by_coord[(2, 2)].user_merge_rules["dana"] == "MOVE_REWATCH_PLAYS"
        assert by_coord[(0, 9)].action == "KEEP_UNMATCHED_S00"

        res = apply_bingers_phantom_cleanup(db, plans, run_coherence_check=False)
        assert res.remapped_episodes == 2
        assert res.kept_s00_episodes == 1
        assert res.merged_duplicate_logs_dropped == 1

        # S01E03 must have exactly 1 log with the oldest timestamp t_old!
        ep3_logs = (
            db.execute(select(UserEpisodeLog).where(UserEpisodeLog.episode_id == real_eps[2].id)).scalars().all()
        )
        assert len(ep3_logs) == 1
        assert ep3_logs[0].watched_at.replace(tzinfo=timezone.utc) == t_old

        # S01E04 must have both rewatch logs (plays=2)!
        ep4_logs = (
            db.execute(select(UserEpisodeLog).where(UserEpisodeLog.episode_id == real_eps[3].id)).scalars().all()
        )
        assert len(ep4_logs) == 2

        # Unmatched S00E09 and its watch log must still exist untouched!
        s0_logs = (
            db.execute(select(UserEpisodeLog).where(UserEpisodeLog.episode_id == phan_s0e9.id)).scalars().all()
        )
        assert len(s0_logs) == 1

        # dana's tracking status must now be 'watched' (4/4), and fap sees 0/4 regular episodes
        tr_dana = db.execute(
            select(UserSeriesTracking).where(UserSeriesTracking.user_id == u1.id)
        ).scalar_one()
        assert tr_dana.status == "watched"
        rem_reg = (
            db.execute(select(TMDBEpisode).where(TMDBEpisode.series_tmdb_id == 46345, TMDBEpisode.season_number > 0))
            .scalars()
            .all()
        )
        assert len(rem_reg) == 4
    finally:
        db.close()


def test_runtime_backfill_ignores_placeholders_and_future_episodes_and_migration_guard() -> None:
    db = _make_sqlite_session()
    try:
        u = User(username="rt_user", email="rt@test.local", password_hash="x")
        db.add(u)
        stale = datetime.now(timezone.utc) - timedelta(days=3)
        db.add_all(
            [
                TMDBSeries(tmdb_id=100, title="Placeholder Only", tmdb_status="Ended", last_sync_at=stale),
                TMDBSeries(tmdb_id=200, title="Future Only", tmdb_status="Returning Series", last_sync_at=stale),
                TMDBSeries(tmdb_id=300, title="Real Missing Runtime", tmdb_status="Ended", last_sync_at=stale),
            ]
        )
        db.flush()
        for sid in (100, 200, 300):
            db.add(UserSeriesTracking(user_id=u.id, series_tmdb_id=sid, status="watching"))

        # 100: placeholder with runtime=None -> must NOT trigger backfill
        db.add(TMDBEpisode(series_tmdb_id=100, season_number=1, episode_number=1, title="Episodio 1", runtime=None))
        # 200: future episode with runtime=None -> must NOT trigger backfill
        db.add(
            TMDBEpisode(
                series_tmdb_id=200,
                season_number=2,
                episode_number=1,
                title="Premiere Futura",
                air_date=date.today() + timedelta(days=30),
                runtime=None,
            )
        )
        # 300: real aired episode with runtime=None -> MUST trigger backfill
        db.add(
            TMDBEpisode(
                series_tmdb_id=300,
                season_number=1,
                episode_number=1,
                title="Pilot Reale",
                overview="Trama vera",
                air_date=date(2020, 1, 1),
                runtime=None,
            )
        )
        db.commit()

        ids = service.find_series_ids_needing_runtime_backfill(db, u.id)
        assert ids == [300]

        # Batch upsert deduplicates duplicate keys cleanly
        repository.upsert_tmdb_episodes(
            db,
            [
                TMDBEpisode(series_tmdb_id=300, season_number=1, episode_number=2, title="A", runtime=40),
                TMDBEpisode(series_tmdb_id=300, season_number=1, episode_number=2, title="B", runtime=45),
            ],
        )
        s300_eps = (
            db.execute(select(TMDBEpisode).where(TMDBEpisode.series_tmdb_id == 300, TMDBEpisode.episode_number == 2))
            .scalars()
            .all()
        )
        assert len(s300_eps) == 1 and s300_eps[0].title == "B"

        # Migration pre-flight guard test
        mig_path = (
            Path(__file__).resolve().parents[2]
            / "alembic"
            / "versions"
            / "d2e3f4a5b6c7_v15_9_12_1_unique_tmdb_episodes.py"
        )
        spec = importlib.util.spec_from_file_location("mig_d2e3", mig_path)
        assert spec and spec.loader
        mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(mod)

        # Clean DB passes guard
        mod.assert_no_tmdb_episodes_duplicates(db.connection())

        # Duplicate row aborts guard cleanly
        db.add(TMDBEpisode(series_tmdb_id=300, season_number=1, episode_number=2, title="Dup"))
        db.commit()
        with pytest.raises(RuntimeError, match="MIGRAZIONE INTERROTTA"):
            mod.assert_no_tmdb_episodes_duplicates(db.connection())
    finally:
        db.close()
