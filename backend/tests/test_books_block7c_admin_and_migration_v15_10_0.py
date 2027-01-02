"""
Test suite completa Blocco 7C (Migrazione p3d4e5f6a7b8, Admin Libri, Campi Bloccati, Saghe, RBAC 403 & Privacy Canarino):
1. Migrazione p3d4e5f6a7b8: upgrade, guardia anti-perdita downgrade se ci sono correzioni Admin, downgrade pulito e re-upgrade,
   backup .json.gz e ripristino preservando admin_overrides e admin_locked_fields, rollback compatibile v15.9.20.
2. Correzione Admin Opera/Edizione + blocco auto-arricchimento (anche campi svuotati) + conflitto ISBN 409 (mai 500)
   + scelte personali e storico intatti.
3. Saga corretta dall'Admin (nascondi volume Wikidata, cambia numero, aggiungi volume, rinomina) vista subito da un altro utente;
   saga creata a mano sconosciuta a Wikidata gestita e unita senza errori UNIQUE.
4. Utente normale: 403 su OGNI rotta /admin/books/*; testi canarino (recensione, citazione, lista privata, note private, username)
   MAI presenti in nessuna risposta Admin.
"""
from __future__ import annotations

import asyncio
from datetime import date, datetime, timezone
import importlib.util
import json
from pathlib import Path

from alembic.migration import MigrationContext
from alembic.operations import Operations
from fastapi.testclient import TestClient
import pytest
from sqlalchemy import create_engine, select
from sqlalchemy.orm import sessionmaker

from backend.core import backup_manager, deps
from backend.core.database import Base
from backend.domains.admin import books_admin_catalog_service as cat_svc
from backend.domains.admin import books_admin_sagas_service as saga_admin_svc
from backend.domains.admin.books_admin_catalog_schemas import (
    AdminBookEditionUpdateRequest,
    AdminBookSagaUpdateRequest,
    AdminBookWorkUpdateRequest,
    AdminSagaAddedVolumeInput,
)
from backend.domains.trackers import book_enrichment_service as enrich_svc
from backend.domains.trackers.book_enrichment_rules import EnrichmentPlan
from backend.domains.trackers.book_models import (
    BookEdition,
    BookQuote,
    BookSaga,
    BookWork,
    BookWorkSaga,
    UserBookLog,
    UserBookTracking,
)
from backend.domains.trackers.book_saga_full_service import get_full_sagas_for_book
from backend.domains.trackers.book_text_utils import normalize_book_text
from backend.domains.trackers.models import MediaList, MediaListItem
from backend.domains.users.models import User
from backend.main import app


def _load_mig_p3():
    p = Path("alembic/versions/p3d4e5f6a7b8_v15_10_0_books_admin_overrides.py")
    spec = importlib.util.spec_from_file_location("mig_p3", p)
    mod = importlib.util.module_from_spec(spec)
    assert spec and spec.loader
    spec.loader.exec_module(mod)
    return mod


def _make_user(db, username: str, *, is_superuser: bool = False) -> User:
    u = User(
        username=username,
        email=f"{username}@vita-test.org",
        password_hash="x",
        is_superuser=is_superuser,
    )
    db.add(u)
    db.flush()
    return u


def _make_work(db, title: str, author: str = "Autore Test", *, isbn_13: str | None = None, pages: int = 320):
    w = BookWork(
        canonical_title=title,
        original_title="Original Title",
        normalized_title=normalize_book_text(title),
        authors=[author],
        authors_text=author,
        primary_author_norm=normalize_book_text(author),
        genres="Fantasy",
        first_published_year=2001,
        overview="Trama iniziale",
        overview_source="apple_books",
        default_cover_url="https://example.org/c.jpg",
        cover_source="apple_books",
    )
    db.add(w)
    db.flush()
    ed = BookEdition(
        work_id=w.id,
        title=title,
        publisher="Editore Test",
        language="it",
        format="paper",
        page_count=pages,
        isbn_13=isbn_13,
        cover_url="https://example.org/ed.jpg",
        cover_source="apple_books",
        source="apple_books",
    )
    db.add(ed)
    db.flush()
    return w, ed


