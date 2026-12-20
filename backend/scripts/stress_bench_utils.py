"""
Shared timing, SQL query/RTT instrumentation, memory profiling, JSON+GZip
serialization, and legacy v15.9.9 baseline helpers for the 100k Series stress test.
"""
from __future__ import annotations

import ctypes
import ctypes.wintypes
import gc
import gzip
import json
import os
import platform
import statistics
import threading
import time
import tracemalloc
from datetime import date
from typing import Any, Callable, Dict, List, Optional, Tuple

from fastapi.encoders import jsonable_encoder
from fastapi.responses import Response
from sqlalchemy import event, func, select, text
from sqlalchemy.engine import Engine
from sqlalchemy.orm import Session

from backend.domains.trackers.diary_cursor import (
    RankTuple,
    build_diary_episode_lite,
    build_diary_series_lite,
    compute_display_ranks_for_items,
    decode_diary_cursor,
    encode_diary_cursor,
    rome_day_bounds_utc,
)
from backend.domains.trackers.models import (
    TMDBEpisode,
    TMDBSeries,
    UserEpisodeLog,
    UserSeriesTracking,
)
from backend.domains.trackers.schemas import DiaryHistoryItem, DiaryHistoryPage
from backend.domains.trackers.series_progress import ensure_utc_datetime
from backend.domains.users.models import User


class _PROCESS_MEMORY_COUNTERS(ctypes.Structure):
    _fields_ = [
        ("cb", ctypes.wintypes.DWORD),
        ("PageFaultCount", ctypes.wintypes.DWORD),
        ("PeakWorkingSetSize", ctypes.c_size_t),
        ("WorkingSetSize", ctypes.c_size_t),
        ("QuotaPeakPagedPoolUsage", ctypes.c_size_t),
        ("QuotaPagedPoolUsage", ctypes.c_size_t),
        ("QuotaPeakNonPagedPoolUsage", ctypes.c_size_t),
        ("QuotaNonPagedPoolUsage", ctypes.c_size_t),
        ("PagefileUsage", ctypes.c_size_t),
        ("PeakPagefileUsage", ctypes.c_size_t),
    ]


def get_process_rss_mb() -> Tuple[float, float]:
    """Return `(current_rss_mb, peak_rss_mb)` on Windows x64 via K32GetProcessMemoryInfo."""
    if os.name != "nt":
        return (0.0, 0.0)
    counters = _PROCESS_MEMORY_COUNTERS()
    counters.cb = ctypes.sizeof(_PROCESS_MEMORY_COUNTERS)
    k32 = ctypes.windll.kernel32
    k32.GetCurrentProcess.restype = ctypes.c_void_p
    fn = getattr(k32, "K32GetProcessMemoryInfo", ctypes.windll.psapi.GetProcessMemoryInfo)
    fn.argtypes = [ctypes.c_void_p, ctypes.POINTER(_PROCESS_MEMORY_COUNTERS), ctypes.wintypes.DWORD]
    fn.restype = ctypes.wintypes.BOOL
    handle = k32.GetCurrentProcess()
    if not fn(handle, ctypes.byref(counters), counters.cb):
        return (0.0, 0.0)
    mb = 1024.0 * 1024.0
    return (round(counters.WorkingSetSize / mb, 2), round(counters.PeakWorkingSetSize / mb, 2))


class ThreadLocalSqlTracker:
    """Thread-safe per-thread SQL query counter and wall-time accumulator."""

    def __init__(self, engine: Engine) -> None:
        self._local = threading.local()
        event.listen(engine, "before_cursor_execute", self._before)
        event.listen(engine, "after_cursor_execute", self._after)

    def reset(self) -> None:
        self._local.count = 0
        self._local.sql_ms = 0.0
        self._local.t0 = 0.0

    def snapshot(self) -> Tuple[int, float]:
        return (
            int(getattr(self._local, "count", 0)),
            float(getattr(self._local, "sql_ms", 0.0)),
        )

    def _before(self, *_args: Any) -> None:
        self._local.t0 = time.perf_counter()

    def _after(self, *_args: Any) -> None:
        t0 = getattr(self._local, "t0", None)
        elapsed_ms = (time.perf_counter() - t0) * 1000.0 if t0 is not None else 0.0
        self._local.count = int(getattr(self._local, "count", 0)) + 1
        self._local.sql_ms = float(getattr(self._local, "sql_ms", 0.0)) + elapsed_ms


def percentile(sorted_vals: List[float], p: float) -> float:
    if not sorted_vals:
        return 0.0
    if len(sorted_vals) == 1:
        return sorted_vals[0]
    k = (len(sorted_vals) - 1) * (p / 100.0)
    f = int(k)
    c = min(f + 1, len(sorted_vals) - 1)
    if f == c:
        return sorted_vals[f]
    return sorted_vals[f] + (sorted_vals[c] - sorted_vals[f]) * (k - f)


