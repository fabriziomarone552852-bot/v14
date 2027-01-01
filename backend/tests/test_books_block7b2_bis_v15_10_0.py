"""
Test automatici Blocco 7B-2-BIS (backend):
1) Identità autori (`book_author_identity.py`): compatibilità Tolkien/Rowling/Martin/Eco,
   rifiuto omonimi (`John Smith` vs `James Smith`), iniziali singole su cognomi comuni (`J. Smith`),
   padre/figlio (`Jr.`/`Sr.`/`II`/`III`, `Christopher Tolkien` vs `J. R. R. Tolkien`).
2) Raggruppamento visivo edizioni/illustrati (`book_text_utils.py`, `book_search_grouping.py`):
   *Lo Hobbit* + `. Illustrato dall'autore` + `. Illustrazioni di Alan Lee` + `(illustrato)` +
   `. Ediz. illustrata` + `John Ronald Reuel Tolkien` = 1 solo gruppo;
   *Lo Hobbit e la filosofia* e *Lo Hobbit: La desolazione di Smaug* restano separati;
   Opera locale `vita_catalog` arricchita dai fratelli online del gruppo.
3) Guardia copertine (`book_external_mappers.py`, `book_cover_utils.py`):
   Google senza `imageLinks` -> `runtime_cover_url=None`, `cover_source='google_books_no_cover'`,
   fallback a copertina di altra edizione italiana della stessa Opera, rifiuto segnaposto noti.
4) Anteprima completa e consigliati senza Opera salvata (`GET /preview`, `POST /preview-recommendations`):
   0 scritture nel DB, trama Google live `Cache-Control: no-store`, pagine/anno/generi/consigliati subito.
5) Saghe Wikidata (`book_saga_suggestion_service.py`):
   warning avvio se manca `WIKIMEDIA_CONTACT`, errori/timeout/403/429 MAI salvati in cache come `null`/`found: False`,
   nome italiano `Il cimitero dei libri dimenticati` per `Q12168238`.
"""
from __future__ import annotations

import asyncio
import logging
from typing import Any, Dict, List

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import func, select

from backend.core.deps import get_current_app_user, get_db
from backend.core.external_cache import clear_external_ram_cache
from backend.core.external_cache_models import ExternalServiceCache
from backend.domains.trackers.book_author_identity import (
    are_author_names_compatible,
    canonicalize_author_display_name,
    canonicalize_authors_list,
    pick_preferred_author_display,
)
from backend.domains.trackers.book_cover_utils import (
    is_known_placeholder_cover_url,
    resolve_book_cover,
)
from backend.domains.trackers.book_external_mappers import map_apple_ebook, map_google_volume
from backend.domains.trackers.book_provider_runtime import log_wikimedia_contact_startup_warning
from backend.domains.trackers.book_saga_suggestion_service import (
    SAGA_SUGGESTION_CACHE_NAMESPACE,
    get_book_saga_suggestion,
)
from backend.domains.trackers.book_schemas import BookSearchResult
from backend.domains.trackers.book_search_grouping import build_visual_groups_payload
from backend.domains.trackers.book_text_utils import normalize_edition_grouping_title
from backend.domains.trackers.book_work_models import BookEdition, BookWork
from backend.domains.users.models import User
from backend.main import app


def _make_user(db, username: str = "u_7b2bis") -> User:
    u = User(
        username=username,
        email=f"{username}@example.test",
        password_hash="x",
    )
    db.add(u)
    db.commit()
    db.refresh(u)
    return u


def _make_search_item(**overrides: Any) -> BookSearchResult:
    base: Dict[str, Any] = {
        "external_id": "ext-1",
        "source": "apple_books",
        "format": "paper",
        "title": "Lo Hobbit",
        "authors": ["J. R. R. Tolkien"],
        "language": "it",
    }
    base.update(overrides)
    return BookSearchResult(**base)


# ---------------------------------------------------------------------------
# 1) IDENTITÀ AUTORI
# ---------------------------------------------------------------------------


