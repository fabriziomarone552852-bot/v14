"""
Test completi per:
- Parte 1 (correzioni al 4B: rimozione/riaggiunta, elimina tutto lo storico, proposta correzione sessione,
  eliminazione lettura ciclo corrente 3 casi, separazione Storia/Romanzo storico, ombrello Thriller e gialli,
  spareggio edizioni IT + ratings count)
- Blocco 4C-1 ("Ce l'ho" multi-formato, Saghe N:M con 1.5 / posizioni uguali / mancanti / abbandonati / permessi /
  query costanti 3 vs 25 saghe, Citazioni a cursore + daily + UTF-8/SQL_ASCII + Admin privacy + merge/revert).
"""
from __future__ import annotations

from contextlib import contextmanager
from datetime import date, datetime, timezone
from decimal import Decimal
import os
from typing import Iterator, List

from fastapi import HTTPException
from fastapi.testclient import TestClient
import pytest
from sqlalchemy import create_engine, event, select
from sqlalchemy.orm import Session, sessionmaker

import backend.main  # noqa: F401
from backend.core.database import Base, SessionLocal as PgSessionLocal
from backend.domains.admin.admin_media_privacy_service import list_admin_media_quotes_masked
from backend.domains.admin.books_admin_merge_service import merge_book_works
from backend.domains.admin.books_admin_revert_service import revert_merge_ledger_entry
from backend.domains.notifications.models import Interaction
from backend.domains.trackers.book_genre_taxonomy import extract_open_library_genres, parse_book_genres, score_shared_genres
from backend.domains.trackers.book_ingest_service import _ingest_book_work_sync
from backend.domains.trackers.book_logs_manage_service import delete_book_log_sync, preview_delete_book_log_sync
from backend.domains.trackers.book_logs_write_service import complete_book_read_sync
from backend.domains.trackers.book_models import BookQuote, UserBookLog, UserBookReadingSession, UserBookTracking
from backend.domains.trackers.book_ownership_service import delete_book_ownership_sync, upsert_book_ownership_sync
from backend.domains.trackers.book_progress_schemas import (
    BookProgressUpdateRequest,
    BookReadCompleteRequest,
    BookRestartOrRereadRequest,
    BookSessionUpdateRequest,
    BookTrackingPatchRequest,
)
from backend.domains.trackers.book_progress_service import update_book_progress_sync
from backend.domains.trackers.book_quotes_service import (
    create_book_quote_sync,
    delete_book_quote_sync,
    get_daily_book_quote_sync,
    list_book_quotes_cursor_sync,
    update_book_quote_sync,
)
from backend.domains.trackers.book_remove_service import preview_remove_book_sync, remove_book_from_library_sync
from backend.domains.trackers.book_saga_models import BookSaga, BookWorkSaga
from backend.domains.trackers.book_saga_service import (
    create_book_saga_sync,
    delete_book_saga_admin_sync,
    get_single_saga_summary_sync,
    get_user_sagas_summary_sync,
    link_work_to_saga_sync,
    preview_delete_book_saga_admin_sync,
    unlink_work_from_saga_admin_sync,
    update_book_saga_admin_sync,
)
from backend.domains.trackers.book_sessions_write_service import update_book_session_sync
from backend.domains.trackers.book_social_schemas import (
    BookOwnershipUpsertRequest,
    BookQuoteCreateRequest,
    BookQuoteUpdateRequest,
    BookSagaCreateRequest,
    BookSagaLinkWorkRequest,
    BookSagaUpdateRequest,
)
from backend.domains.trackers.book_state_service import patch_book_tracking_sync, start_reread_sync
from backend.domains.trackers.book_text_utils import extract_primary_author_norm, normalize_book_text
from backend.domains.trackers.book_vita_recs_external import ScoredGenreItem
from backend.domains.trackers.book_vita_recs_provider import _rank_genre_entries
from backend.domains.trackers.book_recs_provider_base import BookWorkRecommendationItem
from backend.domains.trackers.book_work_models import BookAbandonedAttempt, BookEdition, BookWork
from backend.domains.trackers.book_work_schemas import BookWorkAddRequest
from backend.domains.trackers.media_ownership_models import UserMediaOwnership
from backend.domains.categories.models import UserCategory
from backend.domains.trackers.models import MediaList, MediaListItem, TrackerReviewTag
from backend.domains.users.models import User


@pytest.fixture()
def db_session(monkeypatch: pytest.MonkeyPatch) -> Iterator[Session]:
    import backend.core.database as core_database
    import backend.domains.system_boot.guards as boot_guards
    from sqlalchemy.pool import StaticPool

    engine = create_engine("sqlite:///:memory:", connect_args={"check_same_thread": False}, poolclass=StaticPool)
    Base.metadata.create_all(engine)
    SessionLocal = sessionmaker(bind=engine)
    monkeypatch.setattr(core_database, "SessionLocal", SessionLocal)
    monkeypatch.setattr(boot_guards, "_cached_ready", True)
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()
        engine.dispose()


