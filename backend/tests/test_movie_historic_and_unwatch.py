"""Unit tests for Movie historic watch logging and unwatch (-1 / reset) flows."""
from __future__ import annotations

import unittest
from datetime import date, datetime, timezone

from sqlalchemy import create_engine, event
from sqlalchemy.orm import sessionmaker

from backend.core.database import Base
from backend.core.models import import_all_models
from backend.domains.trackers import movie_service, movie_stats_service
from backend.domains.trackers.models import TMDBMovie
from backend.domains.trackers.movie_schemas import UserMovieLogCreate, UserMovieLogUpdate
from backend.domains.users.models import User


class MovieHistoricAndUnwatchTests(unittest.TestCase):
    def setUp(self) -> None:
        import_all_models()
        self.engine = create_engine("sqlite:///:memory:", connect_args={"check_same_thread": False})

        @event.listens_for(self.engine, "connect")
        def _set_sqlite_pragma(dbapi_connection, _connection_record):
            cursor = dbapi_connection.cursor()
            cursor.execute("PRAGMA foreign_keys=ON")
            cursor.close()

        Base.metadata.create_all(bind=self.engine)
        SessionTesting = sessionmaker(autocommit=False, autoflush=False, bind=self.engine)
        self.db = SessionTesting()

        self.user = User(username="fabrizio", email="fab@example.com", password_hash="hash")
        self.movie_dated = TMDBMovie(tmdb_id=1001, title="Dated Movie", runtime=120)
        self.movie_historic = TMDBMovie(tmdb_id=1002, title="Historic Movie", runtime=105)
        self.db.add_all([self.user, self.movie_dated, self.movie_historic])
        self.db.commit()
        self.db.refresh(self.user)

    def tearDown(self) -> None:
        self.db.close()
        self.engine.dispose()

    def test_historic_watch_sets_null_watched_at_and_skips_recent_stats(self) -> None:
        now = datetime.now(timezone.utc)
        movie_service.add_movie_log(
            self.db,
            self.user,
            self.movie_dated.tmdb_id,
            UserMovieLogCreate(watched_at=now),
        )
        historic_resp = movie_service.add_movie_log(
            self.db,
            self.user,
            self.movie_historic.tmdb_id,
            UserMovieLogCreate(is_historic=True),
        )

        self.assertEqual(historic_resp.status, "watched")
        self.assertEqual(historic_resp.watch_count, 1)
        self.assertIsNone(historic_resp.my_last_watched_at)
        self.assertEqual(len(historic_resp.logs), 1)
        self.assertIsNone(historic_resp.logs[0].watched_at)

        dashboard = movie_stats_service.get_movie_dashboard_stats(self.db, self.user)
        self.assertEqual(dashboard.movies_watched_this_year, 1)
        self.assertEqual(dashboard.last_watched_movie, "Dated Movie")

        full_stats = movie_stats_service.get_movie_full_stats(self.db, self.user)
        self.assertEqual(full_stats.general_stats["movies_last_month"], 1)
        self.assertEqual(full_stats.general_stats["movies_last_year"], 1)
        self.assertEqual(full_stats.general_stats["movies_watched_total"], 2)

    def test_unwatch_movie_single_decrement_and_full_reset(self) -> None:
        movie_service.add_movie_log(
            self.db,
            self.user,
            self.movie_dated.tmdb_id,
            UserMovieLogCreate(),
        )
        second = movie_service.add_movie_log(
            self.db,
            self.user,
            self.movie_dated.tmdb_id,
            UserMovieLogCreate(),
        )
        self.assertEqual(second.watch_count, 2)
        self.assertEqual(second.status, "watched")

        after_sub = movie_service.unwatch_movie(
            self.db, self.user, self.movie_dated.tmdb_id, reset_all=False
        )
        self.assertEqual(after_sub.watch_count, 1)
        self.assertEqual(after_sub.status, "watched")

        after_reset = movie_service.unwatch_movie(
            self.db, self.user, self.movie_dated.tmdb_id, reset_all=True
        )
        self.assertEqual(after_reset.watch_count, 0)
        self.assertEqual(after_reset.status, "to_watch")
        self.assertEqual(after_reset.logs, [])

    def test_update_and_create_movie_log_can_clear_watched_at_date(self) -> None:
        now = datetime.now(timezone.utc)
        created = movie_service.add_movie_log(
            self.db,
            self.user,
            self.movie_dated.tmdb_id,
            UserMovieLogCreate(notes="Ottimo", watched_at=now),
        )
        self.assertEqual(len(created.logs), 1)
        self.assertIsNotNone(created.logs[0].watched_at)
        log_id = created.logs[0].id

        updated = movie_service.update_movie_log(
            self.db,
            self.user,
            log_id,
            UserMovieLogUpdate(notes="Ottimo", watched_at=None),
        )
        self.assertEqual(len(updated.logs), 1)
        self.assertIsNone(updated.logs[0].watched_at)
        self.assertIsNone(updated.my_last_watched_at)

        created_no_date = movie_service.add_movie_log(
            self.db,
            self.user,
            self.movie_historic.tmdb_id,
            UserMovieLogCreate(notes="Senza data", watched_at=None),
        )
        self.assertEqual(len(created_no_date.logs), 1)
        self.assertIsNone(created_no_date.logs[0].watched_at)

        deleted = movie_service.delete_movie_log(self.db, self.user, log_id)
        self.assertEqual(deleted.watch_count, 0)
        self.assertEqual(deleted.status, "to_watch")

    def test_movie_log_midnight_utc_and_bare_date_normalization(self) -> None:
        midnight_utc = datetime(2026, 12, 9, 23, 13, 0, tzinfo=timezone.utc)
        created = movie_service.add_movie_log(
            self.db,
            self.user,
            self.movie_dated.tmdb_id,
            UserMovieLogCreate(notes="Mezzanotte", watched_at=midnight_utc),
        )
        log_id = created.logs[0].id

        # In Europe/Rome 2026-12-09T23:13Z is 2026-12-10: sending that bare date preserves timestamp
        same_day = movie_service.update_movie_log(
            self.db,
            self.user,
            log_id,
            UserMovieLogUpdate(notes="Modificata", watched_at=date(2026, 12, 10)),
        )
        self.assertEqual(
            same_day.logs[0].watched_at.replace(tzinfo=timezone.utc),
            midnight_utc,
        )

        # Changing to another bare date normalizes to 00:00 UTC
        changed_day = movie_service.update_movie_log(
            self.db,
            self.user,
            log_id,
            UserMovieLogUpdate(watched_at=date(2026, 12, 5)),
        )
        self.assertEqual(
            changed_day.logs[0].watched_at.replace(tzinfo=timezone.utc),
            datetime(2026, 12, 5, 0, 0, tzinfo=timezone.utc),
        )

    def test_non_positive_or_overflow_log_id_returns_404(self) -> None:
        from fastapi import HTTPException

        for invalid_id in (-1796857957410, -1, 0, 2_147_483_648):
            with self.assertRaises(HTTPException) as ctx_upd:
                movie_service.update_movie_log(
                    self.db,
                    self.user,
                    invalid_id,
                    UserMovieLogUpdate(notes="Test"),
                )
            self.assertEqual(ctx_upd.exception.status_code, 404)

            with self.assertRaises(HTTPException) as ctx_del:
                movie_service.delete_movie_log(self.db, self.user, invalid_id)
            self.assertEqual(ctx_del.exception.status_code, 404)


if __name__ == "__main__":
    unittest.main()