def test_migration_p3_upgrade_downgrade_guard_and_backup_restore(tmp_path: Path):
    """Migrazione p3d4e5f6a7b8: upgrade idempotente, blocco downgrade con dati Admin, backup/ripristino .json.gz."""
    db_path = tmp_path / "m_p3.sqlite3"
    engine = create_engine(f"sqlite:///{db_path}", connect_args={"check_same_thread": False})
    Base.metadata.create_all(bind=engine)
    mig = _load_mig_p3()

    with engine.begin() as conn:
        ctx = MigrationContext.configure(conn)
        with Operations.context(ctx):
            # Upgrade idempotente su tabelle già create
            mig.upgrade()

    SessionLocal = sessionmaker(bind=engine, autoflush=False, autocommit=False)
    with SessionLocal() as db:
        w, ed = _make_work(db, "Libro Admin Guard", isbn_13="9788804680604")
        s = BookSaga(
            name="Saga Manuale Test",
            normalized_name="saga manuale test",
            admin_overrides={"hidden_qids": ["Q999"], "added_volumes": [{"key": "manual:1", "title": "Extra"}]},
        )
        w.admin_locked_fields = ["canonical_title", "original_title"]
        ed.admin_locked_fields = ["page_count"]
        db.add(s)
        db.commit()

    # Downgrade DEVE bloccarsi finché esistono correzioni Admin!
    with pytest.raises(RuntimeError, match="bloccato per sicurezza"):
        with engine.begin() as conn:
            ctx = MigrationContext.configure(conn)
            with Operations.context(ctx):
                mig.downgrade()

    # Backup .json.gz -> verifica che admin_overrides e admin_locked_fields siano salvati e ripristinati
    bk_file = None
    try:
        with SessionLocal() as db:
            bk = backup_manager.create_full_database_backup(db, note="test_7c_p3", subdir="database")
            bk_file = backup_manager.find_backup_file(bk["filename"])
            assert bk_file is not None and bk_file.exists()

        # Ripristino su un secondo DB pulito
        db2_path = tmp_path / "m_p3_restored.sqlite3"
        engine2 = create_engine(f"sqlite:///{db2_path}", connect_args={"check_same_thread": False})
        Base.metadata.create_all(bind=engine2)
        Session2 = sessionmaker(bind=engine2, autoflush=False, autocommit=False)
        with Session2() as db2:
            backup_manager.restore_full_database_backup(db2, bk["filename"])
            w_res = db2.execute(select(BookWork)).scalar_one()
            ed_res = db2.execute(select(BookEdition)).scalar_one()
            s_res = db2.execute(select(BookSaga)).scalar_one()
            assert w_res.admin_locked_fields == ["canonical_title", "original_title"]
            assert ed_res.admin_locked_fields == ["page_count"]
            assert s_res.admin_overrides["hidden_qids"] == ["Q999"]
    finally:
        if bk_file is not None and bk_file.exists():
            bk_file.unlink()

    # Svuotate le correzioni Admin, il downgrade scende pulito e il re-upgrade risale
    with SessionLocal() as db:
        db.execute(select(BookWork)).scalar_one().admin_locked_fields = None
        db.execute(select(BookEdition)).scalar_one().admin_locked_fields = None
        db.execute(select(BookSaga)).scalar_one().admin_overrides = None
        db.commit()

    with engine.begin() as conn:
        ctx = MigrationContext.configure(conn)
        with Operations.context(ctx):
            mig.downgrade()
            mig.upgrade()