@contextmanager
def _count_queries(db: Session) -> Iterator[List[str]]:
    stmts: List[str] = []

    def _before(conn, cursor, statement, parameters, context, executemany):
        stmts.append(statement)

    event.listen(db.bind, "before_cursor_execute", _before)
    try:
        yield stmts
    finally:
        event.remove(db.bind, "before_cursor_execute", _before)


def _mk_user(db: Session, name: str, *, admin: bool = False) -> User:
    u = User(username=name, email=f"{name}@test.it", password_hash="x", is_superuser=admin)
    db.add(u); db.flush()
    return u


def _mk_work(db: Session, title: str, *, pages: int = 300, fmt: str = "paper") -> tuple[BookWork, BookEdition]:
    w = BookWork(
        canonical_title=title,
        normalized_title=normalize_book_text(title, 300),
        authors=["Autore Test"],
        authors_text="Autore Test",
        primary_author_norm=extract_primary_author_norm(["Autore Test"], 200),
    )
    db.add(w); db.flush()
    ed = BookEdition(work_id=w.id, title=title, format=fmt, page_count=pages, source="manual", language="it", is_default_italian=True)
    db.add(ed); db.flush()
    db.commit()
    return w, ed


def _track(db: Session, uid: int, wid: int, edid: int, status: str = "to_read") -> UserBookTracking:
    tr = UserBookTracking(user_id=uid, work_id=wid, edition_id=edid, preferred_format="paper", status=status)
    db.add(tr); db.commit()
    return tr


# ============================================================================
# PARTE 1: TUTTI I CASI (1-5)
# ============================================================================

def test_part1_remove_readd_new_cycle_and_previously_read_notice(db_session: Session):
    u = _mk_user(db_session, "readd_u")
    w, ed = _mk_work(db_session, "Libro Riaggiunto", pages=300)
    _track(db_session, u.id, w.id, ed.id, "to_read")
    now = datetime(2026, 10, 10, 10, 0, tzinfo=timezone.utc)

    # Ciclo 1: lettura completata
    complete_book_read_sync(db_session, user_id=u.id, work_id=w.id, payload=BookReadCompleteRequest(finished_rome_date=date(2026, 10, 1)), now_utc=now)
    # Ciclo 2: avvia rilettura con sessione aperta di 80 pag -> rimuovi dalla libreria SENZA purge
    start_reread_sync(db_session, user_id=u.id, work_id=w.id, payload=BookRestartOrRereadRequest(started_rome_date=date(2026, 10, 2)), now_utc=now)
    update_book_progress_sync(db_session, user_id=u.id, work_id=w.id, payload=BookProgressUpdateRequest(unit="pages", value=80, session_rome_date=date(2026, 10, 3)), now_utc=now)
    remove_book_from_library_sync(db_session, user_id=u.id, work_id=w.id, confirm=True, purge_history=False)

    # Riaggiungi il libro scegliendo `status='to_read'`:
    # - DEVE partire dal ciclo 3 (> 2!)
    # - DEVE segnalare "Hai già letto questo libro" SENZA decidere lo stato al posto dell'utente!
    readd_resp = _ingest_book_work_sync(
        db_session, u.id, BookWorkAddRequest(existing_work_id=w.id, status="to_read"), f"work:{w.id}", None, None
    )
    assert readd_resp.status == "to_read"
    assert readd_resp.current_cycle_number == 3
    assert readd_resp.previously_read is True and readd_resp.previous_reads_count == 1
    assert readd_resp.previously_read_notice == "Hai già letto questo libro"

    # Completa il nuovo ciclo 3: la vecchia sessione aperta del ciclo 2 (80p) NON entra nel residuo del ciclo 3 (300p esatte)!
    c3 = complete_book_read_sync(db_session, user_id=u.id, work_id=w.id, payload=BookReadCompleteRequest(finished_rome_date=date(2026, 10, 8)), now_utc=now)
    assert c3.log is not None and c3.log.cycle_number == 3 and c3.log.residual_pages == 300 and c3.log.has_reading_sessions is False


