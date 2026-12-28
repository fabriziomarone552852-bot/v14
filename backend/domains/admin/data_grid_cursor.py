"""Opaque keyset cursor helpers and Europe/Rome date bounds for Admin Data Grids."""
from __future__ import annotations

import base64
import json
from datetime import date, datetime, timedelta, timezone
from typing import Any, Literal, Optional, Tuple
from zoneinfo import ZoneInfo

from sqlalchemy import and_, or_
from sqlalchemy.orm import Session

ROME_TZ = ZoneInfo("Europe/Rome")
SortDir = Literal["asc", "desc"]


def is_sqlite_session(db: Session) -> bool:
    bind = db.get_bind()
    return bool(bind is not None and bind.dialect.name == "sqlite")


def normalize_db_datetime(dt: datetime, *, sqlite_mode: bool) -> datetime:
    """Allinea un datetime UTC al dialetto attivo (aware su PG17, naive UTC su SQLite)."""
    aware = dt.replace(tzinfo=timezone.utc) if dt.tzinfo is None else dt.astimezone(timezone.utc)
    if sqlite_mode:
        return aware.replace(tzinfo=None)
    return aware


def encode_grid_cursor(
    *,
    sort_by: str,
    sort_dir: SortDir,
    row_id: int,
    sort_value: Any,
    is_null: Optional[int] = None,
) -> str:
    payload: dict[str, Any] = {
        "sb": sort_by,
        "sd": sort_dir,
        "id": int(row_id),
        "v": sort_value.isoformat() if isinstance(sort_value, datetime) else sort_value,
    }
    if is_null is not None:
        payload["n"] = int(is_null)
    raw = json.dumps(payload, separators=(",", ":"), ensure_ascii=True).encode("utf-8")
    return base64.urlsafe_b64encode(raw).decode("ascii")


def decode_grid_cursor(
    cursor: Optional[str],
    *,
    expected_sort_by: str,
    expected_sort_dir: SortDir,
    value_type: Literal["datetime", "str", "int"],
    nullable: bool = False,
    sqlite_mode: bool = False,
) -> Tuple[Optional[dict[str, Any]], bool]:
    """Decodifica il cursore opaco; se invalido o obsoleto segnala cursor_reset=True."""
    if not cursor:
        return None, False
    try:
        padded = cursor + "=" * (-len(cursor) % 4)
        data = json.loads(base64.urlsafe_b64decode(padded.encode("ascii")).decode("utf-8"))
        if not isinstance(data, dict):
            return None, True
        if data.get("sb") != expected_sort_by or data.get("sd") != expected_sort_dir:
            return None, True
        row_id = int(data["id"])
        is_null = int(data["n"]) if nullable else 0
        if nullable and is_null not in (0, 1):
            return None, True

        raw_val = data.get("v")
        if nullable and is_null == 1:
            parsed_val: Any = None
        elif value_type == "datetime":
            if not isinstance(raw_val, str):
                return None, True
            parsed_val = normalize_db_datetime(
                datetime.fromisoformat(raw_val),
                sqlite_mode=sqlite_mode,
            )
        elif value_type == "int":
            if isinstance(raw_val, bool) or raw_val is None:
                return None, True
            parsed_val = int(raw_val)
        else:
            if not isinstance(raw_val, str):
                return None, True
            parsed_val = raw_val

        return {"id": row_id, "v": parsed_val, "n": is_null}, False
    except Exception:
        return None, True


def resolve_rome_date_bounds(
    *,
    date_preset: Optional[str],
    start_date: Optional[date],
    end_date: Optional[date],
    sqlite_mode: bool,
    now_utc: Optional[datetime] = None,
) -> Tuple[Optional[datetime], Optional[datetime]]:
    """Converte preset o date calendario (Europe/Rome) in intervallo [start, end_excl) UTC."""
    ref_utc = now_utc if now_utc is not None else datetime.now(timezone.utc)
    today_rome = ref_utc.astimezone(ROME_TZ).date()

    eff_start: Optional[date] = start_date
    eff_end: Optional[date] = end_date

    if date_preset == "today":
        eff_start = today_rome
        eff_end = today_rome
    elif date_preset == "7days":
        eff_start = today_rome - timedelta(days=7)
        eff_end = today_rome
    elif date_preset == "month":
        eff_start = today_rome.replace(day=1)
        eff_end = today_rome
    elif date_preset == "year":
        eff_start = today_rome.replace(month=1, day=1)
        eff_end = today_rome

    start_bound: Optional[datetime] = None
    end_excl_bound: Optional[datetime] = None
    if eff_start is not None:
        start_rome = datetime(eff_start.year, eff_start.month, eff_start.day, 0, 0, 0, tzinfo=ROME_TZ)
        start_bound = normalize_db_datetime(start_rome.astimezone(timezone.utc), sqlite_mode=sqlite_mode)
    if eff_end is not None:
        next_day = eff_end + timedelta(days=1)
        end_rome = datetime(next_day.year, next_day.month, next_day.day, 0, 0, 0, tzinfo=ROME_TZ)
        end_excl_bound = normalize_db_datetime(end_rome.astimezone(timezone.utc), sqlite_mode=sqlite_mode)
    return start_bound, end_excl_bound


def build_keyset_pair_predicate(
    sort_expr: Any,
    id_col: Any,
    *,
    sort_dir: SortDir,
    cursor_val: Any,
    cursor_id: int,
):
    """Predicato keyset deterministico (sort_expr, id) per valori non nulli."""
    if sort_dir == "desc":
        return or_(
            sort_expr < cursor_val,
            and_(sort_expr == cursor_val, id_col < cursor_id),
        )
    return or_(
        sort_expr > cursor_val,
        and_(sort_expr == cursor_val, id_col > cursor_id),
    )


def build_nullable_keyset_predicate(
    is_null_expr: Any,
    sort_expr: Any,
    id_col: Any,
    *,
    sort_dir: SortDir,
    cursor_is_null: int,
    cursor_val: Any,
    cursor_id: int,
):
    """Predicato keyset (is_null ASC, sort_expr <dir>, id <dir>) con NULL sempre in fondo."""
    if cursor_is_null == 1:
        id_cmp = id_col < cursor_id if sort_dir == "desc" else id_col > cursor_id
        return and_(is_null_expr == 1, id_cmp)

    non_null_next = build_keyset_pair_predicate(
        sort_expr,
        id_col,
        sort_dir=sort_dir,
        cursor_val=cursor_val,
        cursor_id=cursor_id,
    )
    return or_(
        and_(is_null_expr == 0, non_null_next),
        is_null_expr == 1,
    )
