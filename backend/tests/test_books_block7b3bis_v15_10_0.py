"""
Test automatici Blocco 7B-3-BIS (v15.10.0):
- Migrazione `m1b2c3d4e5f6` (rimozione `book_user_logs.private_notes`): guardia su righe non vuote,
  upgrade/downgrade puliti e backup/ripristino `.json.gz` senza `private_notes`.
- Edizione proposta: Carta italiana con pagine > eBook italiano con pagine > altre regole.
- Saga completa subito (`GET /trackers/books/sagas/full`): DB + Wikidata mock, ordine incerto
  (*Fondazione* ordinato per pubblicazione senza numeri), prologhi/novelle solo se edizione IT,
  esclusione cofanetti/raccolte/fanfiction, volume non uscito, abbinamento volume in libreria con
  altra edizione, zero scritture DB per gli altri volumi e fallback DB se Wikidata non risponde.
- Statistiche, calendario e obiettivi con i tre casi di data semplificati (data completa, solo anno, sconosciuta).
"""
from __future__ import annotations

from datetime import date, datetime, timezone
import gzip
import importlib.util
import json
from pathlib import Path
from typing import Any, Dict, List
from unittest.mock import AsyncMock, patch

from alembic.migration import MigrationContext
from alembic.operations import Operations
from fastapi.testclient import TestClient
import pytest
import sqlalchemy as sa
from sqlalchemy import create_engine, inspect, select, text
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from backend.core import backup_manager
from backend.core.database import Base
from backend.core.deps import create_access_token, get_current_app_user, get_current_user, get_db
from backend.domains.trackers.book_models import UserBookLog, UserBookTracking
from backend.domains.trackers.book_saga_models import BookSaga, BookWorkSaga
from backend.domains.trackers.book_schemas import BookSearchResult
from backend.domains.trackers.book_search_grouping import _edition_preferred_rank
from backend.domains.trackers.book_work_models import BookEdition, BookWork
from backend.domains.users.models import User
from backend.main import app


def _load_m1_migration_module():
    root = Path(__file__).resolve().parents[2]
    mig_path = root / "alembic" / "versions" / "m1b2c3d4e5f6_v15_10_0_drop_book_log_private_notes.py"
    spec = importlib.util.spec_from_file_location("m1_drop_private_notes", str(mig_path))
    assert spec and spec.loader
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def test_m1_migration_stops_if_non_empty_private_notes_and_roundtrips_cleanly(tmp_path):
    """La migrazione m1b2c3d4e5f6 si ferma se trova private_notes non vuote; altrimenti fa drop e downgrade puliti."""
    mod = _load_m1_migration_module()
    db_file = tmp_path / "m1_guard.sqlite"
    eng = create_engine(f"sqlite:///{db_file}")

    with eng.begin() as conn:
        conn.execute(
            text(
                "CREATE TABLE book_user_logs ("
                "id INTEGER PRIMARY KEY, "
                "notes TEXT, "
                "private_notes TEXT)"
            )
        )
        conn.execute(
            text("INSERT INTO book_user_logs (id, notes, private_notes) VALUES (1, 'Ok', 'Nota segreta')")
        )

    # 1) Con una riga con private_notes non vuota -> RuntimeError e colonna intatta
    with eng.begin() as conn:
        ctx = MigrationContext.configure(conn)
        orig_op = mod.op
        mod.op = Operations(ctx)
        try:
            with pytest.raises(RuntimeError, match="private_notes"):
                mod.upgrade()
        finally:
            mod.op = orig_op

    cols_after_block = {c["name"] for c in inspect(eng).get_columns("book_user_logs")}
    assert "private_notes" in cols_after_block

    # 2) Svuotando private_notes -> upgrade riesce e rimuove la colonna; downgrade la ricrea
    with eng.begin() as conn:
        conn.execute(text("UPDATE book_user_logs SET private_notes = NULL"))
    with eng.begin() as conn:
        ctx = MigrationContext.configure(conn)
        orig_op = mod.op
        mod.op = Operations(ctx)
        try:
            mod.upgrade()
        finally:
            mod.op = orig_op

    cols_after_up = {c["name"] for c in inspect(eng).get_columns("book_user_logs")}
    assert "private_notes" not in cols_after_up

    with eng.begin() as conn:
        ctx = MigrationContext.configure(conn)
        orig_op = mod.op
        mod.op = Operations(ctx)
        try:
            mod.downgrade()
        finally:
            mod.op = orig_op

    cols_after_down = {c["name"] for c in inspect(eng).get_columns("book_user_logs")}
    assert "private_notes" in cols_after_down
    eng.dispose()


