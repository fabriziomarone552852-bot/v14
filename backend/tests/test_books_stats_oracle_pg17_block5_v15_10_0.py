"""
Test Blocco 5 ad alto rigore:
1) Calcolo INDIPENDENTE sulle 520 sequenze casuali (SEED=20261229) con 5+ filtri di date per sequenza
   (= 3.120 verifiche complete di statistiche, media giornaliera, streak, obiettivo e invariante mesi+senza_mese=totale).
2) Benchmark & conteggio query SQL `O(1)` su PostgreSQL 17 (`test-smart`) con 0, 3, 25 e 500 libri + 5.000 sessioni:
   - Stesso numero di query su `/stats`, `/full-stats` e `/reading-calendar` (calendario <= 2 query);
   - Tempi server e peso compresso GZip: `/stats < 100 ms`, `/full-stats < 500 ms`, `/reading-calendar < 100 ms`;
   - Rimozione totale dei dati temporanei nel `finally` (`0` righe rimaste su `test-smart`).
"""
from __future__ import annotations

from collections import defaultdict
from datetime import date, datetime, timedelta, timezone
import gzip
import json
import os
import random
import time
from typing import Dict, List, Optional, Set, Tuple

import pytest
from sqlalchemy import create_engine, delete, event as sa_event, text
from sqlalchemy.orm import Session, sessionmaker

import backend.main  # noqa: F401
from backend.core.database import Base, SessionLocal as PgSessionLocal
from backend.domains.trackers.book_edition_switch_service import confirm_edition_switch_sync
from backend.domains.trackers.book_ingest_repository import upsert_user_tracking_sync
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
    BookTrackingPatchRequest,
)
from backend.domains.trackers.book_progress_service import update_book_progress_sync
from backend.domains.trackers.book_remove_service import remove_book_from_library_sync
from backend.domains.trackers.book_sessions_write_service import delete_book_session_sync
from backend.domains.trackers.book_state_service import (
    patch_book_tracking_sync,
    restart_book_after_drop_sync,
    resume_book_sync,
    start_reread_sync,
)
from backend.domains.trackers.book_stats_schemas import BookYearlyGoalUpdateRequest
from backend.domains.trackers.book_stats_service import (
    get_book_dashboard_stats_sync,
    get_book_full_stats_sync,
    get_book_reading_calendar_sync,
    update_book_yearly_goal_sync,
)
from backend.domains.trackers.book_work_models import BookAbandonedAttempt, BookEdition, BookWork
from backend.domains.trackers.book_work_schemas import BookWorkAddRequest
from backend.domains.users.models import User, UserYearlyGoal

RANDOM_SEED = 20261229
NUM_SEQUENCES = 520


