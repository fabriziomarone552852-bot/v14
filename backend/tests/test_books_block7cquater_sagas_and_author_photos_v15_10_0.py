"""Test Blocco 7C-QUATER: regola unica totale saghe, fix external_saga_key e warm foto autori."""
from __future__ import annotations

import asyncio
from datetime import date
from decimal import Decimal
import json

import pytest
from sqlalchemy import event

from backend.core.external_cache import make_storage_key, now_utc, write_db_cache_entry_sync
from backend.domains.trackers import book_author_photo_warm_service as photo_warm_service
from backend.domains.trackers import book_saga_auto_link_service as autolink_service
from backend.domains.trackers.book_models import UserBookLog, UserBookTracking
from backend.domains.trackers.book_saga_full_helpers import SAGA_VOLUMES_CACHE_NS
from backend.domains.trackers.book_saga_full_rules import compute_saga_main_progress
from backend.domains.trackers.book_saga_full_schemas import BookSagaFullVolumeItem
from backend.domains.trackers.book_saga_full_service import _build_full_saga_from_wikidata
from backend.domains.trackers.book_saga_models import BookSaga, BookWorkSaga
from backend.domains.trackers.book_saga_suggestion_service import SAGA_SUGGESTION_CACHE_NAMESPACE
from backend.domains.trackers.book_stats_authors_sagas_service import (
    get_book_authors_sagas_stats_sync,
)
from backend.domains.trackers.book_work_models import BookEdition, BookWork
from backend.domains.users.models import User


def _seed_user(db, username: str = "u_7cq") -> User:
    u = User(username=username, email=f"{username}@example.com", password_hash="x")
    db.add(u)
    db.commit()
    db.refresh(u)
    return u


def _seed_book(
    db,
    user_id: int,
    *,
    title: str,
    author: str,
    status: str = "read",
    finished_day: date | None = date(2026, 6, 10),
    orig_title: str | None = None,
) -> BookWork:
    w = BookWork(
        canonical_title=title,
        original_title=orig_title,
        normalized_title=title.lower(),
        authors=[author],
        authors_text=author,
        primary_author_norm=author.lower(),
        first_published_year=2000,
    )
    db.add(w)
    db.flush()
    ed = BookEdition(work_id=w.id, title=title, format="paper", language="it", page_count=300, source="apple_books")
    db.add(ed)
    db.flush()
    db.add(UserBookTracking(user_id=user_id, work_id=w.id, edition_id=ed.id, status=status))
    if status == "read":
        db.add(
            UserBookLog(
                user_id=user_id,
                work_id=w.id,
                edition_id=ed.id,
                cycle_number=1,
                reading_format="paper",
                finished_date_precision="day" if finished_day else "unknown",
                finished_rome_date=finished_day,
                finished_year=finished_day.year if finished_day else None,
            )
        )
    db.commit()
    db.refresh(w)
    return w


