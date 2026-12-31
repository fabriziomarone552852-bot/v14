"""
Test Blocco 2A v15.10.0 — Ricerca 3 fonti (Apple Books IT, Google Books, Open Library),
ISBN-10/13 con cifra di controllo, sicurezza chiave Google (`X-Goog-Api-Key`),
cache Google solo da header HTTP, anti-doppioni, conflitto ISBN vs ID fonte,
`SQL_ASCII` (accenti/apostrofi/non latini), sola lettura ricerca/anteprima e
aggiunta concorrente di 2 utenti su PostgreSQL 17 (`test-smart`).
"""
from __future__ import annotations

import asyncio
import logging
from pathlib import Path
from typing import Any, Dict, List
from unittest.mock import patch

from fastapi import FastAPI, HTTPException
from fastapi.routing import APIRoute
from fastapi.testclient import TestClient
import httpx
import pytest
from pydantic import SecretStr
from sqlalchemy import create_engine, func, select, text
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from backend.core import deps
from backend.core.database import Base
from backend.core.external_cache_models import ExternalServiceCache
from backend.core.models import import_all_models
from backend.domains.trackers import book_ingest_service, book_providers, book_search_service
from backend.domains.trackers.book_models import BookCatalog, UserBookTracking
from backend.domains.trackers.book_router import router as book_router
from backend.domains.trackers.book_saga_models import BookWorkMergeProposal
from backend.domains.trackers.book_text_utils import (
    normalize_book_text,
    parse_isbn_query,
    utf8_safe_truncate,
)
from backend.domains.trackers.book_work_models import BookEdition, BookWork
from backend.domains.trackers.book_work_schemas import BookWorkAddRequest, BookWorkExternalInput
from backend.domains.users.models import User

import_all_models()


def _make_sqlite_session():
    engine = create_engine("sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool)
    Base.metadata.create_all(bind=engine)
    SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)
    return engine, SessionLocal


class _FakeHttpResponse:
    def __init__(
        self,
        status_code: int = 200,
        json_data: Any = None,
        text_body: str = "",
        headers: Dict[str, str] | None = None,
    ) -> None:
        self.status_code = status_code
        self._json_data = json_data
        self.text = text_body
        self.headers = httpx.Headers(headers or {})

    def json(self) -> Any:
        if isinstance(self._json_data, Exception):
            raise self._json_data
        return self._json_data

    def raise_for_status(self) -> None:
        if self.status_code >= 400:
            req = httpx.Request("GET", "https://example.invalid/test")
            resp = httpx.Response(self.status_code, request=req)
            raise httpx.HTTPStatusError(f"HTTP {self.status_code}", request=req, response=resp)


def test_route_order_auth_and_zero_openlibrary_isbn_covers():
    """Rotte fisse prima di `/{work_id}`, tutte autenticate, zero URL `/b/isbn/` nei file Libri."""
    paths = [r.path for r in book_router.routes if isinstance(r, APIRoute)]
    first_param_idx = next(i for i, p in enumerate(paths) if "/{work_id}" in p)
    for static_path in (
        "/trackers/books/summary",
        "/trackers/books/manual",
        "/trackers/books/search/local",
        "/trackers/books/search",
        "/trackers/books/search/complete",
        "/trackers/books/preview",
        "/trackers/books/stats",
        "/trackers/books/full-stats",
        "/trackers/books/quotes",
    ):
        assert static_path in paths
        assert paths.index(static_path) < first_param_idx, f"{static_path} deve stare prima di /{{work_id}}"

    # Accesso senza login rifiutato (401)
    test_app = FastAPI()
    test_app.include_router(book_router)
    client = TestClient(test_app)
    assert client.get("/trackers/books/search?query=eco").status_code == 401
    assert client.get("/trackers/books/preview?title=Dune").status_code == 401
    assert client.post("/trackers/books", json={}).status_code == 401

    # Nessun URL attivo verso covers.openlibrary.org/b/isbn/ nei file del dominio Libri
    trackers_dir = Path(__file__).resolve().parents[1] / "domains" / "trackers"
    for py_file in trackers_dir.glob("book_*.py"):
        if py_file.name == "book_cover_utils.py":
            continue  # contiene solo la guardia is_forbidden_openlibrary_isbn_cover
        src = py_file.read_text(encoding="utf-8")
        assert "covers.openlibrary.org/b/isbn/" not in src, f"URL vietata trovata in {py_file.name}"


