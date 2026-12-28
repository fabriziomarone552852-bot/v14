"""
Confronto bit-per-bit `legacy` vs `table` (`compare_progress_maps`), logging diagnostico
aggregato/rate-limited su `series_progress_mismatch_log` (`v15.9.11`) e contatore
persistente dei confronti `shadow` saltati per concorrenza (`v15.9.19`).
"""
from __future__ import annotations

import json
import threading
from datetime import date, datetime, timedelta, timezone
from typing import Any, Dict, Optional

from sqlalchemy import Connection, select
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.dialects.sqlite import insert as sqlite_insert
from sqlalchemy.orm import Session

from backend.domains.config.models import Config
from backend.domains.trackers.progress_models import SeriesProgressMismatchLog
from backend.domains.trackers.series_progress import (
    DiaryPlacement,
    SeriesProgressResult,
    ensure_utc_datetime,
)
from backend.domains.trackers.series_progress_row_calc import CONFIG_KEY_FALLBACK_COUNT

CONFIG_KEY_SHADOW_SKIPPED = "series_progress_shadow_skipped"

MAX_DAILY_LOG_WARNINGS = 5
_warn_lock = threading.Lock()
_warn_day: date | None = None
_warn_series_today: set[int] = set()


def should_emit_daily_log_warning(rome_day: date, series_tmdb_id: int) -> bool:
    global _warn_day, _warn_series_today
    with _warn_lock:
        if _warn_day != rome_day:
            _warn_day = rome_day
            _warn_series_today = set()
        if series_tmdb_id in _warn_series_today or len(_warn_series_today) >= MAX_DAILY_LOG_WARNINGS:
            return False
        _warn_series_today.add(series_tmdb_id)
        return True


def reset_daily_warning_limiter_for_tests() -> None:
    global _warn_day, _warn_series_today
    with _warn_lock:
        _warn_day = None
        _warn_series_today = set()


def _serialize_diary(d: Optional[DiaryPlacement]) -> Optional[dict[str, Any]]:
    if d is None:
        return None
    lw = ensure_utc_datetime(d.last_activity_at)
    return {
        "section": d.section,
        "episode_id": d.episode_id,
        "remaining_after": d.remaining_after,
        "last_activity_at": lw.isoformat() if lw else None,
        "is_new_release": d.is_new_release,
    }


def compare_progress_maps(
    legacy_map: Dict[int, SeriesProgressResult],
    table_map: Dict[int, SeriesProgressResult],
    *,
    compare_platforms: bool = True,
) -> Dict[int, dict[str, Any]]:
    diffs: Dict[int, dict[str, Any]] = {}
    all_sids = sorted(set(legacy_map.keys()) | set(table_map.keys()))
    for sid in all_sids:
        leg = legacy_map.get(sid)
        tbl = table_map.get(sid)
        if leg is None or tbl is None:
            diffs[sid] = {"missing_in": "table" if tbl is None else "legacy"}
            continue

        field_diffs: dict[str, Any] = {}
        for attr in ("status", "episodes_total", "episodes_aired", "episodes_watched", "watched_minutes", "next_episode_id"):
            lv, tv = getattr(leg, attr), getattr(tbl, attr)
            if lv != tv:
                field_diffs[attr] = {"legacy": lv, "table": tv}

        lw_leg = ensure_utc_datetime(leg.last_watched_at)
        lw_tbl = ensure_utc_datetime(tbl.last_watched_at)
        if lw_leg != lw_tbl:
            field_diffs["last_watched_at"] = {
                "legacy": lw_leg.isoformat() if lw_leg else None,
                "table": lw_tbl.isoformat() if lw_tbl else None,
            }

        d_leg, d_tbl = _serialize_diary(leg.diary), _serialize_diary(tbl.diary)
        if d_leg != d_tbl:
            field_diffs["diary"] = {"legacy": d_leg, "table": d_tbl}

        if compare_platforms and sorted(leg.episode_platforms) != sorted(tbl.episode_platforms):
            field_diffs["episode_platforms"] = {"legacy": leg.episode_platforms, "table": tbl.episode_platforms}

        if field_diffs:
            diffs[sid] = field_diffs
    return diffs


def _parse_shadow_skipped_payload(raw_value: Optional[str]) -> dict[str, Any]:
    if not raw_value:
        return {"total": 0, "by_day": {}, "last_skipped_at": None, "last_endpoint": None}
    try:
        parsed = json.loads(raw_value)
        if not isinstance(parsed, dict):
            return {"total": 0, "by_day": {}, "last_skipped_at": None, "last_endpoint": None}
        total = int(parsed.get("total") or 0)
        raw_days = parsed.get("by_day")
        by_day: dict[str, int] = {}
        if isinstance(raw_days, dict):
            for k, v in raw_days.items():
                if isinstance(k, str):
                    try:
                        by_day[k] = max(0, int(v))
                    except (TypeError, ValueError):
                        continue
        return {
            "total": max(0, total),
            "by_day": by_day,
            "last_skipped_at": parsed.get("last_skipped_at"),
            "last_endpoint": parsed.get("last_endpoint"),
        }
    except (ValueError, TypeError):
        return {"total": 0, "by_day": {}, "last_skipped_at": None, "last_endpoint": None}


