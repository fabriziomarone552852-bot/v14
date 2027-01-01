"""
Test automatici Blocco 7B-3 (`v15.10.0`):
- Parte 1: propagazione pagine/editore SOLO fra record con stesso ISBN-13 (mai da edizione diversa)
  e priorità edizione italiana con pagine.
- Parte 2: saghe automatiche (`saga_auto_link_blocked`), check ordine di pubblicazione ("Fondazione"
  vs "Harry Potter"), blocco permanente Admin + riattivazione manuale (`403` non-Admin), protezione
  Opere già collegate a mano, Wikidata spento, 2 aggiunte concorrenti su PG17 (`test-smart`) con
  pulizia completa dei soli dati temporanei, e backup/ripristino con la nuova colonna.
- Parte 3 & 4: `BookDetail` con `comments` batch e `average_rating` solo da fonti consentite (mai Google),
  svuotamento recensione senza eliminare lettura, `locate-log/{log_id}` sui 4 media, `reviews_label`
  distinta da `activity_label` sulle Serie TV, 4 ruoli e canarino `0` leak.
"""
from __future__ import annotations

import asyncio
from datetime import date, datetime, timezone
from pathlib import Path
from typing import List
from unittest.mock import patch
import uuid

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, delete, func, select
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from backend.core import backup_manager
from backend.core.database import Base, SessionLocal
from backend.core.deps import create_access_token
from backend.domains.notifications.models import Interaction
from backend.domains.social.models import Friendship
from backend.domains.trackers import book_detail_service, book_saga_auto_link_service
from backend.domains.trackers import book_saga_mutations, book_saga_suggestion_service
from backend.domains.trackers import friends_section_locate_service, friends_section_service
from backend.domains.trackers.book_logs_write_service import update_book_log_sync
from backend.domains.trackers.book_models import UserBookLog, UserBookTracking
from backend.domains.trackers.book_progress_schemas import BookLogUpdateRequest
from backend.domains.trackers.book_saga_models import BookSaga, BookWorkSaga
from backend.domains.trackers.book_saga_order_check import (
    is_saga_position_consistent_with_publication_order,
)
from backend.domains.trackers.book_schemas import BookSearchResult
from backend.domains.trackers.book_search_grouping import build_visual_groups_payload
from backend.domains.trackers.book_social_schemas import BookSagaLinkWorkRequest
from backend.domains.trackers.book_work_models import BookEdition, BookWork
from backend.domains.trackers.models import (
    TMDBEpisode,
    TMDBMovie,
    TMDBSeries,
    UserEpisodeLog,
    UserMovieLog,
    UserMovieTracking,
    UserSeriesLog,
    UserSeriesTracking,
)
from backend.domains.users.models import User
from backend.main import app


def _make_user(db, prefix: str, *, is_superuser: bool = False) -> User:
    u = User(
        username=f"{prefix}_{uuid.uuid4().hex[:8]}",
        email=f"{prefix}_{uuid.uuid4().hex[:8]}@example.test",
        password_hash="h",
        is_superuser=is_superuser,
        must_change_password=False,
    )
    db.add(u)
    db.flush()
    return u


def _make_friends(db, u1: User, u2: User) -> Friendship:
    f = Friendship(requester_id=u1.id, addressee_id=u2.id, status="accepted")
    db.add(f)
    db.flush()
    return f


# ============================================================================
# PARTE 1: PAGINE MANCANTI & PROPAGAZIONE SOLO STESSO ISBN
# ============================================================================

