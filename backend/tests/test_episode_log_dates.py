"""Unit test per cristallizzazione data/ora dei log episodio e cambio data manuale a 00:00 UTC."""
from __future__ import annotations

import unittest
from datetime import date, datetime, timedelta, timezone

from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from backend.core.database import Base
from backend.core.models import import_all_models
from backend.domains.trackers.models import (
    TMDBEpisode,
    TMDBSeries,
    UserEpisodeLog,
    UserSeriesTracking,
)
from backend.domains.trackers.router import EpisodeLogCreate
from backend.domains.trackers.service import (
    ROME_TZ,
    add_episode_log,
    delete_episode_log,
    resolve_episode_watched_at,
    update_episode_log,
)
from backend.domains.users.models import User


class EpisodeLogDatesTests(unittest.TestCase):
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

        self.series = TMDBSeries(tmdb_id=37854, title="One Piece")
        self.db.add(self.series)
        self.db.commit()

        self.episode = TMDBEpisode(
            series_tmdb_id=self.series.tmdb_id,
            season_number=1,
            episode_number=1150,
            title="Episodio 1150",
        )
        self.db.add(self.episode)
        self.db.commit()
        self.db.refresh(self.episode)

    def tearDown(self) -> None:
        self.db.close()
        self.engine.dispose()

    def test_pydantic_parses_bare_date_vs_iso_datetime_and_fields_set(self) -> None:
        payload_omitted = EpisodeLogCreate(rating=8, notes="Bellissimo")
        self.assertNotIn("watched_at", payload_omitted.model_fields_set)

        payload_null = EpisodeLogCreate(rating=8, watched_at=None)
        self.assertIn("watched_at", payload_null.model_fields_set)
        self.assertIsNone(payload_null.watched_at)

        payload_date = EpisodeLogCreate.model_validate({"watched_at": "2026-11-26"})
        self.assertEqual(type(payload_date.watched_at), date)
        self.assertEqual(payload_date.watched_at, date(2026, 11, 26))

        payload_dt = EpisodeLogCreate.model_validate({"watched_at": "2026-11-26T20:30:15.000Z"})
        self.assertIsInstance(payload_dt.watched_at, datetime)
        assert isinstance(payload_dt.watched_at, datetime)
        self.assertEqual(payload_dt.watched_at.hour, 20)
        self.assertEqual(payload_dt.watched_at.minute, 30)

    def test_edit_review_without_watched_at_preserves_original_timestamp(self) -> None:
        original_ts = datetime(2026, 11, 26, 20, 35, 12, tzinfo=timezone.utc)
        log = UserEpisodeLog(
            user_id=self.user.id,
            episode_id=self.episode.id,
            watched_at=original_ts,
        )
        self.db.add(log)
        self.db.commit()
        self.db.refresh(log)

        update_episode_log(
            self.db,
            self.user,
            log.id,
            notes="Recensione aggiunta giorni dopo",
            review_visibility="friends_only",
            rating=9,
            watched_at_date=None,
            viewing_platform_name="Crunchyroll",
            update_watched_at=False,
        )

        self.db.refresh(log)
        self.assertIsNotNone(log.watched_at)
        assert log.watched_at is not None
        saved = log.watched_at.replace(tzinfo=timezone.utc) if log.watched_at.tzinfo is None else log.watched_at
        self.assertEqual(saved, original_ts)
        self.assertEqual(log.rating, 9)
        self.assertEqual(log.notes, "Recensione aggiunta giorni dopo")

    def test_edit_review_same_rome_day_bare_date_still_preserves_timestamp(self) -> None:
        # 26 nov 23:30 UTC == 27 nov 00:30 Europe/Rome
        original_ts = datetime(2026, 11, 26, 23, 30, 0, tzinfo=timezone.utc)
        resolved = resolve_episode_watched_at(
            date(2026, 11, 27),
            is_new=False,
            existing_watched_at=original_ts,
        )
        self.assertEqual(resolved, original_ts)

    def test_edit_review_explicit_date_change_sets_midnight_utc(self) -> None:
        original_ts = datetime(2026, 11, 27, 20, 15, 0, tzinfo=timezone.utc)
        log = UserEpisodeLog(
            user_id=self.user.id,
            episode_id=self.episode.id,
            watched_at=original_ts,
        )
        self.db.add(log)
        self.db.commit()
        self.db.refresh(log)

        update_episode_log(
            self.db,
            self.user,
            log.id,
            notes="Spostato al giorno prima",
            review_visibility="friends_only",
            rating=8,
            watched_at_date=date(2026, 11, 26),
            viewing_platform_name=None,
            update_watched_at=True,
        )

        self.db.refresh(log)
        assert log.watched_at is not None
        saved = log.watched_at.replace(tzinfo=timezone.utc) if log.watched_at.tzinfo is None else log.watched_at
        self.assertEqual(saved, datetime(2026, 11, 26, 0, 0, 0, tzinfo=timezone.utc))

    def test_edit_review_clear_date_sets_none(self) -> None:
        log = UserEpisodeLog(
            user_id=self.user.id,
            episode_id=self.episode.id,
            watched_at=datetime(2026, 11, 26, 20, 0, 0, tzinfo=timezone.utc),
        )
        self.db.add(log)
        self.db.commit()
        self.db.refresh(log)

        update_episode_log(
            self.db,
            self.user,
            log.id,
            notes="Senza data",
            review_visibility="friends_only",
            rating=8,
            watched_at_date=None,
            viewing_platform_name=None,
            update_watched_at=True,
        )

        self.db.refresh(log)
        self.assertIsNone(log.watched_at)

    def test_new_review_today_uses_current_time_and_past_date_uses_midnight_utc(self) -> None:
        today_rome = datetime.now(ROME_TZ).date()
        before = datetime.now(timezone.utc) - timedelta(seconds=2)
        add_episode_log(
            self.db,
            self.user,
            self.episode.id,
            notes="Visto oggi",
            review_visibility="friends_only",
            rating=10,
            watched_at_date=today_rome,
        )
        after = datetime.now(timezone.utc) + timedelta(seconds=2)

        today_log = (
            self.db.query(UserEpisodeLog)
            .filter(UserEpisodeLog.notes == "Visto oggi")
            .one()
        )
        assert today_log.watched_at is not None
        saved_today = (
            today_log.watched_at.replace(tzinfo=timezone.utc)
            if today_log.watched_at.tzinfo is None
            else today_log.watched_at
        )
        self.assertTrue(before <= saved_today <= after)

        past_day = today_rome - timedelta(days=5)
        add_episode_log(
            self.db,
            self.user,
            self.episode.id,
            notes="Visto giorni fa",
            review_visibility="friends_only",
            rating=8,
            watched_at_date=past_day,
        )
        past_log = (
            self.db.query(UserEpisodeLog)
            .filter(UserEpisodeLog.notes == "Visto giorni fa")
            .one()
        )
        assert past_log.watched_at is not None
        saved_past = (
            past_log.watched_at.replace(tzinfo=timezone.utc)
            if past_log.watched_at.tzinfo is None
            else past_log.watched_at
        )
        self.assertEqual(saved_past, datetime.combine(past_day, datetime.min.time(), tzinfo=timezone.utc))

    def test_add_episode_log_creates_single_entry_and_syncs_series_status(self) -> None:
        tracking = UserSeriesTracking(
            user_id=self.user.id,
            series_tmdb_id=self.series.tmdb_id,
            status="to_watch",
        )
        self.db.add(tracking)
        self.db.commit()

        resp = add_episode_log(
            self.db,
            self.user,
            self.episode.id,
            notes="Ottima puntata",
            review_visibility="friends_only",
            rating=9,
            watched_at_date=datetime.now(timezone.utc),
            viewing_platform_name="Crunchyroll",
        )

        self.assertEqual(resp.watch_count, 1)
        self.assertEqual(len(resp.logs), 1)
        self.assertEqual(resp.logs[0].rating, 9)
        self.db.refresh(tracking)
        self.assertEqual(tracking.status, "watched")

        delete_episode_log(self.db, self.user, resp.logs[0].id)
        self.db.refresh(tracking)
        self.assertEqual(tracking.status, "to_watch")


if __name__ == "__main__":
    unittest.main()
