"""
Test suite completa per il Blocco 4B (progressi, cambio edizione a tratti, "L'ho letto",
stati, correzioni/eliminazioni, fuso `Europe/Rome`, sicurezza, atomicità e compatibilità Admin merge/revert)
+ controlli Parte 1 (generi composti, rumore Open Library, 10 query fisse scheda con 1 vs 50 record).
"""
from __future__ import annotations

from contextlib import contextmanager
from datetime import date, datetime, timedelta, timezone
from decimal import Decimal
from typing import Iterator, List

from fastapi import HTTPException
import pytest
from sqlalchemy import create_engine, event, select
from sqlalchemy.orm import Session, sessionmaker

import backend.main  # noqa: F401
from backend.core.database import Base
from backend.domains.admin.books_admin_merge_service import merge_book_works
from backend.domains.admin.books_admin_revert_service import revert_merge_ledger_entry
from backend.domains.trackers.book_detail_service import get_book_work_detail_sync
from backend.domains.trackers.book_edition_switch_service import confirm_edition_switch_sync, preview_edition_switch_sync
from backend.domains.trackers.book_genre_taxonomy import extract_open_library_genres, parse_book_genres
from backend.domains.trackers.book_logs_manage_service import (
    delete_book_log_sync,
    preview_delete_book_log_sync,
    recalculate_book_log_residual_sync,
)
from backend.domains.trackers.book_logs_write_service import complete_book_read_sync, update_book_log_sync
from backend.domains.trackers.book_models import (
    BookQuote,
    UserBookLog,
    UserBookReadingSession,
    UserBookTracking,
)
from backend.domains.trackers.book_progress_schemas import (
    BookEditionSwitchConfirmRequest,
    BookLogRecalculateRequest,
    BookLogUpdateRequest,
    BookProgressUpdateRequest,
    BookReadCompleteRequest,
    BookRestartOrRereadRequest,
    BookSessionUpdateRequest,
    BookTrackingPatchRequest,
)
from backend.domains.trackers.book_progress_service import update_book_progress_sync
from backend.domains.trackers.book_remove_service import preview_remove_book_sync, remove_book_from_library_sync
from backend.domains.trackers.book_saga_models import BookSaga, BookWorkSaga
from backend.domains.trackers.book_sessions_write_service import delete_book_session_sync, update_book_session_sync
from backend.domains.trackers.book_state_service import (
    patch_book_tracking_sync,
    restart_book_after_drop_sync,
    resume_book_sync,
    start_reread_sync,
)
from backend.domains.trackers.book_text_utils import extract_primary_author_norm, normalize_book_text
from backend.domains.trackers.book_work_models import BookAbandonedAttempt, BookEdition, BookWork
from backend.domains.trackers.media_ownership_models import UserMediaOwnership
from backend.domains.users.models import User


@pytest.fixture()
def db_session() -> Iterator[Session]:
    engine = create_engine("sqlite:///:memory:", connect_args={"check_same_thread": False})
    Base.metadata.create_all(engine)
    SessionLocal = sessionmaker(bind=engine)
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


def _seed_user(db: Session, username: str = "u1", *, is_admin: bool = False) -> User:
    u = User(username=username, email=f"{username}@test.it", password_hash="x", is_superuser=is_admin)
    db.add(u)
    db.flush()
    return u


def _seed_work_with_editions(
    db: Session,
    title: str = "Il nome della rosa",
    *,
    editions_spec: list[tuple[str, int | None, int | None]] | None = None,
) -> tuple[BookWork, list[BookEdition]]:
    w = BookWork(
        canonical_title=title,
        normalized_title=normalize_book_text(title, 300),
        authors=["Umberto Eco"],
        authors_text="Umberto Eco",
        primary_author_norm=extract_primary_author_norm(["Umberto Eco"], 200),
    )
    db.add(w)
    db.flush()
    specs = editions_spec or [("paper", 300, None)]
    eds: list[BookEdition] = []
    for idx, (fmt, pages, mins) in enumerate(specs):
        ed = BookEdition(
            work_id=w.id,
            title=f"{title} Ed.{idx + 1}",
            authors=["Umberto Eco"],
            language="it",
            format=fmt,
            page_count=pages,
            audio_duration_minutes=mins,
            source="manual",
            is_default_italian=(idx == 0),
        )
        db.add(ed)
        db.flush()
        eds.append(ed)
    db.commit()
    return w, eds


def _add_tracking(db: Session, user_id: int, work_id: int, ed_id: int | None, fmt: str = "paper", status: str = "to_read") -> UserBookTracking:
    tr = UserBookTracking(
        user_id=user_id,
        work_id=work_id,
        edition_id=ed_id,
        preferred_format=fmt,
        status=status,
        progress_unit="minutes" if fmt == "audiobook" else "pages",
    )
    db.add(tr)
    db.commit()
    return tr