def test_isbn_validation_check_digit_hyphens_spaces_and_zero_external_calls_on_invalid():
    """ISBN-10/13 con trattini/spazi validati; ISBN errato -> 422 chiaro con 0 chiamate esterne."""
    book_providers.reset_provider_state_for_tests()

    ok13 = parse_isbn_query("ISBN 978-88-452-9261-3")
    assert ok13.is_isbn_candidate and ok13.valid and ok13.isbn_13 == "9788845292613"

    ok10 = parse_isbn_query("0-306-40615-2")
    assert ok10.is_isbn_candidate and ok10.valid
    assert ok10.isbn_10 == "0306406152"
    assert ok10.isbn_13 == "9780306406157"

    ok10_x = parse_isbn_query("0-8044-2957-X")
    assert ok10_x.valid and ok10_x.isbn_10 == "080442957X" and ok10_x.isbn_13 == "9780804429573"

    # Titolo numerico breve ("1984") NON è scambiato per ISBN
    title_1984 = parse_isbn_query("1984")
    assert not title_1984.is_isbn_candidate

    # Cifra finale errata -> 422 e ZERO chiamate esterne
    called = False

    async def _fail_if_called(*args: Any, **kwargs: Any):
        nonlocal called
        called = True
        return _FakeHttpResponse(200, {})

    engine, SessionLocal = _make_sqlite_session()
    with SessionLocal() as db:
        with patch.object(httpx.AsyncClient, "get", side_effect=_fail_if_called):
            with pytest.raises(HTTPException) as exc_info:
                asyncio.run(book_search_service.search_books_unified(db, query="978-88-452-9261-0"))
            assert exc_info.value.status_code == 422
            assert "ISBN" in str(exc_info.value.detail)
            assert called is False
    engine.dispose()


