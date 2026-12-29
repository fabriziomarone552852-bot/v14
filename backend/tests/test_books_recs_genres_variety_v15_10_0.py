"""
Test Parte 1 Punti 2 e 3:
- Varietà su 6 posti (max 2 saga, max 3 autore, resto genere + riempimento se una categoria non basta)
- Generi in comune: libro con 1, 2, 3 e 5 generi; ordine 3-2-1; stesso genere in due lingue contato 1 sola volta;
  zero match per parti di parola; generi sconosciuti preservati; solo generi generici; parità (`to_read` ->
  specificità -> ordine stabile); candidati insufficienti; 3 vs 25 libri con stesse query SQL O(1);
  massimo 2 chiamate esterne per fonte per apertura non in cache; motivo `"Generi in comune: ..."` max 3 nomi.
- Big Book: deduplica parentesi finali di serie (`House of Shadows` vs `House of Shadows (Medieval Murderers Group 3)`),
  senza mai unire titoli davvero diversi.
"""
from __future__ import annotations

import asyncio
from decimal import Decimal
from typing import Any, Dict, List
from unittest.mock import patch

import httpx
from pydantic import SecretStr
from types import SimpleNamespace
from sqlalchemy import create_engine
from sqlalchemy.orm import Session, sessionmaker
from sqlalchemy.pool import StaticPool

from backend.core.database import Base
from backend.core.models import import_all_models
from backend.domains.trackers import book_bigbook_recs_provider as bb_mod
from backend.domains.trackers import book_providers, book_recs_service
from backend.domains.trackers.book_bigbook_recs_provider import (
    BigBookOnDemandRecommendationProvider,
    strip_trailing_series_parentheses,
)
from backend.domains.trackers.book_genre_taxonomy import parse_book_genres
from backend.domains.trackers.book_models import UserBookTracking
from backend.domains.trackers.book_recs_provider_base import BookRecommendationContext
from backend.domains.trackers.book_saga_models import BookSaga, BookWorkSaga
from backend.domains.trackers.book_work_models import BookWork
from backend.domains.users.models import User
from backend.tests.sql_query_counter import count_sql_queries

import_all_models()


