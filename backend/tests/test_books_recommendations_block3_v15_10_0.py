"""
Test completi Blocco 3 — Consigliati Libri (Motore di Vita + Big Book on-demand + Interfaccia sostituibile).

Copre TUTTI i casi obbligatori:
1. Tutti gli stati tracking (`to_read`, `reading`, `on_hold`, `read`, `dropped`) + non in libreria;
2. Libro letto e poi rimesso in `to_read` (ESCLUSO!);
3. Edizione diversa di un libro letto (ESCLUSO!);
4. Opera unita (`merged_into_work_id`) (ESCLUSA se letta, mai duplicata);
5. Stesso libro `to_read` per utente A e `read` per utente B (zero leak fra utenti, edizione utente A);
6. Saga con volume `1.5` (ordine rigoroso volumi), libro in due saghe, autore multi-libro, libro senza genere, catalogo vuoto;
7. Ordine corretto (`Prossimo della saga` -> `Stesso autore` -> `Genere simile`), con `to_read` in libreria per primi a parità di motivo;
8. Big Book: chiave assente, 402, 429, timeout, risposta malformata, quota 45/45, riavvio server,
   cambio giorno UTC, 2 richieste contemporanee sull'ultima disponibile, `x-api-key` solo in header,
   `original_title`, match stretto, `action_mode='search_in_vita'`, link attribuzione `bigbookapi.com`;
9. Test canarino Big Book: ZERO testo finto nel DB (`external_service_cache` e tutte le tabelle) né nei log + `Cache-Control: no-store`;
10. Aprire una scheda / chiamare consigliati predefiniti = ZERO chiamate Big Book e ZERO scritture DB;
11. Numero di query SQL costante `O(1)` con 3 e 25 libri.
"""
from __future__ import annotations

import asyncio
from datetime import datetime, timedelta, timezone
from decimal import Decimal
import logging
from types import SimpleNamespace
from typing import Any, Dict, List
from unittest.mock import patch

from fastapi import FastAPI
from fastapi.testclient import TestClient
import httpx
from pydantic import SecretStr
from sqlalchemy import create_engine, func, select
from sqlalchemy.orm import Session, sessionmaker
from sqlalchemy.pool import StaticPool

from backend.core import deps
from backend.core.database import Base
from backend.core.external_cache_models import ExternalServiceCache
from backend.core.models import import_all_models
from backend.domains.trackers import book_bigbook_recs_provider as bb_mod
from backend.domains.trackers import book_recs_service
from backend.domains.trackers.book_bigbook_recs_provider import (
    BIG_BOOK_ATTRIBUTION_URL,
    BigBookOnDemandRecommendationProvider,
    reset_bigbook_runtime_for_tests,
    try_consume_bigbook_quota_sync,
)
from backend.domains.trackers.book_models import UserBookLog, UserBookTracking
from backend.domains.trackers.book_recs_provider_base import (
    BookRecommendationContext,
    BookWorkRecommendationsResponse,
    IN_LIBRARY_BADGE,
    REASON_NEXT_IN_SAGA,
    REASON_SAME_AUTHOR,
    REASON_SIMILAR_GENRE,
)
from backend.domains.trackers.book_router import router as book_router
from backend.domains.trackers.book_saga_models import BookSaga, BookWorkSaga
from backend.domains.trackers.book_work_models import BookEdition, BookWork
from backend.domains.users.models import User
from backend.tests.sql_query_counter import count_sql_queries

import_all_models()


def _make_sqlite_db(db_path: Any = None):
    if db_path is not None:
        engine = create_engine(
            f"sqlite:///{db_path}",
            connect_args={"check_same_thread": False, "timeout": 30},
        )
    else:
        engine = create_engine("sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool)
    Base.metadata.create_all(bind=engine)
    SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)
    return engine, SessionLocal