def test_google_key_header_only_zero_leaks_and_strict_http_cache_headers(caplog):
    """
    Chiave Google finta:
    - inviata SOLO in header `X-Goog-Api-Key` (MAI nell'URL)
    - MAI presente in log, errori, cache DB o risposte
    - Cache Google rispetta strettamente `Cache-Control` / `Expires` (0 cache con no-store, 0 stale).
    """
    book_providers.reset_provider_state_for_tests()
    fake_key = "FAKE_GOOGLE_KEY_987654321_SECRET"
    engine, SessionLocal = _make_sqlite_session()

    captured_calls: List[Dict[str, Any]] = []
    google_headers_to_return: Dict[str, str] = {"Cache-Control": "no-store"}
    google_should_fail = False

    async def _mock_get(self: httpx.AsyncClient, url: str, params: Dict[str, Any] | None = None, **kwargs: Any):
        req_headers = {k.lower(): v for k, v in self.headers.items()}
        for k, v in (kwargs.get("headers") or {}).items():
            req_headers[k.lower()] = v
        captured_calls.append({"url": url, "params": dict(params or {}), "headers": req_headers})
        if "googleapis.com/books" in url:
            if google_should_fail:
                raise RuntimeError(f"Simulated error mentioning {fake_key}")
            return _FakeHttpResponse(
                200,
                {
                    "items": [
                        {
                            "id": "gb_rosa_1",
                            "volumeInfo": {
                                "title": "Il nome della rosa",
                                "authors": ["Umberto Eco"],
                                "description": "Trama Google che NON deve mai essere salvata",
                                "averageRating": 4.7,
                                "pageCount": 503,
                                "publisher": "Bompiani",
                                "industryIdentifiers": [{"type": "ISBN_13", "identifier": "9788845292613"}],
                                "imageLinks": {
                                    "thumbnail": "https://books.google.com/books/content?id=gb_rosa_1&printsec=frontcover&img=1&zoom=1"
                                },
                                "infoLink": "https://books.google.com/books?id=gb_rosa_1",
                            },
                        }
                    ]
                },
                headers=google_headers_to_return,
            )
        if "itunes.apple.com" in url:
            return _FakeHttpResponse(200, {"results": []})
        return _FakeHttpResponse(200, {"docs": []})

    class _FakeSettings:
        google_books_api_key = SecretStr(fake_key)

    caplog.set_level(logging.DEBUG)
    with SessionLocal() as db:
        with patch("backend.domains.trackers.book_providers.get_settings", return_value=_FakeSettings()), patch.object(
            httpx.AsyncClient, "get", new=_mock_get
        ):
            # 1) Cache-Control: no-store -> 0 righe in external_service_cache
            res1 = asyncio.run(book_search_service.search_books_unified(db, query="Il nome della rosa"))
            assert len(res1.results) == 1
            assert res1.results[0].overview is None
            assert res1.results[0].cover_url is None
            assert res1.results[0].average_rating is None
            assert res1.results[0].runtime_cover_url and "gb_rosa_1" in res1.results[0].runtime_cover_url

            gb_calls = [c for c in captured_calls if "googleapis.com/books" in c["url"]]
            assert len(gb_calls) == 1
            assert "key" not in gb_calls[0]["params"]
            assert gb_calls[0]["headers"].get("x-goog-api-key") == fake_key
            assert db.scalar(
                select(func.count()).select_from(ExternalServiceCache).where(
                    ExternalServiceCache.namespace == book_providers.GOOGLE_CACHE_NAMESPACE
                )
            ) == 0

            # 2) Cache-Control: max-age=120 -> salva 1 riga cache senza chiave, riutilizzata alla 2a chiamata
            google_headers_to_return = {"Cache-Control": "public, max-age=120"}
            res2 = asyncio.run(book_search_service.search_books_unified(db, query="Il nome della rosa"))
            assert len(res2.results) == 1
            cache_rows = list(
                db.execute(
                    select(ExternalServiceCache).where(
                        ExternalServiceCache.namespace == book_providers.GOOGLE_CACHE_NAMESPACE
                    )
                ).scalars().all()
            )
            assert len(cache_rows) == 1
            assert fake_key not in cache_rows[0].payload_json
            assert fake_key not in cache_rows[0].cache_key

            gb_calls_before = len([c for c in captured_calls if "googleapis.com/books" in c["url"]])
            asyncio.run(book_search_service.search_books_unified(db, query="Il nome della rosa"))
            gb_calls_after = len([c for c in captured_calls if "googleapis.com/books" in c["url"]])
            assert gb_calls_after == gb_calls_before  # servita da cache entro 120s

            # 3) Errore simulato con chiave dentro l'eccezione -> scrubbata nei log e nella risposta
            book_providers.reset_provider_state_for_tests()
            google_should_fail = True
            res3 = asyncio.run(book_search_service.search_books_unified(db, query="Altro titolo"))
            assert "google_books" in res3.unavailable_sources
            assert fake_key not in res3.model_dump_json()

    for rec in caplog.records:
        assert fake_key not in rec.getMessage()

    # 4) Funziona anche SENZA GOOGLE_BOOKS_API_KEY
    book_providers.reset_provider_state_for_tests()
    google_should_fail = False
    captured_calls.clear()

    class _NoKeySettings:
        google_books_api_key = None

    with SessionLocal() as db:
        with patch("backend.domains.trackers.book_providers.get_settings", return_value=_NoKeySettings()), patch.object(
            httpx.AsyncClient, "get", new=_mock_get
        ):
            res_nokey = asyncio.run(book_search_service.search_books_unified(db, query="Senza chiave"))
            assert len(res_nokey.results) == 1
            gb_calls = [c for c in captured_calls if "googleapis.com/books" in c["url"]]
            assert "x-goog-api-key" not in gb_calls[0]["headers"]
            assert "key" not in gb_calls[0]["params"]

    book_providers.reset_provider_state_for_tests()
    engine.dispose()