def _total_pages_in_db(db: Session, user_id: int, work_id: int) -> tuple[int, int]:
    """Ricalcola da zero `(totale_pagine, totale_minuti_audio)` su sessioni + residui log + abbandoni."""
    sessions = list(db.execute(select(UserBookReadingSession).where(UserBookReadingSession.user_id == user_id, UserBookReadingSession.work_id == work_id)).scalars().all())
    logs = list(db.execute(select(UserBookLog).where(UserBookLog.user_id == user_id, UserBookLog.work_id == work_id)).scalars().all())
    attempts = list(db.execute(select(BookAbandonedAttempt).where(BookAbandonedAttempt.user_id == user_id, BookAbandonedAttempt.work_id == work_id)).scalars().all())
    tr = db.execute(select(UserBookTracking).where(UserBookTracking.user_id == user_id, UserBookTracking.work_id == work_id)).scalar_one_or_none()

    pages = sum(s.pages_read for s in sessions) + sum(lg.residual_pages for lg in logs) + sum(a.unlogged_pages for a in attempts)
    mins = sum(s.audio_minutes_delta for s in sessions) + sum(lg.residual_audio_minutes for lg in logs) + sum(a.unlogged_audio_minutes for a in attempts)
    if tr and tr.status == "dropped":
        pages += int(tr.dropped_unlogged_pages or 0)
        mins += int(tr.dropped_unlogged_audio_minutes or 0)
    return pages, mins


# ============================================================================
# PARTE 1: CONTROLLI GENERI COMPOSTI, RUMORE OL & 10 QUERY COSTANTI SCHEDA
# ============================================================================

def test_part1_compound_genres_umbrella_and_open_library_noise():
    # Categoria ombrello "Gialli e thriller": vale 1 solo genere (non 2) e assegna Giallo SOLO se confermato da altra voce
    p_gt = parse_book_genres("Gialli e thriller")
    assert len(p_gt.specific_keys) == 1 and "giallo" not in p_gt.specific_keys
    p_gt_conf = parse_book_genres("Gialli storici, Thriller e gialli")
    assert p_gt_conf.specific_keys == frozenset({"giallo", "romanzo_storico"})

    # Categoria ombrello Apple "Fantascienza e fantasy" NON inietta Fantascienza se il libro è già Fantasy (Tolkien)
    p_lotr = parse_book_genres("Fantasy, Libri, Fantascienza e fantasy, Fantasy epico")
    assert p_lotr.specific_keys == frozenset({"fantasy"})

    # Se invece il libro ha SOLO "Fantascienza e fantasy" senza figlio esplicito, li espande entrambi
    p_both = parse_book_genres("Fantascienza e fantasy")
    assert p_both.specific_keys == frozenset({"fantascienza", "fantasy"})

    # Lungo elenco soggetti Open Library con rumore (premi, NYT, personaggi, luoghi, Dewey/LCC, lingue)
    noisy_ol = [
        "nyt:mass-market-monthly=2021-11-07",
        "award:hugo_award=1966",
        "New York Times bestseller",
        "William of Baskerville (Fictitious character)",
        "Middle Earth (Imaginary place)",
        "Nápoles (Italia)",
        "Translations into English",
        "English language",
        "Qc24.5 .r68513 2016",
        "530",
        "FICTION / Coming of Age",
        "Fiction, historical, general",
        "Novela de misterio",
    ]
    cleaned = extract_open_library_genres(noisy_ol)
    assert cleaned is not None
    keys = parse_book_genres(cleaned).specific_keys
    assert keys == frozenset({"formazione", "romanzo_storico", "giallo"})


def test_part1_detail_queries_constant_1_vs_50_records(db_session: Session):
    u = _seed_user(db_session, "q_const_u")
    w1, eds1 = _seed_work_with_editions(db_session, "Libro 1x", editions_spec=[("paper", 300, None)])
    _add_tracking(db_session, u.id, w1.id, eds1[0].id, "paper", "reading")
    s1 = BookSaga(name="Saga 1", normalized_name="saga 1")
    db_session.add(s1); db_session.flush()
    db_session.add(BookWorkSaga(work_id=w1.id, saga_id=s1.id, position=Decimal("1")))
    db_session.add(UserBookLog(user_id=u.id, work_id=w1.id, edition_id=eds1[0].id, cycle_number=1))
    db_session.add(UserBookReadingSession(user_id=u.id, work_id=w1.id, edition_id=eds1[0].id, cycle_number=1, pages_read=10))
    db_session.add(BookQuote(user_id=u.id, work_id=w1.id, quote_text="Q1"))
    db_session.add(BookAbandonedAttempt(user_id=u.id, work_id=w1.id, cycle_number=99))
    db_session.add(UserMediaOwnership(user_id=u.id, media_type="book", book_work_id=w1.id, owned_format="paper"))
    db_session.commit()

    w50, eds50 = _seed_work_with_editions(db_session, "Libro 50x", editions_spec=[("paper", 200 + i, None) for i in range(50)])
    _add_tracking(db_session, u.id, w50.id, eds50[0].id, "paper", "reading")
    for i in range(50):
        sg = BookSaga(name=f"Saga 50_{i}", normalized_name=f"saga 50 {i}")
        db_session.add(sg); db_session.flush()
        db_session.add(BookWorkSaga(work_id=w50.id, saga_id=sg.id, position=Decimal(str(i + 1))))
        db_session.add(UserBookLog(user_id=u.id, work_id=w50.id, edition_id=eds50[i].id, cycle_number=i + 1))
        db_session.add(UserBookReadingSession(user_id=u.id, work_id=w50.id, edition_id=eds50[i].id, cycle_number=1, pages_read=5))
        db_session.add(BookQuote(user_id=u.id, work_id=w50.id, quote_text=f"Quote {i}"))
        db_session.add(BookAbandonedAttempt(user_id=u.id, work_id=w50.id, cycle_number=100 + i))
    db_session.add(UserMediaOwnership(user_id=u.id, media_type="book", book_work_id=w50.id, owned_format="paper"))
    db_session.add(UserMediaOwnership(user_id=u.id, media_type="book", book_work_id=w50.id, owned_format="ebook"))
    uid, w1_id, w50_id = int(u.id), int(w1.id), int(w50.id)
    db_session.commit()

    with _count_queries(db_session) as q1:
        d1 = get_book_work_detail_sync(db_session, user_id=uid, work_id=w1_id)
    with _count_queries(db_session) as q50:
        d50 = get_book_work_detail_sync(db_session, user_id=uid, work_id=w50_id)

    assert len(q1) == 11
    assert len(q50) == 11
    assert len(q1) == len(q50)
    assert len(d50.editions) == 50 and len(d50.logs) == 50 and len(d50.quotes) == 50 and len(d50.sagas) == 50
    assert len(d1.editions) == 1


