"""
Test Parte 1 (velocità ricerca locale, soft budget 2.5s, chiusura pulita, gruppo unico ISBN-13
e filtro segnaposto `9788845292613`) + Parte 2 / Blocco 2B (Admin unione, separazione,
annullamento conservativo, A->B->C, errore a metà, concorrenza PG17, 403 non-Admin,
test canarino privacy, citazioni Libri mascherate '***' e query O(1) sulle proposte).
"""
from __future__ import annotations

import asyncio
from concurrent.futures import ThreadPoolExecutor
from datetime import date, datetime, timedelta, timezone
from decimal import Decimal
import time
from typing import Any, Dict, List
from unittest.mock import patch

from fastapi import FastAPI, HTTPException
from fastapi.testclient import TestClient
import httpx
import pytest
from sqlalchemy import create_engine, func, select, text
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from backend.core import deps
from backend.core.database import Base
from backend.core.models import import_all_models
from backend.domains.admin import (
    books_admin_merge_service as merge_service,
    books_admin_revert_service as revert_service,
    books_admin_service,
    books_admin_split_service as split_service,
)
from backend.domains.admin.books_admin_schemas import AdminBookPurgeSourceContentRequest
from backend.domains.admin.router import router as admin_router
from backend.domains.trackers import book_ingest_service, book_providers, book_search_service
from backend.domains.trackers.book_models import (
    BookQuote,
    UserBookLog,
    UserBookReadingSession,
    UserBookTracking,
)
from backend.domains.trackers.book_router import router as book_router
from backend.domains.trackers.book_saga_models import (
    BookSaga,
    BookWorkMergeLedger,
    BookWorkMergeProposal,
    BookWorkSaga,
)
from backend.domains.trackers.book_work_models import (
    BookAbandonedAttempt,
    BookEdition,
    BookWork,
)
from backend.domains.trackers.book_work_schemas import BookWorkAddRequest, BookWorkExternalInput
from backend.domains.trackers.media_ownership_models import UserMediaOwnership
from backend.domains.trackers.models import MediaList, MediaListItem
from backend.domains.users.models import User
from backend.tests.sql_query_counter import assert_constant_sql_queries

import_all_models()


def _make_sqlite_session():
    engine = create_engine("sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool)
    Base.metadata.create_all(bind=engine)
    SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)
    return engine, SessionLocal


class _FakeResp:
    def __init__(self, status_code: int = 200, json_data: Any = None, headers: Dict[str, str] | None = None):
        self.status_code = status_code
        self._json_data = json_data
        self.headers = httpx.Headers(headers or {})

    def json(self) -> Any:
        return self._json_data

    def raise_for_status(self) -> None:
        if self.status_code >= 400:
            raise httpx.HTTPStatusError("err", request=httpx.Request("GET", "https://ex"), response=httpx.Response(self.status_code))


