"""
Test Parte 1 Punto 1: raggruppamento della ricerca e stabilità chiavi `/search` <-> `/search/complete`.

Usa dati di prova estratti dalle risposte reali delle 3 fonti per "Il nome della rosa"
(solo metadati essenziali: ID, titolo, autori, ISBN — nessuna trama né testo lungo) e verifica:
- raggruppamento delle 8 edizioni di Umberto Eco prima del completamento (1 Apple + 7 Google)
  in UN SOLO gruppo `il nome della rosa|umberto eco`;
- unione delle 4 edizioni Open Library arrivate col completamento dentro lo STESSO gruppo
  (8 -> 12 edizioni di Umberto Eco, chiave stabile, nessun gruppo spostato o perso);
- caso in cui un nuovo risultato di `/search/complete` collega DUE gruppi già mostrati a schermo:
  nessuno dei due gruppi sparisce né cambia posizione!
"""
from __future__ import annotations

import asyncio
from typing import Any, Dict
from unittest.mock import patch

import httpx
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from backend.core.database import Base
from backend.core.models import import_all_models
from backend.domains.trackers import book_providers, book_search_service
from backend.domains.trackers.book_search_grouping import merge_search_completion_groups

import_all_models()


def _make_sqlite_db():
    engine = create_engine("sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool)
    Base.metadata.create_all(bind=engine)
    return engine, sessionmaker(autocommit=False, autoflush=False, bind=engine)


class _FakeResp:
    def __init__(self, json_data: Any, headers: Dict[str, str] | None = None):
        self.status_code = 200
        self._json_data = json_data
        self.headers = httpx.Headers(headers or {})

    def json(self) -> Any:
        return self._json_data

    def raise_for_status(self) -> None:
        return None


# Dati reali snelli (senza trame/testi lunghi) estratti da Apple Books IT, Google Books e Open Library per "Il nome della rosa"
_REAL_APPLE_SLIM = {
    "results": [
        {"trackId": 1500001, "trackName": "Il nome della rosa", "artistName": "Umberto Eco", "isbn": "9788834603284"},
        {"trackId": 1500002, "trackName": "Il nome della rosa di Umberto Eco (Analisi del libro)", "artistName": "Claire Mathot", "isbn": "9782808690942"},
        {"trackId": 1500003, "trackName": "Il pendolo di Foucault", "artistName": "Umberto Eco", "isbn": "9788893446891"},
    ]
}

_REAL_GOOGLE_SLIM = {
    "items": [
        {"id": "gb_1", "volumeInfo": {"title": "Il nome della rosa", "authors": ["Umberto Eco"], "industryIdentifiers": [{"type": "ISBN_13", "identifier": "9788858706152"}]}},
        {"id": "gb_2", "volumeInfo": {"title": "Il nome della rosa", "authors": ["Umberto Eco"], "industryIdentifiers": [{"type": "ISBN_13", "identifier": "9788845214219"}]}},
        {"id": "gb_3", "volumeInfo": {"title": "Il nome della rosa", "authors": ["Umberto Eco"], "industryIdentifiers": [{"type": "ISBN_13", "identifier": "9788834603284"}]}},
        {"id": "gb_4", "volumeInfo": {"title": "Il nome della rosa", "authors": ["Umberto Eco"]}},
        {"id": "gb_5", "volumeInfo": {"title": "Il nome della rosa", "authors": ["Umberto Eco"], "industryIdentifiers": [{"type": "ISBN_13", "identifier": "9788858706480"}]}},
        {"id": "gb_6", "volumeInfo": {"title": "Il nome della rosa", "authors": ["Umberto Eco"]}},
        {"id": "gb_7", "volumeInfo": {"title": "Il nome della rosa", "authors": ["Umberto Eco"]}},
        {"id": "gb_8", "volumeInfo": {"title": "Il nome della rosa", "authors": ["Milo Manara"]}},
        {"id": "gb_9", "volumeInfo": {"title": "Il nome della rosa di Umberto Eco (Analisi del libro)", "authors": ["Claire Mathot"], "industryIdentifiers": [{"type": "ISBN_13", "identifier": "9782808690942"}]}},
    ]
}

_REAL_OL_SLIM = {
    "docs": [
        {"key": "/works/OL1W", "title": "Il nome della rosa", "author_name": ["Umberto Eco"], "isbn": ["9780446344104"]},
        {"key": "/works/OL2W", "title": "Il nome della rosa", "author_name": ["Umberto Eco"]},
        {"key": "/works/OL3W", "title": "Il nome della rosa", "author_name": ["Umberto Eco"]},
        {"key": "/works/OL4W", "title": "Il Nome DElla Rosa", "author_name": ["Umberto Eco"], "isbn": ["9788932903163"]},
        {"key": "/works/OL5W", "title": "Postille a Il nome della rosa", "author_name": ["Umberto Eco"], "isbn": ["9782253044147"]},
    ]
}


def test_real_nome_della_rosa_grouping_before_and_after_completion():
    book_providers.reset_provider_state_for_tests()
    engine, SL = _make_sqlite_db()

    async def _mock_get(self: httpx.AsyncClient, url: str, params: Dict[str, Any] | None = None, **kwargs: Any):
        if "itunes.apple.com" in url:
            return _FakeResp(_REAL_APPLE_SLIM)
        if "googleapis.com/books" in url:
            return _FakeResp(_REAL_GOOGLE_SLIM, headers={"Cache-Control": "no-store"})
        if "openlibrary.org" in url:
            await asyncio.sleep(0.55)
            return _FakeResp(_REAL_OL_SLIM)
        return _FakeResp({})

    async def _run():
        from sqlalchemy import select
        from backend.core.settings import get_settings
        from backend.domains.trackers.book_work_models import BookWork

        _ = get_settings()
        _ = book_providers._get_shared_http_client()
        with SL() as db, patch.object(httpx.AsyncClient, "get", new=_mock_get):
            # Warmup mapper ORM SQLAlchemy una tantum prima della finestra soft budget di test
            db.execute(select(BookWork)).all()
            first = await book_search_service.search_books_unified(
                db,
                query="Il nome della rosa",
                use_persistent_db=False,
                soft_budget_seconds=0.25,
                provider_timeout_seconds=2.5,
            )
            assert first.pending_sources == ["open_library"]
            # Verifica 12 risultati grezzi (3 Apple + 9 Google) raggruppati in 4 gruppi (NON 12!)
            assert first.total_results == 12
            assert len(first.groups) == 4
            eco_group_before = next(g for g in first.groups if g["group_key"] == "il nome della rosa|umberto eco")
            assert len(eco_group_before["items"]) == 8  # 1 Apple + 7 Google!
            initial_keys = [g["group_key"] for g in first.groups]

            # Completamento Open Library: chiave stabile -> +4 edizioni nello STESSO gruppo!
            comp = await book_search_service.complete_pending_books_search(
                db,
                query="Il nome della rosa",
                sources=["open_library"],
                use_persistent_db=False,
                provider_timeout_seconds=2.5,
            )
            merged = merge_search_completion_groups(first.groups, comp.groups)
            # I gruppi già mostrati mantengono ESATTAMENTE la stessa posizione iniziale!
            assert [g["group_key"] for g in merged[: len(initial_keys)]] == initial_keys
            eco_group_after = merged[0]
            assert eco_group_after["group_key"] == "il nome della rosa|umberto eco"
            assert len(eco_group_after["items"]) == 12  # 8 + 4 da Open Library!
            # Il nuovo libro "Postille a Il nome della rosa" viene accodato in fondo
            assert merged[-1]["group_key"] == "postille a il nome della rosa|umberto eco"
        await book_providers.shutdown_book_providers()

    asyncio.run(_run())
    engine.dispose()


def test_completion_linking_two_existing_groups_never_removes_or_moves_either():
    """
    Se un nuovo risultato da `/search/complete` collega per `group_key` e `isbn_13`
    DUE gruppi già mostrati a schermo (G1 e G2), NESSUNO dei due sparisce né si sposta!
    """
    existing = [
        {
            "group_key": "il nome della rosa|umberto eco",
            "display_title": "Il nome della rosa",
            "display_authors": ["Umberto Eco"],
            "isbn_13s": ["9788845214219"],
            "items": [{"source": "apple_books", "external_id": "ap1", "title": "Il nome della rosa", "isbn_13": "9788845214219"}],
        },
        {
            "group_key": "il pendolo di foucault|umberto eco",
            "display_title": "Il pendolo di Foucault",
            "display_authors": ["Umberto Eco"],
            "isbn_13s": ["9788893446891"],
            "items": [{"source": "apple_books", "external_id": "ap2", "title": "Il pendolo di Foucault"}],
        },
        {
            "group_key": "isbn13:9788845292613",
            "display_title": "Titulo",
            "display_authors": [],
            "isbn_13s": ["9788845292613"],
            "items": [{"source": "google_books", "external_id": "gb_dirty", "title": "Titulo", "isbn_13": "9788845292613"}],
        },
    ]
    # Il nuovo risultato Open Library ha `group_key` di G0 e `isbn_13` di G2 (collega G0 e G2!)
    completion = [
        {
            "group_key": "il nome della rosa|umberto eco",
            "display_title": "Il nome della rosa",
            "display_authors": ["Umberto Eco"],
            "isbn_13s": ["9788845292613"],
            "items": [{"source": "open_library", "external_id": "ol_bridge", "title": "Il nome della rosa", "isbn_13": "9788845292613"}],
        }
    ]
    merged = merge_search_completion_groups(existing, completion)
    # Tutti e 3 i gruppi restano al loro identico posto: nessuno sparisce, nessuno si sposta!
    assert [g["group_key"] for g in merged] == [
        "il nome della rosa|umberto eco",
        "il pendolo di foucault|umberto eco",
        "isbn13:9788845292613",
    ]
    # Il nuovo risultato si aggancia a G0 e annota il collegamento con G2
    assert len(merged[0]["items"]) == 2
    assert merged[0]["items"][1]["external_id"] == "ol_bridge"
    assert merged[0]["linked_group_keys"] == ["isbn13:9788845292613"]
    assert len(merged[2]["items"]) == 1
