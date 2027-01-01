"""
Test dedicati Blocco 7B-4-BIS (Ultime correzioni prima del 7C):
- Punto 2: zero eccezioni hardcoded per singole saghe/libri/autori + date future segnaposto ("2030-01-01" -> In uscita senza anno).
- Punto 3: estrazione titoli con prefisso collana ("Percy Jackson - 1. Il ladro di fulmini"), regola "saga sorella" sicura
  ("Il seggio vacante" di J. K. Rowling NON si collega a Harry Potter; autore multi-saga non incrocia saghe; boxset/fumetti esclusi).
- Punto 4: volume aperto sempre riconosciuto nella Saga (anche "Ediz. a colori", "(illustrata)", sottotitoli, titolo originale)
  ed elenco Saga identico da qualunque volume lo si apra.
- Punto 5: my_rating su /summary calcolato esattamente come i Film (media aritmetica dei soli voti > 0, immune a NULLS FIRST,
  aggiornato subito a None quando si toglie il voto).
- Punto 6: cofanetti/trilogie e fumetti separati in gruppi dedicati e declassati; pagine fuori scala (1831 vs 400)
  declassate nella proposta senza modificare il dato.
"""
from __future__ import annotations

import asyncio
from datetime import date, datetime, timezone
from pathlib import Path
from typing import Any, Dict, List

import pytest
from sqlalchemy import select

from backend.domains.users.models import User
from backend.domains.trackers.book_enrichment_types import (
    compute_outlier_page_indices,
    extract_title_lookup_variants,
    is_boxset_or_collection_title,
    is_comic_or_adaptation_title,
)
from backend.domains.trackers.book_logs_write_service import (
    complete_book_read_sync,
    delete_book_log_sync,
    update_book_log_sync,
)
from backend.domains.trackers.book_models import (
    BookEdition,
    BookSaga,
    BookWork,
    BookWorkSaga,
    UserBookTracking,
)
from backend.domains.trackers.book_progress_schemas import (
    BookLogUpdateRequest,
    BookReadCompleteRequest,
)
from backend.domains.trackers.book_saga_auto_link_service import (
    _try_match_sibling_known_saga,
    auto_link_book_saga_if_needed,
)
from backend.domains.trackers.book_saga_full_rules import classify_future_date
from backend.domains.trackers.book_saga_full_service import get_full_sagas_for_book
from backend.domains.trackers.book_schemas import BookSearchResult
from backend.domains.trackers.book_search_grouping import build_visual_groups_payload
from backend.domains.trackers.book_summary_service import get_user_book_summary_item_sync
from backend.domains.trackers.book_text_utils import normalize_book_text


def _create_user(db, username: str) -> User:
    u = User(
        username=username,
        email=f"{username}@example.invalid",
        password_hash="x",
    )
    db.add(u)
    db.commit()
    db.refresh(u)
    return u


def _create_work_and_tracking(
    db,
    user_id: int,
    *,
    title: str,
    author: str,
    original_title: str | None = None,
    status: str = "to_read",
    page_count: int = 320,
    isbn_13: str | None = None,
) -> tuple[BookWork, BookEdition, UserBookTracking]:
    work = BookWork(
        canonical_title=title,
        original_title=original_title,
        normalized_title=normalize_book_text(title),
        authors=[author],
        authors_text=author,
        primary_author_norm=normalize_book_text(author),
        genres="Fantasy",
        first_published_year=1999,
    )
    db.add(work)
    db.flush()
    ed = BookEdition(
        work_id=work.id,
        title=title,
        format="paper",
        language="it",
        page_count=page_count,
        isbn_13=isbn_13,
        cover_url=f"https://example.invalid/cover-{work.id}.jpg",
        cover_source="apple_books",
        source="apple_books",
    )
    db.add(ed)
    db.flush()
    tr = UserBookTracking(
        user_id=user_id,
        work_id=work.id,
        edition_id=ed.id,
        status=status,
        preferred_format="paper",
    )
    db.add(tr)
    db.commit()
    db.refresh(work)
    db.refresh(ed)
    db.refresh(tr)
    return work, ed, tr


