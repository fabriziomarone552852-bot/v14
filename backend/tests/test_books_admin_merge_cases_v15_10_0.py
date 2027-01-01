"""
Test Parte 1 Punto 2: 16 casi separati e nominati per unione, separazione e annullamento Admin Libri.
Per ogni caso verifica righe e valori PRIMA dell'unione, DOPO l'unione e DOPO l'annullamento.

Casi coperti (16 test distinti):
 1. utenti diversi
 2. stesso utente su entrambe le Opere
 3. cicli uguali
 4. due letture in corso
 5. riletture
 6. abbandoni
 7. stesso formato posseduto
 8. stessa lista
 9. stessa saga
10. catena A -> B -> C
11. dati aggiunti dopo l'unione
12. dati MODIFICATI dopo l'unione
13. errore a metà (rollback integrale)
14. doppio tocco su PostgreSQL 17 (test-smart)
15. due Admin insieme su PostgreSQL 17 (test-smart)
16. separazione edizione e annullamento
"""
from __future__ import annotations

import asyncio
from concurrent.futures import ThreadPoolExecutor
from datetime import date, datetime, timezone
from decimal import Decimal
import uuid

from fastapi import HTTPException
import pytest
from sqlalchemy import create_engine, func, select, text
from sqlalchemy.orm import Session, sessionmaker
from sqlalchemy.pool import StaticPool

from backend.core.database import Base
from backend.core.models import import_all_models
from backend.domains.admin import (
    books_admin_merge_service as merge_service,
    books_admin_revert_service as revert_service,
    books_admin_split_service as split_service,
)
from backend.domains.trackers import book_ingest_service
from backend.domains.trackers.book_models import (
    BookQuote,
    UserBookLog,
    UserBookReadingSession,
    UserBookTracking,
)
from backend.domains.trackers.book_saga_models import (
    BookSaga,
    BookWorkMergeLedger,
    BookWorkSaga,
)
from backend.domains.trackers.book_work_models import (
    BookAbandonedAttempt,
    BookEdition,
    BookWork,
)
from backend.domains.trackers.book_work_schemas import BookWorkAddRequest, BookWorkExternalInput
from backend.domains.trackers.media_ownership_models import UserMediaOwnership
from backend.domains.trackers.models import MediaList, MediaListItem
from backend.domains.users.models import User

import_all_models()


def _make_sqlite_db():
    engine = create_engine("sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool)
    Base.metadata.create_all(bind=engine)
    SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)
    return engine, SessionLocal


def _seed_base_works(db: Session):
    admin = User(id=1, username="admin_su", email="su@ex.it", password_hash="h", is_superuser=True)
    u1 = User(id=2, username="u1", email="u1@ex.it", password_hash="h", is_superuser=False)
    u2 = User(id=3, username="u2", email="u2@ex.it", password_hash="h", is_superuser=False)
    db.add_all([admin, u1, u2])
    db.flush()

    w_a = BookWork(
        canonical_title="Libro Alfa", normalized_title="libro alfa",
        authors=["Autore Uno"], authors_text="Autore Uno", primary_author_norm="autore uno",
    )
    w_b = BookWork(
        canonical_title="Libro Beta", normalized_title="libro beta",
        authors=["Autore Uno"], authors_text="Autore Uno", primary_author_norm="autore uno",
    )
    db.add_all([w_a, w_b])
    db.flush()

    ed_a = BookEdition(work_id=w_a.id, title="Ed A", format="paper", source="apple_books", apple_track_id="ap_a_1")
    ed_b = BookEdition(work_id=w_b.id, title="Ed B", format="ebook", source="open_library", isbn_13="9788845214219")
    db.add_all([ed_a, ed_b])
    db.commit()
    return admin, u1, u2, w_a, w_b, ed_a, ed_b


# 1. Utenti diversi
def test_merge_case_01_different_users_before_after_revert():
    engine, SL = _make_sqlite_db()
    with SL() as db:
        _, u1, u2, w_a, w_b, ed_a, ed_b = _seed_base_works(db)
        tr1 = UserBookTracking(user_id=u1.id, book_id=None, work_id=w_a.id, edition_id=ed_a.id, status="reading", current_page=45, progress_percent=15.0)
        tr2 = UserBookTracking(user_id=u2.id, book_id=None, work_id=w_b.id, edition_id=ed_b.id, status="read", current_page=300, progress_percent=100.0)
        q1 = BookQuote(user_id=u1.id, book_id=None, work_id=w_a.id, quote_text="Citazione utente 1")
        db.add_all([tr1, tr2, q1])
        db.commit()
        tr1_id, tr2_id, q1_id = tr1.id, tr2.id, q1.id

        before = (tr1.work_id, tr1.current_page, tr2.work_id, tr2.current_page, q1.work_id)
        res = merge_service.merge_book_works(db, source_work_id=w_a.id, target_work_id=w_b.id, admin_user_id=1)
        assert db.get(UserBookTracking, tr1_id).work_id == w_b.id
        assert db.get(UserBookTracking, tr2_id).work_id == w_b.id
        assert db.get(BookQuote, q1_id).work_id == w_b.id

        revert_service.revert_merge_ledger_entry(db, ledger_id=res.ledger_id, admin_user_id=1)
        after = (
            db.get(UserBookTracking, tr1_id).work_id,
            db.get(UserBookTracking, tr1_id).current_page,
            db.get(UserBookTracking, tr2_id).work_id,
            db.get(UserBookTracking, tr2_id).current_page,
            db.get(BookQuote, q1_id).work_id,
        )
        assert after == before
    engine.dispose()


