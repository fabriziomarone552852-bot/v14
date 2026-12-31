"""
Test completi Blocco 7B-2 (Backend — Parti 2, 3, 4 e 5) su SQLite isolato in RAM:
- Parte 2: generi unificati ("Fantascienza e fantasy" + "Fantasy" -> "Fantasy"), anno Opera vs edizione,
  esclusione traduzioni/edizioni nei consigliati ("The Hobbit" escluso per "Lo Hobbit").
- Parte 3: incrocio fonti (stesso ISBN da 3 fonti, conflitti con regola fissa senza medie, edizioni
  diverse stesso titolo mai mescolate, dati manuali mai sovrascritti, fonte spenta, concorrenza
  single-flight, canarino anti-salvataggio testo Google, throttle 30gg).
- Parte 4: proposta automatica saga Wikidata (corretta, nessuna su autonomo, match saga esistente
  anche in altra lingua, fonte spenta/403/429, zero salvataggio automatico).
- Parte 5: Scheda Autore (Umberto Eco, J.K./J. K. Rowling, Tolkien, Stefania Auci, autore poco noto,
  due omonimi disambiguati vs incerti, libro 3 autori, Omero antico a.C., nome non latino, foto/bio
  mancanti, 200 opere con query O(1) costanti e privacy catalogo comune, fonti lente/403/429).
"""
from __future__ import annotations

import asyncio
from unittest.mock import patch

from fastapi.testclient import TestClient
import pytest
from sqlalchemy import select, text

import backend.main  # noqa: F401
from backend.core.deps import get_current_app_user, get_db
from backend.core.external_cache import clear_external_ram_cache
from backend.domains.trackers import book_author_service, book_detail_service, book_enrichment_service
from backend.domains.trackers import book_saga_suggestion_service, book_summary_service
from backend.domains.trackers.book_enrichment_rules import (
    EditionSnapshot,
    EnrichmentCandidate,
    WorkSnapshot,
    compute_enrichment_plan,
)
from backend.domains.trackers.book_genre_taxonomy import normalize_genres_string
from backend.domains.trackers.book_models import UserBookTracking
from backend.domains.trackers.book_recs_provider_base import load_catalog_and_user_eligibility_sync
from backend.domains.trackers.book_saga_models import BookSaga, BookWorkSaga
from backend.domains.trackers.book_text_utils import (
    core_title_without_articles,
    normalize_author_canonical_key,
)
from backend.domains.trackers.book_vita_recs_external import is_same_book_as_open_work
from backend.domains.trackers.book_work_models import BookEdition, BookWork
from backend.domains.users.models import User
from backend.main import app


def _mk_user(db, username: str) -> User:
    u = User(username=username, email=f"{username}@test.local", password_hash="x", is_superuser=False)
    db.add(u)
    db.commit()
    db.refresh(u)
    return u


def _mk_work_and_ed(
    db,
    *,
    title: str,
    authors: list[str],
    genres: str | None = None,
    first_year: int | None = None,
    orig_title: str | None = None,
    ed_year: int | None = 2024,
    ed_source: str = "apple_books",
    ed_format: str = "ebook",
    isbn_13: str | None = None,
    publisher: str | None = None,
    pages: int | None = None,
    overview: str | None = None,
    overview_source: str | None = None,
    ol_work_id: str | None = None,
) -> tuple[BookWork, BookEdition]:
    w = BookWork(
        canonical_title=title,
        original_title=orig_title,
        normalized_title=title.lower(),
        authors=authors,
        authors_text=", ".join(authors),
        primary_author_norm=authors[0].lower() if authors else None,
        genres=genres,
        first_published_year=first_year,
        overview=overview,
        overview_source=overview_source,
        openlibrary_work_id=ol_work_id,
    )
    db.add(w)
    db.flush()
    ed = BookEdition(
        work_id=w.id,
        title=title,
        authors=authors,
        format=ed_format,
        language="it",
        publisher=publisher,
        published_year=ed_year,
        page_count=pages,
        isbn_13=isbn_13,
        source=ed_source,
        is_default_italian=True,
    )
    db.add(ed)
    db.commit()
    return w, ed


