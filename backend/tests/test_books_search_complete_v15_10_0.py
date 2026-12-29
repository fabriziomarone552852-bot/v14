"""
Test Parte 1 Punto 1: completamento ricerca progressiva (`GET /trackers/books/search/complete`).
Verifica:
- `/search` espone `pending_sources` quando una fonte è ancora lenta allo scadere del soft budget;
- `/search/complete` chiama SOLO le fonti indicate in `sources` (mai fonti già arrivate);
- per Apple/Open Library sfrutta il completamento/cache senza duplicare chiamate HTTP;
- per Google non cacheabile (`Cache-Control: no-store`) richiama SOLO Google;
- la cancellazione (`CancelledError`) annulla pulitamente le richieste pendenti;
- `sources` non valido -> `422` chiaro senza chiamate esterne;
- `/search/complete` è dichiarata prima di `/{book_id}` (nessun `422` da path param).
"""
from __future__ import annotations

import asyncio
from typing import Any, Dict, List
from unittest.mock import patch

from fastapi import FastAPI
from fastapi.testclient import TestClient
import httpx
import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from backend.core import deps
from backend.core.database import Base
from backend.core.models import import_all_models
from backend.domains.trackers import book_providers, book_search_service
from backend.domains.trackers.book_router import router as book_router
from backend.domains.trackers.book_work_models import BookWork
from backend.domains.users.models import User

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
            raise httpx.HTTPStatusError(
                "err", request=httpx.Request("GET", "https://ex"), response=httpx.Response(self.status_code)
            )


def test_search_complete_calls_only_pending_sources_and_reuses_background_cache():
    book_providers.reset_provider_state_for_tests()
    calls: Dict[str, int] = {"apple": 0, "google": 0, "ol": 0}

    async def _mock_get(self: httpx.AsyncClient, url: str, params: Dict[str, Any] | None = None, **kwargs: Any):
        if "itunes.apple.com" in url:
            calls["apple"] += 1
            await asyncio.sleep(0.01)
            return _FakeResp(
                200,
                {"results": [{"trackId": 101, "trackName": "Il nome della rosa", "artistName": "Umberto Eco"}]},
            )
        if "googleapis.com/books" in url:
            calls["google"] += 1
            await asyncio.sleep(0.02)
            return _FakeResp(
                200,
                {
                    "items": [
                        {
                            "id": "gb_eco_1",
                            "volumeInfo": {"title": "Il nome della rosa", "authors": ["Umberto Eco"]},
                        }
                    ]
                },
                headers={"Cache-Control": "no-store"},
            )
        if "openlibrary.org" in url:
            calls["ol"] += 1
            await asyncio.sleep(0.25)
            return _FakeResp(
                200,
                {
                    "docs": [
                        {
                            "key": "/works/OL99W",
                            "title": "Il nome della rosa",
                            "author_name": ["Umberto Eco"],
                            "isbn": ["9788845214219"],
                        }
                    ]
                },
            )
        return _FakeResp(200, {})

    engine, SessionLocal = _make_sqlite_session()

    async def _run():
        _ = book_providers._get_shared_http_client()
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

        with patch.object(httpx.AsyncClient, "get", new=_mock_get):
            with patch("backend.domains.trackers.book_search_service.run_with_db_in_thread") as mock_db_run:
                async def _exec_local(fn, *args, **kwargs):
                    kwargs.pop("db", None)
                    with SessionLocal() as s:
                        return fn(s, *args, **kwargs)

                mock_db_run.side_effect = _exec_local

                first = await book_search_service.search_books_unified(
                    None,
                    query="Il nome della rosa",
                    use_persistent_db=False,
                    soft_budget_seconds=0.10,
                    provider_timeout_seconds=2.5,
                )
                assert first.sources_status["apple_books"] == "ok"
                assert first.sources_status["google_books"] == "ok"
                assert first.sources_status["open_library"] == "pending"
                assert first.pending_sources == ["open_library"]
                assert calls == {"apple": 1, "google": 1, "ol": 1}

                # Completamento in UNA sola richiesta: NON richiama Apple né Google,
                # e sfrutta il single-flight / cache di Open Library (ol resta 1!)
                comp = await book_search_service.complete_pending_books_search(
                    None,
                    query="Il nome della rosa",
                    sources=first.pending_sources,
                    use_persistent_db=False,
                    provider_timeout_seconds=2.5,
                )
                assert comp.sources_status == {"open_library": "ok"}
                assert comp.pending_sources == []
                assert len(comp.results) == 1
                assert comp.results[0].source == "open_library"
                assert calls == {"apple": 1, "google": 1, "ol": 1}

        await book_providers.shutdown_book_providers()

    asyncio.run(_run())
    engine.dispose()