# 2. Stesso utente su entrambe le Opere
def test_merge_case_02_same_user_on_both_works_keeps_most_recent_and_restores_both():
    engine, SL = _make_sqlite_db()
    with SL() as db:
        _, u1, _, w_a, w_b, ed_a, ed_b = _seed_base_works(db)
        t_old = datetime(2026, 11, 1, 10, 0, tzinfo=timezone.utc)
        t_new = datetime(2026, 12, 1, 10, 0, tzinfo=timezone.utc)
        tr_a = UserBookTracking(user_id=u1.id, book_id=None, work_id=w_a.id, edition_id=ed_a.id, status="reading", current_page=90, preferred_format="paper", total_pages_override=310, added_at=t_old, updated_at=t_new)
        tr_b = UserBookTracking(user_id=u1.id, book_id=None, work_id=w_b.id, edition_id=ed_b.id, status="on_hold", current_page=40, preferred_format="ebook", total_pages_override=280, added_at=t_old, updated_at=t_old)
        db.add_all([tr_a, tr_b])
        db.commit()

        res = merge_service.merge_book_works(db, source_work_id=w_a.id, target_work_id=w_b.id, admin_user_id=1)
        merged_tr = db.execute(select(UserBookTracking).where(UserBookTracking.user_id == u1.id, UserBookTracking.work_id == w_b.id)).scalar_one()
        assert merged_tr.status == "reading" and merged_tr.current_page == 90 and merged_tr.edition_id == ed_a.id

        revert_service.revert_merge_ledger_entry(db, ledger_id=res.ledger_id, admin_user_id=1)
        restored_a = db.execute(select(UserBookTracking).where(UserBookTracking.user_id == u1.id, UserBookTracking.work_id == w_a.id)).scalar_one()
        restored_b = db.execute(select(UserBookTracking).where(UserBookTracking.user_id == u1.id, UserBookTracking.work_id == w_b.id)).scalar_one()
        assert (restored_a.status, restored_a.current_page, restored_a.preferred_format, restored_a.total_pages_override) == ("reading", 90, "paper", 310)
        assert (restored_b.status, restored_b.current_page, restored_b.preferred_format, restored_b.total_pages_override) == ("on_hold", 40, "ebook", 280)
    engine.dispose()


# 3. Cicli uguali
def test_merge_case_03_colliding_cycles_renumbered_and_restored():
    engine, SL = _make_sqlite_db()
    with SL() as db:
        _, u1, _, w_a, w_b, ed_a, ed_b = _seed_base_works(db)
        lg_a = UserBookLog(user_id=u1.id, book_id=None, work_id=w_a.id, edition_id=ed_a.id, cycle_number=1, rating=8.0, notes="Log A")
        lg_b = UserBookLog(user_id=u1.id, book_id=None, work_id=w_b.id, edition_id=ed_b.id, cycle_number=1, rating=9.0, notes="Log B")
        s_a = UserBookReadingSession(user_id=u1.id, book_id=None, work_id=w_a.id, edition_id=ed_a.id, cycle_number=1, pages_read=60, session_date=datetime(2026, 12, 1, tzinfo=timezone.utc), session_rome_date=date(2026, 12, 1))
        s_b = UserBookReadingSession(user_id=u1.id, book_id=None, work_id=w_b.id, edition_id=ed_b.id, cycle_number=1, pages_read=70, session_date=datetime(2026, 12, 2, tzinfo=timezone.utc), session_rome_date=date(2026, 12, 2))
        db.add_all([lg_a, lg_b, s_a, s_b])
        db.commit()
        ids = (lg_a.id, lg_b.id, s_a.id, s_b.id)

        res = merge_service.merge_book_works(db, source_work_id=w_a.id, target_work_id=w_b.id, admin_user_id=1)
        assert db.get(UserBookLog, ids[0]).cycle_number == 2
        assert db.get(UserBookReadingSession, ids[2]).cycle_number == 2
        assert db.get(UserBookLog, ids[1]).cycle_number == 1
        assert db.get(UserBookReadingSession, ids[3]).cycle_number == 1

        revert_service.revert_merge_ledger_entry(db, ledger_id=res.ledger_id, admin_user_id=1)
        assert (db.get(UserBookLog, ids[0]).work_id, db.get(UserBookLog, ids[0]).cycle_number) == (w_a.id, 1)
        assert (db.get(UserBookReadingSession, ids[2]).work_id, db.get(UserBookReadingSession, ids[2]).cycle_number) == (w_a.id, 1)
        assert (db.get(UserBookLog, ids[1]).work_id, db.get(UserBookLog, ids[1]).cycle_number) == (w_b.id, 1)
    engine.dispose()