def serialize_and_gzip(payload: Any) -> Tuple[int, int, float]:
    """Simulate FastAPI JSON response (or pre-serialized Response) + Starlette GZipMiddleware (level 6)."""
    t0 = time.perf_counter()
    if isinstance(payload, Response):
        raw_bytes = bytes(payload.body)
    else:
        encoded = jsonable_encoder(payload)
        raw_bytes = json.dumps(encoded, separators=(",", ":"), ensure_ascii=False).encode("utf-8")
    gz_bytes = gzip.compress(raw_bytes, compresslevel=6)
    elapsed_ms = (time.perf_counter() - t0) * 1000.0
    return (len(raw_bytes), len(gz_bytes), elapsed_ms)


def collect_env_and_rtt_info(db: Session) -> Dict[str, Any]:
    """Measure `SELECT 1` network RTT and inspect CPU + PostgreSQL server topology."""
    db.execute(text("SELECT 1")).scalar()
    rtts: List[float] = []
    for _ in range(30):
        t0 = time.perf_counter()
        db.execute(text("SELECT 1")).scalar()
        rtts.append((time.perf_counter() - t0) * 1000.0)
    rtts_sorted = sorted(rtts)
    pg_version = str(db.execute(text("SELECT version()")).scalar())
    pg_addr = str(db.execute(text("SELECT COALESCE(inet_server_addr()::text, 'local')")).scalar())
    pg_port = int(db.execute(text("SELECT COALESCE(inet_server_port(), 5432)")).scalar())
    rss_now, rss_peak = get_process_rss_mb()
    return {
        "client_os": f"{platform.system()} {platform.release()} ({platform.version()})",
        "client_cpu": platform.processor(),
        "client_logical_cores": os.cpu_count(),
        "python_version": platform.python_version(),
        "postgres_server_addr": f"{pg_addr}:{pg_port}",
        "postgres_version": pg_version,
        "rtt_select_1_ms": {
            "min": round(rtts_sorted[0], 2),
            "p50": round(percentile(rtts_sorted, 50), 2),
            "p95": round(percentile(rtts_sorted, 95), 2),
            "max": round(rtts_sorted[-1], 2),
            "mean": round(statistics.mean(rtts_sorted), 2),
        },
        "initial_rss_mb": rss_now,
        "initial_peak_rss_mb": rss_peak,
    }


def benchmark_endpoint(
    name: str,
    tracker: ThreadLocalSqlTracker,
    call_fn: Callable[[int], Any],
    *,
    warm_runs: int = 10,
    measure_memory: bool = True,
) -> Dict[str, Any]:
    """
    Run 1 cold call + `warm_runs` warm calls (measuring latency without tracemalloc
    distortion) + 1 dedicated `tracemalloc` peak memory pass.
    """
    gc.collect()
    tracker.reset()
    t0 = time.perf_counter()
    cold_payload = call_fn(0)
    cold_logic_ms = (time.perf_counter() - t0) * 1000.0
    cold_q, cold_sql_ms = tracker.snapshot()
    raw_len, gz_len, cold_ser_ms = serialize_and_gzip(cold_payload)
    cold_total_ms = cold_logic_ms + cold_ser_ms
    del cold_payload

    warm_totals: List[float] = []
    warm_sqls: List[float] = []
    warm_sers: List[float] = []
    warm_queries: List[int] = []

    for idx in range(1, warm_runs + 1):
        tracker.reset()
        t_start = time.perf_counter()
        payload = call_fn(idx)
        logic_ms = (time.perf_counter() - t_start) * 1000.0
        q_cnt, sql_ms = tracker.snapshot()
        r_len, g_len, ser_ms = serialize_and_gzip(payload)
        raw_len, gz_len = r_len, g_len
        warm_totals.append(logic_ms + ser_ms)
        warm_sqls.append(sql_ms)
        warm_sers.append(ser_ms)
        warm_queries.append(q_cnt)
        del payload

    peak_alloc_mb = 0.0
    rss_after_mb, rss_peak_mb = get_process_rss_mb()
    if measure_memory:
        gc.collect()
        tracemalloc.start()
        try:
            mem_payload = call_fn(warm_runs + 1)
            serialize_and_gzip(mem_payload)
            _cur, peak_bytes = tracemalloc.get_traced_memory()
            peak_alloc_mb = round(peak_bytes / (1024.0 * 1024.0), 2)
            del mem_payload
        finally:
            tracemalloc.stop()
        rss_after_mb, rss_peak_mb = get_process_rss_mb()

    s_tot = sorted(warm_totals)
    s_sql = sorted(warm_sqls)
    s_ser = sorted(warm_sers)
    p50_tot = percentile(s_tot, 50)
    p50_sql = percentile(s_sql, 50)

    return {
        "endpoint": name,
        "raw_bytes": raw_len,
        "raw_kb": round(raw_len / 1024.0, 2),
        "gzip_bytes": gz_len,
        "gzip_kb": round(gz_len / 1024.0, 2),
        "cold_ms": round(cold_total_ms, 1),
        "cold_sql_ms": round(cold_sql_ms, 1),
        "warm_runs": warm_runs,
        "p50_ms": round(p50_tot, 1),
        "p95_ms": round(percentile(s_tot, 95), 1),
        "min_ms": round(s_tot[0], 1) if s_tot else round(cold_total_ms, 1),
        "max_ms": round(s_tot[-1], 1) if s_tot else round(cold_total_ms, 1),
        "sql_p50_ms": round(p50_sql, 1),
        "python_and_gzip_p50_ms": round(max(0.0, p50_tot - p50_sql), 1),
        "serialize_gzip_p50_ms": round(percentile(s_ser, 50), 1),
        "sql_queries": warm_queries[0] if warm_queries else cold_q,
        "peak_tracemalloc_mb": peak_alloc_mb,
        "process_rss_mb": rss_after_mb,
        "process_peak_rss_mb": rss_peak_mb,
    }


