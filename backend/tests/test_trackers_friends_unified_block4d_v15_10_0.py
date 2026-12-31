"""
Suite di test obbligatori per il Blocco 4D — Sezione Amici Unificata (Film, Serie TV, Puntate e Libri).

Copre:
1. Film visto 10 volte con 6 voti: una riga, "Visto 10 volte", media sui 6 voti, 10 visioni nel dettaglio + cursore keyset (`0 OFFSET`, `cursor_reset`, `focus_log_id`).
2. Peso uguale nel riquadro AMICI: 1 amico con 10 voti e 1 amico con 1 voto pesano esattamente uguale.
3. Visto senza voto (bug Avengers risolto), solo recensioni private (nessuna data esposta!), miste, recensione che diventa privata, amicizia terminata, rimozione dalla libreria.
4. Serie TV: voti serie separati dalle puntate, visioni complete reali (`MIN` episodi regolari disponibili, ignorando speciali e futuri; in corso -> stato senza inventare visioni), N voti serie, privacy e amicizia.
5. Singole Puntate: N visioni, "Visto nel passato" (`watched_at=None`), piattaforma, commenti, privacy, rimozione serie padre dalla libreria.
6. Libri: riletture su edizioni diverse, abbandoni mai contati come letture, Opere unite `A -> B -> C`, rimozione vecchia rotta `/trackers/books/{work_id}/friends-reviews`.
7. 4 ruoli (proprietario, amico, non amico, SuperUser non amico) + Test Canarino globale su elenco, dettaglio, `focused_log`, cursore, conteggi, notifiche e log.
8. Date in `Europe/Rome` (23:30 UTC -> giorno successivo a Roma).
9. Query SQL costanti `O(1)`: 1 vs 25 amici su tutti e 4 i media, e 1 vs 50 visioni nel dettaglio.
10. Rotte legacy Film, Serie TV e Puntate (`friends-reviews`) 100% invariate nel formato.
"""
from __future__ import annotations

from datetime import date, datetime, timedelta, timezone
import json
import logging
from typing import Callable, Tuple, TypeVar

from fastapi import HTTPException
from fastapi.testclient import TestClient
import pytest
from sqlalchemy import create_engine, event as sa_event
from sqlalchemy.orm import Session, sessionmaker
from sqlalchemy.pool import StaticPool

from backend.core import deps
from backend.core.database import Base
from backend.core.models import import_all_models
from backend.domains.categories.models import CategoryGenre, UserCategory
from backend.domains.notifications import service as notif_service
from backend.domains.notifications.models import Interaction
from backend.domains.social.models import Friendship
from backend.domains.trackers.book_models import UserBookLog, UserBookTracking
from backend.domains.trackers.book_work_models import BookAbandonedAttempt, BookEdition, BookWork
from backend.domains.trackers.friends_section_service import (
    get_friend_section_detail_sync,
    get_friends_section_summary_sync,
)
from backend.domains.trackers.models import (
    TMDBEpisode,
    TMDBMovie,
    TMDBSeries,
    TrackerReviewTag,
    UserEpisodeLog,
    UserMovieLog,
    UserMovieTracking,
    UserSeriesLog,
    UserSeriesTracking,
    UserTVPlatform,
)
from backend.domains.users.models import User
from backend.main import app

import_all_models()
T = TypeVar("T")