# 4. Due letture in corso
def test_merge_case_04_two_active_readings_keep_sessions_in_separate_cycles_no_page_sum():
    engine, SL = _make_sqlite_db()
    with SL() as db:
        _, u1, _, w_a, w_b, ed_a, ed_b = _seed_base_works(db)
        t1 = datetime(2026, 12, 1, 10, 0, tzinfo=timezone.utc)
        t2 = datetime(2026, 12, 5, 10, 0, tzinfo=timezone.utc)
        tr_a = UserBookTracking(user_id=u1.id, book_id=None, work_id=w_a.id, edition_id=ed_a.id, status="reading", current_cycle_number=1, current_page=80, added_at=t1, updated_at=t2)
        tr_b = UserBookTracking(user_id=u1.id, book_id=None, work_id=w_b.id, edition_id=ed_b.id, status="reading", current_cycle_number=1, current_page=140, added_at=t1, updated_at=t1)
        s_a = UserBookReadingSession(user_id=u1.id, book_id=None, work_id=w_a.id, edition_id=ed_a.id, cycle_number=1, pages_read=80, session_date=t2, session_rome_date=date(2026, 12, 5))
        s_b = UserBookReadingSession(user_id=u1.id, book_id=None, work_id=w_b.id, edition_id=ed_b.id, cycle_number=1, pages_read=140, session_date=t1, session_rome_date=date(2026, 12, 1))
        db.add_all([tr_a, tr_b, s_a, s_b])
        db.commit()
        sa_id, sb_id = s_a.id, s_b.id

        res = merge_service.merge_book_works(db, source_work_id=w_a.id, target_work_id=w_b.id, admin_user_id=1)
        assert db.get(UserBookReadingSession, sa_id).cycle_number != db.get(UserBookReadingSession, sb_id).cycle_number
        assert db.get(UserBookReadingSession, sa_id).pages_read == 80
        assert db.get(UserBookReadingSession, sb_id).pages_read == 140
        tr_live = db.execute(select(UserBookTracking).where(UserBookTracking.user_id == u1.id, UserBookTracking.work_id == w_b.id)).scalar_one()
        assert tr_live.current_page == 80  # mai 80 + 140 = 220!

        revert_service.revert_merge_ledger_entry(db, ledger_id=res.ledger_id, admin_user_id=1)
        assert db.execute(select(UserBookTracking.current_page).where(UserBookTracking.user_id == u1.id, UserBookTracking.work_id == w_a.id)).scalar_one() == 80
        assert db.execute(select(UserBookTracking.current_page).where(UserBookTracking.user_id == u1.id, UserBookTracking.work_id == w_b.id)).scalar_one() == 140
        assert (db.get(UserBookReadingSession, sa_id).work_id, db.get(UserBookReadingSession, sa_id).cycle_number) == (w_a.id, 1)
    engine.dispose()


# 5. Riletture
def test_merge_case_05_rereads_preserve_every_log_without_deletions():
    engine, SL = _make_sqlite_db()
    with SL() as db:
        _, u1, _, w_a, w_b, ed_a, ed_b = _seed_base_works(db)
        logs = [
            UserBookLog(user_id=u1.id, book_id=None, work_id=w_a.id, edition_id=ed_a.id, cycle_number=1, rating=8.0, notes="Prima A"),
            UserBookLog(user_id=u1.id, book_id=None, work_id=w_a.id, edition_id=ed_a.id, cycle_number=2, rating=9.0, notes="Rilettura A"),
            UserBookLog(user_id=u1.id, book_id=None, work_id=w_b.id, edition_id=ed_b.id, cycle_number=1, rating=8.5, notes="Prima B"),
        ]
        db.add_all(logs)
        db.commit()
        before_rows = [(l.id, l.work_id, l.cycle_number, l.rating, l.notes) for l in logs]

        res = merge_service.merge_book_works(db, source_work_id=w_a.id, target_work_id=w_b.id, admin_user_id=1)
        merged_logs = list(db.execute(select(UserBookLog).where(UserBookLog.work_id == w_b.id)).scalars().all())
        assert len(merged_logs) == 3
        assert len({l.cycle_number for l in merged_logs}) == 3

        revert_service.revert_merge_ledger_entry(db, ledger_id=res.ledger_id, admin_user_id=1)
        after_rows = [
            (l.id, l.work_id, l.cycle_number, l.rating, l.notes)
            for l in [db.get(UserBookLog, r[0]) for r in before_rows]
        ]
        assert after_rows == before_rows
    engine.dispose()


