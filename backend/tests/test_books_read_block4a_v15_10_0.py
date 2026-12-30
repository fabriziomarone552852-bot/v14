"""
Test completi Blocco 4A — Libreria leggera (`/summary`), Scheda completa (`/{work_id}`),
Trama Google on-demand (`/{work_id}/google-overview`) e Sessioni a cursore (`/{work_id}/sessions`).

Copre TUTTI i test obbligatori del Blocco 4A:
1. Libreria vuota (0), 3, 25 e 500 libri: stesso identico numero di query SQL (`4` query O(1)),
   zero testi lunghi/note/recensioni/citazioni/sessioni in `/summary`, copertine Google derivate a runtime;
2. Due utenti sullo stesso libro: test canarino isolamento totale (note, private_notes, citazioni, sessioni, possesso);
3. Opera unita, catena A->B->C, Opera non in libreria, Opera inesistente (404), libro senza copertina/pagine/autore;
4. Sessioni con stessa data/ora, cursore alterato e scaduto (`cursor_reset: true`), sessione aggiunta mentre si scorre;
5. Trama Google on-demand (`Cache-Control` fedele / `no-store` offline, MAI salvata in DB);
6. Rotte fisse dichiarate prima di `/{work_id}`, vecchia `GET /trackers/books` rimossa (405);
7. Benchmark reale su PostgreSQL 17 (`test-smart`) con 500 libri + 5.000 sessioni temporanei rimossi alla fine:
   tempo server, tempo rete, peso GZip (`< 120 ms` e `< 180 KB` per `/summary`).
"""
from __future__ import annotations

import base64
from datetime import date, datetime, timedelta, timezone
from decimal import Decimal
import gzip
import json
import time
from typing import Any, Dict, List
from unittest.mock import patch
import uuid

from fastapi import FastAPI
from fastapi.testclient import TestClient
import httpx
import pytest
from sqlalchemy import create_engine, delete, func, select, text
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

import backend.core.database as core_db
from backend.core import deps
from backend.core.database import Base
from backend.core.models import import_all_models
from backend.domains.trackers import book_detail_service, book_summary_service
from backend.domains.trackers.book_models import (
    BookQuote,
    UserBookLog,
    UserBookReadingSession,
    UserBookTracking,
)
from backend.domains.trackers.book_router import router as book_router
from backend.domains.trackers.book_saga_models import BookSaga, BookWorkSaga
from backend.domains.trackers.book_work_models import (
    BookAbandonedAttempt,
    BookEdition,
    BookWork,
)
from backend.domains.trackers.media_ownership_models import UserMediaOwnership
from backend.domains.users.models import User
from backend.scripts.stress_env_guard import assert_test_smart_only
from backend.tests.sql_query_counter import count_sql_queries

import_all_models()


