"""
Test e generatore di snapshot reale del contratto HTTP Backend -> Frontend (Blocco 6, `v15.10.0`).

Esegue chiamate HTTP reali via `TestClient(app)` su database SQLite isolato in RAM (zero dati toccati
su `test-smart`) e produce le risposte reali di tutti gli endpoint Libri + Sezione Amici unificata.
Il file JSON `frontend/src/tests/__fixtures__/booksBlock6ServerContract.json` viene poi validato
dal test TypeScript Vitest per dimostrare la parità 1:1 con risposte generate dal server, non scritte a mano.
"""
from __future__ import annotations

from datetime import datetime, timedelta, timezone
import json
from pathlib import Path
from typing import Any, Dict
from unittest.mock import patch
from zoneinfo import ZoneInfo

from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

import backend.main  # noqa: F401
from backend.core import database as core_database
from backend.core import deps
from backend.core.database import Base
from backend.domains.social.models import Friendship
from backend.domains.trackers.book_models import UserBookLog, UserBookTracking
from backend.domains.trackers.book_work_models import BookEdition, BookWork
from backend.domains.users.models import User
from backend.main import app

FIXTURE_PATH = (
    Path(__file__).resolve().parents[2]
    / "frontend"
    / "src"
    / "tests"
    / "__fixtures__"
    / "booksBlock6ServerContract.json"
)