def test_backup_and_restore_without_private_notes(tmp_path, sqlite_isolated_session):
    """Export .json.gz non include private_notes e il ripristino completo riesce senza errori."""
    db = sqlite_isolated_session
    u = User(
        id=9101,
        username="bkp_7b3bis_user",
        email="bkp7b3bis@example.com",
        password_hash="x",
        is_superuser=False,
    )
    db.add(u)
    w = BookWork(
        canonical_title="Il Nome della Rosa",
        normalized_title="il nome della rosa",
        authors=["Umberto Eco"],
        primary_author_norm="eco",
        first_published_year=1980,
    )
    db.add(w)
    db.flush()
    ed = BookEdition(
        work_id=w.id,
        title="Il Nome della Rosa",
        authors=["Umberto Eco"],
        format="paper",
        language="it",
        page_count=512,
        source="apple_books",
        is_default_italian=True,
    )
    db.add(ed)
    db.flush()
    db.add(UserBookTracking(user_id=u.id, work_id=w.id, edition_id=ed.id, status="read", preferred_format="paper"))
    db.add(
        UserBookLog(
            user_id=u.id,
            work_id=w.id,
            edition_id=ed.id,
            cycle_number=1,
            finished_date_precision="day",
            finished_rome_date=date(2026, 4, 10),
            finished_year=2026,
            rating=9.0,
            notes="Capolavoro assoluto",
            review_visibility="friends_only",
            reading_format="paper",
        )
    )
    db.commit()

    with patch.object(backup_manager, "BACKUPS_BASE_DIR", tmp_path):
        meta = backup_manager.create_full_database_backup(db, note="Test 7B-3-BIS", subdir="database")
        assert meta["total_records"] > 0
        bkp_path = backup_manager.find_backup_file(meta["filename"])
        assert bkp_path is not None
        with gzip.open(bkp_path, "rt", encoding="utf-8") as fh:
            payload = json.load(fh)
        tables_root = payload.get("data") or payload.get("tables") or {}
        book_logs = tables_root.get("book_user_logs", [])
        assert len(book_logs) == 1
        assert "private_notes" not in book_logs[0]
        assert book_logs[0]["notes"] == "Capolavoro assoluto"

        fresh_engine = create_engine("sqlite:///:memory:", connect_args={"check_same_thread": False}, poolclass=StaticPool)
        Base.metadata.create_all(bind=fresh_engine)
        FreshSession = sessionmaker(bind=fresh_engine)
        with FreshSession() as fresh_db:
            restored = backup_manager.restore_database_from_json_file(
                fresh_db, meta["filename"], backup_manager.find_backup_file
            )
            assert restored["status"] == "success"
            rows = fresh_db.execute(select(UserBookLog)).scalars().all()
            assert len(rows) == 1
            assert rows[0].notes == "Capolavoro assoluto"
        fresh_engine.dispose()


def test_proposed_edition_prefers_italian_paper_with_pages_then_italian_ebook():
    """Carta italiana con pagine batte eBook italiano con pagine, che batte qualsiasi edizione senza pagine."""
    base = dict(external_id="x", source="google_books", title="Lo Hobbit", authors=["J. R. R. Tolkien"])
    ebook_it_pages = BookSearchResult(**base, format="ebook", language="it", page_count=380, publisher="Bompiani", isbn_13="9788845292613")
    paper_it_pages = BookSearchResult(**base, format="paper", language="it", page_count=380, publisher="Bompiani")
    paper_it_nopages = BookSearchResult(**base, format="paper", language="it", page_count=None, publisher="Bompiani", isbn_13="9788845292614")
    paper_en_pages = BookSearchResult(**base, format="paper", language="en", page_count=310, publisher="HarperCollins", isbn_13="9780007458424")

    ranked = sorted(
        [paper_it_nopages, paper_en_pages, ebook_it_pages, paper_it_pages],
        key=_edition_preferred_rank,
        reverse=True,
    )
    assert ranked[0] is paper_it_pages
    assert ranked[1] is ebook_it_pages
    assert ranked[2] is paper_it_nopages
    assert ranked[3] is paper_en_pages


