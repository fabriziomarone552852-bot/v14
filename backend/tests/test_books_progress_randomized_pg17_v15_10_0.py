"""
Prova automatica con 520 sequenze casuali ripetibili (SEED=20261229) confrontate con un ORACOLO
INDIPENDENTE scritto separatamente dal codice dell'app (pagine totali, minuti, letture, riletture,
tentativi abbandonati, rimozione/riaggiunta, correzione all'indietro con sessione proposta)
+ test di concorrenza su PostgreSQL 17 (`test-smart`) per doppio tocco, due dispositivi,
possesso "Ce l'ho" e due utenti che creano la stessa saga insieme.
"""
from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass, field
from datetime import date, datetime, timedelta, timezone
import os
import random
from typing import Dict, List, Optional, Tuple

from fastapi import HTTPException
import pytest
from sqlalchemy import create_engine, select
from sqlalchemy.orm import sessionmaker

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
from backend.domains.trackers.book_ownership_service import upsert_book_ownership_sync
from backend.domains.trackers.book_progress_schemas import (
    BookEditionSwitchConfirmRequest,
    BookProgressUpdateRequest,
    BookReadCompleteRequest,
    BookRestartOrRereadRequest,
    BookSessionUpdateRequest,
    BookTrackingPatchRequest,
)
from backend.domains.trackers.book_progress_service import update_book_progress_sync
from backend.domains.trackers.book_remove_service import remove_book_from_library_sync
from backend.domains.trackers.book_saga_models import BookSaga
from backend.domains.trackers.book_saga_mutations import create_book_saga_sync
from backend.domains.trackers.book_sessions_write_service import delete_book_session_sync, update_book_session_sync
from backend.domains.trackers.book_social_schemas import BookOwnershipUpsertRequest, BookSagaCreateRequest
from backend.domains.trackers.book_state_service import (
    patch_book_tracking_sync,
    restart_book_after_drop_sync,
    resume_book_sync,
    start_reread_sync,
)
from backend.domains.trackers.book_work_models import BookAbandonedAttempt, BookEdition, BookWork
from backend.domains.trackers.book_work_schemas import BookWorkAddRequest
from backend.domains.trackers.media_ownership_models import UserMediaOwnership
from backend.domains.users.models import User

RANDOM_SEED = 20261229
NUM_SEQUENCES = 520


@dataclass
class _OracleSession:
    session_id: int
    cycle: int
    segment: int
    fmt: str
    from_page: Optional[int]
    to_page: Optional[int]
    pages_read: int
    from_min: Optional[int]
    to_min: Optional[int]
    audio_mins: int
    to_pct: float
    log_id: Optional[int] = None


@dataclass
class _OracleLog:
    log_id: int
    cycle: int
    fmt: str
    edition_id: int
    eff_pages: Optional[int]
    eff_mins: Optional[int]
    residual_pages: int
    residual_mins: int


@dataclass
class _OracleAttempt:
    cycle: int
    unlogged_pages: int
    unlogged_mins: int