def test_part1_remove_with_optional_purge_history_preserves_lists_and_others(db_session: Session):
    u1 = _mk_user(db_session, "purge_u1")
    u2 = _mk_user(db_session, "purge_u2")
    w, ed = _mk_work(db_session, "Libro Purge", pages=200)
    _track(db_session, u1.id, w.id, ed.id, "to_read")
    _track(db_session, u2.id, w.id, ed.id, "to_read")
    now = datetime(2026, 10, 10, 10, 0, tzinfo=timezone.utc)

    # Dati di u1: sessione, lettura, commento su recensione, tag su recensione, citazione, possesso, lista personale
    update_book_progress_sync(db_session, user_id=u1.id, work_id=w.id, payload=BookProgressUpdateRequest(unit="pages", value=50, session_rome_date=date(2026, 10, 1)), now_utc=now)
    c1 = complete_book_read_sync(db_session, user_id=u1.id, work_id=w.id, payload=BookReadCompleteRequest(finished_rome_date=date(2026, 10, 2)), now_utc=now)
    assert c1.log is not None
    db_session.add(Interaction(author_id=u2.id, recipient_id=u1.id, interaction_type="BOOK_REVIEW_COMMENT", reference_id=c1.log.id, content="Bel commento"))
    tag = UserCategory(user_id=u1.id, category_name="Preferito", genre="MEDIA_TAG")
    db_session.add(tag); db_session.flush()
    db_session.add(TrackerReviewTag(user_id=u1.id, category_id=tag.id, book_log_id=c1.log.id))
    create_book_quote_sync(db_session, user_id=u1.id, work_id=w.id, payload=BookQuoteCreateRequest(quote_text="Citazione di u1"))
    upsert_book_ownership_sync(db_session, user_id=u1.id, work_id=w.id, payload=BookOwnershipUpsertRequest(owned_format="paper", copies_count=1))
    ml = MediaList(user_id=u1.id, name="I miei preferiti")
    db_session.add(ml); db_session.flush()
    db_session.add(MediaListItem(list_id=ml.id, media_type="book", book_work_id=w.id))

    # Dati di u2 sullo stesso libro (NON devono mai essere toccati!)
    complete_book_read_sync(db_session, user_id=u2.id, work_id=w.id, payload=BookReadCompleteRequest(finished_rome_date=date(2026, 10, 3)), now_utc=now)
    create_book_quote_sync(db_session, user_id=u2.id, work_id=w.id, payload=BookQuoteCreateRequest(quote_text="Citazione di u2"))
    db_session.commit()

    prev = preview_remove_book_sync(db_session, user_id=u1.id, work_id=w.id)
    assert prev.logs_count == 1 and prev.review_comments_count == 1 and prev.review_tags_count == 1
    assert prev.sessions_count == 1 and prev.quotes_count == 1 and prev.ownerships_count == 1 and prev.lists_count == 1
    assert "liste personali" in prev.lists_preserved_notice.lower()

    # Senza conferma separata `confirm_purge_history=True` -> 409!
    with pytest.raises(HTTPException) as exc:
        remove_book_from_library_sync(db_session, user_id=u1.id, work_id=w.id, confirm=True, purge_history=True, confirm_purge_history=False)
    assert exc.value.status_code == 409 and exc.value.detail["code"] == "PURGE_HISTORY_CONFIRMATION_REQUIRED"

    # Con conferma separata -> elimina SOLO dati u1 sul libro, lascia intatte liste, catalogo e u2!
    res = remove_book_from_library_sync(db_session, user_id=u1.id, work_id=w.id, confirm=True, purge_history=True, confirm_purge_history=True)
    assert res.purged_history is True and res.preserved_counts == {"lists_count": 1}
    assert db_session.execute(select(UserBookLog).where(UserBookLog.user_id == u1.id, UserBookLog.work_id == w.id)).all() == []
    assert db_session.execute(select(UserBookReadingSession).where(UserBookReadingSession.user_id == u1.id, UserBookReadingSession.work_id == w.id)).all() == []
    assert db_session.execute(select(BookQuote).where(BookQuote.user_id == u1.id, BookQuote.work_id == w.id)).all() == []
    assert db_session.execute(select(UserMediaOwnership).where(UserMediaOwnership.user_id == u1.id, UserMediaOwnership.book_work_id == w.id)).all() == []
    assert db_session.execute(select(Interaction).where(Interaction.reference_id == c1.log.id)).all() == []
    assert db_session.execute(select(TrackerReviewTag).where(TrackerReviewTag.book_log_id == c1.log.id)).all() == []
    # Lista personale di u1, catalogo e dati di u2 intatti!
    assert db_session.execute(select(MediaListItem).where(MediaListItem.list_id == ml.id, MediaListItem.book_work_id == w.id)).scalar_one_or_none() is not None
    assert db_session.get(BookWork, w.id) is not None
    assert len(db_session.execute(select(UserBookLog).where(UserBookLog.user_id == u2.id, UserBookLog.work_id == w.id)).all()) == 1
    assert len(db_session.execute(select(BookQuote).where(BookQuote.user_id == u2.id, BookQuote.work_id == w.id)).all()) == 1


