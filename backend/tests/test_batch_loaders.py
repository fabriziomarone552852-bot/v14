"""Test unitari e di non-regressione per i caricatori batch (zero N+1)."""
from __future__ import annotations

from datetime import date, datetime, timezone

from sqlalchemy import create_engine, event
from sqlalchemy.orm import sessionmaker

from backend.core.database import Base
from backend.core.models import import_all_models

import_all_models()

from backend.domains.admin import router as admin_router
from backend.domains.events.models import Event
from backend.domains.notifications.hydration import hydrate_interactions_batch
from backend.domains.notifications.models import Interaction
from backend.domains.shopping.models.lists import ShoppingList
from backend.domains.social import service as social_service
from backend.domains.social.models import Friendship
from backend.domains.social.schemas import FriendshipResponse
from backend.domains.tasks.models import Task
from backend.domains.trackers import movie_repository, repository as tv_repo
from backend.domains.trackers.models import (
    TMDBEpisode,
    TMDBMovie,
    TMDBSeries,
    UserEpisodeLog,
    UserMovieLog,
    UserMovieTracking,
    UserSeasonLog,
    UserSeriesLog,
    UserSeriesTracking,
)
from backend.domains.users.models import User


def _make_sqlite_session():
    engine = create_engine("sqlite:///:memory:")
    Base.metadata.create_all(bind=engine)
    Session = sessionmaker(bind=engine)
    return engine, Session()


def test_notifications_batch_hydration_constant_queries():
    engine, db = _make_sqlite_session()
    try:
        alice = User(username="alice", email="alice@test.it", password_hash="x")
        bob = User(username="bob", email="bob@test.it", password_hash="x")
        db.add_all([alice, bob])
        db.flush()

        series = TMDBSeries(tmdb_id=100, title="Dark")
        ep = TMDBEpisode(
            id=501,
            series_tmdb_id=100,
            season_number=2,
            episode_number=4,
            title="I viaggiatori",
        )
        movie = TMDBMovie(tmdb_id=200, title="Interstellar")
        db.add_all([series, ep, movie])
        db.flush()

        s_log = UserSeriesLog(user_id=alice.id, series_tmdb_id=100, rating=9.0, notes="Top")
        ep_log = UserEpisodeLog(user_id=alice.id, episode_id=501, rating=10.0, notes="Wow")
        sea_log = UserSeasonLog(user_id=alice.id, series_tmdb_id=100, season_number=0, rating=8.0)
        m_log = UserMovieLog(user_id=alice.id, movie_tmdb_id=200, rating=9.5)
        task = Task(
            titolo="Pagare bolletta",
            user_id=alice.id,
            data_scadenza=datetime(2026, 12, 20, 10, 0, tzinfo=timezone.utc),
        )
        ev = Event(
            titolo="Cena Natale",
            user_id=alice.id,
            data_inizio=datetime(2026, 12, 24, 20, 0, tzinfo=timezone.utc),
            data_fine=datetime(2026, 12, 24, 23, 0, tzinfo=timezone.utc),
        )
        s_list = ShoppingList(
            owner_id=alice.id,
            visibility_id=1,
            status_id=1,
            name="Spesa Cenone",
            is_completed=False,
        )
        db.add_all([s_log, ep_log, sea_log, m_log, task, ev, s_list])
        db.flush()

        now = datetime.now(timezone.utc)
        interactions = []
        # Creiamo 25 notifiche ripetute su vari tipi per verificare che le query non crescano con N
        for _ in range(5):
            interactions.extend(
                [
                    Interaction(
                        interaction_type="SERIES_REVIEW_COMMENT",
                        author_id=bob.id,
                        recipient_id=alice.id,
                        reference_id=s_log.id,
                        content="Concordo!",
                        created_at=now,
                    ),
                    Interaction(
                        interaction_type="EPISODE_REVIEW_COMMENT",
                        author_id=bob.id,
                        recipient_id=alice.id,
                        reference_id=ep_log.id,
                        content="Puntata pazzesca",
                        created_at=now,
                    ),
                    Interaction(
                        interaction_type="SEASON_REVIEW_MENTION",
                        author_id=bob.id,
                        recipient_id=alice.id,
                        reference_id=sea_log.id,
                        content="@alice",
                        created_at=now,
                    ),
                    Interaction(
                        interaction_type="MOVIE_REVIEW_COMMENT",
                        author_id=bob.id,
                        recipient_id=alice.id,
                        reference_id=m_log.id,
                        content="Capolavoro",
                        created_at=now,
                    ),
                    Interaction(
                        interaction_type="SHOPPING_GROUP_NEW_LIST",
                        author_id=bob.id,
                        recipient_id=alice.id,
                        reference_id=s_list.id,
                        content="Nuova lista",
                        created_at=now,
                    ),
                    Interaction(
                        interaction_type="TASK_REMINDER",
                        recipient_id=alice.id,
                        reference_id=task.id,
                        content="Scadenza",
                        created_at=now,
                    ),
                    Interaction(
                        interaction_type="EVENT_REMINDER",
                        recipient_id=alice.id,
                        reference_id=ev.id,
                        content="Promemoria per il 24/12/2026",
                        created_at=now,
                    ),
                ]
            )
        db.add_all(interactions)
        db.commit()
        db.expire_all()

        loaded = db.query(Interaction).filter(Interaction.recipient_id == alice.id).all()
        assert len(loaded) == 35

        queries = []

        def _count(_conn, _cursor, stmt, *_args):
            queries.append(stmt)

        event.listen(engine, "before_cursor_execute", _count)
        try:
            hydrated = hydrate_interactions_batch(db, loaded)
        finally:
            event.remove(engine, "before_cursor_execute", _count)

        assert len(hydrated) == 35
        # 1 query autori + 7 query per le 7 famiglie presenti = 8 query fisse per 35 notifiche (invece di ~85!)
        assert len(queries) <= 9
        assert hydrated[0].author_name == "bob"
        assert hydrated[0].context_title == "Dark"
        assert hydrated[1].context_title == "S2E4 di Dark"
        assert hydrated[2].context_title == "Episodi Speciali di Dark"
        assert hydrated[3].context_title == "Interstellar"
        assert hydrated[4].context_title == "Spesa Cenone"
        assert hydrated[5].target_date == "2026-12-20"
        assert hydrated[6].target_date == "2026-12-24"
    finally:
        db.close()