def test_point2_no_hardcoded_per_saga_exceptions_in_saga_modules():
    """Nessuna eccezione per singole saghe, libri o QID nei file di produzione delle saghe."""
    trackers_dir = Path("backend/domains/trackers")
    forbidden_tokens = (
        "Q12168238",
        "cimitero dei libri dimenticati",
        "arancini di",
        "morte in mare aperto",
        "world of ice",
        "lands of ice",
        "fire & blood",
        "fuoco e sangue",
        "arms of the kraken",
        "path of the dragon",
        "blood of the dragon",
    )
    for path in sorted(trackers_dir.glob("book_saga_*.py")):
        text = path.read_text(encoding="utf-8").casefold()
        for tok in forbidden_tokens:
            assert tok.casefold() not in text, f"Eccezione vietata '{tok}' trovata in {path}"


def test_point2_placeholder_future_dates_classified_without_fake_year():
    today = date(2027, 1, 1)
    # 2030-01-01 -> segnaposto: in uscita senza anno mostrato
    has_fut, is_ph = classify_future_date("2030-01-01", 2030, today)
    assert has_fut is True
    assert is_ph is True

    # 2035 senza giorno -> segnaposto
    has_fut2, is_ph2 = classify_future_date(None, 2035, today)
    assert has_fut2 is True
    assert is_ph2 is True

    # Data esatta vicina nel futuro -> in uscita con anno reale
    has_fut3, is_ph3 = classify_future_date("2028-05-15", 2028, today)
    assert has_fut3 is True
    assert is_ph3 is False

    # Data passata -> non in uscita
    has_fut4, is_ph4 = classify_future_date("2024-10-01", 2024, today)
    assert has_fut4 is False
    assert is_ph4 is False