def test_part1_backward_correction_suggestion_250_to_150_then_200_equals_200(db_session: Session):
    u = _mk_user(db_session, "typo_u")
    w, ed = _mk_work(db_session, "Errore Battitura", pages=400)
    _track(db_session, u.id, w.id, ed.id, "to_read")
    now = datetime(2026, 10, 10, 10, 0, tzinfo=timezone.utc)

    # 1. Utente scrive 250 invece di 150
    s1 = update_book_progress_sync(db_session, user_id=u.id, work_id=w.id, payload=BookProgressUpdateRequest(unit="pages", value=250, session_rome_date=date(2026, 10, 1)), now_utc=now)
    assert s1.session is not None and s1.session.pages_read == 250

    # 2. Corregge posizione a 150: NON modifica la sessione da solo, ma la propone!
    corr = update_book_progress_sync(db_session, user_id=u.id, work_id=w.id, payload=BookProgressUpdateRequest(unit="pages", value=150), now_utc=now)
    assert corr.position_below_logged_sessions is True
    assert corr.suggested_session_correction is not None
    assert corr.suggested_session_correction.session_id == s1.session.id
    assert corr.suggested_session_correction.proposed_to_page == 150
    assert corr.suggested_session_correction.proposed_pages_read == 150
    # Verifica che la sessione NON sia stata modificata automaticamente
    assert db_session.get(UserBookReadingSession, s1.session.id).pages_read == 250

    # 3. Utente accetta di correggere la sessione -> poi legge fino a 200 -> totale ESATTO = 200 pagine!
    update_book_session_sync(db_session, user_id=u.id, session_id=s1.session.id, payload=BookSessionUpdateRequest(to_page=150), now_utc=now)
    s2 = update_book_progress_sync(db_session, user_id=u.id, work_id=w.id, payload=BookProgressUpdateRequest(unit="pages", value=200, session_rome_date=date(2026, 10, 2)), now_utc=now)
    assert s2.session is not None and s2.session.pages_read == 50
    all_s = list(db_session.execute(select(UserBookReadingSession).where(UserBookReadingSession.work_id == w.id)).scalars().all())
    assert sum(x.pages_read for x in all_s) == 200


def test_part1_delete_current_cycle_log_three_cases(db_session: Session):
    u = _mk_user(db_session, "del3_u")
    w, ed = _mk_work(db_session, "Tre Casi", pages=250)
    _track(db_session, u.id, w.id, ed.id, "to_read")
    now = datetime(2026, 10, 10, 10, 0, tzinfo=timezone.utc)

    # Caso A: lettura rapida SENZA sessioni e SENZA letture precedenti -> torna 'to_read'
    l1 = complete_book_read_sync(db_session, user_id=u.id, work_id=w.id, payload=BookReadCompleteRequest(finished_rome_date=date(2026, 10, 1)), now_utc=now)
    assert l1.log is not None
    p1 = preview_delete_book_log_sync(db_session, user_id=u.id, log_id=l1.log.id)
    assert p1.resulting_status == "to_read" and p1.will_reopen_to_reading is False
    d1 = delete_book_log_sync(db_session, user_id=u.id, log_id=l1.log.id, now_utc=now)
    assert d1.summary_item is not None and d1.summary_item.status == "to_read" and d1.summary_item.current_page == 0

    # Caso B: rilettura rapida SENZA sessioni con lettura precedente -> torna 'read' con la lettura precedente
    l_base = complete_book_read_sync(db_session, user_id=u.id, work_id=w.id, payload=BookReadCompleteRequest(finished_rome_date=date(2026, 10, 2)), now_utc=now)
    l_quick_reread = complete_book_read_sync(db_session, user_id=u.id, work_id=w.id, payload=BookReadCompleteRequest(finished_rome_date=date(2026, 10, 3), as_reread=True), now_utc=now)
    assert l_base.log and l_quick_reread.log
    p2 = preview_delete_book_log_sync(db_session, user_id=u.id, log_id=l_quick_reread.log.id)
    assert p2.resulting_status == "read"
    d2 = delete_book_log_sync(db_session, user_id=u.id, log_id=l_quick_reread.log.id, now_utc=now)
    assert d2.summary_item is not None and d2.summary_item.status == "read" and d2.summary_item.current_cycle_number == l_base.log.cycle_number

    # Caso C: lettura CON sessioni -> torna 'reading' con le sue sessioni
    start_reread_sync(db_session, user_id=u.id, work_id=w.id, payload=BookRestartOrRereadRequest(started_rome_date=date(2026, 10, 4)), now_utc=now)
    update_book_progress_sync(db_session, user_id=u.id, work_id=w.id, payload=BookProgressUpdateRequest(unit="pages", value=90, session_rome_date=date(2026, 10, 5)), now_utc=now)
    l_sess = complete_book_read_sync(db_session, user_id=u.id, work_id=w.id, payload=BookReadCompleteRequest(finished_rome_date=date(2026, 10, 6)), now_utc=now)
    assert l_sess.log is not None
    p3 = preview_delete_book_log_sync(db_session, user_id=u.id, log_id=l_sess.log.id)
    assert p3.resulting_status == "reading" and p3.will_reopen_to_reading is True
    d3 = delete_book_log_sync(db_session, user_id=u.id, log_id=l_sess.log.id, now_utc=now)
    assert d3.reopened_to_reading is True and d3.summary_item is not None and d3.summary_item.status == "reading" and d3.summary_item.current_page == 90