def test_part1_local_fast_search_soft_budget_shutdown_and_isbn_9788845292613_single_group():
    """
    Parte 1:
    - `/trackers/books/search/local` risponde subito (< 300ms) con 0 chiamate esterne
    - soft budget: se 1 fonte risponde entro budget e un'altra è lenta, ritorna subito marcando `pending`
    - se 0 risultati al soft budget, aspetta fino al primo risultato entro il timeout normale
    - caso reale `9788845292613` (Google "Titulo"/"Autor" + OL "Il signore degli anelli") -> 1 solo gruppo!
    """
    book_providers.reset_provider_state_for_tests()
    engine, SessionLocal = _make_sqlite_session()

    with SessionLocal() as db:
        db.add(
            BookWork(
                canonical_title="Il nome della rosa",
                normalized_title="il nome della rosa",
                authors=["Umberto Eco"],
                authors_text="Umberto Eco",
                primary_author_norm="umberto eco",
            )
        )
        db.commit()

        # 1) Ricerca locale immediata (< 300ms) con 0 chiamate esterne
        called_ext = False

        async def _never_called(*args: Any, **kwargs: Any):
            nonlocal called_ext
            called_ext = True
            return _FakeResp(200, {})

        with patch.object(httpx.AsyncClient, "get", side_effect=_never_called):
            t0 = time.perf_counter()
            loc = book_search_service.search_local_books_sync(db, query="nome della rosa")
            dt_ms = (time.perf_counter() - t0) * 1000.0
            assert dt_ms < 300.0
            assert called_ext is False
            assert len(loc.results) == 1
            assert loc.results[0].already_in_vita is True

        # 2) Caso reale 9788845292613: stesso ISBN-13 con titoli diversi ("Titulo" vs "Il signore degli anelli")
        async def _mock_9788845292613(self: httpx.AsyncClient, url: str, params: Dict[str, Any] | None = None, **kwargs: Any):
            if "googleapis.com/books" in url:
                return _FakeResp(
                    200,
                    {
                        "items": [
                            {
                                "id": "gb_lotr_dirty",
                                "volumeInfo": {
                                    "title": "Titulo",
                                    "authors": ["Autor"],
                                    "industryIdentifiers": [{"type": "ISBN_13", "identifier": "9788845292613"}],
                                },
                            }
                        ]
                    },
                )
            if "openlibrary.org" in url:
                return _FakeResp(
                    200,
                    {
                        "docs": [
                            {
                                "key": "/works/OL27448W",
                                "title": "Il signore degli anelli",
                                "author_name": [],
                                "isbn": ["9788845292613"],
                                "publisher": ["Bompiani"],
                            }
                        ]
                    },
                )
            return _FakeResp(200, {"results": []})

        with patch.object(httpx.AsyncClient, "get", new=_mock_9788845292613):
            res_isbn = asyncio.run(
                book_search_service.search_books_unified(
                    db, query="9788845292613", use_persistent_db=False
                )
            )
        assert len(res_isbn.groups) == 1
        assert res_isbn.groups[0]["display_title"] == "Il signore degli anelli"
        assert res_isbn.groups[0]["display_authors"] == []
        assert len(res_isbn.groups[0]["items"]) == 2
        assert res_isbn.results[0].title == "Il signore degli anelli"

        # 3) Soft budget: Apple veloce (20ms), OL lenta (400ms), Google vuota -> torna subito ~150ms con OL 'pending'
        book_providers.reset_provider_state_for_tests()

        async def _mock_soft(self: httpx.AsyncClient, url: str, params: Dict[str, Any] | None = None, **kwargs: Any):
            if "itunes.apple.com" in url:
                await asyncio.sleep(0.02)
                return _FakeResp(200, {"results": [{"trackId": 123, "trackName": "Dune", "artistName": "Frank Herbert"}]})
            if "openlibrary.org" in url:
                await asyncio.sleep(1.2)
                return _FakeResp(200, {"docs": [{"key": "/works/OL1W", "title": "Dune", "author_name": ["Frank Herbert"]}]})
            return _FakeResp(200, {"items": []})

        async def _run_soft_and_shutdown():
            # Pre-crea il client condiviso (esclude il caricamento certificati SSL Windows dalla misura soft budget)
            _ = book_providers._get_shared_http_client()
            with patch.object(httpx.AsyncClient, "get", new=_mock_soft):
                t0 = time.perf_counter()
                res = await book_search_service.search_books_unified(
                    db,
                    query="Dune",
                    use_persistent_db=False,
                    soft_budget_seconds=0.15,
                    provider_timeout_seconds=2.5,
                )
                elapsed = time.perf_counter() - t0
                assert elapsed < 0.60
                assert res.sources_status["apple_books"] == "ok"
                assert res.sources_status["open_library"] == "pending"
                assert len(res.results) == 1
            await book_providers.shutdown_book_providers()
            assert book_providers.active_background_cache_tasks_count() == 0

        asyncio.run(_run_soft_and_shutdown())

        # 4) Soft budget con 0 risultati pronti allo scadere -> attende fino al primo risultato entro hard timeout
        book_providers.reset_provider_state_for_tests()

        async def _mock_all_slightly_slow(self: httpx.AsyncClient, url: str, params: Dict[str, Any] | None = None, **kwargs: Any):
            if "itunes.apple.com" in url:
                await asyncio.sleep(0.20)
                return _FakeResp(200, {"results": [{"trackId": 999, "trackName": "Solaris", "artistName": "Stanislaw Lem"}]})
            await asyncio.sleep(0.60)
            return _FakeResp(200, {"items": [], "docs": []})

        async def _run_wait_past_soft():
            _ = book_providers._get_shared_http_client()
            with patch.object(httpx.AsyncClient, "get", new=_mock_all_slightly_slow):
                res = await book_search_service.search_books_unified(
                    db,
                    query="Solaris",
                    use_persistent_db=False,
                    soft_budget_seconds=0.08,
                    provider_timeout_seconds=1.5,
                )
                assert len(res.results) == 1
                assert res.results[0].title == "Solaris"
            await book_providers.shutdown_book_providers()

        asyncio.run(_run_wait_past_soft())

    engine.dispose()