def test_unified_saga_main_progress_same_total_between_detail_and_stats(sqlite_isolated_session):
    """La stessa regola server produce lo stesso totale (2/7) sia nella scheda sia nelle statistiche."""
    db = sqlite_isolated_session
    u = _seed_user(db, "u_hp_unified")
    w1 = _seed_book(db, u.id, title="Saga Alpha Vol 1", author="Autore Saga", status="read", finished_day=date(2026, 3, 1))
    w2 = _seed_book(db, u.id, title="Saga Alpha Vol 2", author="Autore Saga", status="to_read")
    w3 = _seed_book(db, u.id, title="Saga Alpha Vol 3", author="Autore Saga", status="read", finished_day=date(2026, 4, 1))

    # Saga in DB SENZA external_saga_key (esatto caso Harry Potter prima del fix)
    saga = BookSaga(name="Saga Alpha", normalized_name="saga alpha", source="wikidata", external_saga_key=None)
    db.add(saga)
    db.flush()
    db.add_all(
        [
            BookWorkSaga(saga_id=saga.id, work_id=w1.id, position=Decimal("1")),
            BookWorkSaga(saga_id=saga.id, work_id=w2.id, position=Decimal("2")),
            BookWorkSaga(saga_id=saga.id, work_id=w3.id, position=Decimal("3")),
        ]
    )
    db.commit()

    # Cache Wikidata suggerimento + 7 volumi principali + 1 prologo (0.5) + 1 futuro
    now = now_utc()
    write_db_cache_entry_sync(
        db,
        SAGA_SUGGESTION_CACHE_NAMESPACE,
        "w:saga alpha vol 1|autore saga",
        {
            "found": True,
            "certain": True,
            "order_consistent": True,
            "saga_qid": "Q999001",
            "saga_name": "Saga Alpha",
            "aliases": ["Saga Alpha"],
        },
        cached_at=now,
    )
    raw_vols = [
        {"qid": f"Q100{i}", "it_label": f"Saga Alpha Vol {i}", "en_label": f"Saga Alpha Vol {i}", "ord": float(i), "pub_year": 1996 + i, "is_novel": True, "authors": ["Autore Saga"], "is_story_collection": False}
        for i in range(1, 8)
    ] + [
        {"qid": "Q1099", "it_label": "Prologo Alpha", "en_label": "Alpha Prequel", "ord": 0.5, "pub_year": 2008, "is_novel": False, "authors": ["Autore Saga"], "is_story_collection": False},
        {"qid": "Q1100", "it_label": "Saga Alpha Vol 8", "en_label": "Saga Alpha Vol 8", "ord": 8.0, "pub_year": 2035, "pub_date": "2035-01-01", "is_novel": True, "authors": ["Autore Saga"], "is_story_collection": False},
    ]
    write_db_cache_entry_sync(
        db,
        SAGA_VOLUMES_CACHE_NS,
        "qid:Q999001",
        {"volumes": raw_vols, "order_consistent": True},
        cached_at=now,
    )

    # Conta le query SQL durante l'apertura delle statistiche (deve restare O(1) <= 7 SELECT, 0 HTTP)
    uid = u.id
    select_count = 0

    def _on_exec(conn, cursor, statement, params, context, executemany):
        nonlocal select_count
        if statement.lstrip().upper().startswith("SELECT"):
            select_count += 1

    event.listen(db.bind, "before_cursor_execute", _on_exec)
    try:
        stats = get_book_authors_sagas_stats_sync(db, user_id=uid)
    finally:
        event.remove(db.bind, "before_cursor_execute", _on_exec)

    assert select_count <= 7
    assert len(stats.in_progress_sagas) == 1
    s = stats.in_progress_sagas[0]
    assert s.total_reliable is True
    assert s.read_volumes == 2
    assert s.total_volumes == 7
    assert s.percentage == pytest.approx(28.6, abs=0.1)
    assert s.next_volume_position == "2"
    assert s.next_volume_title == "Saga Alpha Vol 2"

    # Verifica identico totale nella scheda libro tramite `_build_full_saga_from_wikidata`
    detail_saga = _build_full_saga_from_wikidata(
        saga_id=saga.id,
        saga_qid="Q999001",
        saga_name="Saga Alpha",
        source_url=None,
        raw_volumes=raw_vols,
        order_consistent=True,
        enrich_candidates=[],
        db_volumes=[
            {"work_id": w1.id, "title": w1.canonical_title, "original_title": None, "authors": ["Autore Saga"], "position": "1", "published_year": 1997},
            {"work_id": w2.id, "title": w2.canonical_title, "original_title": None, "authors": ["Autore Saga"], "position": "2", "published_year": 1998},
            {"work_id": w3.id, "title": w3.canonical_title, "original_title": None, "authors": ["Autore Saga"], "position": "3", "published_year": 1999},
        ],
        user_books=[
            {"work_id": w1.id, "title": w1.canonical_title, "original_title": None, "authors": ["Autore Saga"], "status": "read", "is_read": True, "is_reading": False, "is_abandoned": False},
            {"work_id": w2.id, "title": w2.canonical_title, "original_title": None, "authors": ["Autore Saga"], "status": "to_read", "is_read": False, "is_reading": False, "is_abandoned": False},
            {"work_id": w3.id, "title": w3.canonical_title, "original_title": None, "authors": ["Autore Saga"], "status": "read", "is_read": True, "is_reading": False, "is_abandoned": False},
        ],
        current_work_id=w1.id,
        current_title=w1.canonical_title,
        author_hint="Autore Saga",
    )
    assert detail_saga.total_reliable is True
    assert detail_saga.total_volumes == s.total_volumes == 7
    assert detail_saga.read_count == s.read_volumes == 2


def test_incomplete_local_only_saga_stays_unreliable_without_bar():
    """Senza fonte affidabile e senza total_planned_volumes resta `total_reliable=False` ("N letti")."""
    vols = [
        BookSagaFullVolumeItem(item_key="work:1", work_id=1, title="Libro 1", position="1", is_read=True),
        BookSagaFullVolumeItem(item_key="work:2", work_id=2, title="Libro 2", position="2", is_read=False),
    ]
    prog = compute_saga_main_progress(vols, has_reliable_source=False, planned_total=None)
    assert prog["total_reliable"] is False
    assert prog["total_volumes"] is None
    assert prog["percentage"] is None
    assert prog["read_count"] == 1
    assert prog["next_volume"].title == "Libro 2"