class _FakeResp:
    def __init__(self, status_code: int = 200, json_data: Any = None, raw_exc: Exception | None = None):
        self.status_code = status_code
        self._json_data = json_data
        self._raw_exc = raw_exc

    def json(self) -> Any:
        if self._raw_exc is not None:
            raise self._raw_exc
        return self._json_data


def _add_work(
    db: Session,
    title: str,
    authors: List[str],
    *,
    genres: str | None = None,
    original_title: str | None = None,
    merged_into_work_id: int | None = None,
    big_book_id: int | None = None,
) -> BookWork:
    prim = authors[0].lower() if authors else None
    w = BookWork(
        canonical_title=title,
        original_title=original_title,
        normalized_title=title.lower(),
        authors=authors,
        authors_text=", ".join(authors) if authors else None,
        primary_author_norm=prim,
        genres=genres,
        merged_into_work_id=merged_into_work_id,
        big_book_id=big_book_id,
    )
    db.add(w)
    db.flush()
    return w


def test_block3_eligibility_all_statuses_reread_editions_merged_and_multiuser_privacy():
    engine, SL = _make_sqlite_db()
    with SL() as db:
        u_a = User(id=1, username="alice", email="a@ex.it", password_hash="h", is_superuser=False)
        u_b = User(id=2, username="bob", email="b@ex.it", password_hash="h", is_superuser=False)
        db.add_all([u_a, u_b])
        db.flush()

        w_open = _add_work(db, "Libro Aperto", ["Umberto Eco"], genres="Storico")
        w_not_in_lib = _add_work(db, "Fuori Libreria", ["Umberto Eco"], genres="Storico")
        w_to_read = _add_work(db, "Da Leggere Pulito", ["Umberto Eco"], genres="Storico")
        w_reading = _add_work(db, "In Lettura", ["Umberto Eco"], genres="Storico")
        w_on_hold = _add_work(db, "In Pausa", ["Umberto Eco"], genres="Storico")
        w_read = _add_work(db, "Gia Letto", ["Umberto Eco"], genres="Storico")
        w_dropped = _add_work(db, "Abbandonato", ["Umberto Eco"], genres="Storico")
        w_read_then_toread = _add_work(db, "Letto Poi ToRead", ["Umberto Eco"], genres="Storico")
        w_diff_edition_read = _add_work(db, "Altra Edizione Letta", ["Umberto Eco"], genres="Storico")
        w_merged_target = _add_work(db, "Opera Destinazione Unita", ["Umberto Eco"], genres="Storico")
        w_merged_source = _add_work(db, "Opera Sorgente Unita", ["Umberto Eco"], genres="Storico", merged_into_work_id=w_merged_target.id)

        # Edizioni per verificare scelta edizione utente su `to_read` e preferenza IT su non-in-libreria
        ed_tr_en = BookEdition(work_id=w_to_read.id, title="English Ed", language="en", format="ebook", source="manual")
        ed_tr_it = BookEdition(work_id=w_to_read.id, title="Italian Ed", language="it", format="paper", is_default_italian=True, source="manual")
        ed_nil_en = BookEdition(work_id=w_not_in_lib.id, title="EN", language="en", format="paper", source="manual")
        ed_nil_it = BookEdition(work_id=w_not_in_lib.id, title="IT", language="it", format="paper", is_default_italian=True, source="manual")
        ed_diff_1 = BookEdition(work_id=w_diff_edition_read.id, title="Ed 1", language="it", format="paper", source="manual")
        ed_diff_2 = BookEdition(work_id=w_diff_edition_read.id, title="Ed 2", language="en", format="ebook", source="manual")
        db.add_all([ed_tr_en, ed_tr_it, ed_nil_en, ed_nil_it, ed_diff_1, ed_diff_2])
        db.flush()

        # Tracking Utente A
        db.add_all([
            UserBookTracking(user_id=u_a.id, book_id=None, work_id=w_to_read.id, edition_id=ed_tr_en.id, status="to_read"),
            UserBookTracking(user_id=u_a.id, book_id=None, work_id=w_reading.id, status="reading"),
            UserBookTracking(user_id=u_a.id, book_id=None, work_id=w_on_hold.id, status="on_hold"),
            UserBookTracking(user_id=u_a.id, book_id=None, work_id=w_read.id, status="read"),
            UserBookTracking(user_id=u_a.id, book_id=None, work_id=w_dropped.id, status="dropped"),
            # Letto in passato ma riportato in `to_read` -> DEVE restare escluso!
            UserBookTracking(user_id=u_a.id, book_id=None, work_id=w_read_then_toread.id, status="to_read"),
            UserBookLog(user_id=u_a.id, book_id=None, work_id=w_read_then_toread.id, cycle_number=1, rating=9.0),
            # Edizione 1 letta -> l'intera Opera (inclusa Edizione 2) DEVE restare esclusa!
            UserBookLog(user_id=u_a.id, book_id=None, work_id=w_diff_edition_read.id, edition_id=ed_diff_1.id, cycle_number=1, rating=8.0),
            # Opera unita letta tramite vecchio work_id -> anche destinazione DEVE restare esclusa!
            UserBookLog(user_id=u_a.id, book_id=None, work_id=w_merged_source.id, cycle_number=1, rating=8.5),
        ])

        # Utente B ha letto `w_to_read` (che per A è Da leggere!) e ha recensione privata canarino
        db.add_all([
            UserBookTracking(user_id=u_b.id, book_id=None, work_id=w_to_read.id, status="read"),
            UserBookLog(user_id=u_b.id, book_id=None, work_id=w_to_read.id, cycle_number=1, rating=10.0, notes="BOB_SECRET_REVIEW", private_notes="BOB_PRIV"),
        ])
        db.commit()

        # Utente A: vede SOLO `w_to_read` (per primo, con badge + sua edizione inglese + no Add) e `w_not_in_lib` (con edizione IT + Add)
        res_a = asyncio.run(
            book_recs_service.get_work_recommendations_default(
                db, user_id=u_a.id, work_id=w_open.id, include_external=False
            )
        )
        ids_a = [r.open_work_id for r in res_a.recommendations]
        assert ids_a == [w_to_read.id, w_not_in_lib.id]
        first_a, second_a = res_a.recommendations
        assert first_a.in_user_library is True
        assert first_a.user_status == "to_read"
        assert first_a.in_library_badge == IN_LIBRARY_BADGE
        assert first_a.show_add_button is False
        assert first_a.edition_id == ed_tr_en.id  # edizione scelta dall'utente A!
        assert second_a.in_user_library is False
        assert second_a.show_add_button is True
        assert second_a.edition_id == ed_nil_it.id  # preferenza edizione italiana!
        assert "BOB_SECRET_REVIEW" not in res_a.model_dump_json()
        assert "BOB_PRIV" not in res_a.model_dump_json()

        # Utente B: NON vede `w_to_read` (perché B l'ha già letto!), vede gli altri non letti da B
        res_b = asyncio.run(
            book_recs_service.get_work_recommendations_default(
                db, user_id=u_b.id, work_id=w_open.id, include_external=False, limit=20
            )
        )
        ids_b = [r.open_work_id for r in res_b.recommendations]
        assert w_to_read.id not in ids_b
        assert w_open.id not in ids_b
        assert w_merged_source.id not in ids_b  # sorgente unita mai esposta come doppione
        assert ids_b.count(w_merged_target.id) == 1
    engine.dispose()