def test_author_identity_canonicalization_and_compatibility():
    # Stessa persona: nomi completi vs iniziali (Tolkien, Rowling, Martin, Eco)
    assert are_author_names_compatible("John Ronald Reuel Tolkien", "J. R. R. Tolkien") is True
    assert are_author_names_compatible("J.R.R. Tolkien", "John Ronald Reuel Tolkien") is True
    assert canonicalize_author_display_name("John Ronald Reuel Tolkien") == "J. R. R. Tolkien"
    assert canonicalize_author_display_name("J.R.R. Tolkien") == "J. R. R. Tolkien"

    assert are_author_names_compatible("Joanne Kathleen Rowling", "J. K. Rowling") is True
    assert are_author_names_compatible("Joanne K. Rowling", "J.K. Rowling") is True
    assert canonicalize_author_display_name("Joanne K. Rowling") == "J. K. Rowling"
    assert canonicalize_author_display_name("J.K. Rowling") == "J. K. Rowling"

    assert are_author_names_compatible("George Raymond Richard Martin", "George R. R. Martin") is True
    assert canonicalize_author_display_name("George Raymond Richard Martin") == "George R. R. Martin"

    assert canonicalize_author_display_name("Umberto Eco") == "Umberto Eco"
    assert canonicalize_authors_list(["John Ronald Reuel Tolkien", "J.R.R. Tolkien"]) == ["J. R. R. Tolkien"]
    assert pick_preferred_author_display(["John Ronald Reuel Tolkien", "J. R. R. Tolkien"]) == "J. R. R. Tolkien"

    # Mai unire persone diverse
    assert are_author_names_compatible("John Smith", "James Smith") is False
    assert are_author_names_compatible("Christopher Tolkien", "J. R. R. Tolkien") is False
    assert are_author_names_compatible("Alexandre Dumas", "Alexandre Dumas Jr.") is False
    assert are_author_names_compatible("Martin Luther King Sr.", "Martin Luther King Jr.") is False
    assert are_author_names_compatible("John Smith II", "John Smith III") is False

    # Una sola iniziale + cognome comune NON basta senza conferma ID
    assert are_author_names_compatible("J. Smith", "John Smith") is False
    assert are_author_names_compatible("J. Smith", "John Smith", confirmed_id_match=True) is True


def test_apple_mapper_splits_multi_authors_and_canonicalizes():
    item = map_apple_ebook(
        {
            "trackId": 9991,
            "trackName": "Lo Hobbit",
            "artistName": "John Ronald Reuel Tolkien & Alan Lee",
            "kind": "ebook",
            "description": "Un viaggio inatteso.",
            "artworkUrl100": "https://is1-ssl.mzstatic.com/image/thumb/100x100bb.jpg",
        }
    )
    assert item is not None
    assert item.authors == ["J. R. R. Tolkien", "Alan Lee"]


# ---------------------------------------------------------------------------
# 2) RAGGRUPPAMENTO VISIVO EDIZIONI / ILLUSTRATI
# ---------------------------------------------------------------------------