# ============================================================================
# BLOCCO 4B: CAMBIO EDIZIONE (150/300 -> 210/420 = 360, DOPPIO, CARTA->AUDIO->CARTA)
# ============================================================================

def test_block4b_edition_switch_150_300_to_210_420_equals_360(db_session: Session):
    u = _seed_user(db_session)
    w, (ed300, ed420) = _seed_work_with_editions(db_session, editions_spec=[("paper", 300, None), ("paper", 420, None)])
    _add_tracking(db_session, u.id, w.id, ed300.id, "paper", "to_read")
    now = datetime(2026, 6, 15, 10, 0, tzinfo=timezone.utc)

    # 1. Avanza a 150 su 300 (con sessione)
    r1 = update_book_progress_sync(db_session, user_id=u.id, work_id=w.id, payload=BookProgressUpdateRequest(unit="pages", value=150, session_rome_date=date(2026, 6, 10)), now_utc=now)
    assert r1.summary_item is not None and r1.summary_item.status == "reading"
    assert r1.proposed_started_rome_date == date(2026, 6, 10)
    assert r1.session is not None and r1.session.pages_read == 150 and r1.session.session_rome_hour is None

    # 2. Anteprima cambio edizione -> propone 210 (50% di 420)
    prev = preview_edition_switch_sync(db_session, user_id=u.id, work_id=w.id, to_edition_id=ed420.id)
    assert prev.current_percent == 50.0 and prev.proposed_page == 210

    # 3. Conferma cambio a 210/420
    confirm_edition_switch_sync(db_session, user_id=u.id, work_id=w.id, payload=BookEditionSwitchConfirmRequest(to_edition_id=ed420.id, new_page=210), now_utc=now)

    # 4. Sessione parziale su Ed2 (210 -> 310 = +100) poi completa -> residuo = 110 -> totale = 150 + 100 + 110 = 360 (NON 420!)
    update_book_progress_sync(db_session, user_id=u.id, work_id=w.id, payload=BookProgressUpdateRequest(unit="pages", value=310, session_rome_date=date(2026, 6, 12)), now_utc=now)
    done = complete_book_read_sync(db_session, user_id=u.id, work_id=w.id, payload=BookReadCompleteRequest(finished_rome_date=date(2026, 6, 14)), now_utc=now)
    assert done.log is not None and done.log.residual_pages == 110
    tot_pages, tot_mins = _total_pages_in_db(db_session, u.id, w.id)
    assert tot_pages == 360 and tot_mins == 0