@pytest.fixture
def db_session(monkeypatch: pytest.MonkeyPatch):
    import backend.core.database as core_database

    engine = create_engine(
        "sqlite:///:memory:",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    import backend.domains.system_boot.guards as boot_guards

    Base.metadata.create_all(bind=engine)
    SessionTesting = sessionmaker(autocommit=False, autoflush=False, bind=engine)
    monkeypatch.setattr(core_database, "SessionLocal", SessionTesting)
    monkeypatch.setattr(boot_guards, "_cached_ready", True)
    db = SessionTesting()
    try:
        yield db
    finally:
        db.close()
        Base.metadata.drop_all(bind=engine)
        engine.dispose()


def _mk_user(db: Session, username: str, *, is_superuser: bool = False) -> User:
    u = User(
        username=username,
        email=f"{username}@test.local",
        password_hash="x",
        is_superuser=is_superuser,
    )
    db.add(u)
    db.flush()
    return u


def _mk_friends(db: Session, u1: User, u2: User, status: str = "accepted") -> Friendship:
    f = Friendship(requester_id=u1.id, addressee_id=u2.id, status=status)
    db.add(f)
    db.flush()
    return f


def _count_queries(db: Session, fn: Callable[[], T]) -> Tuple[int, T]:
    engine = db.get_bind()
    cnt = 0

    def _before(*_args, **_kwargs):
        nonlocal cnt
        cnt += 1

    sa_event.listen(engine, "before_cursor_execute", _before)
    try:
        res = fn()
    finally:
        sa_event.remove(engine, "before_cursor_execute", _before)
    return cnt, res


def _mk_movie(db: Session, tmdb_id: int, title: str = "Avengers") -> TMDBMovie:
    m = TMDBMovie(tmdb_id=tmdb_id, title=title)
    db.add(m)
    db.flush()
    return m


def _mk_series_with_eps(db: Session, tmdb_id: int, title: str = "Dark") -> Tuple[TMDBSeries, list[TMDBEpisode]]:
    s = TMDBSeries(
        tmdb_id=tmdb_id,
        title=title,
        tmdb_status="Ended",
        first_air_date=date(2020, 1, 1),
    )
    db.add(s)
    db.flush()
    ep_special = TMDBEpisode(
        series_tmdb_id=tmdb_id, season_number=0, episode_number=1, title="Speciale", air_date=date(2020, 1, 1)
    )
    ep1 = TMDBEpisode(
        series_tmdb_id=tmdb_id, season_number=1, episode_number=1, title="Ep 1", air_date=date(2020, 1, 10)
    )
    ep2 = TMDBEpisode(
        series_tmdb_id=tmdb_id, season_number=1, episode_number=2, title="Ep 2", air_date=date(2020, 1, 17)
    )
    ep_future = TMDBEpisode(
        series_tmdb_id=tmdb_id,
        season_number=2,
        episode_number=1,
        title="Futuro",
        air_date=date.today() + timedelta(days=90),
    )
    db.add_all([ep_special, ep1, ep2, ep_future])
    db.flush()
    return s, [ep_special, ep1, ep2, ep_future]


def _mk_work(db: Session, title: str, *, merged_into: int | None = None) -> Tuple[BookWork, BookEdition]:
    w = BookWork(
        canonical_title=title,
        normalized_title=title.lower(),
        authors=["Autore Test"],
        authors_text="Autore Test",
        primary_author_norm="autore test",
        merged_into_work_id=merged_into,
    )
    db.add(w)
    db.flush()
    ed = BookEdition(work_id=w.id, title=title, format="paper", source="manual", page_count=300)
    db.add(ed)
    db.flush()
    return w, ed


def test_block4d_movie_10_watches_6_ratings_equal_weight_and_cursor(db_session: Session):
    """Film visto 10 volte (6 voti), peso uguale 10 vs 1 nel riquadro AMICI, cursore keyset e focus_log_id."""
    viewer = _mk_user(db_session, "viewer_m")
    f_ten = _mk_user(db_session, "mario_10")
    f_one = _mk_user(db_session, "lucia_1")
    f_unrated = _mk_user(db_session, "paolo_novoto")
    for fr in (f_ten, f_one, f_unrated):
        _mk_friends(db_session, viewer, fr)

    movie = _mk_movie(db_session, 24428, "Avengers")
    plat = UserTVPlatform(user_id=f_ten.id, name="Disney+")
    db_session.add(plat)
    db_session.flush()

    db_session.add_all([
        UserMovieTracking(user_id=f_ten.id, movie_tmdb_id=movie.tmdb_id, status="watched"),
        UserMovieTracking(user_id=f_one.id, movie_tmdb_id=movie.tmdb_id, status="watched"),
        UserMovieTracking(user_id=f_unrated.id, movie_tmdb_id=movie.tmdb_id, status="watched"),
    ])

    # Mario: 10 visioni, di cui 6 con voto (10, 10, 8, 8, 9, 6 -> somma 51 / 6 = 8.5 / 2 = 4.25 -> 4,2 o 4,3)
    # Usiamo [10, 8, 8, 9, 9, 6] -> somma 50 / 6 = 8.3333 -> 4.1667 stelle -> "4,2" e half = 4.0!
    ratings_10 = [10.0, None, 8.0, None, 8.0, 9.0, None, 9.0, None, 6.0]
    base_dt = datetime(2026, 6, 1, 12, 0, tzinfo=timezone.utc)
    mario_logs = []
    for idx, r in enumerate(ratings_10):
        lg = UserMovieLog(
            user_id=f_ten.id,
            movie_tmdb_id=movie.tmdb_id,
            rating=r,
            notes=f"Visione {idx + 1}" if r is not None else None,
            review_visibility="friends_only",
            viewing_platform_id=plat.id if idx == 9 else None,
            watched_at=base_dt + timedelta(days=idx),
        )
        db_session.add(lg)
        mario_logs.append(lg)

    # Lucia: 1 visione con voto 6.0 (= 3,0 stelle)
    db_session.add(
        UserMovieLog(
            user_id=f_one.id,
            movie_tmdb_id=movie.tmdb_id,
            rating=6.0,
            notes="Bello",
            review_visibility="public",
            watched_at=base_dt + timedelta(days=2),
        )
    )
    # Paolo: 1 visione SENZA voto né testo (caso Avengers!)
    db_session.add(
        UserMovieLog(
            user_id=f_unrated.id,
            movie_tmdb_id=movie.tmdb_id,
            rating=None,
            notes=None,
            review_visibility="friends_only",
            watched_at=base_dt + timedelta(days=1),
        )
    )
    db_session.commit()

    # Livello 1
    summary = get_friends_section_summary_sync(
        db_session, current_user_id=viewer.id, media_type="movie", target_id=movie.tmdb_id
    )
    assert summary.friends_count == 3
    assert summary.rated_friends_count == 2

    by_id = {f.friend_id: f for f in summary.friends}
    m_item = by_id[f_ten.id]
    assert m_item.activity_count == 10
    assert m_item.activity_label == "Visto 10 volte"
    assert m_item.ratings_count == 6
    assert m_item.average_stars == 4.2
    assert m_item.display_stars == "4,2"
    assert m_item.rounded_half_stars == 4.0

    # Paolo visto senza voto DEVE comparire con None (mai 0!)
    p_item = by_id[f_unrated.id]
    assert p_item.activity_count == 1
    assert p_item.activity_label == "Visto 1 volta"
    assert p_item.ratings_count == 0
    assert p_item.average_rating is None and p_item.average_stars is None and p_item.display_stars is None

    # Riquadro AMICI: media delle medie -> (8.3333 + 6.0) / 2 = 7.1667 / 2 = 3.5833 -> "3,6" (peso uguale!)
    # (Se fosse media piatta di tutti i 7 voti sarebbe (50 + 6)/7/2 = 4.0!)
    assert summary.friends_average_stars == 3.6
    assert summary.friends_display_stars == "3,6"
    assert summary.friends_rounded_half_stars == 3.5

    # Livello 2 con paginazione a cursore (limit=4 -> 4 + 4 + 2 = 10 visioni in ordine decrescente)
    seen_ids = []
    cur = None
    pages = 0
    while True:
        page = get_friend_section_detail_sync(
            db_session,
            current_user_id=viewer.id,
            media_type="movie",
            target_id=movie.tmdb_id,
            friend_id=f_ten.id,
            cursor=cur,
            limit=4,
        )
        assert page.cursor_reset is False
        pages += 1
        seen_ids.extend([it.log_id for it in page.items])
        if not page.has_more:
            assert page.next_cursor is None
            break
        cur = page.next_cursor
    assert pages == 3
    assert len(seen_ids) == 10 and len(set(seen_ids)) == 10
    assert seen_ids[0] == mario_logs[-1].id
    assert seen_ids[-1] == mario_logs[0].id

    # focus_log_id su un log oltre la prima pagina (il più vecchio) -> restituito in focused_log
    p_focus = get_friend_section_detail_sync(
        db_session,
        current_user_id=viewer.id,
        media_type="movie",
        target_id=movie.tmdb_id,
        friend_id=f_ten.id,
        limit=3,
        focus_log_id=mario_logs[0].id,
    )
    assert p_focus.focused_log is not None
    assert p_focus.focused_log.log_id == mario_logs[0].id

    # Cursore alterato -> riparte dalla 1ª pagina con cursor_reset=True
    p_bad = get_friend_section_detail_sync(
        db_session,
        current_user_id=viewer.id,
        media_type="movie",
        target_id=movie.tmdb_id,
        friend_id=f_ten.id,
        cursor="cursore-manomesso",
        limit=4,
    )
    assert p_bad.cursor_reset is True
    assert [it.log_id for it in p_bad.items] == seen_ids[:4]


def test_block4d_privacy_mixed_revocation_unfriend_and_rome_timezone(db_session: Session):
    """Recensioni solo private, miste, divenute private, amicizia terminata, rimozione libreria e Europe/Rome."""
    viewer = _mk_user(db_session, "v_priv")
    f_only_priv = _mk_user(db_session, "only_priv")
    f_mixed = _mk_user(db_session, "mixed_fr")
    fr_rel_priv = _mk_friends(db_session, viewer, f_only_priv)
    _mk_friends(db_session, viewer, f_mixed)

    movie = _mk_movie(db_session, 77701, "Inception")
    plat = UserTVPlatform(user_id=f_only_priv.id, name="CinemaSegreto")
    tag = UserCategory(user_id=f_only_priv.id, category_name="TagSegreto4D", genre=CategoryGenre.MEDIA_TAG)
    db_session.add_all([plat, tag])
    db_session.flush()

    db_session.add_all([
        UserMovieTracking(user_id=f_only_priv.id, movie_tmdb_id=movie.tmdb_id, status="watched"),
        UserMovieTracking(user_id=f_mixed.id, movie_tmdb_id=movie.tmdb_id, status="watched"),
    ])

    priv_log = UserMovieLog(
        user_id=f_only_priv.id,
        movie_tmdb_id=movie.tmdb_id,
        rating=9.0,
        notes="TESTO_PRIVATO_SOLO_MIO_4D",
        review_visibility="private",
        viewing_platform_id=plat.id,
        watched_at=datetime(2026, 8, 10, 18, 0, tzinfo=timezone.utc),
    )
    # 2026-06-15 23:30 UTC == 2026-06-16 01:30 Europe/Rome!
    mixed_pub = UserMovieLog(
        user_id=f_mixed.id,
        movie_tmdb_id=movie.tmdb_id,
        rating=8.0,
        notes="Ottimo film",
        review_visibility="friends_only",
        watched_at=datetime(2026, 6, 15, 23, 30, tzinfo=timezone.utc),
    )
    mixed_priv = UserMovieLog(
        user_id=f_mixed.id,
        movie_tmdb_id=movie.tmdb_id,
        rating=10.0,
        notes="SEGRETO_MISTO_4D",
        review_visibility="private",
        watched_at=datetime(2026, 9, 1, 12, 0, tzinfo=timezone.utc),
    )
    db_session.add_all([priv_log, mixed_pub, mixed_priv])
    db_session.flush()
    db_session.add(TrackerReviewTag(user_id=f_only_priv.id, movie_log_id=priv_log.id, category_id=tag.id))
    db_session.add(
        Interaction(
            recipient_id=f_only_priv.id,
            author_id=viewer.id,
            interaction_type="MOVIE_REVIEW_COMMENT",
            reference_id=priv_log.id,
            content="Commento su privata",
        )
    )
    db_session.commit()

    # Livello 1: solo private -> voto e conteggio visibili, last_visible_activity_date = None!
    s1 = get_friends_section_summary_sync(db_session, current_user_id=viewer.id, media_type="movie", target_id=movie.tmdb_id)
    by_id = {f.friend_id: f for f in s1.friends}
    assert by_id[f_only_priv.id].average_rating == 9.0
    assert by_id[f_only_priv.id].activity_count == 1
    assert by_id[f_only_priv.id].last_visible_activity_date is None

    # Miste: media (8+10)/2=9.0, ma data visibile SOLO della pubblica in Europe/Rome (16 giugno, NON 1 settembre!)
    assert by_id[f_mixed.id].average_rating == 9.0
    assert by_id[f_mixed.id].last_visible_activity_date == date(2026, 6, 16)

    # Livello 2 su solo privata
    d_priv = get_friend_section_detail_sync(
        db_session, current_user_id=viewer.id, media_type="movie", target_id=movie.tmdb_id, friend_id=f_only_priv.id
    )
    assert len(d_priv.items) == 1
    row = d_priv.items[0]
    assert row.is_private is True
    assert row.rating == 9.0 and row.display_stars == "4,5"
    assert row.notes is None and row.display_note == "Recensione privata"
    assert row.activity_date is None and row.activity_year is None
    assert row.platform_name is None and row.tags == [] and row.comments == [] and row.comments_count == 0

    # Livello 2 su miste: data pubblica in Europe/Rome, privata mascherata
    d_mix = get_friend_section_detail_sync(
        db_session, current_user_id=viewer.id, media_type="movie", target_id=movie.tmdb_id, friend_id=f_mixed.id
    )
    pub_e = next(it for it in d_mix.items if it.log_id == mixed_pub.id)
    prv_e = next(it for it in d_mix.items if it.log_id == mixed_priv.id)
    assert pub_e.activity_date == date(2026, 6, 16) and pub_e.notes == "Ottimo film"
    assert prv_e.is_private is True and prv_e.notes is None and prv_e.activity_date is None

    # Recensione pubblica che diventa privata -> scompare subito testo e data visibile!
    mixed_pub.review_visibility = "private"
    db_session.commit()
    s2 = get_friends_section_summary_sync(db_session, current_user_id=viewer.id, media_type="movie", target_id=movie.tmdb_id)
    assert next(f for f in s2.friends if f.friend_id == f_mixed.id).last_visible_activity_date is None
    d_mix2 = get_friend_section_detail_sync(
        db_session, current_user_id=viewer.id, media_type="movie", target_id=movie.tmdb_id, friend_id=f_mixed.id
    )
    assert all(it.is_private and it.notes is None and it.activity_date is None for it in d_mix2.items)

    # Amicizia terminata -> accesso chiuso subito (sparisce da L1, 403 su L2)
    db_session.delete(fr_rel_priv)
    db_session.commit()
    s3 = get_friends_section_summary_sync(db_session, current_user_id=viewer.id, media_type="movie", target_id=movie.tmdb_id)
    assert all(f.friend_id != f_only_priv.id for f in s3.friends)
    with pytest.raises(HTTPException) as exc:
        get_friend_section_detail_sync(
            db_session, current_user_id=viewer.id, media_type="movie", target_id=movie.tmdb_id, friend_id=f_only_priv.id
        )
    assert exc.value.status_code == 403


def test_block4d_series_and_episodes_rules(db_session: Session):
    """Serie TV (voti separati da puntate, visioni complete reali, in corso) e Singole Puntate."""
    viewer = _mk_user(db_session, "v_tv")
    f_rewatch = _mk_user(db_session, "tv_rewatch")
    f_watching = _mk_user(db_session, "tv_watching")
    _mk_friends(db_session, viewer, f_rewatch)
    _mk_friends(db_session, viewer, f_watching)

    series, [ep_spec, ep1, ep2, ep_fut] = _mk_series_with_eps(db_session, 70523, "Dark")
    plat = UserTVPlatform(user_id=f_rewatch.id, name="Netflix")
    db_session.add(plat)
    db_session.flush()

    db_session.add_all([
        UserSeriesTracking(user_id=f_rewatch.id, series_tmdb_id=series.tmdb_id, status="completed"),
        UserSeriesTracking(user_id=f_watching.id, series_tmdb_id=series.tmdb_id, status="watching"),
    ])

    # f_rewatch ha visto ep1 2 volte e ep2 3 volte -> 2 visioni COMPLETE reali (ep_spec e ep_fut ignorati!)
    # Ha dato voto 10 alle puntate, ma alla SERIE ha dato 2 voti: 8.0 e 6.0 -> media serie = 7.0 (3,5 stelle), separata dalle puntate!
    now = datetime(2026, 7, 1, 10, 0, tzinfo=timezone.utc)
    db_session.add_all([
        UserEpisodeLog(user_id=f_rewatch.id, episode_id=ep1.id, rating=10.0, notes="Ep1 prima", viewing_platform_id=plat.id, watched_at=now),
        UserEpisodeLog(user_id=f_rewatch.id, episode_id=ep1.id, rating=10.0, notes="Ep1 nel passato", watched_at=None),
        UserEpisodeLog(user_id=f_rewatch.id, episode_id=ep2.id, rating=10.0, watched_at=now),
        UserEpisodeLog(user_id=f_rewatch.id, episode_id=ep2.id, rating=10.0, watched_at=now + timedelta(days=1)),
        UserEpisodeLog(user_id=f_rewatch.id, episode_id=ep2.id, rating=10.0, watched_at=now + timedelta(days=2)),
        UserSeriesLog(user_id=f_rewatch.id, series_tmdb_id=series.tmdb_id, rating=8.0, notes="Stagione top", watched_at=now),
        UserSeriesLog(user_id=f_rewatch.id, series_tmdb_id=series.tmdb_id, rating=6.0, notes="Privata serie", review_visibility="private", watched_at=now + timedelta(days=5)),
    ])
    # f_watching ha visto solo ep1 (1 volta) e ha 0 voti serie -> in corso, complete_watches=0, nessun voto!
    db_session.add(
        UserEpisodeLog(user_id=f_watching.id, episode_id=ep1.id, rating=None, notes=None, watched_at=now + timedelta(days=1))
    )
    db_session.commit()

    # Serie TV Livello 1
    s_sum = get_friends_section_summary_sync(db_session, current_user_id=viewer.id, media_type="series", target_id=series.tmdb_id)
    assert s_sum.friends_count == 2 and s_sum.rated_friends_count == 1
    by_id = {f.friend_id: f for f in s_sum.friends}
    assert by_id[f_rewatch.id].activity_count == 2
    assert by_id[f_rewatch.id].activity_label == "Vista 2 volte"
    assert by_id[f_rewatch.id].average_rating == 7.0 and by_id[f_rewatch.id].display_stars == "3,5"
    assert by_id[f_rewatch.id].last_visible_activity_date == date(2026, 7, 1)  # ignora log privato del 6 luglio!
    assert by_id[f_watching.id].activity_count == 0
    assert by_id[f_watching.id].activity_label == "In corso"
    assert by_id[f_watching.id].average_rating is None

    # Singola puntata ep1 Livello 1 & 2
    ep_sum = get_friends_section_summary_sync(db_session, current_user_id=viewer.id, media_type="episode", target_id=ep1.id)
    assert ep_sum.friends_count == 2
    ep_by_id = {f.friend_id: f for f in ep_sum.friends}
    assert ep_by_id[f_rewatch.id].activity_count == 2 and ep_by_id[f_rewatch.id].activity_label == "Vista 2 volte"
    assert ep_by_id[f_rewatch.id].average_rating == 10.0 and ep_by_id[f_rewatch.id].display_stars == "5,0"
    assert ep_by_id[f_watching.id].activity_count == 1 and ep_by_id[f_watching.id].average_rating is None

    ep_det = get_friend_section_detail_sync(
        db_session, current_user_id=viewer.id, media_type="episode", target_id=ep1.id, friend_id=f_rewatch.id
    )
    assert len(ep_det.items) == 2
    assert ep_det.items[0].platform_name == "Netflix" and ep_det.items[0].activity_date == date(2026, 7, 1)
    assert ep_det.items[1].activity_date is None and ep_det.items[1].activity_date_precision == "unknown"

    # Serie TV: verifica dettaglio + privacy + amicizia terminata su Serie e Puntata
    s_det = get_friend_section_detail_sync(
        db_session, current_user_id=viewer.id, media_type="series", target_id=series.tmdb_id, friend_id=f_rewatch.id
    )
    assert len(s_det.items) == 2
    s_priv = next(it for it in s_det.items if it.is_private)
    assert s_priv.rating == 6.0 and s_priv.notes is None and s_priv.display_note == "Recensione privata" and s_priv.activity_date is None

    # Puntata: recensione privata mascherata e poi resa privata da pubblica
    ep_priv_log = UserEpisodeLog(
        user_id=f_rewatch.id,
        episode_id=ep2.id,
        rating=8.0,
        notes="SEGRETO_EPISODIO_4D",
        review_visibility="private",
        watched_at=now + timedelta(days=3),
    )
    db_session.add(ep_priv_log)
    db_session.commit()
    ep2_det = get_friend_section_detail_sync(
        db_session, current_user_id=viewer.id, media_type="episode", target_id=ep2.id, friend_id=f_rewatch.id
    )
    ep2_priv_item = next(it for it in ep2_det.items if it.log_id == ep_priv_log.id)
    assert ep2_priv_item.is_private is True and ep2_priv_item.notes is None and ep2_priv_item.activity_date is None and ep2_priv_item.rating == 8.0

    # Rimozione serie dalla libreria dell'amico -> scompare sia dalla Serie sia dalla Puntata
    tr_w = db_session.query(UserSeriesTracking).filter_by(user_id=f_watching.id, series_tmdb_id=series.tmdb_id).one()
    db_session.delete(tr_w)
    db_session.commit()
    assert len(get_friends_section_summary_sync(db_session, current_user_id=viewer.id, media_type="series", target_id=series.tmdb_id).friends) == 1
    assert len(get_friends_section_summary_sync(db_session, current_user_id=viewer.id, media_type="episode", target_id=ep1.id).friends) == 1

    # Fine amicizia su Serie e Puntata -> sparisce subito e 403 sul dettaglio
    fr_rw = db_session.query(Friendship).filter(
        ((Friendship.requester_id == viewer.id) & (Friendship.addressee_id == f_rewatch.id))
        | ((Friendship.requester_id == f_rewatch.id) & (Friendship.addressee_id == viewer.id))
    ).one()
    db_session.delete(fr_rw)
    db_session.commit()
    assert get_friends_section_summary_sync(db_session, current_user_id=viewer.id, media_type="series", target_id=series.tmdb_id).friends == []
    assert get_friends_section_summary_sync(db_session, current_user_id=viewer.id, media_type="episode", target_id=ep1.id).friends == []
    with pytest.raises(HTTPException) as exc_s:
        get_friend_section_detail_sync(db_session, current_user_id=viewer.id, media_type="series", target_id=series.tmdb_id, friend_id=f_rewatch.id)
    assert exc_s.value.status_code == 403
    with pytest.raises(HTTPException) as exc_e:
        get_friend_section_detail_sync(db_session, current_user_id=viewer.id, media_type="episode", target_id=ep1.id, friend_id=f_rewatch.id)
    assert exc_e.value.status_code == 403


def test_block4d_books_rereads_abandoned_editions_merged_and_canary(db_session: Session, caplog):
    """Libri: riletture, edizioni diverse, abbandono mai letto, Opere unite A->B->C, 4 ruoli e test canarino."""
    viewer = _mk_user(db_session, "v_book")
    owner = _mk_user(db_session, "b_owner")
    dropper = _mk_user(db_session, "b_dropper")
    stranger = _mk_user(db_session, "b_stranger")
    admin_nf = _mk_user(db_session, "b_admin_nf", is_superuser=True)
    _mk_friends(db_session, viewer, owner)
    _mk_friends(db_session, viewer, dropper)

    # Catena Opere unite: A -> B -> C
    w_c, ed_c1 = _mk_work(db_session, "Il nome della rosa")
    ed_c2 = BookEdition(work_id=w_c.id, title="The Name of the Rose", format="ebook", source="manual", page_count=512)
    db_session.add(ed_c2)
    db_session.flush()
    w_b, _ = _mk_work(db_session, "Il nome della rosa (B)", merged_into=w_c.id)
    w_a, _ = _mk_work(db_session, "Il nome della rosa (A)", merged_into=w_b.id)

    db_session.add_all([
        UserBookTracking(user_id=owner.id, work_id=w_c.id, edition_id=ed_c2.id, status="read", preferred_format="ebook"),
        UserBookTracking(user_id=dropper.id, work_id=w_c.id, edition_id=ed_c1.id, status="dropped", preferred_format="paper"),
    ])

    canary_priv_review = "CANARY_BOOK_PRIV_REV_4D_999"
    canary_priv_notes = "CANARY_BOOK_PRIV_NOTES_4D_888"
    canary_priv_tag = "CANARY_TAG_PRIV_4D"
    canary_priv_comment = "CANARY_COMMENT_PRIV_4D"

    tag_priv = UserCategory(user_id=owner.id, category_name=canary_priv_tag, genre=CategoryGenre.MEDIA_TAG)
    db_session.add(tag_priv)
    db_session.flush()

    log1 = UserBookLog(
        user_id=owner.id,
        work_id=w_c.id,
        edition_id=ed_c1.id,
        cycle_number=1,
        rating=8.0,
        notes="Prima lettura cartacea",
        private_notes=canary_priv_notes,
        review_visibility="public",
        reading_format="paper",
        finished_date_precision="day",
        finished_rome_date=date(2025, 4, 10),
        finished_year=2025,
    )
    log2 = UserBookLog(
        user_id=owner.id,
        work_id=w_c.id,
        edition_id=ed_c2.id,
        cycle_number=2,
        rating=10.0,
        notes=canary_priv_review,
        private_notes=canary_priv_notes,
        review_visibility="private",
        reading_format="ebook",
        finished_date_precision="day",
        finished_rome_date=date(2026, 9, 20),
        finished_year=2026,
    )
    # Tentativo abbandonato di dropper: MAI contato come lettura!
    db_session.add_all([
        log1,
        log2,
        BookAbandonedAttempt(
            user_id=dropper.id,
            work_id=w_c.id,
            edition_id=ed_c1.id,
            cycle_number=1,
            reading_format="paper",
            dropped_rome_date=date(2026, 5, 1),
            stopped_page=90,
            unlogged_pages=90,
        ),
    ])
    db_session.flush()
    db_session.add(TrackerReviewTag(user_id=owner.id, book_log_id=log2.id, category_id=tag_priv.id))
    db_session.add(
        Interaction(
            recipient_id=owner.id,
            author_id=viewer.id,
            interaction_type="BOOK_REVIEW_COMMENT",
            reference_id=log2.id,
            content=canary_priv_comment,
        )
    )
    db_session.commit()

    with caplog.at_level(logging.DEBUG):
        # Richiesta sull'Opera unita A -> redirect automatico a C!
        b_sum = get_friends_section_summary_sync(
            db_session, current_user_id=viewer.id, media_type="book", target_id=w_a.id
        )
        assert b_sum.target_id == w_c.id and b_sum.redirected_from_target_id == w_a.id
        assert b_sum.friends_count == 2 and b_sum.rated_friends_count == 1
        by_id = {f.friend_id: f for f in b_sum.friends}

        # Owner: 2 letture su edizioni diverse, media (8+10)/2=9.0 -> "4,5", data visibile SOLO della 1ª lettura pubblica!
        assert by_id[owner.id].activity_count == 2 and by_id[owner.id].activity_label == "Letto 2 volte"
        assert by_id[owner.id].average_stars == 4.5 and by_id[owner.id].display_stars == "4,5"
        assert by_id[owner.id].last_visible_activity_date == date(2025, 4, 10)

        # Dropper: abbandono NON conta come letto!
        assert by_id[dropper.id].activity_count == 0
        assert by_id[dropper.id].status == "dropped" and by_id[dropper.id].activity_label == "Abbandonato"
        assert by_id[dropper.id].average_rating is None

        b_det = get_friend_section_detail_sync(
            db_session,
            current_user_id=viewer.id,
            media_type="book",
            target_id=w_a.id,
            friend_id=owner.id,
            limit=1,
            focus_log_id=log2.id,
        )
        assert b_det.target_id == w_c.id and b_det.redirected_from_target_id == w_a.id
        assert b_det.has_more is True and b_det.next_cursor is not None
        # La data 2026-09-20 della privata non deve comparire in chiaro nel cursore cifrato!
        assert "2026-09-20" not in b_det.next_cursor

        b_det_p2 = get_friend_section_detail_sync(
            db_session,
            current_user_id=viewer.id,
            media_type="book",
            target_id=w_a.id,
            friend_id=owner.id,
            cursor=b_det.next_cursor,
            limit=5,
        )

        # Non amico e SuperUser non amico: lista vuota in L1, 403 in L2
        for u_out in (stranger, admin_nf):
            assert get_friends_section_summary_sync(db_session, current_user_id=u_out.id, media_type="book", target_id=w_a.id).friends == []
            with pytest.raises(HTTPException) as exc:
                get_friend_section_detail_sync(db_session, current_user_id=u_out.id, media_type="book", target_id=w_a.id, friend_id=owner.id)
            assert exc.value.status_code == 403

        # Proprietario su se stesso in L2 -> 403
        with pytest.raises(HTTPException) as exc_self:
            get_friend_section_detail_sync(db_session, current_user_id=owner.id, media_type="book", target_id=w_c.id, friend_id=owner.id)
        assert exc_self.value.status_code == 403

        # Test Canarino globale (elenco, dettaglio p1/p2, focused_log, cursore, notifiche e log)
        blob = json.dumps(
            {
                "sum": b_sum.model_dump(mode="json"),
                "det1": b_det.model_dump(mode="json"),
                "det2": b_det_p2.model_dump(mode="json"),
                "viewer_notifs": [n.model_dump(mode="json") for n in notif_service.list_interactions(db_session, viewer)],
                "stranger_notifs": [n.model_dump(mode="json") for n in notif_service.list_interactions(db_session, stranger)],
                "admin_notifs": [n.model_dump(mode="json") for n in notif_service.list_interactions(db_session, admin_nf)],
                "logs": caplog.text,
            },
            ensure_ascii=False,
        )
        for canary in (canary_priv_review, canary_priv_notes, canary_priv_tag, canary_priv_comment, "2026-09-20"):
            assert canary not in blob, f"Canarino o data privata trapelati: {canary}"


def test_block4d_constant_query_count_1_vs_25_friends_and_1_vs_50_views(db_session: Session):
    """Numero di query SQL costante O(1): 1 vs 25 amici su tutti i 4 media, e 1 vs 50 visioni nel dettaglio."""
    viewer = _mk_user(db_session, "q_viewer")
    movie = _mk_movie(db_session, 9001, "Film O1")
    series, [_, ep1, ep2, _] = _mk_series_with_eps(db_session, 9002, "Serie O1")
    work, ed = _mk_work(db_session, "Libro O1")
    now = datetime(2026, 5, 1, 12, 0, tzinfo=timezone.utc)

    def _add_friend_with_all(idx: int) -> User:
        u = _mk_user(db_session, f"q_fr_{idx}")
        _mk_friends(db_session, viewer, u)
        db_session.add_all([
            UserMovieTracking(user_id=u.id, movie_tmdb_id=movie.tmdb_id, status="watched"),
            UserMovieLog(user_id=u.id, movie_tmdb_id=movie.tmdb_id, rating=8.0, notes="ok", watched_at=now),
            UserSeriesTracking(user_id=u.id, series_tmdb_id=series.tmdb_id, status="completed"),
            UserSeriesLog(user_id=u.id, series_tmdb_id=series.tmdb_id, rating=8.0, notes="ok", watched_at=now),
            UserEpisodeLog(user_id=u.id, episode_id=ep1.id, rating=9.0, watched_at=now),
            UserEpisodeLog(user_id=u.id, episode_id=ep2.id, rating=9.0, watched_at=now),
            UserBookTracking(user_id=u.id, work_id=work.id, edition_id=ed.id, status="read"),
            UserBookLog(user_id=u.id, work_id=work.id, edition_id=ed.id, cycle_number=1, rating=8.0, finished_rome_date=date(2026, 5, 1)),
        ])
        db_session.commit()
        return u

    first_fr = _add_friend_with_all(0)

    q1_m, r1_m = _count_queries(db_session, lambda: get_friends_section_summary_sync(db_session, current_user_id=viewer.id, media_type="movie", target_id=movie.tmdb_id))
    q1_s, r1_s = _count_queries(db_session, lambda: get_friends_section_summary_sync(db_session, current_user_id=viewer.id, media_type="series", target_id=series.tmdb_id))
    q1_e, r1_e = _count_queries(db_session, lambda: get_friends_section_summary_sync(db_session, current_user_id=viewer.id, media_type="episode", target_id=ep1.id))
    q1_b, r1_b = _count_queries(db_session, lambda: get_friends_section_summary_sync(db_session, current_user_id=viewer.id, media_type="book", target_id=work.id))
    assert r1_m.friends_count == r1_s.friends_count == r1_e.friends_count == r1_b.friends_count == 1

    q_det_1, d1 = _count_queries(db_session, lambda: get_friend_section_detail_sync(db_session, current_user_id=viewer.id, media_type="movie", target_id=movie.tmdb_id, friend_id=first_fr.id, limit=50))
    assert len(d1.items) == 1

    for i in range(1, 25):
        _add_friend_with_all(i)

    # Aggiunge 49 altre visioni al primo amico -> 50 visioni totali
    for k in range(49):
        db_session.add(UserMovieLog(user_id=first_fr.id, movie_tmdb_id=movie.tmdb_id, rating=7.0, notes=f"v{k}", watched_at=now - timedelta(days=k + 1)))
    db_session.commit()

    q25_m, r25_m = _count_queries(db_session, lambda: get_friends_section_summary_sync(db_session, current_user_id=viewer.id, media_type="movie", target_id=movie.tmdb_id))
    q25_s, r25_s = _count_queries(db_session, lambda: get_friends_section_summary_sync(db_session, current_user_id=viewer.id, media_type="series", target_id=series.tmdb_id))
    q25_e, r25_e = _count_queries(db_session, lambda: get_friends_section_summary_sync(db_session, current_user_id=viewer.id, media_type="episode", target_id=ep1.id))
    q25_b, r25_b = _count_queries(db_session, lambda: get_friends_section_summary_sync(db_session, current_user_id=viewer.id, media_type="book", target_id=work.id))
    assert r25_m.friends_count == r25_s.friends_count == r25_e.friends_count == r25_b.friends_count == 25

    assert q1_m == q25_m, f"Movie query drift: {q1_m} vs {q25_m}"
    assert q1_s == q25_s, f"Series query drift: {q1_s} vs {q25_s}"
    assert q1_e == q25_e, f"Episode query drift: {q1_e} vs {q25_e}"
    assert q1_b == q25_b, f"Book query drift: {q1_b} vs {q25_b}"

    q_det_50, d50 = _count_queries(db_session, lambda: get_friend_section_detail_sync(db_session, current_user_id=viewer.id, media_type="movie", target_id=movie.tmdb_id, friend_id=first_fr.id, limit=50))
    assert len(d50.items) == 50
    assert q_det_1 == q_det_50, f"Detail query drift 1 vs 50: {q_det_1} vs {q_det_50}"


def test_block4d_http_routes_and_legacy_movie_tv_unchanged(db_session: Session):
    """Verifica HTTP: nuove rotte 4D attive, vecchia rotta books rimossa (404), legacy Film/Serie/Puntate invariate."""
    viewer = _mk_user(db_session, "http_v")
    friend = _mk_user(db_session, "http_f")
    _mk_friends(db_session, viewer, friend)

    movie = _mk_movie(db_session, 55501, "Matrix")
    series, [_, ep1, _, _] = _mk_series_with_eps(db_session, 55502, "Severance")
    work, ed = _mk_work(db_session, "Dune")
    now = datetime(2026, 8, 1, 14, 0, tzinfo=timezone.utc)

    db_session.add_all([
        UserMovieTracking(user_id=friend.id, movie_tmdb_id=movie.tmdb_id, status="watched"),
        UserMovieLog(user_id=friend.id, movie_tmdb_id=movie.tmdb_id, rating=9.0, notes="Cult", watched_at=now),
        UserSeriesTracking(user_id=friend.id, series_tmdb_id=series.tmdb_id, status="watching"),
        UserSeriesLog(user_id=friend.id, series_tmdb_id=series.tmdb_id, rating=8.0, notes="Intrigante", watched_at=now),
        UserEpisodeLog(user_id=friend.id, episode_id=ep1.id, rating=9.0, notes="Pilot top", watched_at=now),
        UserBookTracking(user_id=friend.id, work_id=work.id, edition_id=ed.id, status="read"),
        UserBookLog(user_id=friend.id, work_id=work.id, edition_id=ed.id, cycle_number=1, rating=10.0, notes="Capolavoro", finished_rome_date=date(2026, 8, 1)),
    ])
    db_session.commit()

    app.dependency_overrides[deps.get_db] = lambda: db_session
    app.dependency_overrides[deps.get_current_app_user] = lambda: viewer
    try:
        client = TestClient(app)

        # Nuove rotte unificate 4D
        for mt, tid in (("movie", movie.tmdb_id), ("series", series.tmdb_id), ("episode", ep1.id), ("book", work.id)):
            r1 = client.get(f"/trackers/friends/{mt}/{tid}")
            assert r1.status_code == 200, r1.text
            body1 = r1.json()
            assert body1["media_type"] == mt and body1["friends_count"] == 1

            r2 = client.get(f"/trackers/friends/{mt}/{tid}/{friend.id}")
            assert r2.status_code == 200, r2.text
            body2 = r2.json()
            assert body2["friend_id"] == friend.id and len(body2["items"]) == 1

        # Vecchia rotta provvisoria Libri rimossa -> 404
        r_old_book = client.get(f"/trackers/books/{work.id}/friends-reviews")
        assert r_old_book.status_code == 404

        # Rotte legacy Film, Serie TV e Puntate: formato identico a prima!
        rm = client.get(f"/trackers/movies/{movie.tmdb_id}/friends-reviews")
        assert rm.status_code == 200
        jm = rm.json()
        assert isinstance(jm, list) and len(jm) == 1
        assert {"id", "friend_id", "friend_name", "status", "rating", "notes", "review_visibility", "watched_at", "viewing_platform_name", "comments", "tags"}.issubset(jm[0].keys())

        rs = client.get(f"/trackers/series/{series.tmdb_id}/friends-reviews")
        assert rs.status_code == 200
        js = rs.json()
        assert isinstance(js, list) and len(js) == 1
        assert {"id", "friend_id", "friend_name", "status", "rating", "notes", "review_visibility", "updated_at", "comments", "tags"}.issubset(js[0].keys())

        re_ = client.get(f"/trackers/episodes/{ep1.id}/friends-reviews")
        assert re_.status_code == 200
        je = re_.json()
        assert isinstance(je, list) and len(je) == 1
        assert {"id", "friend_id", "friend_name", "rating", "notes", "review_visibility", "watched_at", "comments"}.issubset(je[0].keys())
    finally:
        app.dependency_overrides.clear()


@pytest.mark.parametrize("media_type", ["movie", "series", "episode", "book"])
def test_block4d_private_logs_always_last_non_chronological_cursor_and_focus(db_session: Session, media_type: str):
    """Parte 1 (Blocco 5): righe private sempre in fondo, ordine non cronologico, cursore e focus_log_id su tutti e 4 i tipi."""
    viewer = _mk_user(db_session, f"v_porder_{media_type}")
    friend = _mk_user(db_session, f"f_porder_{media_type}")
    _mk_friends(db_session, viewer, friend)

    base = datetime(2026, 3, 1, 12, 0, tzinfo=timezone.utc)
    priv_ids_chrono: list[int] = []
    vis_ids_expected_desc: list[int] = []

    if media_type == "movie":
        m = _mk_movie(db_session, 88001, "Film Ordine Priv")
        target_id = m.tmdb_id
        db_session.add(UserMovieTracking(user_id=friend.id, movie_tmdb_id=target_id, status="watched"))
        # 5 privati intercalati (anche più recenti dei visibili!) + 2 visibili datati
        for i in range(5):
            lg = UserMovieLog(
                user_id=friend.id, movie_tmdb_id=target_id, rating=7.0 + i * 0.5,
                notes=f"PRIV_M_{i}", review_visibility="private",
                watched_at=base + timedelta(days=20 + i * 3),
            )
            db_session.add(lg); db_session.flush()
            priv_ids_chrono.append(lg.id)
        v_old = UserMovieLog(user_id=friend.id, movie_tmdb_id=target_id, rating=8.0, notes="Vis 1", review_visibility="public", watched_at=base + timedelta(days=5))
        v_new = UserMovieLog(user_id=friend.id, movie_tmdb_id=target_id, rating=9.0, notes="Vis 2", review_visibility="friends_only", watched_at=base + timedelta(days=15))
        db_session.add_all([v_old, v_new]); db_session.flush()
        vis_ids_expected_desc = [v_new.id, v_old.id]
    elif media_type == "series":
        s, _ = _mk_series_with_eps(db_session, 88002, "Serie Ordine Priv")
        target_id = s.tmdb_id
        db_session.add(UserSeriesTracking(user_id=friend.id, series_tmdb_id=target_id, status="watching"))
        for i in range(5):
            lg = UserSeriesLog(
                user_id=friend.id, series_tmdb_id=target_id, rating=6.0 + i * 0.5,
                notes=f"PRIV_S_{i}", review_visibility="private",
                watched_at=base + timedelta(days=25 + i * 2),
            )
            db_session.add(lg); db_session.flush()
            priv_ids_chrono.append(lg.id)
        v_old = UserSeriesLog(user_id=friend.id, series_tmdb_id=target_id, rating=8.0, notes="Vis S1", review_visibility="public", watched_at=base + timedelta(days=4))
        v_new = UserSeriesLog(user_id=friend.id, series_tmdb_id=target_id, rating=9.0, notes="Vis S2", review_visibility="friends_only", watched_at=base + timedelta(days=12))
        db_session.add_all([v_old, v_new]); db_session.flush()
        vis_ids_expected_desc = [v_new.id, v_old.id]
    elif media_type == "episode":
        s, [_, ep1, _, _] = _mk_series_with_eps(db_session, 88003, "Serie Ep Priv")
        target_id = ep1.id
        db_session.add(UserSeriesTracking(user_id=friend.id, series_tmdb_id=s.tmdb_id, status="watching"))
        for i in range(5):
            lg = UserEpisodeLog(
                user_id=friend.id, episode_id=target_id, rating=6.5 + i * 0.5,
                notes=f"PRIV_E_{i}", review_visibility="private",
                watched_at=base + timedelta(days=30 + i * 2),
            )
            db_session.add(lg); db_session.flush()
            priv_ids_chrono.append(lg.id)
        v_undated = UserEpisodeLog(user_id=friend.id, episode_id=target_id, rating=7.0, notes="Nel passato", review_visibility="friends_only", watched_at=None)
        v_old = UserEpisodeLog(user_id=friend.id, episode_id=target_id, rating=8.0, notes="Vis E1", review_visibility="public", watched_at=base + timedelta(days=3))
        v_new = UserEpisodeLog(user_id=friend.id, episode_id=target_id, rating=9.0, notes="Vis E2", review_visibility="friends_only", watched_at=base + timedelta(days=10))
        db_session.add_all([v_undated, v_old, v_new]); db_session.flush()
        vis_ids_expected_desc = [v_new.id, v_old.id, v_undated.id]
    else:
        w, ed = _mk_work(db_session, "Libro Ordine Priv")
        target_id = w.id
        db_session.add(UserBookTracking(user_id=friend.id, work_id=target_id, edition_id=ed.id, status="read"))
        for i in range(5):
            lg = UserBookLog(
                user_id=friend.id, work_id=target_id, edition_id=ed.id, cycle_number=i + 1,
                rating=7.0 + i * 0.5, notes=f"PRIV_B_{i}", review_visibility="private",
                finished_date_precision="day", finished_rome_date=date(2026, 6, 1 + i * 3), finished_year=2026,
            )
            db_session.add(lg); db_session.flush()
            priv_ids_chrono.append(lg.id)
        v_unk = UserBookLog(
            user_id=friend.id, work_id=target_id, edition_id=ed.id, cycle_number=6,
            rating=7.5, notes="Data ignota", review_visibility="friends_only",
            finished_date_precision="unknown", finished_rome_date=None, finished_year=None,
        )
        v_old = UserBookLog(
            user_id=friend.id, work_id=target_id, edition_id=ed.id, cycle_number=7,
            rating=8.0, notes="Vis B1", review_visibility="public",
            finished_date_precision="day", finished_rome_date=date(2026, 4, 1), finished_year=2026,
        )
        v_new = UserBookLog(
            user_id=friend.id, work_id=target_id, edition_id=ed.id, cycle_number=8,
            rating=9.0, notes="Vis B2", review_visibility="friends_only",
            finished_date_precision="day", finished_rome_date=date(2026, 5, 1), finished_year=2026,
        )
        db_session.add_all([v_unk, v_old, v_new]); db_session.flush()
        vis_ids_expected_desc = [v_new.id, v_old.id, v_unk.id]

    db_session.commit()

    # 1) Paginazione a cursore limit=2 attraverso visibili datati -> visibili non datati -> privati
    collected = []
    cur = None
    while True:
        page = get_friend_section_detail_sync(
            db_session,
            current_user_id=viewer.id,
            media_type=media_type,  # type: ignore[arg-type]
            target_id=target_id,
            friend_id=friend.id,
            cursor=cur,
            limit=2,
        )
        assert page.cursor_reset is False
        collected.extend(page.items)
        if not page.has_more:
            assert page.next_cursor is None
            break
        cur = page.next_cursor

    expected_total = len(vis_ids_expected_desc) + len(priv_ids_chrono)
    collected_ids = [it.log_id for it in collected]
    assert len(collected_ids) == expected_total and len(set(collected_ids)) == expected_total

    # 2) Visibili PRIMA (nell'ordine atteso), TUTTI i privati in fondo senza data né ordine cronologico!
    vis_slice = collected[: len(vis_ids_expected_desc)]
    priv_slice = collected[len(vis_ids_expected_desc) :]
    assert [it.log_id for it in vis_slice] == vis_ids_expected_desc
    assert all(not it.is_private for it in vis_slice)
    assert all(it.is_private and it.activity_date is None and it.notes is None for it in priv_slice)

    priv_returned_ids = [it.log_id for it in priv_slice]
    assert set(priv_returned_ids) == set(priv_ids_chrono)
    assert priv_returned_ids != priv_ids_chrono
    assert priv_returned_ids != list(reversed(priv_ids_chrono))

    # 3) focus_log_id su un log privato in fondo (fuori dalla 1ª pagina) funziona senza esporre dati
    last_priv_id = priv_returned_ids[-1]
    p_focus = get_friend_section_detail_sync(
        db_session,
        current_user_id=viewer.id,
        media_type=media_type,  # type: ignore[arg-type]
        target_id=target_id,
        friend_id=friend.id,
        limit=2,
        focus_log_id=last_priv_id,
    )
    assert p_focus.focused_log is not None
    assert p_focus.focused_log.log_id == last_priv_id
    assert p_focus.focused_log.is_private is True
    assert p_focus.focused_log.activity_date is None and p_focus.focused_log.notes is None