def test_resilience_partial_and_total_outages_slow_malformed_403_429_and_apple_rate_limit():
    """
    Copre: 1/2/3 fonti spente (fallback catalogo locale Vita + manuale), fonte lenta,
    risposta malformata, 403/429 con cooldown, limite 20 req/min Apple e OL User-Agent/Cover ID.
    """
    book_providers.reset_provider_state_for_tests()
    engine, SessionLocal = _make_sqlite_session()

    with SessionLocal() as db:
        u = User(id=1, username="reader", email="r@ex.it", password_hash="h")
        db.add(u)
        db.flush()
        w = BookWork(
            canonical_title="Il nome della rosa",
            normalized_title="il nome della rosa",
            authors=["Umberto Eco"],
            authors_text="Umberto Eco",
            primary_author_norm="umberto eco",
        )
        db.add(w)
        db.commit()

        # Caso A: Apple 429, Google lenta (timeout), Open Library OK (con Cover ID ?default=false e User-Agent)
        ol_ua_seen: List[str] = []

        async def _mock_case_a(self: httpx.AsyncClient, url: str, params: Dict[str, Any] | None = None, **kwargs: Any):
            if "itunes.apple.com" in url:
                return _FakeHttpResponse(429, {})
            if "googleapis.com/books" in url:
                await asyncio.sleep(0.5)
                return _FakeHttpResponse(200, {"items": []})
            ol_ua_seen.append(str(self.headers.get("user-agent") or ""))
            return _FakeHttpResponse(
                200,
                {
                    "docs": [
                        {
                            "key": "/works/OL45883W",
                            "title": "Dune",
                            "author_name": ["Frank Herbert"],
                            "cover_i": 8231990,
                            "cover_edition_key": "OL12345M",
                            "isbn": ["9780441172719"],
                        }
                    ]
                },
            )

        with patch.object(httpx.AsyncClient, "get", new=_mock_case_a):
            res_a = asyncio.run(
                book_search_service.search_books_unified(
                    db, query="Dune", provider_timeout_seconds=0.12
                )
            )
        assert res_a.sources_status["apple_books"] == "rate_limited"
        assert res_a.sources_status["google_books"] == "timeout"
        assert res_a.sources_status["open_library"] == "ok"
        assert set(res_a.unavailable_sources) == {"apple_books", "google_books"}
        assert len(res_a.results) == 1
        assert res_a.results[0].cover_url == "https://covers.openlibrary.org/b/id/8231990-L.jpg?default=false"
        assert "/b/isbn/" not in (res_a.results[0].cover_url or "")
        assert any("VitaApp/" in ua for ua in ol_ua_seen)

        # Caso B: 1 fonte malformata (OL), 1 fonte 403 (Google), Apple OK
        book_providers.reset_provider_state_for_tests()

        async def _mock_case_b(self: httpx.AsyncClient, url: str, params: Dict[str, Any] | None = None, **kwargs: Any):
            if "itunes.apple.com" in url:
                return _FakeHttpResponse(
                    200,
                    {
                        "results": [
                            {
                                "trackId": 555001,
                                "trackName": "Project Hail Mary",
                                "artistName": "Andy Weir",
                                "artworkUrl100": "https://is1-ssl.mzstatic.com/image/100x100bb.jpg",
                                "trackViewUrl": "https://books.apple.com/it/book/id555001",
                            }
                        ]
                    },
                )
            if "googleapis.com/books" in url:
                return _FakeHttpResponse(403, {})
            return _FakeHttpResponse(200, ValueError("invalid json"))

        with patch.object(httpx.AsyncClient, "get", new=_mock_case_b):
            res_b = asyncio.run(book_search_service.search_books_unified(db, query="Project Hail Mary"))
        assert res_b.sources_status == {
            "apple_books": "ok",
            "google_books": "rate_limited",
            "open_library": "unavailable",
        }
        assert len(res_b.results) == 1
        assert res_b.results[0].apple_track_id == "555001"
        assert res_b.results[0].source_url == "https://books.apple.com/it/book/id555001"

        # Caso C: Tutte e 3 le fonti spente -> catalogo locale Vita + can_create_manual=True, mai 500
        book_providers.reset_provider_state_for_tests()

        async def _mock_all_down(self: httpx.AsyncClient, url: str, params: Dict[str, Any] | None = None, **kwargs: Any):
            raise httpx.ConnectError("offline")

        with patch.object(httpx.AsyncClient, "get", new=_mock_all_down):
            res_c = asyncio.run(book_search_service.search_books_unified(db, query="Il nome della rosa"))
        assert res_c.provider == "vita_local_only"
        assert len(res_c.unavailable_sources) == 3
        assert res_c.can_create_manual is True
        assert res_c.local_matches_count == 1
        assert res_c.results[0].already_in_vita is True
        assert res_c.results[0].in_vita_badge == "Già presente in Vita"

        # Caso D: Apple rate limit 20 req/min globale -> 21a richiesta fermata senza chiamare HTTP
        book_providers.reset_provider_state_for_tests()
        for _ in range(20):
            assert book_providers._apple_rate_limiter.try_acquire() is True
        assert book_providers._apple_rate_limiter.try_acquire() is False
        book_providers.reset_provider_state_for_tests()

    engine.dispose()