def _seed_rich_two_works_scenario(db):
    """Popola 2 Opere (A e B) con utenti diversi + stesso utente su entrambe, cicli uguali, 2 letture in corso, riletture, abbandoni, stesso formato, lista, saga e citazioni."""
    t1 = datetime(2026, 12, 1, 10, 0, tzinfo=timezone.utc)
    t2 = datetime(2026, 12, 10, 10, 0, tzinfo=timezone.utc)
    admin = User(id=1, username="admin_su", email="su@ex.it", password_hash="h", is_superuser=True)
    u_both = User(id=2, username="mario", email="m@ex.it", password_hash="h", is_superuser=False)
    u_only_a = User(id=3, username="lucia", email="l@ex.it", password_hash="h", is_superuser=False)
    db.add_all([admin, u_both, u_only_a])
    db.flush()

    w_a = BookWork(
        canonical_title="Il nome della rosa",
        normalized_title="il nome della rosa",
        authors=["Umberto Eco"],
        authors_text="Umberto Eco",
        primary_author_norm="umberto eco",
        overview="Trama Apple",
        overview_source="apple_books",
        default_cover_url="https://is1-ssl.mzstatic.com/a.jpg",
        cover_source="apple_books",
    )
    w_b = BookWork(
        canonical_title="Il nome della rosa (Bompiani)",
        normalized_title="il nome della rosa bompiani",
        authors=["Umberto Eco"],
        authors_text="Umberto Eco",
        primary_author_norm="umberto eco",
        overview="Trama OL",
        overview_source="open_library",
        default_cover_url="https://covers.openlibrary.org/b/id/10-L.jpg?default=false",
        cover_source="open_library",
    )
    db.add_all([w_a, w_b])
    db.flush()

    ed_a = BookEdition(work_id=w_a.id, title="Ed A", format="ebook", source="apple_books", apple_track_id="apple_a_1", cover_url="https://is1-ssl.mzstatic.com/a.jpg", cover_source="apple_books")
    ed_b = BookEdition(work_id=w_b.id, title="Ed B", format="paper", source="open_library", isbn_13="9788845214219", openlibrary_cover_id=10, cover_url="https://covers.openlibrary.org/b/id/10-L.jpg?default=false", cover_source="open_library")
    db.add_all([ed_a, ed_b])
    db.flush()

    # Stesso utente (u_both) con DUE letture in corso (status='reading'), cicli uguali (=1), riletture e abbandoni su entrambe!
    tr_both_a = UserBookTracking(user_id=u_both.id, book_id=None, work_id=w_a.id, edition_id=ed_a.id, status="reading", current_cycle_number=2, current_page=80, progress_percent=20.0, added_at=t1, updated_at=t2)
    tr_both_b = UserBookTracking(user_id=u_both.id, book_id=None, work_id=w_b.id, edition_id=ed_b.id, status="reading", current_cycle_number=2, current_page=150, progress_percent=30.0, added_at=t1, updated_at=t1)
    tr_only_a = UserBookTracking(user_id=u_only_a.id, book_id=None, work_id=w_a.id, edition_id=ed_a.id, status="read", current_cycle_number=1, current_page=500, progress_percent=100.0, added_at=t1, updated_at=t1)
    db.add_all([tr_both_a, tr_both_b, tr_only_a])

    # Riletture (log) + note private canarino
    log_a = UserBookLog(user_id=u_both.id, book_id=None, work_id=w_a.id, edition_id=ed_a.id, cycle_number=1, rating=9.0, notes="CANARY_PUBLIC_NOTE_A", private_notes="CANARY_PRIVATE_NOTE_A")
    log_b = UserBookLog(user_id=u_both.id, book_id=None, work_id=w_b.id, edition_id=ed_b.id, cycle_number=1, rating=8.5, notes="CANARY_PUBLIC_NOTE_B", private_notes="CANARY_PRIVATE_NOTE_B")
    db.add_all([log_a, log_b])
    db.flush()

    # Sessioni delle due letture in corso (ciclo 2 su entrambe -> NON devono sommarsi!)
    sess_a = UserBookReadingSession(user_id=u_both.id, book_id=None, work_id=w_a.id, edition_id=ed_a.id, cycle_number=2, pages_read=80, session_date=t2, session_rome_date=date(2026, 12, 10), note="CANARY_SESSION_NOTE_A")
    sess_b = UserBookReadingSession(user_id=u_both.id, book_id=None, work_id=w_b.id, edition_id=ed_b.id, cycle_number=2, pages_read=150, session_date=t1, session_rome_date=date(2026, 12, 1), note="CANARY_SESSION_NOTE_B")
    db.add_all([sess_a, sess_b])

    # Tentativi abbandonati con cycle_number uguale (=1) su entrambe -> rinumerazione senza collisione UNIQUE!
    ab_a = BookAbandonedAttempt(user_id=u_both.id, work_id=w_a.id, edition_id=ed_a.id, cycle_number=1, unlogged_pages=40)
    ab_b = BookAbandonedAttempt(user_id=u_both.id, work_id=w_b.id, edition_id=ed_b.id, cycle_number=1, unlogged_pages=55)
    db.add_all([ab_a, ab_b])

    # Citazioni canarino
    q_a = BookQuote(user_id=u_both.id, book_id=None, work_id=w_a.id, quote_text="CANARY_QUOTE_USER2_A")
    q_b = BookQuote(user_id=u_both.id, book_id=None, work_id=w_b.id, quote_text="CANARY_QUOTE_USER2_B")
    db.add_all([q_a, q_b])

    # Stesso formato posseduto ('paper') su entrambe le Opere (copies 1 + 2 = 3)
    own_a = UserMediaOwnership(user_id=u_both.id, media_type="book", book_work_id=w_a.id, book_edition_id=ed_a.id, owned_format="paper", copies_count=1)
    own_b = UserMediaOwnership(user_id=u_both.id, media_type="book", book_work_id=w_b.id, book_edition_id=ed_b.id, owned_format="paper", copies_count=2)
    db.add_all([own_a, own_b])

    # Stessa lista privata canarino contenente entrambe le Opere
    ml = MediaList(user_id=u_both.id, name="CANARY_PRIVATE_LIST_NAME", visibility="private")
    db.add(ml)
    db.flush()
    db.add(MediaListItem(list_id=ml.id, media_type="book", book_id=None, book_work_id=w_a.id))
    db.add(MediaListItem(list_id=ml.id, media_type="book", book_id=None, book_work_id=w_b.id))

    # Stessa saga contenente entrambe le Opere
    saga = BookSaga(name="Medioevo", normalized_name="medioevo")
    db.add(saga)
    db.flush()
    db.add(BookWorkSaga(saga_id=saga.id, work_id=w_a.id, position=Decimal("1.00")))
    db.add(BookWorkSaga(saga_id=saga.id, work_id=w_b.id, position=Decimal("1.00")))

    db.commit()
    return {
        "admin": admin,
        "u_both": u_both,
        "u_only_a": u_only_a,
        "w_a": w_a.id,
        "w_b": w_b.id,
        "ed_a": ed_a.id,
        "ed_b": ed_b.id,
        "sess_a": sess_a.id,
        "sess_b": sess_b.id,
        "log_a": log_a.id,
        "log_b": log_b.id,
        "ab_a": ab_a.id,
        "ab_b": ab_b.id,
        "q_a": q_a.id,
        "ml_id": ml.id,
        "saga_id": saga.id,
    }