def legacy_v15_9_9_intra_day_page(
    db: Session,
    current_user: User,
    cursor: str,
    limit: int = 50,
) -> DiaryHistoryPage:
    """
    Reconstructed v15.9.9 (pre-fix) intra_day query that joined full `TMDBSeries`
    and `TMDBEpisode` ORM objects for every row of the Rome day before slicing.
    Used ONLY for the Before/After comparison on the 20,000-vision day.
    """
    decoded = decode_diary_cursor(cursor)
    assert decoded and decoded.get("mode") == "intra_day"
    day_iso = str(decoded["day"])
    target_day = date.fromisoformat(day_iso)
    r = decoded["rank"]
    cursor_rank: RankTuple = (
        str(r[0]), int(r[1]), int(r[2]), int(r[3]), int(r[4]), int(r[5]), int(r[6]), int(r[7])
    )
    start_utc, end_utc = rome_day_bounds_utc(target_day)
    rows = db.execute(
        select(UserEpisodeLog, TMDBEpisode, TMDBSeries, UserSeriesTracking)
        .join(TMDBEpisode, TMDBEpisode.id == UserEpisodeLog.episode_id)
        .join(TMDBSeries, TMDBSeries.tmdb_id == TMDBEpisode.series_tmdb_id)
        .join(
            UserSeriesTracking,
            (UserSeriesTracking.series_tmdb_id == TMDBSeries.tmdb_id)
            & (UserSeriesTracking.user_id == UserEpisodeLog.user_id),
        )
        .where(
            UserEpisodeLog.user_id == current_user.id,
            UserEpisodeLog.watched_at.is_not(None),
            UserEpisodeLog.watched_at >= start_utc,
            UserEpisodeLog.watched_at < end_utc,
        )
    ).all()
    ep_ids = list({ep.id for _l, ep, _s, _t in rows})
    wc_by_ep = {
        int(eid): int(cnt or 0)
        for eid, cnt in db.execute(
            select(UserEpisodeLog.episode_id, func.count(UserEpisodeLog.id))
            .where(UserEpisodeLog.user_id == current_user.id, UserEpisodeLog.episode_id.in_(ep_ids))
            .group_by(UserEpisodeLog.episode_id)
        ).all()
    }
    items: List[DiaryHistoryItem] = []
    for log, ep, series, tracking in rows:
        w_utc = ensure_utc_datetime(log.watched_at)
        if w_utc is None:
            continue
        items.append(
            DiaryHistoryItem(
                log_id=log.id,
                watched_at=w_utc,
                rating=log.rating,
                has_notes=bool(log.notes and log.notes.strip()),
                series=build_diary_series_lite(tracking, series),
                episode=build_diary_episode_lite(ep, wc_by_ep.get(ep.id, 1)),
            )
        )
    ranked = compute_display_ranks_for_items(items)
    eligible = sorted((x for x in ranked if x.rank < cursor_rank), key=lambda x: x.rank, reverse=True)
    page_slice = eligible[:limit]
    next_c: Optional[str] = (
        encode_diary_cursor({"mode": "intra_day", "day": day_iso, "rank": list(page_slice[-1].rank)})
        if len(eligible) > limit
        else encode_diary_cursor({"mode": "before_day", "day": day_iso})
    )
    return DiaryHistoryPage(items=[x.item for x in reversed(page_slice)], next_cursor=next_c)