def test_part1_same_isbn_propagates_pages_never_across_different_editions():
    # Caso 1: Harry Potter (vita_catalog IT senza pagine + Google IT CON pagine, + stesso ISBN)
    vita_no_pages = BookSearchResult(
        external_id="vita:100",
        source="vita_catalog",
        title="Harry Potter e la pietra filosofale",
        authors=["J. K. Rowling"],
        language="it",
        format="ebook",
        page_count=None,
        isbn_13="9781781106198",
        existing_work_id=100,
    )
    google_with_pages = BookSearchResult(
        external_id="gb:hp1",
        source="google_books",
        title="Harry Potter e la pietra filosofale",
        authors=["J. K. Rowling"],
        language="it",
        format="paper",
        page_count=300,
        publisher="Salani",
        isbn_13="9788893817028",
    )
    apple_same_isbn = BookSearchResult(
        external_id="ap:hp2",
        source="apple_books",
        title="Harry Potter e la pietra filosofale",
        authors=["J. K. Rowling"],
        language="it",
        format="ebook",
        page_count=None,
        isbn_13="9788893817028",
    )
    _, groups = build_visual_groups_payload([vita_no_pages], [google_with_pages, apple_same_isbn], {})
    assert len(groups) == 1
    items = groups[0]["items"]
    # L'edizione proposta (items[0]) deve essere italiana CON pagine
    assert items[0]["page_count"] == 300
    assert items[0]["language"] == "it"
    # Apple con lo STESSO ISBN 9788893817028 eredita 300 pagine e Salani; vita con ISBN diverso resta None!
    by_ext = {it["external_id"]: it for it in items}
    assert by_ext["ap:hp2"]["page_count"] == 300
    assert by_ext["ap:hp2"]["publisher"] == "Salani"
    assert by_ext["vita:100"]["page_count"] is None

    # Caso 2: Dune (IT Apple senza pagine + EN Google 530 pagine -> MAI copiare pagine EN sull'IT!)
    dune_it = BookSearchResult(
        external_id="ap:dune_it",
        source="apple_books",
        title="Dune",
        authors=["Frank Herbert"],
        language="it",
        format="ebook",
        page_count=None,
        isbn_13="9788834721285",
    )
    dune_en = BookSearchResult(
        external_id="gb:dune_en",
        source="google_books",
        title="Dune",
        authors=["Frank Herbert"],
        language="en",
        format="paper",
        page_count=530,
        publisher="Penguin",
        isbn_13="9780441005901",
    )
    _, dune_groups = build_visual_groups_payload([], [dune_it, dune_en], {})
    assert len(dune_groups) == 1
    dune_items = dune_groups[0]["items"]
    # Preferisce sempre l'edizione italiana, e NON copia mai 530 pagine dall'edizione EN!
    assert dune_items[0]["external_id"] == "ap:dune_it"
    assert dune_items[0]["page_count"] is None


# ============================================================================
# PARTE 2: SAGHE AUTOMATICHE, ORDINE PUBBLICAZIONE & BLOCCO ADMIN
# ============================================================================

def test_part2_publication_order_guard_fondazione_vs_harry_potter():
    # Fondazione (1951) ha P1545=3 ma Preludio (1988) è 1 e Fondazione anno zero (1993) è 2 -> INCOERENTE!
    assert is_saga_position_consistent_with_publication_order(
        "3", 1951, [(1.0, 1988), (2.0, 1993), (4.0, 1952), (5.0, 1953)]
    ) is False
    # Harry Potter 1 (1997) con prologo 0.5 (2008) e volumi 2..7 (1998..2007) -> COERENTE!
    assert is_saga_position_consistent_with_publication_order(
        "1", 1997, [(0.5, 2008), (2.0, 1998), (3.0, 1999), (4.0, 2000), (7.0, 2007)]
    ) is True
    # Dune 1 (1965) con volumi 2 (1969), 3 (1976) -> COERENTE!
    assert is_saga_position_consistent_with_publication_order(
        "1", 1965, [(2.0, 1969), (3.0, 1976)]
    ) is True