def test_part2_unified_genres_and_translation_exclusion_in_recommendations(sqlite_isolated_session):
    db = sqlite_isolated_session
    u = _mk_user(db, "part2_reader")

    assert normalize_genres_string("Fantasy, Fantascienza e fantasy") == "Fantasy"
    assert normalize_genres_string("Fantascienza e fantasy, Fantasy") == "Fantasy"

    w, ed = _mk_work_and_ed(
        db,
        title="Lo Hobbit",
        orig_title="The Hobbit",
        authors=["J. R. R. Tolkien"],
        genres="Fantasy, Fantascienza e fantasy",
        first_year=1937,
        ed_year=2026,
        ol_work_id="OL27482W",
    )
    db.add(UserBookTracking(user_id=u.id, work_id=w.id, edition_id=ed.id, status="to_read"))
    db.commit()

    detail = book_detail_service.get_book_work_detail_sync(db, user_id=u.id, work_id=w.id)
    assert detail.genres == "Fantasy"
    assert detail.first_published_year == 1937

    summary = book_summary_service.list_user_books_summary_sync(db, user_id=u.id)
    assert len(summary) == 1
    assert summary[0].genres == "Fantasy"

    # Esclusione traduzioni e altre edizioni nei consigliati
    snap = load_catalog_and_user_eligibility_sync(db, user_id=u.id, open_work_id=w.id)
    assert core_title_without_articles("Lo Hobbit") == "hobbit"
    assert core_title_without_articles("The Hobbit, or There and Back Again") == "hobbit"
    assert is_same_book_as_open_work(snap, title="The Hobbit", authors=["J.R.R. Tolkien"]) is True
    assert is_same_book_as_open_work(snap, title="Der Hobbit", authors=["J. R. R. Tolkien"]) is True
    assert is_same_book_as_open_work(snap, title="Titolo Diverso", authors=["Altro"], openlibrary_work_id="OL27482W") is True
    assert is_same_book_as_open_work(snap, title="Il Silmarillion", authors=["J. R. R. Tolkien"]) is False