def test_admin_edit_locks_fields_against_enrichment_and_handles_isbn_409(sqlite_isolated_session):
    db = sqlite_isolated_session
    user = _make_user(db, "u_normal_lock")
    w1, ed1 = _make_work(db, "Dune", "Frank Herbert", isbn_13="9788804680604", pages=450)
    w2, ed2 = _make_work(db, "Dune Doppio", "Frank Herbert", isbn_13="9788845292613", pages=460)

    # Scelte personali dell'utente e storico passato
    tr = UserBookTracking(
        user_id=user.id,
        work_id=w1.id,
        edition_id=ed1.id,
        status="read",
        preferred_format="paper",
        total_pages_override=500,
        custom_poster_path="/uploads/my_custom_cover.jpg",
    )
    log = UserBookLog(
        user_id=user.id,
        work_id=w1.id,
        edition_id=ed1.id,
        cycle_number=1,
        reading_format="paper",
        residual_pages=450,
        rating=9.0,
        finished_date_precision="day",
        finished_rome_date=date(2026, 10, 1),
        finished_year=2026,
    )
    db.add_all([tr, log])
    db.commit()

    # 1) Admin modifica Opera e SVUOTA original_title + overview
    updated_w = cat_svc.update_admin_book_work(
        db,
        work_id=w1.id,
        payload=AdminBookWorkUpdateRequest(
            canonical_title="Dune (Corretto Admin)",
            original_title=None,
            overview=None,
            first_published_year=1965,
        ),
    )
    assert updated_w.canonical_title == "Dune (Corretto Admin)"
    assert updated_w.original_title is None
    assert updated_w.overview is None
    assert "original_title" in updated_w.admin_locked_fields
    assert "overview" in updated_w.admin_locked_fields

    # 2) Admin modifica Edizione (pagine 450 -> 512, formato paper -> ebook)
    updated_ed = cat_svc.update_admin_book_edition(
        db,
        edition_id=ed1.id,
        payload=AdminBookEditionUpdateRequest(page_count=512, format="ebook", publisher=None),
    )
    assert updated_ed.editions[0].page_count == 512
    assert updated_ed.editions[0].publisher is None
    assert "publisher" in updated_ed.editions[0].admin_locked_fields

    # Scelte personali utente e storico passato NON cambiano!
    db.refresh(tr)
    db.refresh(log)
    assert tr.total_pages_override == 500
    assert tr.custom_poster_path == "/uploads/my_custom_cover.jpg"
    assert log.residual_pages == 450
    assert log.reading_format == "paper"

    # 3) Arricchimento automatico NON deve sovrascrivere i campi corretti o svuotati dall'Admin!
    plan = EnrichmentPlan(
        work_updates={
            "original_title": "Dune External Override",
            "overview": "Trama esterna che NON deve sovrascrivere lo svuotamento Admin",
            "overview_source": "apple_books",
            "first_published_year": 1964,
        },
        edition_updates={
            ed1.id: {"publisher": "Editore Esterno Vietato", "page_count": 999},
        },
    )
    enrich_svc._apply_enrichment_plan_sync(db, work_id=w1.id, plan=plan)
    db.refresh(w1)
    db.refresh(ed1)
    assert w1.original_title is None
    assert w1.overview is None
    assert w1.first_published_year == 1965
    assert ed1.publisher is None
    assert ed1.page_count == 512

    # 4) Conflitto ISBN su un'altra Opera -> 409 ISBN_CONFLICT con proposta unione (mai 500!)
    with pytest.raises(Exception) as exc_info:
        cat_svc.update_admin_book_edition(
            db,
            edition_id=ed1.id,
            payload=AdminBookEditionUpdateRequest(isbn_13="978-88-452-9261-3"),
        )
    err = exc_info.value
    assert getattr(err, "status_code", None) == 409
    assert err.detail["code"] == "ISBN_CONFLICT"
    assert err.detail["conflicting_work_id"] == w2.id
    assert err.detail["same_work"] is False