# 6. Abbandoni
def test_merge_case_06_abandoned_attempts_colliding_cycle_renumbered_and_restored():
    engine, SL = _make_sqlite_db()
    with SL() as db:
        _, u1, _, w_a, w_b, ed_a, ed_b = _seed_base_works(db)
        ab_a = BookAbandonedAttempt(user_id=u1.id, work_id=w_a.id, edition_id=ed_a.id, cycle_number=1, stopped_page=50, unlogged_pages=50)
        ab_b = BookAbandonedAttempt(user_id=u1.id, work_id=w_b.id, edition_id=ed_b.id, cycle_number=1, stopped_page=75, unlogged_pages=75)
        db.add_all([ab_a, ab_b])
        db.commit()
        ab_a_id, ab_b_id = ab_a.id, ab_b.id

        res = merge_service.merge_book_works(db, source_work_id=w_a.id, target_work_id=w_b.id, admin_user_id=1)
        a_m = db.get(BookAbandonedAttempt, ab_a_id)
        b_m = db.get(BookAbandonedAttempt, ab_b_id)
        assert a_m.work_id == w_b.id and b_m.work_id == w_b.id
        assert a_m.cycle_number == 2 and b_m.cycle_number == 1

        revert_service.revert_merge_ledger_entry(db, ledger_id=res.ledger_id, admin_user_id=1)
        assert (db.get(BookAbandonedAttempt, ab_a_id).work_id, db.get(BookAbandonedAttempt, ab_a_id).cycle_number, db.get(BookAbandonedAttempt, ab_a_id).unlogged_pages) == (w_a.id, 1, 50)
        assert (db.get(BookAbandonedAttempt, ab_b_id).work_id, db.get(BookAbandonedAttempt, ab_b_id).cycle_number, db.get(BookAbandonedAttempt, ab_b_id).unlogged_pages) == (w_b.id, 1, 75)
    engine.dispose()


# 7. Stesso formato posseduto (generico combina copie; edizioni distinte restano separate — Blocco 7B-4)
def test_merge_case_07_same_owned_format_combines_copies_and_restores_exact_counts():
    engine, SL = _make_sqlite_db()
    with SL() as db:
        _, u1, _, w_a, w_b, ed_a, ed_b = _seed_base_works(db)
        # Due righe generiche (senza edizione) nello stesso formato -> combinano le copie (2+3=5) e ripristinano (2,3)
        o_a = UserMediaOwnership(user_id=u1.id, media_type="book", book_work_id=w_a.id, book_edition_id=None, owned_format="paper", copies_count=2)
        o_b = UserMediaOwnership(user_id=u1.id, media_type="book", book_work_id=w_b.id, book_edition_id=None, owned_format="paper", copies_count=3)
        # Due edizioni distinte nello stesso formato eBook -> restano 2 righe separate senza schiacciarsi!
        o_ea = UserMediaOwnership(user_id=u1.id, media_type="book", book_work_id=w_a.id, book_edition_id=ed_a.id, owned_format="ebook", copies_count=1)
        o_eb = UserMediaOwnership(user_id=u1.id, media_type="book", book_work_id=w_b.id, book_edition_id=ed_b.id, owned_format="ebook", copies_count=2)
        db.add_all([o_a, o_b, o_ea, o_eb])
        db.commit()

        res = merge_service.merge_book_works(db, source_work_id=w_a.id, target_work_id=w_b.id, admin_user_id=1)
        paper_after = list(db.execute(select(UserMediaOwnership).where(UserMediaOwnership.user_id == u1.id, UserMediaOwnership.owned_format == "paper")).scalars().all())
        ebook_after = list(db.execute(select(UserMediaOwnership).where(UserMediaOwnership.user_id == u1.id, UserMediaOwnership.owned_format == "ebook")).scalars().all())
        assert len(paper_after) == 1 and paper_after[0].book_work_id == w_b.id and paper_after[0].copies_count == 5
        assert len(ebook_after) == 2 and sorted(o.copies_count for o in ebook_after) == [1, 2]

        revert_service.revert_merge_ledger_entry(db, ledger_id=res.ledger_id, admin_user_id=1)
        c_a = db.execute(select(UserMediaOwnership.copies_count).where(UserMediaOwnership.book_work_id == w_a.id, UserMediaOwnership.owned_format == "paper")).scalar_one()
        c_b = db.execute(select(UserMediaOwnership.copies_count).where(UserMediaOwnership.book_work_id == w_b.id, UserMediaOwnership.owned_format == "paper")).scalar_one()
        e_a = db.execute(select(UserMediaOwnership.copies_count).where(UserMediaOwnership.book_work_id == w_a.id, UserMediaOwnership.owned_format == "ebook")).scalar_one()
        e_b = db.execute(select(UserMediaOwnership.copies_count).where(UserMediaOwnership.book_work_id == w_b.id, UserMediaOwnership.owned_format == "ebook")).scalar_one()
        assert (c_a, c_b, e_a, e_b) == (2, 3, 1, 2)
    engine.dispose()


# 8. Stessa lista
def test_merge_case_08_same_personal_list_deduped_and_restored():
    engine, SL = _make_sqlite_db()
    with SL() as db:
        _, u1, _, w_a, w_b, _, _ = _seed_base_works(db)
        ml = MediaList(user_id=u1.id, name="Preferiti", visibility="private")
        db.add(ml)
        db.flush()
        db.add(MediaListItem(list_id=ml.id, media_type="book", book_id=None, book_work_id=w_a.id, sort_order=1))
        db.add(MediaListItem(list_id=ml.id, media_type="book", book_id=None, book_work_id=w_b.id, sort_order=2))
        db.commit()

        res = merge_service.merge_book_works(db, source_work_id=w_a.id, target_work_id=w_b.id, admin_user_id=1)
        items_m = list(db.execute(select(MediaListItem).where(MediaListItem.list_id == ml.id)).scalars().all())
        assert len(items_m) == 1 and items_m[0].book_work_id == w_b.id

        revert_service.revert_merge_ledger_entry(db, ledger_id=res.ledger_id, admin_user_id=1)
        items_r = sorted(
            (i.book_work_id, i.sort_order)
            for i in db.execute(select(MediaListItem).where(MediaListItem.list_id == ml.id)).scalars().all()
        )
        assert items_r == sorted([(w_a.id, 1), (w_b.id, 2)])
    engine.dispose()