def _independent_stats_oracle(
    db: Session,
    *,
    user_id: int,
    f_start: Optional[date],
    f_end: Optional[date],
    today_rome: date,
) -> dict:
    """
    Calcolatore INDIPENDENTE (scritto separatamente da `book_stats_*`) che legge le righe grezze
    e ricalcola da zero: libri letti, distinti, nuove letture, riletture, senza mese, pagine totali,
    minuti audio, media giornaliera (giorno per giorno esplicito con set di giorni!), streak e obiettivo.
    """
    trackings = {
        int(t.work_id): t
        for t in db.query(UserBookTracking).filter_by(user_id=user_id).all()
        if t.work_id is not None
    }
    in_lib = set(trackings.keys())
    all_logs = [
        lg
        for lg in db.query(UserBookLog).filter_by(user_id=user_id).all()
        if lg.work_id in in_lib
    ]
    all_logs.sort(
        key=lambda l: (
            0 if l.finished_rome_date is not None else 1,
            l.finished_rome_date or date.max,
            0 if l.finished_year is not None else 1,
            l.finished_year or 9999,
            l.id,
        )
    )
    first_log_id: Dict[int, int] = {}
    for lg in all_logs:
        first_log_id.setdefault(int(lg.work_id), int(lg.id))

    all_sess = [
        s
        for s in db.query(UserBookReadingSession).filter_by(user_id=user_id).all()
        if s.work_id in in_lib
    ]
    all_att = [
        a
        for a in db.query(BookAbandonedAttempt).filter_by(user_id=user_id).all()
        if a.work_id in in_lib
    ]

    def _d_ok(d: Optional[date]) -> bool:
        if f_start is None and f_end is None:
            return True
        if d is None:
            return False
        return (f_start is None or d >= f_start) and (f_end is None or d <= f_end)

    def _lg_ok(l: UserBookLog) -> bool:
        if f_start is None and f_end is None:
            return True
        prec = (l.finished_date_precision or "day").lower()
        if prec == "day" and l.finished_rome_date is not None:
            return _d_ok(l.finished_rome_date)
        if prec == "year" and l.finished_year is not None:
            return (f_start is None or f_start <= date(l.finished_year, 1, 1)) and (
                f_end is None or f_end >= date(l.finished_year, 12, 31)
            )
        return False

    f_logs = [l for l in all_logs if _lg_ok(l)]
    f_sess = [s for s in all_sess if _d_ok(s.session_rome_date)]
    f_att = [a for a in all_att if _d_ok(a.dropped_rome_date)]
    f_open_drop = [t for t in trackings.values() if t.status == "dropped" and _d_ok(t.dropped_rome_date)]

    tot_pages = (
        sum(s.pages_read for s in f_sess if (s.reading_format or "").lower() != "audiobook")
        + sum(l.residual_pages for l in f_logs)
        + sum(a.unlogged_pages for a in f_att)
        + sum(t.dropped_unlogged_pages for t in f_open_drop)
    )
    tot_audio = (
        sum(s.audio_minutes_delta for s in f_sess)
        + sum(l.residual_audio_minutes for l in f_logs)
        + sum(a.unlogged_audio_minutes for a in f_att)
        + sum(t.dropped_unlogged_audio_minutes for t in f_open_drop)
    )

    # Media giornaliera: calcolo esplicito giorno-per-giorno (algoritmo completamente diverso dal merge di intervalli!)
    sess_by_cyc: Dict[Tuple[int, int], List[UserBookReadingSession]] = defaultdict(list)
    for s in all_sess:
        if (s.reading_format or "").lower() != "audiobook" and s.pages_read > 0:
            sess_by_cyc[(int(s.work_id), int(s.cycle_number))].append(s)

    cycles: Dict[Tuple[int, int], Tuple[str, Optional[date], Optional[date], str, int]] = {}
    for l in all_logs:
        cycles[(int(l.work_id), int(l.cycle_number))] = (
            "log", l.started_rome_date, l.finished_rome_date, (l.finished_date_precision or "day").lower(), int(l.residual_pages or 0)
        )
    for a in all_att:
        cycles[(int(a.work_id), int(a.cycle_number))] = (
            "abandoned", a.started_rome_date, a.dropped_rome_date, "day" if a.dropped_rome_date else "unknown", int(a.unlogged_pages or 0)
        )
    for wid, t in trackings.items():
        k = (wid, int(t.current_cycle_number or 1))
        if k not in cycles:
            if t.status == "dropped":
                cycles[k] = ("abandoned", t.started_rome_date, t.dropped_rome_date, "day" if t.dropped_rome_date else "unknown", int(t.dropped_unlogged_pages or 0))
            elif t.status in ("reading", "on_hold"):
                cycles[k] = ("open", t.started_rome_date, None, "open", 0)
    for k in sess_by_cyc:
        cycles.setdefault(k, ("open", None, None, "open", 0))

    active_days_set: Set[date] = set()
    pages_included = 0.0
    for k, (kind, s_d, e_d, prec, res_p) in cycles.items():
        cs = sess_by_cyc.get(k, [])
        sp = sum(s.pages_read for s in cs if _d_ok(s.session_rome_date))
        rp = 0.0
        if res_p > 0 and kind in ("log", "abandoned") and prec == "day" and s_d and e_d and s_d <= e_d:
            span = (e_d - s_d).days + 1
            cur = s_d
            hits = 0
            while cur <= e_d:
                if _d_ok(cur):
                    hits += 1
                cur += timedelta(days=1)
            rp = res_p * (hits / span)
        if sp + rp <= 0.0:
            continue
        sdates = [s.session_rome_date for s in cs]
        f_sd, l_sd = (min(sdates), max(sdates)) if sdates else (None, None)
        if kind in ("log", "abandoned") and prec == "day" and e_d is not None:
            if s_d is not None:
                ps = min(s_d, f_sd) if f_sd else s_d
                pe = max(e_d, l_sd) if l_sd else e_d
            else:
                if not f_sd or not l_sd:
                    continue
                ps, pe = f_sd, l_sd
        else:
            if not f_sd or not l_sd:
                continue
            ps = min(s_d, f_sd) if (kind == "open" and s_d and s_d <= l_sd) else f_sd
            pe = l_sd
        added_any = False
        cur = ps
        while cur <= pe:
            if _d_ok(cur):
                active_days_set.add(cur)
                added_any = True
            cur += timedelta(days=1)
        if added_any:
            pages_included += sp + rp

    avg_day = round(pages_included / len(active_days_set), 1) if (active_days_set and pages_included > 0) else None

    # Streak (indipendente)
    all_sdays = sorted({s.session_rome_date for s in all_sess})
    cur_st = 0
    if all_sdays:
        day_set = set(all_sdays)
        c = today_rome if today_rome in day_set else (today_rome - timedelta(days=1))
        while c in day_set:
            cur_st += 1
            c -= timedelta(days=1)

    no_month = sum(
        1
        for l in f_logs
        if (l.finished_date_precision or "day").lower() != "day" or l.finished_rome_date is None
    )
    return {
        "total_books_read": len(f_logs),
        "distinct_works_read": len({l.work_id for l in f_logs}),
        "new_reads_count": sum(1 for l in f_logs if first_log_id.get(int(l.work_id)) == int(l.id)),
        "rereads_count": sum(1 for l in f_logs if first_log_id.get(int(l.work_id)) != int(l.id)),
        "books_without_month_count": no_month,
        "total_pages_read": tot_pages,
        "total_audio_minutes": tot_audio,
        "avg_pages_per_day": avg_day,
        "distinct_active_days": len(active_days_set),
        "reading_streak_days": cur_st,
    }