def get_shadow_skipped_stats(conn: Connection, *, seven_days_ago_rome: date) -> tuple[int, int]:
    """Ritorna `(shadow_skipped_total, shadow_skipped_last_7d)` dalla tabella `config`."""
    raw = conn.execute(
        select(Config.value).where(Config.key == CONFIG_KEY_SHADOW_SKIPPED)
    ).scalar_one_or_none()
    data = _parse_shadow_skipped_payload(raw)
    last_7d = 0
    for day_str, cnt in data["by_day"].items():
        try:
            if date.fromisoformat(day_str) >= seven_days_ago_rome:
                last_7d += int(cnt)
        except ValueError:
            continue
    return int(data["total"]), last_7d


def record_shadow_skipped_event(
    db: Session,
    *,
    rome_day: date,
    count: int,
    endpoint: str,
) -> None:
    """
    Incrementa il contatore persistente dei confronti `shadow` saltati per scritture
    concorrenti continue (dopo 1 retry). Apre una breve sessione dedicata dopo la chiusura
    dello snapshot, senza mai modificare i criteri di promozione ne' `series_progress_mismatch_log`.
    """
    if count <= 0:
        return
    now_iso = datetime.now(timezone.utc).isoformat()
    day_key = rome_day.isoformat()
    cutoff_prune = rome_day - timedelta(days=35)
    diag_sess = Session(bind=db.get_bind())
    try:
        conn = diag_sess.connection()
        is_pg = conn.dialect.name == "postgresql"
        ins_fn = pg_insert if is_pg else sqlite_insert
        empty_json = json.dumps({"total": 0, "by_day": {}, "last_skipped_at": None, "last_endpoint": None})
        conn.execute(
            ins_fn(Config)
            .values(
                key=CONFIG_KEY_SHADOW_SKIPPED,
                value=empty_json,
                descrizione="Contatore confronti shadow saltati per scritture concorrenti",
            )
            .on_conflict_do_nothing(index_elements=["key"])
        )

        stmt = select(Config).where(Config.key == CONFIG_KEY_SHADOW_SKIPPED)
        if is_pg:
            stmt = stmt.with_for_update()
        cfg = diag_sess.execute(stmt).scalar_one()
        data = _parse_shadow_skipped_payload(cfg.value)
        data["total"] = int(data["total"]) + int(count)
        by_day: dict[str, int] = {}
        for k, v in data["by_day"].items():
            try:
                if date.fromisoformat(k) >= cutoff_prune:
                    by_day[k] = int(v)
            except ValueError:
                continue
        by_day[day_key] = by_day.get(day_key, 0) + int(count)
        data["by_day"] = by_day
        data["last_skipped_at"] = now_iso
        data["last_endpoint"] = endpoint[:32]
        cfg.value = json.dumps(data, separators=(",", ":"))
        diag_sess.commit()
    except Exception:
        diag_sess.rollback()
    finally:
        diag_sess.close()


def record_diagnostic_event(
    db: Session,
    *,
    rome_day: date,
    user_id: int,
    series_tmdb_id: int,
    endpoint: str,
    sample: dict[str, Any],
    is_fallback_error: bool = False,
) -> None:
    now_ts = datetime.now(timezone.utc)
    diag_sess = Session(bind=db.get_bind())
    try:
        conn = diag_sess.connection()
        ins_fn = pg_insert if conn.dialect.name == "postgresql" else sqlite_insert
        stmt = ins_fn(SeriesProgressMismatchLog).values(
            rome_day=rome_day,
            user_id=user_id,
            series_tmdb_id=series_tmdb_id,
            endpoint=endpoint[:32],
            occurrences=1,
            diff_sample=sample,
            first_seen_at=now_ts,
            last_seen_at=now_ts,
        )
        conn.execute(
            stmt.on_conflict_do_update(
                index_elements=["rome_day", "user_id", "series_tmdb_id"],
                set_={
                    "occurrences": SeriesProgressMismatchLog.occurrences + 1,
                    "endpoint": endpoint[:32],
                    "diff_sample": sample,
                    "last_seen_at": now_ts,
                },
            )
        )
        diag_sess.commit()
    except Exception:
        diag_sess.rollback()
        if is_fallback_error:
            try:
                cfg = diag_sess.get(Config, CONFIG_KEY_FALLBACK_COUNT)
                if cfg is None:
                    diag_sess.add(
                        Config(
                            key=CONFIG_KEY_FALLBACK_COUNT,
                            value="1",
                            descrizione="Contatore fallback errori table->legacy",
                        )
                    )
                else:
                    cfg.value = str(int(cfg.value or "0") + 1)
                diag_sess.commit()
            except Exception:
                diag_sess.rollback()
    finally:
        diag_sess.close()