# 9. Stessa saga
def test_merge_case_09_same_saga_deduped_and_restored_with_position():
    engine, SL = _make_sqlite_db()
    with SL() as db:
        _, _, _, w_a, w_b, _, _ = _seed_base_works(db)
        saga = BookSaga(name="Saga Test", normalized_name="saga test")
        db.add(saga)
        db.flush()
        db.add(BookWorkSaga(saga_id=saga.id, work_id=w_a.id, position=Decimal("1.50"), position_label="1.5"))
        db.add(BookWorkSaga(saga_id=saga.id, work_id=w_b.id, position=Decimal("1.00"), position_label="1"))
        db.commit()

        res = merge_service.merge_book_works(db, source_work_id=w_a.id, target_work_id=w_b.id, admin_user_id=1)
        links_m = list(db.execute(select(BookWorkSaga).where(BookWorkSaga.saga_id == saga.id)).scalars().all())
        assert len(links_m) == 1 and links_m[0].work_id == w_b.id

        revert_service.revert_merge_ledger_entry(db, ledger_id=res.ledger_id, admin_user_id=1)
        links_r = {
            sl.work_id: (sl.position, sl.position_label)
            for sl in db.execute(select(BookWorkSaga).where(BookWorkSaga.saga_id == saga.id)).scalars().all()
        }
        assert links_r == {w_a.id: (Decimal("1.50"), "1.5"), w_b.id: (Decimal("1.00"), "1")}
    engine.dispose()


# 10. Catena A -> B -> C
def test_merge_case_10_chain_a_b_c_resolves_to_c_and_enforces_reverse_revert():
    engine, SL = _make_sqlite_db()
    with SL() as db:
        admin, _, _, w_a, w_b, ed_a, _ = _seed_base_works(db)
        w_c = BookWork(canonical_title="Libro Gamma", normalized_title="libro gamma", authors=["Autore Uno"], primary_author_norm="autore uno")
        db.add(w_c)
        db.commit()

        m_ab = merge_service.merge_book_works(db, source_work_id=w_a.id, target_work_id=w_b.id, admin_user_id=1)
        m_bc = merge_service.merge_book_works(db, source_work_id=w_b.id, target_work_id=w_c.id, admin_user_id=1)

        # Vecchio ID Opera A e vecchio apple_track_id di A puntano entrambi a C
        via_id = asyncio.run(book_ingest_service.add_book_work(db, admin, BookWorkAddRequest(existing_work_id=w_a.id)))
        assert via_id.work_id == w_c.id
        via_src = asyncio.run(
            book_ingest_service.add_book_work(
                db, admin, BookWorkAddRequest(external_data=BookWorkExternalInput(source="apple_books", apple_track_id="ap_a_1", title="Ed A"))
            )
        )
        assert via_src.work_id == w_c.id

        # Annullamento fuori ordine (A->B prima di B->C) bloccato con 409
        with pytest.raises(HTTPException) as exc:
            revert_service.revert_merge_ledger_entry(db, ledger_id=m_ab.ledger_id, admin_user_id=1)
        assert exc.value.status_code == 409

        # Ordine inverso corretto: prima B->C poi A->B
        revert_service.revert_merge_ledger_entry(db, ledger_id=m_bc.ledger_id, admin_user_id=1)
        revert_service.revert_merge_ledger_entry(db, ledger_id=m_ab.ledger_id, admin_user_id=1)
        assert db.get(BookWork, w_a.id).merged_into_work_id is None
        assert db.get(BookWork, w_b.id).merged_into_work_id is None
        assert db.get(BookEdition, ed_a.id).work_id == w_a.id
    engine.dispose()


