"""
Prova automatica con 520 sequenze casuali ripetibili (SEED=20261229) + test di concorrenza
su PostgreSQL 17 (`test-smart`) per doppio tocco e due dispositivi contemporanei (Blocco 4B).
"""
from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor
from datetime import date, datetime, timedelta, timezone
import os
import random
from typing import List, Tuple

from fastapi import HTTPException
import pytest
from sqlalchemy import create_engine, select
from sqlalchemy.orm import sessionmaker

import backend.main  # noqa: F401
from backend.core.database import Base, SessionLocal as PgSessionLocal
from backend.domains.trackers.book_edition_switch_service import confirm_edition_switch_sync
from backend.domains.trackers.book_logs_manage_service import delete_book_log_sync
from backend.domains.trackers.book_logs_write_service import complete_book_read_sync
from backend.domains.trackers.book_models import (
    UserBookLog,
    UserBookReadingSession,
    UserBookTracking,
)
from backend.domains.trackers.book_progress_schemas import (
    BookEditionSwitchConfirmRequest,
    BookProgressUpdateRequest,
    BookReadCompleteRequest,
    BookRestartOrRereadRequest,
    BookSessionUpdateRequest,
    BookTrackingPatchRequest,
)
from backend.domains.trackers.book_progress_service import update_book_progress_sync
from backend.domains.trackers.book_sessions_write_service import delete_book_session_sync, update_book_session_sync
from backend.domains.trackers.book_state_service import (
    patch_book_tracking_sync,
    restart_book_after_drop_sync,
    resume_book_sync,
    start_reread_sync,
)
from backend.domains.trackers.book_text_utils import extract_primary_author_norm, normalize_book_text
from backend.domains.trackers.book_work_models import BookAbandonedAttempt, BookEdition, BookWork
from backend.domains.users.models import User

RANDOM_SEED = 20261229
NUM_SEQUENCES = 520


def _assert_all_invariants(db, user_id: int, work_id: int, seq_idx: int, step_idx: int) -> None:
    tr = db.execute(select(UserBookTracking).where(UserBookTracking.user_id == user_id, UserBookTracking.work_id == work_id)).scalar_one()
    logs = list(db.execute(select(UserBookLog).where(UserBookLog.user_id == user_id, UserBookLog.work_id == work_id)).scalars().all())
    sessions = list(db.execute(select(UserBookReadingSession).where(UserBookReadingSession.user_id == user_id, UserBookReadingSession.work_id == work_id)).scalars().all())
    attempts = list(db.execute(select(BookAbandonedAttempt).where(BookAbandonedAttempt.user_id == user_id, BookAbandonedAttempt.work_id == work_id)).scalars().all())

    ctx = f"seed={RANDOM_SEED} seq={seq_idx} step={step_idx}"
    assert tr.current_page >= 0, ctx
    assert tr.current_minutes >= 0, ctx
    assert 0.0 <= float(tr.progress_percent or 0.0) <= 100.0, ctx
    assert tr.prior_segments_unlogged_pages >= 0, ctx
    assert tr.prior_segments_unlogged_audio_minutes >= 0, ctx
    assert tr.dropped_unlogged_pages >= 0, ctx
    assert tr.dropped_unlogged_audio_minutes >= 0, ctx

    # Mai stato 'read' senza almeno una riga di lettura per il ciclo corrente
    if tr.status == "read":
        assert any(lg.cycle_number == tr.current_cycle_number for lg in logs), f"status=read without log ({ctx})"

    # Mai letture duplicate sullo stesso ciclo
    log_cycles = [lg.cycle_number for lg in logs]
    assert len(log_cycles) == len(set(log_cycles)), f"duplicate log cycles {log_cycles} ({ctx})"

    # Mai pagine o minuti negativi in sessioni, letture o abbandoni
    for s in sessions:
        assert s.pages_read >= 0, ctx
        assert s.audio_minutes_delta >= 0, ctx
        if s.reading_format == "audiobook":
            assert s.pages_read == 0, ctx
        else:
            assert s.audio_minutes_delta == 0, ctx

    for lg in logs:
        assert lg.residual_pages >= 0, ctx
        assert lg.residual_audio_minutes >= 0, ctx

    for att in attempts:
        assert att.unlogged_pages >= 0, ctx
        assert att.unlogged_audio_minutes >= 0, ctx