def test_friends_reviews_and_social_batch():
    engine, db = _make_sqlite_session()
    try:
        u1 = User(username="marco", email="m@test.it", password_hash="x", is_superuser=True)
        u2 = User(username="giulia", email="g@test.it", password_hash="x")
        u3 = User(username="luca", email="l@test.it", password_hash="x")
        db.add_all([u1, u2, u3])
        db.flush()

        db.add_all(
            [
                Friendship(requester_id=u1.id, addressee_id=u2.id, status="accepted"),
                Friendship(requester_id=u3.id, addressee_id=u1.id, status="accepted"),
            ]
        )

        series = TMDBSeries(tmdb_id=300, title="Severance")
        ep = TMDBEpisode(id=901, series_tmdb_id=300, season_number=1, episode_number=1, title="Pilot")
        movie = TMDBMovie(tmdb_id=400, title="Dune")
        db.add_all([series, ep, movie])
        db.flush()

        db.add_all(
            [
                UserSeriesTracking(user_id=u2.id, series_tmdb_id=300, status="watched"),
                UserSeriesTracking(user_id=u3.id, series_tmdb_id=300, status="watching"),
                UserMovieTracking(user_id=u2.id, movie_tmdb_id=400, status="watched"),
            ]
        )
        s_log = UserSeriesLog(
            user_id=u2.id, series_tmdb_id=300, rating=9.0, notes="Bellissima", review_visibility="friends_only"
        )
        ep_log_vis = UserEpisodeLog(
            user_id=u2.id, episode_id=901, rating=8.5, notes="Ottimo inizio", review_visibility="friends_only"
        )
        ep_log_priv = UserEpisodeLog(
            user_id=u3.id, episode_id=901, rating=7.0, notes="Segreto", review_visibility="private"
        )
        m_log = UserMovieLog(
            user_id=u2.id, movie_tmdb_id=400, rating=9.5, notes="Epico", review_visibility="friends_only"
        )
        db.add_all([s_log, ep_log_vis, ep_log_priv, m_log])
        db.flush()

        now = datetime.now(timezone.utc)
        db.add_all(
            [
                Interaction(
                    interaction_type="SERIES_REVIEW_COMMENT",
                    author_id=u1.id,
                    recipient_id=u2.id,
                    reference_id=s_log.id,
                    content="Vero!",
                    created_at=now,
                ),
                Interaction(
                    interaction_type="EPISODE_REVIEW_COMMENT",
                    author_id=u1.id,
                    recipient_id=u2.id,
                    reference_id=ep_log_vis.id,
                    content="Grande pilot",
                    created_at=now,
                ),
                Interaction(
                    interaction_type="MOVIE_REVIEW_COMMENT",
                    author_id=u1.id,
                    recipient_id=u2.id,
                    reference_id=m_log.id,
                    content="Fotografia assurda",
                    created_at=now,
                ),
            ]
        )
        u1_id = u1.id
        db.commit()
        db.expire_all()

        # 1. Social get_friends + serializzazione Pydantic in 1 sola query SQL
        queries = []

        def _count(_conn, _cursor, stmt, *_args):
            queries.append(stmt)

        event.listen(engine, "before_cursor_execute", _count)
        try:
            friends = [FriendshipResponse.model_validate(f) for f in social_service.get_friends(db, u1_id)]
        finally:
            event.remove(engine, "before_cursor_execute", _count)

        assert len(friends) == 2
        assert len(queries) == 1
        assert friends[0].addressee is not None and friends[0].requester is not None

        # 2. Friends episode logs (verifica fix crash unpack + privacy + commenti batch)
        ep_reviews = tv_repo.get_friends_episode_logs(db, u1.id, 901)
        assert len(ep_reviews) == 2
        by_friend = {r["friend_name"]: r for r in ep_reviews}
        assert by_friend["giulia"]["notes"] == "Ottimo inizio"
        assert len(by_friend["giulia"]["comments"]) == 1
        assert by_friend["luca"]["notes"] is None
        assert by_friend["luca"]["comments"] == []

        # 3. Friends series & movie logs
        s_reviews = tv_repo.get_friends_series_logs(db, u1.id, 300)
        assert len(s_reviews) == 2
        m_reviews = movie_repository.get_friends_movie_logs(db, u1.id, 400)
        assert len(m_reviews) == 1
        assert len(m_reviews[0]["comments"]) == 1

        # 4. Admin list_system_users in 4 query fisse
        db.expire_all()
        queries.clear()
        event.listen(engine, "before_cursor_execute", _count)
        try:
            admin_users = admin_router.list_system_users(db=db, current_user=u1)
        finally:
            event.remove(engine, "before_cursor_execute", _count)
        assert len(admin_users) == 3
        assert len(queries) == 4
    finally:
        db.close()