def test_point3_title_variants_and_sibling_saga_never_links_by_author_alone(
    sqlite_isolated_session, monkeypatch
):
    db = sqlite_isolated_session
    user = _create_user(db, "u_sibling_7b4bis")

    # 1) Estrazione varianti da prefissi collana ("Percy Jackson - 1. Il ladro di fulmini")
    variants = extract_title_lookup_variants(
        "Percy Jackson e gli Dei dell'Olimpo - 1. Il ladro di fulmini", None
    )
    assert "Il ladro di fulmini" in variants
    assert is_boxset_or_collection_title("Il problema dei tre corpi - Trilogia") is True
    assert is_comic_or_adaptation_title(
        "Percy Jackson e gli Dei dell'Olimpo - Il ladro di fulmini. Il romanzo a fumetti"
    ) is True

    # 2) Setup: utente ha Harry Potter 1 collegato a saga "Harry Potter"
    hp1, _, _ = _create_work_and_tracking(
        db, user.id, title="Harry Potter e la pietra filosofale", author="J. K. Rowling"
    )
    hp_saga = BookSaga(name="Harry Potter", normalized_name="harry potter")
    db.add(hp_saga)
    db.flush()
    db.add(BookWorkSaga(work_id=hp1.id, saga_id=hp_saga.id, position="1"))

    # Aggiunge "Il seggio vacante" (stesso autore, FUORI dalla saga!)
    casual, _, _ = _create_work_and_tracking(
        db, user.id, title="Il seggio vacante", original_title="The Casual Vacancy", author="J. K. Rowling"
    )
    # Aggiunge "Harry Potter e il prigioniero di Azkaban. Ediz. a colori" (DENTRO la saga!)
    azkaban, _, _ = _create_work_and_tracking(
        db,
        user.id,
        title="Harry Potter e il prigioniero di Azkaban. Ediz. a colori",
        original_title="Harry Potter and the Prisoner of Azkaban",
        author="J. K. Rowling",
    )

    # Setup autore multi-saga: Brandon Sanderson con Mistborn e Folgoluce
    mist1, _, _ = _create_work_and_tracking(
        db, user.id, title="L'ultimo impero", original_title="The Final Empire", author="Brandon Sanderson"
    )
    folgo1, _, _ = _create_work_and_tracking(
        db, user.id, title="La via dei re", original_title="The Way of Kings", author="Brandon Sanderson"
    )
    mist_saga = BookSaga(name="Mistborn", normalized_name="mistborn")
    folgo_saga = BookSaga(name="Le cronache della Folgoluce", normalized_name="le cronache della folgoluce")
    db.add_all([mist_saga, folgo_saga])
    db.flush()
    db.add_all([
        BookWorkSaga(work_id=mist1.id, saga_id=mist_saga.id, position="1"),
        BookWorkSaga(work_id=folgo1.id, saga_id=folgo_saga.id, position="1"),
    ])
    mist2, _, _ = _create_work_and_tracking(
        db, user.id, title="Il pozzo dell'ascensione", original_title="The Well of Ascension", author="Brandon Sanderson"
    )
    db.commit()

    # Mock Wikidata solo per verificare la logica pura della saga sorella
    async def _fake_wd_payload(*, title, original_title=None, authors=None, **kwargs):
        low = (title or "").casefold()
        if "pietra filosofale" in low:
            return {"found": True, "saga_qid": "Q8337", "saga_name": "Harry Potter", "order_consistent": True}
        if "ultimo impero" in low:
            return {"found": True, "saga_qid": "Q268100", "saga_name": "Mistborn", "order_consistent": True}
        if "via dei re" in low:
            return {"found": True, "saga_qid": "Q7766706", "saga_name": "Le cronache della Folgoluce", "order_consistent": True}
        return {"found": False}

    async def _fake_wd_vols(saga_qid: str, **kwargs):
        if saga_qid == "Q8337":
            return (
                [
                    {"qid": "Q1", "it_label": "Harry Potter e la pietra filosofale", "en_label": "Harry Potter and the Philosopher's Stone", "ord": 1.0, "pub_year": 1997, "authors": ["J. K. Rowling"]},
                    {"qid": "Q3", "it_label": "Harry Potter e il prigioniero di Azkaban", "en_label": "Harry Potter and the Prisoner of Azkaban", "ord": 3.0, "pub_year": 1999, "authors": ["J. K. Rowling"]},
                ],
                False,
            )
        if saga_qid == "Q268100":
            return (
                [
                    {"qid": "QM1", "it_label": "L'ultimo impero", "en_label": "The Final Empire", "ord": 1.0, "pub_year": 2006, "authors": ["Brandon Sanderson"]},
                    {"qid": "QM2", "it_label": "Il pozzo dell'ascensione", "en_label": "The Well of Ascension", "ord": 2.0, "pub_year": 2007, "authors": ["Brandon Sanderson"]},
                ],
                False,
            )
        if saga_qid == "Q7766706":
            return (
                [
                    {"qid": "QF1", "it_label": "La via dei re", "en_label": "The Way of Kings", "ord": 1.0, "pub_year": 2010, "authors": ["Brandon Sanderson"]},
                    {"qid": "QF2", "it_label": "Parole di luce", "en_label": "Words of Radiance", "ord": 2.0, "pub_year": 2014, "authors": ["Brandon Sanderson"]},
                ],
                False,
            )
        return ([], False)

    monkeypatch.setattr(
        "backend.domains.trackers.book_saga_auto_link_service.fetch_or_cached_wikidata_saga_payload",
        _fake_wd_payload,
    )
    monkeypatch.setattr(
        "backend.domains.trackers.book_saga_full_helpers.fetch_wikidata_saga_volumes_raw",
        _fake_wd_vols,
    )

    # A) "Il seggio vacante" (J. K. Rowling) NON deve collegarsi a Harry Potter!
    sib_casual = asyncio.run(
        _try_match_sibling_known_saga(
            {
                "work_id": casual.id,
                "title": casual.canonical_title,
                "original_title": casual.original_title,
                "authors": ["J. K. Rowling"],
            },
            db=db,
            use_persistent_db=False,
        )
    )
    assert sib_casual is None

    # B) "Harry Potter e il prigioniero di Azkaban. Ediz. a colori" DEVE collegarsi a Harry Potter con posizione "3"
    sib_azkaban = asyncio.run(
        _try_match_sibling_known_saga(
            {
                "work_id": azkaban.id,
                "title": azkaban.canonical_title,
                "original_title": azkaban.original_title,
                "authors": ["J. K. Rowling"],
            },
            db=db,
            use_persistent_db=False,
        )
    )
    assert sib_azkaban is not None
    assert sib_azkaban["saga_name"] == "Harry Potter"
    assert sib_azkaban["position"] == "3"

    # C) Autore multi-saga: "Il pozzo dell'ascensione" si collega SOLO a Mistborn (mai a Folgoluce)
    sib_mist2 = asyncio.run(
        _try_match_sibling_known_saga(
            {
                "work_id": mist2.id,
                "title": mist2.canonical_title,
                "original_title": mist2.original_title,
                "authors": ["Brandon Sanderson"],
            },
            db=db,
            use_persistent_db=False,
        )
    )
    assert sib_mist2 is not None
    assert sib_mist2["saga_name"] == "Mistborn"
    assert sib_mist2["position"] == "2"

    # D) Cofanetto/trilogia non viene auto-collegato
    boxset, _, _ = _create_work_and_tracking(
        db, user.id, title="Il problema dei tre corpi - Trilogia", author="Cixin Liu"
    )
    res_box = asyncio.run(auto_link_book_saga_if_needed(work_id=boxset.id, force=True, db=db, use_persistent_db=False))
    assert res_box is None