def test_part2_auto_link_certain_doubtful_fondazione_admin_block_and_manual_protection(
    sqlite_isolated_session, monkeypatch
):
    db = sqlite_isolated_session
    admin = _make_user(db, "adm_saga", is_superuser=True)
    user = _make_user(db, "usr_saga", is_superuser=False)

    def _add_work(title: str, author: str) -> BookWork:
        w = BookWork(
            canonical_title=title,
            normalized_title=title.lower(),
            authors=[author],
            primary_author_norm=author.lower(),
        )
        db.add(w)
        db.flush()
        db.add(
            BookEdition(
                work_id=w.id,
                title=title,
                authors=[author],
                language="it",
                format="paper",
                source="apple_books",
                is_default_italian=True,
            )
        )
        db.commit()
        return w

    w_dune = _add_work("Dune", "Frank Herbert")
    w_fondazione = _add_work("Fondazione", "Isaac Asimov")
    w_dubbio = _add_work("Libro Dubbio", "Autore Ignoto")
    w_manuale = _add_work("Libro Manuale Saga", "Autore Test")

    # Collega manualmente w_manuale a una saga: auto-link NON deve mai toccarlo
    manual_saga = BookSaga(name="Saga Manuale", normalized_name="saga manuale", source="manual")
    db.add(manual_saga)
    db.flush()
    db.add(BookWorkSaga(saga_id=manual_saga.id, work_id=w_manuale.id, position=1))
    db.commit()

    # Pre-esiste già una saga in lingua inglese "Dune": l'auto-link deve riusarla tramite alias senza doppioni!
    en_dune_saga = BookSaga(name="Dune", normalized_name="dune", source="manual")
    db.add(en_dune_saga)
    db.commit()

    async def _fake_payload(*, title: str, original_title=None, authors=(), db=None, use_persistent_db=True):
        if title == "Dune":
            return {
                "found": True,
                "certain": True,
                "order_consistent": True,
                "saga_qid": "Q211889",
                "saga_name": "Ciclo di Dune",
                "position": "1",
                "aliases": ["Ciclo di Dune", "Dune", "Dune Chronicles"],
                "source_url": "https://www.wikidata.org/wiki/Q211889",
            }
        if title == "Fondazione":
            return {
                "found": True,
                "certain": False,
                "order_consistent": False,
                "saga_qid": "Q20899148",
                "saga_name": "Ciclo delle Fondazioni",
                "position": None,
                "aliases": ["Ciclo delle Fondazioni", "Foundation series"],
                "source_url": "https://www.wikidata.org/wiki/Q20899148",
            }
        if title == "Libro Dubbio":
            return {
                "found": True,
                "certain": False,
                "order_consistent": True,
                "saga_qid": "Q999",
                "saga_name": "Saga Dubbia",
                "position": "2",
                "aliases": ["Saga Dubbia"],
                "source_url": "https://www.wikidata.org/wiki/Q999",
            }
        if title == "Libro Manuale Saga":
            return {
                "found": True,
                "certain": True,
                "order_consistent": True,
                "saga_qid": "Q777",
                "saga_name": "Altra Saga Automatica",
                "position": "5",
                "aliases": ["Altra Saga Automatica"],
            }
        return None

    monkeypatch.setattr(
        book_saga_auto_link_service,
        "fetch_or_cached_wikidata_saga_payload",
        _fake_payload,
    )
    monkeypatch.setattr(
        book_saga_suggestion_service,
        "fetch_or_cached_wikidata_saga_payload",
        _fake_payload,
    )

    # 1) Dune: abbinamento certo -> riusa la saga esistente "Dune" senza doppioni!
    linked_id = asyncio.run(
        book_saga_auto_link_service.auto_link_book_saga_if_needed(
            w_dune.id, force=True, db=db, use_persistent_db=False
        )
    )
    assert linked_id == en_dune_saga.id
    assert db.scalar(select(func.count(BookSaga.id)).where(BookSaga.id.in_([en_dune_saga.id]))) == 1
    assert db.scalar(select(func.count(BookSaga.id))) == 2  # Saga Manuale + Dune (nessuna nuova "Ciclo di Dune")

    # 2) Fondazione (ordine incoerente): NON collega da solo, ma la proposta manuale esiste SENZA numero!
    fond_res = asyncio.run(
        book_saga_auto_link_service.auto_link_book_saga_if_needed(
            w_fondazione.id, force=True, db=db, use_persistent_db=False
        )
    )
    assert fond_res is None
    assert db.execute(select(BookWorkSaga).where(BookWorkSaga.work_id == w_fondazione.id)).scalar_one_or_none() is None
    sugg_fond = asyncio.run(
        book_saga_suggestion_service.get_book_saga_suggestion(db, work_id=w_fondazione.id, use_persistent_db=False)
    )
    assert sugg_fond.available is True
    assert sugg_fond.suggestion is not None
    assert sugg_fond.suggestion.saga_name == "Ciclo delle Fondazioni"
    assert sugg_fond.suggestion.position is None

    # 3) Dubbio: NON collega da solo
    assert asyncio.run(
        book_saga_auto_link_service.auto_link_book_saga_if_needed(
            w_dubbio.id, force=True, db=db, use_persistent_db=False
        )
    ) is None

    # 4) Già collegata a mano: MAI toccata
    assert asyncio.run(
        book_saga_auto_link_service.auto_link_book_saga_if_needed(
            w_manuale.id, force=True, db=db, use_persistent_db=False
        )
    ) is None
    manual_links = db.execute(select(BookWorkSaga).where(BookWorkSaga.work_id == w_manuale.id)).scalars().all()
    assert len(manual_links) == 1 and manual_links[0].saga_id == manual_saga.id

    # 5) Admin scollega Dune -> saga_auto_link_blocked=True -> auto-link NON la ricollega MAI!
    book_saga_mutations.unlink_work_from_saga_admin_sync(
        db, admin_user_id=admin.id, saga_id=en_dune_saga.id, work_id=w_dune.id
    )
    db.refresh(w_dune)
    assert w_dune.saga_auto_link_blocked is True
    assert asyncio.run(
        book_saga_auto_link_service.auto_link_book_saga_if_needed(
            w_dune.id, force=True, db=db, use_persistent_db=False
        )
    ) is None

    # 6) Endpoint Admin riattivazione: 403 per utente normale, 200 per Admin -> auto-link torna a funzionare!
    client = TestClient(app)
    from backend.core.deps import get_db

    app.dependency_overrides[get_db] = lambda: db
    try:
        user_tok = create_access_token({"sub": user.username, "scope": "app"})
        admin_tok = create_access_token({"sub": admin.username, "scope": "app"})
        r_forb = client.patch(
            f"/admin/books/works/{w_dune.id}/saga-auto-link",
            json={"blocked": False},
            headers={"Authorization": f"Bearer {user_tok}", "Origin": "http://localhost:5173"},
        )
        assert r_forb.status_code == 403
        assert "admin" in str(r_forb.json().get("detail", "")).lower() or "permess" in str(r_forb.json().get("detail", "")).lower()

        r_ok = client.patch(
            f"/admin/books/works/{w_dune.id}/saga-auto-link",
            json={"blocked": False},
            headers={"Authorization": f"Bearer {admin_tok}", "Origin": "http://localhost:5173"},
        )
        assert r_ok.status_code == 200
        assert r_ok.json()["saga_auto_link_blocked"] is False
    finally:
        app.dependency_overrides.pop(get_db, None)

    relinked_id = asyncio.run(
        book_saga_auto_link_service.auto_link_book_saga_if_needed(
            w_dune.id, force=True, db=db, use_persistent_db=False
        )
    )
    assert relinked_id == en_dune_saga.id

    # 7) Wikidata spento (ritorna None): zero eccezioni, zero collegamenti
    async def _wikidata_down(**_kw):
        return None

    monkeypatch.setattr(book_saga_auto_link_service, "fetch_or_cached_wikidata_saga_payload", _wikidata_down)
    w_offline = _add_work("Libro Offline", "Autore Offline")
    assert asyncio.run(
        book_saga_auto_link_service.auto_link_book_saga_if_needed(
            w_offline.id, force=True, db=db, use_persistent_db=False
        )
    ) is None