def test_admin_saga_overrides_visible_to_other_user_and_manual_saga_merge(
    sqlite_isolated_session, monkeypatch
):
    db = sqlite_isolated_session
    other_user = _make_user(db, "u_reader_other")
    w1, _ = _make_work(db, "Libro Saga 1", "Autore Saga")
    w2, _ = _make_work(db, "Libro Saga 2", "Autore Saga")

    # Saga creata a mano sconosciuta a Wikidata + una saga duplicata da unire
    saga_main = BookSaga(name="Cronache Create a Mano", normalized_name="cronache create a mano", source="manual")
    saga_dup = BookSaga(name="Cronache Duplicate", normalized_name="cronache duplicate", source="manual")
    db.add_all([saga_main, saga_dup])
    db.flush()
    db.add_all([
        BookWorkSaga(saga_id=saga_main.id, work_id=w1.id, position=1, position_label="1"),
        BookWorkSaga(saga_id=saga_dup.id, work_id=w1.id, position=1, position_label="1"),  # sovrapposto!
        BookWorkSaga(saga_id=saga_dup.id, work_id=w2.id, position=2, position_label="2"),
        UserBookTracking(user_id=other_user.id, work_id=w1.id, status="read", preferred_format="paper"),
    ])
    db.commit()

    # 1) Unione due saghe senza errore UNIQUE
    merged = saga_admin_svc.merge_admin_book_sagas_sync(
        db, target_saga_id=saga_main.id, source_saga_id=saga_dup.id
    )
    assert merged.works_count == 2

    # 2) Admin rinomina, nasconde work:w2, cambia numero a w1 ("1.5") e aggiunge volume manuale #3
    saga_admin_svc.update_admin_book_saga_sync(
        db,
        saga_id=saga_main.id,
        payload=AdminBookSagaUpdateRequest(
            name="Cronache Ufficiali Admin",
            hide_keys=[f"work:{w2.id}"],
            position_overrides={f"work:{w1.id}": "1.5"},
            add_volume=AdminSagaAddedVolumeInput(title="Volume 3 Inedito", position="3", published_year=2027),
        ),
    )

    # 3) Un ALTRO utente apre la scheda di w1 (Wikidata non conosce la saga) -> vede subito le correzioni Admin!
    TestSession = sessionmaker(bind=db.get_bind(), autoflush=False, autocommit=False)
    monkeypatch.setattr("backend.domains.trackers.book_saga_full_db.SessionLocal", TestSession)

    async def _no_wd(*args, **kwargs):
        return {"found": False}

    monkeypatch.setattr("backend.domains.trackers.book_saga_full_service.fetch_or_cached_wikidata_saga_payload", _no_wd)

    res = asyncio.run(get_full_sagas_for_book(user_id=other_user.id, work_id=w1.id))
    assert len(res.sagas) == 1
    sg = res.sagas[0]
    assert sg.name == "Cronache Ufficiali Admin"
    titles = [v.title for v in sg.volumes]
    assert "Libro Saga 1" in titles
    assert "Volume 3 Inedito" in titles
    assert "Libro Saga 2" not in titles  # nascosto dall'Admin!
    v1 = next(v for v in sg.volumes if v.work_id == w1.id)
    assert v1.position == "1.5"


def test_admin_books_rbac_403_and_zero_canary_privacy_leak(sqlite_isolated_session):
    db = sqlite_isolated_session
    admin_u = _make_user(db, "admin_7c", is_superuser=True)
    normal_u = _make_user(db, "CANARINO_USER_7C", is_superuser=False)
    w, ed = _make_work(db, "Libro Privacy", "Autore Privacy")
    s = BookSaga(name="Saga Privacy", normalized_name="saga privacy", source="manual")
    db.add(s)
    db.flush()
    db.add(BookWorkSaga(saga_id=s.id, work_id=w.id, position=1))

    # Dati personali canarino dell'utente normale (MAI esposti in /admin/books/*)
    db.add(UserBookTracking(user_id=normal_u.id, work_id=w.id, edition_id=ed.id, status="read", preferred_format="paper"))
    db.add(
        UserBookLog(
            user_id=normal_u.id,
            work_id=w.id,
            edition_id=ed.id,
            cycle_number=1,
            reading_format="paper",
            notes="CANARINO_RECENSIONE_PRIVATA_7C",
            review_visibility="private",
        )
    )
    db.add(BookQuote(user_id=normal_u.id, work_id=w.id, quote_text="CANARINO_CITAZIONE_7C"))
    ml = MediaList(user_id=normal_u.id, name="CANARINO_LISTA_PRIVATA_7C")
    db.add(ml)
    db.flush()
    db.add(MediaListItem(list_id=ml.id, media_type="book", book_work_id=w.id))
    db.commit()

    def _override_db():
        yield db

    # 1) Utente normale -> 403 su OGNI rotta /admin/books/*
    app.dependency_overrides[deps.get_db] = _override_db
    app.dependency_overrides[deps.get_current_user] = lambda: normal_u
    app.dependency_overrides[deps.get_current_app_user] = lambda: normal_u
    try:
        client = TestClient(app)
        forbidden_calls = [
            ("GET", "/admin/books/overview-counts"),
            ("GET", "/admin/books/works"),
            ("GET", f"/admin/books/works/{w.id}"),
            ("PATCH", f"/admin/books/works/{w.id}"),
            ("PATCH", f"/admin/books/editions/{ed.id}"),
            ("GET", "/admin/books/sagas"),
            ("GET", f"/admin/books/sagas/{s.id}"),
            ("PATCH", f"/admin/books/sagas/{s.id}"),
            ("POST", f"/admin/books/sagas/{s.id}/merge"),
            ("GET", "/admin/books/merge-proposals"),
            ("GET", "/admin/books/merge-ledger"),
            ("GET", "/admin/books/purge-source-content/preview?source=apple_books"),
            ("POST", "/admin/books/purge-source-content"),
        ]
        for method, path in forbidden_calls:
            r = client.request(method, path, json={})
            assert r.status_code == 403, f"Atteso 403 su {method} {path}, ottenuto {r.status_code}"

        # 2) Admin SuperUser -> 200 e ZERO canarini in tutte le risposte GET
        app.dependency_overrides[deps.get_current_user] = lambda: admin_u
        app.dependency_overrides[deps.get_current_app_user] = lambda: admin_u
        canaries = (
            "CANARINO_USER_7C",
            "CANARINO_RECENSIONE_PRIVATA_7C",
            "CANARINO_NOTE_PRIVATE_7C",
            "CANARINO_CITAZIONE_7C",
            "CANARINO_LISTA_PRIVATA_7C",
        )
        for path in (
            "/admin/books/overview-counts",
            "/admin/books/works",
            f"/admin/books/works/{w.id}",
            "/admin/books/sagas",
            "/admin/books/merge-proposals",
            "/admin/books/merge-ledger",
        ):
            r = client.get(path)
            assert r.status_code == 200, f"Errore su {path}: {r.text}"
            body = json.dumps(r.json(), ensure_ascii=False)
            for c in canaries:
                assert c not in body, f"LEAK PRIVACY: '{c}' trovato in {path}"
    finally:
        app.dependency_overrides.clear()