class IndependentBookOracle:
    """
    Calcolatore indipendente scritto separatamente dal codice applicativo:
    mantiene solo strutture Python pure e verifica pagine totali, minuti, letture, riletture,
    tentativi abbandonati, stato e ciclo ad ogni singolo passo della sequenza casuale.
    """

    def __init__(self, editions_by_id: Dict[int, Tuple[str, Optional[int], Optional[int]]], first_ed_id: int) -> None:
        self.editions = editions_by_id
        self.in_library = True
        self.status = "to_read"
        self.cycle = 1
        self.segment = 1
        self.ed_id = first_ed_id
        self.fmt = editions_by_id[first_ed_id][0]
        self.cur_page = 0
        self.cur_min = 0
        self.cur_pct = 0.0
        self.seg_start_page = 0
        self.seg_start_min = 0
        self.prior_unlogged_pages = 0
        self.prior_unlogged_mins = 0
        self.dropped_unlogged_pages = 0
        self.dropped_unlogged_mins = 0
        self.sessions: Dict[int, _OracleSession] = {}
        self.logs: Dict[int, _OracleLog] = {}
        self.attempts: Dict[int, _OracleAttempt] = {}

    def _eff_totals(self) -> Tuple[Optional[int], Optional[int]]:
        _, p, m = self.editions[self.ed_id]
        return p, m

    def _seg_logged(self, cycle: int, seg: int) -> Tuple[int, int]:
        p = sum(s.pages_read for s in self.sessions.values() if s.cycle == cycle and s.segment == seg)
        m = sum(s.audio_mins for s in self.sessions.values() if s.cycle == cycle and s.segment == seg)
        return p, m

    def _cycle_logged(self, cycle: int) -> Tuple[int, int, int]:
        cs = [s for s in self.sessions.values() if s.cycle == cycle]
        return len(cs), sum(s.pages_read for s in cs), sum(s.audio_mins for s in cs)

    def _seg_hw(self) -> Tuple[int, int, float]:
        ss = [s for s in self.sessions.values() if s.cycle == self.cycle and s.segment == self.segment]
        hp = max((s.to_page or 0 for s in ss), default=0)
        hm = max((s.to_min or 0 for s in ss), default=0)
        hpk = max((s.to_pct for s in ss), default=0.0)
        return hp, hm, round(hpk, 2)

    def _max_cycle(self) -> int:
        c_logs = max((lg.cycle for lg in self.logs.values()), default=0)
        c_sess = max((s.cycle for s in self.sessions.values()), default=0)
        c_att = max(self.attempts.keys(), default=0)
        cur = self.cycle if self.in_library else 0
        return max(cur, c_logs, c_sess, c_att)

    def record_progress(self, unit: str, value: float, record_session: bool, created_sess_id: Optional[int]) -> None:
        eff_p, eff_m = self._eff_totals()
        hw_p, hw_m, hw_pct = self._seg_hw()
        ef_p, ef_m, ef_pct = max(self.cur_page, hw_p), max(self.cur_min, hw_m), max(self.cur_pct, hw_pct)

        new_p, new_m, new_pct = self.cur_page, self.cur_min, self.cur_pct
        dp, dm, dpct = 0, 0, 0.0
        moved_fwd = False

        if unit == "pages":
            new_p = int(round(value))
            new_pct = round((new_p / eff_p) * 100.0, 2) if eff_p else 0.0
            if new_p > self.cur_page:
                moved_fwd = True
                dp = max(0, new_p - ef_p)
                dpct = round(max(0.0, new_pct - ef_pct), 2)
        elif unit == "minutes":
            new_m = int(round(value))
            new_pct = round((new_m / eff_m) * 100.0, 2) if eff_m else 0.0
            if new_m > self.cur_min:
                moved_fwd = True
                dm = max(0, new_m - ef_m)
                dpct = round(max(0.0, new_pct - ef_pct), 2)
        else:
            new_pct = round(value, 2)
            if self.fmt == "audiobook":
                if eff_m is not None:
                    new_m = max(0, min(eff_m, int(round((new_pct / 100.0) * eff_m))))
                    if new_pct > self.cur_pct:
                        moved_fwd, dm, dpct = True, max(0, new_m - ef_m), round(max(0.0, new_pct - ef_pct), 2)
                elif new_pct > self.cur_pct:
                    moved_fwd, dpct = True, round(max(0.0, new_pct - ef_pct), 2)
            else:
                if eff_p is not None:
                    new_p = max(0, min(eff_p, int(round((new_pct / 100.0) * eff_p))))
                    if new_pct > self.cur_pct:
                        moved_fwd, dp, dpct = True, max(0, new_p - ef_p), round(max(0.0, new_pct - ef_pct), 2)
                else:
                    new_p = 0
                    if new_pct > self.cur_pct:
                        moved_fwd, dpct = True, round(max(0.0, new_pct - ef_pct), 2)

        if self.status == "to_read" and (moved_fwd or new_p > 0 or new_m > 0 or new_pct > 0):
            self.status = "reading"
        self.cur_page, self.cur_min, self.cur_pct = new_p, new_m, new_pct

        if created_sess_id is not None and moved_fwd and record_session:
            has_p = self.fmt != "audiobook" and (unit == "pages" or eff_p is not None)
            has_m = self.fmt == "audiobook" and (unit == "minutes" or eff_m is not None)
            self.sessions[created_sess_id] = _OracleSession(
                session_id=created_sess_id,
                cycle=self.cycle,
                segment=self.segment,
                fmt=self.fmt,
                from_page=ef_p if has_p else None,
                to_page=new_p if has_p else None,
                pages_read=dp if self.fmt != "audiobook" else 0,
                from_min=ef_m if has_m else None,
                to_min=new_m if has_m else None,
                audio_mins=dm if self.fmt == "audiobook" else 0,
                to_pct=new_pct,
            )

    def record_switch_edition(self, target_ed_id: int) -> None:
        lp, lm = self._seg_logged(self.cycle, self.segment)
        if self.fmt == "audiobook":
            self.prior_unlogged_mins += max(0, max(0, self.cur_min - self.seg_start_min) - lm)
        else:
            self.prior_unlogged_pages += max(0, max(0, self.cur_page - self.seg_start_page) - lp)
        self.ed_id = target_ed_id
        self.fmt, eff_p, eff_m = self.editions[target_ed_id]
        self.segment += 1
        if self.fmt == "audiobook":
            st_m = max(0, min(eff_m, int(round((self.cur_pct / 100.0) * eff_m)))) if eff_m else 0
            self.seg_start_min = self.cur_min = st_m
            self.seg_start_page = self.cur_page = 0
        else:
            st_p = max(0, min(eff_p, int(round((self.cur_pct / 100.0) * eff_p)))) if eff_p else 0
            self.seg_start_page = self.cur_page = st_p
            self.seg_start_min = self.cur_min = 0

    def record_complete(self, created_log_id: int) -> None:
        eff_p, eff_m = self._eff_totals()
        lp, lm = self._seg_logged(self.cycle, self.segment)
        if self.fmt == "audiobook":
            cur_rm = max(0, eff_m - self.seg_start_min - lm) if eff_m else max(0, max(0, self.cur_min - self.seg_start_min) - lm)
            res_m, res_p = self.prior_unlogged_mins + cur_rm, self.prior_unlogged_pages
        else:
            cur_rp = max(0, eff_p - self.seg_start_page - lp) if eff_p else max(0, max(0, self.cur_page - self.seg_start_page) - lp)
            res_p, res_m = self.prior_unlogged_pages + cur_rp, self.prior_unlogged_mins

        self.logs[created_log_id] = _OracleLog(
            log_id=created_log_id, cycle=self.cycle, fmt=self.fmt, edition_id=self.ed_id,
            eff_pages=eff_p, eff_mins=eff_m, residual_pages=res_p, residual_mins=res_m,
        )
        for s in self.sessions.values():
            if s.cycle == self.cycle:
                s.log_id = created_log_id
        self.status = "read"
        self.cur_pct = 100.0
        if self.fmt == "audiobook" and eff_m is not None:
            self.cur_min = eff_m
        elif self.fmt != "audiobook" and eff_p is not None:
            self.cur_page = eff_p
        self.dropped_unlogged_pages = self.dropped_unlogged_mins = 0

    def record_drop(self) -> None:
        lp, lm = self._seg_logged(self.cycle, self.segment)
        if self.fmt == "audiobook":
            up, um = 0, max(0, max(0, self.cur_min - self.seg_start_min) - lm)
        else:
            up, um = max(0, max(0, self.cur_page - self.seg_start_page) - lp), 0
        self.status = "dropped"
        self.dropped_unlogged_pages = self.prior_unlogged_pages + up
        self.dropped_unlogged_mins = self.prior_unlogged_mins + um

    def record_resume(self) -> None:
        self.status = "reading"
        self.dropped_unlogged_pages = self.dropped_unlogged_mins = 0

    def record_restart(self) -> None:
        self.attempts[self.cycle] = _OracleAttempt(
            cycle=self.cycle, unlogged_pages=self.dropped_unlogged_pages, unlogged_mins=self.dropped_unlogged_mins
        )
        self.cycle = self._max_cycle() + 1
        self.status = "reading"
        self.segment = 1
        self.cur_page = self.cur_min = self.seg_start_page = self.seg_start_min = 0
        self.cur_pct = 0.0
        self.prior_unlogged_pages = self.prior_unlogged_mins = self.dropped_unlogged_pages = self.dropped_unlogged_mins = 0

    def record_reread(self) -> None:
        self.cycle = self._max_cycle() + 1
        self.status = "reading"
        self.segment = 1
        self.cur_page = self.cur_min = self.seg_start_page = self.seg_start_min = 0
        self.cur_pct = 0.0
        self.prior_unlogged_pages = self.prior_unlogged_mins = self.dropped_unlogged_pages = self.dropped_unlogged_mins = 0

    def _reconcile_session_change(self, s: _OracleSession, old_p: int, new_p: int, old_m: int, new_m: int, old_cp: int, old_cm: int) -> None:
        if s.log_id is not None and s.log_id in self.logs:
            lg = self.logs[s.log_id]
            _, new_cp, new_cm = self._cycle_logged(s.cycle)
            prior_tp = old_cp + lg.residual_pages
            prior_tm = old_cm + lg.residual_mins
            if lg.fmt == "audiobook":
                if lg.eff_mins is not None or (prior_tm > 0 and lg.residual_mins > 0):
                    lg.residual_mins = max(0, (prior_tm if prior_tm > 0 else int(lg.eff_mins or 0)) - new_cm)
                else:
                    lg.residual_mins = max(0, lg.residual_mins - max(0, new_m - old_m))
                if prior_tp > 0:
                    lg.residual_pages = max(0, prior_tp - new_cp)
            else:
                if lg.eff_pages is not None or (prior_tp > 0 and lg.residual_pages > 0):
                    lg.residual_pages = max(0, (prior_tp if prior_tp > 0 else int(lg.eff_pages or 0)) - new_cp)
                else:
                    lg.residual_pages = max(0, lg.residual_pages - max(0, new_p - old_p))
                if prior_tm > 0:
                    lg.residual_mins = max(0, prior_tm - new_cm)
            return

        if s.cycle in self.attempts:
            att = self.attempts[s.cycle]
            prior_ap, prior_am = old_cp + att.unlogged_pages, old_cm + att.unlogged_mins
            _, new_cp, new_cm = self._cycle_logged(s.cycle)
            att.unlogged_pages = max(0, prior_ap - new_cp)
            att.unlogged_mins = max(0, prior_am - new_cm)
            return

        if not self.in_library or s.cycle != self.cycle:
            return
        if s.segment < self.segment:
            self.prior_unlogged_pages = max(0, self.prior_unlogged_pages + (old_p - new_p))
            self.prior_unlogged_mins = max(0, self.prior_unlogged_mins + (old_m - new_m))
        if self.status == "dropped":
            lp, lm = self._seg_logged(self.cycle, self.segment)
            if self.fmt == "audiobook":
                self.dropped_unlogged_pages = self.prior_unlogged_pages
                self.dropped_unlogged_mins = self.prior_unlogged_mins + max(0, max(0, self.cur_min - self.seg_start_min) - lm)
            else:
                self.dropped_unlogged_pages = self.prior_unlogged_pages + max(0, max(0, self.cur_page - self.seg_start_page) - lp)
                self.dropped_unlogged_mins = self.prior_unlogged_mins

    def record_edit_session(self, sid: int, *, pages_read: Optional[int] = None, to_page: Optional[int] = None, audio_mins: Optional[int] = None, to_min: Optional[int] = None) -> None:
        s = self.sessions[sid]
        _, old_cp, old_cm = self._cycle_logged(s.cycle)
        old_p, old_m = s.pages_read, s.audio_mins
        if to_page is not None:
            s.to_page = to_page
            if s.from_page is not None:
                s.pages_read = to_page - s.from_page
        if pages_read is not None:
            s.pages_read = pages_read
        if to_min is not None:
            s.to_min = to_min
            if s.from_min is not None:
                s.audio_mins = to_min - s.from_min
        if audio_mins is not None:
            s.audio_mins = audio_mins
        self._reconcile_session_change(s, old_p, s.pages_read, old_m, s.audio_mins, old_cp, old_cm)

    def record_delete_session(self, sid: int) -> None:
        s = self.sessions.pop(sid)
        _, old_cp, old_cm = self._cycle_logged(s.cycle)
        old_cp += s.pages_read
        old_cm += s.audio_mins
        self._reconcile_session_change(s, s.pages_read, 0, s.audio_mins, 0, old_cp, old_cm)

    def record_delete_log(self, lid: int) -> None:
        lg = self.logs.pop(lid)
        is_cur = self.in_library and self.status == "read" and self.cycle == lg.cycle
        cnt_s = sum(1 for s in self.sessions.values() if s.cycle == lg.cycle)
        if is_cur:
            if cnt_s > 0:
                for s in self.sessions.values():
                    if s.cycle == lg.cycle:
                        s.log_id = None
                self.status = "reading"
                seg_s = [s for s in self.sessions.values() if s.cycle == lg.cycle and s.segment == self.segment]
                last_s = max(seg_s, key=lambda s: s.session_id) if seg_s else None
                eff_p, eff_m = self._eff_totals()
                if self.fmt == "audiobook":
                    self.cur_min = last_s.to_min if (last_s and last_s.to_min is not None) else self.seg_start_min
                    if last_s and last_s.to_pct is not None and eff_m is None:
                        self.cur_pct = last_s.to_pct
                    else:
                        self.cur_pct = round((self.cur_min / eff_m) * 100.0, 2) if eff_m else 0.0
                else:
                    self.cur_page = last_s.to_page if (last_s and last_s.to_page is not None) else self.seg_start_page
                    if last_s and last_s.to_pct is not None and eff_p is None:
                        self.cur_pct = last_s.to_pct
                    else:
                        self.cur_pct = round((self.cur_page / eff_p) * 100.0, 2) if eff_p else 0.0
            elif not self.logs:
                self.status = "to_read"
                self.cur_page = self.cur_min = self.seg_start_page = self.seg_start_min = 0
                self.cur_pct = 0.0
                self.segment = 1
                self.prior_unlogged_pages = self.prior_unlogged_mins = 0
            else:
                prev = max(self.logs.values(), key=lambda x: (x.cycle, x.log_id))
                self.status = "read"
                self.cycle = prev.cycle
                self.ed_id = prev.edition_id
                self.fmt = prev.fmt
                eff_p, eff_m = self._eff_totals()
                self.cur_pct = 100.0
                if self.fmt == "audiobook" and eff_m is not None:
                    self.cur_min = eff_m
                elif self.fmt != "audiobook" and eff_p is not None:
                    self.cur_page = eff_p
        else:
            for sid in [k for k, v in self.sessions.items() if v.cycle == lg.cycle]:
                del self.sessions[sid]

    def record_remove(self, *, purge_history: bool) -> None:
        self.in_library = False
        if purge_history:
            self.sessions.clear()
            self.logs.clear()
            self.attempts.clear()

    def record_readd(self, ed_id: int, status_val: str = "to_read") -> None:
        max_prev = self._max_cycle()
        self.in_library = True
        self.status = status_val
        self.cycle = (max_prev + 1) if max_prev > 0 else 1
        self.segment = 1
        self.ed_id = ed_id
        self.fmt = self.editions[ed_id][0]
        self.cur_page = self.cur_min = self.seg_start_page = self.seg_start_min = 0
        self.cur_pct = 0.0
        self.prior_unlogged_pages = self.prior_unlogged_mins = self.dropped_unlogged_pages = self.dropped_unlogged_mins = 0

    def expected_totals(self) -> Tuple[int, int, int, int, int]:
        """Restituisce `(pages, audio_mins, reads, rereads, abandoned_attempts)`."""
        pages = (
            sum(s.pages_read for s in self.sessions.values())
            + sum(lg.residual_pages for lg in self.logs.values())
            + sum(a.unlogged_pages for a in self.attempts.values())
            + (self.dropped_unlogged_pages if (self.in_library and self.status == "dropped") else 0)
        )
        mins = (
            sum(s.audio_mins for s in self.sessions.values())
            + sum(lg.residual_mins for lg in self.logs.values())
            + sum(a.unlogged_mins for a in self.attempts.values())
            + (self.dropped_unlogged_mins if (self.in_library and self.status == "dropped") else 0)
        )
        reads = len(self.logs)
        rereads = max(0, reads - 1)
        abandoned = len(self.attempts)
        return pages, mins, reads, rereads, abandoned