def test_anti_duplicates_visual_grouping_homonyms_conflict_sql_ascii_and_readonly_search():
    """
    Verifica:
    - ricerca e anteprima NON scrivono righe nelle tabelle Libri
    - ISBN uguale -> riusa edizione senza 500 (anche Google senza salvare trama/cover/voto)
    - conflitto ISBN -> Opera A vs ID fonte -> Opera B: usa A e crea proposta Admin
    - stesso titolo+autore -> nessuna unione automatica (409), scelta existing_work_id vs force_new_work (+ proposta)
    - omonimi con autore diverso -> completamente separati
    - accenti, apostrofi, non latini e limiti byte SQL_ASCII.
    """
    book_providers.reset_provider_state_for_tests()
    engine, SessionLocal = _make_sqlite_session()

    with SessionLocal() as db:
        u1 = User(id=1, username="u1", email="u1@ex.it", password_hash="h")
        u2 = User(id=2, username="u2", email="u2@ex.it", password_hash="h")
        db.add_all([u1, u2])
        db.commit()

        # 1) Ricerca e anteprima: ZERO righe scritte nelle tabelle Libri
        async def _mock_ext(self: httpx.AsyncClient, url: str, params: Dict[str, Any] | None = None, **kwargs: Any):
            if "itunes.apple.com" in url:
                return _FakeHttpResponse(
                    200,
                    {
                        "results": [
                            {
                                "trackId": 777111,
                                "trackName": "L'amica geniale",
                                "artistName": "Elena Ferrante",
                                "description": "Storia di amicizia",
                            }
                        ]
                    },
                )
            return _FakeHttpResponse(200, {"items": [], "docs": []})

        with patch.object(httpx.AsyncClient, "get", new=_mock_ext):
            s_res = asyncio.run(book_search_service.search_books_unified(db, query="L'amica geniale"))
            p_res = asyncio.run(
                book_search_service.preview_book_unified(
                    db,
                    title="L'amica geniale",
                    source="apple_books",
                    authors=["Elena Ferrante"],
                    apple_track_id="777111",
                )
            )
        assert len(s_res.results) == 1 and p_res.title == "L'amica geniale"
        assert db.scalar(select(func.count()).select_from(BookWork)) == 0
        assert db.scalar(select(func.count()).select_from(BookEdition)) == 0
        assert db.scalar(select(func.count()).select_from(BookCatalog)) == 0
        assert db.scalar(select(func.count()).select_from(UserBookTracking)) == 0

        # 2) Aggiunta Google Books con ISBN-13 -> 0 trama/cover/voto salvati nel DB
        r_gb = asyncio.run(
            book_ingest_service.add_book_work(
                db,
                u1,
                BookWorkAddRequest(
                    external_data=BookWorkExternalInput(
                        source="google_books",
                        google_books_id="gb_eco_1",
                        isbn_13="978-88-452-9261-3",
                        title="Il nome della rosa",
                        authors=["Umberto Eco"],
                        overview="Trama Google vietata",
                        cover_url="https://books.google.com/books/content?id=gb_eco_1",
                        average_rating=4.9,
                        page_count=503,
                    )
                ),
            )
        )
        w_eco = db.get(BookWork, r_gb.work_id)
        ed_eco = db.get(BookEdition, r_gb.edition_id)
        assert w_eco is not None and ed_eco is not None
        assert w_eco.overview is None and w_eco.overview_source is None
        assert w_eco.default_cover_url is None and w_eco.average_rating is None
        assert ed_eco.cover_url is None and ed_eco.cover_source is None
        assert r_gb.resolved_cover_source == "google_books_runtime"

        # 3) Riuso identico su stesso ISBN-13 (da altro utente) -> stessa Opera e stessa Edizione, mai 500
        r_reuse = asyncio.run(
            book_ingest_service.add_book_work(
                db,
                u2,
                BookWorkAddRequest(
                    external_data=BookWorkExternalInput(
                        source="open_library",
                        isbn_13="9788845292613",
                        title="Il nome della rosa",
                        authors=["Umberto Eco"],
                    )
                ),
            )
        )
        assert r_reuse.work_id == r_gb.work_id
        assert r_reuse.edition_id == r_gb.edition_id
        assert r_reuse.reused_existing_edition is True

        # 4) Stesso titolo + autore SENZA ISBN/ID -> 409 candidato, mai unione automatica
        with pytest.raises(HTTPException) as exc_409:
            asyncio.run(
                book_ingest_service.add_book_work(
                    db,
                    u1,
                    BookWorkAddRequest(
                        external_data=BookWorkExternalInput(
                            source="apple_books",
                            apple_track_id="apple_eco_diff",
                            title="Il nome della rosa!",
                            authors=["Umberto Eco"],
                        )
                    ),
                )
            )
        assert exc_409.value.status_code == 409
        assert exc_409.value.detail["code"] == "CANDIDATE_WORKS_FOUND"

        # Scelta "È un libro diverso" (force_new_work=True) -> crea nuova Opera B + proposta Admin
        r_diff = asyncio.run(
            book_ingest_service.add_book_work(
                db,
                u1,
                BookWorkAddRequest(
                    force_new_work=True,
                    external_data=BookWorkExternalInput(
                        source="apple_books",
                        apple_track_id="apple_eco_diff",
                        title="Il nome della rosa",
                        authors=["Umberto Eco"],
                    ),
                ),
            )
        )
        assert r_diff.work_id != r_gb.work_id
        assert r_diff.merge_proposal_created is True
        assert r_diff.merge_proposal_reason == "same_title_author"

        # 5) Conflitto ISBN (Opera A) vs ID fonte (Opera B) -> usa Opera A (ISBN) + proposta Admin
        r_conflict = asyncio.run(
            book_ingest_service.add_book_work(
                db,
                u2,
                BookWorkAddRequest(
                    external_data=BookWorkExternalInput(
                        source="apple_books",
                        isbn_13="9788845292613",  # punta a r_gb.work_id (Opera A)
                        apple_track_id="apple_eco_diff",  # punta a r_diff.work_id (Opera B)
                        title="Il nome della rosa",
                        authors=["Umberto Eco"],
                    )
                ),
            )
        )
        assert r_conflict.work_id == r_gb.work_id
        assert r_conflict.merge_proposal_reason == "isbn_source_id_conflict"
        # Nessuna unione automatica effettuata
        assert db.get(BookWork, r_gb.work_id).merged_into_work_id is None
        assert db.get(BookWork, r_diff.work_id).merged_into_work_id is None

        # 6) Omonimi con autore diverso -> completamente separati, nessun 409 né proposta
        r_hom1 = asyncio.run(
            book_ingest_service.add_book_work(
                db,
                u1,
                BookWorkAddRequest(
                    external_data=BookWorkExternalInput(
                        source="manual",
                        title="Il processo",
                        authors=["Franz Kafka"],
                    )
                ),
            )
        )
        r_hom2 = asyncio.run(
            book_ingest_service.add_book_work(
                db,
                u1,
                BookWorkAddRequest(
                    external_data=BookWorkExternalInput(
                        source="manual",
                        title="Il processo",
                        authors=["Mario Rossi"],
                    )
                ),
            )
        )
        assert r_hom1.work_id != r_hom2.work_id
        assert r_hom2.merge_proposal_created is False

        # 7) Accenti, apostrofi e caratteri non latini (SQL_ASCII byte-safe)
        long_accented = "L'età dell'innocenza — Perché sì! " + ("àèìòù" * 40)
        truncated = utf8_safe_truncate(long_accented, 300)
        assert truncated is not None and len(truncated.encode("utf-8")) <= 300
        assert normalize_book_text("L'Amica Geniale: Perché Sì!") == "l amica geniale perche si"
        assert normalize_book_text("海辺のカフカ") == "海辺のカフカ"
        assert normalize_book_text("Преступление и наказание") == "преступление и наказание"

        r_nonlatin = asyncio.run(
            book_ingest_service.add_book_work(
                db,
                u1,
                BookWorkAddRequest(
                    external_data=BookWorkExternalInput(
                        source="manual",
                        title="海辺のカフカ",
                        authors=["村上春樹"],
                    )
                ),
            )
        )
        assert db.get(BookWork, r_nonlatin.work_id).normalized_title == "海辺のカフカ"

    engine.dispose()


