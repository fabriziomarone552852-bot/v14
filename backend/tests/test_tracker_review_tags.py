"""Unit tests for Media Review Tags (CategoryGenre.MEDIA_TAG = 6) on Series & Movie logs."""
from __future__ import annotations

import unittest

from fastapi import HTTPException
from sqlalchemy import create_engine, event, select
from sqlalchemy.orm import sessionmaker

from backend.core.database import Base
from backend.core.models import import_all_models
from backend.domains.categories import schemas as cat_schemas
from backend.domains.categories import service as cat_service
from backend.domains.categories.models import CategoryGenre
from backend.domains.social.models import Friendship
from backend.domains.trackers import movie_repository, movie_service, repository, service
from backend.domains.trackers.models import (
    TMDBMovie,
    TMDBSeries,
    TrackerReviewTag,
    UserMovieLog,
    UserSeriesLog,
    UserSeriesTracking,
)
from backend.domains.trackers.movie_schemas import UserMovieLogCreate, UserMovieLogUpdate
from backend.domains.trackers.schemas import UserSeriesLogCreate, UserSeriesLogUpdate
from backend.domains.users.models import User


class TrackerReviewTagsTests(unittest.TestCase):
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
        self.friend = User(username="daniela", email="dan@example.com", password_hash="hash")
        self.db.add_all([self.user, self.friend])
        self.db.commit()
        self.db.refresh(self.user)
        self.db.refresh(self.friend)

        self.friendship = Friendship(
            requester_id=self.user.id,
            addressee_id=self.friend.id,
            status="accepted",
        )
        self.series = TMDBSeries(tmdb_id=1396, title="Breaking Bad")
        self.movie = TMDBMovie(tmdb_id=550, title="Fight Club")
        self.db.add_all([self.friendship, self.series, self.movie])
        self.db.commit()

        self.series_tracking = UserSeriesTracking(
            user_id=self.user.id,
            series_tmdb_id=self.series.tmdb_id,
            status="watching",
        )
        self.db.add(self.series_tracking)
        self.db.commit()

    def tearDown(self) -> None:
        self.db.close()
        self.engine.dispose()

    def _create_cat(self, user: User, name: str, genre: CategoryGenre, color: str = "#EF4444"):
        return cat_service.create_category(
            self.db,
            user,
            cat_schemas.CategoryCreate(category_name=name, colore=color, genre=genre),
        )

    def test_media_tag_namespace_isolated_from_review_tags_and_common(self) -> None:
        media_tag = self._create_cat(self.user, "splatter", CategoryGenre.MEDIA_TAG, "#EF4444")
        review_tag = self._create_cat(self.user, "splatter", CategoryGenre.TAG, "#8B5CF6")
        common_cat = self._create_cat(self.user, "lavoro", CategoryGenre.COMMON, "#3B82F6")

        self.assertNotEqual(media_tag.id, review_tag.id)
        self.assertEqual(media_tag.genre, CategoryGenre.MEDIA_TAG)

        media_list = cat_service.list_categories(self.db, self.user, genre=CategoryGenre.MEDIA_TAG)
        self.assertEqual([c.id for c in media_list], [media_tag.id])
        self.assertNotIn(common_cat.id, [c.id for c in media_list])

        review_list = cat_service.list_categories(self.db, self.user, genre=CategoryGenre.TAG)
        self.assertEqual([c.id for c in review_list], [review_tag.id])

        # Renaming MEDIA_TAG to same name as TASK/TAG is allowed inside its own namespace
        self._create_cat(self.user, "coppia", CategoryGenre.TASKS, "#10B981")
        renamed = cat_service.update_category(
            self.db,
            self.user,
            media_tag.id,
            cat_schemas.CategoryUpdate(category_name="coppia"),
        )
        self.assertEqual(renamed.category_name, "coppia")

    def test_series_log_tags_crud_validation_and_cascade(self) -> None:
        t_splatter = self._create_cat(self.user, "splatter", CategoryGenre.MEDIA_TAG, "#EF4444")
        t_intenso = self._create_cat(self.user, "intenso", CategoryGenre.MEDIA_TAG, "#6366F1")
        t_month_tag = self._create_cat(self.user, "mensile", CategoryGenre.TAG, "#8B5CF6")
        t_other_user = self._create_cat(self.friend, "altrui", CategoryGenre.MEDIA_TAG, "#10B981")

        # Invalid genre (TAG=5) is rejected cleanly without creating a dangling log
        with self.assertRaises(HTTPException):
            service.add_series_log(
                self.db,
                self.user,
                self.series.tmdb_id,
                UserSeriesLogCreate(rating=9, notes="Test", tag_ids=[t_month_tag.id]),
            )
        self.assertEqual(
            len(list(self.db.execute(select(UserSeriesLog)).scalars().all())),
            0,
        )

        # Other user's MEDIA_TAG is rejected
        with self.assertRaises(HTTPException):
            service.add_series_log(
                self.db,
                self.user,
                self.series.tmdb_id,
                UserSeriesLogCreate(rating=9, notes="Test", tag_ids=[t_other_user.id]),
            )

        # Create series log with 2 tags (including duplicate id)
        resp = service.add_series_log(
            self.db,
            self.user,
            self.series.tmdb_id,
            UserSeriesLogCreate(
                rating=9.5,
                notes="Capolavoro",
                tag_ids=[t_splatter.id, t_intenso.id, t_splatter.id],
            ),
        )
        self.assertEqual(len(resp.logs), 1)
        log_id = resp.logs[0].id
        self.assertEqual([t.category_name for t in resp.logs[0].tags], ["splatter", "intenso"])

        # PATCH omitting tag_ids preserves existing tags
        resp_keep = service.update_series_log(
            self.db,
            self.user,
            log_id,
            UserSeriesLogUpdate(notes="Capolavoro assoluto"),
        )
        self.assertEqual([t.id for t in resp_keep.logs[0].tags], [t_splatter.id, t_intenso.id])

        # PATCH replacing tags
        resp_replace = service.update_series_log(
            self.db,
            self.user,
            log_id,
            UserSeriesLogUpdate(tag_ids=[t_intenso.id]),
        )
        self.assertEqual([t.id for t in resp_replace.logs[0].tags], [t_intenso.id])

        # PATCH clearing tags
        resp_clear = service.update_series_log(
            self.db,
            self.user,
            log_id,
            UserSeriesLogUpdate(tag_ids=[]),
        )
        self.assertEqual(resp_clear.logs[0].tags, [])

        # Re-add and verify cascade delete on log removal
        service.update_series_log(
            self.db,
            self.user,
            log_id,
            UserSeriesLogUpdate(tag_ids=[t_splatter.id]),
        )
        service.delete_series_log(self.db, self.user, log_id)
        remaining_links = list(self.db.execute(select(TrackerReviewTag)).scalars().all())
        self.assertEqual(remaining_links, [])

    def test_movie_log_tags_crud_listing_and_category_cascade(self) -> None:
        t_coppia = self._create_cat(self.user, "coppia", CategoryGenre.MEDIA_TAG, "#EC4899")
        t_mind = self._create_cat(self.user, "mindfuck", CategoryGenre.MEDIA_TAG, "#3B82F6")

        resp = movie_service.add_movie_log(
            self.db,
            self.user,
            self.movie.tmdb_id,
            UserMovieLogCreate(
                rating=9,
                notes="Cult",
                review_visibility="public",
                tag_ids=[t_coppia.id, t_mind.id],
            ),
        )
        self.assertEqual(len(resp.logs), 1)
        log_id = resp.logs[0].id
        self.assertEqual([t.category_name for t in resp.logs[0].tags], ["coppia", "mindfuck"])

        # list_user_movies returns tags too
        movies = movie_service.list_user_movies(self.db, self.user)
        self.assertEqual(len(movies), 1)
        self.assertEqual([t.id for t in movies[0].logs[0].tags], [t_coppia.id, t_mind.id])

        # Updating movie log notes without tag_ids preserves tags
        updated = movie_service.update_movie_log(
            self.db,
            self.user,
            log_id,
            UserMovieLogUpdate(notes="Cult assoluto"),
        )
        self.assertEqual([t.id for t in updated.logs[0].tags], [t_coppia.id, t_mind.id])

        # Deleting category cascades cleanly without deleting the movie log
        cat_service.delete_category(self.db, self.user, t_coppia.id)
        movies_after = movie_service.list_user_movies(self.db, self.user)
        self.assertEqual(len(movies_after[0].logs), 1)
        self.assertEqual([t.id for t in movies_after[0].logs[0].tags], [t_mind.id])

        # Deleting movie log clears remaining links
        movie_service.delete_movie_log(self.db, self.user, log_id)
        self.assertEqual(list(self.db.execute(select(UserMovieLog)).scalars().all()), [])
        self.assertEqual(list(self.db.execute(select(TrackerReviewTag)).scalars().all()), [])

    def test_friends_review_tags_respect_privacy(self) -> None:
        t_splatter = self._create_cat(self.user, "splatter", CategoryGenre.MEDIA_TAG, "#EF4444")
        t_coppia = self._create_cat(self.user, "coppia", CategoryGenre.MEDIA_TAG, "#EC4899")

        # Series: 1 friends_only log + 1 private log
        series_friends_resp = service.add_series_log(
            self.db,
            self.user,
            self.series.tmdb_id,
            UserSeriesLogCreate(
                rating=8,
                notes="Visibile agli amici",
                review_visibility="friends_only",
                tag_ids=[t_splatter.id],
            ),
        )
        series_private_resp = service.add_series_log(
            self.db,
            self.user,
            self.series.tmdb_id,
            UserSeriesLogCreate(
                rating=7,
                notes="Solo mia",
                review_visibility="private",
                tag_ids=[t_coppia.id],
            ),
        )
        private_series_log_id = min(l.id for l in series_private_resp.logs if l.notes == "Solo mia")
        public_series_log_id = next(l.id for l in series_friends_resp.logs if l.notes == "Visibile agli amici")

        friend_series_logs = repository.get_friends_series_logs(
            self.db, self.friend.id, self.series.tmdb_id
        )
        by_id_series = {entry["id"]: entry for entry in friend_series_logs}
        self.assertEqual([t["category_name"] for t in by_id_series[public_series_log_id]["tags"]], ["splatter"])
        self.assertEqual(by_id_series[private_series_log_id]["tags"], [])
        self.assertIsNone(by_id_series[private_series_log_id]["notes"])

        # Movies: 1 public log + 1 private log
        movie_public_resp = movie_service.add_movie_log(
            self.db,
            self.user,
            self.movie.tmdb_id,
            UserMovieLogCreate(
                rating=9,
                notes="Pubblica",
                review_visibility="public",
                tag_ids=[t_splatter.id],
            ),
        )
        movie_private_resp = movie_service.add_movie_log(
            self.db,
            self.user,
            self.movie.tmdb_id,
            UserMovieLogCreate(
                rating=6,
                notes="Segreta",
                review_visibility="private",
                tag_ids=[t_coppia.id],
            ),
        )
        public_movie_log_id = next(l.id for l in movie_public_resp.logs if l.notes == "Pubblica")
        private_movie_log_id = next(l.id for l in movie_private_resp.logs if l.notes == "Segreta")

        friend_movie_logs = movie_repository.get_friends_movie_logs(
            self.db, self.friend.id, self.movie.tmdb_id
        )
        by_id_movie = {entry["id"]: entry for entry in friend_movie_logs}
        self.assertEqual([t["category_name"] for t in by_id_movie[public_movie_log_id]["tags"]], ["splatter"])
        self.assertEqual(by_id_movie[private_movie_log_id]["tags"], [])
        self.assertIsNone(by_id_movie[private_movie_log_id]["notes"])


if __name__ == "__main__":
    unittest.main()
