"""Tests for Bingers ZIP/CSV import performance, idempotency, and edge cases."""

import asyncio
import io
import zipfile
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


def test_bingers_import_batch_and_idempotency():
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
    db.commit()
    db.refresh(user)

    library_csv = "\n".join(
        [
            "type,title,original_title,year,tvdb_id,tmdb_id,favorite,list_status,added_at,for_later_at,stopped_watching_at,hidden_at",
            "movie,Howl,Howl,2004,,4935,yes,following,2026-10-01T12:00:00.000Z,,,",
            "show,Evangelion,Neon Genesis Evangelion,1995,70350,890,yes,watching,2026-08-26T19:00:00.000Z,,,",
            "show,Nana,NANA,2006,80742,56568,no,stopped,2026-08-26T19:48:07.114Z,,,",
        ]
    )
    watches_csv = "\n".join(
        [
            "type,title,tvdb_id,tmdb_id,season_number,episode_number,first_watched_at,last_watched_at,plays",
            "episode,Evangelion,70350,890,1,1,2026-08-26T19:48:26.810Z,2026-08-26T19:48:26.810Z,1",
            "episode,Evangelion,70350,890,1,2,2026-08-26T20:15:00.000Z,2026-08-26T20:15:00.000Z,2",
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
            assert res1["series_imported"] == 2
            assert res1["movies_imported"] == 1
            assert res1["episodes_logged"] == 3  # 1 + 2 plays
            assert res1["movie_watches_logged"] == 1
            assert res1["ratings_imported"] == 1
            assert len(bg1.tasks) == 1

            nana_tracking = db.execute(
                select(UserSeriesTracking).where(
                    UserSeriesTracking.user_id == user.id,
                    UserSeriesTracking.series_tmdb_id == 56568,
                )
            ).scalar_one()
            assert nana_tracking.status == "dropped"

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
            assert len(bg2.tasks) == 0

            # Verify DB counts
            assert len(db.execute(select(TMDBSeries)).scalars().all()) == 2
            assert len(db.execute(select(TMDBMovie)).scalars().all()) == 1
            assert len(db.execute(select(TMDBEpisode)).scalars().all()) == 2
            assert len(db.execute(select(UserEpisodeLog)).scalars().all()) == 3
            assert len(db.execute(select(UserMovieLog)).scalars().all()) == 1
            assert len(db.execute(select(UserMovieTracking)).scalars().all()) == 1

    asyncio.run(_run())
    db.close()