def test_block4b_520_randomized_repeatable_sequences():
    """Esegue 520 sequenze casuali ripetibili (SEED=20261229) verificando tutti gli invarianti ad ogni passo."""
    rng = random.Random(RANDOM_SEED)
    engine = create_engine("sqlite:///:memory:", connect_args={"check_same_thread": False})
    Base.metadata.create_all(engine)
    SessionLocal = sessionmaker(bind=engine)
    db = SessionLocal()
    try:
        u = User(username="fuzz_u", email="fuzz@test.it", password_hash="x")
        db.add(u)
        db.flush()

        base_day = date(2026, 1, 1)
        now_ref = datetime(2026, 12, 20, 12, 0, tzinfo=timezone.utc)

        total_actions_executed = 0
        for seq_idx in range(NUM_SEQUENCES):
            w = BookWork(
                canonical_title=f"Fuzz Book {seq_idx}",
                normalized_title=f"fuzz book {seq_idx}",
                authors=["Autore"],
                authors_text="Autore",
                primary_author_norm="autore",
            )
            db.add(w)
            db.flush()
            ed_paper = BookEdition(work_id=w.id, title="Paper", format="paper", page_count=rng.choice([200, 300, 420]), source="manual")
            ed_ebook = BookEdition(work_id=w.id, title="Ebook", format="ebook", page_count=rng.choice([250, 360, None]), source="manual")
            ed_audio = BookEdition(work_id=w.id, title="Audio", format="audiobook", audio_duration_minutes=rng.choice([300, 600, None]), source="manual")
            db.add_all([ed_paper, ed_ebook, ed_audio])
            db.flush()
            editions = [ed_paper, ed_ebook, ed_audio]
            first_ed = rng.choice(editions)
            tr = UserBookTracking(
                user_id=u.id,
                work_id=w.id,
                edition_id=first_ed.id,
                preferred_format=first_ed.format,
                status="to_read",
                progress_unit="minutes" if first_ed.format == "audiobook" else "pages",
            )
            db.add(tr)
            db.commit()

            cur_day = base_day + timedelta(days=rng.randint(0, 20))
            steps = rng.randint(12, 16)
            for step_idx in range(steps):
                total_actions_executed += 1
                cur_day = min(date(2026, 12, 19), cur_day + timedelta(days=rng.randint(0, 2)))
                db.refresh(tr)
                cur_ed = next((e for e in editions if e.id == tr.edition_id), ed_paper)
                action = rng.choice([
                    "progress", "progress", "progress", "progress_no_sess",
                    "switch_ed", "complete", "complete_dup",
                    "pause", "resume", "drop", "restart", "reread",
                    "edit_sess", "del_sess", "del_log",
                ])
                try:
                    if action in ("progress", "progress_no_sess"):
                        fmt = tr.preferred_format or cur_ed.format
                        rec_s = action == "progress"
                        if fmt == "audiobook":
                            if cur_ed.audio_duration_minutes:
                                val = rng.randint(0, cur_ed.audio_duration_minutes)
                                unit = "minutes"
                            else:
                                val = round(rng.uniform(0.0, 100.0), 1)
                                unit = "percent"
                        elif fmt == "ebook" and (cur_ed.page_count is None or rng.random() < 0.5):
                            val = round(rng.uniform(0.0, 100.0), 1)
                            unit = "percent"
                        else:
                            max_p = cur_ed.page_count or 400
                            val = rng.randint(0, max_p)
                            unit = "pages"
                        update_book_progress_sync(
                            db, user_id=u.id, work_id=w.id,
                            payload=BookProgressUpdateRequest(unit=unit, value=val, record_session=rec_s, session_rome_date=cur_day),
                            now_utc=now_ref,
                        )
                    elif action == "switch_ed":
                        target_ed = rng.choice(editions)
                        confirm_edition_switch_sync(
                            db, user_id=u.id, work_id=w.id,
                            payload=BookEditionSwitchConfirmRequest(to_edition_id=target_ed.id),
                            now_utc=now_ref,
                        )
                    elif action in ("complete", "complete_dup"):
                        complete_book_read_sync(
                            db, user_id=u.id, work_id=w.id,
                            payload=BookReadCompleteRequest(finished_rome_date=cur_day),
                            now_utc=now_ref,
                        )
                        if action == "complete_dup":
                            # Doppio tocco immediato: deve essere idempotente!
                            rep = complete_book_read_sync(
                                db, user_id=u.id, work_id=w.id,
                                payload=BookReadCompleteRequest(finished_rome_date=cur_day),
                                now_utc=now_ref,
                            )
                            assert rep.idempotent_replay is True
                    elif action == "pause":
                        patch_book_tracking_sync(db, user_id=u.id, work_id=w.id, payload=BookTrackingPatchRequest(status="on_hold"), now_utc=now_ref)
                    elif action == "resume":
                        resume_book_sync(db, user_id=u.id, work_id=w.id, now_utc=now_ref)
                    elif action == "drop":
                        patch_book_tracking_sync(db, user_id=u.id, work_id=w.id, payload=BookTrackingPatchRequest(status="dropped", dropped_rome_date=cur_day), now_utc=now_ref)
                    elif action == "restart":
                        restart_book_after_drop_sync(db, user_id=u.id, work_id=w.id, payload=BookRestartOrRereadRequest(started_rome_date=cur_day), now_utc=now_ref)
                    elif action == "reread":
                        start_reread_sync(db, user_id=u.id, work_id=w.id, payload=BookRestartOrRereadRequest(started_rome_date=cur_day), now_utc=now_ref)
                    elif action in ("edit_sess", "del_sess"):
                        sess = db.execute(select(UserBookReadingSession).where(UserBookReadingSession.user_id == u.id, UserBookReadingSession.work_id == w.id)).scalars().first()
                        if sess is not None:
                            if action == "del_sess":
                                delete_book_session_sync(db, user_id=u.id, session_id=sess.id, now_utc=now_ref)
                            else:
                                if sess.reading_format == "audiobook":
                                    update_book_session_sync(db, user_id=u.id, session_id=sess.id, payload=BookSessionUpdateRequest(audio_minutes_delta=rng.randint(0, 60)), now_utc=now_ref)
                                else:
                                    update_book_session_sync(db, user_id=u.id, session_id=sess.id, payload=BookSessionUpdateRequest(pages_read=rng.randint(0, 60)), now_utc=now_ref)
                    elif action == "del_log":
                        lg = db.execute(select(UserBookLog).where(UserBookLog.user_id == u.id, UserBookLog.work_id == w.id)).scalars().first()
                        if lg is not None:
                            delete_book_log_sync(db, user_id=u.id, log_id=lg.id, confirm=True, now_utc=now_ref)
                except HTTPException as exc:
                    # Solo errori di dominio attesi (409/422), MAI 500!
                    assert exc.status_code in (409, 422), f"Unexpected HTTP {exc.status_code}: {exc.detail}"
                    db.rollback()

                _assert_all_invariants(db, u.id, w.id, seq_idx, step_idx)

        assert total_actions_executed >= 500 * 12
    finally:
        db.close()
        engine.dispose()


