"""Unit tests for date-range period filtering across Movie and TV Series Full Stats."""
from __future__ import annotations

import unittest
from datetime import date, datetime, timezone

from sqlalchemy import create_engine, event
from sqlalchemy.orm import sessionmaker

from backend.core.database import Base
from backend.core.models import import_all_models
from backend.domains.trackers import movie_stats_service, service
from backend.domains.trackers.models import (
    TMDBEpisode,
    TMDBMovie,
    TMDBSeries,
    UserEpisodeLog,
    UserMovieLog,
    UserMovieTracking,
    UserSeriesLog,
    UserSeriesTracking,
    UserTVPlatform,
)
from backend.domains.trackers.stats_period_utils import (
    compute_effective_period_days,
    compute_weekday_averages_ita,
)
from backend.domains.users.models import User


class TrackerStatsPeriodTests(unittest.TestCase):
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

    def test_weekday_averages_over_irregular_range_uses_exact_occurrences(self) -> None:
        # 2026-03-02 (Mon) -> 2026-03-11 (Wed) = 10 days: Mon/Tue/Wed occur 2x, Thu..Sun 1x
        start = date(2026, 3, 2)
        end = date(2026, 3, 11)
        _, _, days, occ = compute_effective_period_days(
            start_date=start,
            end_date=end,
            log_dates=[start],
            today=date(2026, 3, 20),
        )
        self.assertEqual(days, 10)
        self.assertEqual(occ[0], 2)  # Mon
        self.assertEqual(occ[3], 1)  # Thu

        entries = [
            (datetime(2026, 3, 2, 20, 0, tzinfo=timezone.utc), 90),  # Mon #1
            (datetime(2026, 3, 5, 21, 0, tzinfo=timezone.utc), 60),  # Thu #1
        ]
        avg_mins, avg_counts = compute_weekday_averages_ita(entries, occ)
        self.assertEqual(avg_mins["Lunedì"], 45)      # 90 / 2
        self.assertEqual(avg_counts["Lunedì"], 0.5)   # 1 / 2 -> 0.5
        self.assertEqual(avg_mins["Giovedì"], 60)     # 60 / 1
        self.assertEqual(avg_counts["Giovedì"], 1.0)  # 1 / 1

    def test_movie_period_stats_filters_logs_rewatches_sagas_and_forecast(self) -> None:
        cinema = UserTVPlatform(user_id=self.user.id, name="Cinema")
        netflix = UserTVPlatform(user_id=self.user.id, name="Netflix")
        self.db.add_all([cinema, netflix])
        self.db.flush()

        m_old = TMDBMovie(tmdb_id=1, title="Interstellar", genres="Sci-Fi, Dramma", runtime=120)
        m_new = TMDBMovie(tmdb_id=2, title="Arrival", genres="Sci-Fi", runtime=120)
        m_todo = TMDBMovie(tmdb_id=3, title="Dune", genres="Sci-Fi", runtime=180)
        self.db.add_all([m_old, m_new, m_todo])
        self.db.flush()

        self.db.add_all([
            UserMovieTracking(user_id=self.user.id, movie_tmdb_id=1, status="watched"),
            UserMovieTracking(user_id=self.user.id, movie_tmdb_id=2, status="watched"),
            UserMovieTracking(user_id=self.user.id, movie_tmdb_id=3, status="to_watch"),
        ])

        # Historical first watch of Interstellar in 2024
        self.db.add(UserMovieLog(
            user_id=self.user.id,
            movie_tmdb_id=1,
            rating=9.0,  # 4.5★
            viewing_platform_id=cinema.id,
            watched_at=datetime(2024, 5, 10, 20, 0, tzinfo=timezone.utc),
        ))
        # Period Feb 2026: 1 rewatch of Interstellar (no new rating) + 1 first watch of Arrival
        self.db.add_all([
            UserMovieLog(
                user_id=self.user.id,
                movie_tmdb_id=1,
                rating=None,
                viewing_platform_id=netflix.id,
                watched_at=datetime(2026, 2, 2, 20, 0, tzinfo=timezone.utc),  # Monday
            ),
            UserMovieLog(
                user_id=self.user.id,
                movie_tmdb_id=2,
                rating=8.0,  # 4.0★
                viewing_platform_id=cinema.id,
                watched_at=datetime(2026, 2, 9, 21, 0, tzinfo=timezone.utc),  # Monday
            ),
        ])
        self.db.commit()

        stats = movie_stats_service.get_movie_full_stats(
            self.db,
            self.user,
            start_date=date(2026, 2, 1),
            end_date=date(2026, 2, 28),
        )

        self.assertTrue(stats.is_period_filtered)
        self.assertEqual(stats.watched_movie_ids_in_period, [1, 2])
        self.assertEqual(stats.total_watch_time["total_minutes"], 240)  # 120 + 120
        # 1 first watch (120m = 2.0h) and 1 historical rewatch (120m = 2.0h)
        self.assertEqual(stats.rewatch_comparison["first_watch_hours"], 2.0)
        self.assertEqual(stats.rewatch_comparison["rewatch_hours"], 2.0)
        self.assertEqual(len(stats.most_rewatched), 1)
        self.assertEqual(stats.most_rewatched[0].title, "Interstellar")
        self.assertEqual(stats.most_rewatched[0].rewatch_count, 2)
        # Only 1 rated log inside Feb 2026 (Arrival 4.0★)
        self.assertEqual(len(stats.top_10_movies), 1)
        self.assertEqual(stats.top_10_movies[0].title, "Arrival")
        self.assertEqual(stats.top_10_movies[0].rating, 4.0)
        # 2 watches on Mondays across 4 Mondays in Feb 2026 -> avg 0.5
        self.assertEqual(stats.viewing_habits["by_day"]["Lunedì"], 0.5)
        self.assertIsNotNone(stats.watchlist_forecast["estimated_date"])
        self.assertEqual(stats.genres_in_list_distribution, [])

        general_movie_stats = movie_stats_service.get_movie_full_stats(self.db, self.user)
        in_list_genres = {g.genre: g.count for g in general_movie_stats.genres_in_list_distribution}
        self.assertEqual(in_list_genres, {"Sci-Fi": 3, "Dramma": 1})

    def test_series_period_stats_forecast_pace_graveyard_and_completed_genres(self) -> None:
        s1 = TMDBSeries(tmdb_id=10, title="Dark", genres="Sci-Fi, Dramma")
        s2 = TMDBSeries(tmdb_id=20, title="The Bear", genres="Dramma, Commedia")
        s_drop = TMDBSeries(tmdb_id=30, title="Dropped Old", genres="Dramma")
        self.db.add_all([s1, s2, s_drop])
        self.db.flush()

        self.db.add_all([
            UserSeriesTracking(user_id=self.user.id, series_tmdb_id=10, status="watched"),
            UserSeriesTracking(user_id=self.user.id, series_tmdb_id=20, status="watching"),
            UserSeriesTracking(
                user_id=self.user.id,
                series_tmdb_id=30,
                status="dropped",
                updated_at=datetime(2025, 1, 15, 12, 0, tzinfo=timezone.utc),
            ),
        ])

        # 10 episodes of Dark watched in 14-day window (60 min each = 600 min -> 42.9 min/day)
        # + 1 remaining episode of The Bear (60 min)
        dark_eps = [
            TMDBEpisode(
                series_tmdb_id=10,
                season_number=1,
                episode_number=i,
                title=f"Ep {i}",
                air_date=date(2020, 1, 1),
                runtime=60,
            )
            for i in range(1, 11)
        ]
        bear_ep = TMDBEpisode(
            series_tmdb_id=20,
            season_number=1,
            episode_number=1,
            title="Pilot",
            air_date=date(2022, 6, 1),
            runtime=60,
        )
        self.db.add_all([*dark_eps, bear_ep])
        self.db.flush()

        for i, ep in enumerate(dark_eps):
            self.db.add(UserEpisodeLog(
                user_id=self.user.id,
                episode_id=ep.id,
                watched_at=datetime(2026, 3, 1 + (i % 7), 20, 0, tzinfo=timezone.utc),
            ))
        self.db.add(UserSeriesLog(
            user_id=self.user.id,
            series_tmdb_id=10,
            rating=10.0,  # 5.0★
            watched_at=datetime(2026, 3, 5, 22, 0, tzinfo=timezone.utc),
        ))
        self.db.commit()

        stats = service.get_full_stats(
            self.db,
            self.user,
            start_date=date(2026, 3, 1),
            end_date=date(2026, 3, 14),
        )

        self.assertTrue(stats.is_period_filtered)
        # 600 min watched / 14 days = 42.9 min/day
        self.assertEqual(stats.watchlist_forecast.remaining_minutes, 60)
        self.assertEqual(stats.watchlist_forecast.daily_pace, 42.9)
        self.assertIsNotNone(stats.watchlist_forecast.estimated_date)
        # Dropped series in 2025 is excluded from March 2026 graveyard
        self.assertEqual(len(stats.graveyard), 0)
        # In period mode, genres_distribution reflects series with watched episodes in period
        period_genres = {g.genre: g.count for g in stats.genres_distribution}
        self.assertEqual(period_genres, {"Sci-Fi": 1, "Dramma": 1})
        self.assertEqual(stats.genres_completed_distribution, [])
        # Weekly averages across 14 days (2 occurrences per weekday)
        self.assertIn("Lunedì", stats.viewing_habits.by_day)
        self.assertIn("Lunedì", stats.viewing_habits.by_day_episodes or {})

        # General mode populates both In lista (genres_distribution) and Completate
        general_stats = service.get_full_stats(self.db, self.user)
        completed_genres = {g.genre: g.count for g in general_stats.genres_completed_distribution}
        self.assertEqual(completed_genres, {"Sci-Fi": 1, "Dramma": 1})
        all_genres = {g.genre: g.count for g in general_stats.genres_distribution}
        self.assertEqual(all_genres, {"Dramma": 3, "Sci-Fi": 1, "Commedia": 1})


if __name__ == "__main__":
    unittest.main()