# 11. Dati aggiunti dopo l'unione
def test_merge_case_11_data_added_after_merge_is_preserved_on_revert():
    engine, SL = _make_sqlite_db()
    with SL() as db:
        _, u1, u2, w_a, w_b, ed_a, ed_b = _seed_base_works(db)
        db.add(UserBookTracking(user_id=u1.id, book_id=None, work_id=w_a.id, edition_id=ed_a.id, status="reading", current_page=30))
        db.commit()

        res = merge_service.merge_book_works(db, source_work_id=w_a.id, target_work_id=w_b.id, admin_user_id=1)
        new_log = UserBookLog(user_id=u1.id, book_id=None, work_id=w_b.id, edition_id=ed_b.id, cycle_number=3, rating=9.5, notes="Aggiunto dopo")
        new_sess = UserBookReadingSession(user_id=u1.id, book_id=None, work_id=w_b.id, edition_id=ed_b.id, cycle_number=3, pages_read=100, session_date=datetime(2026, 12, 20, tzinfo=timezone.utc), session_rome_date=date(2026, 12, 20))
        new_quote = BookQuote(user_id=u2.id, book_id=None, work_id=w_b.id, quote_text="Nuova citazione")
        db.add_all([new_log, new_sess, new_quote])
        db.commit()
        new_ids = (new_log.id, new_sess.id, new_quote.id)

        revert_service.revert_merge_ledger_entry(db, ledger_id=res.ledger_id, admin_user_id=1)
        assert db.get(UserBookLog, new_ids[0]).work_id == w_b.id and db.get(UserBookLog, new_ids[0]).notes == "Aggiunto dopo"
        assert db.get(UserBookReadingSession, new_ids[1]).work_id == w_b.id and db.get(UserBookReadingSession, new_ids[1]).pages_read == 100
        assert db.get(BookQuote, new_ids[2]).work_id == w_b.id and db.get(BookQuote, new_ids[2]).quote_text == "Nuova citazione"
    engine.dispose()


# 12. Dati MODIFICATI dopo l'unione
def test_merge_case_12_data_modified_after_merge_is_preserved_on_revert():
    """
    Copre tutte le modifiche post-unione:
    - tracking sovrapposto (`source_won=True`) modificato su un campo NON nella vecchia firma a 6 campi
      (es. `total_pages_override` / `preferred_format`) -> DEVE sopravvivere al revert!
    - tracking spostato con offset ciclo (`moved_tracking_ids`) il cui `current_cycle_number` è avanzato dopo il merge;
    - log spostato modificato (voto e note);
    - citazione spostata modificata;
    - possesso combinato modificato (copie aumentate dopo il merge).
    """
    engine, SL = _make_sqlite_db()
    with SL() as db:
        _, u1, u2, w_a, w_b, ed_a, ed_b = _seed_base_works(db)
        t1 = datetime(2026, 12, 1, 10, 0, tzinfo=timezone.utc)
        t2 = datetime(2026, 12, 5, 10, 0, tzinfo=timezone.utc)

        # u1 su entrambe (source_won=True)
        tr_u1_a = UserBookTracking(user_id=u1.id, book_id=None, work_id=w_a.id, edition_id=ed_a.id, status="reading", current_page=80, preferred_format="paper", total_pages_override=300, added_at=t1, updated_at=t2)
        tr_u1_b = UserBookTracking(user_id=u1.id, book_id=None, work_id=w_b.id, edition_id=ed_b.id, status="to_read", current_page=0, preferred_format="ebook", total_pages_override=250, added_at=t1, updated_at=t1)
        # u2: tracking solo su A + vecchio log su B (così off=1)
        tr_u2_a = UserBookTracking(user_id=u2.id, book_id=None, work_id=w_a.id, edition_id=ed_a.id, status="reading", current_cycle_number=1, current_page=20)
        lg_u2_b = UserBookLog(user_id=u2.id, book_id=None, work_id=w_b.id, edition_id=ed_b.id, cycle_number=1, rating=7.0, notes="Vecchio B")
        lg_u1_a = UserBookLog(user_id=u1.id, book_id=None, work_id=w_a.id, edition_id=ed_a.id, cycle_number=1, rating=8.0, notes="Nota prima")
        q_u1_a = BookQuote(user_id=u1.id, book_id=None, work_id=w_a.id, quote_text="Testo prima")
        o_a = UserMediaOwnership(user_id=u1.id, media_type="book", book_work_id=w_a.id, book_edition_id=None, owned_format="paper", copies_count=1)
        o_b = UserMediaOwnership(user_id=u1.id, media_type="book", book_work_id=w_b.id, book_edition_id=None, owned_format="paper", copies_count=2)
        db.add_all([tr_u1_a, tr_u1_b, tr_u2_a, lg_u2_b, lg_u1_a, q_u1_a, o_a, o_b])
        db.commit()
        tr_u1_b_id, tr_u2_a_id, lg_u1_a_id, q_u1_a_id, o_b_id = tr_u1_b.id, tr_u2_a.id, lg_u1_a.id, q_u1_a.id, o_b.id

        res = merge_service.merge_book_works(db, source_work_id=w_a.id, target_work_id=w_b.id, admin_user_id=1)

        # Modifiche DOPO l'unione:
        tr1_live = db.get(UserBookTracking, tr_u1_b_id)
        tr1_live.total_pages_override = 444  # modifica solo campo extra (senza toccare pagina/stato!)
        tr1_live.preferred_format = "audiobook"
        tr2_live = db.get(UserBookTracking, tr_u2_a_id)
        assert tr2_live.current_cycle_number == 2
        tr2_live.current_cycle_number = 3  # u2 ha avviato una nuova rilettura dopo l'unione!
        tr2_live.current_page = 125
        db.get(UserBookLog, lg_u1_a_id).rating = 10.0
        db.get(UserBookLog, lg_u1_a_id).notes = "Nota modificata dopo unione"
        db.get(BookQuote, q_u1_a_id).quote_text = "Testo modificato dopo unione"
        db.get(UserMediaOwnership, o_b_id).copies_count = 5  # era 3 (2+1), aggiunte 2 copie dopo unione
        db.commit()

        revert_service.revert_merge_ledger_entry(db, ledger_id=res.ledger_id, admin_user_id=1)

        # Verifica che TUTTE le modifiche post-unione siano conservate!
        tr1_after = db.get(UserBookTracking, tr_u1_b_id)
        assert tr1_after.total_pages_override == 444
        assert tr1_after.preferred_format == "audiobook"
        tr2_after = db.get(UserBookTracking, tr_u2_a_id)
        assert tr2_after.work_id == w_a.id
        assert tr2_after.current_cycle_number == 2  # 3 - off(1) = 2 (avanzamento post-unione preservato!)
        assert tr2_after.current_page == 125
        assert db.get(UserBookLog, lg_u1_a_id).rating == 10.0
        assert db.get(UserBookLog, lg_u1_a_id).notes == "Nota modificata dopo unione"
        assert db.get(BookQuote, q_u1_a_id).quote_text == "Testo modificato dopo unione"
        own_b_after = db.get(UserMediaOwnership, o_b_id).copies_count
        own_a_after = db.execute(select(UserMediaOwnership.copies_count).where(UserMediaOwnership.book_work_id == w_a.id)).scalar_one()
        assert own_b_after == 4 and own_a_after == 1  # totale 5 preservato!
    engine.dispose()