def test_point4_open_book_checkmark_and_identical_saga_list_from_any_volume(
    sqlite_isolated_session, monkeypatch
):
    db = sqlite_isolated_session
    user = _create_user(db, "u_saga_identical_7b4bis")

    hp1, _, _ = _create_work_and_tracking(
        db, user.id, title="Harry Potter e la pietra filosofale", author="J. K. Rowling", status="read"
    )
    hp2, _, _ = _create_work_and_tracking(
        db, user.id, title="Harry Potter and the Chamber of Secrets (Illustrata)", author="J. K. Rowling", status="reading"
    )
    hp3, _, _ = _create_work_and_tracking(
        db,
        user.id,
        title="Harry Potter e il prigioniero di Azkaban. Ediz. a colori",
        author="J. K. Rowling",
        status="read",
    )
    hp_saga = BookSaga(name="Harry Potter", normalized_name="harry potter")
    db.add(hp_saga)
    db.flush()
    db.add_all([
        BookWorkSaga(work_id=hp1.id, saga_id=hp_saga.id, position="1"),
        BookWorkSaga(work_id=hp2.id, saga_id=hp_saga.id, position="2"),
        BookWorkSaga(work_id=hp3.id, saga_id=hp_saga.id, position="3"),
    ])
    db.commit()

    async def _fake_wd_payload(*, title, **kwargs):
        return {
            "found": True,
            "saga_qid": "Q8337",
            "saga_name": "Harry Potter",
            "aliases": ["Harry Potter"],
            "source_url": "https://www.wikidata.org/wiki/Q8337",
            "order_consistent": True,
        }

    async def _fake_wd_vols(saga_qid: str, **kwargs):
        return (
            [
                {"qid": "Q1", "it_label": "Harry Potter e la pietra filosofale", "en_label": "Harry Potter and the Philosopher's Stone", "ord": 1.0, "pub_year": 1997, "authors": ["J. K. Rowling"]},
                {"qid": "Q2", "it_label": "Harry Potter e la camera dei segreti", "en_label": "Harry Potter and the Chamber of Secrets", "ord": 2.0, "pub_year": 1998, "authors": ["J. K. Rowling"]},
                {"qid": "Q3", "it_label": "Harry Potter e il prigioniero di Azkaban", "en_label": "Harry Potter and the Prisoner of Azkaban", "ord": 3.0, "pub_year": 1999, "authors": ["J. K. Rowling"]},
                {"qid": "Q4", "it_label": "Harry Potter e il calice di fuoco", "en_label": "Harry Potter and the Goblet of Fire", "ord": 4.0, "pub_year": 2000, "authors": ["J. K. Rowling"]},
            ],
            False,
        )

    async def _fake_batch_covers(saga_name, author_hint, **kwargs):
        return [
            {"title": "Harry Potter e il calice di fuoco", "authors": ["J. K. Rowling"], "cover_url": "https://example.invalid/hp4.jpg", "cover_source": "apple_books", "language": "it", "source": "apple_books"}
        ]

    from sqlalchemy.orm import sessionmaker

    TestSession = sessionmaker(bind=db.get_bind(), autoflush=False, autocommit=False)
    monkeypatch.setattr("backend.domains.trackers.book_saga_full_db.SessionLocal", TestSession)
    monkeypatch.setattr("backend.domains.trackers.book_saga_full_service.fetch_or_cached_wikidata_saga_payload", _fake_wd_payload)
    monkeypatch.setattr("backend.domains.trackers.book_saga_full_service.fetch_wikidata_saga_volumes_raw", _fake_wd_vols)
    monkeypatch.setattr("backend.domains.trackers.book_saga_full_service.fetch_batch_saga_covers_it", _fake_batch_covers)

    res_from_1 = asyncio.run(get_full_sagas_for_book(user_id=user.id, work_id=hp1.id))
    res_from_3 = asyncio.run(get_full_sagas_for_book(user_id=user.id, work_id=hp3.id))

    assert len(res_from_1.sagas) == 1 and len(res_from_3.sagas) == 1
    s1, s3 = res_from_1.sagas[0], res_from_3.sagas[0]

    # Elenco identico (stessi titoli, posizioni, copertine, in_user_library, stati)
    sig1 = [(v.title, v.position, v.cover_url, v.in_user_library, v.user_status) for v in s1.volumes]
    sig3 = [(v.title, v.position, v.cover_url, v.in_user_library, v.user_status) for v in s3.volumes]
    assert sig1 == sig3

    # Da volume 3 ("Ediz. a colori"): volume 3 ha in_user_library=True, user_status="read" e is_current=True
    vol3 = next(v for v in s3.volumes if v.position == "3")
    assert vol3.in_user_library is True
    assert vol3.user_status == "read"
    assert vol3.is_current is True
    assert vol3.work_id == hp3.id

    # Volume 2 (titolo inglese + "(Illustrata)") riconosciuto anch'esso in libreria!
    vol2 = next(v for v in s3.volumes if v.position == "2")
    assert vol2.in_user_library is True
    assert vol2.user_status == "reading"
    assert vol2.work_id == hp2.id


