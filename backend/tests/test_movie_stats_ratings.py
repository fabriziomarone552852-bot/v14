"""Unit tests for standardized tracker half-star ratings (0.5..5.0) and Movie stats."""
from __future__ import annotations

import unittest
from datetime import datetime, timezone

from sqlalchemy import create_engine, event
from sqlalchemy.orm import sessionmaker

from backend.core.database import Base
from backend.core.models import import_all_models
from backend.domains.trackers import movie_service, movie_stats_service
from backend.domains.trackers.models import TMDBMovie
from backend.domains.trackers.movie_schemas import UserMovieLogCreate
from backend.domains.trackers.rating_utils import (
    HALF_STAR_BUCKETS,
    build_half_star_distribution,
    compute_average_star_rating,
    db_rating_to_stars,
)
from backend.domains.users.models import User


class TrackerRatingUtilsAndMovieStatsTests(unittest.TestCase):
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
        self.movie_low = TMDBMovie(
            tmdb_id=101,
            title="Low Rated Film",
            genres="Dramma, Thriller",
            runtime=110,
        )
        self.movie_rewatched = TMDBMovie(
            tmdb_id=202,
            title="Guilty Pleasure Film",
            genres="Commedia",
            runtime=95,
        )
        self.movie_high = TMDBMovie(
            tmdb_id=303,
            title="Masterpiece Film",
            genres="Dramma",
            runtime=140,
        )
        self.db.add_all([self.user, self.movie_low, self.movie_rewatched, self.movie_high])
        self.db.commit()
        self.db.refresh(self.user)

    def tearDown(self) -> None:
        self.db.close()
        self.engine.dispose()

    def test_rating_utils_half_star_conversion_and_distribution(self) -> None:
        self.assertIsNone(db_rating_to_stars(None))
        self.assertIsNone(db_rating_to_stars(0))
        self.assertEqual(db_rating_to_stars(1), 0.5)
        self.assertEqual(db_rating_to_stars(3), 1.5)
        self.assertEqual(db_rating_to_stars(10), 5.0)

        dist = build_half_star_distribution([1, 3, 4, 10, None])
        self.assertEqual([item["rating"] for item in dist], list(HALF_STAR_BUCKETS))
        counts_by_bucket = {item["rating"]: item["count"] for item in dist}
        self.assertEqual(counts_by_bucket[0.5], 1)
        self.assertEqual(counts_by_bucket[1.5], 1)
        self.assertEqual(counts_by_bucket[2.0], 1)
        self.assertEqual(counts_by_bucket[5.0], 1)
        self.assertEqual(sum(counts_by_bucket.values()), 4)

        self.assertEqual(compute_average_star_rating([3, 5]), 2.0)
        self.assertIsNone(compute_average_star_rating([None, 0]))

    def test_movie_full_stats_uses_half_star_scale_everywhere(self) -> None:
        now = datetime.now(timezone.utc)

        # Low rated film: 1.5 stars (DB=3)
        movie_service.add_movie_log(
            self.db,
            self.user,
            self.movie_low.tmdb_id,
            UserMovieLogCreate(rating=3, watched_at=now),
        )

        # Rewatched guilty pleasure: 1.0 star (DB=2) and 2.0 stars (DB=4) -> avg 1.5 stars
        movie_service.add_movie_log(
            self.db,
            self.user,
            self.movie_rewatched.tmdb_id,
            UserMovieLogCreate(rating=2, watched_at=now),
        )
        movie_service.add_movie_log(
            self.db,
            self.user,
            self.movie_rewatched.tmdb_id,
            UserMovieLogCreate(rating=4, watched_at=now),
        )

        # Masterpiece film: 4.5 stars (DB=9)
        movie_service.add_movie_log(
            self.db,
            self.user,
            self.movie_high.tmdb_id,
            UserMovieLogCreate(rating=9, watched_at=now),
        )

        stats = movie_stats_service.get_movie_full_stats(self.db, self.user)

        # Distribution must be 0.5 .. 5.0 (10 buckets), NEVER 1 .. 10
        self.assertEqual(
            [item.rating for item in stats.ratings_distribution],
            list(HALF_STAR_BUCKETS),
        )
        dist_map = {item.rating: item.count for item in stats.ratings_distribution}
        self.assertEqual(dist_map[1.0], 1)
        self.assertEqual(dist_map[1.5], 1)
        self.assertEqual(dist_map[2.0], 1)
        self.assertEqual(dist_map[4.5], 1)

        # Top 10 movies must be on 0.5..5.0 scale
        top_map = {item.title: item.rating for item in stats.top_10_movies}
        self.assertEqual(top_map["Masterpiece Film"], 4.5)
        self.assertEqual(top_map["Low Rated Film"], 1.5)
        self.assertEqual(top_map["Guilty Pleasure Film"], 1.5)

        # Genre averages must be on 0.5..5.0 scale:
        # Dramma has Low Rated (1.5) and Masterpiece (4.5) -> avg 3.0
        # Thriller has Low Rated (1.5) -> avg 1.5
        # Commedia has Guilty Pleasure logs (1.0, 2.0) -> avg 1.5
        genre_map = {item.genre: item.average_rating for item in stats.ratings_by_genre}
        self.assertEqual(genre_map["Dramma"], 3.0)
        self.assertEqual(genre_map["Thriller"], 1.5)
        self.assertEqual(genre_map["Commedia"], 1.5)

        # Rewatch & Guilty Pleasures must be on 0.5..5.0 scale
        self.assertEqual(len(stats.most_rewatched), 1)
        self.assertEqual(stats.most_rewatched[0].title, "Guilty Pleasure Film")
        self.assertEqual(stats.most_rewatched[0].rating, 1.5)

        self.assertEqual(len(stats.guilty_pleasures or []), 1)
        self.assertEqual(stats.guilty_pleasures[0].title, "Guilty Pleasure Film")
        self.assertEqual(stats.guilty_pleasures[0].rating, 1.5)


if __name__ == "__main__":
    unittest.main()
