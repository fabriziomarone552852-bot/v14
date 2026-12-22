"""
Benchmark A/B a 3 giri alternati (`legacy` vs `table`) nelle stesse condizioni su `test-smart`
per `dana.darc` e `stress_series` (`v15.9.11`).

Verifica preliminare:
1. `assert_test_smart_only` (`test-smart` + `vita_test`) + guardia oraria `22:00 - 08:00`.
2. Backfill completo `user_series_progress` (`0` dirty residui).
3. Parita' 100% (`0` differenze) tra `legacy` e `table` a `now_utc` condiviso.
4. 3 giri alternati `A (legacy) -> B (table)` su `/trackers/series/summary` e `/trackers/diary/next`
   (inclusa serializzazione JSON Pydantic v2 `TypeAdapter.dump_json`, come l'endpoint FastAPI).
5. Ripristino finale della modalita' predefinita `shadow`.
"""
from __future__ import annotations

import os
import statistics
import time
from datetime import datetime, timezone
from typing import Callable, List, Tuple

os.environ.setdefault("APP_ENV", "test")

import backend.main  # noqa: F401, E402
from pydantic import TypeAdapter  # noqa: E402
from sqlalchemy import event, select  # noqa: E402

from backend.core.database import SessionLocal, engine  # noqa: E402
from backend.domains.trackers.diary_service import get_diary_next  # noqa: E402
from backend.domains.trackers.models import TMDBSeries, UserSeriesTracking  # noqa: E402
from backend.domains.trackers.schemas import (  # noqa: E402
    DiaryEpisodeCard,
    SeriesSummaryResponse,
)
from backend.domains.trackers.series_progress import (  # noqa: E402
    SeriesMetaInput,
    load_progress_and_watch_counts_for_metas,
)
from backend.domains.trackers.series_progress_jobs import (  # noqa: E402
    run_series_progress_consistency_check,
)
from backend.domains.trackers.series_progress_reader import (  # noqa: E402
    compare_progress_maps,
    load_progress_from_table,
)
from backend.domains.trackers.series_progress_store import (  # noqa: E402
    SeriesProgressMode,
    set_series_progress_mode,
)
from backend.domains.trackers.series_summary_loader import (  # noqa: E402
    load_user_series_summary_batch,
)
from backend.domains.users.models import User  # noqa: E402
from backend.scripts.stress_env_guard import (  # noqa: E402
    DEFAULT_REAL_BENCH_USER,
    STRESS_USERNAME,
    assert_test_smart_only,
    enforce_evening_window_confirmation,
)

_SUMMARY_ADAPTER = TypeAdapter(List[SeriesSummaryResponse])
_DIARY_NEXT_ADAPTER = TypeAdapter(List[DiaryEpisodeCard])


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


def _measure_calls(fn: Callable[[], bytes], repeats: int = 5) -> Tuple[float, int, int]:
    fn()  # warmup connection
    times_ms: List[float] = []
    last_q = 0
    payload_bytes = 0
    for _ in range(repeats):
        with _QueryCounter() as qc:
            t0 = time.perf_counter()
            raw = fn()
            dt_ms = (time.perf_counter() - t0) * 1000.0
        times_ms.append(dt_ms)
        last_q = qc.count
        payload_bytes = len(raw)
    return round(statistics.median(times_ms), 1), last_q, payload_bytes


def _verify_user_parity(user: User, fixed_now: datetime) -> int:
    db = SessionLocal()
    try:
        rows = (
            db.connection()
            .execute(
                select(
                    TMDBSeries.tmdb_id,
                    TMDBSeries.tmdb_status,
                    TMDBSeries.first_air_date,
                    UserSeriesTracking.status,
                    UserSeriesTracking.is_rewatching,
                    UserSeriesTracking.added_at,
                    UserSeriesTracking.updated_at,
                )
                .join(TMDBSeries, TMDBSeries.tmdb_id == UserSeriesTracking.series_tmdb_id)
                .where(UserSeriesTracking.user_id == user.id)
            )
            .all()
        )
        metas = [
            SeriesMetaInput(
                tmdb_id=int(r[0]),
                tmdb_status=r[1],
                first_air_date=r[2],
                tracking_status=str(r[3]),
                is_rewatching=bool(r[4]),
                added_at=r[5],
                updated_at=r[6],
            )
            for r in rows
        ]
        leg_map, _ = load_progress_and_watch_counts_for_metas(
            db, user.id, metas, now_utc=fixed_now, include_platforms=True
        )
        tbl_map = load_progress_from_table(
            db, user.id, metas, effective_now=fixed_now, include_platforms=True
        )
        diffs = compare_progress_maps(leg_map, tbl_map, compare_platforms=True)
        if diffs:
            raise RuntimeError(f"Trovate {len(diffs)} differenze su {user.username}: {list(diffs.items())[:3]}")
        return len(metas)
    finally:
        db.close()