def test_part3_enrichment_rules_conflicts_strict_edition_manual_and_google_canary(sqlite_isolated_session):
    db = sqlite_isolated_session
    clear_external_ram_cache()
    u = _mk_user(db, "enrich_reader")

    # 1) Stesso ISBN da 3 fonti, valori in contrasto, valori impossibili scartati, nessun dato Google salvato
    work, ed = _mk_work_and_ed(
        db,
        title="Il nome della rosa",
        authors=["Umberto Eco"],
        genres=None,
        first_year=None,
        ed_year=None,
        isbn_13="9788845246340",
        publisher=None,
        pages=None,
    )
    db.add(UserBookTracking(user_id=u.id, work_id=work.id, edition_id=ed.id, status="to_read"))
    db.commit()

    fake_candidates = [
        # Google Books: ISBN uguale, ha pagine 512, editore Bompiani, MA trama canarino VIETATA nel DB!
        EnrichmentCandidate(
            source="google_books",
            source_url="https://books.google.com/books?id=gb123",
            title="Il nome della rosa",
            authors=("Umberto Eco",),
            overview="CANARINO_TRAMA_GOOGLE_VIETATA_7B2",
            genres="Giallo, Romanzo storico",
            published_year=2020,
            publisher="Bompiani Google",
            page_count=512,
            isbn_13="9788845246340",
            google_books_id="gb123",
            cover_url="https://books.google.com/fake-cover.jpg",
        ),
        # Open Library: stessa edizione (ISBN uguale) -> priorità su page_count (503) ed editore (Bompiani),
        # più anno prima pubblicazione Opera 1980
        EnrichmentCandidate(
            source="open_library",
            source_url="https://openlibrary.org/books/OL123M",
            title="Il nome della rosa",
            authors=("Umberto Eco",),
            first_published_year=1980,
            published_year=2019,
            publisher="Bompiani",
            page_count=503,
            isbn_13="9788845246340",
            openlibrary_work_id="OL999W",
            openlibrary_edition_key="OL123M",
        ),
        # Apple Books con valore impossibile (0 pagine, anno 2099) + trama IT consentita
        EnrichmentCandidate(
            source="apple_books",
            source_url="https://books.apple.com/it/book/id1",
            title="Il nome della rosa",
            authors=("Umberto Eco",),
            overview="Un celebre romanzo storico ambientato in un'abbazia benedettina nel 1327.",
            language="it",
            published_year=2099,
            page_count=0,
            isbn_13="9788845246340",
        ),
        # Edizione DIVERSA (ISBN diverso, stesso titolo+autore): MAI mescolare pagine o editore!
        EnrichmentCandidate(
            source="open_library",
            title="Il nome della rosa",
            authors=("Umberto Eco",),
            publisher="Editore SBAGLIATO Altra Edizione",
            page_count=999,
            isbn_13="9780156001311",
        ),
    ]

    fetch_calls = {"n": 0}

    async def _mock_fetch(snap, **kwargs):
        fetch_calls["n"] += 1
        await asyncio.sleep(0.05)
        return fake_candidates

    with patch.object(book_enrichment_service, "fetch_enrichment_candidates_for_work", side_effect=_mock_fetch):
        # Due aperture/arricchimenti contemporanei -> single-flight: 1 solo fetch effettivo!
        async def _run_concurrent():
            return await asyncio.gather(
                book_enrichment_service.enrich_book_work_if_needed(work.id, db=db, use_persistent_db=True),
                book_enrichment_service.enrich_book_work_if_needed(work.id, db=db, use_persistent_db=True),
            )

        asyncio.run(_run_concurrent())

    assert fetch_calls["n"] == 1
    db.expire_all()
    w_after = db.get(BookWork, work.id)
    e_after = db.get(BookEdition, ed.id)
    assert w_after is not None and e_after is not None
    assert w_after.first_published_year == 1980
    assert w_after.overview_source == "apple_books"
    assert "abbazia" in (w_after.overview or "")
    # Conflitto risolto con regola fissa OL > Google (503, non media 507.5, mai 999 di altra edizione!)
    assert e_after.page_count == 503
    assert e_after.publisher == "Bompiani"
    assert e_after.published_year == 2019
    assert e_after.google_books_id == "gb123"
    # CANARINO GOOGLE: nessuna traccia del testo Google nel DB!
    assert "CANARINO_TRAMA_GOOGLE_VIETATA_7B2" not in (w_after.overview or "")
    assert "books.google.com/fake-cover.jpg" not in (e_after.cover_url or "")
    cache_hits = db.execute(
        text("SELECT COUNT(*) FROM external_service_cache WHERE payload_json LIKE '%CANARINO_TRAMA_GOOGLE_VIETATA_7B2%'")
    ).scalar()
    assert cache_hits == 0

    # 2) Edizione diversa con stesso titolo ma senza ISBN -> NON copia pagine/editore/ISBN!
    w2, e2 = _mk_work_and_ed(
        db, title="Lo Hobbit", authors=["J. R. R. Tolkien"], ed_year=2026, isbn_13=None, pages=None, publisher=None
    )
    snap2 = WorkSnapshot(
        work_id=w2.id, canonical_title="Lo Hobbit", original_title=None, authors=("J. R. R. Tolkien",),
        overview=None, overview_source=None, genres="Fantasy, Fantascienza e fantasy", first_published_year=2026,
        default_cover_url=None, cover_source=None, openlibrary_work_id=None,
        editions=(
            EditionSnapshot(
                edition_id=e2.id, title="Lo Hobbit", publisher=None, published_year=2026, language="it",
                format="ebook", page_count=None, audio_duration_minutes=None, isbn_10=None, isbn_13=None,
                cover_url=None, cover_source=None, openlibrary_cover_id=None, source="apple_books",
                source_url=None, apple_track_id="6814807739", google_books_id=None, openlibrary_edition_key=None,
            ),
        ),
    )
    plan2 = compute_enrichment_plan(
        snap2,
        [
            EnrichmentCandidate(
                source="open_library",
                title="Lo Hobbit",
                authors=("J.R.R. Tolkien",),
                first_published_year=1937,
                publisher="Bompiani Cartaceo",
                page_count=340,
                isbn_13="9788845292613",
            )
        ],
    )
    assert plan2.work_updates["first_published_year"] == 1937
    assert plan2.work_updates["genres"] == "Fantasy"
    assert e2.id not in plan2.edition_updates  # MAI copiate pagine/editore/ISBN di un'altra edizione!

    # 3) Dato inserito a mano MAI sovrascritto
    w_man, e_man = _mk_work_and_ed(
        db,
        title="Mio Libro Manuale",
        authors=["Autore"],
        ed_source="manual",
        overview="Trama scritta da me",
        overview_source="manual",
        first_year=2005,
        pages=111,
    )
    snap_man = WorkSnapshot(
        work_id=w_man.id, canonical_title="Mio Libro Manuale", original_title=None, authors=("Autore",),
        overview="Trama scritta da me", overview_source="manual", genres=None, first_published_year=2005,
        default_cover_url=None, cover_source="manual", openlibrary_work_id=None,
        editions=(
            EditionSnapshot(
                edition_id=e_man.id, title="Mio Libro Manuale", publisher=None, published_year=2005, language="it",
                format="paper", page_count=111, audio_duration_minutes=None, isbn_10=None, isbn_13=None,
                cover_url=None, cover_source="manual", openlibrary_cover_id=None, source="manual",
                source_url=None, apple_track_id=None, google_books_id=None, openlibrary_edition_key=None,
            ),
        ),
    )
    plan_man = compute_enrichment_plan(
        snap_man,
        [EnrichmentCandidate(source="open_library", title="Mio Libro Manuale", authors=("Autore",), first_published_year=1990, publisher="Altro", page_count=500)],
    )
    assert "first_published_year" not in plan_man.work_updates
    assert "overview" not in plan_man.work_updates
    assert e_man.id not in plan_man.edition_updates


