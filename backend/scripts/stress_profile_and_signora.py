"""
Profiler (`cProfile`) for `/series/summary` & `/diary/next` on `stress_series`,
plus full benchmark suite on `signora` (including `/series/watch-calendar` on
August 2026) on `test-smart` ONLY.

Usage:
    $env:APP_ENV="test"; python -u -m backend.scripts.stress_profile_and_signora before
    $env:APP_ENV="test"; python -u -m backend.scripts.stress_profile_and_signora after
"""
from __future__ import annotations

import cProfile
import io
import json
import os
import pstats
import sys
import time
from datetime import date
from pathlib import Path
from typing import Any, Callable, Dict, List

os.environ.setdefault("APP_ENV", "test")

import backend.main  # noqa: F401, E402
from fastapi.responses import Response  # noqa: E402
from sqlalchemy import select  # noqa: E402

from backend.core.database import SessionLocal, engine  # noqa: E402
from backend.domains.trackers import (  # noqa: E402
    diary_service,
    router as trackers_router_pkg,  # noqa: F401
    series_summary_loader,
    service,
)
from backend.domains.trackers.diary_cursor import (  # noqa: E402
    encode_diary_cursor,
    rome_day_bounds_utc,
)
from backend.domains.trackers.models import TMDBEpisode, UserEpisodeLog, UserSeriesTracking  # noqa: E402
from backend.domains.trackers.router import (  # noqa: E402
    get_diary_next_endpoint,
    get_my_series_summary,
    get_series_watch_calendar_endpoint,
)
from backend.domains.users.models import User  # noqa: E402
from backend.scripts.stress_bench_utils import (  # noqa: E402
    ThreadLocalSqlTracker,
    benchmark_endpoint,
    collect_env_and_rtt_info,
    serialize_and_gzip,
)
from backend.scripts.stress_env_guard import STRESS_USERNAME, assert_test_smart_only  # noqa: E402
from backend.scripts.stress_history_sweep import run_parallel_app_open  # noqa: E402

SCRATCH_DIR = Path(
    r"C:\Users\Fabrizio\.gemini\antigravity\brain\12ca3f24-4d13-4651-a03a-56b34a7b0b22\scratch"
)


def _encode_like_endpoint(result: Any) -> tuple[int, int, float]:
    """
    If an endpoint returns a pre-serialized `Response` (e.g. `TypeAdapter.dump_json`),
    only GZip its `body`; otherwise run `jsonable_encoder` + `json.dumps` + `gzip`.
    """
    import gzip

    if isinstance(result, Response):
        t0 = time.perf_counter()
        raw_bytes = bytes(result.body)
        gz_bytes = gzip.compress(raw_bytes, compresslevel=6)
        return (len(raw_bytes), len(gz_bytes), (time.perf_counter() - t0) * 1000.0)
    return serialize_and_gzip(result)


def _profile_callable(label: str, fn: Callable[[], Any]) -> Dict[str, Any]:
    # 1 warm-up call so SQLAlchemy metadata/caches are initialized
    fn()
    pr = cProfile.Profile()
    t0 = time.perf_counter()
    pr.enable()
    res = fn()
    raw_b, gz_b, _ = _encode_like_endpoint(res)
    pr.disable()
    wall_ms = (time.perf_counter() - t0) * 1000.0

    buf_tot = io.StringIO()
    ps_tot = pstats.Stats(pr, stream=buf_tot).sort_stats("tottime")
    ps_tot.print_stats(25)

    buf_cum = io.StringIO()
    ps_cum = pstats.Stats(pr, stream=buf_cum).sort_stats("cumtime")
    ps_cum.print_stats(25)

    return {
        "label": label,
        "wall_ms": round(wall_ms, 1),
        "raw_kb": round(raw_b / 1024.0, 2),
        "gzip_kb": round(gz_b / 1024.0, 2),
        "top_tottime": buf_tot.getvalue(),
        "top_cumtime": buf_cum.getvalue(),
    }


def benchmark_router_Aware(
    name: str,
    tracker: ThreadLocalSqlTracker,
    call_fn: Callable[[int], Any],
    warm_runs: int = 10,
) -> Dict[str, Any]:
    """Like `benchmark_endpoint`, supporting endpoints that return `Response` bytes directly."""
    import gc
    import tracemalloc
    from backend.scripts.stress_bench_utils import get_process_rss_mb, percentile

    gc.collect()
    tracker.reset()
    t0 = time.perf_counter()
    cold_res = call_fn(0)
    cold_logic = (time.perf_counter() - t0) * 1000.0
    cold_q, cold_sql = tracker.snapshot()
    raw_b, gz_b, cold_ser = _encode_like_endpoint(cold_res)
    cold_tot = cold_logic + cold_ser
    del cold_res

    wt: List[float] = []
    wsql: List[float] = []
    wser: List[float] = []
    wq: List[int] = []
    for idx in range(1, warm_runs + 1):
        tracker.reset()
        ts = time.perf_counter()
        res = call_fn(idx)
        l_ms = (time.perf_counter() - ts) * 1000.0
        q_c, s_ms = tracker.snapshot()
        raw_b, gz_b, ser_ms = _encode_like_endpoint(res)
        wt.append(l_ms + ser_ms)
        wsql.append(s_ms)
        wser.append(ser_ms)
        wq.append(q_c)
        del res

    gc.collect()
    tracemalloc.start()
    try:
        m_res = call_fn(warm_runs + 1)
        _encode_like_endpoint(m_res)
        _, peak_b = tracemalloc.get_traced_memory()
        del m_res
    finally:
        tracemalloc.stop()
    rss_now, rss_peak = get_process_rss_mb()

    swt, swsql, swser = sorted(wt), sorted(wsql), sorted(wser)
    p50_t = percentile(swt, 50)
    p50_s = percentile(swsql, 50)
    return {
        "endpoint": name,
        "raw_kb": round(raw_b / 1024.0, 2),
        "gzip_kb": round(gz_b / 1024.0, 2),
        "cold_ms": round(cold_tot, 1),
        "p50_ms": round(p50_t, 1),
        "p95_ms": round(percentile(swt, 95), 1),
        "min_ms": round(swt[0], 1),
        "max_ms": round(swt[-1], 1),
        "sql_p50_ms": round(p50_s, 1),
        "python_and_gzip_p50_ms": round(max(0.0, p50_t - p50_s), 1),
        "serialize_gzip_p50_ms": round(percentile(swser, 50), 1),
        "sql_queries": wq[0] if wq else cold_q,
        "peak_tracemalloc_mb": round(peak_b / (1024.0 * 1024.0), 2),
        "process_rss_mb": rss_now,
        "process_peak_rss_mb": rss_peak,
    }