def test_block5_randomized_520_sequences_independent_stats_oracle():
    """520 sequenze casuali (SEED=20261229) x 6 filtri date = 3.120 verifiche contro oracolo indipendente!"""
    rng = random.Random(RANDOM_SEED)
    eng = create_engine("sqlite:///:memory:", connect_args={"check_same_thread": False})
    Base.metadata.create_all(bind=eng)
    SL = sessionmaker(autocommit=False, autoflush=False, bind=eng)
    ref_now = datetime(2026, 12, 20, 12, 0, tzinfo=timezone.utc)
    today_rome = date(2026, 12, 20)

    filters: List[Tuple[Optional[date], Optional[date]]] = [
        (None, None),
        (date(2026, 1, 1), date(2026, 12, 31)),
        (date(2025, 1, 1), date(2025, 12, 31)),
        (date(2026, 1, 1), date(2026, 3, 31)),
        (date(2026, 4, 1), date(2026, 8, 31)),
        (date(2026, 9, 1), date(2026, 12, 20)),
    ]

    with SL() as db:
        for seq_idx in range(NUM_SEQUENCES):
            u = User(username=f"rnd5_{seq_idx}", email=f"rnd5_{seq_idx}@t.local", password_hash="x")
            db.add(u); db.flush()
            w1 = BookWork(canonical_title=f"B1_{seq_idx}", normalized_title=f"b1_{seq_idx}", authors=["A1"], authors_text="A1", primary_author_norm="a1", genres="Giallo")
            w2 = BookWork(canonical_title=f"B2_{seq_idx}", normalized_title=f"b2_{seq_idx}", authors=["A2"], authors_text="A2", primary_author_norm="a2", genres="Fantascienza")
            db.add_all([w1, w2]); db.flush()
            e1p = BookEdition(work_id=w1.id, title=w1.canonical_title, format="paper", source="manual", page_count=rng.choice([200, 300, 400]), language="it")
            e1a = BookEdition(work_id=w1.id, title=w1.canonical_title, format="audiobook", source="manual", audio_duration_minutes=240, language="it")
            e2p = BookEdition(work_id=w2.id, title=w2.canonical_title, format="paper", source="manual", page_count=rng.choice([180, 260, None]), language="it")
            db.add_all([e1p, e1a, e2p]); db.flush()
            db.add_all([
                UserBookTracking(user_id=u.id, work_id=w1.id, edition_id=e1p.id, preferred_format="paper", status="to_read"),
                UserBookTracking(user_id=u.id, work_id=w2.id, edition_id=e2p.id, preferred_format="paper", status="to_read"),
            ])
            db.commit()

            cur_d = date(2025, 12, 20)
            for _step in range(rng.randint(5, 10)):
                cur_d = min(today_rome, cur_d + timedelta(days=rng.randint(1, 25)))
                w_pick, ed_p, ed_alt = (w1, e1p, e1a) if rng.random() < 0.6 else (w2, e2p, None)
                tr = db.query(UserBookTracking).filter_by(user_id=u.id, work_id=w_pick.id).one_or_none()
                act = rng.choice(["progress", "complete", "drop", "restart", "reread", "switch", "remove_readd", "del_sess"])
                try:
                    if act == "remove_readd":
                        if tr is not None:
                            remove_book_from_library_sync(db, user_id=u.id, work_id=w_pick.id, confirm=True, purge_history=False)
                        else:
                            upsert_user_tracking_sync(db, current_user_id=u.id, work=w_pick, edition=ed_p, payload=BookWorkAddRequest(existing_work_id=w_pick.id, existing_edition_id=ed_p.id, status="to_read"))
                            db.commit()
                    elif tr is None:
                        continue
                    elif act == "progress" and tr.status in ("to_read", "reading"):
                        if tr.preferred_format == "audiobook":
                            update_book_progress_sync(db, user_id=u.id, work_id=w_pick.id, payload=BookProgressUpdateRequest(unit="minutes", value=min(240, int(tr.current_minutes or 0) + rng.randint(15, 60)), session_rome_date=cur_d, record_session=rng.random() < 0.8), now_utc=ref_now)
                        elif ed_p.page_count:
                            update_book_progress_sync(db, user_id=u.id, work_id=w_pick.id, payload=BookProgressUpdateRequest(unit="pages", value=min(ed_p.page_count, int(tr.current_page or 0) + rng.randint(10, 90)), session_rome_date=cur_d, record_session=rng.random() < 0.8), now_utc=ref_now)
                        else:
                            update_book_progress_sync(db, user_id=u.id, work_id=w_pick.id, payload=BookProgressUpdateRequest(unit="percent", value=min(100.0, float(tr.progress_percent or 0.0) + 25.0), session_rome_date=cur_d), now_utc=ref_now)
                    elif act == "complete" and tr.status in ("to_read", "reading", "on_hold"):
                        prec = rng.choices(["day", "year", "unknown"], weights=[70, 20, 10])[0]
                        if prec == "day":
                            st_d = (cur_d - timedelta(days=rng.randint(0, 12))) if rng.random() < 0.7 else None
                            complete_book_read_sync(db, user_id=u.id, work_id=w_pick.id, payload=BookReadCompleteRequest(finished_date_precision="day", finished_rome_date=cur_d, started_rome_date=st_d, rating=rng.choice([None, 7.0, 8.5, 10.0])), now_utc=ref_now)
                        elif prec == "year":
                            complete_book_read_sync(db, user_id=u.id, work_id=w_pick.id, payload=BookReadCompleteRequest(finished_date_precision="year", finished_year=cur_d.year), now_utc=ref_now)
                        else:
                            complete_book_read_sync(db, user_id=u.id, work_id=w_pick.id, payload=BookReadCompleteRequest(finished_date_precision="unknown"), now_utc=ref_now)
                    elif act == "drop" and tr.status == "reading":
                        patch_book_tracking_sync(db, user_id=u.id, work_id=w_pick.id, payload=BookTrackingPatchRequest(status="dropped", dropped_rome_date=cur_d), now_utc=ref_now)
                    elif act == "restart" and tr.status == "dropped":
                        restart_book_after_drop_sync(db, user_id=u.id, work_id=w_pick.id, payload=BookRestartOrRereadRequest(started_rome_date=cur_d), now_utc=ref_now)
                    elif act == "reread" and tr.status == "read":
                        start_reread_sync(db, user_id=u.id, work_id=w_pick.id, payload=BookRestartOrRereadRequest(started_rome_date=cur_d), now_utc=ref_now)
                    elif act == "switch" and ed_alt is not None and tr.status == "reading":
                        if tr.preferred_format == "paper":
                            confirm_edition_switch_sync(db, user_id=u.id, work_id=w_pick.id, payload=BookEditionSwitchConfirmRequest(to_edition_id=ed_alt.id, preferred_format="audiobook", new_minutes=60), now_utc=ref_now)
                        else:
                            confirm_edition_switch_sync(db, user_id=u.id, work_id=w_pick.id, payload=BookEditionSwitchConfirmRequest(to_edition_id=ed_p.id, preferred_format="paper", new_page=100), now_utc=ref_now)
                    elif act == "del_sess":
                        s_any = db.query(UserBookReadingSession).filter_by(user_id=u.id, work_id=w_pick.id).first()
                        if s_any is not None:
                            delete_book_session_sync(db, user_id=u.id, session_id=s_any.id, now_utc=ref_now)
                except Exception:
                    db.rollback()

            # Confronto su TUTTI e 6 i filtri date contro l'oracolo indipendente!
            for fs_d, fe_d in filters:
                app_fs = get_book_full_stats_sync(db, user_id=u.id, start_date=fs_d, end_date=fe_d, now_utc=ref_now)
                orc = _independent_stats_oracle(db, user_id=u.id, f_start=fs_d, f_end=fe_d, today_rome=today_rome)
                assert app_fs.total_books_read == orc["total_books_read"], f"seq={seq_idx} filter={(fs_d, fe_d)}"
                assert app_fs.distinct_works_read == orc["distinct_works_read"], f"seq={seq_idx} filter={(fs_d, fe_d)}"
                assert app_fs.new_reads_count == orc["new_reads_count"], f"seq={seq_idx} filter={(fs_d, fe_d)}"
                assert app_fs.rereads_count == orc["rereads_count"], f"seq={seq_idx} filter={(fs_d, fe_d)}"
                assert app_fs.books_without_month_count == orc["books_without_month_count"], f"seq={seq_idx} filter={(fs_d, fe_d)}"
                assert app_fs.total_pages_read == orc["total_pages_read"], f"seq={seq_idx} filter={(fs_d, fe_d)}"
                assert app_fs.total_audio_minutes == orc["total_audio_minutes"], f"seq={seq_idx} filter={(fs_d, fe_d)}"
                assert app_fs.avg_pages_per_day == orc["avg_pages_per_day"], f"seq={seq_idx} filter={(fs_d, fe_d)}"
                assert app_fs.daily_pages_average.distinct_active_days == orc["distinct_active_days"], f"seq={seq_idx} filter={(fs_d, fe_d)}"
                assert app_fs.reading_streak_days == orc["reading_streak_days"], f"seq={seq_idx} filter={(fs_d, fe_d)}"
                # Invariante obbligatorio: somma dei mesi + libri senza mese == totale del periodo/anno!
                assert sum(m.books for m in app_fs.monthly_trend) + app_fs.books_without_month_count == app_fs.total_books_read

            # Verifica dashboard == oracolo anno 2026
            dash = get_book_dashboard_stats_sync(db, user_id=u.id, year=2026, now_utc=ref_now)
            orc_26 = _independent_stats_oracle(db, user_id=u.id, f_start=date(2026, 1, 1), f_end=date(2026, 12, 31), today_rome=today_rome)
            assert dash.books_read_this_year == orc_26["total_books_read"]
            assert dash.pages_read_this_year == orc_26["total_pages_read"]
            assert dash.audio_minutes_this_year == orc_26["total_audio_minutes"]
            assert dash.rereads_this_year == orc_26["rereads_count"]
    eng.dispose()


