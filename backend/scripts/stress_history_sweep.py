"""
Parallel App-Open benchmark and Full History Pagination Sweep verifier for the
100k TV Series stress test (`test-smart` ONLY).
"""
from __future__ import annotations

import time
from concurrent.futures import ThreadPoolExecutor
from typing import Any, Dict, List, Tuple

from sqlalchemy import func, select

from backend.core.database import SessionLocal
from backend.domains.trackers import diary_service
from backend.domains.trackers.router import (
    get_diary_next_endpoint,
    get_my_series_summary,
)
from backend.domains.trackers.diary_cursor import (
    compute_ranks_for_scalar_rows,
    decode_diary_cursor,
)
from backend.domains.trackers.models import (
    TMDBEpisode,
    UserEpisodeLog,
    UserSeriesTracking,
)
from backend.domains.users.models import User
from backend.scripts.stress_bench_utils import (
    ThreadLocalSqlTracker,
    percentile,
    serialize_and_gzip,
)
from backend.scripts.stress_env_guard import GIANT_IMPORT_DAY_ISO


def run_parallel_app_open(
    tracker: ThreadLocalSqlTracker, user_id: int, runs: int = 10
) -> Dict[str, Any]:
    """Measure concurrent `summary` + `diary/next` + `diary/history?limit=30`."""
    def _one_worker(kind: str) -> Tuple[float, float, int, int, int]:
        with SessionLocal() as s:
            tracker.reset()
            u = s.get(User, user_id)
            assert u is not None
            t0 = time.perf_counter()
            if kind == "summary":
                data = get_my_series_summary(db=s, current_user=u)
            elif kind == "next":
                data = get_diary_next_endpoint(db=s, current_user=u)
            else:
                data = diary_service.get_diary_history(s, u, cursor=None, limit=30)
            logic_ms = (time.perf_counter() - t0) * 1000.0
            q_cnt, sql_ms = tracker.snapshot()
            r_len, g_len, ser_ms = serialize_and_gzip(data)
            return (logic_ms + ser_ms, sql_ms, q_cnt, r_len, g_len)

    wall_times: List[float] = []
    cold_wall = 0.0
    tot_raw = tot_gz = tot_q = 0

    with ThreadPoolExecutor(max_workers=3) as pool:
        for i in range(runs + 1):
            t0 = time.perf_counter()
            futs = [pool.submit(_one_worker, k) for k in ("summary", "next", "history")]
            res = [f.result() for f in futs]
            wall_ms = (time.perf_counter() - t0) * 1000.0
            if i == 0:
                cold_wall = wall_ms
            else:
                wall_times.append(wall_ms)
            tot_q = sum(r[2] for r in res)
            tot_raw = sum(r[3] for r in res)
            tot_gz = sum(r[4] for r in res)

    ws = sorted(wall_times)
    return {
        "endpoint": "PARALLEL APP OPEN (summary + diary/next + diary/history?limit=30)",
        "raw_kb": round(tot_raw / 1024.0, 2),
        "gzip_kb": round(tot_gz / 1024.0, 2),
        "cold_ms": round(cold_wall, 1),
        "p50_ms": round(percentile(ws, 50), 1),
        "p95_ms": round(percentile(ws, 95), 1),
        "min_ms": round(ws[0], 1),
        "max_ms": round(ws[-1], 1),
        "sql_queries": tot_q,
    }