def test_visual_grouping_unifies_hobbit_editions_and_keeps_distinct_books_separate():
    assert normalize_edition_grouping_title("Lo Hobbit. Illustrato dall'autore") == "lo hobbit"
    assert normalize_edition_grouping_title("Lo Hobbit. Illustrazioni di Alan Lee") == "lo hobbit"
    assert normalize_edition_grouping_title("Lo Hobbit (illustrato)") == "lo hobbit"
    assert normalize_edition_grouping_title("Lo Hobbit. Ediz. illustrata") == "lo hobbit"
    assert normalize_edition_grouping_title("Lo Hobbit. Ediz. a colori") == "lo hobbit"
    assert normalize_edition_grouping_title("Harry Potter (Enhanced Edition)") == "harry potter"

    # Sottotitoli di contenuto restano distinti!
    assert normalize_edition_grouping_title("Lo Hobbit e la filosofia") == "lo hobbit e la filosofia"
    assert normalize_edition_grouping_title("Lo Hobbit: La desolazione di Smaug") == "lo hobbit la desolazione di smaug"

    items = [
        _make_search_item(
            external_id="vita:1",
            source="vita_catalog",
            title="Lo Hobbit",
            authors=["J. R. R. Tolkien"],
            already_in_vita=True,
            existing_work_id=10,
            page_count=None,
            cover_url=None,
            runtime_cover_url=None,
        ),
        _make_search_item(
            external_id="gb:1",
            source="google_books",
            google_books_id="gb-hobbit-1",
            title="Lo Hobbit. Illustrato dall'autore",
            authors=["John Ronald Reuel Tolkien"],
            page_count=410,
            publisher="Bompiani",
            isbn_13="9788845292613",
            runtime_cover_url="https://books.google.com/books/content?id=gb-hobbit-1&printsec=frontcover&img=1&zoom=1",
        ),
        _make_search_item(
            external_id="ap:1",
            source="apple_books",
            apple_track_id="12345",
            title="Lo Hobbit (illustrato)",
            authors=["J.R.R. Tolkien"],
            format="ebook",
            cover_url="https://is1-ssl.mzstatic.com/image/thumb/hobbit/600x600bb.jpg",
            runtime_cover_url="https://is1-ssl.mzstatic.com/image/thumb/hobbit/600x600bb.jpg",
            overview="La grande avventura di Bilbo Baggins nella Terra di Mezzo.",
        ),
        _make_search_item(
            external_id="gb:2",
            source="google_books",
            title="Lo Hobbit. Illustrazioni di Alan Lee",
            authors=["J. R. R. Tolkien"],
            page_count=380,
        ),
        _make_search_item(
            external_id="gb:3",
            source="google_books",
            title="Lo Hobbit e la filosofia",
            authors=["Gregory Bassham"],
        ),
        _make_search_item(
            external_id="gb:4",
            source="google_books",
            title="Lo Hobbit: La desolazione di Smaug",
            authors=["Jude Fisher"],
        ),
    ]

    _, groups = build_visual_groups_payload([items[0]], items[1:], {})
    assert len(groups) == 3
    hobbit_group = next(g for g in groups if g["display_title"] == "Lo Hobbit")
    assert len(hobbit_group["items"]) == 4
    assert hobbit_group["display_authors"] == ["J. R. R. Tolkien"]
    assert hobbit_group["in_vita_badge"] == "Già presente in Vita"
    # L'Opera locale nel catalogo condiviso è stata arricchita con copertina e trama del gruppo!
    vita_item = next(it for it in hobbit_group["items"] if it["source"] == "vita_catalog")
    assert vita_item["cover_url"] or vita_item["runtime_cover_url"]
    assert vita_item["overview"] is not None

    other_titles = {g["display_title"] for g in groups if g is not hobbit_group}
    assert other_titles == {"Lo Hobbit e la filosofia", "Lo Hobbit: La desolazione di Smaug"}


# ---------------------------------------------------------------------------
# 3) GUARDIA COPERTINE SEGNAPOSTO & FALLBACK EDIZIONE ITALIANA
# ---------------------------------------------------------------------------