# 13. Errore a metà
def test_merge_case_13_mid_transaction_error_leaves_zero_changes():
    engine, SL = _make_sqlite_db()
    with SL() as db:
        _, u1, _, w_a, w_b, ed_a, _ = _seed_base_works(db)
        tr = UserBookTracking(user_id=u1.id, book_id=None, work_id=w_a.id, edition_id=ed_a.id, status="reading", current_page=55)
        db.add(tr)
        db.commit()
        tr_id = tr.id

        def _fail():
            raise RuntimeError("boom_mid_merge")

        with pytest.raises(RuntimeError, match="boom_mid_merge"):
            merge_service.merge_book_works(db, source_work_id=w_a.id, target_work_id=w_b.id, admin_user_id=1, _fail_after_step_for_test=_fail)

        assert db.get(BookWork, w_a.id).merged_into_work_id is None
        assert db.get(BookEdition, ed_a.id).work_id == w_a.id
        assert db.get(UserBookTracking, tr_id).work_id == w_a.id
        assert db.scalar(select(func.count(BookWorkMergeLedger.id))) == 0
    engine.dispose()


def _pg17_session_factory_or_skip():
    from backend.core.database import SessionLocal as PgSessionLocal, engine as pg_engine

    if pg_engine.dialect.name != "postgresql":
        pytest.skip("Richiede PostgreSQL 17 (test-smart)")
    return PgSessionLocal


# 14. Doppio tocco su PostgreSQL 17 (test-smart)
def test_merge_case_14_pg17_double_tap_idempotent_and_clean():
    PgSessionLocal = _pg17_session_factory_or_skip()
    tag = uuid.uuid4().hex[:8]
    created_works = []
    with PgSessionLocal() as db:
        admin_id = db.execute(select(User.id).order_by(User.id.asc()).limit(1)).scalar_one()
        w1 = BookWork(canonical_title=f"DT1_{tag}", normalized_title=f"dt1_{tag}", authors=["A"], primary_author_norm="a")
        w2 = BookWork(canonical_title=f"DT2_{tag}", normalized_title=f"dt2_{tag}", authors=["A"], primary_author_norm="a")
        db.add_all([w1, w2])
        db.commit()
        created_works = [w1.id, w2.id]

    try:
        with PgSessionLocal() as db:
            r1 = merge_service.merge_book_works(db, source_work_id=created_works[0], target_work_id=created_works[1], admin_user_id=admin_id)
            r2 = merge_service.merge_book_works(db, source_work_id=created_works[0], target_work_id=created_works[1], admin_user_id=admin_id)
            assert r1.already_merged is False
            assert r2.already_merged is True
            assert r1.ledger_id == r2.ledger_id

            # Doppio annullamento idempotente
            rv1 = revert_service.revert_merge_ledger_entry(db, ledger_id=r1.ledger_id, admin_user_id=admin_id)
            rv2 = revert_service.revert_merge_ledger_entry(db, ledger_id=r1.ledger_id, admin_user_id=admin_id)
            assert rv1.already_reverted is False and rv2.already_reverted is True
            assert db.get(BookWork, created_works[0]).merged_into_work_id is None
    finally:
        with PgSessionLocal() as db:
            db.execute(text("DELETE FROM book_work_merge_ledger WHERE target_work_id IN (:a, :b) OR source_work_id IN (:a, :b)"), {"a": created_works[0], "b": created_works[1]})
            db.execute(text("UPDATE book_works SET merged_into_work_id = NULL WHERE id IN (:a, :b)"), {"a": created_works[0], "b": created_works[1]})
            db.execute(text("DELETE FROM book_works WHERE id IN (:a, :b)"), {"a": created_works[0], "b": created_works[1]})
            db.commit()


