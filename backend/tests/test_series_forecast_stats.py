"""Unit tests for TV Series real episode runtimes, 365-day forecast window, and released-episode backlog."""
from __future__ import annotations

import unittest
from datetime import datetime, timedelta, timezone
from zoneinfo import ZoneInfo

from sqlalchemy import create_engine, event
from sqlalchemy.orm import sessionmaker

from backend.core.database import Base
from backend.core.models import import_all_models
from backend.domains.trackers import service
from backend.domains.trackers.models import (
    TMDBEpisode,
    TMDBSeries,
    UserEpisodeLog,
    UserSeriesTracking,
)
from backend.domains.users.models import User


class SeriesForecastStatsTests(unittest.TestCase):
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
        self.db.add(self.user)
        self.db.commit()
        self.db.refresh(self.user)

    def tearDown(self) -> None:
        self.db.close()
        self.engine.dispose()

    def test_zero_episodes_in_last_365_days_returns_none_forecast(self) -> None:
        today = datetime.now(timezone.utc).astimezone(ZoneInfo("Europe/Rome")).date()
        series = TMDBSeries(
            tmdb_id=10,
            title="Show Backlog",
            tmdb_status="Ended",
            total_episodes=2,
        )
        ep1 = TMDBEpisode(
            series_tmdb_id=10,
            season_number=1,
            episode_number=1,
            title="Pilot",
            air_date=today - timedelta(days=500),
            runtime=22,
        )
        ep2 = TMDBEpisode(
            series_tmdb_id=10,
            season_number=1,
            episode_number=2,
            title="Ep 2",
            air_date=today - timedelta(days=493),
            runtime=22,
        )
        self.db.add_all([series, ep1, ep2])
        self.db.flush()

        tracking = UserSeriesTracking(user_id=self.user.id, series_tmdb_id=10, status="watching")
        old_log = UserEpisodeLog(
            user_id=self.user.id,
            episode_id=ep1.id,
            watched_at=datetime.now(timezone.utc) - timedelta(days=400),
        )
        self.db.add_all([tracking, old_log])
        self.db.commit()

        stats = service.get_full_stats(self.db, self.user)
        self.assertEqual(stats.watchlist_forecast.remaining_minutes, 22)
        self.assertEqual(stats.watchlist_forecast.daily_pace, 0.0)
        self.assertIsNone(stats.watchlist_forecast.estimated_date)
        self.assertEqual(stats.total_watch_time.minutes, 22)

    def test_365_day_window_real_runtime_and_excludes_future_tba_and_specials(self) -> None:
        now = datetime.now(timezone.utc)
        today = now.astimezone(ZoneInfo("Europe/Rome")).date()

        # Series with inflated total_episodes (includes future season/episodes), specials, and real runtimes
        series = TMDBSeries(
            tmdb_id=20,
            title="Ongoing Drama",
            tmdb_status="Returning Series",
            total_episodes=99,
        )
        ep_special = TMDBEpisode(
            series_tmdb_id=20,
            season_number=0,
            episode_number=1,
            title="Special",
            air_date=today - timedelta(days=100),
            runtime=90,
        )
        ep_watched = TMDBEpisode(
            series_tmdb_id=20,
            season_number=1,
            episode_number=1,
            title="Ep 1",
            air_date=today - timedelta(days=60),
            runtime=60,
        )
        ep_remaining_released = TMDBEpisode(
            series_tmdb_id=20,
            season_number=1,
            episode_number=2,
            title="Ep 2",
            air_date=today - timedelta(days=53),
            runtime=60,
        )
        ep_future = TMDBEpisode(
            series_tmdb_id=20,
            season_number=2,
            episode_number=1,
            title="Future Ep",
            air_date=today + timedelta(days=30),
            runtime=60,
        )
        ep_tba = TMDBEpisode(
            series_tmdb_id=20,
            season_number=2,
            episode_number=2,
            title="TBA Ep",
            air_date=None,
            runtime=None,
        )
        self.db.add_all(
            [series, ep_special, ep_watched, ep_remaining_released, ep_future, ep_tba]
        )
        self.db.flush()

        tracking = UserSeriesTracking(user_id=self.user.id, series_tmdb_id=20, status="watching")
        # Watched 45 days ago (> 30 days, inside 365 days!) -> 60 minutes in last year
        log_45d_ago = UserEpisodeLog(
            user_id=self.user.id,
            episode_id=ep_watched.id,
            watched_at=now - timedelta(days=45),
        )
        self.db.add_all([tracking, log_45d_ago])
        self.db.commit()

        stats = service.get_full_stats(self.db, self.user)

        # Only ep_remaining_released (60 min) should count, ignoring ep_special, ep_future, ep_tba, and total_episodes=99
        self.assertEqual(stats.watchlist_forecast.remaining_minutes, 60)
        self.assertEqual(stats.watchlist_forecast.daily_pace, round(60 / 365.0, 1))
        self.assertIsNotNone(stats.watchlist_forecast.estimated_date)

        # Since remaining == 60 min and minutes_last_year == 60 min, estimated_days == 365 (Europe/Rome)
        expected_date = (today + timedelta(days=365)).strftime("%Y-%m-%d")
        self.assertEqual(stats.watchlist_forecast.estimated_date, expected_date)


if __name__ == "__main__":
    unittest.main()