def test_google_without_imagelinks_never_emits_placeholder_cover_url():
    vol_no_img = {
        "id": "JLPNvgEACAAJ",
        "volumeInfo": {
            "title": "Lo Hobbit",
            "authors": ["John Ronald Reuel Tolkien"],
            "language": "it",
            "pageCount": 410,
            "industryIdentifiers": [{"type": "ISBN_13", "identifier": "9788845292613"}],
        },
    }
    mapped_no_img = map_google_volume(vol_no_img)
    assert mapped_no_img is not None
    assert mapped_no_img.runtime_cover_url is None
    assert mapped_no_img.cover_url is None
    assert mapped_no_img.cover_source == "google_books_no_cover"

    # Anche resolve_book_cover NON genera URL Google se cover_source == google_books_no_cover
    url, src = resolve_book_cover(
        edition_google_books_id="JLPNvgEACAAJ",
        edition_cover_source="google_books_no_cover",
    )
    assert url is None and src is None

    # Con imageLinks presente invece genera il runtime URL
    vol_with_img = {
        "id": "VALIDIMG123",
        "volumeInfo": {
            "title": "Lo Hobbit",
            "authors": ["J. R. R. Tolkien"],
            "language": "it",
            "imageLinks": {"thumbnail": "https://books.google.com/books/content?id=VALIDIMG123&printsec=frontcover&img=1&zoom=1"},
        },
    }
    mapped_with_img = map_google_volume(vol_with_img)
    assert mapped_with_img is not None
    assert mapped_with_img.runtime_cover_url is not None
    assert mapped_with_img.cover_source == "google_books_runtime"

    # Segnaposto noti riconosciuti e scartati
    assert is_known_placeholder_cover_url("https://example.com/image_not_available.png") is True
    assert is_known_placeholder_cover_url("https://books.google.com/books/content?id=X&printsec=frontcover&img=1&zoom=1") is False

    # Fallback a copertina di altra edizione italiana della stessa Opera quando l'edizione Google non ha copertina
    fb_url, fb_src = resolve_book_cover(
        edition_google_books_id="JLPNvgEACAAJ",
        edition_cover_source="google_books_no_cover",
        fallback_italian_cover_url="https://is1-ssl.mzstatic.com/image/thumb/ok/600x600bb.jpg",
        fallback_italian_cover_source="apple_books",
    )
    assert fb_url == "https://is1-ssl.mzstatic.com/image/thumb/ok/600x600bb.jpg"
    assert fb_src == "apple_books"


# ---------------------------------------------------------------------------
# 4) ANTEPRIMA COMPLETA & CONSIGLIATI IN SOLA LETTURA (0 SCRITTURE DB)
# ---------------------------------------------------------------------------


def test_preview_and_preview_recommendations_return_complete_data_with_zero_db_writes(
    sqlite_isolated_session,
    monkeypatch: pytest.MonkeyPatch,
):
    user = _make_user(sqlite_isolated_session, "u_preview_ro")

    # Inseriamo 1 Opera nel catalogo locale per verificare che i consigliati funzionino senza Opera salvata
    seed_work = BookWork(
        canonical_title="Il Silmarillion",
        normalized_title="il silmarillion",
        authors=["J. R. R. Tolkien"],
        authors_text="J. R. R. Tolkien",
        primary_author_norm="j r r tolkien",
        genres="Fantasy",
        first_published_year=1977,
    )
    sqlite_isolated_session.add(seed_work)
    sqlite_isolated_session.commit()

    works_before = sqlite_isolated_session.execute(select(func.count(BookWork.id))).scalar_one()
    editions_before = sqlite_isolated_session.execute(select(func.count(BookEdition.id))).scalar_one()

    async def _fake_fetch_google_desc(gb_id: str, fallback_url=None):
        return (
            "Trama live da Google Books senza salvataggio.",
            f"https://books.google.it/books?id={gb_id}",
            None,
            None,
        )

    async def _fake_fetch_enrichment_cands(work_snap, **kwargs):
        from backend.domains.trackers.book_enrichment_external import search_result_to_candidate
        from backend.domains.trackers.book_enrichment_rules import EnrichmentCandidate

        return [
            EnrichmentCandidate(
                source="wikidata",
                source_url="https://www.wikidata.org/wiki/Q74287",
                title="Lo Hobbit",
                original_title="The Hobbit",
                authors=("J. R. R. Tolkien",),
                first_published_year=1937,
                language="it",
            ),
            search_result_to_candidate(
                _make_search_item(
                    external_id="gb:GB123",
                    source="google_books",
                    google_books_id="GB123",
                    title="Lo Hobbit",
                    authors=["John Ronald Reuel Tolkien"],
                    published_year=2012,
                    page_count=410,
                    publisher="Bompiani",
                    isbn_13="9788845292613",
                    genres="Fantasy",
                    language="it",
                )
            ),
        ]

    async def _fake_fetch_external(*args, **kwargs):
        return [], []

    monkeypatch.setattr(
        "backend.domains.trackers.book_preview_service.fetch_google_volume_description_by_id",
        _fake_fetch_google_desc,
    )
    monkeypatch.setattr(
        "backend.domains.trackers.book_preview_service.fetch_enrichment_candidates_for_work",
        _fake_fetch_enrichment_cands,
    )
    monkeypatch.setattr(
        "backend.domains.trackers.book_vita_recs_provider.fetch_external_recommendation_candidates",
        _fake_fetch_external,
    )

    app.dependency_overrides[get_db] = lambda: sqlite_isolated_session
    app.dependency_overrides[get_current_app_user] = lambda: user
    try:
        with TestClient(app) as client:
            r_prev = client.get(
                "/trackers/books/preview",
                params={
                    "title": "Lo Hobbit",
                    "author": "John Ronald Reuel Tolkien",
                    "google_books_id": "GB123",
                    "source": "google_books",
                    "language": "it",
                    "format": "paper",
                },
            )
            assert r_prev.status_code == 200
            assert "no-store" in (r_prev.headers.get("cache-control") or "").lower()
            data = r_prev.json()
            assert data["overview"] == "Trama live da Google Books senza salvataggio."
            assert data["google_overview_deferred"] is False
            assert data["page_count"] == 410
            assert data["first_published_year"] == 1937
            assert data["authors"] == ["J. R. R. Tolkien"]

            r_recs = client.post(
                "/trackers/books/preview-recommendations",
                json={
                    "title": "Lo Hobbit",
                    "authors": ["John Ronald Reuel Tolkien"],
                    "genres": "Fantasy",
                    "limit": 6,
                },
            )
            assert r_recs.status_code == 200
            assert "no-store" in (r_recs.headers.get("cache-control") or "").lower()
            recs = r_recs.json()["recommendations"]
            assert any(r["title"] == "Il Silmarillion" for r in recs)
    finally:
        app.dependency_overrides.clear()

    # ZERO scritture nelle tabelle Libri durante anteprima e consigliati!
    assert sqlite_isolated_session.execute(select(func.count(BookWork.id))).scalar_one() == works_before
    assert sqlite_isolated_session.execute(select(func.count(BookEdition.id))).scalar_one() == editions_before