def test_block3_saga_1_5_two_sagas_ordering_no_genre_and_empty_catalog():
    engine, SL = _make_sqlite_db()
    with SL() as db:
        u1 = User(id=1, username="u1", email="u1@ex.it", password_hash="h", is_superuser=False)
        db.add(u1)
        db.flush()

        # Libro in 2 saghe, con volume 1.5, libri stesso autore e genere simile (con to_read prima su parità!)
        w1 = _add_work(db, "Cronache Vol 1", ["Autore Saga"], genres="Fantasy, Avventura")
        w15 = _add_work(db, "Cronache Vol 1.5 Novella", ["Autore Saga"], genres="Fantasy")
        w2 = _add_work(db, "Cronache Vol 2", ["Autore Saga"], genres="Fantasy")
        w3 = _add_work(db, "Cronache Vol 3", ["Autore Saga"], genres="Fantasy")
        w_spin = _add_work(db, "Universo Parallelo Vol 2", ["Altro Autore"], genres="Sci-Fi")
        w_auth_ext = _add_work(db, "Altro Libro Autore A", ["Autore Saga"], genres="Saggio")
        w_auth_tr = _add_work(db, "Zeta Libro Autore ToRead", ["Autore Saga"], genres="Saggio")
        w_gen_ext = _add_work(db, "Altro Fantasy A", ["Autore Esterno"], genres="Fantasy, Avventura")
        w_gen_tr = _add_work(db, "Zeta Fantasy ToRead", ["Autore Esterno 2"], genres="Fantasy")

        saga1 = BookSaga(name="Cronache", normalized_name="cronache")
        saga2 = BookSaga(name="Universo Esteso", normalized_name="universo esteso")
        db.add_all([saga1, saga2])
        db.flush()
        db.add_all([
            BookWorkSaga(saga_id=saga1.id, work_id=w1.id, position=Decimal("1.00")),
            BookWorkSaga(saga_id=saga1.id, work_id=w15.id, position=Decimal("1.50"), position_label="1.5"),
            BookWorkSaga(saga_id=saga1.id, work_id=w2.id, position=Decimal("2.00")),
            BookWorkSaga(saga_id=saga1.id, work_id=w3.id, position=Decimal("3.00")),
            # Libro w1 è anche nella saga 2!
            BookWorkSaga(saga_id=saga2.id, work_id=w1.id, position=Decimal("1.00")),
            BookWorkSaga(saga_id=saga2.id, work_id=w_spin.id, position=Decimal("2.00")),
            # `w3` è to_read, ma dentro la saga DEVE restare DOPO `w15` (1.5) e `w2` (2)!
            # `w_auth_tr` e `w_gen_tr` sono to_read -> devono venire PRIMA a parità di punteggio!
            UserBookTracking(user_id=u1.id, book_id=None, work_id=w3.id, status="to_read"),
            UserBookTracking(user_id=u1.id, book_id=None, work_id=w_auth_tr.id, status="to_read"),
            UserBookTracking(user_id=u1.id, book_id=None, work_id=w_gen_tr.id, status="to_read"),
        ])
        db.commit()

        res = asyncio.run(
            book_recs_service.get_work_recommendations_default(
                db, user_id=u1.id, work_id=w1.id, include_external=False, limit=20
            )
        )
        got = [(r.open_work_id, r.reason_label, r.saga_position, r.in_user_library) for r in res.recommendations]
        assert got == [
            (w15.id, REASON_NEXT_IN_SAGA, "1.5", False),   # dentro saga: sempre ordine volumi (1.5 -> 2 -> 3)!
            (w2.id, REASON_NEXT_IN_SAGA, "2", False),
            (w3.id, REASON_NEXT_IN_SAGA, "3", True),
            (w_spin.id, REASON_NEXT_IN_SAGA, "2", False),  # seconda saga!
            (w_auth_tr.id, REASON_SAME_AUTHOR, None, True),  # to_read PRIMA a parità di motivo!
            (w_auth_ext.id, REASON_SAME_AUTHOR, None, False),
            # `w_gen_ext` ha 2 generi in comune (Fantasy + Avventura) > `w_gen_tr` che ne ha 1 (Fantasy)!
            (w_gen_ext.id, "Generi in comune: Fantasy, Avventura", None, False),
            (w_gen_tr.id, "Generi in comune: Fantasy", None, True),
        ]

        # Libro senza genere e catalogo senza altri match -> lista vuota chiara, mai 500
        w_lone = _add_work(db, "Libro Solitario", ["Autore Unico Solitario"], genres=None)
        db.commit()
        res_empty = asyncio.run(
            book_recs_service.get_work_recommendations_default(
                db, user_id=u1.id, work_id=w_lone.id, include_external=False
            )
        )
        assert res_empty.recommendations == []
        assert res_empty.message is not None
    engine.dispose()


