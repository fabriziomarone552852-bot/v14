"""
Test del nuovo endpoint `POST /trackers/books/{work_id}/editions` introdotto nel Blocco 7B-1
per "Aggiungi edizione" dentro "Personalizza edizione":
- Crea una nuova edizione sull'Opera SENZA alterare lo stato o il progresso di lettura corrente;
- Riusa l'edizione esistente se l'ISBN-13 esiste già (mai 500);
- Segue il redirect di un'Opera unita (`merged_into_work_id`);
- Restituisce 422 su ISBN-13 non valido e 404 su Opera inesistente.
"""
from __future__ import annotations

from typing import Iterator

from fastapi.testclient import TestClient
import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import Session, sessionmaker
from sqlalchemy.pool import StaticPool

import backend.main  # noqa: F401
from backend.core.database import Base
from backend.core.deps import get_current_app_user, get_db
from backend.domains.trackers.book_models import UserBookTracking
from backend.domains.trackers.book_work_models import BookEdition, BookWork
from backend.domains.users.models import User
from backend.main import app


@pytest.fixture()
def sqlite_db_session() -> Iterator[Session]:
    engine = create_engine(
        "sqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    Base.metadata.create_all(engine)
    SessionLocal = sessionmaker(bind=engine)
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()
        engine.dispose()


def _make_client_for_user(db_session, user: User) -> TestClient:
    def _override_db():
        yield db_session

    def _override_user():
        return user

    app.dependency_overrides[get_db] = _override_db
    app.dependency_overrides[get_current_app_user] = _override_user
    return TestClient(app)


def test_add_edition_preserves_reading_progress_and_reuses_isbn(sqlite_db_session):
    user = User(
        username="ed_tester_7b1",
        email="ed_tester_7b1@example.com",
        password_hash="x",
        is_superuser=False,
    )
    sqlite_db_session.add(user)
    sqlite_db_session.commit()
    sqlite_db_session.refresh(user)

    client = _make_client_for_user(sqlite_db_session, user)
    try:
        # 1. Crea libro direttamente in SQLite in-memory e portalo in lettura a pagina 150 su 300
        work = BookWork(
            canonical_title="Dune",
            normalized_title="dune",
            authors=["Frank Herbert"],
            authors_text="Frank Herbert",
            primary_author_norm="frank herbert",
        )
        sqlite_db_session.add(work)
        sqlite_db_session.flush()
        orig_edition = BookEdition(
            work_id=work.id,
            title="Dune",
            format="paper",
            language="it",
            page_count=300,
        )
        sqlite_db_session.add(orig_edition)
        sqlite_db_session.flush()
        tracking = UserBookTracking(
            user_id=user.id,
            work_id=work.id,
            edition_id=orig_edition.id,
            status="reading",
            current_cycle_number=1,
        )
        sqlite_db_session.add(tracking)
        sqlite_db_session.commit()

        work_id = work.id
        orig_edition_id = orig_edition.id

        r_prog = client.post(
            f"/trackers/books/{work_id}/progress",
            json={"unit": "pages", "value": 150, "record_session": True},
        )
        assert r_prog.status_code == 200, r_prog.text

        # 2. Aggiungi nuova edizione da 420 pagine: il tracking NON deve cambiare edizione né pagina!
        r_ed = client.post(
            f"/trackers/books/{work_id}/editions",
            json={
                "format": "paper",
                "binding_detail": "hardcover",
                "publisher": "Fanucci",
                "published_year": 2024,
                "language": "it",
                "page_count": 420,
                "isbn_13": "9788834740002",
            },
        )
        assert r_ed.status_code == 201, r_ed.text
        new_ed = r_ed.json()
        assert new_ed["work_id"] == work_id
        assert new_ed["id"] != orig_edition_id
        assert new_ed["page_count"] == 420
        assert new_ed["binding_detail"] == "hardcover"

        r_det = client.get(f"/trackers/books/{work_id}")
        assert r_det.status_code == 200
        det = r_det.json()
        assert det["tracking"]["edition_id"] == orig_edition_id
        assert det["tracking"]["current_page"] == 150
        assert len(det["editions"]) == 2

        # 3. Cambio edizione a tratti verso la nuova edizione (150/300 -> proposta 210/420)
        r_prev = client.get(
            f"/trackers/books/{work_id}/switch-edition/preview?to_edition_id={new_ed['id']}"
        )
        assert r_prev.status_code == 200
        assert r_prev.json()["proposed_page"] == 210

        # 4. Riuso deterministico se stesso ISBN-13 (mai 500)
        r_dup = client.post(
            f"/trackers/books/{work_id}/editions",
            json={"format": "paper", "page_count": 420, "isbn_13": "9788834740002"},
        )
        assert r_dup.status_code == 201
        assert r_dup.json()["id"] == new_ed["id"]

        # 5. ISBN-13 non valido -> 422 chiaro
        r_bad_isbn = client.post(
            f"/trackers/books/{work_id}/editions",
            json={"format": "paper", "isbn_13": "9788834740009"},
        )
        assert r_bad_isbn.status_code == 422

        # 6. Opera inesistente -> 404
        r_missing = client.post(
            "/trackers/books/999999/editions",
            json={"format": "ebook"},
        )
        assert r_missing.status_code == 404

        # 7. Opera unita (merged_into_work_id) -> aggiunge edizione sull'Opera canonica
        merged_work = BookWork(
            canonical_title="Dune Vecchio",
            normalized_title="dune vecchio",
            authors=["Frank Herbert"],
            authors_text="Frank Herbert",
            primary_author_norm="frank herbert",
            merged_into_work_id=work_id,
        )
        sqlite_db_session.add(merged_work)
        sqlite_db_session.commit()
        sqlite_db_session.refresh(merged_work)

        r_merged = client.post(
            f"/trackers/books/{merged_work.id}/editions",
            json={"format": "audiobook", "audio_duration_minutes": 900, "language": "it"},
        )
        assert r_merged.status_code == 201
        assert r_merged.json()["work_id"] == work_id
        assert r_merged.json()["audio_duration_minutes"] == 900
        assert sqlite_db_session.query(BookEdition).filter_by(work_id=work_id).count() == 3
    finally:
        app.dependency_overrides.clear()