def test_pg17_concurrent_two_users_add_same_book_single_work_zero_errors():
    """
    Su PostgreSQL 17 (`test-smart`, `vita_test`): due utenti aggiungono lo STESSO libro
    contemporaneamente (uno con ISBN-13 e uno con ISBN-10 equivalente) ->
    1 sola Opera, 1 sola Edizione, 2 tracking, 0 errori, pulizia completa finale.
    """
    import backend.core.database as core_db

    with core_db.engine.connect() as conn:
        db_name, db_user = conn.execute(text("SELECT current_database(), current_user")).one()
        if db_name != "test-smart" or db_user != "vita_test":
            pytest.skip(f"Target non è test-smart/vita_test ({db_name}/{db_user})")
        users = list(conn.execute(text("SELECT id, username FROM users WHERE deleted_at IS NULL ORDER BY id LIMIT 2")).all())
        if len(users) < 2:
            pytest.skip("Servono almeno 2 utenti attivi su test-smart")
        baseline_works = int(conn.execute(text("SELECT COUNT(*) FROM book_works")).scalar() or 0)
        baseline_tracking = int(conn.execute(text("SELECT COUNT(*) FROM user_book_tracking")).scalar() or 0)

    u1 = User(id=users[0][0], username=users[0][1], email="u1@tmp", password_hash="h")
    u2 = User(id=users[1][0], username=users[1][1], email="u2@tmp", password_hash="h")
    test_isbn13 = "9780306406157"
    test_isbn10 = "0-306-40615-2"  # stesso ISBN convertito in 9780306406157

    created_work_ids: set[int] = set()
    try:
        async def _run_concurrent():
            req1 = BookWorkAddRequest(
                status="to_read",
                external_data=BookWorkExternalInput(
                    source="apple_books",
                    apple_track_id="__TMP_CONC_2A_APPLE__",
                    isbn_13=test_isbn13,
                    title="Test Concorrenza PG17 Blocco 2A",
                    authors=["Autore Concorrente"],
                ),
            )
            req2 = BookWorkAddRequest(
                status="reading",
                external_data=BookWorkExternalInput(
                    source="open_library",
                    openlibrary_edition_key="OL9999999M",
                    isbn_10=test_isbn10,
                    title="Test Concorrenza PG17 Blocco 2A",
                    authors=["Autore Concorrente"],
                ),
            )
            return await asyncio.gather(
                book_ingest_service.add_book_work(None, u1, req1),
                book_ingest_service.add_book_work(None, u2, req2),
            )

        res1, res2 = asyncio.run(_run_concurrent())
        created_work_ids.add(res1.work_id)
        created_work_ids.add(res2.work_id)

        assert res1.work_id == res2.work_id
        assert res1.edition_id == res2.edition_id
        assert res1.tracking_id != res2.tracking_id
        assert res1.isbn_13 == test_isbn13 and res2.isbn_13 == test_isbn13

        with core_db.SessionLocal() as db:
            w_cnt = db.scalar(
                select(func.count()).select_from(BookWork).where(BookWork.id.in_(created_work_ids))
            )
            ed_cnt = db.scalar(
                select(func.count()).select_from(BookEdition).where(BookEdition.isbn_13 == test_isbn13)
            )
            tr_cnt = db.scalar(
                select(func.count()).select_from(UserBookTracking).where(UserBookTracking.work_id == res1.work_id)
            )
            assert w_cnt == 1
            assert ed_cnt == 1
            assert tr_cnt == 2
    finally:
        with core_db.engine.begin() as conn:
            conn.execute(
                text("DELETE FROM user_book_tracking WHERE work_id IN (SELECT id FROM book_works WHERE canonical_title = 'Test Concorrenza PG17 Blocco 2A')")
            )
            conn.execute(
                text("DELETE FROM book_editions WHERE isbn_13 = :i13 AND work_id IN (SELECT id FROM book_works WHERE canonical_title = 'Test Concorrenza PG17 Blocco 2A')"),
                {"i13": test_isbn13},
            )
            conn.execute(
                text("DELETE FROM book_works WHERE canonical_title = 'Test Concorrenza PG17 Blocco 2A'")
            )
            post_works = int(conn.execute(text("SELECT COUNT(*) FROM book_works")).scalar() or 0)
            post_tracking = int(conn.execute(text("SELECT COUNT(*) FROM user_book_tracking")).scalar() or 0)
            assert post_works == baseline_works
            assert post_tracking == baseline_tracking