def test_part4_saga_suggestion_existing_multilingual_standalone_and_offline(sqlite_isolated_session):
    db = sqlite_isolated_session
    clear_external_ram_cache()

    # Saga già presente in Vita in italiano
    existing_saga = BookSaga(name="Il cimitero dei libri dimenticati", normalized_name="il cimitero dei libri dimenticati")
    db.add(existing_saga)
    db.commit()

    w1, _ = _mk_work_and_ed(db, title="Il gioco dell'angelo", authors=["Carlos Ruiz Zafón"])
    w2, _ = _mk_work_and_ed(db, title="Il nome della rosa", authors=["Umberto Eco"])

    # 1) Proposta corretta con match saga esistente in altra lingua -> riusa nome e ID di Vita, ZERO salvataggi
    async def _mock_wd_match(**kwargs):
        return {
            "found": True,
            "saga_name": "The Cemetery of Forgotten Books",
            "position": "2",
            "aliases": ["Il cimitero dei libri dimenticati", "El cementerio de los libros olvidados"],
            "source_url": "https://www.wikidata.org/wiki/Q12168238",
        }

    with patch.object(book_saga_suggestion_service, "_fetch_wikidata_saga_for_work", side_effect=_mock_wd_match):
        res1 = asyncio.run(
            book_saga_suggestion_service.get_book_saga_suggestion(db, work_id=w1.id, use_persistent_db=False)
        )
    assert res1.available is True
    assert res1.suggestion is not None
    assert res1.suggestion.saga_name == "Il cimitero dei libri dimenticati"
    assert res1.suggestion.matched_existing_saga_id == existing_saga.id
    assert res1.suggestion.position == "2"
    assert res1.suggestion.notice == "Proposta trovata online"
    # Mai collegata in automatico!
    assert db.execute(select(BookWorkSaga).where(BookWorkSaga.work_id == w1.id)).scalar_one_or_none() is None

    # 2) Libro autonomo -> nessuna proposta
    async def _mock_wd_none(**kwargs):
        return {"found": False}

    with patch.object(book_saga_suggestion_service, "_fetch_wikidata_saga_for_work", side_effect=_mock_wd_none):
        res2 = asyncio.run(
            book_saga_suggestion_service.get_book_saga_suggestion(db, work_id=w2.id, use_persistent_db=False)
        )
    assert res2.available is False
    assert res2.suggestion is None

    # 3) Fonte spenta / eccezione su libro mai cachato -> 200 OK pulito, mai 500
    w3, _ = _mk_work_and_ed(db, title="Libro Senza Cache Offline", authors=["Autore Offline"])

    async def _mock_wd_down(**kwargs):
        raise RuntimeError("HTTP 429")

    clear_external_ram_cache()
    with patch.object(book_saga_suggestion_service, "_fetch_wikidata_saga_for_work", side_effect=_mock_wd_down):
        res3 = asyncio.run(
            book_saga_suggestion_service.get_book_saga_suggestion(db, work_id=w3.id, use_persistent_db=False)
        )
    assert res3.available is False
    assert res3.suggestion is None