def _make_sqlite_db():
    engine = create_engine("sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool)
    Base.metadata.create_all(bind=engine)
    return engine, sessionmaker(autocommit=False, autoflush=False, bind=engine)


def _add_work(db: Session, title: str, author: str, genres: str | None) -> BookWork:
    w = BookWork(
        canonical_title=title,
        normalized_title=title.lower(),
        authors=[author],
        authors_text=author,
        primary_author_norm=author.lower(),
        genres=genres,
    )
    db.add(w)
    db.flush()
    return w


def test_genre_taxonomy_exact_multilingual_no_substring_generic_and_unknown():
    # Stesso genere in due lingue -> contato UNA sola volta!
    p = parse_book_genres("Giallo, Mystery, Detective, Historical Fiction, Storico, Narrativa, Fiction, Libri")
    assert p.specific_keys == frozenset({"giallo", "romanzo_storico"})
    assert p.generic_keys == frozenset({"narrativa", "libri"})

    # Mai corrispondenze per parti di parola ("cartografia" NON deve diventare "arte", "storiografia" != "storia"/"romanzo_storico")
    p_sub = parse_book_genres("Cartografia, Storiografia, Steampunk Vittoriano")
    assert "arte" not in p_sub.specific_keys
    assert "storia" not in p_sub.specific_keys and "romanzo_storico" not in p_sub.specific_keys
    assert p_sub.specific_keys == frozenset({"cartografia", "storiografia", "steampunk vittoriano"})
    assert p_sub.labels_by_key["steampunk vittoriano"] == "Steampunk Vittoriano"


def test_variety_quotas_on_6_slots_and_fill_when_category_short():
    engine, SL = _make_sqlite_db()
    with SL() as db:
        db.add(User(id=1, username="u1", email="u1@ex.it", password_hash="h", is_superuser=False))
        w_open = _add_work(db, "Vol 1", "Autore A", "Giallo, Storico")
        saga = BookSaga(name="Saga Lunghezza", normalized_name="saga lunghezza")
        db.add(saga)
        db.flush()
        db.add(BookWorkSaga(saga_id=saga.id, work_id=w_open.id, position=Decimal("1.00")))

        # 4 altri volumi saga, 4 altri libri stesso autore, 4 libri genere simile
        for pos in (2, 3, 4, 5):
            ws = _add_work(db, f"Vol {pos}", "Autore A", "Giallo, Storico")
            db.add(BookWorkSaga(saga_id=saga.id, work_id=ws.id, position=Decimal(str(pos))))
        for i in range(4):
            _add_work(db, f"Autore Libro {i}", "Autore A", "Saggio")
        for i in range(4):
            _add_work(db, f"Genere Libro {i}", f"Altro {i}", "Giallo, Storico")
        db.commit()

        # Su 6 posti: esattamente max 2 saga, max 3 autore, 1 genere (ordine saga -> autore -> genere)
        res6 = asyncio.run(
            book_recs_service.get_work_recommendations_default(
                db, user_id=1, work_id=w_open.id, limit=6, include_external=False
            )
        )
        codes = [r.reason_code for r in res6.recommendations]
        assert codes == ["next_in_saga", "next_in_saga", "same_author", "same_author", "same_author", "similar_genre"]

        # Caso categoria insufficiente: 0 saga, 5 autore, 0 genere -> riempie fino a 5 con autore!
        w_only_auth = _add_work(db, "Solo Autore Base", "Autore Solo", None)
        for i in range(5):
            _add_work(db, f"Solo Autore {i}", "Autore Solo", None)
        db.commit()
        res_fill = asyncio.run(
            book_recs_service.get_work_recommendations_default(
                db, user_id=1, work_id=w_only_auth.id, limit=6, include_external=False
            )
        )
        assert len(res_fill.recommendations) == 5
        assert all(r.reason_code == "same_author" for r in res_fill.recommendations)
    engine.dispose()


def test_genres_1_2_3_5_order_3_2_1_multilingual_generic_tiebreak_and_stable_order():
    engine, SL = _make_sqlite_db()
    with SL() as db:
        db.add(User(id=1, username="u1", email="u1@ex.it", password_hash="h", is_superuser=False))
        # Libro con 3 generi specifici + 1 generico (Narrativa non deve contare!)
        w_3 = _add_work(db, "Libro 3 Generi", "Autore Open", "Giallo, Storico, Filosofia, Narrativa")
        w_all3 = _add_work(db, "Match 3 (EN)", "Aut 1", "Mystery, Historical Fiction, Philosophy, Sci-Fi")
        w_2_plain = _add_work(db, "Match 2 Normale", "Aut 2", "Giallo, Storico, Narrativa")
        w_2_toread = _add_work(db, "Match 2 ToRead", "Aut 3", "Storico, Filosofia")
        w_1_specific = _add_work(db, "Match 1 Specifico (Filosofia)", "Aut 4", "Filosofia")
        w_1_less_spec = _add_work(db, "Match 1 Meno Specifico (Storico)", "Aut 5", "Storico")
        w_generic_only = _add_work(db, "Solo Generico Narrativa", "Aut 6", "Fiction, Libri")
        db.add(UserBookTracking(user_id=1, book_id=None, work_id=w_2_toread.id, status="to_read"))
        db.commit()

        # Esegui due volte per verificare stabilità deterministica dell'ordine
        r_run1 = asyncio.run(
            book_recs_service.get_work_recommendations_default(db, user_id=1, work_id=w_3.id, limit=10, include_external=False)
        )
        r_run2 = asyncio.run(
            book_recs_service.get_work_recommendations_default(db, user_id=1, work_id=w_3.id, limit=10, include_external=False)
        )
        ids1 = [r.open_work_id for r in r_run1.recommendations]
        ids2 = [r.open_work_id for r in r_run2.recommendations]
        assert ids1 == ids2
        assert ids1 == [
            w_all3.id,          # 3 generi in comune (anche se in inglese e con extra Sci-Fi!)
            w_2_toread.id,      # 2 generi + to_read in libreria prima!
            w_2_plain.id,       # 2 generi non in libreria
            w_1_specific.id,    # 1 genere più specifico (Filosofia peso 90 > Storico peso 80)
            w_1_less_spec.id,   # 1 genere meno specifico
            w_generic_only.id,  # solo generico -> in coda come fallback!
        ]
        assert r_run1.recommendations[0].reason_label == "Generi in comune: Filosofia, Giallo, Romanzo storico"
        assert r_run1.recommendations[1].reason_label == "Generi in comune: Filosofia, Romanzo storico"
        assert r_run1.recommendations[5].reason_label == "Generi in comune: Narrativa"

        # Libro con 5 generi: max 3 nomi nel motivo + ordine decrescente 5 -> 3 -> 1
        w_5 = _add_work(db, "Libro 5 Generi", "Aut5 Open", "Giallo, Storico, Filosofia, Distopia, Fantascienza")
        w_5_hit = _add_work(db, "Match 5", "Aut5 B", "Mystery, History, Philosophy, Dystopian, Science Fiction")
        db.commit()
        r5 = asyncio.run(
            book_recs_service.get_work_recommendations_default(db, user_id=1, work_id=w_5.id, limit=6, include_external=False)
        )
        assert r5.recommendations[0].open_work_id == w_5_hit.id
        # Massimo 3 nomi elencati nel motivo!
        names_part = r5.recommendations[0].reason_label.split("Generi in comune: ")[1]
        assert len([n.strip() for n in names_part.split(",")]) == 3

        # Libro con 1 genere e libro con 2 generi e libro con SOLO generi generici
        w_1g = _add_work(db, "Libro 1G", "Aut1G", "Cucina")
        w_1g_hit = _add_work(db, "Ricette", "Aut1G2", "Cooking")
        w_2g = _add_work(db, "Libro 2G", "Aut2G", "Horror, Poesia")
        w_2g_hit = _add_work(db, "Gotico Versi", "Aut2G2", "Gothic, Poetry")
        w_only_gen = _add_work(db, "Solo Narrativa Open", "AutGen", "Narrativa, Libri")
        db.commit()

        assert asyncio.run(book_recs_service.get_work_recommendations_default(db, user_id=1, work_id=w_1g.id, include_external=False)).recommendations[0].open_work_id == w_1g_hit.id
        assert asyncio.run(book_recs_service.get_work_recommendations_default(db, user_id=1, work_id=w_2g.id, include_external=False)).recommendations[0].open_work_id == w_2g_hit.id
        r_gen = asyncio.run(book_recs_service.get_work_recommendations_default(db, user_id=1, work_id=w_only_gen.id, include_external=False))
        assert any(r.open_work_id == w_generic_only.id for r in r_gen.recommendations)
    engine.dispose()


def test_o1_queries_3_vs_25_and_max_2_external_calls_per_source():
    def _seed(n: int):
        eng, SL = _make_sqlite_db()
        with SL() as db:
            db.add(User(id=1, username="u1", email="u1@ex.it", password_hash="h", is_superuser=False))
            w0 = _add_work(db, "Base", "Aut Base", "Giallo, Storico, Filosofia, Distopia, Fantascienza")
            for i in range(n):
                _add_work(db, f"Cand {i}", f"Aut {i}", "Giallo, Storico")
            db.commit()
            return eng, SL, w0.id

    e3, sl3, id3 = _seed(3)
    e25, sl25, id25 = _seed(25)
    try:
        with count_sql_queries(e3) as c3, sl3() as d3:
            asyncio.run(book_recs_service.get_work_recommendations_default(d3, user_id=1, work_id=id3, include_external=False))
        with count_sql_queries(e25) as c25, sl25() as d25:
            asyncio.run(book_recs_service.get_work_recommendations_default(d25, user_id=1, work_id=id25, include_external=False))
        assert c3.count == c25.count == 6

        # Verifica MASSIMO 2 chiamate esterne per fonte (anche con libro a 5 generi!)
        book_providers.reset_provider_state_for_tests()
        calls_by_host: Dict[str, int] = {"apple": 0, "google": 0, "ol": 0}

        class _MockResp:
            status_code = 200
            headers = httpx.Headers({})
            def json(self) -> Any:
                return {"results": [], "items": [], "docs": []}
            def raise_for_status(self) -> None:
                return None

        async def _count_get(self: httpx.AsyncClient, url: str, *args: Any, **kwargs: Any):
            if "itunes.apple.com" in url:
                calls_by_host["apple"] += 1
            elif "googleapis.com" in url:
                calls_by_host["google"] += 1
            elif "openlibrary.org" in url:
                calls_by_host["ol"] += 1
            return _MockResp()

        async def _run_ext():
            _ = book_providers._get_shared_http_client()
            with sl3() as d3, patch.object(httpx.AsyncClient, "get", new=_count_get):
                await book_recs_service.get_work_recommendations_default(
                    d3, user_id=1, work_id=id3, limit=6, include_external=True, use_persistent_db=False
                )
            await book_providers.shutdown_book_providers()

        asyncio.run(_run_ext())
        assert calls_by_host["apple"] <= 2
        assert calls_by_host["google"] <= 2
        assert calls_by_host["ol"] <= 2
    finally:
        e3.dispose()
        e25.dispose()


def test_bigbook_strips_trailing_series_parentheses_without_merging_different_titles():
    assert strip_trailing_series_parentheses("House of Shadows (Medieval Murderers Group 3)") == "House of Shadows"
    assert strip_trailing_series_parentheses("The Name of the Rose (Book 1)") == "The Name of the Rose"
    assert strip_trailing_series_parentheses("Dune Messiah") == "Dune Messiah"
    assert strip_trailing_series_parentheses("1984 (Saggio critico)") == "1984 (Saggio critico)"

    engine, SL = _make_sqlite_db()
    with SL() as db:
        db.add(User(id=1, username="u1", email="u1@ex.it", password_hash="h", is_superuser=False))
        w = _add_work(db, "Il nome della rosa", "Umberto Eco", "Storico")
        w.big_book_id = 13110934
        db.commit()
        wid = w.id

    class _BBResp:
        status_code = 200
        def json(self):
            return {
                "similar_books": [
                    {"id": 1001, "title": "House of shadows"},
                    {"id": 1002, "title": "House of Shadows (Medieval Murderers Group 3)"},
                    {"id": 1003, "title": "House of Shadows: Sequel"},
                    {"id": 1004, "title": "An unholy alliance"},
                ]
            }

    async def _mock_bb(self, url, *args, **kwargs):
        return _BBResp()

    fake_settings = SimpleNamespace(big_book_api_key=SecretStr("TEST_KEY"), google_books_api_key=None)
    with SL() as db, patch.object(bb_mod, "get_settings", return_value=fake_settings), patch.object(
        httpx.AsyncClient, "get", new=_mock_bb
    ):
        prov = BigBookOnDemandRecommendationProvider(min_interval_seconds=0.0)
        res = asyncio.run(prov.recommend(BookRecommendationContext(user_id=1, work_id=wid, include_external=False, db=db)))
        titles = [r.title for r in res.recommendations]
        # `House of shadows` e `House of Shadows (Medieval Murderers Group 3)` -> 1 sola voce!
        # `House of Shadows: Sequel` e `An unholy alliance` -> restano separati!
        assert titles == ["House of shadows", "House of Shadows: Sequel", "An unholy alliance"]
    engine.dispose()