def test_block4b_pg17_concurrent_double_tap_and_two_devices():
    """Su PostgreSQL 17 (`test-smart`): doppio tocco su 'L'ho letto' e due dispositivi in parallelo + pulizia completa."""
    if os.getenv("APP_ENV") != "test":
        pytest.skip("Richiede APP_ENV=test con PostgreSQL 17 (test-smart).")

    setup_db = PgSessionLocal()
    created_work_ids: List[int] = []
    try:
        user = setup_db.execute(select(User).order_by(User.id.asc())).scalars().first()
        assert user is not None, "Nessun utente su test-smart"
        uid = user.id

        # Opera 1: doppio tocco simultaneo su 'L'ho letto' (6 thread concorrenti -> 1 sola lettura!)
        w1 = BookWork(
            canonical_title="PG17 Double Tap Read Complete",
            normalized_title="pg17 double tap read complete",
            authors=["Autore PG17"],
            authors_text="Autore PG17",
            primary_author_norm="autore pg17",
        )
        setup_db.add(w1); setup_db.flush()
        created_work_ids.append(w1.id)
        ed1 = BookEdition(work_id=w1.id, title="Ed PG17", format="paper", page_count=320, source="manual")
        setup_db.add(ed1); setup_db.flush()
        setup_db.add(UserBookTracking(user_id=uid, work_id=w1.id, edition_id=ed1.id, preferred_format="paper", status="reading", current_page=100))

        # Opera 2: due dispositivi inviano progressi simultanei (stessa pagina + avanzamento)
        w2 = BookWork(
            canonical_title="PG17 Two Devices Progress",
            normalized_title="pg17 two devices progress",
            authors=["Autore PG17"],
            authors_text="Autore PG17",
            primary_author_norm="autore pg17",
        )
        setup_db.add(w2); setup_db.flush()
        created_work_ids.append(w2.id)
        ed2 = BookEdition(work_id=w2.id, title="Ed PG17 2", format="paper", page_count=400, source="manual")
        setup_db.add(ed2); setup_db.flush()
        setup_db.add(UserBookTracking(user_id=uid, work_id=w2.id, edition_id=ed2.id, preferred_format="paper", status="to_read"))
        w1_id, w2_id = int(w1.id), int(w2.id)
        setup_db.commit()

        now = datetime(2026, 9, 10, 12, 0, tzinfo=timezone.utc)

        def _hit_complete(_: int) -> Tuple[bool, int]:
            s = PgSessionLocal()
            try:
                res = complete_book_read_sync(
                    s, user_id=uid, work_id=w1_id,
                    payload=BookReadCompleteRequest(finished_rome_date=date(2026, 9, 10)),
                    now_utc=now,
                )
                return res.idempotent_replay, (res.log.id if res.log else 0)
            finally:
                s.close()

        with ThreadPoolExecutor(max_workers=6) as ex:
            comp_results = list(ex.map(_hit_complete, range(6)))

        log_ids = {lid for _, lid in comp_results}
        assert len(log_ids) == 1 and 0 not in log_ids
        assert sum(1 for rep, _ in comp_results if not rep) == 1
        assert sum(1 for rep, _ in comp_results if rep) == 5

        def _hit_progress(target_page: int) -> int:
            s = PgSessionLocal()
            try:
                res = update_book_progress_sync(
                    s, user_id=uid, work_id=w2_id,
                    payload=BookProgressUpdateRequest(unit="pages", value=target_page, session_rome_date=date(2026, 9, 10)),
                    now_utc=now,
                )
                return res.session.pages_read if res.session else 0
            finally:
                s.close()

        # 2 dispositivi inviano entrambi pag. 150 + 2 dispositivi inviano entrambi pag. 250 in parallelo
        with ThreadPoolExecutor(max_workers=4) as ex:
            deltas = list(ex.map(_hit_progress, [150, 150, 250, 250]))

        verify_db = PgSessionLocal()
        try:
            sess_rows = list(verify_db.execute(select(UserBookReadingSession).where(UserBookReadingSession.work_id == w2_id)).scalars().all())
            tr2 = verify_db.execute(select(UserBookTracking).where(UserBookTracking.user_id == uid, UserBookTracking.work_id == w2_id)).scalar_one()
            # In qualsiasi ordine di arrivo di [150, 150, 250, 250], la somma delle sessioni è SEMPRE 250 esatte!
            assert sum(deltas) == sum(r.pages_read for r in sess_rows)
            assert sum(r.pages_read for r in sess_rows) == 250
            assert all(r.pages_read > 0 for r in sess_rows)
            assert tr2.status == "reading" and tr2.current_page in (150, 250)
        finally:
            verify_db.close()
    finally:
        # Pulizia totale su test-smart (0 righe residue!)
        cleanup_db = PgSessionLocal()
        try:
            for wid in created_work_ids:
                wk = cleanup_db.get(BookWork, wid)
                if wk is not None:
                    cleanup_db.delete(wk)
            cleanup_db.commit()
        finally:
            cleanup_db.close()
            setup_db.close()