def test_block2b_merge_revert_preserve_post_merge_split_rollback_chain_and_double_revert():
    """
    Test completo Blocco 2B:
    - anteprima soli conteggi + unione con sovrapposizione totale (cicli, 2 letture in corso,
      riletture, abbandoni, formato posseduto, lista, saga, citazioni)
    - errore simulato a metà -> rollback integrale (0 modifiche)
    - confronto prima/dopo unione + aggiunte post-unione + annullamento (stesse righe originali + nuove preservate!)
    - doppio annullamento idempotente
    - self-merge (422), catena A->B->C, vecchio ID risolto a C, blocco revert A->B prima di B->C (409)
    - separazione edizione (split) + revert.
    """
    engine, SessionLocal = _make_sqlite_session()
    with SessionLocal() as db:
        ctx = _seed_rich_two_works_scenario(db)
        w_a, w_b = ctx["w_a"], ctx["w_b"]

        # 1) Self-merge vietato (422)
        with pytest.raises(HTTPException) as exc_self:
            merge_service.merge_book_works(db, source_work_id=w_a, target_work_id=w_a, admin_user_id=1)
        assert exc_self.value.status_code == 422

        # 2) Errore simulato a metà -> rollback completo (0 modifiche rimaste)
        def _boom():
            raise RuntimeError("Simulated mid-merge crash")

        with pytest.raises(RuntimeError):
            merge_service.merge_book_works(
                db, source_work_id=w_a, target_work_id=w_b, admin_user_id=1, _fail_after_step_for_test=_boom
            )
        assert db.get(BookWork, w_a).merged_into_work_id is None
        assert db.get(BookEdition, ctx["ed_a"]).work_id == w_a
        assert db.scalar(select(func.count(BookWorkMergeLedger.id))) == 0

        # Snapshot pre-unione di confronto
        before_ed_a_work = db.get(BookEdition, ctx["ed_a"]).work_id
        before_log_a = (db.get(UserBookLog, ctx["log_a"]).work_id, db.get(UserBookLog, ctx["log_a"]).cycle_number)
        before_sess_a = (db.get(UserBookReadingSession, ctx["sess_a"]).work_id, db.get(UserBookReadingSession, ctx["sess_a"]).cycle_number)
        before_ab_a = (db.get(BookAbandonedAttempt, ctx["ab_a"]).work_id, db.get(BookAbandonedAttempt, ctx["ab_a"]).cycle_number)
        before_own_b_copies = db.execute(select(UserMediaOwnership.copies_count).where(UserMediaOwnership.book_work_id == w_b)).scalar_one()

        # 3) Anteprima soli conteggi
        prev = merge_service.preview_merge_works(db, w_a, w_b)
        assert prev.counts.users_affected == 2
        assert prev.counts.overlapping_users == 1
        assert prev.counts.active_reading_conflicts == 1
        assert prev.counts.logs_count == 1
        assert prev.counts.sessions_count == 1
        assert prev.counts.abandoned_attempts_count == 1

        # 4) Unione A -> B
        res_m = merge_service.merge_book_works(db, source_work_id=w_a, target_work_id=w_b, admin_user_id=1)
        assert res_m.already_merged is False
        assert db.get(BookWork, w_a).merged_into_work_id == w_b
        # Nulla eliminato: 2 log, 2 sessioni in cicli SEPARATI (2 vs 4), 2 abbandoni in cicli SEPARATI (1 vs 3)
        assert db.scalar(select(func.count(UserBookLog.id)).where(UserBookLog.work_id == w_b)) == 2
        s_a = db.get(UserBookReadingSession, ctx["sess_a"])
        s_b = db.get(UserBookReadingSession, ctx["sess_b"])
        assert s_a.work_id == w_b and s_b.work_id == w_b
        assert s_a.cycle_number != s_b.cycle_number  # cicli separati: pagine 80 e 150 mai sommate!
        assert s_a.pages_read == 80 and s_b.pages_read == 150
        # Tracking più recente (tr_both_a, updated_at=t2 > t1) vince come stato attuale
        tr_b_live = db.execute(select(UserBookTracking).where(UserBookTracking.user_id == 2, UserBookTracking.work_id == w_b)).scalar_one()
        assert tr_b_live.current_page == 80
        # Possessi combinati: 1 + 2 = 3 copie
        own_b_live = db.execute(select(UserMediaOwnership).where(UserMediaOwnership.user_id == 2, UserMediaOwnership.book_work_id == w_b)).scalar_one()
        assert own_b_live.copies_count == 3
        # Lista e saga senza errori UNIQUE (1 riga su B)
        assert db.scalar(select(func.count(MediaListItem.id)).where(MediaListItem.list_id == ctx["ml_id"], MediaListItem.book_work_id == w_b)) == 1
        assert db.scalar(select(func.count(BookWorkSaga.id)).where(BookWorkSaga.saga_id == ctx["saga_id"], BookWorkSaga.work_id == w_b)) == 1

        # Verifica che A unita NON compaia più in ricerca locale, ma aggiungere via ID di A porti a B
        loc_after = book_search_service.search_local_books_sync(db, query="nome della rosa")
        assert all(r.existing_work_id != w_a for r in loc_after.results)
        add_via_old = asyncio.run(
            book_ingest_service.add_book_work(db, User(id=3, username="lucia", email="l@ex.it", password_hash="h"), BookWorkAddRequest(existing_work_id=w_a))
        )
        assert add_via_old.work_id == w_b

        # 5) Aggiunte create DOPO l'unione su B -> devono sopravvivere all'annullamento!
        post_log = UserBookLog(user_id=2, book_id=None, work_id=w_b, edition_id=ctx["ed_b"], cycle_number=5, rating=10.0, notes="Creato dopo unione")
        post_quote = BookQuote(user_id=2, book_id=None, work_id=w_b, quote_text="Citazione dopo unione")
        db.add_all([post_log, post_quote])
        db.commit()
        post_log_id, post_quote_id = post_log.id, post_quote.id

        # 6) Annullamento (revert) -> ripristina A e B esattamente come prima + preserva post_log e post_quote!
        rev1 = revert_service.revert_merge_ledger_entry(db, ledger_id=res_m.ledger_id, admin_user_id=1)
        assert rev1.already_reverted is False
        assert db.get(BookWork, w_a).merged_into_work_id is None
        assert db.get(BookEdition, ctx["ed_a"]).work_id == before_ed_a_work
        assert (db.get(UserBookLog, ctx["log_a"]).work_id, db.get(UserBookLog, ctx["log_a"]).cycle_number) == before_log_a
        assert (db.get(UserBookReadingSession, ctx["sess_a"]).work_id, db.get(UserBookReadingSession, ctx["sess_a"]).cycle_number) == before_sess_a
        assert (db.get(BookAbandonedAttempt, ctx["ab_a"]).work_id, db.get(BookAbandonedAttempt, ctx["ab_a"]).cycle_number) == before_ab_a
        # Possessi, liste, saghe e tracking entrambi ripristinati
        assert db.execute(select(UserMediaOwnership.copies_count).where(UserMediaOwnership.book_work_id == w_b)).scalar_one() == before_own_b_copies
        assert db.execute(select(UserMediaOwnership.copies_count).where(UserMediaOwnership.book_work_id == w_a)).scalar_one() == 1
        assert db.scalar(select(func.count(MediaListItem.id)).where(MediaListItem.list_id == ctx["ml_id"])) == 2
        assert db.scalar(select(func.count(BookWorkSaga.id)).where(BookWorkSaga.saga_id == ctx["saga_id"])) == 2
        assert db.execute(select(UserBookTracking.current_page).where(UserBookTracking.user_id == 2, UserBookTracking.work_id == w_a)).scalar_one() == 80
        assert db.execute(select(UserBookTracking.current_page).where(UserBookTracking.user_id == 2, UserBookTracking.work_id == w_b)).scalar_one() == 150
        # Dati creati DOPO l'unione conservati su B!
        assert db.get(UserBookLog, post_log_id) is not None and db.get(UserBookLog, post_log_id).work_id == w_b
        assert db.get(BookQuote, post_quote_id) is not None and db.get(BookQuote, post_quote_id).work_id == w_b

        # 7) Doppio annullamento -> idempotente (non cambia nulla)
        rev2 = revert_service.revert_merge_ledger_entry(db, ledger_id=res_m.ledger_id, admin_user_id=1)
        assert rev2.already_reverted is True

        # 8) Catena A -> B poi B -> C: vecchio ID di A porta a C; revert A->B bloccato finché B->C non è annullato!
        w_c = BookWork(canonical_title="Opera C", normalized_title="opera c", authors=["Umberto Eco"], primary_author_norm="umberto eco")
        db.add(w_c)
        db.commit()
        m_ab = merge_service.merge_book_works(db, source_work_id=w_a, target_work_id=w_b, admin_user_id=1)
        m_bc = merge_service.merge_book_works(db, source_work_id=w_b, target_work_id=w_c.id, admin_user_id=1)
        # Aggiunta usando ID fonte appartenuto ad A -> porta a C!
        res_via_a_src = asyncio.run(
            book_ingest_service.add_book_work(
                db,
                User(id=1, username="admin_su", email="su@ex.it", password_hash="h"),
                BookWorkAddRequest(external_data=BookWorkExternalInput(source="apple_books", apple_track_id="apple_a_1", title="Ed A")),
            )
        )
        assert res_via_a_src.work_id == w_c.id
        # Tentativo di annullare A->B prima di B->C -> 409 chiaro
        with pytest.raises(HTTPException) as exc_chain:
            revert_service.revert_merge_ledger_entry(db, ledger_id=m_ab.ledger_id, admin_user_id=1)
        assert exc_chain.value.status_code == 409
        # Annulla B->C e poi A->B -> entrambi riescono
        revert_service.revert_merge_ledger_entry(db, ledger_id=m_bc.ledger_id, admin_user_id=1)
        revert_service.revert_merge_ledger_entry(db, ledger_id=m_ab.ledger_id, admin_user_id=1)
        assert db.get(BookWork, w_a).merged_into_work_id is None
        assert db.get(BookWork, w_b).merged_into_work_id is None

        # 9) Separazione edizione (split) + anteprima + annullamento
        ed_extra = BookEdition(work_id=w_b, title="Edizione Separabile", format="audiobook", source="manual")
        db.add(ed_extra)
        db.commit()
        sp_prev = split_service.preview_split_editions(db, w_b, [ed_extra.id])
        assert sp_prev.remaining_editions_count == 1
        sp_res = split_service.split_book_editions(db, source_work_id=w_b, edition_ids=[ed_extra.id], admin_user_id=1)
        assert db.get(BookEdition, ed_extra.id).work_id == sp_res.target_work_id
        revert_service.revert_merge_ledger_entry(db, ledger_id=sp_res.ledger_id, admin_user_id=1)
        assert db.get(BookEdition, ed_extra.id).work_id == w_b

    engine.dispose()