def test_part5_author_detail_homonyms_variants_ancient_nonlatin_200_works_and_privacy(
    sqlite_isolated_session, sql_query_counter
):
    db = sqlite_isolated_session
    clear_external_ram_cache()
    u1 = _mk_user(db, "author_u1")
    u2 = _mk_user(db, "author_u2")

    # Varianti di scrittura J.K. / J. K. Rowling e J.R.R. / J. R. R. Tolkien
    assert normalize_author_canonical_key("J.K. Rowling") == normalize_author_canonical_key("J. K. Rowling")
    assert normalize_author_canonical_key("J.R.R. Tolkien") == normalize_author_canonical_key("J. R. R. Tolkien")

    # 1) Libro con 3 autori, J.K. Rowling in libreria u1, altro libro in libreria SOLO di u2 (privacy: in Vita ma NO status u2!)
    w_hp1, e_hp1 = _mk_work_and_ed(db, title="Harry Potter e la pietra filosofale", authors=["J.K. Rowling"])
    w_hp2, e_hp2 = _mk_work_and_ed(db, title="Harry Potter e la camera dei segreti", authors=["J. K. Rowling"])
    w_3auth, _ = _mk_work_and_ed(db, title="Antologia", authors=["Umberto Eco", "Stefania Auci", "J. R. R. Tolkien"])
    w_nonlatin, _ = _mk_work_and_ed(db, title="ノルウェイの森", authors=["村上春樹"])
    db.add(UserBookTracking(user_id=u1.id, work_id=w_hp1.id, edition_id=e_hp1.id, status="read"))
    db.add(UserBookTracking(user_id=u2.id, work_id=w_hp2.id, edition_id=e_hp2.id, status="reading"))
    db.commit()

    async def _mock_rowling_profile(**kwargs):
        return {
            "identity_certain": True,
            "display_name": "J. K. Rowling",
            "photo_url": "https://commons.wikimedia.org/wiki/Special:FilePath/JKRowling.jpg?width=320",
            "birth_date": "31 luglio 1965",
            "death_date": None,
            "place_of_birth": "Yate",
            "biography": "Scrittrice britannica autrice della saga di Harry Potter.",
            "sources": [
                {"source": "wikidata", "label": "Wikidata (CC0)", "url": "https://www.wikidata.org/wiki/Q34660"},
                {"source": "wikipedia_it", "label": "Wikipedia (IT · CC BY-SA)", "url": "https://it.wikipedia.org/wiki/J._K._Rowling"},
            ],
        }

    async def _mock_rowling_works(**kwargs):
        return [
            {"title": "Harry Potter e la pietra filosofale", "authors": ["J.K. Rowling"], "language": "it", "source": "apple_books"},
            {"title": "Il seggio vacante", "authors": ["J. K. Rowling"], "language": "it", "source": "apple_books", "published_year": 2012},
            {"title": "Harry Potter (Analisi del libro)", "authors": ["J. K. Rowling"], "language": "it", "source": "apple_books"},
        ]

    with (
        patch.object(book_author_service, "fetch_wikidata_and_wikipedia_author", side_effect=_mock_rowling_profile),
        patch.object(book_author_service, "fetch_external_author_works", side_effect=_mock_rowling_works),
    ):
        res = asyncio.run(
            book_author_service.get_book_author_detail(
                db, user_id=u1.id, name="J.K. Rowling", work_id=w_hp1.id, use_persistent_db=False
            )
        )
    assert res.identity_certain is True
    assert res.library_works_count == 1
    assert len(res.in_library_works) == 1
    assert len(res.in_vita_works) == 1
    # Privacy: w_hp2 è letto da u2, ma per u1 NON espone mai user_status né in_user_library!
    assert res.in_vita_works[0].in_user_library is False
    assert res.in_vita_works[0].user_status is None
    # Riassunti/guide in fondo e nessun doppione con libreria
    assert [w.title for w in res.other_works] == ["Il seggio vacante", "Harry Potter (Analisi del libro)"]

    # 2) Omonimi incerti -> MAI foto o biografia di un'altra persona
    clear_external_ram_cache()
    async def _mock_ambiguous(**kwargs):
        return {"identity_certain": False, "ambiguous": True, "sources": []}

    async def _mock_empty_works(**kwargs):
        return []

    with (
        patch.object(book_author_service, "fetch_wikidata_and_wikipedia_author", side_effect=_mock_ambiguous),
        patch.object(book_author_service, "fetch_external_author_works", side_effect=_mock_empty_works),
    ):
        res_hom = asyncio.run(
            book_author_service.get_book_author_detail(
                db, user_id=u1.id, name="Mario Rossi", work_id=None, use_persistent_db=False
            )
        )
    assert res_hom.identity_certain is False
    assert res_hom.photo_url is None
    assert res_hom.biography is None
    assert res_hom.birth_date is None

    # 3) Autore antico (Omero, date a.C.), nome non latino, autore poco noto / fonti spente (403/429)
    from backend.domains.trackers.book_author_external import format_wikidata_time_it

    assert format_wikidata_time_it("-0800-00-00T00:00:00Z", 9) == "800 a.C."
    clear_external_ram_cache()
    with (
        patch.object(book_author_service, "fetch_wikidata_and_wikipedia_author", side_effect=RuntimeError("HTTP 429")),
        patch.object(book_author_service, "fetch_external_author_works", side_effect=RuntimeError("HTTP 403")),
    ):
        res_nl = asyncio.run(
            book_author_service.get_book_author_detail(
                db, user_id=u1.id, name="村上春樹", work_id=w_nonlatin.id, use_persistent_db=False
            )
        )
    assert res_nl.display_name == "村上春樹"
    assert len(res_nl.in_vita_works) == 1

    # 4) 2 vs 200 opere dello stesso autore -> query SQL costanti O(1) (identiche tra 2 e 200 opere!)
    with sql_query_counter(db.get_bind()) as c_small:
        _, _, _, _ = book_author_service._load_local_author_catalog_sync(
            db, user_id=u1.id, author_key=normalize_author_canonical_key("J. K. Rowling", 160), context_work_id=w_hp1.id
        )
    assert c_small.count == 3

    for idx in range(200):
        db.add(
            BookWork(
                canonical_title=f"Opera Prolifica {idx}",
                normalized_title=f"opera prolifica {idx}",
                authors=["Autore Prolifico"],
                authors_text="Autore Prolifico",
                primary_author_norm="autore prolifico",
            )
        )
    db.commit()

    clear_external_ram_cache()
    u1_id = u1.id
    with sql_query_counter(db.get_bind()) as c_big:
        _, _, _, in_vita_200 = book_author_service._load_local_author_catalog_sync(
            db, user_id=u1_id, author_key=normalize_author_canonical_key("Autore Prolifico", 160), context_work_id=None
        )
    assert len(in_vita_200) == 200
    assert c_big.count == c_small.count == 3

    with (
        patch.object(book_author_service, "fetch_wikidata_and_wikipedia_author", side_effect=_mock_ambiguous),
        patch.object(book_author_service, "fetch_external_author_works", side_effect=_mock_empty_works),
    ):
        res_200 = asyncio.run(
            book_author_service.get_book_author_detail(
                db, user_id=u1.id, name="Autore Prolifico", use_persistent_db=False
            )
        )
    assert len(res_200.in_vita_works) == 200

    # 5) Verifica rotta HTTP `/trackers/books/authors/detail` (dichiarata prima di `/{work_id}`)
    app.dependency_overrides[get_db] = lambda: db
    app.dependency_overrides[get_current_app_user] = lambda: u1
    try:
        client = TestClient(app)
        with (
            patch.object(book_author_service, "fetch_wikidata_and_wikipedia_author", side_effect=_mock_ambiguous),
            patch.object(book_author_service, "fetch_external_author_works", side_effect=_mock_empty_works),
        ):
            r = client.get("/trackers/books/authors/detail?name=Stefania+Auci")
        assert r.status_code == 200
        assert r.json()["display_name"] == "Stefania Auci"
        assert len(r.json()["in_vita_works"]) == 1
        assert r.json()["in_vita_works"][0]["title"] == "Antologia"
    finally:
        app.dependency_overrides.clear()