def test_part1_genres_storia_vs_romanzo_storico_shining_rovelli_and_tiebreaker():
    # 1. Separazione Storia vs Romanzo storico
    assert parse_book_genres("Storia, Saggistica").specific_keys == frozenset({"storia", "saggistica"})
    assert parse_book_genres("Romanzo storico, Historical fiction").specific_keys == frozenset({"romanzo_storico"})
    assert score_shared_genres(parse_book_genres("Storia"), parse_book_genres("Romanzo storico"))[0] == 0

    # 2. "Sette brevi lezioni di fisica" NON storico
    ol_rovelli = ["Popular works", "History", "Relativity (Physics)", "Quantum theory", "Science", "Physics--history", "Physics--history--20th century", "Cosmology", "Physics"]
    rov_clean = extract_open_library_genres(ol_rovelli)
    assert parse_book_genres(f"Fisica, Libri, Scienza e natura, {rov_clean}").specific_keys == frozenset({"scienza"})

    # 3. "Thriller e gialli" vale 1 solo genere (non 2) e "Shining" NON è Giallo
    assert len(parse_book_genres("Thriller e gialli").specific_keys) == 1
    assert parse_book_genres("Horror, Libri, Narrativa e letteratura, Thriller e gialli, Storie di fantasmi").specific_keys == frozenset({"horror", "thriller"})
    # Ma se c'è una conferma (es. Gialli storici o Detective), Giallo è assegnato!
    assert "giallo" in parse_book_genres("Gialli storici, Thriller e gialli").specific_keys

    # 4. Spareggio a parità di generi: preferisce edizioni italiane e più valutazioni nella fonte
    def _mk_entry(title: str, lang: str, ratings_cnt: int) -> ScoredGenreItem:
        it = BookWorkRecommendationItem(item_key=title, title=title, reason_code="similar_genre", reason_label="Generi in comune: Giallo", source="apple_books", language=lang)
        return ScoredGenreItem(item=it, specific_count=1, generic_count=0, in_lib_priority=1, specificity_sum=85, italian_priority=0 if lang == "it" else 1, source_ratings_count=ratings_cnt, stable_tie_key=(title.lower(), title))

    ranked = _rank_genre_entries([_mk_entry("Eng High", "en", 5000), _mk_entry("It Low", "it", 10), _mk_entry("It High", "it", 1200)])
    assert [r.title for r in ranked] == ["It High", "It Low", "Eng High"]


# ============================================================================
# BLOCCO 4C-1: "CE L'HO", SAGHE, CITAZIONI, PERMESSI, O(1) & MERGE/REVERT
# ============================================================================

def test_block4c1_ownership_multi_format_copies_and_last_removed(db_session: Session):
    u = _mk_user(db_session, "own_u")
    w, ed = _mk_work(db_session, "Libro Posseduto", pages=300)

    # Non in libreria -> 409 chiaro (come per i Film)
    with pytest.raises(HTTPException) as exc:
        upsert_book_ownership_sync(db_session, user_id=u.id, work_id=w.id, payload=BookOwnershipUpsertRequest(owned_format="paper"))
    assert exc.value.status_code == 409

    # Aggiungi in libreria (stato `to_read`, mai letto -> indipendente dalla lettura!)
    _track(db_session, u.id, w.id, ed.id, "to_read")
    r1 = upsert_book_ownership_sync(db_session, user_id=u.id, work_id=w.id, payload=BookOwnershipUpsertRequest(owned_format="paper", copies_count=2, book_edition_id=ed.id))
    r2 = upsert_book_ownership_sync(db_session, user_id=u.id, work_id=w.id, payload=BookOwnershipUpsertRequest(owned_format="ebook", copies_count=1))
    r3 = upsert_book_ownership_sync(db_session, user_id=u.id, work_id=w.id, payload=BookOwnershipUpsertRequest(owned_format="audiobook", copies_count=1))
    assert r1.ownerships[0].copies_count == 2 and r3.owned_formats == ["audiobook", "ebook", "paper"]
    assert r3.is_obtained is True and r3.summary_item is not None and r3.summary_item.is_obtained is True

    # Rimuovi uno alla volta fino all'ultimo -> is_obtained torna False!
    delete_book_ownership_sync(db_session, user_id=u.id, work_id=w.id, owned_format="paper")
    r_mid = delete_book_ownership_sync(db_session, user_id=u.id, work_id=w.id, owned_format="ebook")
    assert r_mid.is_obtained is True and r_mid.owned_formats == ["audiobook"]
    r_last = delete_book_ownership_sync(db_session, user_id=u.id, work_id=w.id, owned_format="audiobook")
    assert r_last.is_obtained is False and r_last.owned_formats == []
    assert r_last.summary_item is not None and r_last.summary_item.is_obtained is False