def test_block2b_privacy_canary_403_non_admin_source_purge_and_o1_proposals_queries():
    """
    Verifica:
    - 403 per utenti non Admin su ogni endpoint `/admin/books/*`
    - Test canarino: ZERO testi personali altrui in risposte Admin e in `reversal_snapshot`
    - `reversal_snapshot` MAI esposto in `/admin/books/merge-ledger`
    - Citazioni Libri in `/admin/media/quotes` mascherate `***` e `403` in modifica
    - Modifica `italy_release_date` comune e `purge-source-content` per singola fonte
    - Numero di query SQL COSTANTE `O(1)` su `/admin/books/merge-proposals` con 3 vs 25 proposte.
    """
    engine, SessionLocal = _make_sqlite_session()
    with SessionLocal() as db:
        ctx = _seed_rich_two_works_scenario(db)
        w_a, w_b = ctx["w_a"], ctx["w_b"]
        prop = BookWorkMergeProposal(left_work_id=min(w_a, w_b), right_work_id=max(w_a, w_b), match_reason="same_title_author")
        db.add(prop)
        db.commit()
        prop_id = prop.id

    def _get_db():
        s = SessionLocal()
        try:
            yield s
        finally:
            s.close()

    def _as_user(uid: int):
        def _dep():
            with SessionLocal() as s:
                u = s.get(User, uid)
                s.expunge(u)
                return u
        return _dep

    test_app = FastAPI()
    test_app.include_router(admin_router)
    test_app.dependency_overrides[deps.get_db] = _get_db

    # 1) Utente normale -> 403 su OGNI endpoint /admin/books/*
    test_app.dependency_overrides[deps.get_current_app_user] = _as_user(2)
    test_app.dependency_overrides[deps.get_current_user] = _as_user(2)
    client = TestClient(test_app)
    for method, url, body in (
        ("GET", "/admin/books/merge-proposals", None),
        ("POST", f"/admin/books/merge-proposals/{prop_id}/approve", {}),
        ("POST", f"/admin/books/merge-proposals/{prop_id}/dismiss", None),
        ("GET", f"/admin/books/works/merge-preview?source_work_id={w_a}&target_work_id={w_b}", None),
        ("POST", "/admin/books/works/merge", {"source_work_id": w_a, "target_work_id": w_b}),
        ("GET", f"/admin/books/works/split-preview?source_work_id={w_a}&edition_ids={ctx['ed_a']}", None),
        ("POST", "/admin/books/works/split-edition", {"source_work_id": w_a, "edition_ids": [ctx["ed_a"]]}),
        ("GET", "/admin/books/merge-ledger", None),
        ("POST", "/admin/books/merge-ledger/1/revert", None),
        ("PATCH", f"/admin/books/works/{w_a}/italy-release-date", {"italy_release_date": "2026-05-01"}),
        ("GET", "/admin/books/purge-source-content/preview?source=apple_books", None),
        ("POST", "/admin/books/purge-source-content", {"source": "apple_books", "action": "clear", "confirm": True}),
    ):
        r = client.request(method, url, json=body)
        assert r.status_code == 403, f"Expected 403 on {method} {url}, got {r.status_code}"

    # 2) Superuser -> test canarino su tutti gli endpoint + citazioni Libri mascherate '***' e 403 modifica
    test_app.dependency_overrides[deps.get_current_app_user] = _as_user(1)
    test_app.dependency_overrides[deps.get_current_user] = _as_user(1)
    canaries = [
        "CANARY_PRIVATE_NOTE_A",
        "CANARY_PRIVATE_NOTE_B",
        "CANARY_PUBLIC_NOTE_A",
        "CANARY_PUBLIC_NOTE_B",
        "CANARY_SESSION_NOTE_A",
        "CANARY_QUOTE_USER2_A",
        "CANARY_QUOTE_USER2_B",
        "CANARY_PRIVATE_LIST_NAME",
    ]
    responses_text: List[str] = []
    r_props = client.get("/admin/books/merge-proposals")
    assert r_props.status_code == 200
    responses_text.append(r_props.text)

    r_prev = client.get(f"/admin/books/works/merge-preview?source_work_id={w_a}&target_work_id={w_b}")
    assert r_prev.status_code == 200
    responses_text.append(r_prev.text)

    r_merge = client.post(f"/admin/books/merge-proposals/{prop_id}/approve", json={"target_work_id": w_b})
    assert r_merge.status_code == 200
    responses_text.append(r_merge.text)

    r_led = client.get("/admin/books/merge-ledger")
    assert r_led.status_code == 200
    assert "reversal_snapshot" not in r_led.text
    responses_text.append(r_led.text)

    r_quotes = client.get("/admin/media/quotes")
    assert r_quotes.status_code == 200
    book_q_rows = [row for row in r_quotes.json() if row["media_type"] == "book"]
    assert len(book_q_rows) == 2
    assert all(row["quote_text"] == "***" and row["is_text_masked"] is True for row in book_q_rows)
    responses_text.append(r_quotes.text)

    # Anti-deduzione ricerca su testo citazione libro altrui -> 0 risultati
    r_q_search = client.get("/admin/media/quotes?q=CANARY_QUOTE_USER2_A")
    assert r_q_search.status_code == 200
    assert r_q_search.json() == []

    # 403 sulla modifica di citazione Libro altrui
    r_q_patch = client.patch(f"/admin/media/quotes/book/{ctx['q_a']}", json={"quote_text": "hack"})
    assert r_q_patch.status_code == 403

    # Verifica 0 leak in TUTTE le risposte e dentro `reversal_snapshot` in DB!
    combined = "\n".join(responses_text)
    for c in canaries:
        assert c not in combined, f"Leak canarino {c} in risposta Admin!"
    with SessionLocal() as db:
        snap_str = str(db.execute(select(BookWorkMergeLedger.reversal_snapshot)).scalars().all())
        for c in canaries:
            assert c not in snap_str, f"Leak canarino {c} in reversal_snapshot!"

        # 3) Modifica `italy_release_date` comune e `purge-source-content` (anteprima + conferma + protezione manuali/utente)
        r_date = client.patch(f"/admin/books/works/{w_b}/italy-release-date", json={"italy_release_date": "1980-10-01"})
        assert r_date.status_code == 200
        assert db.get(BookWork, w_b).italy_release_date == date(1980, 10, 1)

        # Aggiungi un libro manuale + copertina personalizzata utente su tracking per verificare che NON vengano mai toccati
        w_manual = BookWork(
            canonical_title="Libro Manuale",
            normalized_title="libro manuale",
            authors=["Autore Manuale"],
            primary_author_norm="autore manuale",
            overview="Trama scritta a mano",
            overview_source="manual",
            default_cover_url="https://example.org/manual-cover.jpg",
            cover_source="manual",
        )
        db.add(w_manual)
        db.flush()
        ed_manual = BookEdition(
            work_id=w_manual.id,
            title="Ed Manuale",
            format="paper",
            source="manual",
            cover_url="https://example.org/manual-cover.jpg",
            cover_source="manual",
        )
        db.add(ed_manual)
        tr_u2 = db.execute(select(UserBookTracking).where(UserBookTracking.user_id == 2, UserBookTracking.work_id == w_b)).scalar_one()
        tr_u2.custom_poster_path = "https://cdn.example.org/user-chosen-cover.jpg"
        tr_u2.custom_backdrop_path = "https://cdn.example.org/user-chosen-bg.jpg"
        db.commit()
        w_manual_id, ed_manual_id, tr_u2_id = w_manual.id, ed_manual.id, tr_u2.id

        # Anteprima in sola lettura
        r_prev_purge = client.get("/admin/books/purge-source-content/preview?source=apple_books&target_overview=true&target_cover=true")
        assert r_prev_purge.status_code == 200
        prev_data = r_prev_purge.json()
        assert prev_data["works_overview_affected"] == 1
        assert prev_data["works_cover_affected"] == 1
        assert prev_data["editions_cover_affected"] == 1
        assert prev_data["distinct_works_affected"] >= 1
        assert prev_data["preserves_user_custom_covers"] is True
        assert prev_data["preserves_manual_entries"] is True

        # Senza `confirm` o con `confirm=False` -> 422 e 0 modifiche
        r_no_conf = client.post("/admin/books/purge-source-content", json={"source": "apple_books", "action": "clear"})
        assert r_no_conf.status_code == 422
        r_false_conf = client.post("/admin/books/purge-source-content", json={"source": "apple_books", "action": "clear", "confirm": False})
        assert r_false_conf.status_code == 422
        assert db.get(BookWork, w_a).overview == "Trama Apple"

        # Fonte `manual` rifiutata con 422 sia in preview sia in purge
        assert client.get("/admin/books/purge-source-content/preview?source=manual").status_code == 422
        assert client.post("/admin/books/purge-source-content", json={"source": "manual", "action": "clear", "confirm": True}).status_code == 422

        # Esecuzione confermata SOLO su `apple_books`
        r_purge = client.post(
            "/admin/books/purge-source-content",
            json={"source": "apple_books", "action": "clear", "confirm": True, "target_overview": True, "target_cover": True},
        )
        assert r_purge.status_code == 200
        pdata = r_purge.json()
        assert pdata["works_overview_updated"] == 1
        assert pdata["works_cover_updated"] == 1
        assert pdata["editions_cover_updated"] == 1
        assert pdata["distinct_works_updated"] >= 1
        db.expire_all()
        # Open Library, dati manuali e copertine scelte dall'utente NON sono stati toccati!
        assert db.get(BookWork, w_b).overview == "Trama OL"
        assert db.get(BookEdition, ctx["ed_b"]).cover_source == "open_library"
        assert db.get(BookWork, w_manual_id).overview == "Trama scritta a mano"
        assert db.get(BookWork, w_manual_id).default_cover_url == "https://example.org/manual-cover.jpg"
        assert db.get(BookEdition, ed_manual_id).cover_url == "https://example.org/manual-cover.jpg"
        assert db.get(UserBookTracking, tr_u2_id).custom_poster_path == "https://cdn.example.org/user-chosen-cover.jpg"
        assert db.get(UserBookTracking, tr_u2_id).custom_backdrop_path == "https://cdn.example.org/user-chosen-bg.jpg"

    # 4) Query SQL costanti O(1) sull'elenco proposte con 3 vs 25 proposte
    def _seed_proposals(n: int):
        eng_q, SL_q = _make_sqlite_session()
        with SL_q() as d:
            works = [
                BookWork(canonical_title=f"W{i}", normalized_title=f"w{i}", authors=["A"], primary_author_norm="a")
                for i in range(n + 1)
            ]
            d.add_all(works)
            d.flush()
            for i in range(n):
                d.add(BookWorkMergeProposal(left_work_id=works[0].id, right_work_id=works[i + 1].id, match_reason="same_title_author"))
            d.commit()
        return eng_q, SL_q

    eng3, sl3 = _seed_proposals(3)
    eng25, sl25 = _seed_proposals(25)
    try:
        from backend.tests.sql_query_counter import count_sql_queries

        with count_sql_queries(eng3) as c3, sl3() as d3:
            p3 = books_admin_service.list_merge_proposals_page(d3, status_filter="pending", limit=20)
        with count_sql_queries(eng25) as c25, sl25() as d25:
            p25 = books_admin_service.list_merge_proposals_page(d25, status_filter="pending", limit=20)
        assert len(p3.items) == 3
        assert len(p25.items) == 20 and p25.has_more is True and p25.next_cursor is not None
        assert c3.count == c25.count <= 4, f"Query non costanti: 3->{c3.count}, 25->{c25.count}"
    finally:
        eng3.dispose()
        eng25.dispose()
    engine.dispose()