def test_full_sagas_endpoint_complete_order_uncertain_novellas_and_db_fallback(sqlite_isolated_session):
    """
    Verifica GET /trackers/books/sagas/full:
    - mostra tutti i volumi subito (anche con 1 solo libro e in anteprima) senza scrivere in DB;
    - ordine dubbio (Fondazione): ordina per anno di pubblicazione con position=None;
    - esclude novelle senza edizione italiana, cofanetti e fanfiction di altri autori;
    - abbina volumi già in libreria anche da altra edizione;
    - se Wikidata è spento mostra il fallback dai volumi DB senza errori.
    """
    db = sqlite_isolated_session
    u = User(
        id=9102,
        username="saga_7b3bis_user",
        email="saga7b3bis@example.com",
        password_hash="x",
        is_superuser=False,
    )
    db.add(u)
    w1 = BookWork(
        canonical_title="Fondazione",
        normalized_title="fondazione",
        original_title="Foundation",
        authors=["Isaac Asimov"],
        primary_author_norm="asimov",
        first_published_year=1951,
    )
    w2 = BookWork(
        canonical_title="Fondazione e Impero",
        normalized_title="fondazione e impero",
        original_title="Foundation and Empire",
        authors=["Isaac Asimov"],
        primary_author_norm="asimov",
        first_published_year=1952,
    )
    db.add_all([w1, w2])
    db.flush()
    ed1 = BookEdition(work_id=w1.id, title="Fondazione", authors=["Isaac Asimov"], format="ebook", language="it", page_count=260, source="apple_books", is_default_italian=True)
    db.add(ed1)
    db.flush()
    # Utente possiede/ha in libreria solo il primo volume (in formato eBook)
    db.add(UserBookTracking(user_id=u.id, work_id=w1.id, edition_id=ed1.id, status="read", preferred_format="ebook"))
    db.add(
        UserBookLog(
            user_id=u.id,
            work_id=w1.id,
            edition_id=ed1.id,
            cycle_number=1,
            finished_date_precision="year",
            finished_year=2025,
            reading_format="ebook",
        )
    )
    saga = BookSaga(name="Ciclo delle Fondazioni", normalized_name="ciclo delle fondazioni")
    db.add(saga)
    db.flush()
    db.add_all([BookWorkSaga(saga_id=saga.id, work_id=w1.id), BookWorkSaga(saga_id=saga.id, work_id=w2.id)])
    db.commit()

    works_before = db.execute(select(sa.func.count()).select_from(BookWork)).scalar()
    editions_before = db.execute(select(sa.func.count()).select_from(BookEdition)).scalar()

    mock_wd_payload = {
        "found": True,
        "certain": True,
        "order_consistent": False,
        "saga_qid": "Q1564644",
        "saga_name": "Ciclo delle Fondazioni",
        "aliases": ["Foundation series"],
        "source_url": "https://www.wikidata.org/wiki/Q1564644",
    }
    mock_raw_vols = [
        {"qid": "Q2", "it_label": "Preludio alla Fondazione", "en_label": "Prelude to Foundation", "ord": 1.0, "pub_year": 1988, "author": "Isaac Asimov", "order_consistent": False},
        {"qid": "Q1", "it_label": "Fondazione", "en_label": "Foundation", "ord": 3.0, "pub_year": 1951, "author": "Isaac Asimov", "order_consistent": False},
        {"qid": "Q3", "it_label": "Seconda Fondazione", "en_label": "Second Foundation", "ord": 5.0, "pub_year": 1953, "author": "Isaac Asimov", "order_consistent": False},
        # Novella senza edizione italiana -> deve sparire!
        {"qid": "Q9", "it_label": None, "en_label": "Untranslated Novella", "ord": 0.5, "pub_year": 1990, "author": "Isaac Asimov", "order_consistent": False},
        # Fanfiction di un altro autore -> deve sparire!
        {"qid": "Q10", "it_label": "Fanfic Random", "en_label": "Fanfic Random", "ord": None, "pub_year": 2015, "author": "Altro Autore", "order_consistent": False},
        # Volume futuro -> is_unreleased=True
        {"qid": "Q11", "it_label": "Nuova Fondazione", "en_label": "New Foundation", "ord": None, "pub_year": 2099, "author": "Isaac Asimov", "order_consistent": False},
    ]
    mock_enrich = [
        {
            "title": "Seconda Fondazione",
            "authors": ["Isaac Asimov"],
            "language": "it",
            "cover_url": "https://example.com/sf.jpg",
            "cover_source": "apple_books",
            "isbn_13": "9788804700001",
            "apple_track_id": "app-sf-1",
            "openlibrary_work_id": None,
            "source": "apple_books",
            "source_url": "https://books.apple.com/it/book/id1",
        }
    ]

    app.dependency_overrides[get_db] = lambda: db
    app.dependency_overrides[get_current_user] = lambda: u
    app.dependency_overrides[get_current_app_user] = lambda: u
    headers = {"Authorization": f"Bearer {create_access_token({'sub': u.username})}"}
    try:
        with (
            patch(
                "backend.domains.trackers.book_saga_full_service.load_saga_db_context_sync",
                side_effect=lambda **kw: _load_context_from_session(db, **kw),
            ),
            patch(
                "backend.domains.trackers.book_saga_full_service.fetch_or_cached_wikidata_saga_payload",
                new=AsyncMock(return_value=mock_wd_payload),
            ),
            patch(
                "backend.domains.trackers.book_saga_full_service.fetch_wikidata_saga_volumes_raw",
                new=AsyncMock(return_value=(mock_raw_vols, False)),
            ),
            patch(
                "backend.domains.trackers.book_saga_full_service.fetch_batch_saga_covers_it",
                new=AsyncMock(return_value=mock_enrich),
            ),
        ):
            with TestClient(app) as client:
                # 1) Modalità work_id
                resp = client.get(f"/trackers/books/sagas/full?work_id={w1.id}", headers=headers)
                assert resp.status_code == 200
                data = resp.json()
                assert data["source_unavailable"] is False
                assert len(data["sagas"]) == 1
                s = data["sagas"][0]
                assert s["order_is_uncertain"] is True
                titles = [v["title"] for v in s["volumes"]]
                assert "Untranslated Novella" not in titles
                assert "Fanfic Random" not in titles
                assert titles[:3] == ["Fondazione", "Seconda Fondazione", "Preludio alla Fondazione"]
                # Nessun numero di posizione quando l'ordine è incerto
                assert all(v["position"] is None for v in s["volumes"])
                # Primo volume riconosciuto in libreria e letto
                v_fond = next(v for v in s["volumes"] if v["title"] == "Fondazione")
                assert v_fond["in_user_library"] is True
                assert v_fond["is_read"] is True
                # Volume futuro marcato is_unreleased
                v_fut = next(v for v in s["volumes"] if v["title"] == "Nuova Fondazione")
                assert v_fut["is_unreleased"] is True

                # 2) Modalità anteprima (senza work_id)
                resp_prev = client.get(
                    "/trackers/books/sagas/full",
                    params={"title": "Seconda Fondazione", "author": "Isaac Asimov"},
                    headers=headers,
                )
                assert resp_prev.status_code == 200
                assert len(resp_prev.json()["sagas"]) == 1

        # 3) Fallback DB quando Wikidata è spento
        with (
            patch(
                "backend.domains.trackers.book_saga_full_service.load_saga_db_context_sync",
                side_effect=lambda **kw: _load_context_from_session(db, **kw),
            ),
            patch(
                "backend.domains.trackers.book_saga_full_service.fetch_or_cached_wikidata_saga_payload",
                new=AsyncMock(return_value=mock_wd_payload),
            ),
            patch(
                "backend.domains.trackers.book_saga_full_service.fetch_wikidata_saga_volumes_raw",
                new=AsyncMock(return_value=(None, True)),
            ),
        ):
            with TestClient(app) as client:
                resp_down = client.get(f"/trackers/books/sagas/full?work_id={w1.id}", headers=headers)
                assert resp_down.status_code == 200
                d_down = resp_down.json()
                assert d_down["source_unavailable"] is True
                assert len(d_down["sagas"]) == 1
                assert len(d_down["sagas"][0]["volumes"]) == 2
    finally:
        app.dependency_overrides.clear()

    # Zero nuove righe scritte nelle tabelle Libri
    assert db.execute(select(sa.func.count()).select_from(BookWork)).scalar() == works_before
    assert db.execute(select(sa.func.count()).select_from(BookEdition)).scalar() == editions_before