def test_stats_star_ratings_not_double_halved_and_sagas_summary_with_json_overrides(
    sqlite_isolated_session,
):
    """Regressione live 7C: ratings.average/distribution in stelle 0.5..5.0 (mai dimezzati 2 volte) e sagas-summary OK con admin_overrides JSON."""
    from datetime import date
    from backend.domains.trackers.book_saga_service import get_user_sagas_summary_sync
    from backend.domains.trackers.book_stats_service import get_book_full_stats_sync

    db = sqlite_isolated_session
    u = _make_user(db, "u_stars_7c")
    w, ed = _make_work(db, "Libro Stelle", "Autore Stelle")
    w.genres = "Giallo"
    s = BookSaga(
        name="Saga JSON Test",
        normalized_name="saga json test",
        source="manual",
        admin_overrides={"hidden_keys": [], "position_overrides": {}, "added_volumes": []},
    )
    db.add(s)
    db.flush()
    db.add(BookWorkSaga(saga_id=s.id, work_id=w.id, position=1, position_label="1"))
    db.add(UserBookTracking(user_id=u.id, work_id=w.id, edition_id=ed.id, status="read", preferred_format="paper"))
    db.add_all([
        UserBookLog(
            user_id=u.id, work_id=w.id, edition_id=ed.id, cycle_number=1, reading_format="paper",
            rating=9.0, finished_rome_date=date(2027, 1, 1), finished_year=2027, finished_date_precision="day",
        ),
        UserBookLog(
            user_id=u.id, work_id=w.id, edition_id=ed.id, cycle_number=2, reading_format="paper",
            rating=10.0, finished_rome_date=date(2027, 1, 2), finished_year=2027, finished_date_precision="day",
        ),
    ])
    db.commit()

    # 1) sagas-summary deve funzionare senza errori SQL anche con colonna JSON `admin_overrides`
    sagas_sum = get_user_sagas_summary_sync(db, user_id=u.id)
    assert len(sagas_sum) == 1 and sagas_sum[0].name == "Saga JSON Test"

    # 2) ratings: DB 9.0 (4.5★) e 10.0 (5.0★) -> media = 4.8★ (NON 2.4★ né 1.2★!), bucket = 4.5 e 5.0
    fs = get_book_full_stats_sync(db, user_id=u.id)
    assert fs.ratings.average == 4.8
    dist_nonzero = {d.rating: d.count for d in fs.ratings.distribution if d.count > 0}
    assert dist_nonzero == {4.5: 1, 5.0: 1}
    assert fs.reread.most_reread[0].average_stars == 4.8
    assert fs.reread.guilty_pleasures[0].average_stars == 4.8