# 15. Due Admin insieme su PostgreSQL 17 (test-smart)
def test_merge_case_15_pg17_two_admins_simultaneous_merge_safe():
    PgSessionLocal = _pg17_session_factory_or_skip()
    tag = uuid.uuid4().hex[:8]
    created_works = []
    with PgSessionLocal() as db:
        admin_ids = list(db.execute(select(User.id).order_by(User.id.asc()).limit(2)).scalars().all())
        a1 = admin_ids[0]
        a2 = admin_ids[1] if len(admin_ids) > 1 else admin_ids[0]
        w1 = BookWork(canonical_title=f"C1_{tag}", normalized_title=f"c1_{tag}", authors=["A"], primary_author_norm="a")
        w2 = BookWork(canonical_title=f"C2_{tag}", normalized_title=f"c2_{tag}", authors=["A"], primary_author_norm="a")
        db.add_all([w1, w2])
        db.flush()
        db.add(BookEdition(work_id=w1.id, title=f"EdC1_{tag}", format="paper", source="manual"))
        db.commit()
        created_works = [w1.id, w2.id]

    try:
        def _worker(uid: int):
            with PgSessionLocal() as s:
                return merge_service.merge_book_works(s, source_work_id=created_works[0], target_work_id=created_works[1], admin_user_id=uid)

        with ThreadPoolExecutor(max_workers=2) as pool:
            f1 = pool.submit(_worker, a1)
            f2 = pool.submit(_worker, a2)
            out1, out2 = f1.result(), f2.result()

        assert out1.ledger_id == out2.ledger_id
        assert sorted([out1.already_merged, out2.already_merged]) == [False, True]
        with PgSessionLocal() as db:
            cnt = db.scalar(select(func.count(BookWorkMergeLedger.id)).where(BookWorkMergeLedger.source_work_id == created_works[0]))
            assert cnt == 1
    finally:
        with PgSessionLocal() as db:
            db.execute(text("DELETE FROM book_work_merge_ledger WHERE target_work_id IN (:a, :b) OR source_work_id IN (:a, :b)"), {"a": created_works[0], "b": created_works[1]})
            db.execute(text("DELETE FROM book_editions WHERE work_id IN (:a, :b)"), {"a": created_works[0], "b": created_works[1]})
            db.execute(text("UPDATE book_works SET merged_into_work_id = NULL WHERE id IN (:a, :b)"), {"a": created_works[0], "b": created_works[1]})
            db.execute(text("DELETE FROM book_works WHERE id IN (:a, :b)"), {"a": created_works[0], "b": created_works[1]})
            db.commit()


# 16. Separazione edizione e annullamento
def test_merge_case_16_split_edition_and_revert_before_after_comparison():
    engine, SL = _make_sqlite_db()
    with SL() as db:
        _, u1, _, _, w_b, _, ed_b = _seed_base_works(db)
        ed_split = BookEdition(work_id=w_b.id, title="Edizione Audiolibro", format="audiobook", source="manual")
        db.add(ed_split)
        db.flush()
        tr = UserBookTracking(user_id=u1.id, book_id=None, work_id=w_b.id, edition_id=ed_split.id, status="reading", current_minutes=120)
        lg = UserBookLog(user_id=u1.id, book_id=None, work_id=w_b.id, edition_id=ed_split.id, cycle_number=1, rating=8.5, notes="Log audio")
        own = UserMediaOwnership(user_id=u1.id, media_type="book", book_work_id=w_b.id, book_edition_id=ed_split.id, owned_format="audiobook", copies_count=1)
        db.add_all([tr, lg, own])
        db.commit()
        ids = (ed_split.id, tr.id, lg.id, own.id)

        before = (ed_split.work_id, tr.work_id, tr.current_minutes, lg.work_id, lg.rating, own.book_work_id)
        prev = split_service.preview_split_editions(db, w_b.id, [ids[0]])
        assert prev.remaining_editions_count == 1 and prev.counts.users_affected == 1

        sp = split_service.split_book_editions(db, source_work_id=w_b.id, edition_ids=[ids[0]], admin_user_id=1, new_canonical_title="Libro Audio Separato")
        new_wid = sp.target_work_id
        assert db.get(BookEdition, ids[0]).work_id == new_wid
        assert db.get(UserBookTracking, ids[1]).work_id == new_wid
        assert db.get(UserBookLog, ids[2]).work_id == new_wid
        assert db.get(UserMediaOwnership, ids[3]).book_work_id == new_wid

        revert_service.revert_merge_ledger_entry(db, ledger_id=sp.ledger_id, admin_user_id=1)
        after = (
            db.get(BookEdition, ids[0]).work_id,
            db.get(UserBookTracking, ids[1]).work_id,
            db.get(UserBookTracking, ids[1]).current_minutes,
            db.get(UserBookLog, ids[2]).work_id,
            db.get(UserBookLog, ids[2]).rating,
            db.get(UserMediaOwnership, ids[3]).book_work_id,
        )
        assert after == before
        assert db.get(BookWork, new_wid).merged_into_work_id == w_b.id
    engine.dispose()
