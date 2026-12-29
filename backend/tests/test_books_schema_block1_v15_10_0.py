"""
Test automatici del Blocco 1 (`v15.10.0` Libri — Opera + Edizioni, tentativi abbandonati,
migrazione additiva con guardie, backup/restore `.json.gz` isolato, `purge-user` e `SQL_ASCII`).
"""
from __future__ import annotations

from datetime import date, datetime, timezone
from decimal import Decimal
from pathlib import Path
from unittest.mock import patch

import pytest
from alembic.operations import Operations
from alembic.runtime.migration import MigrationContext
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, inspect as sa_inspect, select, text
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from backend.core import backup_manager, deps
from backend.core.database import Base
from backend.core.models import import_all_models
from backend.domains.categories.models import CategoryGenre, UserCategory
from backend.domains.trackers.book_models import (
    BookAbandonedAttempt,
    BookCatalog,
    BookEdition,
    BookQuote,
    BookSaga,
    BookWork,
    BookWorkMergeLedger,
    BookWorkMergeProposal,
    BookWorkSaga,
    UserBookLog,
    UserBookReadingSession,
    UserBookTracking,
    UserMediaOwnership,
)
from backend.domains.trackers.book_text_utils import (
    isbn10_to_isbn13,
    normalize_book_text,
    normalize_isbn13,
    utf8_safe_truncate,
)
from backend.domains.trackers.models import MediaList, MediaListItem, TrackerReviewTag
from backend.domains.users.models import User
from backend.main import app

import_all_models()


def _load_block1_migration_module():
    import importlib.util

    mig_path = (
        Path(__file__).resolve().parents[2]
        / "alembic"
        / "versions"
        / "k9f0a1b2c3d4_v15_10_0_books_works_editions.py"
    )
    spec = importlib.util.spec_from_file_location("mig_k9f0a1b2c3d4", mig_path)
    assert spec and spec.loader
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def _create_v15_9_20_legacy_sqlite_schema(engine) -> None:
    """Crea le sole tabelle pre-v15.10.0 rilevanti per collaudare le guardie upgrade/downgrade."""
    ddl_statements = [
        """
        CREATE TABLE users (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            username VARCHAR(50) NOT NULL,
            email VARCHAR(100) NOT NULL,
            password_hash VARCHAR(255) NOT NULL
        )
        """,
        """
        CREATE TABLE tmdb_movies (
            tmdb_id INTEGER PRIMARY KEY,
            title VARCHAR(255) NOT NULL
        )
        """,
        """
        CREATE TABLE book_catalog (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            title VARCHAR(300) NOT NULL
        )
        """,
        """
        CREATE TABLE user_book_tracking (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
            book_id INTEGER NOT NULL REFERENCES book_catalog(id) ON DELETE CASCADE,
            status VARCHAR(50) NOT NULL DEFAULT 'to_read',
            UNIQUE (user_id, book_id)
        )
        """,
        """
        CREATE TABLE book_user_logs (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
            book_id INTEGER NOT NULL REFERENCES book_catalog(id) ON DELETE CASCADE
        )
        """,
        """
        CREATE TABLE book_reading_sessions (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
            book_id INTEGER NOT NULL REFERENCES book_catalog(id) ON DELETE CASCADE,
            session_date DATETIME NOT NULL
        )
        """,
        """
        CREATE TABLE tracker_book_quotes (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
            book_id INTEGER NOT NULL REFERENCES book_catalog(id) ON DELETE CASCADE,
            quote_text TEXT NOT NULL
        )
        """,
        """
        CREATE TABLE media_lists (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
            name VARCHAR(100) NOT NULL
        )
        """,
        """
        CREATE TABLE media_list_items (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            list_id INTEGER NOT NULL REFERENCES media_lists(id) ON DELETE CASCADE,
            book_id INTEGER NULL REFERENCES book_catalog(id) ON DELETE CASCADE,
            media_type VARCHAR(20) NOT NULL DEFAULT 'tv'
        )
        """,
        """
        CREATE TABLE tracker_review_tags (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
            book_log_id INTEGER NULL REFERENCES book_user_logs(id) ON DELETE CASCADE
        )
        """,
    ]
    with engine.begin() as conn:
        for stmt in ddl_statements:
            conn.execute(text(stmt))