def _run_endpoint_once(user_id: int, endpoint: str, fixed_now: datetime) -> bytes:
    db = SessionLocal()
    try:
        user = db.get(User, user_id)
        assert user is not None
        if endpoint == "summary":
            items = load_user_series_summary_batch(db, user, now_utc=fixed_now)
            return _SUMMARY_ADAPTER.dump_json(items)
        cards = get_diary_next(db, user, now_utc=fixed_now)
        return _DIARY_NEXT_ADAPTER.dump_json(cards)
    finally:
        db.close()


def main() -> int:
    enforce_evening_window_confirmation("bench_series_progress_ab")
    db = SessionLocal()
    try:
        assert_test_smart_only(db)
        print("[Bench A/B v15.9.11] 1/3 Backfill completo user_series_progress...", flush=True)
        t_bf = time.perf_counter()
        chk = run_series_progress_consistency_check(db, trigger_source="bench_ab")
        bf_ms = (time.perf_counter() - t_bf) * 1000.0
        assert chk is not None
        print(
            f"  -> Backfill completato in {bf_ms:.1f} ms | utenti={chk.checked_users}, "
            f"serie={chk.checked_series}, scritte={chk.reconciled_or_populated}, diff={chk.mismatches_fixed}",
            flush=True,
        )

        users: List[User] = []
        for uname in (DEFAULT_REAL_BENCH_USER, STRESS_USERNAME):
            u = db.query(User).filter(User.username == uname).first()
            if u is not None:
                users.append(u)

        fixed_now = datetime.now(timezone.utc)
        print("[Bench A/B v15.9.11] 2/3 Verifica parita' bit-per-bit legacy vs table...", flush=True)
        for u in users:
            cnt = _verify_user_parity(u, fixed_now)
            print(f"  -> {u.username}: {cnt} serie verificate -> 0 differenze!", flush=True)

        print("\n[Bench A/B v15.9.11] 3/3 Avvio 3 giri alternati (legacy -> table) x 5 chiamate/giro...", flush=True)
        for u in users:
            for ep in ("summary", "diary_next"):
                leg_medians: List[float] = []
                tbl_medians: List[float] = []
                leg_q = tbl_q = 0
                for rnd in range(1, 4):
                    for mode in ("legacy", "table"):
                        mode_typed: SeriesProgressMode = mode  # type: ignore[assignment]
                        set_series_progress_mode(db, mode_typed)
                        med_ms, q_cnt, _sz = _measure_calls(
                            lambda uid=u.id, e=ep: _run_endpoint_once(uid, e, fixed_now),
                            repeats=5,
                        )
                        if mode == "legacy":
                            leg_medians.append(med_ms)
                            leg_q = q_cnt
                        else:
                            tbl_medians.append(med_ms)
                            tbl_q = q_cnt
                leg_med_all = round(statistics.median(leg_medians), 1)
                tbl_med_all = round(statistics.median(tbl_medians), 1)
                speedup = round(leg_med_all / tbl_med_all, 2) if tbl_med_all > 0 else 0.0
                pct = round((1.0 - (tbl_med_all / leg_med_all)) * 100.0, 1) if leg_med_all > 0 else 0.0
                print(
                    f"  [{u.username:13s} | {ep:10s}] "
                    f"legacy={leg_medians} (med={leg_med_all:6.1f} ms, {leg_q:2d} SQL) | "
                    f"table={tbl_medians} (med={tbl_med_all:6.1f} ms, {tbl_q:2d} SQL) | "
                    f"-{pct:.1f}% ({speedup:.2f}x)",
                    flush=True,
                )
        return 0
    finally:
        try:
            set_series_progress_mode(db, "shadow")
        finally:
            db.close()


if __name__ == "__main__":
    raise SystemExit(main())