def run_full_history_sweep(user_id: int) -> Dict[str, Any]:
    """
    Paginate the entire 80,000-log history (`limit=30` page 1, then `limit=50`)
    and verify 0 duplicates, 0 missing vs SQL COUNT, 0 NULLs, and strict
    monotonic display rank across all pages.
    """
    print("[Sweep] Starting full pagination sweep of /trackers/diary/history (limit=30 then 50)...")
    t_sweep = time.perf_counter()
    pages_items = []
    page_times_ms: List[float] = []
    giant_day_times_ms: List[float] = []
    giant_cursors: List[str] = []

    cursor = None
    page_idx = 0
    with SessionLocal() as db:
        expected_dated_tracked = int(
            db.scalar(
                select(func.count(UserEpisodeLog.id))
                .join(TMDBEpisode, TMDBEpisode.id == UserEpisodeLog.episode_id)
                .join(
                    UserSeriesTracking,
                    (UserSeriesTracking.series_tmdb_id == TMDBEpisode.series_tmdb_id)
                    & (UserSeriesTracking.user_id == UserEpisodeLog.user_id),
                )
                .where(UserEpisodeLog.user_id == user_id, UserEpisodeLog.watched_at.is_not(None))
            )
            or 0
        )
        total_logs_including_null = int(
            db.scalar(select(func.count(UserEpisodeLog.id)).where(UserEpisodeLog.user_id == user_id))
            or 0
        )

    while True:
        lim = 30 if page_idx == 0 else 50
        dec = decode_diary_cursor(cursor) if cursor else None
        is_giant_intra = bool(
            dec and dec.get("mode") == "intra_day" and dec.get("day") == GIANT_IMPORT_DAY_ISO
        )
        if is_giant_intra and cursor is not None:
            giant_cursors.append(cursor)

        with SessionLocal() as s:
            u = s.get(User, user_id)
            assert u is not None
            t0 = time.perf_counter()
            page = diary_service.get_diary_history(s, u, cursor=cursor, limit=lim)
            dt_ms = (time.perf_counter() - t0) * 1000.0

        page_times_ms.append(dt_ms)
        if is_giant_intra:
            giant_day_times_ms.append(dt_ms)
        pages_items.append(page.items)
        page_idx += 1
        if page_idx % 300 == 0:
            print(f"[Sweep] ...fetched {page_idx} pages ({sum(len(p) for p in pages_items)} items)...")
        if not page.next_cursor:
            break
        cursor = page.next_cursor

    sweep_wall_s = time.perf_counter() - t_sweep
    chronological_items = [it for p in reversed(pages_items) for it in p]
    all_log_ids = [it.log_id for it in chronological_items]
    unique_count = len(set(all_log_ids))
    null_count = sum(1 for it in chronological_items if it.watched_at is None)

    scalar_rows = [
        (
            it.log_id,
            it.watched_at,
            it.series.tmdb_id,
            it.episode.season_number,
            it.episode.episode_number,
        )
        for it in chronological_items
    ]
    rank_by_id = {r.log_id: r.rank for r in compute_ranks_for_scalar_rows(scalar_rows)}
    ordered_ranks = [rank_by_id[lid] for lid in all_log_ids]
    monotonic_violations = sum(
        1 for i in range(len(ordered_ranks) - 1) if not (ordered_ranks[i] < ordered_ranks[i + 1])
    )

    pts = sorted(page_times_ms)
    gts = sorted(giant_day_times_ms)
    sampled_giant_cursors = (
        [giant_cursors[0], giant_cursors[len(giant_cursors) // 2], giant_cursors[-1]]
        if giant_cursors
        else []
    )

    print(
        f"[Sweep] Completed {len(pages_items)} pages in {sweep_wall_s:.1f}s | "
        f"Items={len(all_log_ids)}/{expected_dated_tracked} | "
        f"Duplicates={len(all_log_ids) - unique_count} | MonotonicViolations={monotonic_violations}"
    )
    return {
        "total_pages": len(pages_items),
        "sweep_wall_seconds": round(sweep_wall_s, 2),
        "sql_total_logs_including_null": total_logs_including_null,
        "sql_expected_dated_tracked_logs": expected_dated_tracked,
        "collected_items": len(all_log_ids),
        "unique_items": unique_count,
        "duplicates": len(all_log_ids) - unique_count,
        "missing_vs_sql": expected_dated_tracked - unique_count,
        "null_watched_at_leaks": null_count,
        "monotonic_rank_violations": monotonic_violations,
        "all_pages_latency_ms": {
            "p50": round(percentile(pts, 50), 1),
            "p95": round(percentile(pts, 95), 1),
            "max": round(pts[-1], 1) if pts else 0.0,
        },
        "giant_day_pages_count": len(gts),
        "giant_day_sweep_logic_only_ms": {
            "p50": round(percentile(gts, 50), 1),
            "p95": round(percentile(gts, 95), 1),
            "max": round(gts[-1], 1) if gts else 0.0,
        },
        "_sampled_giant_cursors": sampled_giant_cursors,
    }
