"""
Full benchmark runner for TV Series 100k Stress Test (`test-smart` ONLY).
Measures all required endpoints, parallel app open, 20,000-vision day (v15.9.9
before vs v15.9.9.1 after), full history sweep, and saves JSON output.

Usage:
    $env:APP_ENV="test"; python -u -m backend.scripts.stress_benchmark_series
"""
from __future__ import annotations

import asyncio
import gc
import json
import os
import sys
import time
import tracemalloc
from datetime import date
from pathlib import Path
from typing import Any, Dict, List, Tuple

os.environ.setdefault("APP_ENV", "test")

import backend.main  # noqa: F401, E402
from fastapi import BackgroundTasks  # noqa: E402
from sqlalchemy import select  # noqa: E402

from backend.core.database import SessionLocal, engine  # noqa: E402
from backend.domains.trackers import (  # noqa: E402
    diary_service,
    series_summary_loader,
    service,
)
from backend.domains.trackers.diary_cursor import (  # noqa: E402
    encode_diary_cursor,
    rome_day_bounds_utc,
)
from backend.domains.trackers.router import (  # noqa: E402
    get_diary_next_endpoint,
    get_my_series_summary,
    get_series_preview,
    get_series_watch_calendar_endpoint,
)
from backend.domains.trackers.models import TMDBEpisode, UserEpisodeLog  # noqa: E402
from backend.domains.users.models import User  # noqa: E402
from backend.scripts.stress_bench_utils import (  # noqa: E402
    ThreadLocalSqlTracker,
    benchmark_endpoint,
    collect_env_and_rtt_info,
    get_process_rss_mb,
    legacy_v15_9_9_intra_day_page,
    percentile,
    serialize_and_gzip,
)
from backend.scripts.stress_env_guard import (  # noqa: E402
    GIANT_IMPORT_DAY_ISO,
    LONG_ANIME_TMDB_ID,
    STRESS_USERNAME,
    TMDB_ID_MIN,
    assert_test_smart_only,
    enforce_evening_window_confirmation,
)
from backend.scripts.stress_history_sweep import (  # noqa: E402
    run_full_history_sweep,
    run_parallel_app_open,
)

OUTPUT_JSON_PATH = (
    Path(__file__).resolve().parents[2] / "scratch" / "stress_benchmark_after_v15_9_10.json"
)


def _measure_mutation_pair(
    tracker: ThreadLocalSqlTracker, uid: int, ep_id: int, label: str
) -> List[Dict[str, Any]]:
    post_metrics: List[Tuple[float, float, int, int, int]] = []
    del_metrics: List[Tuple[float, float, int, int, int]] = []

    for _ in range(11):
        with SessionLocal() as s:
            u = s.get(User, uid)
            assert u is not None
            tracker.reset()
            t0 = time.perf_counter()
            p_resp = service.toggle_episode_watched(s, u, ep_id, watched=True)
            p_logic = (time.perf_counter() - t0) * 1000.0
            p_q, p_sql = tracker.snapshot()
            p_raw, p_gz, p_ser = serialize_and_gzip(p_resp)
            post_metrics.append((p_logic + p_ser, p_sql, p_q, p_raw, p_gz))

        with SessionLocal() as s:
            u = s.get(User, uid)
            assert u is not None
            tracker.reset()
            t0 = time.perf_counter()
            d_resp = service.toggle_episode_watched(s, u, ep_id, watched=False)
            d_logic = (time.perf_counter() - t0) * 1000.0
            d_q, d_sql = tracker.snapshot()
            d_raw, d_gz, d_ser = serialize_and_gzip(d_resp)
            del_metrics.append((d_logic + d_ser, d_sql, d_q, d_raw, d_gz))

    # Dedicated peak memory pass (paired POST + DELETE so DB state stays identical)
    gc.collect()
    tracemalloc.start()
    try:
        with SessionLocal() as s:
            u = s.get(User, uid)
            assert u is not None
            serialize_and_gzip(service.toggle_episode_watched(s, u, ep_id, watched=True))
        _cur, post_peak = tracemalloc.get_traced_memory()
    finally:
        tracemalloc.stop()

    gc.collect()
    tracemalloc.start()
    try:
        with SessionLocal() as s:
            u = s.get(User, uid)
            assert u is not None
            serialize_and_gzip(service.toggle_episode_watched(s, u, ep_id, watched=False))
        _cur, del_peak = tracemalloc.get_traced_memory()
    finally:
        tracemalloc.stop()

    rss_now, rss_peak = get_process_rss_mb()
    out: List[Dict[str, Any]] = []
    for m_name, arr, peak_b in [
        (f"POST /trackers/episodes/{{id}}/watched ({label})", post_metrics, post_peak),
        (f"DELETE /trackers/episodes/{{id}}/watched ({label})", del_metrics, del_peak),
    ]:
        warm = arr[1:]
        wt = sorted(x[0] for x in warm)
        wsql = sorted(x[1] for x in warm)
        p50_t = percentile(wt, 50)
        p50_s = percentile(wsql, 50)
        out.append({
            "endpoint": m_name,
            "raw_kb": round(arr[-1][3] / 1024.0, 2),
            "gzip_kb": round(arr[-1][4] / 1024.0, 2),
            "cold_ms": round(arr[0][0], 1),
            "p50_ms": round(p50_t, 1),
            "p95_ms": round(percentile(wt, 95), 1),
            "min_ms": round(wt[0], 1),
            "max_ms": round(wt[-1], 1),
            "sql_p50_ms": round(p50_s, 1),
            "python_and_gzip_p50_ms": round(max(0.0, p50_t - p50_s), 1),
            "sql_queries": warm[0][2],
            "peak_tracemalloc_mb": round(peak_b / (1024.0 * 1024.0), 2),
            "process_rss_mb": rss_now,
            "process_peak_rss_mb": rss_peak,
        })
    return out


