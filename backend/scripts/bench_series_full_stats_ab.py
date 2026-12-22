"""
Benchmark A/B a 3 giri alternati (`legacy ORM v15.9.11` vs `SQL O(1) v15.9.12`)
per `GET /trackers/series/full-stats` e `GET /trackers/series/stats` su `test-smart`.

 Sicurezza:
- `assert_test_smart_only` (`test-smart` + `vita_test`);
- Guardia oraria serale `22:00 - 08:00` (`enforce_evening_window_confirmation`) quando si
  include `stress_series` (`100.000` episodi / `80.500` visioni); passare `--dana-only` per
  eseguire solo la verifica rapida leggera su `dana.darc` (`216` serie).
"""
from __future__ import annotations

import argparse
import os
import statistics
import sys
import time
import tracemalloc
from datetime import date, datetime, timezone
from typing import Callable, List, Tuple

os.environ.setdefault("APP_ENV", "test")

import backend.main  # noqa: F401, E402
from sqlalchemy import event  # noqa: E402

from backend.core.database import SessionLocal, engine  # noqa: E402
from backend.domains.trackers import service as trackers_service  # noqa: E402
from backend.domains.trackers.schemas import TVFullStats  # noqa: E402
from backend.domains.users.models import User  # noqa: E402
from backend.scripts.stress_env_guard import (  # noqa: E402
    DEFAULT_REAL_BENCH_USER,
    STRESS_USERNAME,
    assert_test_smart_only,
    enforce_evening_window_confirmation,
)
from backend.tests.series_full_stats_legacy_ref import (  # noqa: E402
    compute_legacy_orm_full_stats,
    compute_rome_orm_reference_full_stats,
)


class _QueryCounter:
    def __init__(self) -> None:
        self.count = 0

    def _on_exec(self, *_args: object) -> None:
        self.count += 1

    def __enter__(self) -> "_QueryCounter":
        self.count = 0
        event.listen(engine, "before_cursor_execute", self._on_exec)
        return self

    def __exit__(self, *_exc: object) -> None:
        event.remove(engine, "before_cursor_execute", self._on_exec)


def _measure_round(fn: Callable[[], bytes], repeats: int, *, measure_mem: bool = False) -> Tuple[float, int, float]:
    peak_mb = 0.0
    if measure_mem:
        tracemalloc.start()
        fn()  # untimed warmup + memory sample (tracemalloc distorts wall-clock if timed)
        _cur, peak = tracemalloc.get_traced_memory()
        tracemalloc.stop()
        peak_mb = round(peak / (1024 * 1024), 2)
    else:
        fn()  # warmup

    times_ms: List[float] = []
    q_cnt = 0
    for _ in range(repeats):
        with _QueryCounter() as qc:
            t0 = time.perf_counter()
            fn()
            dt_ms = (time.perf_counter() - t0) * 1000.0
        times_ms.append(dt_ms)
        q_cnt = qc.count
    return round(statistics.median(times_ms), 1), q_cnt, peak_mb


def _call_legacy(user_id: int, fixed_now: datetime) -> bytes:
    db = SessionLocal()
    try:
        u = db.get(User, user_id)
        assert u is not None
        res: TVFullStats = compute_legacy_orm_full_stats(db, u, now_utc=fixed_now)
        return res.model_dump_json().encode("utf-8")
    finally:
        db.close()


def _call_new_sql(user_id: int, fixed_now: datetime) -> bytes:
    db = SessionLocal()
    try:
        u = db.get(User, user_id)
        assert u is not None
        res: TVFullStats = trackers_service.get_full_stats(db, u, now_utc=fixed_now)
        return res.model_dump_json().encode("utf-8")
    finally:
        db.close()


def main(argv: list[str] | None = None) -> int:
    raw_argv = argv if argv is not None else sys.argv[1:]
    parser = argparse.ArgumentParser(description="Benchmark A/B v15.9.12 /series/full-stats")
    parser.add_argument("--dana-only", action="store_true", help="Misura solo dana.darc (leggero)")
    parser.add_argument("--allow-daytime", action="store_true", help="Consenti esecuzione diurna esplicita")
    args = parser.parse_args(raw_argv)

    if not args.dana_only:
        enforce_evening_window_confirmation("bench_series_full_stats_ab", argv=raw_argv)

    db = SessionLocal()
    try:
        assert_test_smart_only(db)
        target_names = [DEFAULT_REAL_BENCH_USER] if args.dana_only else [DEFAULT_REAL_BENCH_USER, STRESS_USERNAME]
        users: List[User] = []
        for uname in target_names:
            u = db.query(User).filter_by(username=uname).first()
            if u is not None:
                users.append(u)

        fixed_now = datetime.now(timezone.utc)
        print("[Bench A/B full-stats v15.9.12] 1/2 Verifica parita' bit-per-bit (globale + periodo)...", flush=True)
        for u in users:
            new_g = trackers_service.get_full_stats(db, u, now_utc=fixed_now)
            ref_g = compute_rome_orm_reference_full_stats(db, u, now_utc=fixed_now)
            assert new_g.model_dump() == ref_g.model_dump(), f"Mismatch globale su {u.username}"

            new_p = trackers_service.get_full_stats(
                db, u, start_date=date(2025, 8, 1), end_date=date(2025, 8, 31), now_utc=fixed_now
            )
            ref_p = compute_rome_orm_reference_full_stats(
                db, u, start_date=date(2025, 8, 1), end_date=date(2025, 8, 31), now_utc=fixed_now
            )
            assert new_p.model_dump() == ref_p.model_dump(), f"Mismatch periodo su {u.username}"
            print(f"  -> {u.username}: 21/21 campi identici (globale + periodo)!", flush=True)

        print("\n[Bench A/B full-stats v15.9.12] 2/2 3 giri alternati (A=legacy ORM -> B=SQL v15.9.12)...", flush=True)
        for u in users:
            reps = 3 if u.username == DEFAULT_REAL_BENCH_USER else 1
            leg_rounds: List[float] = []
            sql_rounds: List[float] = []
            leg_q = sql_q = 0
            leg_ram = sql_ram = 0.0
            for rnd in range(1, 4):
                l_ms, leg_q, l_mb = _measure_round(
                    lambda uid=u.id: _call_legacy(uid, fixed_now), repeats=reps, measure_mem=(rnd == 1)
                )
                s_ms, sql_q, s_mb = _measure_round(
                    lambda uid=u.id: _call_new_sql(uid, fixed_now), repeats=reps, measure_mem=(rnd == 1)
                )
                leg_rounds.append(l_ms)
                sql_rounds.append(s_ms)
                leg_ram = max(leg_ram, l_mb)
                sql_ram = max(sql_ram, s_mb)

            leg_med = round(statistics.median(leg_rounds), 1)
            sql_med = round(statistics.median(sql_rounds), 1)
            speedup = round(leg_med / sql_med, 2) if sql_med > 0 else 0.0
            pct = round((1.0 - (sql_med / leg_med)) * 100.0, 1) if leg_med > 0 else 0.0
            print(
                f"  [{u.username:13s}] "
                f"legacy={leg_rounds} (med={leg_med:7.1f} ms, {leg_q:2d} SQL, ~{leg_ram:5.1f} MB) | "
                f"v15.9.12={sql_rounds} (med={sql_med:6.1f} ms, {sql_q:2d} SQL, ~{sql_ram:4.1f} MB) | "
                f"-{pct:.1f}% ({speedup:.2f}x)",
                flush=True,
            )
        return 0
    finally:
        db.close()


if __name__ == "__main__":
    raise SystemExit(main())