def test_sql_ascii_utf8_safe_truncate_and_normalization():
    # Caratteri multi-byte UTF-8 ("è" = 2 byte, "€" = 3 byte, "📚" = 4 byte)
    accented = "L'età dell'oro — così è (se vi pare) €📚"
    for limit in (1, 2, 5, 6, 7, 15, 25, len(accented.encode("utf-8")) - 1):
        truncated = utf8_safe_truncate(accented, limit)
        assert truncated is not None
        encoded = truncated.encode("utf-8")
        assert len(encoded) <= limit
        assert encoded.decode("utf-8") == truncated

    assert normalize_book_text("  L'Amica Geniale: Vol. 1!  ") == "l amica geniale vol 1"
    assert normalize_book_text("Été — À la recherche") == "ete a la recherche"
    assert isbn10_to_isbn13("88-452-9261-4") == "9788845292613"
    assert normalize_isbn13("978-88-452-9261-3") == "9788845292613"
    assert normalize_isbn13(None, "8845292614") == "9788845292613"


def test_migration_upgrade_stops_before_any_ddl_if_legacy_book_rows_exist():
    mig = _load_block1_migration_module()
    engine = create_engine("sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool)
    _create_v15_9_20_legacy_sqlite_schema(engine)

    with engine.begin() as conn:
        conn.execute(text("INSERT INTO book_catalog (title) VALUES ('Libro Temporaneo')"))

    with engine.begin() as conn:
        ctx = MigrationContext.configure(conn)
        with Operations.context(ctx):
            with pytest.raises(RuntimeError, match="interrotta PRIMA di modificare lo schema"):
                mig.upgrade()

    # Nessuna nuova tabella deve essere stata creata
    tables_after = set(sa_inspect(engine).get_table_names())
    assert "book_works" not in tables_after
    assert "book_editions" not in tables_after
    assert "book_abandoned_attempts" not in tables_after


def test_migration_upgrade_downgrade_and_downgrade_guard_on_new_data():
    mig = _load_block1_migration_module()
    engine = create_engine("sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool)
    _create_v15_9_20_legacy_sqlite_schema(engine)

    # 1. Upgrade pulito su DB con 0 righe Libri
    with engine.begin() as conn:
        ctx = MigrationContext.configure(conn)
        with Operations.context(ctx):
            mig.upgrade()

    tables_up = set(sa_inspect(engine).get_table_names())
    for expected in (
        "book_works",
        "book_editions",
        "book_abandoned_attempts",
        "book_sagas",
        "book_work_sagas",
        "user_media_ownerships",
        "book_work_merge_proposals",
        "book_work_merge_ledger",
    ):
        assert expected in tables_up

    # 2. Inserisci dati nuovi con book_id = NULL -> downgrade DEVE fermarsi
    with engine.begin() as conn:
        conn.execute(text("INSERT INTO users (id, username, email, password_hash) VALUES (1, 'u1', 'u1@ex.it', 'x')"))
        conn.execute(
            text(
                "INSERT INTO book_works (id, canonical_title, normalized_title, authors) "
                "VALUES (10, 'Dune', 'dune', '[\"Frank Herbert\"]')"
            )
        )
        conn.execute(
            text(
                "INSERT INTO user_book_tracking (user_id, book_id, work_id, status) "
                "VALUES (1, NULL, 10, 'reading')"
            )
        )

    with engine.begin() as conn:
        ctx = MigrationContext.configure(conn)
        with Operations.context(ctx):
            with pytest.raises(RuntimeError, match="Downgrade v15.10.0 bloccato"):
                mig.downgrade()

    # 3. Rimozione dati temporanei -> downgrade e ri-upgrade riescono puliti
    with engine.begin() as conn:
        conn.execute(text("DELETE FROM user_book_tracking"))
        conn.execute(text("DELETE FROM book_works"))

    with engine.begin() as conn:
        ctx = MigrationContext.configure(conn)
        with Operations.context(ctx):
            mig.downgrade()

    tables_down = set(sa_inspect(engine).get_table_names())
    assert "book_works" not in tables_down
    assert "book_abandoned_attempts" not in tables_down

    with engine.begin() as conn:
        ctx = MigrationContext.configure(conn)
        with Operations.context(ctx):
            mig.upgrade()
    assert "book_works" in set(sa_inspect(engine).get_table_names())


def test_partial_unique_indexes_and_backup_restore_isolated_db_with_merged_into_work_id(tmp_path: Path):
    """
    Collauda backup .json.gz + restore su DB isolato (MAI su test-smart/prod),
    incluse tutte le nuove tabelle Libri e la self-FK `book_works.merged_into_work_id`.
    """
    src_engine = create_engine("sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool)
    dst_engine = create_engine("sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool)
    Base.metadata.create_all(bind=src_engine)
    Base.metadata.create_all(bind=dst_engine)

    SrcSession = sessionmaker(bind=src_engine)
    DstSession = sessionmaker(bind=dst_engine)

    now = datetime(2026, 12, 29, 10, 0, tzinfo=timezone.utc)
    with SrcSession() as db:
        u1 = User(id=1, username="admin_test", email="admin@ex.it", password_hash="h", is_superuser=True)
        u2 = User(id=2, username="reader_test", email="reader@ex.it", password_hash="h", is_superuser=False)
        db.add_all([u1, u2])
        db.flush()

        w_target = BookWork(
            id=100,
            canonical_title="Il nome della rosa",
            normalized_title="il nome della rosa",
            authors=["Umberto Eco"],
            authors_text="Umberto Eco",
            primary_author_norm="umberto eco",
            overview="Sinossi Apple",
            overview_source="apple_books",
            default_cover_url="https://is1-ssl.mzstatic.com/example.jpg",
            cover_source="apple_books",
            big_book_id=424242,
            created_by_user_id=u1.id,
        )
        db.add(w_target)
        db.flush()

        w_merged = BookWork(
            id=101,
            canonical_title="Il nome della rosa (dup)",
            normalized_title="il nome della rosa dup",
            authors=["Umberto Eco"],
            primary_author_norm="umberto eco",
            merged_into_work_id=w_target.id,
            created_by_user_id=u2.id,
        )
        db.add(w_merged)
        db.flush()

        ed1 = BookEdition(
            id=200,
            work_id=w_target.id,
            title="Il nome della rosa",
            format="paper",
            binding_detail="paperback",
            page_count=503,
            isbn_13="9788845292613",
            source="open_library",
            source_url="https://openlibrary.org/books/OL1M",
            openlibrary_edition_key="OL1M",
            openlibrary_cover_id=123456,
            cover_url="https://covers.openlibrary.org/b/id/123456-L.jpg?default=false",
            cover_source="open_library",
            created_by_user_id=u2.id,
        )
        db.add(ed1)
        db.flush()

        # Verifica che l'indice UNIQUE parziale su isbn_13 blocchi i duplicati (e che NULL resti ammesso)
        ed_null_a = BookEdition(work_id=w_target.id, title="Edizione manuale A", format="ebook", source="manual")
        ed_null_b = BookEdition(work_id=w_target.id, title="Edizione manuale B", format="audiobook", source="manual")
        db.add_all([ed_null_a, ed_null_b])
        db.flush()

        with db.begin_nested():
            db.add(
                BookEdition(
                    work_id=w_target.id,
                    title="Dup ISBN",
                    format="paper",
                    isbn_13="9788845292613",
                    source="manual",
                )
            )
            with pytest.raises(IntegrityError):
                db.flush()

        saga = BookSaga(name="Ciclo Test", normalized_name="ciclo test", source="manual", created_by_user_id=u2.id)
        db.add(saga)
        db.flush()
        db.add(BookWorkSaga(saga_id=saga.id, work_id=w_target.id, position=Decimal("1.50"), position_label="1.5", created_by_user_id=u2.id))

        tracking = UserBookTracking(
            user_id=u2.id,
            book_id=None,
            work_id=w_target.id,
            edition_id=ed1.id,
            status="reading",
            current_cycle_number=2,
            current_page=50,
            progress_percent=10.0,
            progress_unit="pages",
            preferred_format="paper",
            started_at=now,
            started_rome_date=date(2026, 12, 20),
        )
        db.add(tracking)
        db.add(
            BookAbandonedAttempt(
                user_id=u2.id,
                work_id=w_target.id,
                edition_id=ed1.id,
                cycle_number=1,
                reading_format="paper",
                started_rome_date=date(2026, 11, 1),
                dropped_rome_date=date(2026, 11, 10),
                stopped_page=100,
                stopped_percent=19.9,
                unlogged_pages=100,
            )
        )
        log = UserBookLog(
            user_id=u2.id,
            book_id=None,
            work_id=w_target.id,
            edition_id=ed1.id,
            cycle_number=2,
            rating=9.0,
            notes="Capolavoro",
            private_notes="Nota segreta",
            review_visibility="public",
            reading_format="paper",
            started_rome_date=date(2026, 12, 20),
            finished_date_precision="day",
            finished_rome_date=date(2026, 12, 28),
            finished_year=2026,
            residual_pages=250,
        )
        db.add(log)
        db.flush()
        db.add(
            UserBookReadingSession(
                user_id=u2.id,
                book_id=None,
                work_id=w_target.id,
                edition_id=ed1.id,
                reading_log_id=log.id,
                cycle_number=2,
                segment_number=1,
                reading_format="paper",
                input_unit="pages",
                from_page=0,
                to_page=50,
                pages_read=50,
                session_date=now,
                session_rome_date=date(2026, 12, 21),
                session_rome_hour=11,
            )
        )
        db.add(BookQuote(user_id=u2.id, book_id=None, work_id=w_target.id, quote_text="Stat rosa pristina", page_number=503))
        db.add(
            UserMediaOwnership(
                user_id=u2.id,
                media_type="book",
                book_work_id=w_target.id,
                book_edition_id=ed1.id,
                owned_format="paper",
                copies_count=1,
            )
        )
        ml = MediaList(user_id=u2.id, name="Libri preferiti", visibility="private")
        db.add(ml)
        db.flush()
        db.add(MediaListItem(list_id=ml.id, book_id=None, book_work_id=w_target.id, media_type="book"))
        db.add(BookWorkMergeProposal(left_work_id=w_target.id, right_work_id=w_merged.id, match_reason="same_title_author"))
        db.add(
            BookWorkMergeLedger(
                operation_type="merge_works",
                target_work_id=w_target.id,
                source_work_id=w_merged.id,
                affected_edition_ids=[ed1.id],
                reversal_snapshot={"moved_trackings": [{"tracking_id": 1, "user_id": u2.id}]},
                performed_by_user_id=u1.id,
            )
        )
        db.commit()

    with patch.object(backup_manager, "BACKUPS_BASE_DIR", tmp_path):
        with SrcSession() as src_db:
            meta = backup_manager.create_full_database_backup(src_db, note="Test Blocco 1", subdir="database")
            assert meta["total_records"] > 0

        with DstSession() as dst_db:
            restored = backup_manager.restore_database_from_json_file(
                dst_db, meta["filename"], backup_manager.find_backup_file
            )
            assert restored["status"] == "success"

            restored_merged = dst_db.get(BookWork, 101)
            assert restored_merged is not None
            assert restored_merged.merged_into_work_id == 100
            assert dst_db.execute(select(BookAbandonedAttempt)).scalars().one().unlogged_pages == 100
            assert dst_db.execute(select(UserMediaOwnership)).scalars().one().owned_format == "paper"
            assert dst_db.execute(select(BookWorkSaga)).scalars().one().position == Decimal("1.50")
            assert dst_db.execute(select(BookWorkMergeLedger)).scalars().one().performed_by_user_id == 1


def test_purge_deleted_user_cleans_book_personal_data_and_preserves_shared_catalog():
    engine = create_engine("sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool)
    Base.metadata.create_all(bind=engine)
    SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)

    now = datetime(2026, 12, 29, 10, 0, tzinfo=timezone.utc)
    with SessionLocal() as db:
        admin = User(id=1, username="admin_su", email="admin@ex.it", password_hash="h", is_superuser=True)
        victim = User(
            id=42,
            username="reader_to_purge",
            email="purge@ex.it",
            password_hash="h",
            is_superuser=False,
            deleted_at=now,
        )
        other = User(id=43, username="other_reader", email="other@ex.it", password_hash="h", is_superuser=False)
        db.add_all([admin, victim, other])
        db.flush()

        work_a = BookWork(
            canonical_title="Dune",
            normalized_title="dune",
            authors=["Frank Herbert"],
            primary_author_norm="frank herbert",
            created_by_user_id=victim.id,
        )
        work_b = BookWork(
            canonical_title="Dune Messia",
            normalized_title="dune messia",
            authors=["Frank Herbert"],
            primary_author_norm="frank herbert",
            created_by_user_id=other.id,
        )
        db.add_all([work_a, work_b])
        db.flush()

        ed = BookEdition(work_id=work_a.id, title="Dune", format="paper", source="manual", created_by_user_id=victim.id)
        db.add(ed)
        db.flush()

        cat = UserCategory(user_id=victim.id, category_name="Sci-Fi", genre=CategoryGenre.MEDIA_TAG)
        db.add(cat)
        db.flush()

        db.add(UserBookTracking(user_id=victim.id, book_id=None, work_id=work_a.id, edition_id=ed.id, status="reading"))
        log = UserBookLog(user_id=victim.id, book_id=None, work_id=work_a.id, edition_id=ed.id, rating=10.0, private_notes="segreto")
        db.add(log)
        db.flush()
        db.add(TrackerReviewTag(user_id=victim.id, category_id=cat.id, book_log_id=log.id))
        db.add(
            UserBookReadingSession(
                user_id=victim.id,
                book_id=None,
                work_id=work_a.id,
                edition_id=ed.id,
                reading_log_id=log.id,
                pages_read=40,
                session_date=now,
                session_rome_date=date(2026, 12, 28),
            )
        )
        db.add(
            BookAbandonedAttempt(
                user_id=victim.id,
                work_id=work_a.id,
                edition_id=ed.id,
                cycle_number=1,
                unlogged_pages=25,
            )
        )
        db.add(BookQuote(user_id=victim.id, book_id=None, work_id=work_a.id, quote_text="La paura uccide la mente"))
        db.add(UserMediaOwnership(user_id=victim.id, media_type="book", book_work_id=work_a.id, owned_format="paper"))
        saga = BookSaga(name="Dune", normalized_name="dune", created_by_user_id=victim.id)
        db.add(saga)
        db.flush()
        db.add(BookWorkSaga(saga_id=saga.id, work_id=work_a.id, position=Decimal("1.00"), created_by_user_id=victim.id))
        ledger = BookWorkMergeLedger(
            operation_type="merge_works",
            target_work_id=work_a.id,
            source_work_id=work_b.id,
            affected_edition_ids=[ed.id],
            reversal_snapshot={
                "moved_trackings": [
                    {"tracking_id": 1, "user_id": victim.id},
                    {"tracking_id": 2, "user_id": other.id},
                ],
                "user_backup": {str(victim.id): {"status": "reading"}, str(other.id): {"status": "read"}},
            },
            performed_by_user_id=victim.id,
        )
        db.add(ledger)
        db.commit()
        work_a_id = work_a.id
        ledger_id = ledger.id

    def _override_get_db():
        s = SessionLocal()
        try:
            yield s
        finally:
            s.close()

    def _override_superuser():
        with SessionLocal() as s:
            u = s.get(User, 1)
            s.expunge(u)
            return u

    from fastapi import FastAPI
    from backend.domains.admin.router import router as admin_router

    test_app = FastAPI()
    test_app.include_router(admin_router)
    test_app.dependency_overrides[deps.get_db] = _override_get_db
    test_app.dependency_overrides[deps.require_superuser] = _override_superuser
    try:
        client = TestClient(test_app)
        resp = client.delete("/admin/maintenance/purge-user/42")
        assert resp.status_code == 200, resp.text
    finally:
        test_app.dependency_overrides.clear()

    with SessionLocal() as db:
        assert db.get(User, 42) is None
        assert db.execute(select(UserBookTracking).where(UserBookTracking.user_id == 42)).all() == []
        assert db.execute(select(UserBookLog).where(UserBookLog.user_id == 42)).all() == []
        assert db.execute(select(UserBookReadingSession).where(UserBookReadingSession.user_id == 42)).all() == []
        assert db.execute(select(BookAbandonedAttempt).where(BookAbandonedAttempt.user_id == 42)).all() == []
        assert db.execute(select(BookQuote).where(BookQuote.user_id == 42)).all() == []
        assert db.execute(select(UserMediaOwnership).where(UserMediaOwnership.user_id == 42)).all() == []

        # Il catalogo condiviso e il ledger restano integri con SET NULL e snapshot ripulito
        preserved_work = db.get(BookWork, work_a_id)
        assert preserved_work is not None
        assert preserved_work.created_by_user_id is None

        preserved_ledger = db.get(BookWorkMergeLedger, ledger_id)
        assert preserved_ledger is not None
        assert preserved_ledger.performed_by_user_id is None
        assert preserved_ledger.reversal_snapshot["moved_trackings"] == [{"tracking_id": 2, "user_id": 43}]
        assert "42" not in preserved_ledger.reversal_snapshot["user_backup"]
        assert "43" in preserved_ledger.reversal_snapshot["user_backup"]