def _verify_against_oracle(db, oracle: IndependentBookOracle, user_id: int, work_id: int, seq: int, step: int) -> None:
    tr = db.execute(select(UserBookTracking).where(UserBookTracking.user_id == user_id, UserBookTracking.work_id == work_id)).scalar_one_or_none()
    logs = list(db.execute(select(UserBookLog).where(UserBookLog.user_id == user_id, UserBookLog.work_id == work_id)).scalars().all())
    sessions = list(db.execute(select(UserBookReadingSession).where(UserBookReadingSession.user_id == user_id, UserBookReadingSession.work_id == work_id)).scalars().all())
    attempts = list(db.execute(select(BookAbandonedAttempt).where(BookAbandonedAttempt.user_id == user_id, BookAbandonedAttempt.work_id == work_id)).scalars().all())

    ctx = f"seed={RANDOM_SEED} seq={seq} step={step}"
    assert (tr is not None) == oracle.in_library, ctx
    if tr is not None:
        assert tr.status == oracle.status, f"{ctx} status db={tr.status} oracle={oracle.status}"
        assert tr.current_cycle_number == oracle.cycle, f"{ctx} cycle db={tr.current_cycle_number} oracle={oracle.cycle}"
        assert tr.current_page >= 0 and tr.current_minutes >= 0, ctx
        if tr.status == "read":
            assert any(lg.cycle_number == tr.current_cycle_number for lg in logs), ctx

    log_cycles = [lg.cycle_number for lg in logs]
    assert len(log_cycles) == len(set(log_cycles)), f"duplicate log cycles {log_cycles} ({ctx})"

    db_pages = (
        sum(s.pages_read for s in sessions)
        + sum(lg.residual_pages for lg in logs)
        + sum(a.unlogged_pages for a in attempts)
        + (int(tr.dropped_unlogged_pages or 0) if (tr is not None and tr.status == "dropped") else 0)
    )
    db_mins = (
        sum(s.audio_minutes_delta for s in sessions)
        + sum(lg.residual_audio_minutes for lg in logs)
        + sum(a.unlogged_audio_minutes for a in attempts)
        + (int(tr.dropped_unlogged_audio_minutes or 0) if (tr is not None and tr.status == "dropped") else 0)
    )
    exp_pages, exp_mins, exp_reads, exp_rereads, exp_ab = oracle.expected_totals()
    assert db_pages == exp_pages, f"{ctx} pages db={db_pages} oracle={exp_pages}"
    assert db_mins == exp_mins, f"{ctx} mins db={db_mins} oracle={exp_mins}"
    assert len(logs) == exp_reads, f"{ctx} reads db={len(logs)} oracle={exp_reads}"
    assert max(0, len(logs) - 1) == exp_rereads, ctx
    assert len(attempts) == exp_ab, f"{ctx} abandoned db={len(attempts)} oracle={exp_ab}"


