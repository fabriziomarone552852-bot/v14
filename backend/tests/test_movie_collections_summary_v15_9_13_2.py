"""
Test unitari e di integrazione per `GET /trackers/movies/collections-summary` (`v15.9.13.2`).

Verifica:
1. Caricamento batch `O(1)` delle saghe dell'utente senza raffiche `N x /extras`.
2. Persistenza a doppio livello (RAM + chiave `tmdb_cache:movie_collections_parts_v1` in `config`)
   con sopravvivenza al riavvio del container (0 chiamate TMDB a cache calda).
3. Fallback anti-500 e rispetto del budget temporale quando TMDB è lento o irraggiungibile.
"""
from __future__ import annotations

import asyncio
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional

import pytest
from sqlalchemy import create_engine, select
from sqlalchemy.orm import sessionmaker

from backend.core.database import Base
from backend.domains.config.models import Config
from backend.domains.trackers.models import TMDBMovie, UserMovieTracking
from backend.domains.trackers.movie_collections_service import (
    COLLECTIONS_CACHE_CFG_KEY,
    COLLECTIONS_CACHE_TTL_SECONDS,
    clear_movie_collections_ram_cache,
    get_user_movie_collections_summary,
)
from backend.domains.users.models import User


@pytest.fixture()
def sqlite_session_factory(tmp_path):
    import backend.main  # noqa: F401 - registra tutti i modelli SQLAlchemy

    db_file = tmp_path / "collections_v15_9_13_2.sqlite"
    engine = create_engine(
        f"sqlite:///{db_file}",
        connect_args={"check_same_thread": False},
    )
    Base.metadata.create_all(bind=engine)
    factory = sessionmaker(autocommit=False, autoflush=False, bind=engine)

    db = factory()
    try:
        user = User(
            id=42,
            username="fap_test",
            email="fap_test@example.com",
            password_hash="***",
        )
        db.add(user)
        # 2 film appartenenti alla stessa saga (Il Signore degli Anelli, id=119) + 1 di Harry Potter (id=1241) + 1 senza saga
        db.add_all(
            [
                TMDBMovie(tmdb_id=120, title="La Compagnia dell'Anello", collection_id=119, collection_name="LOTR"),
                TMDBMovie(tmdb_id=121, title="Le Due Torri", collection_id=119, collection_name="LOTR"),
                TMDBMovie(tmdb_id=671, title="Harry Potter 1", collection_id=1241, collection_name="Harry Potter"),
                TMDBMovie(tmdb_id=550, title="Fight Club", collection_id=None, collection_name=None),
            ]
        )
        now = datetime.now(timezone.utc)
        db.add_all(
            [
                UserMovieTracking(user_id=42, movie_tmdb_id=120, status="watched", added_at=now),
                UserMovieTracking(user_id=42, movie_tmdb_id=121, status="watched", added_at=now),
                UserMovieTracking(user_id=42, movie_tmdb_id=671, status="to_watch", added_at=now),
                UserMovieTracking(user_id=42, movie_tmdb_id=550, status="watched", added_at=now),
            ]
        )
        db.commit()
    finally:
        db.close()

    clear_movie_collections_ram_cache()
    yield factory
    clear_movie_collections_ram_cache()
    engine.dispose()


def test_collections_summary_caches_in_ram_and_config_across_restart(sqlite_session_factory):
    fetched_calls: List[int] = []

    async def fake_fetcher(coll_id: int) -> Optional[Dict[str, Any]]:
        fetched_calls.append(coll_id)
        if coll_id == 119:
            return {"part_ids": [120, 121, 122], "poster_path": "/lotr.jpg"}
        if coll_id == 1241:
            return {"part_ids": [671, 672, 673, 674, 675, 767, 12444, 12445], "poster_path": "/hp.jpg"}
        return None

    # 1) Prima chiamata a freddo: deduplica collection_id=119 e interroga TMDB 1 sola volta per saga (2 saghe totali)
    res1 = asyncio.run(
        get_user_movie_collections_summary(
            42,
            session_factory=sqlite_session_factory,
            single_fetcher=fake_fetcher,
            now_epoch=1_700_000_000.0,
        )
    )
    assert sorted(fetched_calls) == [119, 1241]
    assert res1["119"].part_ids == [120, 121, 122]
    assert res1["119"].poster_path == "/lotr.jpg"
    assert len(res1["1241"].part_ids) == 8

    # Verifica scrittura persistente in tabella `config`
    db = sqlite_session_factory()
    try:
        saved = db.execute(
            select(Config.value).where(Config.key == COLLECTIONS_CACHE_CFG_KEY)
        ).scalar_one_or_none()
        assert saved is not None
        assert '"119"' in saved
        assert '"1241"' in saved
    finally:
        db.close()

    # 2) Simulazione riavvio container backend (RAM svuotata): 0 chiamate TMDB, idratato da `config`!
    clear_movie_collections_ram_cache()
    fetched_calls.clear()

    res2 = asyncio.run(
        get_user_movie_collections_summary(
            42,
            session_factory=sqlite_session_factory,
            single_fetcher=fake_fetcher,
            now_epoch=1_700_000_000.0 + 3600.0,
        )
    )
    assert fetched_calls == []
    assert res2["119"].part_ids == [120, 121, 122]
    assert res2["1241"].poster_path == "/hp.jpg"

    # 3) Dopo la scadenza dei 7 giorni, se TMDB fallisce/va in timeout restituisce comunque la copia stale senza 500!
    async def failing_fetcher(_coll_id: int) -> Optional[Dict[str, Any]]:
        raise RuntimeError("TMDB offline")

    res3 = asyncio.run(
        get_user_movie_collections_summary(
            42,
            session_factory=sqlite_session_factory,
            single_fetcher=failing_fetcher,
            now_epoch=1_700_000_000.0 + COLLECTIONS_CACHE_TTL_SECONDS + 100.0,
        )
    )
    assert res3["119"].part_ids == [120, 121, 122]
    assert len(res3["1241"].part_ids) == 8


def test_collections_summary_respects_time_budget_on_slow_tmdb(sqlite_session_factory):
    async def slow_and_fast_fetcher(coll_id: int) -> Optional[Dict[str, Any]]:
        if coll_id == 119:
            return {"part_ids": [120, 121, 122], "poster_path": "/lotr.jpg"}
        # 1241 si blocca oltre il budget
        await asyncio.sleep(5.0)
        return {"part_ids": [671], "poster_path": "/hp.jpg"}

    t0 = asyncio.run(_measure_budget_call(sqlite_session_factory, slow_and_fast_fetcher))
    elapsed_s, res = t0
    # Il budget di 0.15s interrompe l'attesa senza lanciare eccezioni e restituisce subito le saghe già pronte
    assert elapsed_s < 1.0
    assert "119" in res
    assert res["119"].part_ids == [120, 121, 122]


async def _measure_budget_call(factory, fetcher):
    loop = asyncio.get_running_loop()
    start = loop.time()
    res = await get_user_movie_collections_summary(
        42,
        session_factory=factory,
        single_fetcher=fetcher,
        budget_seconds=0.15,
    )
    return loop.time() - start, res
