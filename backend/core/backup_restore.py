"""
Helper di reflection schema e restore atomico da `.json.gz` per `backup_manager.py` (`INFRA-011`).

Responsabilità:
- Reflection completa di tutte le tabelle e colonne fisiche dello schema corrente (inclusa `alembic_version`);
- Coercizione sicura tipi (date, time, datetime, Decimal, bytea);
- Gestione Foreign Key auto-referenziali in 2 passaggi (`tasks.parent_id`, `users.deleted_by_user_id`);
- Riallineamento completo delle sequenze PostgreSQL dopo il ripristino.
"""
from __future__ import annotations

import gzip
import json
import logging
from datetime import date, datetime, time as dt_time
from decimal import Decimal
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional, Tuple

from sqlalchemy import MetaData, Table, delete, insert, inspect, update
from sqlalchemy.orm import Session

from backend.core.sequence_sync import sync_all_table_sequences

logger = logging.getLogger(__name__)


def reflect_all_tables(bind: Any) -> Tuple[List[Table], List[str]]:
    """Riflette TUTTE le tabelle fisiche dello schema corrente in ordine topologico."""
    inspector = inspect(bind)
    dialect_name = getattr(bind.dialect, "name", "")
    schema = "public" if dialect_name == "postgresql" else None
    table_names = sorted(inspector.get_table_names(schema=schema))

    reflected_meta = MetaData()
    if table_names:
        reflected_meta.reflect(bind=bind, schema=schema, only=table_names)

    sorted_tables = list(reflected_meta.sorted_tables)
    seen = {t.name for t in sorted_tables}
    for name in table_names:
        if name not in seen and name in reflected_meta.tables:
            sorted_tables.append(reflected_meta.tables[name])
    return sorted_tables, table_names


def coerce_column_value(col_type_str: str, value: Any) -> Any:
    if value is None:
        return None
    if "date" in col_type_str or "time" in col_type_str:
        try:
            if "timestamp" in col_type_str or "datetime" in col_type_str:
                return datetime.fromisoformat(value)
            if "time" in col_type_str:
                return dt_time.fromisoformat(value)
            return date.fromisoformat(value)
        except Exception:
            return value
    if "numeric" in col_type_str or "decimal" in col_type_str:
        return Decimal(str(value))
    if "bytea" in col_type_str or "binary" in col_type_str:
        return bytes.fromhex(value) if isinstance(value, str) else value
    return value


def _self_fk_columns(table: Table) -> List[str]:
    """Individua colonne con Foreign Key auto-referenziale sulla stessa tabella (es. tasks.parent_id)."""
    return [fk.parent.name for fk in table.foreign_keys if fk.column.table.name == table.name]


def restore_database_from_json_file(
    db: Session,
    filename: str,
    find_file_fn: Callable[[str], Optional[Path]],
) -> Dict[str, Any]:
    """
    Ripristina i dati del database da un file `.json.gz` in un'unica transazione atomica.
    Gestisce le FK auto-referenziali in 2 passaggi e ripristina lo stato fedele di
    `user_series_progress_dirty` (se marcato dai trigger durante il caricamento massivo).
    """
    target = find_file_fn(filename)
    if not target or not target.is_file():
        raise FileNotFoundError(f"File di backup '{filename}' non trovato nella directory di archiviazione")

    with gzip.open(target, "rt", encoding="utf-8") as gz_f:
        full_payload = json.load(gz_f)

    tables_data: Dict[str, List[Dict[str, Any]]] = full_payload.get("data", {})
    bind = db.get_bind()
    dialect_name = getattr(bind.dialect, "name", "")
    sorted_tables, _ = reflect_all_tables(bind)

    restore_tables = [t for t in sorted_tables if t.name != "alembic_version"]
    reversed_tables = list(reversed(restore_tables))
    restored_counts: Dict[str, int] = {}

    try:
        for table in reversed_tables:
            self_cols = _self_fk_columns(table)
            if self_cols:
                db.execute(update(table).values({c: None for c in self_cols}))
            db.execute(delete(table))
        db.flush()

        for table in restore_tables:
            tname = table.name
            rows = tables_data.get(tname, [])
            if not rows:
                restored_counts[tname] = 0
                continue

            table_cols = {col.name: str(col.type).lower() for col in table.columns}
            self_cols = _self_fk_columns(table)
            pk_cols = [c.name for c in table.primary_key.columns]

            cleaned_rows: List[Dict[str, Any]] = []
            deferred_self_updates: List[Tuple[Dict[str, Any], Dict[str, Any]]] = []

            for raw_row in rows:
                row_dict = {k: coerce_column_value(table_cols[k], v) for k, v in raw_row.items() if k in table_cols}
                if self_cols and pk_cols:
                    deferred_vals: Dict[str, Any] = {}
                    for sc in self_cols:
                        if row_dict.get(sc) is not None:
                            deferred_vals[sc] = row_dict[sc]
                            row_dict[sc] = None
                    if deferred_vals:
                        pk_key = {pk: row_dict[pk] for pk in pk_cols if pk in row_dict}
                        if len(pk_key) == len(pk_cols):
                            deferred_self_updates.append((pk_key, deferred_vals))
                cleaned_rows.append(row_dict)

            batch_size = 500
            for idx in range(0, len(cleaned_rows), batch_size):
                db.execute(insert(table), cleaned_rows[idx : idx + batch_size])
            db.flush()

            for pk_key, vals in deferred_self_updates:
                stmt = update(table).values(**vals)
                for pk_name, pk_val in pk_key.items():
                    stmt = stmt.where(table.c[pk_name] == pk_val)
                db.execute(stmt)
            if deferred_self_updates:
                db.flush()

            restored_counts[tname] = len(cleaned_rows)

        if dialect_name == "postgresql" and "user_series_progress_dirty" in tables_data:
            dirty_tbl = next((t for t in sorted_tables if t.name == "user_series_progress_dirty"), None)
            if dirty_tbl is not None:
                db.execute(delete(dirty_tbl))
                dirty_rows = tables_data.get("user_series_progress_dirty", [])
                if dirty_rows:
                    dcols = {col.name: str(col.type).lower() for col in dirty_tbl.columns}
                    cleaned_dirty = [
                        {k: coerce_column_value(dcols[k], v) for k, v in r.items() if k in dcols}
                        for r in dirty_rows
                    ]
                    db.execute(insert(dirty_tbl), cleaned_dirty)
                db.flush()

        synced_sequences = sync_all_table_sequences(db, table_names=[t.name for t in restore_tables])
        db.commit()

        return {
            "status": "success",
            "message": f"Ripristino completato con successo da {filename}",
            "restored_tables_count": len(restored_counts),
            "total_restored_records": sum(restored_counts.values()),
            "synced_sequences_count": synced_sequences if isinstance(synced_sequences, int) else len(synced_sequences),
            "restored_counts": restored_counts,
        }
    except Exception as exc:
        db.rollback()
        logger.error("Errore critico durante il ripristino del database: %s", exc, exc_info=True)
        raise RuntimeError(f"Ripristino fallito: {exc}")