def test_part2_backup_restore_preserves_saga_auto_link_blocked(tmp_path: Path):
    """Verifica che backup .json.gz + ripristino su DB isolato conservi `saga_auto_link_blocked`."""
    src_engine = create_engine("sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool)
    dst_engine = create_engine("sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool)
    Base.metadata.create_all(bind=src_engine)
    Base.metadata.create_all(bind=dst_engine)
    SrcSession = sessionmaker(bind=src_engine)
    DstSession = sessionmaker(bind=dst_engine)

    with SrcSession() as db:
        db.add(User(id=1, username="adm_bk", email="adm_bk@ex.it", password_hash="h", is_superuser=True))
        db.flush()
        db.add_all(
            [
                BookWork(
                    id=501,
                    canonical_title="Work Bloccato",
                    normalized_title="work bloccato",
                    authors=["Autore A"],
                    primary_author_norm="autore a",
                    saga_auto_link_blocked=True,
                ),
                BookWork(
                    id=502,
                    canonical_title="Work Libero",
                    normalized_title="work libero",
                    authors=["Autore B"],
                    primary_author_norm="autore b",
                    saga_auto_link_blocked=False,
                ),
            ]
        )
        db.commit()

    with patch.object(backup_manager, "BACKUPS_BASE_DIR", tmp_path):
        with SrcSession() as src_db:
            meta = backup_manager.create_full_database_backup(src_db, note="Test 7B-3", subdir="database")
            assert meta["total_records"] > 0
        with DstSession() as dst_db:
            restored = backup_manager.restore_database_from_json_file(
                dst_db, meta["filename"], backup_manager.find_backup_file
            )
            assert restored["status"] == "success"
            assert dst_db.get(BookWork, 501).saga_auto_link_blocked is True
            assert dst_db.get(BookWork, 502).saga_auto_link_blocked is False


@pytest.mark.pg17
def test_part2_pg17_concurrent_auto_link_creates_single_saga_and_cleans_up():
    """Due libri temporanei aggiunti insieme su PG17 (test-smart) -> UNA sola saga, 0 doppioni, dati utente intatti."""
    tag = uuid.uuid4().hex[:10]
    saga_name = f"Saga Concorrente Test {tag}"
    work_ids: List[int] = []
    saga_ids: List[int] = []

    with SessionLocal() as db:
        before_works = int(db.scalar(select(func.count(BookWork.id))) or 0)
        before_sagas = int(db.scalar(select(func.count(BookSaga.id))) or 0)
        for idx in (1, 2):
            w = BookWork(
                canonical_title=f"Libro Concorrente {idx} {tag}",
                normalized_title=f"libro concorrente {idx} {tag}",
                authors=["Autore Concorrente"],
                primary_author_norm="autore concorrente",
            )
            db.add(w)
            db.flush()
            db.add(
                BookEdition(
                    work_id=w.id,
                    title=w.canonical_title,
                    authors=["Autore Concorrente"],
                    language="it",
                    format="paper",
                    source="apple_books",
                )
            )
            work_ids.append(w.id)
        db.commit()

    try:
        from concurrent.futures import ThreadPoolExecutor

        def _worker(wid: int, pos: str) -> int | None:
            with SessionLocal() as s:
                return book_saga_auto_link_service._apply_auto_link_saga_sync(
                    s,
                    work_id=wid,
                    saga_name=saga_name,
                    saga_qid=f"Q99{tag[:6]}",
                    aliases=[saga_name, f"Concurrent Series {tag}"],
                    position=pos,
                )

        with ThreadPoolExecutor(max_workers=2) as pool:
            f1 = pool.submit(_worker, work_ids[0], "1")
            f2 = pool.submit(_worker, work_ids[1], "2")
            r1, r2 = f1.result(), f2.result()

        assert r1 is not None and r2 is not None
        assert r1 == r2
        saga_ids.append(r1)

        with SessionLocal() as db:
            cnt = int(
                db.scalar(select(func.count(BookSaga.id)).where(BookSaga.name == saga_name)) or 0
            )
            links = db.execute(
                select(BookWorkSaga).where(BookWorkSaga.work_id.in_(work_ids))
            ).scalars().all()
            assert cnt == 1
            assert len(links) == 2
    finally:
        with SessionLocal() as db:
            if work_ids:
                db.execute(delete(BookWorkSaga).where(BookWorkSaga.work_id.in_(work_ids)))
                db.execute(delete(BookEdition).where(BookEdition.work_id.in_(work_ids)))
                db.execute(delete(BookWork).where(BookWork.id.in_(work_ids)))
            if saga_ids:
                db.execute(delete(BookSaga).where(BookSaga.id.in_(saga_ids)))
            from backend.core.external_cache_models import ExternalServiceCache

            for wid in work_ids:
                db.execute(
                    delete(ExternalServiceCache).where(
                        ExternalServiceCache.cache_key.like(f"%work:{wid}%")
                    )
                )
            db.commit()
            assert int(db.scalar(select(func.count(BookWork.id))) or 0) == before_works
            assert int(db.scalar(select(func.count(BookSaga.id))) or 0) == before_sagas


# ============================================================================
# PARTE 3 & 4: RECENSIONI LIBRI, SERIE LABELS, LOCATE-LOG & PRIVACY CANARINO
# ============================================================================

def test_part3_and_part4_reviews_series_labels_locate_log_and_canary_privacy(
    sqlite_isolated_session,
):
    db = sqlite_isolated_session
    viewer = _make_user(db, "viewer_7b3")
    friend = _make_user(db, "friend_7b3")
    stranger = _make_user(db, "stranger_7b3")
    admin = _make_user(db, "admin_7b3", is_superuser=True)
    friendship = _make_friends(db, viewer, friend)

    canary_private_review = "CANARY_PRIV_REV_7B3_XYZ"
    canary_private_notes = "CANARY_PRIV_NOTES_7B3_SECRET"

    # 1) LIBRO: dettaglio espone commenti batch + voto fonte consentita (mai Google!)
    w_apple = BookWork(
        canonical_title="Libro Apple Rating",
        normalized_title="libro apple rating",
        authors=["Autore Apple"],
        primary_author_norm="autore apple",
        average_rating=4.5,
    )
    w_google = BookWork(
        canonical_title="Libro Google No Rating",
        normalized_title="libro google no rating",
        authors=["Autore Google"],
        primary_author_norm="autore google",
        average_rating=4.9,  # Anche se presente, fonte solo Google -> NON esposto!
    )
    db.add_all([w_apple, w_google])
    db.flush()
    ed_apple = BookEdition(work_id=w_apple.id, title=w_apple.canonical_title, source="apple_books", language="it", format="ebook")
    ed_google = BookEdition(work_id=w_google.id, title=w_google.canonical_title, source="google_books", language="it", format="paper")
    db.add_all([ed_apple, ed_google])
    db.flush()

    db.add(UserBookTracking(user_id=friend.id, work_id=w_apple.id, edition_id=ed_apple.id, status="read"))
    db.add(UserBookTracking(user_id=viewer.id, work_id=w_apple.id, edition_id=ed_apple.id, status="read"))
    log_pub = UserBookLog(
        user_id=friend.id,
        work_id=w_apple.id,
        edition_id=ed_apple.id,
        cycle_number=1,
        reading_format="paper",
        rating=8.0,
        notes="Bellissimo libro!",
        private_notes=canary_private_notes,
        review_visibility="friends_only",
        finished_rome_date=date(2026, 2, 10),
        finished_year=2026,
        finished_date_precision="day",
    )
    log_priv = UserBookLog(
        user_id=friend.id,
        work_id=w_apple.id,
        edition_id=ed_apple.id,
        cycle_number=2,
        reading_format="ebook",
        rating=6.0,
        notes=canary_private_review,
        private_notes=canary_private_notes,
        review_visibility="private",
        finished_rome_date=date(2026, 3, 15),
        finished_year=2026,
        finished_date_precision="day",
    )
    own_log = UserBookLog(
        user_id=viewer.id,
        work_id=w_apple.id,
        edition_id=ed_apple.id,
        cycle_number=1,
        reading_format="paper",
        rating=9.0,
        notes="Recensione mia",
        private_notes="Nota mia segreta",
        review_visibility="friends_only",
        finished_rome_date=date(2026, 1, 5),
        finished_year=2026,
        finished_date_precision="day",
    )
    db.add_all([log_pub, log_priv, own_log])
    db.flush()

    db.add(
        Interaction(
            author_id=friend.id,
            recipient_id=viewer.id,
            interaction_type="BOOK_REVIEW_COMMENT",
            content="Bel commento sul libro!",
            reference_id=own_log.id,
        )
    )
    db.commit()

    det_apple = book_detail_service.get_book_work_detail_sync(db, user_id=viewer.id, work_id=w_apple.id)
    assert det_apple.average_rating == 4.5
    assert det_apple.average_rating_source == "Apple Books"
    assert len(det_apple.logs) == 1
    assert len(det_apple.logs[0].comments) == 1
    assert det_apple.logs[0].comments[0].text == "Bel commento sul libro!"

    det_google = book_detail_service.get_book_work_detail_sync(db, user_id=viewer.id, work_id=w_google.id)
    assert det_google.average_rating is None
    assert det_google.average_rating_source is None

    # Svuotare SOLO la recensione (rating=None, notes=None, private_notes=None, tag_ids=[]) NON cancella la lettura!
    update_book_log_sync(
        db,
        user_id=viewer.id,
        log_id=own_log.id,
        payload=BookLogUpdateRequest(rating=None, notes=None, private_notes=None, tag_ids=[]),
    )
    still_there = db.get(UserBookLog, own_log.id)
    assert still_there is not None
    assert still_there.rating is None
    assert still_there.notes is None
    assert still_there.private_notes is None

    # 2) locate-log su Libro: accessibile per log_pub, bloccato con messaggio chiaro per log_priv/stranger/admin
    loc_ok = friends_section_locate_service.locate_friend_log_sync(
        db, current_user_id=viewer.id, media_type="book", target_id=w_apple.id, log_id=log_pub.id
    )
    assert loc_ok.accessible is True
    assert loc_ok.friend_id == friend.id
    assert loc_ok.log is not None and loc_ok.log.notes == "Bellissimo libro!"
    assert canary_private_notes not in loc_ok.model_dump_json()

    loc_priv = friends_section_locate_service.locate_friend_log_sync(
        db, current_user_id=viewer.id, media_type="book", target_id=w_apple.id, log_id=log_priv.id
    )
    assert loc_priv.accessible is False
    assert loc_priv.log is None
    assert canary_private_review not in loc_priv.model_dump_json()
    assert canary_private_notes not in loc_priv.model_dump_json()

    for other_uid in (stranger.id, admin.id):
        loc_other = friends_section_locate_service.locate_friend_log_sync(
            db, current_user_id=other_uid, media_type="book", target_id=w_apple.id, log_id=log_pub.id
        )
        assert loc_other.accessible is False
        assert loc_other.log is None
        assert canary_private_notes not in loc_other.model_dump_json()

    # 3) SERIE TV: `activity_label` ("Vista N volte" / "In corso") distinto da `reviews_label` ("N recensioni")
    ser = TMDBSeries(tmdb_id=999731, title="Serie Test 7B3", tmdb_status="Ended")
    db.add(ser)
    db.flush()
    ep = TMDBEpisode(series_tmdb_id=ser.tmdb_id, season_number=1, episode_number=1, title="Ep 1", air_date=date(2024, 1, 1))
    db.add(ep)
    db.flush()
    db.add(UserSeriesTracking(user_id=friend.id, series_tmdb_id=ser.tmdb_id, status="completed"))
    db.add(UserEpisodeLog(user_id=friend.id, episode_id=ep.id, rating=10.0, watched_at=datetime(2026, 1, 10, tzinfo=timezone.utc)))
    db.add(
        UserSeriesLog(
            user_id=friend.id,
            series_tmdb_id=ser.tmdb_id,
            rating=8.0,
            notes="Prima recensione serie",
            review_visibility="friends_only",
            watched_at=datetime(2026, 1, 11, tzinfo=timezone.utc),
        )
    )
    db.add(
        UserSeriesLog(
            user_id=friend.id,
            series_tmdb_id=ser.tmdb_id,
            rating=6.0,
            notes="Seconda recensione serie",
            review_visibility="friends_only",
            watched_at=datetime(2026, 2, 11, tzinfo=timezone.utc),
        )
    )
    db.commit()

    ser_sum = friends_section_service.get_friends_section_summary_sync(
        db, current_user_id=viewer.id, media_type="series", target_id=ser.tmdb_id
    )
    assert len(ser_sum.friends) == 1
    fr_s = ser_sum.friends[0]
    assert fr_s.activity_label == "Vista 1 volta"
    assert fr_s.reviews_count == 2
    assert fr_s.reviews_label == "2 recensioni"
    # Media serie = (8 + 6) / 2 = 7.0 -> 3.5 stelle (NON inquinata dal 10.0 dell'episodio!)
    assert fr_s.average_stars == 3.5

    # 4) FILM (caso Avengers): amico che ha visto senza votare compare con `display_stars=None`
    mov = TMDBMovie(tmdb_id=888731, title="Avengers Test")
    db.add(mov)
    db.flush()
    db.add(UserMovieTracking(user_id=friend.id, movie_tmdb_id=mov.tmdb_id, status="watched"))
    db.add(UserMovieLog(user_id=friend.id, movie_tmdb_id=mov.tmdb_id, rating=None, notes=None, watched_at=datetime(2026, 3, 1, tzinfo=timezone.utc)))
    db.commit()
    mov_sum = friends_section_service.get_friends_section_summary_sync(
        db, current_user_id=viewer.id, media_type="movie", target_id=mov.tmdb_id
    )
    assert len(mov_sum.friends) == 1
    assert mov_sum.friends[0].activity_label == "Visto 1 volta"
    assert mov_sum.friends[0].display_stars is None
    assert mov_sum.friends[0].average_stars is None

    # 5) Fine amicizia -> accesso chiuso immediatamente anche su locate-log
    db.delete(friendship)
    db.commit()
    loc_after_unfriend = friends_section_locate_service.locate_friend_log_sync(
        db, current_user_id=viewer.id, media_type="book", target_id=w_apple.id, log_id=log_pub.id
    )
    assert loc_after_unfriend.accessible is False
    assert loc_after_unfriend.log is None