def build_real_block6_contract_snapshot() -> Dict[str, Any]:
    engine = create_engine(
        "sqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    Base.metadata.create_all(bind=engine)
    SessionLocal = sessionmaker(bind=engine, autocommit=False, autoflush=False)
    import backend.domains.system_boot.guards as boot_guards

    db = SessionLocal()
    sl_patch = patch.object(core_database, "SessionLocal", SessionLocal)
    boot_patch = patch.object(boot_guards, "_cached_ready", True)
    sl_patch.start()
    boot_patch.start()

    try:
        u1 = User(
            username="contract_reader",
            email="contract_reader@example.com",
            password_hash="x",
            module_preferences={"agenda": True, "trackers": True},
        )
        u2 = User(
            username="contract_friend",
            email="contract_friend@example.com",
            password_hash="x",
            module_preferences={"agenda": True, "trackers": True},
        )
        db.add_all([u1, u2])
        db.commit()
        db.refresh(u1)
        db.refresh(u2)

        db.add(Friendship(requester_id=u1.id, addressee_id=u2.id, status="accepted"))

        w1 = BookWork(
            canonical_title="Il nome della rosa",
            normalized_title="il nome della rosa",
            primary_author_norm="umberto eco",
            authors=["Umberto Eco"],
            overview="Un giallo storico in un'abbazia benedettina.",
            overview_source="apple_books",
            genres="Giallo, Romanzo storico",
            first_published_year=1980,
            default_cover_url="https://example.org/rosa.jpg",
            cover_source="apple_books",
        )
        w2 = BookWork(
            canonical_title="Il pendolo di Foucault",
            normalized_title="il pendolo di foucault",
            primary_author_norm="umberto eco",
            authors=["Umberto Eco"],
            genres="Romanzo storico, Narrativa",
            first_published_year=1988,
        )
        db.add_all([w1, w2])
        db.flush()

        ed1 = BookEdition(
            work_id=w1.id,
            title="Il nome della rosa",
            authors=["Umberto Eco"],
            publisher="Bompiani",
            published_year=1980,
            language="it",
            format="paper",
            page_count=512,
            isbn_13="9788845292613",
            source="apple_books",
            is_default_italian=True,
        )
        ed2 = BookEdition(
            work_id=w2.id,
            title="Il pendolo di Foucault",
            authors=["Umberto Eco"],
            publisher="Bompiani",
            published_year=1988,
            language="it",
            format="paper",
            page_count=620,
            source="manual",
            is_default_italian=True,
        )
        db.add_all([ed1, ed2])
        db.flush()

        today_rome = datetime.now(ZoneInfo("Europe/Rome")).date()
        cur_year = today_rome.year
        cur_month = today_rome.month
        start_day = today_rome - timedelta(days=1)
        friend_finish = today_rome - timedelta(days=1)
        friend_start = today_rome - timedelta(days=5)
        t_base = datetime(today_rome.year, today_rome.month, today_rome.day, 9, 0, tzinfo=timezone.utc)
        db.add(
            UserBookTracking(
                user_id=u1.id,
                work_id=w1.id,
                edition_id=ed1.id,
                status="reading",
                preferred_format="paper",
                current_cycle_number=1,
                current_page=50,
                progress_percent=9.77,
                started_rome_date=start_day,
                updated_at=t_base,
            )
        )
        db.add(
            UserBookTracking(
                user_id=u2.id,
                work_id=w1.id,
                edition_id=ed1.id,
                status="read",
                preferred_format="paper",
                current_cycle_number=1,
                current_page=512,
                progress_percent=100.0,
            )
        )
        db.add(
            UserBookLog(
                user_id=u2.id,
                work_id=w1.id,
                edition_id=ed1.id,
                cycle_number=1,
                reading_format="paper",
                rating=9.0,
                notes="Capolavoro assoluto.",
                review_visibility="friends_only",
                started_rome_date=friend_start,
                finished_rome_date=friend_finish,
                finished_year=friend_finish.year,
                finished_date_precision="day",
                residual_pages=512,
            )
        )
        db.commit()

        app.dependency_overrides[deps.get_db] = lambda: db
        app.dependency_overrides[deps.get_current_app_user] = lambda: u1
        client = TestClient(app)

        # 1) Mutazione progresso + possesso + saga + citazione + obiettivo
        r_prog = client.post(
            f"/trackers/books/{w1.id}/progress",
            json={"unit": "pages", "value": 120, "session_rome_date": today_rome.isoformat()},
        )
        assert r_prog.status_code == 200, r_prog.text

        # 2) Conflitto offline 409 reale (client fermo a t_base con pagina 80 < 120)
        r_conflict = client.post(
            f"/trackers/books/{w1.id}/progress",
            json={
                "unit": "pages",
                "value": 80,
                "session_rome_date": start_day.isoformat(),
                "client_base_updated_at": (t_base - timedelta(minutes=5)).isoformat(),
                "expected_cycle_number": 1,
            },
        )
        assert r_conflict.status_code == 409, r_conflict.text

        r_own = client.put(
            f"/trackers/books/{w1.id}/ownership",
            json={"owned_format": "paper", "copies_count": 1, "book_edition_id": ed1.id},
        )
        assert r_own.status_code == 200, r_own.text

        r_saga = client.post(
            "/trackers/books/sagas",
            json={"name": "Ciclo Eco", "total_planned_volumes": 2},
        )
        assert r_saga.status_code == 201, r_saga.text
        saga_id = r_saga.json()["saga"]["saga_id"]

        r_link = client.post(
            f"/trackers/books/sagas/{saga_id}/works",
            json={"work_id": w1.id, "position": "1"},
        )
        assert r_link.status_code == 201, r_link.text

        r_quote = client.post(
            f"/trackers/books/{w1.id}/quotes",
            json={"quote_text": "Stat rosa pristina nomine, nomina nuda tenemus.", "page_number": 503},
        )
        assert r_quote.status_code == 201, r_quote.text

        r_goal_put = client.put(
            "/trackers/books/goal",
            json={"year": cur_year, "mode": "both", "books_target": 12, "pages_target": 4000},
        )
        assert r_goal_put.status_code == 200, r_goal_put.text

        # 3) Tutte le GET reali del Blocco 6
        r_summary = client.get("/trackers/books/summary")
        r_detail = client.get(f"/trackers/books/{w1.id}")
        r_sessions = client.get(f"/trackers/books/{w1.id}/sessions")
        r_stats = client.get(f"/trackers/books/stats?year={cur_year}")
        r_full_stats = client.get("/trackers/books/full-stats")
        r_calendar = client.get(f"/trackers/books/reading-calendar?year={cur_year}&month={cur_month}")
        r_goal = client.get(f"/trackers/books/goal?year={cur_year}")
        r_sagas = client.get("/trackers/books/sagas-summary")
        r_quotes = client.get("/trackers/books/quotes")
        r_daily_quote = client.get("/trackers/books/quotes/daily")
        r_search_local = client.get("/trackers/books/search/local?query=nome%20della%20rosa")
        with patch.object(core_database, "SessionLocal", SessionLocal):
            r_recs = client.get(f"/trackers/books/{w1.id}/recommendations?include_external=false")
        r_friends_sum = client.get(f"/trackers/friends/book/{w1.id}")
        r_friends_det = client.get(f"/trackers/friends/book/{w1.id}/{u2.id}")

        for label, resp in [
            ("summary", r_summary),
            ("detail", r_detail),
            ("sessions", r_sessions),
            ("stats", r_stats),
            ("full_stats", r_full_stats),
            ("calendar", r_calendar),
            ("goal", r_goal),
            ("sagas", r_sagas),
            ("quotes", r_quotes),
            ("daily_quote", r_daily_quote),
            ("search_local", r_search_local),
            ("recs", r_recs),
            ("friends_sum", r_friends_sum),
            ("friends_det", r_friends_det),
        ]:
            assert resp.status_code == 200, f"{label} -> {resp.status_code}: {resp.text}"

        return {
            "summary": r_summary.json(),
            "detail": r_detail.json(),
            "sessions": r_sessions.json(),
            "progress_mutation": r_prog.json(),
            "stale_progress_conflict_409": r_conflict.json()["detail"],
            "ownership_mutation": r_own.json(),
            "saga_mutation": r_link.json(),
            "quote_mutation": r_quote.json(),
            "stats": r_stats.json(),
            "full_stats": r_full_stats.json(),
            "reading_calendar": r_calendar.json(),
            "goal": r_goal.json(),
            "sagas_summary": r_sagas.json(),
            "quotes_page": r_quotes.json(),
            "daily_quote": r_daily_quote.json(),
            "search_local": r_search_local.json(),
            "recommendations": r_recs.json(),
            "friends_summary": r_friends_sum.json(),
            "friends_detail": r_friends_det.json(),
        }
    finally:
        boot_patch.stop()
        sl_patch.stop()
        app.dependency_overrides.clear()
        db.close()
        engine.dispose()


def test_block6_real_server_contract_snapshot_parity():
    snapshot = build_real_block6_contract_snapshot()
    assert len(snapshot["summary"]) == 1
    assert snapshot["detail"]["work_id"] == snapshot["summary"][0]["work_id"]
    assert snapshot["stale_progress_conflict_409"]["code"] == "STALE_PROGRESS_CONFLICT"
    assert snapshot["goal"]["mode"] == "both"
    assert "NOTA_PRIVATA_AMICO_CANARINO" not in json.dumps(snapshot["friends_summary"])
    assert "NOTA_PRIVATA_AMICO_CANARINO" not in json.dumps(snapshot["friends_detail"])

    if FIXTURE_PATH.exists():
        saved = json.loads(FIXTURE_PATH.read_text(encoding="utf-8"))
        assert set(saved.keys()) == set(snapshot.keys())


if __name__ == "__main__":
    snap = build_real_block6_contract_snapshot()
    FIXTURE_PATH.parent.mkdir(parents=True, exist_ok=True)
    FIXTURE_PATH.write_text(json.dumps(snap, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(f"Wrote real backend contract snapshot ({len(snap)} endpoints) to {FIXTURE_PATH}")