def test_block4b_double_switch_and_paper_audio_paper(db_session: Session):
    u = _seed_user(db_session)
    # Doppio cambio: 300p -> 420p -> 500p (misto sessioni + correzione senza sessione)
    w, (ed1, ed2, ed3) = _seed_work_with_editions(db_session, "Triplo", editions_spec=[("paper", 300, None), ("paper", 420, None), ("paper", 500, None)])
    _add_tracking(db_session, u.id, w.id, ed1.id, "paper", "to_read")
    now = datetime(2026, 6, 20, 10, 0, tzinfo=timezone.utc)

    update_book_progress_sync(db_session, user_id=u.id, work_id=w.id, payload=BookProgressUpdateRequest(unit="pages", value=60, session_rome_date=date(2026, 6, 1)), now_utc=now)
    update_book_progress_sync(db_session, user_id=u.id, work_id=w.id, payload=BookProgressUpdateRequest(unit="pages", value=100, record_session=False), now_utc=now)
    confirm_edition_switch_sync(db_session, user_id=u.id, work_id=w.id, payload=BookEditionSwitchConfirmRequest(to_edition_id=ed2.id, new_page=140), now_utc=now)
    update_book_progress_sync(db_session, user_id=u.id, work_id=w.id, payload=BookProgressUpdateRequest(unit="pages", value=240, session_rome_date=date(2026, 6, 5)), now_utc=now)
    update_book_progress_sync(db_session, user_id=u.id, work_id=w.id, payload=BookProgressUpdateRequest(unit="pages", value=280, record_session=False), now_utc=now)
    confirm_edition_switch_sync(db_session, user_id=u.id, work_id=w.id, payload=BookEditionSwitchConfirmRequest(to_edition_id=ed3.id, new_page=333), now_utc=now)
    complete_book_read_sync(db_session, user_id=u.id, work_id=w.id, payload=BookReadCompleteRequest(finished_rome_date=date(2026, 6, 10)), now_utc=now)
    # 100 (Ed1) + 140 (Ed2) + 167 (Ed3) = 407 pagine esatte!
    assert _total_pages_in_db(db_session, u.id, w.id) == (407, 0)

    # Carta -> Audiolibro -> Carta: le pagine su carta restano e i minuti audio restano separati
    w2, (p_ed, a_ed) = _seed_work_with_editions(db_session, "Misto Audio", editions_spec=[("paper", 300, None), ("audiobook", None, 600)])
    _add_tracking(db_session, u.id, w2.id, p_ed.id, "paper", "to_read")
    update_book_progress_sync(db_session, user_id=u.id, work_id=w2.id, payload=BookProgressUpdateRequest(unit="pages", value=90, session_rome_date=date(2026, 6, 2)), now_utc=now)
    confirm_edition_switch_sync(db_session, user_id=u.id, work_id=w2.id, payload=BookEditionSwitchConfirmRequest(to_edition_id=a_ed.id), now_utc=now)
    # 30% di 600 = 180 min -> avanza a 360 min (+180 min)
    update_book_progress_sync(db_session, user_id=u.id, work_id=w2.id, payload=BookProgressUpdateRequest(unit="minutes", value=360, session_rome_date=date(2026, 6, 4)), now_utc=now)
    # Audiolibro rifiuta pagine
    with pytest.raises(HTTPException) as exc_info:
        update_book_progress_sync(db_session, user_id=u.id, work_id=w2.id, payload=BookProgressUpdateRequest(unit="pages", value=200), now_utc=now)
    assert exc_info.value.status_code == 422
    # Torna a carta (60% di 300 = 180 pag) e completa (180 -> 300 = +120 pag)
    confirm_edition_switch_sync(db_session, user_id=u.id, work_id=w2.id, payload=BookEditionSwitchConfirmRequest(to_edition_id=p_ed.id), now_utc=now)
    complete_book_read_sync(db_session, user_id=u.id, work_id=w2.id, payload=BookReadCompleteRequest(finished_rome_date=date(2026, 6, 8)), now_utc=now)
    assert _total_pages_in_db(db_session, u.id, w2.id) == (210, 180)


# ============================================================================
# BLOCCO 4B: ABBANDONO, RIPRENDI, RICOMINCIA DA CAPO (100 + 300 = 400, 1 LETTO; 2 ABBANDONI)
# ============================================================================

def test_block4b_abandon_restart_and_two_abandons(db_session: Session):
    u = _seed_user(db_session)
    w, (ed,) = _seed_work_with_editions(db_session, "Abbandonato", editions_spec=[("paper", 300, None)])
    _add_tracking(db_session, u.id, w.id, ed.id, "paper", "to_read")
    now = datetime(2026, 7, 20, 10, 0, tzinfo=timezone.utc)

    # Tentativo 1: 60p sessione + 40p senza sessione = 100p -> abbandono
    update_book_progress_sync(db_session, user_id=u.id, work_id=w.id, payload=BookProgressUpdateRequest(unit="pages", value=60, session_rome_date=date(2026, 7, 1)), now_utc=now)
    update_book_progress_sync(db_session, user_id=u.id, work_id=w.id, payload=BookProgressUpdateRequest(unit="pages", value=100, record_session=False), now_utc=now)
    patch_book_tracking_sync(db_session, user_id=u.id, work_id=w.id, payload=BookTrackingPatchRequest(status="dropped", dropped_rome_date=date(2026, 7, 2)), now_utc=now)

    # Verifica: "Riprendi" continua dallo stesso ciclo e pagina 100
    res_resume = resume_book_sync(db_session, user_id=u.id, work_id=w.id, now_utc=now)
    assert res_resume.summary_item is not None and res_resume.summary_item.current_page == 100 and res_resume.summary_item.current_cycle_number == 1

    # Ri-abbandona, poi "Ricomincia da capo" (cristallizza tentativo 1 con 40 unlogged + 60 sessione = 100p)
    patch_book_tracking_sync(db_session, user_id=u.id, work_id=w.id, payload=BookTrackingPatchRequest(status="dropped", dropped_rome_date=date(2026, 7, 3)), now_utc=now)
    r_rst1 = restart_book_after_drop_sync(db_session, user_id=u.id, work_id=w.id, payload=BookRestartOrRereadRequest(started_rome_date=date(2026, 7, 4)), now_utc=now)
    assert r_rst1.abandoned_attempt is not None and r_rst1.abandoned_attempt.unlogged_pages == 40
    assert r_rst1.summary_item is not None and r_rst1.summary_item.current_cycle_number == 2 and r_rst1.summary_item.current_page == 0

    # Tentativo 2: 50p senza sessione -> secondo abbandono -> ricomincia (ciclo 3)
    update_book_progress_sync(db_session, user_id=u.id, work_id=w.id, payload=BookProgressUpdateRequest(unit="pages", value=50, record_session=False), now_utc=now)
    patch_book_tracking_sync(db_session, user_id=u.id, work_id=w.id, payload=BookTrackingPatchRequest(status="dropped", dropped_rome_date=date(2026, 7, 5)), now_utc=now)
    r_rst2 = restart_book_after_drop_sync(db_session, user_id=u.id, work_id=w.id, payload=BookRestartOrRereadRequest(started_rome_date=date(2026, 7, 6)), now_utc=now)
    assert r_rst2.abandoned_attempt is not None and r_rst2.abandoned_attempt.unlogged_pages == 50

    # Ciclo 3: legge 300 pagine e finisce -> 100 + 50 + 300 = 450 pagine totali e 1 solo libro letto!
    complete_book_read_sync(db_session, user_id=u.id, work_id=w.id, payload=BookReadCompleteRequest(finished_rome_date=date(2026, 7, 10)), now_utc=now)
    logs = list(db_session.execute(select(UserBookLog).where(UserBookLog.user_id == u.id, UserBookLog.work_id == w.id)).scalars().all())
    attempts = list(db_session.execute(select(BookAbandonedAttempt).where(BookAbandonedAttempt.user_id == u.id, BookAbandonedAttempt.work_id == w.id)).scalars().all())
    assert len(logs) == 1 and logs[0].cycle_number == 3 and logs[0].residual_pages == 300
    assert len(attempts) == 2
    assert _total_pages_in_db(db_session, u.id, w.id) == (450, 0)