def _make_sqlite_db():
    engine = create_engine("sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool)
    Base.metadata.create_all(bind=engine)
    return engine, sessionmaker(autocommit=False, autoflush=False, bind=engine)


def _make_app_for_user(SL, uid: int) -> TestClient:
    def _get_db():
        s = SL()
        try:
            yield s
        finally:
            s.close()

    def _as_user():
        with SL() as s:
            u = s.get(User, uid)
            s.expunge(u)
            return u

    app = FastAPI()
    app.include_router(book_router)
    app.dependency_overrides[deps.get_db] = _get_db
    app.dependency_overrides[deps.get_current_app_user] = _as_user
    return TestClient(app)


def test_block4a_summary_constant_4_queries_0_3_25_500_books_and_lightweight_payload():
    """Libreria vuota (0), 3, 25 e 500 libri: ESATTAMENTE 4 query SQL O(1), zero testi lunghi/note/sessioni."""
    counts: Dict[int, int] = {}
    for n in (0, 3, 25, 500):
        eng, SL = _make_sqlite_db()
        try:
            with SL() as db:
                db.add(User(id=1, username="u1", email="u1@ex.it", password_hash="h", is_superuser=False))
                saga = BookSaga(name="Saga Bench", normalized_name="saga bench")
                db.add(saga)
                db.flush()

                works = [
                    BookWork(
                        canonical_title=f"Libro {i}",
                        normalized_title=f"libro {i}",
                        authors=[f"Autore {i}"],
                        authors_text=f"Autore {i}",
                        primary_author_norm=f"autore {i}",
                        overview=f"CANARY_OVERVIEW_SHOULD_NOT_BE_IN_SUMMARY_{i}",
                        overview_source="apple_books",
                        genres="Storico",
                    )
                    for i in range(n)
                ]
                db.add_all(works)
                db.flush()

                eds = [
                    BookEdition(
                        work_id=w.id,
                        title=w.canonical_title,
                        format="paper",
                        language="it",
                        page_count=320,
                        source="google_books",
                        google_books_id=f"GB_TEST_{i}",
                    )
                    for i, w in enumerate(works)
                ]
                db.add_all(eds)
                db.flush()

                trackings = [
                    UserBookTracking(
                        user_id=1,
                        book_id=None,
                        work_id=works[i].id,
                        edition_id=eds[i].id,
                        status="reading" if i % 2 == 0 else "read",
                        preferred_format="paper",
                        progress_unit="pages",
                        current_page=100,
                        progress_percent=31.25,
                    )
                    for i in range(n)
                ]
                db.add_all(trackings)
                if n > 0:
                    db.add(
                        UserBookLog(
                            user_id=1,
                            book_id=None,
                            work_id=works[0].id,
                            edition_id=eds[0].id,
                            cycle_number=1,
                            rating=9.0,
                            notes="CANARY_REVIEW_NOTE",
                            private_notes="CANARY_PRIVATE_NOTE",
                        )
                    )
                    db.add(
                        BookQuote(
                            user_id=1,
                            book_id=None,
                            work_id=works[0].id,
                            quote_text="CANARY_QUOTE_TEXT",
                        )
                    )
                    db.add(
                        UserMediaOwnership(
                            user_id=1,
                            media_type="book",
                            book_work_id=works[0].id,
                            book_edition_id=eds[0].id,
                            owned_format="paper",
                            copies_count=1,
                        )
                    )
                    db.add(BookWorkSaga(saga_id=saga.id, work_id=works[0].id, position=Decimal("1.00")))
                db.commit()

            with count_sql_queries(eng) as qc, SL() as db:
                rows = book_summary_service.list_user_books_summary_sync(db, user_id=1)
            counts[n] = qc.count
            assert len(rows) == n
            if n > 0:
                dumped = json.dumps([r.model_dump(mode="json") for r in rows])
                assert "CANARY_OVERVIEW_SHOULD_NOT_BE_IN_SUMMARY" not in dumped
                assert "CANARY_REVIEW_NOTE" not in dumped
                assert "CANARY_PRIVATE_NOTE" not in dumped
                assert "CANARY_QUOTE_TEXT" not in dumped
                # Copertina Google derivata a runtime da `google_books_id`!
                w0_row = next(r for r in rows if r.title == "Libro 0")
                assert w0_row.cover_source == "google_books_runtime"
                assert "books.google.com/books/content?id=GB_TEST_0" in (w0_row.cover_url or "")
                assert w0_row.owned_formats == ["paper"]
                assert w0_row.my_rating == 9.0
                assert w0_row.read_count == 1
                assert len(w0_row.sagas) == 1
        finally:
            eng.dispose()

    assert counts == {0: 4, 3: 4, 25: 4, 500: 4}, f"Attese 4 query costanti su 0/3/25/500: {counts}"


def test_block4a_detail_privacy_canary_merged_chain_non_library_404_minimal_book_and_google_overview():
    eng, SL = _make_sqlite_db()
    with SL() as db:
        u1 = User(id=1, username="alice", email="a@ex.it", password_hash="h", is_superuser=False)
        u2 = User(id=2, username="bob", email="b@ex.it", password_hash="h", is_superuser=False)
        db.add_all([u1, u2])
        db.flush()

        # Catena unione A -> B -> C
        w_c = BookWork(
            canonical_title="Opera Finale C",
            normalized_title="opera finale c",
            authors=["Umberto Eco"],
            authors_text="Umberto Eco",
            primary_author_norm="umberto eco",
            overview=None,
            genres="Storico",
        )
        db.add(w_c)
        db.flush()
        w_b = BookWork(canonical_title="B", normalized_title="b", authors=["Umberto Eco"], merged_into_work_id=w_c.id)
        db.add(w_b)
        db.flush()
        w_a = BookWork(canonical_title="A", normalized_title="a", authors=["Umberto Eco"], merged_into_work_id=w_b.id)
        # Libro minimale senza copertina, senza pagine, senza autore e NON in libreria di Alice
        w_minimal = BookWork(canonical_title="Libro Minimale", normalized_title="libro minimale", authors=[])
        db.add_all([w_a, w_minimal])
        db.flush()

        ed_c = BookEdition(work_id=w_c.id, title="Ed C Google", format="paper", language="it", source="google_books", google_books_id="GB_CANON_C")
        db.add(ed_c)
        db.flush()

        # Dati personali di Alice (u1) e Bob (u2) sulla stessa Opera C
        db.add_all([
            UserBookTracking(user_id=1, book_id=None, work_id=w_c.id, edition_id=ed_c.id, status="reading", current_page=40),
            UserBookTracking(user_id=2, book_id=None, work_id=w_c.id, edition_id=ed_c.id, status="read", current_page=300, custom_poster_path="https://bob.ex/poster.jpg"),
            UserBookLog(user_id=1, book_id=None, work_id=w_c.id, edition_id=ed_c.id, cycle_number=1, rating=8.0, notes="ALICE_NOTE", private_notes="ALICE_PRIVATE"),
            UserBookLog(user_id=2, book_id=None, work_id=w_c.id, edition_id=ed_c.id, cycle_number=1, rating=10.0, notes="BOB_CANARY_NOTE", private_notes="BOB_CANARY_PRIVATE"),
            BookQuote(user_id=1, book_id=None, work_id=w_c.id, quote_text="ALICE_QUOTE"),
            BookQuote(user_id=2, book_id=None, work_id=w_c.id, quote_text="BOB_CANARY_QUOTE"),
            UserBookReadingSession(user_id=2, book_id=None, work_id=w_c.id, cycle_number=1, pages_read=90, session_date=datetime(2026, 12, 10, tzinfo=timezone.utc), note="BOB_CANARY_SESSION"),
            BookAbandonedAttempt(user_id=1, work_id=w_c.id, cycle_number=2, unlogged_pages=25),
            UserMediaOwnership(user_id=2, media_type="book", book_work_id=w_c.id, owned_format="paper", location_label="BOB_CANARY_SHELF"),
        ])
        db.commit()
        wa_id, wc_id, wmin_id = w_a.id, w_c.id, w_minimal.id

    client_alice = _make_app_for_user(SL, 1)

    # 1) Vecchia GET /trackers/books rimossa (405 Method Not Allowed, resta solo POST)
    assert client_alice.get("/trackers/books").status_code == 405

    # 2) Catena A -> B -> C + isolamento privacy canarino rispetto a Bob!
    r_det = client_alice.get(f"/trackers/books/{wa_id}")
    assert r_det.status_code == 200
    body = r_det.json()
    assert body["work_id"] == wc_id
    assert body["requested_work_id"] == wa_id
    assert body["redirected_from_work_id"] == wa_id
    assert body["in_user_library"] is True
    assert body["google_overview_available"] is True
    assert len(body["logs"]) == 1 and body["logs"][0]["private_notes"] == "ALICE_PRIVATE"
    assert len(body["abandoned_attempts"]) == 1
    assert len(body["quotes"]) == 1 and body["quotes"][0]["quote_text"] == "ALICE_QUOTE"
    # ZERO dati di Bob nella scheda di Alice!
    raw_txt = r_det.text
    for canary in ("BOB_CANARY_NOTE", "BOB_CANARY_PRIVATE", "BOB_CANARY_QUOTE", "BOB_CANARY_SESSION", "BOB_CANARY_SHELF", "bob.ex"):
        assert canary not in raw_txt

    # 3) Opera NON in libreria & libro senza copertina, pagine o autore -> 200 pulito, zero dati personali
    r_min = client_alice.get(f"/trackers/books/{wmin_id}")
    assert r_min.status_code == 200
    mdata = r_min.json()
    assert mdata["in_user_library"] is False
    assert mdata["tracking"] is None
    assert mdata["cover_url"] is None
    assert mdata["authors"] == []
    assert mdata["logs"] == [] and mdata["quotes"] == [] and mdata["sessions_page"]["items"] == []

    # 4) Opera inesistente -> 404 chiaro
    assert client_alice.get("/trackers/books/999999").status_code == 404
    assert client_alice.get("/trackers/books/999999/sessions").status_code == 404

    # 5) Trama Google on-demand (MAI salvata nel DB, propaga Cache-Control, offline-safe)
    class _FakeGResp:
        status_code = 200
        headers = httpx.Headers({"Cache-Control": "public, max-age=1800"})
        def raise_for_status(self) -> None:
            return None
        def json(self) -> Dict[str, Any]:
            return {"volumeInfo": {"description": "<p>Trama <b>Google</b> live</p>", "infoLink": "https://books.google.it/x"}}

    async def _mock_g_get(self, url, *args, **kwargs):
        return _FakeGResp()

    async def _run_in_sqlite(fn, *args, **kwargs):
        kwargs.pop("db", None)
        with SL() as s:
            return fn(s, *args, **kwargs)

    with patch.object(httpx.AsyncClient, "get", new=_mock_g_get), patch(
        "backend.domains.trackers.book_google_overview_service.run_with_db_in_thread", side_effect=_run_in_sqlite
    ):
        r_gov = client_alice.get(f"/trackers/books/{wc_id}/google-overview")
        assert r_gov.status_code == 200
        assert r_gov.headers.get("cache-control") == "private, max-age=1800"
        assert r_gov.json()["overview"] == "Trama Google live"
        assert r_gov.json()["available"] is True

    # Verifica che la trama Google NON sia stata salvata nel DB!
    with SL() as db:
        assert db.get(BookWork, wc_id).overview is None

    # Offline Google -> 200 con available=False e no-store (MAI 500!)
    async def _mock_g_offline(self, url, *args, **kwargs):
        raise httpx.ConnectError("offline")

    with patch.object(httpx.AsyncClient, "get", new=_mock_g_offline), patch(
        "backend.domains.trackers.book_google_overview_service.run_with_db_in_thread", side_effect=_run_in_sqlite
    ):
        r_off = client_alice.get(f"/trackers/books/{wc_id}/google-overview")
        assert r_off.status_code == 200
        assert r_off.headers.get("cache-control") == "no-store"
        assert r_off.json()["available"] is False

    eng.dispose()


def test_block4a_sessions_cursor_same_timestamp_altered_expired_and_live_insert_while_scrolling():
    """
    Verifica paginazione sessioni a cursore:
    - 35 sessioni con la STESSA identica data/ora -> 30 + 5, zero salti, zero doppioni;
    - sessione aggiunta mentre si scorre tra pagina 1 e pagina 2 -> zero doppioni e zero salti;
    - cursore alterato e cursore scaduto (>30gg) -> riparte dalla 1ª pagina con `cursor_reset: true`.
    """
    eng, SL = _make_sqlite_db()
    same_dt = datetime(2026, 12, 15, 20, 0, tzinfo=timezone.utc)
    with SL() as db:
        db.add(User(id=1, username="u1", email="u1@ex.it", password_hash="h", is_superuser=False))
        w = BookWork(canonical_title="Sessioni Test", normalized_title="sessioni test", authors=["A"])
        db.add(w)
        db.flush()
        for i in range(35):
            db.add(
                UserBookReadingSession(
                    user_id=1,
                    book_id=None,
                    work_id=w.id,
                    cycle_number=1,
                    pages_read=10 + i,
                    session_date=same_dt,
                    session_rome_date=date(2026, 12, 15),
                )
            )
        db.commit()
        wid = w.id

    client = _make_app_for_user(SL, 1)

    p1 = client.get(f"/trackers/books/{wid}/sessions?limit=30").json()
    assert len(p1["items"]) == 30
    assert p1["has_more"] is True and p1["cursor_reset"] is False and p1["next_cursor"]
    ids_p1 = [it["id"] for it in p1["items"]]
    assert ids_p1 == sorted(ids_p1, reverse=True)

    # Aggiungi una NUOVA sessione più recente MENTRE l'utente scorre prima della pagina 2!
    with SL() as db:
        db.add(
            UserBookReadingSession(
                user_id=1,
                book_id=None,
                work_id=wid,
                cycle_number=1,
                pages_read=99,
                session_date=same_dt + timedelta(hours=2),
                session_rome_date=date(2026, 12, 15),
            )
        )
        db.commit()

    p2 = client.get(f"/trackers/books/{wid}/sessions?limit=30&cursor={p1['next_cursor']}").json()
    assert len(p2["items"]) == 5
    assert p2["has_more"] is False and p2["cursor_reset"] is False
    ids_p2 = [it["id"] for it in p2["items"]]
    assert set(ids_p1).isdisjoint(set(ids_p2))
    assert len(ids_p1) + len(ids_p2) == 35

    # Cursore alterato -> riparte da pagina 1 con cursor_reset=True (ora vede 30 righe inclusa la nuova da 99 pag!)
    p_bad = client.get(f"/trackers/books/{wid}/sessions?limit=30&cursor=NOT_A_VALID_CURSOR!!!").json()
    assert p_bad["cursor_reset"] is True
    assert len(p_bad["items"]) == 30
    assert p_bad["items"][0]["pages_read"] == 99

    # Cursore scaduto (> 30 giorni) -> riparte da pagina 1 con cursor_reset=True
    expired_payload = json.dumps({"sd": same_dt.isoformat(), "id": ids_p1[-1], "ts": 1_000_000}).encode("utf-8")
    expired_cursor = base64.urlsafe_b64encode(expired_payload).decode("ascii")
    p_exp = client.get(f"/trackers/books/{wid}/sessions?limit=30&cursor={expired_cursor}").json()
    assert p_exp["cursor_reset"] is True
    assert len(p_exp["items"]) == 30

    eng.dispose()


def test_block4a_pg17_500_books_5000_sessions_benchmark_and_cleanup():
    """
    Benchmark reale su PostgreSQL 17 (`test-smart`) con 500 libri e 5.000 sessioni temporanei
    (rimossi integralmente nel `finally`): misura query, tempo server, tempo rete e peso GZip.
    Obiettivo `/summary`: `< 120 ms` (tempo server) e `< 180 KB` GZip.
    """
    if core_db.engine.dialect.name != "postgresql":
        pytest.skip("Richiede PostgreSQL 17 (test-smart)")

    tag = uuid.uuid4().hex[:8]
    created_work_ids: List[int] = []
    created_saga_id: int | None = None

    with core_db.SessionLocal() as db:
        assert_test_smart_only(db)
        user = db.execute(select(User).order_by(User.id.asc()).limit(1)).scalar_one()
        uid = int(user.id)
        baseline_user_books = int(
            db.scalar(select(func.count()).select_from(UserBookTracking).where(UserBookTracking.user_id == uid))
            or 0
        )
        baseline_total_works = int(db.scalar(select(func.count()).select_from(BookWork)) or 0)

        saga = BookSaga(name=f"BenchSaga_{tag}", normalized_name=f"benchsaga_{tag}")
        db.add(saga)
        db.flush()
        created_saga_id = saga.id

        works = [
            BookWork(
                canonical_title=f"Bench Libro {i} ({tag})",
                normalized_title=f"bench libro {i} {tag}",
                authors=[f"Autore {i % 40}"],
                authors_text=f"Autore {i % 40}",
                primary_author_norm=f"autore {i % 40}",
                overview="Trama di esempio per verifica peso dettaglio " * 15,
                overview_source="apple_books",
                genres="Giallo, Storico",
                first_published_year=1980 + (i % 45),
            )
            for i in range(500)
        ]
        db.add_all(works)
        db.flush()
        created_work_ids = [w.id for w in works]

        eds = [
            BookEdition(
                work_id=w.id,
                title=w.canonical_title,
                format="paper",
                language="it",
                page_count=320 + (i % 200),
                source="google_books",
                google_books_id=f"bench_gb_{tag}_{i}",
                is_default_italian=True,
            )
            for i, w in enumerate(works)
        ]
        db.add_all(eds)
        db.flush()

        now_utc = datetime.now(timezone.utc)
        db.add_all(
            [
                UserBookTracking(
                    user_id=uid,
                    book_id=None,
                    work_id=works[i].id,
                    edition_id=eds[i].id,
                    status="reading" if i < 10 else ("read" if i < 300 else "to_read"),
                    preferred_format="paper",
                    progress_unit="pages",
                    current_page=120 if i < 10 else 320,
                    progress_percent=37.5 if i < 10 else 100.0,
                )
                for i in range(500)
            ]
        )
        db.add_all(
            [
                UserBookLog(
                    user_id=uid,
                    book_id=None,
                    work_id=works[i].id,
                    edition_id=eds[i].id,
                    cycle_number=1,
                    rating=8.5,
                    finished_rome_date=date(2026, 6, 1),
                )
                for i in range(290)
            ]
        )
        db.add_all(
            [
                UserMediaOwnership(
                    user_id=uid,
                    media_type="book",
                    book_work_id=works[i].id,
                    book_edition_id=eds[i].id,
                    owned_format="paper",
                )
                for i in range(200)
            ]
        )
        db.add_all(
            [
                BookWorkSaga(saga_id=saga.id, work_id=works[i].id, position=Decimal(str(i + 1)))
                for i in range(20)
            ]
        )
        # 5.000 sessioni (10 per libro, 100 sul primo libro per stressare il cursore della scheda!)
        sessions_bulk: List[UserBookReadingSession] = []
        for idx in range(5000):
            w_idx = 0 if idx < 100 else (idx % 500)
            sessions_bulk.append(
                UserBookReadingSession(
                    user_id=uid,
                    book_id=None,
                    work_id=works[w_idx].id,
                    edition_id=eds[w_idx].id,
                    cycle_number=1,
                    pages_read=15,
                    session_date=now_utc - timedelta(minutes=idx),
                    session_rome_date=date(2026, 12, 1),
                )
            )
        db.add_all(sessions_bulk)
        db.commit()

    try:
        # 1) Misura RTT di rete base verso PostgreSQL (`SELECT 1`)
        with core_db.engine.connect() as conn:
            conn.execute(text("SELECT 1")).scalar()
            rtts = []
            for _ in range(5):
                tp = time.perf_counter()
                conn.execute(text("SELECT 1")).scalar()
                rtts.append((time.perf_counter() - tp) * 1000.0)
        rtt_ms = sorted(rtts)[len(rtts) // 2]

        # 2) Misura `/summary` (500 libri): query, tempo totale, server (Python+Rust Pydantic+GZip) vs rete, peso GZip
        from pydantic import TypeAdapter
        from backend.domains.trackers.book_read_schemas import BookSummaryItem

        summary_adapter = TypeAdapter(List[BookSummaryItem])
        with core_db.SessionLocal() as db:
            # Warmup connessione e piano query
            _ = book_summary_service.list_user_books_summary_sync(db, user_id=uid)
            with count_sql_queries(core_db.engine) as q_sum:
                t0 = time.perf_counter()
                summary_rows = book_summary_service.list_user_books_summary_sync(db, user_id=uid)
                t_db_done = time.perf_counter()
                raw_json = summary_adapter.dump_json(summary_rows)
                gz_sum = gzip.compress(raw_json)
                t_end = time.perf_counter()
        sum_total_ms = (t_end - t0) * 1000.0
        sum_db_ms = (t_db_done - t0) * 1000.0
        sum_ser_ms = (t_end - t_db_done) * 1000.0
        sum_net_est_ms = rtt_ms * q_sum.count
        sum_server_ms = max(0.0, sum_total_ms - sum_net_est_ms)
        sum_gz_kb = len(gz_sum) / 1024.0

        # 3) Misura `/{work_id}` (scheda libro 0 con 100+ sessioni -> 1ª pagina 30): query, tempo, peso GZip
        with core_db.SessionLocal() as db:
            with count_sql_queries(core_db.engine) as q_det:
                t1 = time.perf_counter()
                det_obj = book_detail_service.get_book_work_detail_sync(db, user_id=uid, work_id=created_work_ids[0])
                det_raw = det_obj.model_dump_json().encode("utf-8")
                gz_det = gzip.compress(det_raw)
                det_total_ms = (time.perf_counter() - t1) * 1000.0
        det_net_est_ms = rtt_ms * q_det.count
        det_server_ms = max(0.0, det_total_ms - det_net_est_ms)
        det_gz_kb = len(gz_det) / 1024.0

        print(
            f"\n[BLOCK4A_BENCH_PG17] RTT={rtt_ms:.2f}ms | "
            f"SUMMARY(500): queries={q_sum.count} total={sum_total_ms:.1f}ms (db+map={sum_db_ms:.1f}ms, ser+gz={sum_ser_ms:.1f}ms) "
            f"net_est={sum_net_est_ms:.1f}ms server_est={sum_server_ms:.1f}ms raw={len(raw_json)/1024:.1f}KB gzip={sum_gz_kb:.1f}KB | "
            f"DETAIL(100+sess): queries={q_det.count} total={det_total_ms:.1f}ms net_est={det_net_est_ms:.1f}ms "
            f"server_est={det_server_ms:.1f}ms raw={len(det_raw)/1024:.1f}KB gzip={det_gz_kb:.1f}KB"
        )

        assert len(summary_rows) == baseline_user_books + 500
        assert q_sum.count == 4
        assert sum_gz_kb < 180.0
        assert sum_server_ms < 120.0
        assert len(det_obj.sessions_page.items) == 30 and det_obj.sessions_page.has_more is True
    finally:
        with core_db.SessionLocal() as db:
            if created_work_ids:
                db.execute(delete(UserBookReadingSession).where(UserBookReadingSession.work_id.in_(created_work_ids)))
                db.execute(delete(UserBookLog).where(UserBookLog.work_id.in_(created_work_ids)))
                db.execute(delete(UserMediaOwnership).where(UserMediaOwnership.book_work_id.in_(created_work_ids)))
                db.execute(delete(BookWorkSaga).where(BookWorkSaga.work_id.in_(created_work_ids)))
                db.execute(delete(UserBookTracking).where(UserBookTracking.work_id.in_(created_work_ids)))
                db.execute(delete(BookEdition).where(BookEdition.work_id.in_(created_work_ids)))
                db.execute(delete(BookWork).where(BookWork.id.in_(created_work_ids)))
            if created_saga_id is not None:
                db.execute(delete(BookSaga).where(BookSaga.id == created_saga_id))
            db.commit()
            post_user_books = int(
                db.scalar(select(func.count()).select_from(UserBookTracking).where(UserBookTracking.user_id == uid))
                or 0
            )
            post_total_works = int(db.scalar(select(func.count()).select_from(BookWork)) or 0)
            assert post_user_books == baseline_user_books
            assert post_total_works == baseline_total_works
