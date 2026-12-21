"""
Profiler (`cProfile`) for `/series/summary` & `/diary/next` on `stress_series`,
plus full benchmark suite on the real benchmark user (`dana.darc` on the new PG17
`test-smart`, with automatic fallback to `signora` or `BENCH_REAL_USER`).

Usage:
    $env:APP_ENV="test"; python -u -m backend.scripts.stress_profile_and_signora after
    $env:APP_ENV="test"; $env:BENCH_REAL_USER="dana.darc"; python -u -m backend.scripts.stress_profile_and_signora after
"""
from __future__ import annotations

import cProfile
import io
import json
import os
import pstats
import sys
import time
from collections import Counter
from datetime import date
import calendar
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
    get_diary_history_endpoint,
    get_diary_next_endpoint,
    get_my_series_summary,
    get_series_watch_calendar_endpoint,
)
from backend.domains.trackers.series_progress import ROME_TZ, ensure_utc_datetime  # noqa: E402
from backend.domains.users.models import User  # noqa: E402
from backend.scripts.stress_bench_utils import (  # noqa: E402
    ThreadLocalSqlTracker,
    benchmark_endpoint,
    collect_env_and_rtt_info,
    serialize_and_gzip,
)
from backend.scripts.stress_env_guard import (  # noqa: E402
    DEFAULT_REAL_BENCH_USER,
    STRESS_USERNAME,
    assert_test_smart_only,
    enforce_evening_window_confirmation,
)
from backend.scripts.stress_history_sweep import run_parallel_app_open  # noqa: E402

SCRATCH_DIR = Path(__file__).resolve().parents[2] / "scratch"
PREFERRED_REAL_USERS = (DEFAULT_REAL_BENCH_USER,)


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


def _resolve_real_benchmark_user(db) -> User:
    explicit = os.environ.get("BENCH_REAL_USER", "").strip()
    candidates = (explicit,) if explicit else PREFERRED_REAL_USERS
    for uname in candidates:
        if not uname:
            continue
        found = db.execute(select(User).where(User.username == uname)).scalar_one_or_none()
        if found is not None:
            return found
    raise RuntimeError(
        f"Real benchmark user not found (checked {candidates!r}). Set BENCH_REAL_USER=<username>."
    )


