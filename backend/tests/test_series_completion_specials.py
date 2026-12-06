"""Unit test per escludere gli Episodi Speciali (Stagione 0) dal completamento e dai flussi TV Series."""
from __future__ import annotations

from datetime import date, timedelta
import unittest

from sqlalchemy import create_engine, select
from sqlalchemy.orm import sessionmaker

from backend.core.database import Base
from backend.core.models import import_all_models
from backend.domains.trackers.models import (
    TMDBEpisode,
    TMDBSeries,
    UserEpisodeLog,
    UserSeriesTracking,
)
from backend.domains.trackers.repository import get_upcoming_episodes
from backend.domains.trackers.service import (
    _sync_series_status,
    mark_all_episodes_watched,
    toggle_episode_watched,
    watch_next_episode,
)
from backend.domains.users.models import User


class SeriesCompletionSpecialsTests(unittest.TestCase):
    def setUp(self) -> None:
        import_all_models()
        self.engine = create_engine("sqlite:///:memory:", connect_args={"check_same_thread": False})
        Base.metadata.create_all(bind=self.engine)
        SessionTesting = sessionmaker(autocommit=False, autoflush=False, bind=self.engine)
        self.db = SessionTesting()

        self.user = User(
            username="fabrizio",
            email="fab@example.com",
            password_hash="hash",
        )
        self.db.add(self.user)
        self.db.commit()
        self.db.refresh(self.user)

        self.series = TMDBSeries(tmdb_id=1399, title="Serie Test", total_episodes=2)
        self.db.add(self.series)
        self.db.commit()

        self.special_ep = TMDBEpisode(
            series_tmdb_id=self.series.tmdb_id,
            season_number=0,
            episode_number=1,
            title="Speciale Natale",
        )
        self.ep1 = TMDBEpisode(
            series_tmdb_id=self.series.tmdb_id,
            season_number=1,
            episode_number=1,
            title="Pilota",
        )
        self.ep2 = TMDBEpisode(
            series_tmdb_id=self.series.tmdb_id,
            season_number=1,
            episode_number=2,
            title="Finale",
        )
        self.db.add_all([self.special_ep, self.ep1, self.ep2])
        self.tracking = UserSeriesTracking(
            user_id=self.user.id,
            series_tmdb_id=self.series.tmdb_id,
            status="to_watch",
        )
        self.db.add(self.tracking)
        self.db.commit()
        for obj in (self.special_ep, self.ep1, self.ep2, self.tracking):
            self.db.refresh(obj)

    def tearDown(self) -> None:
        self.db.close()
        self.engine.dispose()

    def test_completing_regular_episodes_marks_series_watched_ignoring_specials(self) -> None:
        toggle_episode_watched(self.db, self.user, self.ep1.id, watched=True)
        self.db.refresh(self.tracking)
        self.assertEqual(self.tracking.status, "watching")

        toggle_episode_watched(self.db, self.user, self.ep2.id, watched=True)
        self.db.refresh(self.tracking)
        self.assertEqual(self.tracking.status, "watched")

    def test_watching_only_special_keeps_series_to_watch(self) -> None:
        toggle_episode_watched(self.db, self.user, self.special_ep.id, watched=True)
        self.db.refresh(self.tracking)
        self.assertEqual(self.tracking.status, "to_watch")

    def test_rewatch_completes_without_rewatching_specials(self) -> None:
        toggle_episode_watched(self.db, self.user, self.ep1.id, watched=True)
        toggle_episode_watched(self.db, self.user, self.ep2.id, watched=True)
        self.tracking.is_rewatching = True
        self.db.commit()

        toggle_episode_watched(self.db, self.user, self.ep1.id, watched=True)
        self.db.refresh(self.tracking)
        self.assertTrue(self.tracking.is_rewatching)

        toggle_episode_watched(self.db, self.user, self.ep2.id, watched=True)
        self.db.refresh(self.tracking)
        self.assertEqual(self.tracking.status, "watched")
        self.assertFalse(self.tracking.is_rewatching)

    def test_mark_all_episodes_watched_skips_specials_and_completes_series(self) -> None:
        mark_all_episodes_watched(self.db, self.user, self.series.tmdb_id)
        self.db.refresh(self.tracking)
        self.assertEqual(self.tracking.status, "watched")

        logged_ep_ids = set(
            self.db.execute(
                select(UserEpisodeLog.episode_id).where(UserEpisodeLog.user_id == self.user.id)
            ).scalars().all()
        )
        self.assertEqual(logged_ep_ids, {self.ep1.id, self.ep2.id})
        self.assertNotIn(self.special_ep.id, logged_ep_ids)

    def test_watch_next_episode_and_next_episode_to_watch_skip_specials(self) -> None:
        resp = watch_next_episode(self.db, self.user, self.series.tmdb_id)
        self.assertIsNotNone(resp.next_episode_to_watch)
        assert resp.next_episode_to_watch is not None
        self.assertEqual(resp.next_episode_to_watch.id, self.ep2.id)

        resp2 = watch_next_episode(self.db, self.user, self.series.tmdb_id)
        self.assertIsNone(resp2.next_episode_to_watch)
        self.db.refresh(self.tracking)
        self.assertEqual(self.tracking.status, "watched")

    def test_dropped_series_is_not_overwritten_by_sync(self) -> None:
        self.tracking.status = "dropped"
        self.db.commit()
        _sync_series_status(self.db, self.user.id, self.series.tmdb_id)
        self.db.refresh(self.tracking)
        self.assertEqual(self.tracking.status, "dropped")

    def test_upcoming_episodes_excludes_season_zero_specials(self) -> None:
        today = date.today()
        tomorrow = today + timedelta(days=1)
        yesterday = today - timedelta(days=1)

        self.special_ep.air_date = tomorrow
        self.ep1.air_date = yesterday
        self.ep2.air_date = tomorrow
        self.db.commit()

        range_rows = get_upcoming_episodes(
            self.db,
            self.user.id,
            start_date=today - timedelta(days=7),
            end_date=today + timedelta(days=7),
        )
        range_ep_ids = [ep.id for ep, _, _, _ in range_rows]
        self.assertEqual(range_ep_ids, [self.ep1.id, self.ep2.id])
        self.assertNotIn(self.special_ep.id, range_ep_ids)

        future_rows = get_upcoming_episodes(self.db, self.user.id, after_date=today, limit=10)
        self.assertEqual([ep.id for ep, _, _, _ in future_rows], [self.ep2.id])

        past_rows = get_upcoming_episodes(self.db, self.user.id, before_date=today, limit=10)
        self.assertEqual([ep.id for ep, _, _, _ in past_rows], [self.ep1.id])


if __name__ == "__main__":
    unittest.main()