def run_signora_suite(tracker: ThreadLocalSqlTracker) -> Dict[str, Any]:
    with SessionLocal() as db:
        signora = db.execute(select(User).where(User.username == "signora")).scalar_one()
        uid = signora.id
        s_start, s_end = rome_day_bounds_utc(date(2026, 8, 7))
        ranked_aug7 = sorted(
            diary_service._query_day_ranked_log_ids(db, uid, s_start, s_end),
            key=lambda r: r.rank,
            reverse=True,
        )
        aug7_cursor = encode_diary_cursor(
            {"mode": "intra_day", "day": "2026-08-07", "rank": list(ranked_aug7[49].rank)}
        )

    def _ws(fn):
        def _w(i: int):
            with SessionLocal() as s:
                u = s.get(User, uid)
                assert u is not None
                return fn(s, u, i)
        return _w

    eps: List[Dict[str, Any]] = [
        benchmark_router_Aware(
            "GET /trackers/series/summary",
            tracker,
            _ws(lambda s, u, _i: get_my_series_summary(db=s, current_user=u)),
        ),
        benchmark_router_Aware(
            "GET /trackers/diary/next",
            tracker,
            _ws(lambda s, u, _i: get_diary_next_endpoint(db=s, current_user=u)),
        ),
        benchmark_router_Aware(
            "GET /trackers/diary/history?limit=30 (page 1)",
            tracker,
            _ws(lambda s, u, _i: diary_service.get_diary_history(s, u, cursor=None, limit=30)),
        ),
        benchmark_router_Aware(
            "GET /trackers/diary/history?limit=50 (2026-08-07, 2,207 logs)",
            tracker,
            _ws(lambda s, u, _i: diary_service.get_diary_history(s, u, cursor=aug7_cursor, limit=50)),
        ),
        benchmark_router_Aware(
            "GET /trackers/series/stats",
            tracker,
            _ws(lambda s, u, _i: service.get_dashboard_stats(s, u)),
        ),
        benchmark_router_Aware(
            "GET /trackers/series/watch-calendar (2026-08, multi 1,500+ days)",
            tracker,
            _ws(
                lambda s, u, _i: get_series_watch_calendar_endpoint(
                    start_date=date(2026, 8, 1), end_date=date(2026, 8, 31), db=s, current_user=u
                )
            ),
        ),
        benchmark_router_Aware(
            "GET /trackers/series/watch-calendar (2026-11 normal month)",
            tracker,
            _ws(
                lambda s, u, _i: get_series_watch_calendar_endpoint(
                    start_date=date(2026, 11, 1), end_date=date(2026, 11, 30), db=s, current_user=u
                )
            ),
        ),
    ]
    return {"user": "signora", "endpoints": eps}


def main() -> None:
    phase = sys.argv[1] if len(sys.argv) > 1 else "before"
    tracker = ThreadLocalSqlTracker(engine)
    with SessionLocal() as db:
        assert_test_smart_only(db)
        env = collect_env_and_rtt_info(db)
        stress_u = db.execute(select(User).where(User.username == STRESS_USERNAME)).scalar_one()
        stress_uid = stress_u.id

    print(f"[Profile/{phase}] Running cProfile on stress_series (/series/summary & /diary/next)...")
    prof_summary = _profile_callable(
        "GET /trackers/series/summary (stress_series)",
        lambda: (lambda s: (get_my_series_summary(db=s, current_user=s.get(User, stress_uid)), s.close())[0])(SessionLocal()),
    )
    prof_next = _profile_callable(
        "GET /trackers/diary/next (stress_series)",
        lambda: (lambda s: (get_diary_next_endpoint(db=s, current_user=s.get(User, stress_uid)), s.close())[0])(SessionLocal()),
    )

    print(f"[Signora/{phase}] Running full signora benchmark suite (incl. Aug 2026 watch-calendar)...")
    signora_res = run_signora_suite(tracker)

    SCRATCH_DIR.mkdir(parents=True, exist_ok=True)
    out_path = SCRATCH_DIR / f"profile_and_signora_{phase}.json"
    out_path.write_text(
        json.dumps(
            {
                "phase": phase,
                "environment": env,
                "cprofile_summary": prof_summary,
                "cprofile_diary_next": prof_next,
                "signora": signora_res,
            },
            indent=2,
        ),
        encoding="utf-8",
    )
    print(f"[Done/{phase}] Saved to {out_path}")


if __name__ == "__main__":
    main()
