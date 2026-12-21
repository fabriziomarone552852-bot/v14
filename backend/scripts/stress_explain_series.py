"""
Runs `EXPLAIN (ANALYZE, BUFFERS)` on the core SQL queries of TV Series for user
`stress_series` on `test-smart` (1,500 series, ~100k episodes, 80.5k logs) to
verify Index Scan vs Seq Scan behavior.

Usage:
    $env:APP_ENV="test"; python -m backend.scripts.stress_explain_series
"""
from __future__ import annotations

import json
import os
import re
from datetime import date, datetime
from pathlib import Path
from typing import Any, Dict, List

os.environ.setdefault("APP_ENV", "test")

import backend.main  # noqa: F401, E402
from sqlalchemy import select, text  # noqa: E402

from backend.core.database import SessionLocal  # noqa: E402
from backend.domains.trackers.diary_cursor import rome_day_bounds_utc  # noqa: E402
from backend.domains.users.models import User  # noqa: E402
from backend.scripts.stress_env_guard import (  # noqa: E402
    GIANT_IMPORT_DAY_ISO,
    LONG_ANIME_TMDB_ID,
    STRESS_USERNAME,
    TMDB_ID_MIN,
    assert_test_smart_only,
    enforce_evening_window_confirmation,
)

EXPLAIN_JSON_PATH = (
    Path(__file__).resolve().parents[2] / "scratch" / "stress_explain_after_v15_9_10.json"
)


def _explain(db, name: str, sql: str, params: Dict[str, Any]) -> Dict[str, Any]:
    rows = db.execute(text(f"EXPLAIN (ANALYZE, BUFFERS) {sql}"), params).scalars().all()
    plan_text = "\n".join(str(r) for r in rows)
    has_seq_scan = bool(re.search(r"\bSeq Scan on\b", plan_text))
    seq_tables = re.findall(r"Seq Scan on ([a-zA-Z0-9_]+)", plan_text)
    index_scans = re.findall(r"(Index(?: Only)? Scan|Bitmap Index Scan)[^\n]*", plan_text)
    exec_match = re.search(r"Execution Time:\s*([0-9.]+)\s*ms", plan_text)
    plan_match = re.search(r"Planning Time:\s*([0-9.]+)\s*ms", plan_text)
    return {
        "query_name": name,
        "execution_time_ms": float(exec_match.group(1)) if exec_match else None,
        "planning_time_ms": float(plan_match.group(1)) if plan_match else None,
        "has_seq_scan": has_seq_scan,
        "seq_scan_tables": seq_tables,
        "index_scans": index_scans,
        "plan": plan_text,
    }


