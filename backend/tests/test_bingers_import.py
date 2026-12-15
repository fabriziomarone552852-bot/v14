"""Tests for Bingers ZIP/CSV import performance, status recomputation, and idempotency."""

import asyncio
import io
import zipfile
from datetime import date, timedelta
from unittest.mock import patch

from fastapi import BackgroundTasks, UploadFile
from sqlalchemy import create_engine, select
from sqlalchemy.orm import sessionmaker

from backend.core.database import Base
from backend.core.models import import_all_models
from backend.domains.trackers.bingers_sync import process_bingers_import
from backend.domains.trackers.models import (
    TMDBEpisode,
    TMDBMovie,
    TMDBSeries,
    UserEpisodeLog,
    UserMovieLog,
    UserMovieTracking,
    UserSeriesTracking,
)
from backend.domains.users.models import User


def _build_zip_bytes(files_map: dict[str, str]) -> bytes:
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as zf:
        for name, content in files_map.items():
            zf.writestr(name, content.encode("utf-8-sig"))
    return buf.getvalue()


def test_bingers_import_batch_statuses_and_idempotency():
    import_all_models()
    engine = create_engine("sqlite:///:memory:")
    Base.metadata.create_all(engine)
    Session = sessionmaker(bind=engine)
    db = Session()

    user = User(
        email="bingers@test.it",
        username="bingers_tester",
        password_hash="hashed",
    )
    db.add(user)

    # Pre-seed a finished series (2 aired episodes) and a returning series (2 aired + 1 future)
    past_day = date.today() - timedelta(days=30)
    future_day = date.today() + timedelta(days=14)

    db.add_all(
        [
            TMDBSeries(
                tmdb_id=890,
                title="Neon Genesis Evangelion",
                tmdb_status="Ended",
                total_episodes=2,
            ),
            TMDBSeries(
                tmdb_id=1001,
                title="Returning Show",
                tmdb_status="Returning Series",
                total_episodes=3,
            ),
            TMDBSeries(
                tmdb_id=1002,
                title="In Progress Show",
                tmdb_status="Ended",
                total_episodes=2,
            ),
            TMDBSeries(
                tmdb_id=1003,
                title="Unstarted Show",
                tmdb_status="Ended",
                total_episodes=2,
            ),
        ]
    )
    db.flush()

    db.add_all(
        [
            TMDBEpisode(series_tmdb_id=890, season_number=1, episode_number=1, title="Ep 1", air_date=past_day),
            TMDBEpisode(series_tmdb_id=890, season_number=1, episode_number=2, title="Ep 2", air_date=past_day),
            TMDBEpisode(series_tmdb_id=1001, season_number=1, episode_number=1, title="Ep 1", air_date=past_day),
            TMDBEpisode(series_tmdb_id=1001, season_number=1, episode_number=2, title="Ep 2", air_date=past_day),
            TMDBEpisode(series_tmdb_id=1001, season_number=1, episode_number=3, title="Ep 3", air_date=future_day),
            TMDBEpisode(series_tmdb_id=1002, season_number=1, episode_number=1, title="Ep 1", air_date=past_day),
            TMDBEpisode(series_tmdb_id=1002, season_number=1, episode_number=2, title="Ep 2", air_date=past_day),
            TMDBEpisode(series_tmdb_id=1003, season_number=1, episode_number=1, title="Ep 1", air_date=past_day),
            TMDBEpisode(series_tmdb_id=1003, season_number=1, episode_number=2, title="Ep 2", air_date=past_day),
        ]
    )
    db.commit()
    db.refresh(user)

    library_csv = "\n".join(
        [
            "type,title,original_title,year,tvdb_id,tmdb_id,favorite,list_status,added_at,for_later_at,stopped_watching_at,hidden_at",
            "movie,Howl,Howl,2004,,4935,yes,following,2026-10-01T12:00:00.000Z,,,",
            "show,Evangelion,Neon Genesis Evangelion,1995,70350,890,yes,watching,2026-08-26T19:00:00.000Z,,,",
            "show,Returning Show,Returning Show,2024,,1001,no,watching,2026-08-26T19:00:00.000Z,,,",
            "show,In Progress Show,In Progress Show,2020,,1002,no,watching,2026-08-26T19:00:00.000Z,,,",
            "show,Unstarted Show,Unstarted Show,2020,,1003,no,watching,2026-08-26T19:00:00.000Z,,,",
            "show,Nana,NANA,2006,80742,56568,no,stopped,2026-08-26T19:48:07.114Z,,,",
        ]
    )
    watches_csv = "\n".join(
        [
            "type,title,tvdb_id,tmdb_id,season_number,episode_number,first_watched_at,last_watched_at,plays",
            "episode,Evangelion,70350,890,1,1,2026-08-26T19:48:26.810Z,2026-08-26T19:48:26.810Z,1",
            "episode,Evangelion,70350,890,1,2,2026-08-26T20:15:00.000Z,2026-08-26T20:15:00.000Z,2",
            "episode,Returning Show,,1001,1,1,2026-08-26T19:48:26.810Z,2026-08-26T19:48:26.810Z,1",
            "episode,Returning Show,,1001,1,2,2026-08-26T20:15:00.000Z,2026-08-26T20:15:00.000Z,1",
            "episode,In Progress Show,,1002,1,1,2026-08-26T19:48:26.810Z,2026-08-26T19:48:26.810Z,1",
            "movie,Howl,,4935,,,2026-10-02T20:00:00.000Z,2026-10-02T20:00:00.000Z,1",
        ]
    )
    ratings_csv = "\n".join(
        [
            "type,title,tvdb_id,tmdb_id,season_number,episode_number,rating,favorite_character,emotions",
            "movie,Howl,,4935,,,5,,",
        ]
    )
    raw_zip = _build_zip_bytes(
        {
            "library.csv": library_csv,
            "watches.csv": watches_csv,
            "ratings.csv": ratings_csv,
        }
    )

    async def _run():
        with patch(
            "backend.domains.trackers.service.get_tmdb_headers",
            side_effect=RuntimeError("offline test"),
        ):
            bg1 = BackgroundTasks()
            res1 = await process_bingers_import(
                db,
                user,
                [UploadFile(filename="bingers.zip", file=io.BytesIO(raw_zip))],
                background_tasks=bg1,
            )
            assert res1["success"] is True
            assert res1["series_imported"] == 5
            assert res1["movies_imported"] == 1
            assert res1["episodes_logged"] == 6
            assert res1["movie_watches_logged"] == 1
            assert res1["ratings_imported"] == 1
            assert len(bg1.tasks) == 1  # Nana (56568) newly created

            status_by_id = {
                tr.series_tmdb_id: tr.status
                for tr in db.execute(
                    select(UserSeriesTracking).where(UserSeriesTracking.user_id == user.id)
                ).scalars().all()
            }
            assert status_by_id[890] == "watched"      # All 2/2 aired episodes watched
            assert status_by_id[1001] == "watched"     # All 2/2 aired watched (ep 3 is future)
            assert status_by_id[1002] == "watching"    # 1/2 watched
            assert status_by_id[1003] == "to_watch"    # 0/2 watched despite 'watching' in CSV
            assert status_by_id[56568] == "dropped"    # 'stopped' preserved

            # Re-import must be idempotent (0 duplicate watches)
            bg2 = BackgroundTasks()
            res2 = await process_bingers_import(
                db,
                user,
                [UploadFile(filename="bingers.zip", file=io.BytesIO(raw_zip))],
                background_tasks=bg2,
            )
            assert res2["success"] is True
            assert res2["episodes_logged"] == 0
            assert res2["movie_watches_logged"] == 0
            assert len(db.execute(select(UserEpisodeLog)).scalars().all()) == 6
            assert len(db.execute(select(UserMovieLog)).scalars().all()) == 1
            assert len(db.execute(select(UserMovieTracking)).scalars().all()) == 1
            assert len(db.execute(select(TMDBMovie)).scalars().all()) == 1

    asyncio.run(_run())
    db.close()