def test_block4b_520_randomized_sequences_against_independent_oracle():
    """520 sequenze casuali ripetibili (SEED=20261229) verificate contro l'oracolo indipendente ad ogni passo."""
    rng = random.Random(RANDOM_SEED)
    engine = create_engine("sqlite:///:memory:", connect_args={"check_same_thread": False})
    Base.metadata.create_all(engine)
    SessionLocal = sessionmaker(bind=engine)
    db = SessionLocal()
    try:
        u = User(username="fuzz_oracle_u", email="fuzz_o@test.it", password_hash="x")
        db.add(u)
        db.flush()

        base_day = date(2026, 1, 1)
        now_ref = datetime(2026, 12, 20, 12, 0, tzinfo=timezone.utc)
        total_actions = 0

        for seq_idx in range(NUM_SEQUENCES):
            w = BookWork(
                canonical_title=f"Oracle Book {seq_idx}",
                normalized_title=f"oracle book {seq_idx}",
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
            eds_meta = {e.id: (e.format, e.page_count, e.audio_duration_minutes) for e in editions}
            first_ed = rng.choice(editions)
            tr = UserBookTracking(
                user_id=u.id, work_id=w.id, edition_id=first_ed.id, preferred_format=first_ed.format,
                status="to_read", progress_unit="minutes" if first_ed.format == "audiobook" else "pages",
            )
            db.add(tr)
            db.commit()

            oracle = IndependentBookOracle(eds_meta, first_ed.id)
            cur_day = base_day + timedelta(days=rng.randint(0, 15))
            steps = rng.randint(12, 16)

            for step_idx in range(steps):
                total_actions += 1
                cur_day = min(date(2026, 12, 19), cur_day + timedelta(days=rng.randint(0, 2)))
                if not oracle.in_library:
                    # Riaggiungi il libro alla libreria
                    re_ed = rng.choice(editions)
                    upsert_user_tracking_sync(db, u.id, w, re_ed, BookWorkAddRequest(existing_work_id=w.id, status="to_read", preferred_format=re_ed.format))
                    db.commit()
                    oracle.record_readd(re_ed.id, "to_read")
                    _verify_against_oracle(db, oracle, u.id, w.id, seq_idx, step_idx)
                    continue

                cur_ed = next(e for e in editions if e.id == oracle.ed_id)
                action = rng.choice([
                    "progress", "progress", "progress_no_sess", "progress_backward",
                    "switch_ed", "complete", "complete_dup", "pause", "resume",
                    "drop", "restart", "reread", "edit_sess", "del_sess", "del_log",
                    "remove_keep", "remove_purge",
                ])
                try:
                    if action in ("progress", "progress_no_sess", "progress_backward"):
                        fmt = oracle.fmt
                        rec_s = action != "progress_no_sess"
                        if fmt == "audiobook":
                            if cur_ed.audio_duration_minutes:
                                val = rng.randint(0, max(0, oracle.cur_min - 1)) if (action == "progress_backward" and oracle.cur_min > 0) else rng.randint(0, cur_ed.audio_duration_minutes)
                                unit = "minutes"
                            else:
                                val = round(rng.uniform(0.0, max(0.0, oracle.cur_pct - 1.0)), 1) if (action == "progress_backward" and oracle.cur_pct > 1.0) else round(rng.uniform(0.0, 100.0), 1)
                                unit = "percent"
                        elif fmt == "ebook" and (cur_ed.page_count is None or rng.random() < 0.5):
                            val = round(rng.uniform(0.0, max(0.0, oracle.cur_pct - 1.0)), 1) if (action == "progress_backward" and oracle.cur_pct > 1.0) else round(rng.uniform(0.0, 100.0), 1)
                            unit = "percent"
                        else:
                            max_p = cur_ed.page_count or 400
                            val = rng.randint(0, max(0, oracle.cur_page - 1)) if (action == "progress_backward" and oracle.cur_page > 0) else rng.randint(0, max_p)
                            unit = "pages"

                        res = update_book_progress_sync(
                            db, user_id=u.id, work_id=w.id,
                            payload=BookProgressUpdateRequest(unit=unit, value=val, record_session=rec_s, session_rome_date=cur_day),
                            now_utc=now_ref,
                        )
                        if res.changed:
                            oracle.record_progress(unit, val, rec_s, res.session.id if res.session else None)
                        # Se il server propone di correggere la sessione dopo correzione all'indietro, applicala il 50% delle volte
                        if res.suggested_session_correction is not None and rng.random() < 0.5:
                            sugg = res.suggested_session_correction
                            if sugg.proposed_to_page is not None and sugg.current_from_page is not None and sugg.proposed_to_page >= sugg.current_from_page:
                                update_book_session_sync(
                                    db, user_id=u.id, session_id=sugg.session_id,
                                    payload=BookSessionUpdateRequest(to_page=sugg.proposed_to_page),
                                    now_utc=now_ref,
                                )
                                oracle.record_edit_session(sugg.session_id, to_page=sugg.proposed_to_page)
                            elif sugg.proposed_to_minutes is not None and sugg.current_from_minutes is not None and sugg.proposed_to_minutes >= sugg.current_from_minutes:
                                update_book_session_sync(
                                    db, user_id=u.id, session_id=sugg.session_id,
                                    payload=BookSessionUpdateRequest(to_minutes=sugg.proposed_to_minutes),
                                    now_utc=now_ref,
                                )
                                oracle.record_edit_session(sugg.session_id, to_min=sugg.proposed_to_minutes)

                    elif action == "switch_ed":
                        target_ed = rng.choice(editions)
                        confirm_edition_switch_sync(
                            db, user_id=u.id, work_id=w.id,
                            payload=BookEditionSwitchConfirmRequest(to_edition_id=target_ed.id),
                            now_utc=now_ref,
                        )
                        oracle.record_switch_edition(target_ed.id)

                    elif action in ("complete", "complete_dup"):
                        res = complete_book_read_sync(
                            db, user_id=u.id, work_id=w.id,
                            payload=BookReadCompleteRequest(finished_rome_date=cur_day),
                            now_utc=now_ref,
                        )
                        if res.changed and res.log is not None:
                            oracle.record_complete(res.log.id)
                        if action == "complete_dup":
                            rep = complete_book_read_sync(
                                db, user_id=u.id, work_id=w.id,
                                payload=BookReadCompleteRequest(finished_rome_date=cur_day),
                                now_utc=now_ref,
                            )
                            assert rep.idempotent_replay is True

                    elif action == "pause":
                        patch_book_tracking_sync(db, user_id=u.id, work_id=w.id, payload=BookTrackingPatchRequest(status="on_hold"), now_utc=now_ref)
                        oracle.status = "on_hold"

                    elif action == "resume":
                        resume_book_sync(db, user_id=u.id, work_id=w.id, now_utc=now_ref)
                        oracle.record_resume()

                    elif action == "drop":
                        patch_book_tracking_sync(db, user_id=u.id, work_id=w.id, payload=BookTrackingPatchRequest(status="dropped", dropped_rome_date=cur_day), now_utc=now_ref)
                        oracle.record_drop()

                    elif action == "restart":
                        restart_book_after_drop_sync(db, user_id=u.id, work_id=w.id, payload=BookRestartOrRereadRequest(started_rome_date=cur_day), now_utc=now_ref)
                        oracle.record_restart()

                    elif action == "reread":
                        start_reread_sync(db, user_id=u.id, work_id=w.id, payload=BookRestartOrRereadRequest(started_rome_date=cur_day), now_utc=now_ref)
                        oracle.record_reread()

                    elif action in ("edit_sess", "del_sess") and oracle.sessions:
                        sid = rng.choice(list(oracle.sessions.keys()))
                        s_obj = oracle.sessions[sid]
                        if action == "del_sess":
                            delete_book_session_sync(db, user_id=u.id, session_id=sid, now_utc=now_ref)
                            oracle.record_delete_session(sid)
                        elif s_obj.fmt == "audiobook":
                            nm = rng.randint(0, 60)
                            update_book_session_sync(db, user_id=u.id, session_id=sid, payload=BookSessionUpdateRequest(audio_minutes_delta=nm), now_utc=now_ref)
                            oracle.record_edit_session(sid, audio_mins=nm)
                        else:
                            np = rng.randint(0, 60)
                            update_book_session_sync(db, user_id=u.id, session_id=sid, payload=BookSessionUpdateRequest(pages_read=np), now_utc=now_ref)
                            oracle.record_edit_session(sid, pages_read=np)

                    elif action == "del_log" and oracle.logs:
                        lid = rng.choice(list(oracle.logs.keys()))
                        delete_book_log_sync(db, user_id=u.id, log_id=lid, confirm=True, now_utc=now_ref)
                        oracle.record_delete_log(lid)

                    elif action == "remove_keep":
                        remove_book_from_library_sync(db, user_id=u.id, work_id=w.id, confirm=True, purge_history=False)
                        oracle.record_remove(purge_history=False)

                    elif action == "remove_purge":
                        remove_book_from_library_sync(db, user_id=u.id, work_id=w.id, confirm=True, purge_history=True, confirm_purge_history=True)
                        oracle.record_remove(purge_history=True)

                except HTTPException as exc:
                    assert exc.status_code in (409, 422), f"Unexpected HTTP {exc.status_code}: {exc.detail}"
                    db.rollback()

                _verify_against_oracle(db, oracle, u.id, w.id, seq_idx, step_idx)

        assert total_actions >= 500 * 12
    finally:
        db.close()
        engine.dispose()


def test_block4b_4c1_pg17_concurrent_double_tap_ownership_and_sagas():
    """
    Su PostgreSQL 17 (`test-smart`):
    - doppio tocco su 'L'ho letto' (6 thread -> 1 lettura)
    - due dispositivi in parallelo su progressi ([150, 150, 250, 250] -> esattamente 250 pag)
    - doppio tocco su "Ce l'ho" (6 thread -> 1 riga per formato)
    - due utenti che creano la stessa saga insieme (4 thread -> 1 sola saga).
    Pulizia completa nel `finally` (0 righe residue su test-smart).
    """
    if os.getenv("APP_ENV") != "test":
        pytest.skip("Richiede APP_ENV=test con PostgreSQL 17 (test-smart).")

    setup_db = PgSessionLocal()
    created_work_ids: List[int] = []
    created_saga_ids: List[int] = []
    try:
        users = list(setup_db.execute(select(User).order_by(User.id.asc()).limit(2)).scalars().all())
        assert len(users) >= 2, "Servono almeno 2 utenti su test-smart"
        uid1, uid2 = int(users[0].id), int(users[1].id)

        w1 = BookWork(canonical_title="PG17 DT Complete", normalized_title="pg17 dt complete", authors=["A"], authors_text="A", primary_author_norm="a")
        w2 = BookWork(canonical_title="PG17 2Dev Prog", normalized_title="pg17 2dev prog", authors=["A"], authors_text="A", primary_author_norm="a")
        setup_db.add_all([w1, w2]); setup_db.flush()
        created_work_ids.extend([w1.id, w2.id])
        ed1 = BookEdition(work_id=w1.id, title="Ed1", format="paper", page_count=320, source="manual")
        ed2 = BookEdition(work_id=w2.id, title="Ed2", format="paper", page_count=400, source="manual")
        setup_db.add_all([ed1, ed2]); setup_db.flush()
        setup_db.add(UserBookTracking(user_id=uid1, work_id=w1.id, edition_id=ed1.id, preferred_format="paper", status="reading", current_page=100))
        setup_db.add(UserBookTracking(user_id=uid1, work_id=w2.id, edition_id=ed2.id, preferred_format="paper", status="to_read"))
        w1_id, w2_id = int(w1.id), int(w2.id)
        setup_db.commit()

        now = datetime(2026, 9, 10, 12, 0, tzinfo=timezone.utc)

        # 1. Doppio tocco su 'L'ho letto'
        def _hit_complete(_: int) -> Tuple[bool, int]:
            s = PgSessionLocal()
            try:
                res = complete_book_read_sync(s, user_id=uid1, work_id=w1_id, payload=BookReadCompleteRequest(finished_rome_date=date(2026, 9, 10)), now_utc=now)
                return res.idempotent_replay, (res.log.id if res.log else 0)
            finally:
                s.close()

        with ThreadPoolExecutor(max_workers=6) as ex:
            comp = list(ex.map(_hit_complete, range(6)))
        assert len({lid for _, lid in comp}) == 1
        assert sum(1 for rep, _ in comp if not rep) == 1

        # 2. Due dispositivi progressi paralleli -> sempre 250 esatte!
        def _hit_progress(target_page: int) -> int:
            s = PgSessionLocal()
            try:
                res = update_book_progress_sync(s, user_id=uid1, work_id=w2_id, payload=BookProgressUpdateRequest(unit="pages", value=target_page, session_rome_date=date(2026, 9, 10)), now_utc=now)
                return res.session.pages_read if res.session else 0
            finally:
                s.close()

        with ThreadPoolExecutor(max_workers=4) as ex:
            deltas = list(ex.map(_hit_progress, [150, 150, 250, 250]))

        # 3. Doppio tocco su "Ce l'ho" (6 thread paralleli sullo stesso formato -> 1 sola riga!)
        def _hit_own(_: int) -> int:
            s = PgSessionLocal()
            try:
                res = upsert_book_ownership_sync(s, user_id=uid1, work_id=w1_id, payload=BookOwnershipUpsertRequest(owned_format="paper", copies_count=2), now_utc=now)
                return len(res.ownerships)
            finally:
                s.close()

        with ThreadPoolExecutor(max_workers=6) as ex:
            own_lens = list(ex.map(_hit_own, range(6)))
        assert all(n == 1 for n in own_lens)

        # 4. Due utenti creano la stessa saga contemporaneamente -> 1 sola saga in DB!
        saga_name = "Cronache Concorrenti PG17"

        def _hit_saga(u_id: int) -> Tuple[int, Optional[int]]:
            s = PgSessionLocal()
            try:
                res = create_book_saga_sync(s, user_id=u_id, payload=BookSagaCreateRequest(name=saga_name, force_use_existing=False))
                return 201, (res.saga.saga_id if res.saga else None)
            except HTTPException as exc:
                return exc.status_code, (exc.detail.get("existing_saga", {}).get("saga_id") if isinstance(exc.detail, dict) else None)
            finally:
                s.close()

        with ThreadPoolExecutor(max_workers=4) as ex:
            saga_res = list(ex.map(_hit_saga, [uid1, uid2, uid1, uid2]))

        codes = [c for c, _ in saga_res]
        assert codes.count(201) == 1 and codes.count(409) == 3
        s_ids = {sid for _, sid in saga_res if sid is not None}
        assert len(s_ids) == 1
        created_saga_ids.extend(list(s_ids))

        verify_db = PgSessionLocal()
        try:
            sess_rows = list(verify_db.execute(select(UserBookReadingSession).where(UserBookReadingSession.work_id == w2_id)).scalars().all())
            assert sum(deltas) == sum(r.pages_read for r in sess_rows) == 250
            own_rows = list(verify_db.execute(select(UserMediaOwnership).where(UserMediaOwnership.book_work_id == w1_id)).scalars().all())
            assert len(own_rows) == 1 and own_rows[0].copies_count == 2
            saga_rows = list(verify_db.execute(select(BookSaga).where(BookSaga.normalized_name == "cronache concorrenti pg17")).scalars().all())
            assert len(saga_rows) == 1
        finally:
            verify_db.close()
    finally:
        cleanup_db = PgSessionLocal()
        try:
            for sid in created_saga_ids:
                sg = cleanup_db.get(BookSaga, sid)
                if sg is not None:
                    cleanup_db.delete(sg)
            for wid in created_work_ids:
                wk = cleanup_db.get(BookWork, wid)
                if wk is not None:
                    cleanup_db.delete(wk)
            cleanup_db.commit()
        finally:
            cleanup_db.close()
            setup_db.close()