def test_block4c1_sagas_volumes_missing_abandoned_permissions_and_constant_queries(db_session: Session):
    u1 = _mk_user(db_session, "saga_u1")
    u2 = _mk_user(db_session, "saga_u2")
    adm = _mk_user(db_session, "saga_adm", admin=True)
    now = datetime(2026, 10, 10, 10, 0, tzinfo=timezone.utc)

    # Crea saga (tutti gli utenti possono) + verifica duplicato normalizzato -> 409 propone l'esistente
    sg_resp = create_book_saga_sync(db_session, user_id=u1.id, payload=BookSagaCreateRequest(name="Le Cronache di Prova"))
    assert sg_resp.saga is not None
    saga_id = sg_resp.saga.saga_id
    with pytest.raises(HTTPException) as dup_exc:
        create_book_saga_sync(db_session, user_id=u2.id, payload=BookSagaCreateRequest(name="  le cronache di prova! "))
    assert dup_exc.value.status_code == 409 and dup_exc.value.detail["code"] == "SAGA_ALREADY_EXISTS"
    assert dup_exc.value.detail["existing_saga"]["saga_id"] == saga_id

    # Volumi 1, 1.5, 2, 2 (posizione uguale!), 4 e un volume senza posizione -> manca SOLO il 3!
    w1, e1 = _mk_work(db_session, "Vol 1")
    w15, e15 = _mk_work(db_session, "Novella 1.5")
    w2a, e2a = _mk_work(db_session, "Vol 2 A")
    w2b, e2b = _mk_work(db_session, "Vol 2 B")
    w4, e4 = _mk_work(db_session, "Vol 4")
    wnp, enp = _mk_work(db_session, "Speciale Senza Numero")

    for wk, pos in ((w1, Decimal("1")), (w15, Decimal("1.5")), (w2a, Decimal("2")), (w2b, Decimal("2")), (w4, Decimal("4")), (wnp, None)):
        link_work_to_saga_sync(db_session, user_id=u1.id, is_admin=False, saga_id=saga_id, payload=BookSagaLinkWorkRequest(work_id=wk.id, position=pos))

    # Stesso libro in una seconda saga!
    sg2 = create_book_saga_sync(db_session, user_id=u1.id, payload=BookSagaCreateRequest(name="Universo Esteso", total_planned_volumes=3)).saga
    assert sg2 is not None
    link_work_to_saga_sync(db_session, user_id=u1.id, is_admin=False, saga_id=sg2.saga_id, payload=BookSagaLinkWorkRequest(work_id=w1.id, position=Decimal("1")))

    # Stati personali di u1: Vol 1 letto, Novella 1.5 abbandonata, Vol 2A in lettura; u2 ha letto tutto (NON deve influenzare u1!)
    _track(db_session, u1.id, w1.id, e1.id, "to_read")
    complete_book_read_sync(db_session, user_id=u1.id, work_id=w1.id, payload=BookReadCompleteRequest(finished_rome_date=date(2026, 10, 1)), now_utc=now)
    _track(db_session, u1.id, w15.id, e15.id, "reading")
    patch_book_tracking_sync(db_session, user_id=u1.id, work_id=w15.id, payload=BookTrackingPatchRequest(status="dropped", dropped_rome_date=date(2026, 10, 2)), now_utc=now)
    _track(db_session, u1.id, w2a.id, e2a.id, "reading")
    _track(db_session, u2.id, w15.id, e15.id, "to_read")
    complete_book_read_sync(db_session, user_id=u2.id, work_id=w15.id, payload=BookReadCompleteRequest(finished_rome_date=date(2026, 10, 1)), now_utc=now)

    s_u1 = get_single_saga_summary_sync(db_session, user_id=u1.id, saga_id=saga_id)
    assert s_u1.missing_volumes == [3]
    assert s_u1.is_complete is None  # Totale previsto ignoto -> MAI dichiararla completa!
    # Ordine: 1, 1.5, 2A, 2B, 4, Senza Numero (in fondo)
    assert [x.canonical_title for x in s_u1.works] == ["Vol 1", "Novella 1.5", "Vol 2 A", "Vol 2 B", "Vol 4", "Speciale Senza Numero"]
    # Il volume 1.5 abbandonato NON viene saltato in silenzio!
    assert s_u1.next_volume is not None and s_u1.next_volume.work_id == w15.id and s_u1.next_volume.is_abandoned is True
    assert len(s_u1.abandoned_volumes) == 1 and s_u1.abandoned_volumes[0].work_id == w15.id

    # Con totale noto (sg2 ha 3 previsti e solo Vol 1) -> mancano [2, 3], is_complete=False
    s2_u1 = get_single_saga_summary_sync(db_session, user_id=u1.id, saga_id=sg2.saga_id)
    assert s2_u1.missing_volumes == [2, 3] and s2_u1.is_complete is False

    # Utente normale NON può modificare la posizione di un libro già collegato (403)
    with pytest.raises(HTTPException) as e_403:
        link_work_to_saga_sync(db_session, user_id=u1.id, is_admin=False, saga_id=saga_id, payload=BookSagaLinkWorkRequest(work_id=w1.id, position=Decimal("9")))
    assert e_403.value.status_code == 403

    # Permessi HTTP Admin: utente normale riceve 403 su PATCH/DELETE saga
    from backend.main import app
    from backend.core.deps import get_current_app_user, get_db

    app.dependency_overrides[get_db] = lambda: db_session
    app.dependency_overrides[get_current_app_user] = lambda: u1
    try:
        client = TestClient(app)
        assert client.patch(f"/trackers/books/sagas/{saga_id}", json={"total_planned_volumes": 5}).status_code == 403
        assert client.delete(f"/trackers/books/sagas/{saga_id}/works/{w1.id}").status_code == 403
        assert client.delete(f"/trackers/books/sagas/{saga_id}?confirm=true").status_code == 403
    finally:
        app.dependency_overrides.clear()

    # Admin modifica, scollega, anteprima eliminazione ed elimina saga senza eliminare i libri!
    update_book_saga_admin_sync(db_session, admin_user_id=adm.id, saga_id=saga_id, payload=BookSagaUpdateRequest(total_planned_volumes=5))
    assert get_single_saga_summary_sync(db_session, user_id=u1.id, saga_id=saga_id).missing_volumes == [3, 5]
    unlink_work_from_saga_admin_sync(db_session, admin_user_id=adm.id, saga_id=saga_id, work_id=wnp.id)
    prev_del = preview_delete_book_saga_admin_sync(db_session, saga_id=saga_id)
    assert prev_del.linked_works_count == 5
    with pytest.raises(HTTPException) as del_409:
        delete_book_saga_admin_sync(db_session, saga_id=saga_id, confirm=False)
    assert del_409.value.status_code == 409
    delete_book_saga_admin_sync(db_session, saga_id=saga_id, confirm=True)
    assert db_session.get(BookSaga, saga_id) is None
    assert db_session.get(BookWork, w1.id) is not None  # I libri NON vengono mai eliminati!

    # Query costanti O(1) su `GET /sagas-summary` con 3 vs 25 saghe
    u3 = _mk_user(db_session, "s3_u")
    u25 = _mk_user(db_session, "s25_u")
    for idx in range(25):
        wk, edk = _mk_work(db_session, f"Libro Saga {idx}")
        sgk = create_book_saga_sync(db_session, user_id=adm.id, payload=BookSagaCreateRequest(name=f"Saga Q {idx}")).saga
        assert sgk is not None
        link_work_to_saga_sync(db_session, user_id=adm.id, is_admin=True, saga_id=sgk.saga_id, payload=BookSagaLinkWorkRequest(work_id=wk.id, position=Decimal("1")))
        _track(db_session, u25.id, wk.id, edk.id, "reading")
        if idx < 3:
            _track(db_session, u3.id, wk.id, edk.id, "reading")
    u3_id, u25_id = int(u3.id), int(u25.id)
    db_session.commit()

    with _count_queries(db_session) as q3:
        r3 = get_user_sagas_summary_sync(db_session, user_id=u3_id)
    with _count_queries(db_session) as q25:
        r25 = get_user_sagas_summary_sync(db_session, user_id=u25_id)
    assert len(r3) == 3 and len(r25) == 25
    assert len(q3) == len(q25) == 6