def test_pg17_concurrent_two_admins_and_double_tap_merge_zero_corruption():
    """
    Su PostgreSQL 17 (`test-smart`, `vita_test`): due Admin contemporanei + doppio tocco
    chiamano `merge_book_works(source, target)` nello stesso istante ->
    1 sola voce nel registro, 0 errori, stato consistente, pulizia completa finale.
    """
    import backend.core.database as core_db

    with core_db.engine.connect() as conn:
        db_name, db_user = conn.execute(text("SELECT current_database(), current_user")).one()
        if db_name != "test-smart" or db_user != "vita_test":
            pytest.skip(f"Target non è test-smart/vita_test ({db_name}/{db_user})")
        admins = list(conn.execute(text("SELECT id FROM users WHERE is_superuser = true AND deleted_at IS NULL ORDER BY id LIMIT 2")).scalars().all())
        if not admins:
            pytest.skip("Nessun superuser attivo su test-smart")
        admin1 = int(admins[0])
        admin2 = int(admins[1]) if len(admins) > 1 else admin1

    marker = "__TMP_2B_CONC_MERGE__"
    src_id = None
    tgt_id = None
    try:
        with core_db.SessionLocal() as db:
            w_src = BookWork(canonical_title=f"{marker}_SRC", normalized_title="tmp 2b src", authors=["Aut"], primary_author_norm="aut")
            w_tgt = BookWork(canonical_title=f"{marker}_TGT", normalized_title="tmp 2b tgt", authors=["Aut"], primary_author_norm="aut")
            db.add_all([w_src, w_tgt])
            db.flush()
            db.add(BookEdition(work_id=w_src.id, title="Ed Src", format="paper", source="manual"))
            db.add(BookEdition(work_id=w_tgt.id, title="Ed Tgt", format="paper", source="manual"))
            db.commit()
            src_id, tgt_id = w_src.id, w_tgt.id

        def _worker(aid: int):
            with core_db.SessionLocal() as s:
                return merge_service.merge_book_works(s, source_work_id=src_id, target_work_id=tgt_id, admin_user_id=aid)

        # 2 Admin contemporanei + doppio tocco (4 chiamate parallele sulla stessa coppia)
        with ThreadPoolExecutor(max_workers=4) as pool:
            futs = [pool.submit(_worker, admin1), pool.submit(_worker, admin2), pool.submit(_worker, admin1), pool.submit(_worker, admin2)]
            results = [f.result() for f in futs]

        ledger_ids = {r.ledger_id for r in results}
        assert len(ledger_ids) == 1
        assert sum(1 for r in results if not r.already_merged) == 1
        assert sum(1 for r in results if r.already_merged) == 3

        with core_db.SessionLocal() as db:
            assert db.get(BookWork, src_id).merged_into_work_id == tgt_id
            assert db.scalar(select(func.count(BookEdition.id)).where(BookEdition.work_id == tgt_id)) == 2
            assert db.scalar(select(func.count(BookWorkMergeLedger.id)).where(BookWorkMergeLedger.source_work_id == src_id)) == 1
    finally:
        with core_db.engine.begin() as conn:
            conn.execute(text("DELETE FROM book_work_merge_ledger WHERE target_work_id IN (SELECT id FROM book_works WHERE canonical_title LIKE :m) OR source_work_id IN (SELECT id FROM book_works WHERE canonical_title LIKE :m)"), {"m": f"{marker}%"})
            conn.execute(text("DELETE FROM book_editions WHERE work_id IN (SELECT id FROM book_works WHERE canonical_title LIKE :m)"), {"m": f"{marker}%"})
            conn.execute(text("DELETE FROM book_works WHERE canonical_title LIKE :m"), {"m": f"{marker}%"})