# ============================================================================
# BLOCCO 4B: RILETTURE, PERCENTUALE CON/SENZA TOTALE, MANCANZA TOTALE, FUSO ROME
# ============================================================================

def test_block4b_rereads_percent_missing_total_and_rome_timezone(db_session: Session):
    u = _seed_user(db_session)
    # 1. eBook 333p in percentuale: 33% -> 66% -> 100% = 110 + 110 + 113 = 333 esatto!
    w_pct, (ed_pct,) = _seed_work_with_editions(db_session, "Ebook 333", editions_spec=[("ebook", 333, None)])
    _add_tracking(db_session, u.id, w_pct.id, ed_pct.id, "ebook", "to_read")
    now = datetime(2026, 12, 1, 10, 0, tzinfo=timezone.utc)

    p1 = update_book_progress_sync(db_session, user_id=u.id, work_id=w_pct.id, payload=BookProgressUpdateRequest(unit="percent", value=33.0), now_utc=now)
    p2 = update_book_progress_sync(db_session, user_id=u.id, work_id=w_pct.id, payload=BookProgressUpdateRequest(unit="percent", value=66.0), now_utc=now)
    p3 = update_book_progress_sync(db_session, user_id=u.id, work_id=w_pct.id, payload=BookProgressUpdateRequest(unit="percent", value=100.0), now_utc=now)
    assert p1.session and p2.session and p3.session
    assert p1.session.pages_read + p2.session.pages_read + p3.session.pages_read == 333
    # 100% NON segna letto automaticamente, ma propone "L'hai finito?"
    assert p3.suggest_mark_as_read is True
    assert p3.summary_item is not None and p3.summary_item.status == "reading"
    # Doppio invio posizione uguale = no-op
    p3_dup = update_book_progress_sync(db_session, user_id=u.id, work_id=w_pct.id, payload=BookProgressUpdateRequest(unit="percent", value=100.0), now_utc=now)
    assert p3_dup.changed is False and p3_dup.session is None
    # Posizione più bassa = solo correzione, mai pagine negative; risalire su pagine già registrate NON raddoppia le sessioni
    p_back = update_book_progress_sync(db_session, user_id=u.id, work_id=w_pct.id, payload=BookProgressUpdateRequest(unit="percent", value=80.0), now_utc=now)
    assert p_back.correction_only_applied is True and p_back.session is None
    p_reup = update_book_progress_sync(db_session, user_id=u.id, work_id=w_pct.id, payload=BookProgressUpdateRequest(unit="percent", value=100.0), now_utc=now)
    assert p_reup.session is None and p_reup.correction_only_applied is True
    # Completa lettura 1 + avvia rilettura senza sessioni (ciclo 2) + completa solo anno
    l1 = complete_book_read_sync(db_session, user_id=u.id, work_id=w_pct.id, payload=BookReadCompleteRequest(finished_rome_date=date(2026, 12, 1)), now_utc=now)
    assert l1.log is not None and l1.log.residual_pages == 0
    start_reread_sync(db_session, user_id=u.id, work_id=w_pct.id, payload=BookRestartOrRereadRequest(started_rome_date=date(2026, 12, 1)), now_utc=now)
    l2 = complete_book_read_sync(db_session, user_id=u.id, work_id=w_pct.id, payload=BookReadCompleteRequest(finished_date_precision="year", finished_year=2026), now_utc=now)
    assert l2.log is not None and l2.log.cycle_number == 2 and l2.log.residual_pages == 333 and l2.log.finished_rome_date is None

    # 2. eBook SENZA totale pagine: non inventa pagine; completamento segnala `missing_total_pages=True`;
    #    aggiunta totale dopo NON riscrive log da sola -> ricalcolo esplicito sì!
    w_notot, (ed_notot,) = _seed_work_with_editions(db_session, "No Total", editions_spec=[("ebook", None, None)])
    _add_tracking(db_session, u.id, w_notot.id, ed_notot.id, "ebook", "to_read")
    s_nt = update_book_progress_sync(db_session, user_id=u.id, work_id=w_notot.id, payload=BookProgressUpdateRequest(unit="percent", value=45.5), now_utc=now)
    assert s_nt.session is not None and s_nt.session.pages_read == 0 and s_nt.session.to_percent == 45.5
    c_nt = complete_book_read_sync(db_session, user_id=u.id, work_id=w_notot.id, payload=BookReadCompleteRequest(finished_date_precision="unknown"), now_utc=now)
    assert c_nt.missing_total_pages is True and c_nt.log is not None and c_nt.log.residual_pages == 0
    # Aggiungo totale personale: NON riscrive il log automaticamente!
    patch_book_tracking_sync(db_session, user_id=u.id, work_id=w_notot.id, payload=BookTrackingPatchRequest(total_pages_override=250), now_utc=now)
    refreshed_log = db_session.execute(select(UserBookLog).where(UserBookLog.id == c_nt.log.id)).scalar_one()
    assert refreshed_log.residual_pages == 0
    # Ricalcolo esplicito aggiorna il residuo a 250!
    rec = recalculate_book_log_residual_sync(db_session, user_id=u.id, log_id=c_nt.log.id, payload=BookLogRecalculateRequest(), now_utc=now)
    assert rec.log is not None and rec.log.residual_pages == 250

    # 3. Fuso `Europe/Rome`: 23:30 UTC del 31/12/2025 -> 01/01/2026 ora 0; ora legale marzo e ottobre
    w_tz, (ed_tz,) = _seed_work_with_editions(db_session, "TZ", editions_spec=[("paper", 500, None)])
    _add_tracking(db_session, u.id, w_tz.id, ed_tz.id, "paper", "to_read")
    now_late = datetime(2026, 11, 1, 12, 0, tzinfo=timezone.utc)
    nye = update_book_progress_sync(
        db_session, user_id=u.id, work_id=w_tz.id,
        payload=BookProgressUpdateRequest(unit="pages", value=20, session_date=datetime(2025, 12, 31, 23, 30, tzinfo=timezone.utc)),
        now_utc=now_late,
    )
    assert nye.session is not None and nye.session.session_rome_date == date(2026, 1, 1) and nye.session.session_rome_hour == 0
    dst_spring = update_book_progress_sync(
        db_session, user_id=u.id, work_id=w_tz.id,
        payload=BookProgressUpdateRequest(unit="pages", value=40, session_date=datetime(2026, 3, 29, 1, 30, tzinfo=timezone.utc)),
        now_utc=now_late,
    )
    assert dst_spring.session is not None and dst_spring.session.session_rome_date == date(2026, 3, 29) and dst_spring.session.session_rome_hour == 3
    dst_fall = update_book_progress_sync(
        db_session, user_id=u.id, work_id=w_tz.id,
        payload=BookProgressUpdateRequest(unit="pages", value=60, session_date=datetime(2026, 10, 25, 0, 30, tzinfo=timezone.utc)),
        now_utc=now_late,
    )
    assert dst_fall.session is not None and dst_fall.session.session_rome_date == date(2026, 10, 25) and dst_fall.session.session_rome_hour == 2
    # Data futura rifiutata
    with pytest.raises(HTTPException) as fut_exc:
        update_book_progress_sync(
            db_session, user_id=u.id, work_id=w_tz.id,
            payload=BookProgressUpdateRequest(unit="pages", value=70, session_rome_date=date(2026, 11, 2)),
            now_utc=now_late,
        )
    assert fut_exc.value.status_code == 422