def test_block4c1_quotes_cursor_daily_admin_privacy_and_merge_revert(db_session: Session):
    u1 = _mk_user(db_session, "q_u1")
    u2 = _mk_user(db_session, "q_u2")
    adm = _mk_user(db_session, "q_adm", admin=True)
    w1, e1 = _mk_work(db_session, "Libro Citazioni A")
    w2, e2 = _mk_work(db_session, "Libro Citazioni B")
    _track(db_session, u1.id, w1.id, e1.id, "reading")
    _track(db_session, u1.id, w2.id, e2.id, "reading")

    long_utf8 = "L'accento è così: «perché», l'apostrofo, 日本語の引用, Ελληνικά, Кириллица — " + ("testo lungo " * 80)
    q1 = create_book_quote_sync(db_session, user_id=u1.id, work_id=w1.id, payload=BookQuoteCreateRequest(quote_text=long_utf8, page_number=42)).quote
    q2 = create_book_quote_sync(db_session, user_id=u1.id, work_id=w1.id, payload=BookQuoteCreateRequest(quote_text="Seconda citazione", page_number=100)).quote
    q3 = create_book_quote_sync(db_session, user_id=u1.id, work_id=w2.id, payload=BookQuoteCreateRequest(quote_text="Terza citazione")).quote
    assert q1 and q2 and q3 and q1.quote_text == long_utf8.strip()

    # Modifica + 403 per altro utente
    upd = update_book_quote_sync(db_session, user_id=u1.id, quote_id=q2.id, payload=BookQuoteUpdateRequest(quote_text="Seconda modificata", page_number=105))
    assert upd.quote is not None and upd.quote.page_number == 105
    with pytest.raises(HTTPException) as q403:
        update_book_quote_sync(db_session, user_id=u2.id, quote_id=q2.id, payload=BookQuoteUpdateRequest(quote_text="Hack"))
    assert q403.value.status_code == 403
    with pytest.raises(HTTPException) as d403:
        delete_book_quote_sync(db_session, user_id=u2.id, quote_id=q2.id)
    assert d403.value.status_code == 403

    # Paginazione a cursore (limit=2) + cursore alterato -> cursor_reset=True
    p1 = list_book_quotes_cursor_sync(db_session, user_id=u1.id, limit=2)
    assert len(p1.items) == 2 and p1.has_more is True and p1.next_cursor is not None
    p2 = list_book_quotes_cursor_sync(db_session, user_id=u1.id, cursor=p1.next_cursor, limit=2)
    assert len(p2.items) == 1 and p2.has_more is False
    assert {x.id for x in p1.items}.isdisjoint({x.id for x in p2.items})
    p_bad = list_book_quotes_cursor_sync(db_session, user_id=u1.id, cursor="cursore-alterato!!!", limit=2)
    assert p_bad.cursor_reset is True and len(p_bad.items) == 2
    # u2 non vede mai le citazioni di u1
    assert list_book_quotes_cursor_sync(db_session, user_id=u2.id).items == []

    # Citazione del giorno leggera (deterministica sul giorno Europe/Rome)
    daily = get_daily_book_quote_sync(db_session, user_id=u1.id, now_utc=datetime(2026, 10, 10, 10, 0, tzinfo=timezone.utc))
    assert daily.quote is not None and daily.total_quotes == 3 and daily.rome_date == date(2026, 10, 10)

    # Admin: i testi altrui restano mascherati "***"
    masked = [m for m in list_admin_media_quotes_masked(db_session, viewer_user_id=adm.id) if m["media_type"] == "book"]
    assert len(masked) == 3 and all(m["quote_text"] == "***" for m in masked)

    # Compatibilità merge + revert Admin con possesso, saghe e citazioni 4C-1
    upsert_book_ownership_sync(db_session, user_id=u1.id, work_id=w1.id, payload=BookOwnershipUpsertRequest(owned_format="paper", copies_count=1))
    sg = create_book_saga_sync(db_session, user_id=u1.id, payload=BookSagaCreateRequest(name="Saga Merge 4C1")).saga
    assert sg is not None
    link_work_to_saga_sync(db_session, user_id=u1.id, is_admin=False, saga_id=sg.saga_id, payload=BookSagaLinkWorkRequest(work_id=w1.id, position=Decimal("1")))
    merged = merge_book_works(db_session, admin_user_id=adm.id, source_work_id=w1.id, target_work_id=w2.id)
    # Creare una citazione usando il vecchio ID unito (w1.id) punta a w2.id!
    q_redir = create_book_quote_sync(db_session, user_id=u1.id, work_id=w1.id, payload=BookQuoteCreateRequest(quote_text="Post-merge"))
    assert q_redir.work_id == w2.id and q_redir.redirected_from_work_id == w1.id
    revert_merge_ledger_entry(db_session, admin_user_id=adm.id, ledger_id=merged.ledger_id)
    assert db_session.get(BookWork, w1.id).merged_into_work_id is None
    assert db_session.execute(select(UserMediaOwnership).where(UserMediaOwnership.user_id == u1.id, UserMediaOwnership.book_work_id == w1.id)).scalar_one_or_none() is not None