def run_real_user_suite(tracker: ThreadLocalSqlTracker) -> Dict[str, Any]:
    with SessionLocal() as db:
        real_u = _resolve_real_benchmark_user(db)
        uid = real_u.id
        uname = real_u.username

        # Discover busiest Rome day and busiest month dynamically for this real user
        watched_dts = (
            db.connection()
            .execute(
                select(UserEpisodeLog.watched_at)
                .join(TMDBEpisode, TMDBEpisode.id == UserEpisodeLog.episode_id)
                .join(
                    UserSeriesTracking,
                    (UserSeriesTracking.series_tmdb_id == TMDBEpisode.series_tmdb_id)
                    & (UserSeriesTracking.user_id == UserEpisodeLog.user_id),
                )
                .where(UserEpisodeLog.user_id == uid, UserEpisodeLog.watched_at.is_not(None))
            )
            .scalars()
            .all()
        )
        day_counts: Counter[date] = Counter()
        month_counts: Counter[tuple[int, int]] = Counter()
        for raw_dt in watched_dts:
            w_utc = ensure_utc_datetime(raw_dt)
            if w_utc is not None:
                d_rome = w_utc.astimezone(ROME_TZ).date()
                day_counts[d_rome] += 1
                month_counts[(d_rome.year, d_rome.month)] += 1

        if day_counts.get(date(2026, 8, 7), 0) >= 50:
            heavy_day = date(2026, 8, 7)
        elif day_counts:
            heavy_day = day_counts.most_common(1)[0][0]
        else:
            heavy_day = date(2026, 8, 7)
        heavy_day_count = day_counts.get(heavy_day, 0)

        heavy_cursor = None
        if heavy_day_count > 50:
            s_start, s_end = rome_day_bounds_utc(heavy_day)
            ranked_hd = sorted(
                diary_service._query_day_ranked_log_ids(db, uid, s_start, s_end),
                key=lambda r: r.rank,
                reverse=True,
            )
            heavy_cursor = encode_diary_cursor(
                {"mode": "intra_day", "day": heavy_day.isoformat(), "rank": list(ranked_hd[49].rank)}
            )

        if month_counts.get((2026, 8), 0) >= 500:
            heavy_ym = (2026, 8)
        elif month_counts:
            heavy_ym = month_counts.most_common(1)[0][0]
        else:
            heavy_ym = (2026, 8)
        hy, hm = heavy_ym
        heavy_m_start = date(hy, hm, 1)
        heavy_m_end = date(hy, hm, calendar.monthrange(hy, hm)[1])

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
            _ws(lambda s, u, _i: get_diary_history_endpoint(cursor=None, limit=30, db=s, current_user=u)),
        ),
    ]
    if heavy_cursor is not None:
        eps.append(
            benchmark_router_Aware(
                f"GET /trackers/diary/history?limit=50 ({heavy_day.isoformat()}, {heavy_day_count} logs)",
                tracker,
                _ws(lambda s, u, _i: get_diary_history_endpoint(cursor=heavy_cursor, limit=50, db=s, current_user=u)),
            )
        )
    eps.extend([
        benchmark_router_Aware(
            "GET /trackers/series/stats",
            tracker,
            _ws(lambda s, u, _i: service.get_dashboard_stats(s, u)),
        ),
        benchmark_router_Aware(
            f"GET /trackers/series/watch-calendar ({hy:04d}-{hm:02d} heavy month)",
            tracker,
            _ws(
                lambda s, u, _i: get_series_watch_calendar_endpoint(
                    start_date=heavy_m_start, end_date=heavy_m_end, db=s, current_user=u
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
    ])
    return {"user": uname, "endpoints": eps}


def main() -> None:
    enforce_evening_window_confirmation("stress_profile_and_signora")
    positional = [a for a in sys.argv[1:] if not a.startswith("--")]
    phase = positional[0] if positional else "after"
    tracker = ThreadLocalSqlTracker(engine)
    with SessionLocal() as db:
        assert_test_smart_only(db)
        env = collect_env_and_rtt_info(db)
        stress_u = db.execute(select(User).where(User.username == STRESS_USERNAME)).scalar_one_or_none()
        stress_uid = stress_u.id if stress_u is not None else None

    prof_summary: Dict[str, Any] | None = None
    prof_next: Dict[str, Any] | None = None
    if stress_uid is not None:
        print(f"[Profile/{phase}] Running cProfile on stress_series (/series/summary & /diary/next)...")
        prof_summary = _profile_callable(
            "GET /trackers/series/summary (stress_series)",
            lambda: (lambda s: (get_my_series_summary(db=s, current_user=s.get(User, stress_uid)), s.close())[0])(SessionLocal()),
        )
        prof_next = _profile_callable(
            "GET /trackers/diary/next (stress_series)",
            lambda: (lambda s: (get_diary_next_endpoint(db=s, current_user=s.get(User, stress_uid)), s.close())[0])(SessionLocal()),
        )
    else:
        print(f"[Profile/{phase}] Utente '{STRESS_USERNAME}' non presente: cProfile sintetico saltato.")

    print(f"[RealUser/{phase}] Running full real-user benchmark suite ({DEFAULT_REAL_BENCH_USER})...")
    real_res = run_real_user_suite(tracker)

    SCRATCH_DIR.mkdir(parents=True, exist_ok=True)
    out_path = SCRATCH_DIR / f"profile_and_{real_res['user']}_{phase}.json"
    out_path.write_text(
        json.dumps(
            {
                "phase": phase,
                "environment": env,
                "cprofile_summary": prof_summary,
                "cprofile_diary_next": prof_next,
                "real_user": real_res,
            },
            indent=2,
        ),
        encoding="utf-8",
    )
    print(f"[Done/{phase}] Saved to {out_path}")


if __name__ == "__main__":
    main()