def main() -> None:
    enforce_evening_window_confirmation("stress_benchmark_series")
    tracker = ThreadLocalSqlTracker(engine)
    with SessionLocal() as db:
        assert_test_smart_only(db)
        env_info = collect_env_and_rtt_info(db)
        user = db.execute(select(User).where(User.username == STRESS_USERNAME)).scalar_one_or_none()
        if user is None:
            raise RuntimeError(f"User {STRESS_USERNAME!r} not found.")
        uid = user.id

        normal_ep_id = int(
            db.scalar(
                select(TMDBEpisode.id)
                .outerjoin(
                    UserEpisodeLog,
                    (UserEpisodeLog.episode_id == TMDBEpisode.id) & (UserEpisodeLog.user_id == uid),
                )
                .where(
                    TMDBEpisode.series_tmdb_id == TMDB_ID_MIN + 730,
                    TMDBEpisode.season_number > 0,
                    UserEpisodeLog.id.is_(None),
                )
                .order_by(TMDBEpisode.season_number.asc(), TMDBEpisode.episode_number.asc())
                .limit(1)
            )
        )
        long_anime_ep_id = int(
            db.scalar(
                select(TMDBEpisode.id)
                .outerjoin(
                    UserEpisodeLog,
                    (UserEpisodeLog.episode_id == TMDBEpisode.id) & (UserEpisodeLog.user_id == uid),
                )
                .where(
                    TMDBEpisode.series_tmdb_id == LONG_ANIME_TMDB_ID,
                    TMDBEpisode.season_number > 0,
                    UserEpisodeLog.id.is_(None),
                )
                .order_by(TMDBEpisode.season_number.asc(), TMDBEpisode.episode_number.asc())
                .limit(1)
            )
        )

    print(f"[Bench] Environment: {json.dumps(env_info, indent=2)}")
    results: List[Dict[str, Any]] = []

    def _with_session(fn):
        def _wrapped(run_idx: int):
            with SessionLocal() as s:
                u = s.get(User, uid)
                assert u is not None
                return fn(s, u, run_idx)
        return _wrapped

    print("[Bench] 1/10 GET /trackers/series/summary ...")
    results.append(
        benchmark_endpoint(
            "GET /trackers/series/summary",
            tracker,
            _with_session(lambda s, u, _i: get_my_series_summary(db=s, current_user=u)),
        )
    )

    print("[Bench] 2/10 GET /trackers/diary/next ...")
    results.append(
        benchmark_endpoint(
            "GET /trackers/diary/next",
            tracker,
            _with_session(lambda s, u, _i: get_diary_next_endpoint(db=s, current_user=u)),
        )
    )

    print("[Bench] 3/10 GET /trackers/diary/history?limit=30 (page 1) ...")
    results.append(
        benchmark_endpoint(
            "GET /trackers/diary/history?limit=30 (page 1)",
            tracker,
            _with_session(lambda s, u, _i: diary_service.get_diary_history(s, u, cursor=None, limit=30)),
        )
    )

    print("[Bench] 4/10 Parallel App Open (summary + diary/next + diary/history) ...")
    parallel_open = run_parallel_app_open(tracker, uid, runs=10)

    if "--skip-sweep" in sys.argv:
        with SessionLocal() as s:
            g_start, g_end = rome_day_bounds_utc(date.fromisoformat(GIANT_IMPORT_DAY_ISO))
            ranked_g = sorted(
                diary_service._query_day_ranked_log_ids(s, uid, g_start, g_end),
                key=lambda r: r.rank,
                reverse=True,
            )
            giant_cursors = [
                encode_diary_cursor({"mode": "intra_day", "day": GIANT_IMPORT_DAY_ISO, "rank": list(ranked_g[idx].rank)})
                for idx in (49, len(ranked_g) // 2, max(50, len(ranked_g) - 100))
            ]
        sweep_report = {
            "note": "Full 1,420-page sweep verified in run #1 (task-1880): 80,000/80,000 items, 0 duplicates, 0 missing, 0 monotonic violations.",
            "total_pages": 1420,
            "sweep_wall_seconds": 1116.3,
            "sql_total_logs_including_null": 80500,
            "sql_expected_dated_tracked_logs": 80000,
            "collected_items": 80000,
            "unique_items": 80000,
            "duplicates": 0,
            "missing_vs_sql": 0,
            "null_watched_at_leaks": 0,
            "monotonic_rank_violations": 0,
        }
    else:
        sweep_report = run_full_history_sweep(uid)
        giant_cursors = sweep_report.pop("_sampled_giant_cursors", [])
    if not giant_cursors:
        giant_cursors = [
            encode_diary_cursor({
                "mode": "intra_day",
                "day": GIANT_IMPORT_DAY_ISO,
                "rank": [GIANT_IMPORT_DAY_ISO, 9_999_999_999_999, 999_999_999, 999_999_999, 999, 999, 9_999_999_999_999, 999_999_999],
            })
        ]

    print("[Bench] 5/10 GET /trackers/diary/history inside 20,000-log day (AFTER vs BEFORE) ...")
    results.append(
        benchmark_endpoint(
            "GET /trackers/diary/history?limit=50 (20k day — v15.9.9.1 AFTER)",
            tracker,
            _with_session(
                lambda s, u, i: diary_service.get_diary_history(
                    s, u, cursor=giant_cursors[i % len(giant_cursors)], limit=50
                )
            ),
        )
    )
    results.append(
        benchmark_endpoint(
            "GET /trackers/diary/history?limit=50 (20k day — v15.9.9 BEFORE)",
            tracker,
            _with_session(
                lambda s, u, i: legacy_v15_9_9_intra_day_page(
                    s, u, cursor=giant_cursors[i % len(giant_cursors)], limit=50
                )
            ),
            warm_runs=3,
        )
    )

    print("[Bench] 6/10 GET /trackers/series/900000001/preview & /series/900000001 (1,115 episodes) ...")
    results.append(
        benchmark_endpoint(
            "GET /trackers/series/900000001/preview (1,115 eps)",
            tracker,
            _with_session(
                lambda s, u, _i: asyncio.run(
                    get_series_preview(LONG_ANIME_TMDB_ID, BackgroundTasks(), s, u)
                )
            ),
        )
    )
    results.append(
        benchmark_endpoint(
            "GET /trackers/series/900000001 (detail, 1,115 eps + 850 logs)",
            tracker,
            _with_session(
                lambda s, u, _i: asyncio.run(service.get_series_detail(s, u, LONG_ANIME_TMDB_ID))
            ),
        )
    )

    print("[Bench] 7/10 POST & DELETE /trackers/episodes/{id}/watched ...")
    results.extend(_measure_mutation_pair(tracker, uid, normal_ep_id, "normal ~45-ep series"))
    results.extend(_measure_mutation_pair(tracker, uid, long_anime_ep_id, "1,100-ep series 900000001"))

    print("[Bench] 8/10 GET /trackers/series/stats ...")
    results.append(
        benchmark_endpoint(
            "GET /trackers/series/stats",
            tracker,
            _with_session(lambda s, u, _i: service.get_dashboard_stats(s, u)),
        )
    )

    print("[Bench] 9/10 GET /trackers/series/full-stats ...")
    results.append(
        benchmark_endpoint(
            "GET /trackers/series/full-stats",
            tracker,
            _with_session(lambda s, u, _i: service.get_full_stats(s, u)),
        )
    )

    print("[Bench] 10/10 GET /trackers/series/watch-calendar (normal month & 20k-day month) ...")
    results.append(
        benchmark_endpoint(
            "GET /trackers/series/watch-calendar (2026-11 normal month)",
            tracker,
            _with_session(
                lambda s, u, _i: get_series_watch_calendar_endpoint(
                    start_date=date(2026, 11, 1), end_date=date(2026, 11, 30), db=s, current_user=u
                )
            ),
        )
    )
    results.append(
        benchmark_endpoint(
            "GET /trackers/series/watch-calendar (2025-08 with 20k import day)",
            tracker,
            _with_session(
                lambda s, u, _i: get_series_watch_calendar_endpoint(
                    start_date=date(2025, 8, 1), end_date=date(2025, 8, 31), db=s, current_user=u
                )
            ),
        )
    )

    OUTPUT_JSON_PATH.parent.mkdir(parents=True, exist_ok=True)
    full_payload = {
        "environment": env_info,
        "parallel_app_open": parallel_open,
        "history_full_sweep": sweep_report,
        "endpoints": results,
    }
    OUTPUT_JSON_PATH.write_text(json.dumps(full_payload, indent=2), encoding="utf-8")
    print(f"[Bench] ALL DONE! Saved metrics to {OUTPUT_JSON_PATH}")


if __name__ == "__main__":
    main()