def test_block4c1_pg17_sql_ascii_utf8_quotes_and_sagas_cleanup():
    """Verifica round-trip UTF-8 (accenti, apostrofi, non-latini) su PostgreSQL 17 SQL_ASCII (`test-smart`) + pulizia."""
    if os.getenv("APP_ENV") != "test":
        pytest.skip("Richiede APP_ENV=test con PostgreSQL 17 (test-smart).")

    db = PgSessionLocal()
    wid: int | None = None
    sid: int | None = None
    try:
        u = db.execute(select(User).order_by(User.id.asc())).scalars().first()
        assert u is not None
        uid = int(u.id)
        w = BookWork(canonical_title="L'età dell'oro — 日本語", normalized_title="l eta dell oro", authors=["Èco"], authors_text="Èco", primary_author_norm="eco")
        db.add(w); db.flush()
        wid = int(w.id)
        db.commit()

        utf8_quote = "«L'amor che move il sole e l'altre stelle» — 日本語・Ελληνικά・Кириллица・العربية " + ("àèéìòù " * 60)
        q = create_book_quote_sync(db, user_id=uid, work_id=wid, payload=BookQuoteCreateRequest(quote_text=utf8_quote, page_number=77)).quote
        assert q is not None and q.quote_text == utf8_quote.strip()

        sg = create_book_saga_sync(db, user_id=uid, payload=BookSagaCreateRequest(name="Città d'Ombra & Èchi — 日本語")).saga
        assert sg is not None
        sid = sg.saga_id
        assert db.get(BookSaga, sid).name == "Città d'Ombra & Èchi — 日本語"
    finally:
        if sid is not None:
            s_obj = db.get(BookSaga, sid)
            if s_obj is not None:
                db.delete(s_obj)
        if wid is not None:
            w_obj = db.get(BookWork, wid)
            if w_obj is not None:
                db.delete(w_obj)
        db.commit()
        db.close()