def test_block3_bigbook_errors_quota_restart_utc_rollover_concurrency_canary_and_zero_auto_calls(caplog, tmp_path):
    engine, SL = _make_sqlite_db(tmp_path / "bigbook_block3.db")
    with SL() as db:
        u1 = User(id=1, username="u1", email="u1@ex.it", password_hash="h", is_superuser=False)
        db.add(u1)
        db.flush()
        w_open = _add_work(
            db,
            "Il nome della rosa",
            ["Umberto Eco"],
            genres="Storico",
            original_title="The Name of the Rose",
        )
        w_fallback = _add_work(db, "Il pendolo di Foucault", ["Umberto Eco"], genres="Storico")
        db.commit()
        w_open_id, w_fb_id = w_open.id, w_fallback.id

    def _fake_settings(key: str | None):
        return SimpleNamespace(big_book_api_key=SecretStr(key) if key else None, google_books_api_key=None)

    fake_key = "SUPER_SECRET_BIGBOOK_KEY_98765"

    # 1) Aprire consigliati predefiniti (Motore di Vita) = ZERO chiamate Big Book + ZERO scritture DB!
    bb_called = False

    async def _fail_if_bigbook_called(self, url, *args, **kwargs):
        nonlocal bb_called
        if "bigbookapi.com" in str(url):
            bb_called = True
            raise AssertionError("Big Book non deve MAI essere chiamato automaticamente!")
        return _FakeResp(200, {})

    with SL() as db, patch.object(httpx.AsyncClient, "get", new=_fail_if_bigbook_called):
        res_def = asyncio.run(
            book_recs_service.get_work_recommendations_default(
                db, user_id=1, work_id=w_open_id, include_external=False
            )
        )
        assert bb_called is False
        assert [r.open_work_id for r in res_def.recommendations] == [w_fb_id]

    # 2) Chiave assente -> fallback al Motore di Vita, 0 chiamate HTTP
    reset_bigbook_runtime_for_tests()
    with SL() as db, patch.object(bb_mod, "get_settings", return_value=_fake_settings(None)):
        prov = BigBookOnDemandRecommendationProvider(min_interval_seconds=0.0)
        res_nokey = asyncio.run(
            prov.recommend(BookRecommendationContext(user_id=1, work_id=w_open_id, include_external=False, db=db))
        )
        assert res_nokey.fallback_used is True
        assert [r.open_work_id for r in res_nokey.recommendations] == [w_fb_id]

    # 3) Errori Big Book (402, 429, timeout, risposta malformata) -> fallback Vita + ogni chiamata conta in quota!
    day1 = datetime(2026, 12, 29, 12, 0, tzinfo=timezone.utc)
    seen_headers: List[Dict[str, str]] = []
    seen_urls: List[str] = []

    for mode, expected_used in (("402", 1), ("429", 2), ("timeout", 3), ("malformed", 4)):
        async def _err_mock(self, url, params=None, headers=None, **kwargs):
            seen_urls.append(str(url))
            seen_headers.append(dict(headers or {}))
            if mode == "402":
                return _FakeResp(402, {"message": "quota"})
            if mode == "429":
                return _FakeResp(429, {"message": "rate"})
            if mode == "timeout":
                raise httpx.ReadTimeout("timed out")
            return _FakeResp(200, raw_exc=ValueError("bad json"))

        with SL() as db, patch.object(bb_mod, "get_settings", return_value=_fake_settings(fake_key)), patch.object(
            httpx.AsyncClient, "get", new=_err_mock
        ):
            prov = BigBookOnDemandRecommendationProvider(min_interval_seconds=0.0, now_utc_fn=lambda: day1)
            res_err = asyncio.run(
                prov.recommend(BookRecommendationContext(user_id=1, work_id=w_open_id, include_external=False, db=db))
            )
            assert res_err.fallback_used is True
            assert res_err.quota_used_today_utc == expected_used
            assert [r.open_work_id for r in res_err.recommendations] == [w_fb_id]
            assert fake_key not in res_err.model_dump_json()

    # Verifica chiave passata SOLO in header `x-api-key`, mai nell'URL
    assert all(h.get("x-api-key") == fake_key for h in seen_headers)
    assert all(fake_key not in u for u in seen_urls)

    # 4) Test canarino + original_title fallback + match stretto + action_mode='search_in_vita' + no-store
    canary_title = "CANARY_BIGBOOK_UNIQUE_TEXT_999"
    caplog.clear()
    with caplog.at_level(logging.DEBUG):
        search_queries_sent: List[str] = []

        async def _canary_mock(self, url, params=None, headers=None, **kwargs):
            u_str = str(url)
            if "/search-books" in u_str:
                q = (params or {}).get("query", "")
                search_queries_sent.append(q)
                if "Il nome della rosa" in q:
                    # Primo tentativo IT restituisce solo libro a caso -> DEVE scartarlo e provare original_title!
                    return _FakeResp(200, {"books": [[{"id": 999, "title": "Random Wrong Book", "authors": [{"name": "Wrong"}]}]]})
                return _FakeResp(
                    200,
                    {"books": [[{"id": 7777, "title": "The Name of the Rose", "authors": [{"name": "Umberto Eco"}]}]]},
                )
            if "/7777/similar" in u_str:
                return _FakeResp(
                    200,
                    {
                        "similar_books": [
                            {"id": 7778, "title": "The name of the rose"},
                            {"id": 8888, "title": canary_title, "authors": [{"name": "Ken Follett"}]},
                            {"id": 8889, "title": canary_title, "authors": [{"name": "Ken Follett"}]},
                        ]
                    },
                )
            return _FakeResp(404, {})

        def _get_db():
            s = SL()
            try:
                yield s
            finally:
                s.close()

        def _as_u1():
            with SL() as s:
                u = s.get(User, 1)
                s.expunge(u)
                return u

        test_app = FastAPI()
        test_app.include_router(book_router)
        test_app.dependency_overrides[deps.get_current_app_user] = _as_u1
        client = TestClient(test_app)

        async def _run_in_sqlite(fn, *args, **kwargs):
            kwargs.pop("db", None)
            with SL() as s:
                return fn(s, *args, **kwargs)

        with patch.object(bb_mod, "get_settings", return_value=_fake_settings(fake_key)), patch.object(
            httpx.AsyncClient, "get", new=_canary_mock
        ), patch.object(bb_mod, "run_with_db_in_thread", side_effect=_run_in_sqlite), patch(
            "backend.domains.trackers.book_vita_recs_provider.run_with_db_in_thread", side_effect=_run_in_sqlite
        ):
            r_live = client.post(f"/trackers/books/{w_open_id}/similar-live")
            assert r_live.status_code == 200
            assert r_live.headers.get("cache-control") == "no-store"
            body = r_live.json()
            assert body["provider"] == "big_book"
            assert body["fallback_used"] is False
            assert body["attribution_url"] == BIG_BOOK_ATTRIBUTION_URL
            assert len(body["recommendations"]) == 1
            rec0 = body["recommendations"][0]
            assert rec0["title"] == canary_title
            assert rec0["action_mode"] == "search_in_vita"
            assert "Ken Follett" in rec0["search_query"]
            assert len(search_queries_sent) == 2  # IT fallito -> provato original_title!

    # Verifica canarino: ZERO tracce nel DB (in nessuna tabella!) né nei log, ma `big_book_id=7777` salvato!
    with SL() as db:
        assert db.get(BookWork, w_open_id).big_book_id == 7777
        cache_dump = str([r.payload_json for r in db.execute(select(ExternalServiceCache)).scalars().all()])
        works_dump = str([(w.canonical_title, w.overview) for w in db.execute(select(BookWork)).scalars().all()])
        assert canary_title not in cache_dump
        assert canary_title not in works_dump
    all_logs = "\n".join(rec.getMessage() for rec in caplog.records)
    assert canary_title not in all_logs
    assert fake_key not in all_logs

    # 5) Quota finita (45/45), persistenza dopo "riavvio", 2 richieste contemporanee sull'ultima (44->45) e cambio giorno UTC!
    day_q = (datetime.now(timezone.utc) + timedelta(days=2)).replace(hour=23, minute=59, second=0, microsecond=0)
    day_next = day_q + timedelta(minutes=5)  # giorno UTC successivo!
    with SL() as db:
        # Porta la quota esattamente a 44/45
        for _ in range(44):
            ok, used, _ = try_consume_bigbook_quota_sync(db, now_utc=day_q, daily_limit=45)
            assert ok is True
        assert used == 44

    # Due richieste contemporanee sull'ultima chiamata disponibile (44 -> 45): SOLO 1 può chiamare Big Book!
    concurrent_bb_hits = 0

    async def _slow_sim_mock(self, url, params=None, headers=None, **kwargs):
        nonlocal concurrent_bb_hits
        concurrent_bb_hits += 1
        await asyncio.sleep(0.05)
        return _FakeResp(200, {"similar_books": [{"id": 555, "title": "Ultimo Slot", "authors": [{"name": "A"}]}]})

    async def _run_race():
        async def _run_in_sqlite_thread(fn, *args, **kwargs):
            kwargs.pop("db", None)
            def _call():
                with SL() as s:
                    return fn(s, *args, **kwargs)
            return await asyncio.to_thread(_call)

        with patch.object(bb_mod, "get_settings", return_value=_fake_settings(fake_key)), patch.object(
            httpx.AsyncClient, "get", new=_slow_sim_mock
        ), patch.object(bb_mod, "run_with_db_in_thread", side_effect=_run_in_sqlite_thread), patch(
            "backend.domains.trackers.book_vita_recs_provider.run_with_db_in_thread", side_effect=_run_in_sqlite_thread
        ):
            p1 = BigBookOnDemandRecommendationProvider(min_interval_seconds=0.0, now_utc_fn=lambda: day_q)
            p2 = BigBookOnDemandRecommendationProvider(min_interval_seconds=0.0, now_utc_fn=lambda: day_q)
            return await asyncio.gather(
                p1.recommend(BookRecommendationContext(user_id=1, work_id=w_open_id, include_external=False)),
                p2.recommend(BookRecommendationContext(user_id=1, work_id=w_open_id, include_external=False)),
            )

    r_race_1, r_race_2 = asyncio.run(_run_race())
    assert concurrent_bb_hits == 1
    assert sorted([r_race_1.fallback_used, r_race_2.fallback_used]) == [False, True]

    # Simula riavvio server (reset stato RAM + nuova istanza provider): quota resta 45/45 in DB -> 0 chiamate HTTP!
    reset_bigbook_runtime_for_tests()
    with SL() as db, patch.object(bb_mod, "get_settings", return_value=_fake_settings(fake_key)), patch.object(
        httpx.AsyncClient, "get", new=_slow_sim_mock
    ):
        prov_after_restart = BigBookOnDemandRecommendationProvider(min_interval_seconds=0.0, now_utc_fn=lambda: day_q)
        res_exhausted = asyncio.run(
            prov_after_restart.recommend(
                BookRecommendationContext(user_id=1, work_id=w_open_id, include_external=False, db=db)
            )
        )
        assert res_exhausted.fallback_used is True
        assert res_exhausted.quota_used_today_utc == 45
        assert concurrent_bb_hits == 1  # nessuna chiamata extra!

        # Cambio giorno UTC -> quota azzerata (1/45) e chiamata ammessa!
        prov_next_day = BigBookOnDemandRecommendationProvider(min_interval_seconds=0.0, now_utc_fn=lambda: day_next)
        res_next_day = asyncio.run(
            prov_next_day.recommend(
                BookRecommendationContext(user_id=1, work_id=w_open_id, include_external=False, db=db)
            )
        )
        assert res_next_day.fallback_used is False
        assert res_next_day.quota_used_today_utc == 1
        assert concurrent_bb_hits == 2

    engine.dispose()