def test_autolink_saves_and_backfills_external_saga_key(sqlite_isolated_session):
    """`_apply_auto_link_saga_sync` salva `external_saga_key` su nuove saghe e fa backfill su quelle esistenti."""
    db = sqlite_isolated_session
    u = _seed_user(db, "u_ext_key")
    w1 = _seed_book(db, u.id, title="Cronaca 1", author="Scrittore Uno")
    w2 = _seed_book(db, u.id, title="Cronaca 2", author="Scrittore Uno")

    sid1 = autolink_service._apply_auto_link_saga_sync(
        db, work_id=w1.id, saga_name="Cronache Nuove", saga_qid="Q555111", aliases=[], position="1"
    )
    assert sid1 is not None
    saga1 = db.get(BookSaga, sid1)
    assert saga1 is not None and saga1.external_saga_key == "wikidata:Q555111"

    # Simula una saga legacy con external_saga_key=None e verifica backfill al collegamento di w2
    saga1.external_saga_key = None
    db.commit()
    sid2 = autolink_service._apply_auto_link_saga_sync(
        db, work_id=w2.id, saga_name="Cronache Nuove", saga_qid="Q555111", aliases=[], position="2"
    )
    assert sid2 == sid1
    db.refresh(saga1)
    assert saga1.external_saga_key == "wikidata:Q555111"


def test_background_author_photo_warm_certain_vs_uncertain_and_gradual_limit(sqlite_isolated_session, monkeypatch):
    """
    Il warm foto autore:
    - salva la foto solo con `identity_certain=True` e la rende visibile in "Autori e saghe" con 0 HTTP;
    - lascia `photo_url=None` (iniziali) se l'identità è incerta (`identity_certain=False`);
    - rispetta il limite graduale (`limit=2`) dando precedenza ai libri finiti.
    """
    db = sqlite_isolated_session
    photo_warm_service.reset_author_photo_warm_runtime_state()
    u = _seed_user(db, "u_photo_warm")
    _seed_book(db, u.id, title="Libro Certo", author="J. K. Rowling", status="read", finished_day=date(2026, 5, 1))
    _seed_book(db, u.id, title="Libro Omonimo", author="John Smith", status="read", finished_day=date(2026, 5, 2))
    _seed_book(db, u.id, title="Libro Terzo", author="Terzo Autore", status="to_read")

    calls: list[str] = []

    async def _fake_fetch(*, author_name: str, book_title=None, book_original_title=None):
        calls.append(author_name)
        if "Rowling" in author_name:
            return {
                "identity_certain": True,
                "wikidata_qid": "Q34660",
                "display_name": "J. K. Rowling",
                "photo_url": "https://commons.wikimedia.org/wiki/Special:FilePath/JKRowling.jpg?width=320",
            }
        return {"identity_certain": False, "ambiguous": True, "sources": []}

    monkeypatch.setattr(photo_warm_service, "get_wikimedia_user_agent", lambda: "VitaApp/15.10 (test)")
    monkeypatch.setattr(photo_warm_service, "fetch_wikidata_and_wikipedia_author", _fake_fetch)

    warmed = asyncio.run(
        photo_warm_service.warm_gradual_library_author_photos(u.id, limit=2, db=db, use_persistent_db=True)
    )
    # Massimo 2 autori recuperati per passaggio (e precedenza ai 2 letti, non a "Terzo Autore")
    assert warmed == 2
    assert len(calls) == 2
    assert "Terzo Autore" not in calls

    # Un secondo passaggio immediato sui 2 già gestiti NON richiama Wikidata per loro, ma recupera il 3°
    warmed_2 = asyncio.run(
        photo_warm_service.warm_gradual_library_author_photos(u.id, limit=2, db=db, use_persistent_db=True)
    )
    assert warmed_2 == 1
    assert calls[-1] == "Terzo Autore"

    # Apertura statistiche "Autori e saghe": ZERO chiamate HTTP esterne!
    def _forbid_fetch(**kwargs):
        raise AssertionError("Nessuna chiamata esterna consentita durante le statistiche!")

    monkeypatch.setattr(photo_warm_service, "fetch_wikidata_and_wikipedia_author", _forbid_fetch)
    stats = get_book_authors_sagas_stats_sync(db, user_id=u.id)
    by_name = {a.display_name: a for a in stats.authors}
    assert by_name["J. K. Rowling"].photo_url == "https://commons.wikimedia.org/wiki/Special:FilePath/JKRowling.jpg?width=320"
    assert by_name["John Smith"].photo_url is None