# ============================================================================
# BLOCCO 4B: CORREZIONI, ELIMINAZIONI, RIMOZIONE LIBRO, 403/404, ROLLBACK & MERGE/REVERT
# ============================================================================

def test_block4b_edits_deletes_remove_security_rollback_and_admin_merge(db_session: Session):
    u1 = _seed_user(db_session, "owner_u")
    u2 = _seed_user(db_session, "other_u")
    admin = _seed_user(db_session, "adm_u", is_admin=True)
    w, (ed,) = _seed_work_with_editions(db_session, "Edits", editions_spec=[("paper", 300, None)])
    _add_tracking(db_session, u1.id, w.id, ed.id, "paper", "to_read")
    _add_tracking(db_session, u2.id, w.id, ed.id, "paper", "to_read")
    now = datetime(2026, 8, 20, 10, 0, tzinfo=timezone.utc)

    # Passaggio non ammesso: PATCH status='read' rifiutato
    with pytest.raises(HTTPException) as e_read:
        patch_book_tracking_sync(db_session, user_id=u1.id, work_id=w.id, payload=BookTrackingPatchRequest(status="read"), now_utc=now)
    assert e_read.value.status_code == 422

    # Sessione 1 (100p) -> modifica sessione su lettura aperta -> position_mismatch=True senza spostare current_page!
    s1 = update_book_progress_sync(db_session, user_id=u1.id, work_id=w.id, payload=BookProgressUpdateRequest(unit="pages", value=100, session_rome_date=date(2026, 8, 1)), now_utc=now)
    assert s1.session is not None
    upd_s = update_book_session_sync(db_session, user_id=u1.id, session_id=s1.session.id, payload=BookSessionUpdateRequest(from_page=0, to_page=80), now_utc=now)
    assert upd_s.position_mismatch is True
    assert upd_s.summary_item is not None and upd_s.summary_item.current_page == 100

    # Sicurezza: u2 riceve 403 sulla sessione di u1
    with pytest.raises(HTTPException) as e_403:
        update_book_session_sync(db_session, user_id=u2.id, session_id=s1.session.id, payload=BookSessionUpdateRequest(pages_read=5), now_utc=now)
    assert e_403.value.status_code == 403

    # Completa ciclo 1 (fine prima dell'ultima sessione = 422!)
    with pytest.raises(HTTPException) as e_fin:
        complete_book_read_sync(db_session, user_id=u1.id, work_id=w.id, payload=BookReadCompleteRequest(finished_rome_date=date(2026, 7, 30)), now_utc=now)
    assert e_fin.value.status_code == 422

    c1 = complete_book_read_sync(db_session, user_id=u1.id, work_id=w.id, payload=BookReadCompleteRequest(finished_rome_date=date(2026, 8, 5), rating=9.0, private_notes="Mia nota segreta"), now_utc=now)
    assert c1.log is not None and c1.log.residual_pages == 220  # 80 + 220 = 300

    # Elimina sessione 1 (80p) da lettura completata -> residuo ricalcolato a 300 (totale resta 300!)
    del_s = delete_book_session_sync(db_session, user_id=u1.id, session_id=s1.session.id, now_utc=now)
    assert del_s.log is not None and del_s.log.residual_pages == 300 and del_s.log.has_reading_sessions is False

    # Modifica lettura finita + verifica 403 per u2
    update_book_log_sync(db_session, user_id=u1.id, log_id=c1.log.id, payload=BookLogUpdateRequest(rating=10.0, notes="Ottimo", review_visibility="public"), now_utc=now)
    with pytest.raises(HTTPException) as e_log_403:
        update_book_log_sync(db_session, user_id=u2.id, log_id=c1.log.id, payload=BookLogUpdateRequest(rating=2.0), now_utc=now)
    assert e_log_403.value.status_code == 403

    # Avvia rilettura (ciclo 2) + sessione 2 + completa ciclo 2
    start_reread_sync(db_session, user_id=u1.id, work_id=w.id, payload=BookRestartOrRereadRequest(started_rome_date=date(2026, 8, 6)), now_utc=now)
    update_book_progress_sync(db_session, user_id=u1.id, work_id=w.id, payload=BookProgressUpdateRequest(unit="pages", value=120, session_rome_date=date(2026, 8, 7)), now_utc=now)
    c2 = complete_book_read_sync(db_session, user_id=u1.id, work_id=w.id, payload=BookReadCompleteRequest(finished_rome_date=date(2026, 8, 10)), now_utc=now)
    assert c2.log is not None

    # Elimina lettura ciclo CORRENTE (c2) -> torna 'reading' conservando la sessione del ciclo 2!
    prev_c2 = preview_delete_book_log_sync(db_session, user_id=u1.id, log_id=c2.log.id)
    assert prev_c2.is_current_cycle is True and prev_c2.will_reopen_to_reading is True and prev_c2.sessions_to_delete_count == 0
    del_c2 = delete_book_log_sync(db_session, user_id=u1.id, log_id=c2.log.id, now_utc=now)
    assert del_c2.reopened_to_reading is True
    assert del_c2.summary_item is not None and del_c2.summary_item.status == "reading" and del_c2.summary_item.current_page == 120

    # Elimina lettura ciclo VECCHIO (c1): senza confirm -> 409; con confirm=True -> elimina c1
    prev_c1 = preview_delete_book_log_sync(db_session, user_id=u1.id, log_id=c1.log.id)
    assert prev_c1.is_current_cycle is False and prev_c1.requires_confirmation is True
    with pytest.raises(HTTPException) as e_conf:
        delete_book_log_sync(db_session, user_id=u1.id, log_id=c1.log.id, confirm=False, now_utc=now)
    assert e_conf.value.status_code == 409
    delete_book_log_sync(db_session, user_id=u1.id, log_id=c1.log.id, confirm=True, now_utc=now)

    # Rimozione libro dalla libreria con storico (1 sessione + 1 citazione) -> preview + 409 senza confirm + rimozione pulita
    db_session.add(BookQuote(user_id=u1.id, work_id=w.id, quote_text="Una citazione"))
    db_session.commit()
    rm_prev = preview_remove_book_sync(db_session, user_id=u1.id, work_id=w.id)
    assert rm_prev.requires_confirmation is True and rm_prev.sessions_count == 1 and rm_prev.quotes_count == 1
    with pytest.raises(HTTPException) as e_rm:
        remove_book_from_library_sync(db_session, user_id=u1.id, work_id=w.id, confirm=False)
    assert e_rm.value.status_code == 409
    rm_ok = remove_book_from_library_sync(db_session, user_id=u1.id, work_id=w.id, confirm=True)
    assert rm_ok.removed_from_library is True and rm_ok.summary_item is None
    # Catalogo comune, dati di u2 e storico di u1 restano intatti (come Film/Serie TV)
    assert db_session.get(BookWork, w.id) is not None
    assert db_session.execute(select(UserBookTracking).where(UserBookTracking.user_id == u2.id, UserBookTracking.work_id == w.id)).scalar_one_or_none() is not None
    assert db_session.execute(select(BookQuote).where(BookQuote.user_id == u1.id, BookQuote.work_id == w.id)).scalar_one_or_none() is not None

    # Errore simulato a metà transazione -> rollback pulito senza modifiche parziali
    w_rb, (ed_rb,) = _seed_work_with_editions(db_session, "Rollback", editions_spec=[("paper", 200, None)])
    _add_tracking(db_session, u1.id, w_rb.id, ed_rb.id, "paper", "to_read")
    orig_commit = db_session.commit

    def _boom():
        db_session.rollback()
        raise RuntimeError("Simulated mid-tx failure")

    db_session.commit = _boom  # type: ignore[method-assign]
    with pytest.raises(RuntimeError):
        update_book_progress_sync(db_session, user_id=u1.id, work_id=w_rb.id, payload=BookProgressUpdateRequest(unit="pages", value=50), now_utc=now)
    db_session.commit = orig_commit  # type: ignore[method-assign]
    tr_rb = db_session.execute(select(UserBookTracking).where(UserBookTracking.user_id == u1.id, UserBookTracking.work_id == w_rb.id)).scalar_one()
    assert tr_rb.status == "to_read" and tr_rb.current_page == 0
    assert db_session.execute(select(UserBookReadingSession).where(UserBookReadingSession.work_id == w_rb.id)).all() == []

    # Compatibilità Admin merge + revert con dati creati dal Blocco 4B
    w_src, (ed_src,) = _seed_work_with_editions(db_session, "Src Merge", editions_spec=[("paper", 250, None)])
    w_tgt, (ed_tgt,) = _seed_work_with_editions(db_session, "Tgt Merge", editions_spec=[("paper", 300, None)])
    _add_tracking(db_session, u1.id, w_src.id, ed_src.id, "paper", "to_read")
    _add_tracking(db_session, u1.id, w_tgt.id, ed_tgt.id, "paper", "to_read")
    update_book_progress_sync(db_session, user_id=u1.id, work_id=w_src.id, payload=BookProgressUpdateRequest(unit="pages", value=90, session_rome_date=date(2026, 8, 1)), now_utc=now)
    patch_book_tracking_sync(db_session, user_id=u1.id, work_id=w_src.id, payload=BookTrackingPatchRequest(status="dropped", dropped_rome_date=date(2026, 8, 2)), now_utc=now)
    restart_book_after_drop_sync(db_session, user_id=u1.id, work_id=w_src.id, payload=BookRestartOrRereadRequest(started_rome_date=date(2026, 8, 3)), now_utc=now)
    update_book_progress_sync(db_session, user_id=u1.id, work_id=w_tgt.id, payload=BookProgressUpdateRequest(unit="pages", value=110, session_rome_date=date(2026, 8, 4)), now_utc=now)

    merged = merge_book_works(db_session, admin_user_id=admin.id, source_work_id=w_src.id, target_work_id=w_tgt.id)
    # Uso del vecchio ID unito (w_src.id) su un'azione 4B -> reindirizza automaticamente a w_tgt.id!
    redir_res = update_book_progress_sync(db_session, user_id=u1.id, work_id=w_src.id, payload=BookProgressUpdateRequest(unit="pages", value=130, session_rome_date=date(2026, 8, 5)), now_utc=now)
    assert redir_res.work_id == w_tgt.id and redir_res.redirected_from_work_id == w_src.id

    revert_merge_ledger_entry(db_session, admin_user_id=admin.id, ledger_id=merged.ledger_id)
    assert db_session.get(BookWork, w_src.id).merged_into_work_id is None
    assert db_session.execute(select(BookAbandonedAttempt).where(BookAbandonedAttempt.user_id == u1.id, BookAbandonedAttempt.work_id == w_src.id)).scalar_one_or_none() is not None


def test_block4b_route_order_static_logs_and_sessions_before_work_id():
    """Verifica che le rotte statiche `/logs/...` e `/sessions/...` siano montate PRIMA di `/{work_id}`."""
    from backend.domains.trackers.book_router import router as books_router

    paths = [getattr(r, "path", "") for r in books_router.routes]
    idx_work = paths.index("/trackers/books/{work_id}")
    for static_p in (
        "/trackers/books/summary",
        "/trackers/books/logs/{log_id}/delete-preview",
        "/trackers/books/logs/{log_id}/recalculate-residual",
        "/trackers/books/logs/{log_id}",
        "/trackers/books/sessions/{session_id}",
    ):
        assert static_p in paths, f"Manca rotta {static_p}"
        assert paths.index(static_p) < idx_work, f"Rotta statica {static_p} dopo /{{work_id}}"