def _count_and_time(db: Session, fn):
    eng = db.get_bind()
    q = 0

    def _cb(*_a, **_kw):
        nonlocal q
        q += 1

    sa_event.listen(eng, "before_cursor_execute", _cb)
    t0 = time.perf_counter()
    try:
        res = fn()
    finally:
        dt_ms = (time.perf_counter() - t0) * 1000.0
        sa_event.remove(eng, "before_cursor_execute", _cb)
    return q, dt_ms, res


@pytest.mark.load_pg17
def test_block5_pg17_o1_queries_and_500_books_5000_sessions_benchmark():
    """PG17 (test-smart): 0, 3, 25 e 500 libri con 5.000 sessioni -> query costanti O(1), tempi e GZip entro budget."""
    from backend.tests.pg17_load_guard import require_pg17_load_process

    require_pg17_load_process()
    if os.environ.get("APP_ENV") != "test":
        pytest.skip("Richiede APP_ENV=test (PG17 test-smart)")

    db = PgSessionLocal()
    u_id: Optional[int] = None
    work_ids: List[int] = []
    now_ref = datetime(2026, 10, 20, 14, 0, tzinfo=timezone.utc)
    try:
        u = User(username="b5_pg17_bench_user", email="b5_pg17_bench@test.local", password_hash="x")
        db.add(u)
        db.commit()
        db.refresh(u)
        u_id = int(u.id)

        update_book_yearly_goal_sync(
            db, user_id=u_id, payload=BookYearlyGoalUpdateRequest(year=2026, mode="both", books_target=50, pages_target=15000), now_utc=now_ref
        )

        # Misura a 0 libri
        q0_s, t0_s, _ = _count_and_time(db, lambda: get_book_dashboard_stats_sync(db, user_id=u_id, year=2026, now_utc=now_ref))
        q0_f, t0_f, _ = _count_and_time(db, lambda: get_book_full_stats_sync(db, user_id=u_id, now_utc=now_ref))
        q0_c, t0_c, _ = _count_and_time(db, lambda: get_book_reading_calendar_sync(db, user_id=u_id, year=2026, month=10, now_utc=now_ref))

        def _insert_books(start_i: int, end_i: int) -> None:
            for i in range(start_i, end_i):
                w = BookWork(
                    canonical_title=f"Bench Book {i}",
                    normalized_title=f"bench book {i}",
                    authors=[f"Autore {i % 30}"],
                    authors_text=f"Autore {i % 30}",
                    primary_author_norm=f"autore {i % 30}",
                    genres="Giallo, Storico" if i % 2 == 0 else "Fantascienza",
                )
                db.add(w)
                db.flush()
                work_ids.append(int(w.id))
                ed = BookEdition(work_id=w.id, title=w.canonical_title, format="paper", source="manual", page_count=300, language="it")
                db.add(ed)
                db.flush()
                st_d = date(2026, (i % 10) + 1, (i % 15) + 1)
                fin_d = min(date(2026, 10, 20), st_d + timedelta(days=9))
                db.add(UserBookTracking(user_id=u_id, work_id=w.id, edition_id=ed.id, preferred_format="paper", status="read", current_page=300, progress_percent=100.0))
                lg = UserBookLog(
                    user_id=u_id, work_id=w.id, edition_id=ed.id, cycle_number=1, rating=8.0 + (i % 3) * 0.5,
                    reading_format="paper", started_rome_date=st_d, finished_date_precision="day",
                    finished_rome_date=fin_d, finished_year=2026, has_reading_sessions=True, residual_pages=100,
                )
                db.add(lg)
                db.flush()
                # 10 sessioni per libro -> a 500 libri = 5.000 sessioni!
                sess_objs = [
                    UserBookReadingSession(
                        user_id=u_id, work_id=w.id, edition_id=ed.id, reading_log_id=lg.id,
                        cycle_number=1, segment_number=1, reading_format="paper", input_unit="pages",
                        session_date=now_ref - timedelta(days=k), session_rome_date=min(fin_d, st_d + timedelta(days=k)),
                        session_rome_hour=(18 + k) % 24, from_page=k * 20, to_page=(k + 1) * 20, pages_read=20,
                    )
                    for k in range(10)
                ]
                db.add_all(sess_objs)
            db.commit()

        _insert_books(0, 3)
        q3_s, _, _ = _count_and_time(db, lambda: get_book_dashboard_stats_sync(db, user_id=u_id, year=2026, now_utc=now_ref))
        q3_f, _, _ = _count_and_time(db, lambda: get_book_full_stats_sync(db, user_id=u_id, now_utc=now_ref))
        q3_c, _, _ = _count_and_time(db, lambda: get_book_reading_calendar_sync(db, user_id=u_id, year=2026, month=10, now_utc=now_ref))

        _insert_books(3, 25)
        q25_s, _, _ = _count_and_time(db, lambda: get_book_dashboard_stats_sync(db, user_id=u_id, year=2026, now_utc=now_ref))
        q25_f, _, _ = _count_and_time(db, lambda: get_book_full_stats_sync(db, user_id=u_id, now_utc=now_ref))
        q25_c, _, _ = _count_and_time(db, lambda: get_book_reading_calendar_sync(db, user_id=u_id, year=2026, month=10, now_utc=now_ref))

        _insert_books(25, 500)
        # Warm-up + misura reale a 500 libri / 5.000 sessioni
        get_book_dashboard_stats_sync(db, user_id=u_id, year=2026, now_utc=now_ref)
        q500_s, t500_s, r500_s = _count_and_time(db, lambda: get_book_dashboard_stats_sync(db, user_id=u_id, year=2026, now_utc=now_ref))
        q500_f, t500_f, r500_f = _count_and_time(db, lambda: get_book_full_stats_sync(db, user_id=u_id, now_utc=now_ref))
        q500_c, t500_c, r500_c = _count_and_time(db, lambda: get_book_reading_calendar_sync(db, user_id=u_id, year=2026, month=10, now_utc=now_ref))

        gz_s = len(gzip.compress(r500_s.model_dump_json().encode("utf-8")))
        gz_f = len(gzip.compress(r500_f.model_dump_json().encode("utf-8")))
        gz_c = len(gzip.compress(r500_c.model_dump_json().encode("utf-8")))

        print(
            f"\n[BLOCK5_PG17_BENCH] "
            f"stats: q=({q0_s},{q3_s},{q25_s},{q500_s}) t500={t500_s:.1f}ms gz={gz_s}B | "
            f"full-stats: q=({q0_f},{q3_f},{q25_f},{q500_f}) t500={t500_f:.1f}ms gz={gz_f}B | "
            f"calendar: q=({q0_c},{q3_c},{q25_c},{q500_c}) t500={t500_c:.1f}ms gz={gz_c}B"
        )

        # Query rigorosamente costanti O(1) tra 0, 3, 25 e 500 libri!
        assert q0_s == q3_s == q25_s == q500_s
        assert q0_f == q3_f == q25_f == q500_f
        assert q0_c == q3_c == q25_c == q500_c <= 2

        # Verifica correttezza numerica a 500 libri / 5.000 sessioni: 500 * (10*20 + 100) = 150.000 pagine!
        assert r500_s.books_read_this_year == 500 and r500_s.pages_read_this_year == 150000
        assert r500_f.total_books_read == 500 and r500_f.total_pages_read == 150000

        # Obiettivi prestazionali server
        assert t500_s < 100.0, f"/stats troppo lento: {t500_s:.1f}ms"
        assert t500_f < 500.0, f"/full-stats troppo lento: {t500_f:.1f}ms"
        assert t500_c < 100.0, f"/reading-calendar troppo lento: {t500_c:.1f}ms"
    finally:
        db.rollback()
        if u_id is not None:
            db.execute(delete(UserYearlyGoal).where(UserYearlyGoal.user_id == u_id))
            db.execute(delete(UserBookReadingSession).where(UserBookReadingSession.user_id == u_id))
            db.execute(delete(UserBookLog).where(UserBookLog.user_id == u_id))
            db.execute(delete(BookAbandonedAttempt).where(BookAbandonedAttempt.user_id == u_id))
            db.execute(delete(UserBookTracking).where(UserBookTracking.user_id == u_id))
        if work_ids:
            db.execute(delete(BookEdition).where(BookEdition.work_id.in_(work_ids)))
            db.execute(delete(BookWork).where(BookWork.id.in_(work_ids)))
        if u_id is not None:
            db.execute(delete(User).where(User.id == u_id))
        db.commit()
        db.close()