def test_point5_summary_my_rating_matches_film_average_and_updates_immediately(
    sqlite_isolated_session,
):
    db = sqlite_isolated_session
    user = _create_user(db, "u_rating_7b4bis")
    work, _, _ = _create_work_and_tracking(db, user.id, title="Dune", author="Frank Herbert", status="to_read")

    # 1) Completato con recensione MA senza voto -> my_rating è None
    r1 = complete_book_read_sync(
        db,
        user_id=user.id,
        work_id=work.id,
        payload=BookReadCompleteRequest(
            finished_date_precision="day",
            finished_rome_date=date(2026, 6, 1),
            rating=None,
            notes="Capolavoro, voto dopo",
        ),
    )
    assert r1.summary_item is not None
    assert r1.summary_item.my_rating is None

    # 2) Rilettura con voto 8 -> media = 8.0 (quella senza voto non abbassa la media!)
    r2 = complete_book_read_sync(
        db,
        user_id=user.id,
        work_id=work.id,
        payload=BookReadCompleteRequest(
            as_reread=True,
            finished_date_precision="day",
            finished_rome_date=date(2026, 8, 1),
            rating=8.0,
        ),
    )
    assert r2.summary_item is not None
    assert r2.summary_item.my_rating == 8.0

    # 3) Terza lettura senza data (finished_rome_date=None) e senza voto:
    # prima della correzione, su PostgreSQL NULLS FIRST azzerava my_rating!
    r3 = complete_book_read_sync(
        db,
        user_id=user.id,
        work_id=work.id,
        payload=BookReadCompleteRequest(
            as_reread=True,
            finished_date_precision="unknown",
            rating=None,
        ),
    )
    assert r3.summary_item is not None
    assert r3.summary_item.my_rating == 8.0

    # 4) Aggiorno la terza lettura con voto 10 -> media esatta Film = (8 + 10) / 2 = 9.0
    r4 = update_book_log_sync(
        db,
        user_id=user.id,
        log_id=r3.log.id,
        payload=BookLogUpdateRequest(rating=10.0),
    )
    assert r4.summary_item is not None
    assert r4.summary_item.my_rating == 9.0

    # 5) Tolgo il voto dalla terza lettura e dalla seconda -> my_rating torna subito None
    update_book_log_sync(db, user_id=user.id, log_id=r3.log.id, payload=BookLogUpdateRequest(rating=None))
    r5 = update_book_log_sync(db, user_id=user.id, log_id=r2.log.id, payload=BookLogUpdateRequest(rating=None))
    assert r5.summary_item is not None
    assert r5.summary_item.my_rating is None
    assert get_user_book_summary_item_sync(db, user_id=user.id, work_id=work.id).my_rating is None