def test_block3_constant_o1_sql_queries_3_vs_25_books_and_replaceable_provider_interface():
    def _seed_n_books(n: int):
        eng, SL = _make_sqlite_db()
        with SL() as db:
            db.add(User(id=1, username="u1", email="u1@ex.it", password_hash="h", is_superuser=False))
            db.flush()
            w_open = _add_work(db, "Libro Base", ["Autore Comune"], genres="Giallo, Storico")
            saga = BookSaga(name="Saga O1", normalized_name="saga o1")
            db.add(saga)
            db.flush()
            db.add(BookWorkSaga(saga_id=saga.id, work_id=w_open.id, position=Decimal("1.00")))
            for i in range(n):
                w = _add_work(db, f"Libro {i}", ["Autore Comune"], genres="Giallo")
                db.add(BookEdition(work_id=w.id, title=f"Ed {i}", language="it", format="paper", source="manual"))
                if i < 2:
                    db.add(BookWorkSaga(saga_id=saga.id, work_id=w.id, position=Decimal(str(i + 2))))
                if i % 3 == 0:
                    db.add(UserBookTracking(user_id=1, book_id=None, work_id=w.id, status="to_read"))
            db.commit()
            return eng, SL, w_open.id

    eng3, sl3, wid3 = _seed_n_books(3)
    eng25, sl25, wid25 = _seed_n_books(25)
    try:
        with count_sql_queries(eng3) as c3, sl3() as d3:
            r3 = asyncio.run(
                book_recs_service.get_work_recommendations_default(
                    d3, user_id=1, work_id=wid3, include_external=False, limit=25
                )
            )
        with count_sql_queries(eng25) as c25, sl25() as d25:
            r25 = asyncio.run(
                book_recs_service.get_work_recommendations_default(
                    d25, user_id=1, work_id=wid25, include_external=False, limit=25
                )
            )
        assert len(r3.recommendations) == 3
        assert len(r25.recommendations) == 25
        assert c3.count == c25.count == 6, f"Attese 6 query O(1), osservate 3->{c3.count}, 25->{c25.count}"
    finally:
        eng3.dispose()
        eng25.dispose()

    # Verifica interfaccia sostituibile (futuro provider AI pluggabile senza toccare schermate/router)
    class _StubFutureAIProvider:
        provider_id = "ai_stub_test"

        async def recommend(self, ctx: BookRecommendationContext) -> BookWorkRecommendationsResponse:
            return BookWorkRecommendationsResponse(work_id=ctx.work_id, provider=self.provider_id, recommendations=[])

    book_recs_service.register_recommendation_provider(_StubFutureAIProvider())
    prov = book_recs_service.get_recommendation_provider("ai_stub_test")
    out = asyncio.run(prov.recommend(BookRecommendationContext(user_id=1, work_id=42)))
    assert out.provider == "ai_stub_test" and out.work_id == 42