def _load_context_from_session(db, *, user_id, work_id, title, author, original_title):
    """Helper in-memory che riusa la sessione SQLite isolata del test."""
    from backend.domains.trackers import book_saga_full_db

    class _CtxMgr:
        def __enter__(self):
            return db

        def __exit__(self, *args):
            return False

    with patch.object(book_saga_full_db, "SessionLocal", return_value=_CtxMgr()):
        return book_saga_full_db.load_saga_db_context_sync(
            user_id=user_id,
            work_id=work_id,
            title=title,
            author=author,
            original_title=original_title,
        )


def test_stats_calendar_and_goals_with_simplified_date_modes(sqlite_isolated_session):
    """
    I tre casi prodotti dal form semplificato (Data fine precisa, 'Non ricordo il giorno' con Anno,
    'Non ricordo il giorno' senza Anno = sconosciuta) alimentano correttamente statistiche, calendario e obiettivi.
    """
    db = sqlite_isolated_session
    u = User(
        id=9103,
        username="stats_7b3bis_user",
        email="stats7b3bis@example.com",
        password_hash="x",
        is_superuser=False,
    )
    db.add(u)
    w_day = BookWork(canonical_title="Libro Giorno", normalized_title="libro giorno", authors=["Autore A"], primary_author_norm="a")
    w_yr = BookWork(canonical_title="Libro Anno", normalized_title="libro anno", authors=["Autore B"], primary_author_norm="b")
    w_unk = BookWork(canonical_title="Libro Passato", normalized_title="libro passato", authors=["Autore C"], primary_author_norm="c")
    db.add_all([w_day, w_yr, w_unk])
    db.flush()

    for w in (w_day, w_yr, w_unk):
        ed = BookEdition(work_id=w.id, title=w.canonical_title, authors=w.authors, format="paper", language="it", page_count=200, source="manual", is_default_italian=True)
        db.add(ed)
        db.flush()
        db.add(UserBookTracking(user_id=u.id, work_id=w.id, edition_id=ed.id, status="read", preferred_format="paper"))

    db.add_all(
        [
            UserBookLog(
                user_id=u.id,
                work_id=w_day.id,
                cycle_number=1,
                finished_date_precision="day",
                finished_rome_date=date(2026, 5, 14),
                finished_year=2026,
                residual_pages=200,
                reading_format="paper",
            ),
            UserBookLog(
                user_id=u.id,
                work_id=w_yr.id,
                cycle_number=1,
                finished_date_precision="year",
                finished_rome_date=None,
                finished_year=2026,
                residual_pages=200,
                reading_format="paper",
            ),
            UserBookLog(
                user_id=u.id,
                work_id=w_unk.id,
                cycle_number=1,
                finished_date_precision="unknown",
                finished_rome_date=None,
                finished_year=None,
                residual_pages=200,
                reading_format="paper",
            ),
        ]
    )
    db.commit()

    app.dependency_overrides[get_db] = lambda: db
    app.dependency_overrides[get_current_user] = lambda: u
    app.dependency_overrides[get_current_app_user] = lambda: u
    headers = {"Authorization": f"Bearer {create_access_token({'sub': u.username})}"}
    try:
        with TestClient(app) as client:
            # 1) Obiettivo 2026: conta data completa + solo anno = 2 libri (esclude sconosciuta)
            r_goal = client.get("/trackers/books/goal?year=2026", headers=headers)
            assert r_goal.status_code == 200
            assert r_goal.json()["books_current"] == 2

            # 2) Calendario maggio 2026: conta solo il libro con data completa (14 maggio)
            r_cal = client.get("/trackers/books/reading-calendar?year=2026&month=5", headers=headers)
            assert r_cal.status_code == 200
            cal_days = r_cal.json()["days"]
            assert any(
                d["date_str"] == "2026-05-14" and d["books_completed_count"] == 1
                for d in cal_days
            )
            assert r_cal.json()["total_books_completed"] == 1

            # 3) Statistiche complete totali: 3 libri letti totali (1 data completa, 1 solo anno, 1 sconosciuta)
            r_stats = client.get("/trackers/books/full-stats", headers=headers)
            assert r_stats.status_code == 200
            st = r_stats.json()
            assert st["total_books_read"] == 3
            assert st["books_without_month_count"] == 2
            assert st["books_year_only_count"] == 1
            assert st["books_unknown_date_count"] == 1
    finally:
        app.dependency_overrides.clear()