def test_point6_boxsets_separated_and_outlier_pages_demoted_without_altering_data():
    # A) "Il problema dei tre corpi" (singolo) vs "Il problema dei tre corpi - Trilogia" (cofanetto 1831 pag)
    single_a = BookSearchResult(
        source="apple_books",
        external_id="a1",
        title="Il problema dei tre corpi",
        authors=["Cixin Liu"],
        language="it",
        format="paper",
        page_count=392,
        publisher="Mondadori",
        isbn_13="9788804680604",
    )
    trilogy = BookSearchResult(
        source="google_books",
        external_id="g1",
        title="Il problema dei tre corpi - Trilogia",
        authors=["Cixin Liu"],
        language="it",
        format="ebook",
        page_count=1831,
        publisher="Mondadori",
        isbn_13="9788852095672",
    )
    comic = BookSearchResult(
        source="apple_books",
        external_id="a2",
        title="Percy Jackson e gli Dei dell'Olimpo - Il ladro di fulmini. Il romanzo a fumetti",
        authors=["Rick Riordan"],
        language="it",
        format="paper",
        page_count=128,
    )
    novel = BookSearchResult(
        source="apple_books",
        external_id="a3",
        title="Percy Jackson e gli Dei dell'Olimpo - 1. Il ladro di fulmini",
        authors=["Rick Riordan"],
        language="it",
        format="paper",
        page_count=384,
    )

    _, groups = build_visual_groups_payload([], [trilogy, single_a], {})
    assert len(groups) == 2
    assert any(":boxset" in str(g["group_key"]) for g in groups)

    _, groups_pj = build_visual_groups_payload([], [comic, novel], {})
    assert len(groups_pj) == 2
    assert any(":adaptation" in str(g["group_key"]) for g in groups_pj)

    # B) Pagine sospette (1831p) nello stesso gruppo di edizioni normali (412p, 408p):
    # viene declassata nella proposta MA il dato page_count=1831 non viene alterato!
    ed_outlier = BookSearchResult(
        source="google_books",
        external_id="g_out",
        title="Il problema dei tre corpi",
        authors=["Cixin Liu"],
        language="it",
        format="paper",
        page_count=1831,
        publisher="Mondadori",
        isbn_13="9788804680604",
    )
    ed_normal_1 = BookSearchResult(
        source="apple_books",
        external_id="a_norm1",
        title="Il problema dei tre corpi",
        authors=["Cixin Liu"],
        language="it",
        format="ebook",
        page_count=412,
        publisher="Mondadori",
    )
    ed_normal_2 = BookSearchResult(
        source="openlibrary",
        external_id="ol_norm2",
        title="Il problema dei tre corpi",
        authors=["Cixin Liu"],
        language="it",
        format="paper",
        page_count=408,
    )
    outliers = compute_outlier_page_indices([ed_outlier.page_count, ed_normal_1.page_count, ed_normal_2.page_count])
    assert 0 in outliers
    assert 1 not in outliers
    assert 2 not in outliers

    _, grouped = build_visual_groups_payload([], [ed_outlier, ed_normal_1, ed_normal_2], {})
    assert len(grouped) == 1
    first_item = grouped[0]["items"][0]
    first_pc = first_item.page_count if hasattr(first_item, "page_count") else first_item["page_count"]
    assert first_pc in (408, 412)
    # Dato originale preservato intatto
    outlier_kept = next(
        it for it in grouped[0]["items"]
        if (it.source if hasattr(it, "source") else it["source"]) == "google_books"
    )
    kept_pc = outlier_kept.page_count if hasattr(outlier_kept, "page_count") else outlier_kept["page_count"]
    assert kept_pc == 1831