# ---------------------------------------------------------------------------
# 5) SAGHE: WARNING WIKIMEDIA_CONTACT, ANTI-CACHE ERRORI, NOME ITALIANO
# ---------------------------------------------------------------------------


def test_wikimedia_contact_startup_warning_does_not_leak_value(monkeypatch: pytest.MonkeyPatch, caplog):
    monkeypatch.setattr("backend.domains.trackers.book_provider_runtime.get_wikimedia_contact", lambda: None)
    with caplog.at_level(logging.WARNING):
        assert log_wikimedia_contact_startup_warning() is False
    assert any("WIKIMEDIA_CONTACT" in rec.message for rec in caplog.records)

    caplog.clear()
    secret_contact = "segreto-non-stampare@example.test"
    monkeypatch.setattr("backend.domains.trackers.book_provider_runtime.get_wikimedia_contact", lambda: secret_contact)
    with caplog.at_level(logging.INFO):
        assert log_wikimedia_contact_startup_warning() is True
    assert all(secret_contact not in rec.message for rec in caplog.records)


def test_saga_suggestion_never_caches_missing_contact_or_http_errors(
    sqlite_isolated_session,
    monkeypatch: pytest.MonkeyPatch,
    caplog,
):
    clear_external_ram_cache()
    work = BookWork(
        canonical_title="L'ombra del vento",
        normalized_title="l ombra del vento",
        authors=["Carlos Ruiz Zafón"],
        authors_text="Carlos Ruiz Zafón",
        primary_author_norm="carlos ruiz zafon",
    )
    sqlite_isolated_session.add(work)
    sqlite_isolated_session.commit()
    sqlite_isolated_session.refresh(work)

    # Caso 1: WIKIMEDIA_CONTACT assente -> available=False, WARNING loggato, 0 righe cache salvate!
    monkeypatch.setattr("backend.domains.trackers.book_provider_runtime.get_wikimedia_contact", lambda: None)
    with caplog.at_level(logging.WARNING):
        res_missing = asyncio.run(get_book_saga_suggestion(sqlite_isolated_session, work_id=work.id))
    assert res_missing.available is False
    assert res_missing.suggestion is None
    cached_rows = sqlite_isolated_session.execute(
        select(ExternalServiceCache).where(ExternalServiceCache.namespace == SAGA_SUGGESTION_CACHE_NAMESPACE)
    ).scalars().all()
    assert cached_rows == []

    # Caso 2: HTTP 403 / 429 / timeout da Wikidata -> 0 righe cache salvate!
    monkeypatch.setattr(
        "backend.domains.trackers.book_provider_runtime.get_wikimedia_contact",
        lambda: "test-unit@example.invalid",
    )

    class _FakeErrResp:
        status_code = 429
        def json(self):
            return {}

    class _FakeClient429:
        async def get(self, *args, **kwargs):
            return _FakeErrResp()

    from contextlib import asynccontextmanager

    @asynccontextmanager
    async def _fake_acquire_429():
        yield _FakeClient429()

    monkeypatch.setattr("backend.domains.trackers.book_saga_suggestion_service.acquire_book_http_client", _fake_acquire_429)
    res_429 = asyncio.run(get_book_saga_suggestion(sqlite_isolated_session, work_id=work.id))
    assert res_429.available is False
    cached_rows_after_429 = sqlite_isolated_session.execute(
        select(ExternalServiceCache).where(ExternalServiceCache.namespace == SAGA_SUGGESTION_CACHE_NAMESPACE)
    ).scalars().all()
    assert cached_rows_after_429 == []

    # Caso 3: entità saga senza label.it su Wikidata ma con sitelink itwiki -> nome italiano tramite regola generale (ZERO hardcode per QID)
    class _FakeOkResp:
        def __init__(self, payload: Dict[str, Any]):
            self.status_code = 200
            self._payload = payload
        def json(self):
            return self._payload

    class _FakeClientOk:
        async def get(self, url: str, params: Dict[str, Any], **kwargs):
            if params.get("action") == "wbsearchentities":
                return _FakeOkResp({"search": [{"id": "Q1166341", "label": "L'ombra del vento"}]})
            ids = str(params.get("ids") or "")
            if "Q1166341" in ids:
                return _FakeOkResp(
                    {
                        "entities": {
                            "Q1166341": {
                                "labels": {"it": {"value": "L'ombra del vento"}},
                                "claims": {
                                    "P50": [{"mainsnak": {"datavalue": {"value": {"id": "Q187814"}}}}],
                                    "P179": [
                                        {
                                            "mainsnak": {"datavalue": {"value": {"id": "Q12168238"}}},
                                            "qualifiers": {"P1545": [{"datavalue": {"value": "1"}}]},
                                        }
                                    ],
                                },
                            }
                        }
                    }
                )
            return _FakeOkResp(
                {
                    "entities": {
                        "Q187814": {"labels": {"it": {"value": "Carlos Ruiz Zafón"}}},
                        "Q12168238": {
                            "labels": {"en": {"value": "The Cemetery of Forgotten Books"}},
                            "sitelinks": {"itwiki": {"title": "Il cimitero dei libri dimenticati (serie)"}},
                            "aliases": {},
                        },
                    }
                }
            )

    @asynccontextmanager
    async def _fake_acquire_ok():
        yield _FakeClientOk()

    monkeypatch.setattr("backend.domains.trackers.book_saga_suggestion_service.acquire_book_http_client", _fake_acquire_ok)
    res_ok = asyncio.run(get_book_saga_suggestion(sqlite_isolated_session, work_id=work.id))
    assert res_ok.available is True
    assert res_ok.suggestion is not None
    assert res_ok.suggestion.saga_name == "Il cimitero dei libri dimenticati"
    assert res_ok.suggestion.position == "1"