def main() -> None:
    enforce_evening_window_confirmation("stress_explain_series")
    db = SessionLocal()
    try:
        assert_test_smart_only(db)
        user = db.execute(select(User).where(User.username == STRESS_USERNAME)).scalar_one_or_none()
        if user is None:
            raise RuntimeError(f"User {STRESS_USERNAME!r} not found.")
        uid = user.id

        giant_start, giant_end = rome_day_bounds_utc(date.fromisoformat(GIANT_IMPORT_DAY_ISO))
        aug_start, _ = rome_day_bounds_utc(date(2025, 8, 1))
        _, aug_end = rome_day_bounds_utc(date(2025, 8, 31))
        chunk_500 = list(range(TMDB_ID_MIN, TMDB_ID_MIN + 500))

        queries: List[tuple[str, str, Dict[str, Any]]] = [
            (
                "1. Summary: user_series_tracking JOIN tmdb_series (1,500 series)",
                """
                SELECT ust.id, ust.series_tmdb_id, ts.title
                FROM user_series_tracking ust
                JOIN tmdb_series ts ON ts.tmdb_id = ust.series_tmdb_id
                WHERE ust.user_id = :uid
                """,
                {"uid": uid},
            ),
            (
                "2. Summary/Next (v15.9.10): lightweight episode batch (all 1,500 series, no SQL sort)",
                """
                SELECT id, series_tmdb_id, season_number, episode_number, air_date, runtime
                FROM tmdb_episodes
                WHERE series_tmdb_id = ANY(:sids)
                """,
                {"sids": list(range(TMDB_ID_MIN, TMDB_ID_MIN + 1500))},
            ),
            (
                "3. Summary/Next (v15.9.10): GROUP BY episode_id COUNT(*), MAX(watched_at) covering index",
                """
                SELECT episode_id, COUNT(*), MAX(watched_at)
                FROM tv_user_episode_logs
                WHERE user_id = :uid
                GROUP BY episode_id
                """,
                {"uid": uid},
            ),
            (
                "4. Diary History: top-31 probe ORDER BY watched_at DESC, id DESC",
                """
                SELECT l.watched_at
                FROM tv_user_episode_logs l
                JOIN tmdb_episodes e ON e.id = l.episode_id
                JOIN user_series_tracking ust
                  ON ust.series_tmdb_id = e.series_tmdb_id AND ust.user_id = l.user_id
                WHERE l.user_id = :uid AND l.watched_at IS NOT NULL
                ORDER BY l.watched_at DESC, l.id DESC
                LIMIT 31
                """,
                {"uid": uid},
            ),
            (
                "5. Diary History (v15.9.9.1): 5-column scalar scan on 20,000-log Rome day",
                """
                SELECT l.id, l.watched_at, e.series_tmdb_id, e.season_number, e.episode_number
                FROM tv_user_episode_logs l
                JOIN tmdb_episodes e ON e.id = l.episode_id
                JOIN user_series_tracking ust
                  ON ust.series_tmdb_id = e.series_tmdb_id AND ust.user_id = l.user_id
                WHERE l.user_id = :uid
                  AND l.watched_at IS NOT NULL
                  AND l.watched_at >= :start_utc
                  AND l.watched_at < :end_utc
                """,
                {"uid": uid, "start_utc": giant_start, "end_utc": giant_end},
            ),
            (
                "6. Preview/Detail: episodes of 1,100-ep series (900000001)",
                """
                SELECT *
                FROM tmdb_episodes
                WHERE series_tmdb_id = :tid
                ORDER BY season_number ASC, episode_number ASC
                """,
                {"tid": LONG_ANIME_TMDB_ID},
            ),
            (
                "7. Single-series mutation recompute (v15.9.10): watched agg for 900000001",
                """
                SELECT l.episode_id, COUNT(*), MAX(l.watched_at)
                FROM tv_user_episode_logs l
                JOIN tmdb_episodes e ON e.id = l.episode_id
                WHERE l.user_id = :uid AND e.series_tmdb_id = :tid
                GROUP BY l.episode_id
                """,
                {"uid": uid, "tid": LONG_ANIME_TMDB_ID},
            ),
            (
                "8. Dashboard Stats (v15.9.10): watched_at UTC range [year_start, next_year)",
                """
                SELECT COUNT(id)
                FROM tv_user_episode_logs
                WHERE user_id = :uid
                  AND watched_at IS NOT NULL
                  AND watched_at >= '2025-12-31 23:00:00+00'::timestamptz
                  AND watched_at < '2026-12-31 23:00:00+00'::timestamptz
                """,
                {"uid": uid},
            ),
            (
                "9. Dashboard Stats (v15.9.10): last_ep top-1 index walk watched_at IS NOT NULL",
                """
                SELECT episode_id
                FROM tv_user_episode_logs
                WHERE user_id = :uid AND watched_at IS NOT NULL
                ORDER BY watched_at DESC, id DESC
                LIMIT 1
                """,
                {"uid": uid},
            ),
            (
                "10. Watch Calendar: 2025-08 month containing 20,000-log day",
                """
                SELECT l.id, l.watched_at, e.id, ts.tmdb_id, ust.id
                FROM tv_user_episode_logs l
                JOIN tmdb_episodes e ON e.id = l.episode_id
                JOIN tmdb_series ts ON ts.tmdb_id = e.series_tmdb_id
                JOIN user_series_tracking ust
                  ON ust.series_tmdb_id = ts.tmdb_id AND ust.user_id = l.user_id
                WHERE l.user_id = :uid
                  AND l.watched_at IS NOT NULL
                  AND l.watched_at >= :start_utc
                  AND l.watched_at < :end_utc
                ORDER BY l.watched_at ASC, l.id ASC
                """,
                {"uid": uid, "start_utc": aug_start, "end_utc": aug_end},
            ),
        ]

        out = []
        for q_name, sql, params in queries:
            res = _explain(db, q_name, sql, params)
            print(
                f"[EXPLAIN] {q_name}\n"
                f"   -> exec={res['execution_time_ms']} ms | seq_scan={res['has_seq_scan']} ({res['seq_scan_tables']})"
            )
            out.append(res)

        EXPLAIN_JSON_PATH.parent.mkdir(parents=True, exist_ok=True)
        EXPLAIN_JSON_PATH.write_text(json.dumps(out, indent=2), encoding="utf-8")
        print(f"[EXPLAIN] Saved 10 EXPLAIN ANALYZE plans to {EXPLAIN_JSON_PATH}")
    finally:
        db.close()


if __name__ == "__main__":
    main()