def test_search_complete_google_non_cacheable_calls_only_google_and_never_repeats_others():
    book_providers.reset_provider_state_for_tests()
    calls: Dict[str, int] = {"apple": 0, "google": 0, "ol": 0}

    async def _mock_get(self: httpx.AsyncClient, url: str, params: Dict[str, Any] | None = None, **kwargs: Any):
        if "itunes.apple.com" in url:
            calls["apple"] += 1
            return _FakeResp(200, {"results": [{"trackId": 55, "trackName": "Dune", "artistName": "Frank Herbert"}]})
        if "openlibrary.org" in url:
            calls["ol"] += 1
            return _FakeResp(200, {"docs": [{"key": "/works/OL1W", "title": "Dune", "author_name": ["Frank Herbert"]}]})
        if "googleapis.com/books" in url:
            calls["google"] += 1
            if calls["google"] == 1:
                await asyncio.sleep(0.30)  # troppo lenta per soft budget
            return _FakeResp(
                200,
                {"items": [{"id": "gb_dune_1", "volumeInfo": {"title": "Dune", "authors": ["Frank Herbert"]}}]},
                headers={"Cache-Control": "no-store"},
            )
        return _FakeResp(200, {})

    engine, SessionLocal = _make_sqlite_session()

    async def _run():
        _ = book_providers._get_shared_http_client()
        with SessionLocal() as db, patch.object(httpx.AsyncClient, "get", new=_mock_get):
            first = await book_search_service.search_books_unified(
                db,
                query="Dune",
                use_persistent_db=False,
                soft_budget_seconds=0.10,
                provider_timeout_seconds=2.5,
            )
            assert first.pending_sources == ["google_books"]
            assert calls["apple"] == 1 and calls["ol"] == 1

            # Attendi eventuale chiusura della prima chiamata Google no-store
            await asyncio.sleep(0.35)
            # Ora il completamento richiede SOLO Google (zero ripetizioni Apple/OL!)
            comp = await book_search_service.complete_pending_books_search(
                db,
                query="Dune",
                sources=["google_books"],
                use_persistent_db=False,
                provider_timeout_seconds=2.5,
            )
            assert comp.sources_status == {"google_books": "ok"}
            assert len(comp.results) == 1
            assert comp.results[0].google_books_id == "gb_dune_1"
            assert calls["apple"] == 1
            assert calls["ol"] == 1
            assert calls["google"] == 2
        await book_providers.shutdown_book_providers()

    asyncio.run(_run())
    engine.dispose()


def test_search_complete_endpoint_route_ordering_validation_and_cancellation():
    book_providers.reset_provider_state_for_tests()
    engine, SessionLocal = _make_sqlite_session()
    with SessionLocal() as db:
        db.add(User(id=1, username="tester", email="t@ex.it", password_hash="h", is_superuser=False))
        db.commit()

    def _as_user():
        with SessionLocal() as s:
            u = s.get(User, 1)
            s.expunge(u)
            return u

    app = FastAPI()
    app.include_router(book_router)
    app.dependency_overrides[deps.get_current_app_user] = _as_user
    client = TestClient(app)

    # Fonte non valida -> 422 chiaro (dimostra anche che /search/complete non collide con /{book_id})
    r_bad = client.get("/trackers/books/search/complete?query=Dune&sources=big_book")
    assert r_bad.status_code == 422
    assert "sources" in r_bad.json()["detail"].lower()

    # Cancellazione pulita quando il client cambia testo o chiude la ricerca
    async def _slow_get(self: httpx.AsyncClient, url: str, params: Dict[str, Any] | None = None, **kwargs: Any):
        await asyncio.sleep(5.0)
        return _FakeResp(200, {"docs": []})

    async def _run_cancel():
        _ = book_providers._get_shared_http_client()
        with SessionLocal() as db, patch.object(httpx.AsyncClient, "get", new=_slow_get):
            task = asyncio.create_task(
                book_search_service.complete_pending_books_search(
                    db, query="AnnullaTest", sources=["open_library"], use_persistent_db=False
                )
            )
            await asyncio.sleep(0.05)
            task.cancel()
            with pytest.raises(asyncio.CancelledError):
                await task
        await book_providers.shutdown_book_providers()

    asyncio.run(_run_cancel())
    engine.dispose()
