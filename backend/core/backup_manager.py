"""
Modulo per il Backup e Restore Generale del Database (Proxmox + NAS + archivio JSON portabile).

Caratteristiche (aggiornato INFRA-011 / v15.9.17.1):
- Dump completo in JSON compresso (.json.gz) di TUTTE le tabelle fisiche dello schema `public`
  (tramite reflection SQLAlchemy: inclusa `alembic_version` e tutte le colonne fisiche reali)
  in un'unica transazione coerente `REPEATABLE READ` su PostgreSQL.
- Nessun salto silenzioso su errore: un errore di lettura su qualsiasi tabella fallisce il backup.
- Scrittura atomica con permessi restrittivi (`0600` file, `0700` cartelle).
- Supporto completo alle fasce `database`, `daily`, `weekly`, `monthly`.
- Rotazione sicura confinata ai soli file gestiti `backup_vita_YYYYMMDD_HHMMSS.json.gz`
  (non tocca mai `pre_v15_9_*.dump`, `conserva_*` o altri file manuali) con guardia anti-svuotamento.
- Restore transazionale atomico delegato a `backend/core/backup_restore.py`.
"""
from __future__ import annotations

import gzip
import json
import logging
import os
import re
import tempfile
from datetime import date, datetime, time as dt_time, timezone
from decimal import Decimal
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

from sqlalchemy import select
from sqlalchemy.orm import Session

from backend.core.backup_restore import reflect_all_tables, restore_database_from_json_file
from backend.core.env import BACKEND_DIR
from backend.core.models import import_all_models

logger = logging.getLogger(__name__)

import_all_models()

BACKUPS_BASE_DIR = Path(os.environ.get("BACKUP_STORAGE_DIR", str(BACKEND_DIR.parent / "backups")))
BACKUPS_SYSTEM_DIR = BACKUPS_BASE_DIR / "database"
BACKUP_SUBDIRS: Tuple[str, ...] = ("database", "daily", "weekly", "monthly")
MANAGED_JSON_RE = re.compile(r"^backup_vita_\d{8}_\d{6}\.json\.gz$")
MIN_SIZE_RATIO_GUARD = 0.5
MIN_PREV_BYTES_FOR_RATIO = 10 * 1024  # 10 KB


def _chmod_safe(path: Path, mode: int) -> None:
    try:
        os.chmod(path, mode)
    except OSError:
        pass


def _ensure_private_dir(path: Path) -> None:
    path.mkdir(parents=True, exist_ok=True)
    _chmod_safe(path, 0o700)


def _read_app_version() -> str:
    pkg_json = BACKEND_DIR.parent / "frontend" / "package.json"
    if pkg_json.is_file():
        try:
            ver = str(json.loads(pkg_json.read_text(encoding="utf-8")).get("version") or "").strip()
            if ver:
                return ver
        except Exception:
            pass
    return "15.9.17.1"


def _json_serial(obj: Any) -> Any:
    """Serializzatore custom per tipi non JSON-nativi."""
    if isinstance(obj, (datetime, date, dt_time)):
        return obj.isoformat()
    if isinstance(obj, Decimal):
        return str(obj)
    if isinstance(obj, bytes):
        return obj.hex()
    raise TypeError(f"Type {type(obj)} not serializable")


def find_backup_file(filename: str) -> Optional[Path]:
    """Cerca in modo sicuro un file .json.gz in BACKUPS_BASE_DIR prevenendo directory traversal."""
    clean_name = Path(filename).name
    if not clean_name or clean_name != filename or not clean_name.endswith(".json.gz"):
        return None

    for candidate_dir in [BACKUPS_BASE_DIR / sub for sub in BACKUP_SUBDIRS] + [BACKUPS_BASE_DIR]:
        target = candidate_dir / clean_name
        if target.is_file():
            return target

    base_resolved = BACKUPS_BASE_DIR.resolve()
    for p in BACKUPS_BASE_DIR.glob(f"**/{clean_name}"):
        if p.is_file():
            try:
                if p.resolve().is_relative_to(base_resolved):
                    return p
            except Exception:
                pass
    return None


def _is_protected_filename(name: str) -> bool:
    low = name.lower()
    return low.startswith("pre_v15_9_") or low.startswith("conserva_")


def rotate_backups(
    subdir: str = "daily",
    keep: int = 14,
    *,
    enforce_size_guard: bool = True,
) -> List[str]:
    """
    Rotazione sicura FIFO dei soli file gestiti `backup_vita_YYYYMMDD_HHMMSS.json.gz`.
    Non elimina MAI `pre_v15_9_*`, `conserva_*` o file manuali; blocca su anomalia dimensione.
    """
    target_dir = BACKUPS_BASE_DIR / subdir
    if not target_dir.is_dir():
        return []

    managed_files = sorted(
        [
            f for f in target_dir.iterdir()
            if f.is_file() and MANAGED_JSON_RE.match(f.name) and not _is_protected_filename(f.name)
        ],
        key=lambda f: f.stat().st_mtime,
        reverse=True,
    )
    if not managed_files:
        return []

    if enforce_size_guard:
        newest_size = managed_files[0].stat().st_size
        if newest_size <= 0:
            raise RuntimeError(f"Backup più recente vuoto ({managed_files[0].name}): rotazione bloccata.")
        if len(managed_files) >= 2:
            prev_size = managed_files[1].stat().st_size
            if prev_size >= MIN_PREV_BYTES_FOR_RATIO and newest_size < int(prev_size * MIN_SIZE_RATIO_GUARD):
                raise RuntimeError(
                    f"Anomalia dimensione su {managed_files[0].name} ({newest_size} B vs precedente {prev_size} B): "
                    "rotazione bloccata per preservare i backup validi."
                )

    deleted: List[str] = []
    for old_file in managed_files[keep:]:
        try:
            old_file.unlink()
            deleted.append(old_file.name)
            logger.info("Rotazione backup %s: rimosso file eccedente %s", subdir, old_file.name)
        except Exception as exc:
            logger.warning("Impossibile eliminare backup eccedente %s: %s", old_file, exc)
    return deleted


def create_full_database_backup(
    db: Session,
    note: Optional[str] = None,
    subdir: Optional[str] = None,
    timestamp_override: Optional[str] = None,
) -> Dict[str, Any]:
    """
    Estrae TUTTE le tabelle e colonne fisiche dello schema `public` in transazione coerente
    `REPEATABLE READ` (su PostgreSQL) e scrive un file `.json.gz` atomico (`chmod 600`).
    """
    target_category = (subdir or "database").strip().lower()
    if target_category not in BACKUP_SUBDIRS:
        raise ValueError(f"Categoria backup non valida: {target_category}")

    _ensure_private_dir(BACKUPS_BASE_DIR)
    target_dir = BACKUPS_BASE_DIR / target_category
    _ensure_private_dir(target_dir)

    timestamp_str = timestamp_override or datetime.now(timezone.utc).strftime("%Y%m%d_%H%M%S")
    filename = f"backup_vita_{timestamp_str}.json.gz"
    filepath = target_dir / filename

    bind = db.get_bind()
    dialect_name = getattr(bind.dialect, "name", "")
    sorted_tables, all_table_names = reflect_all_tables(bind)

    tables_data: Dict[str, List[Dict[str, Any]]] = {}
    table_counts: Dict[str, int] = {}
    total_records = 0

    conn_ctx = (
        bind.connect().execution_options(isolation_level="REPEATABLE READ", postgresql_readonly=True)
        if dialect_name == "postgresql"
        else bind.connect()
    )
    with conn_ctx as snap_conn:
        for table in sorted_tables:
            tname = table.name
            rows = snap_conn.execute(select(table)).mappings().all()
            serialized_rows: List[Dict[str, Any]] = []
            for row in rows:
                row_dict: Dict[str, Any] = {}
                for col_name, val in row.items():
                    if isinstance(val, (datetime, date, dt_time)):
                        row_dict[col_name] = val.isoformat()
                    elif isinstance(val, Decimal):
                        row_dict[col_name] = str(val)
                    elif isinstance(val, bytes):
                        row_dict[col_name] = val.hex()
                    else:
                        row_dict[col_name] = val
                serialized_rows.append(row_dict)

            tables_data[tname] = serialized_rows
            table_counts[tname] = len(serialized_rows)
            total_records += len(serialized_rows)

    metadata = {
        "app": "Vita (Smart Agenda)",
        "version": _read_app_version(),
        "format_version": 2,
        "created_at": datetime.now(timezone.utc).isoformat(),
        "total_records": total_records,
        "tables_count": len(all_table_names),
        "note": note or "",
        "category": target_category,
        "table_counts": table_counts,
    }

    json_bytes = json.dumps({"metadata": metadata, "data": tables_data}, default=_json_serial, indent=None).encode("utf-8")

    fd, tmp_name = tempfile.mkstemp(prefix=".tmp_vita_backup_", suffix=".json.gz", dir=str(target_dir))
    tmp_path = Path(tmp_name)
    try:
        os.close(fd)
        _chmod_safe(tmp_path, 0o600)
        with gzip.open(tmp_path, "wb") as gz_f:
            gz_f.write(json_bytes)
        _chmod_safe(tmp_path, 0o600)
        os.replace(tmp_path, filepath)
        _chmod_safe(filepath, 0o600)
    except Exception:
        if tmp_path.exists():
            tmp_path.unlink(missing_ok=True)
        raise

    file_size_bytes = filepath.stat().st_size
    return {
        "filename": filename,
        "path": str(filepath),
        "category": target_category,
        "created_at": metadata["created_at"],
        "size_bytes": file_size_bytes,
        "size_kb": round(file_size_bytes / 1024, 2),
        "tables_count": len(all_table_names),
        "total_records": total_records,
        "table_counts": table_counts,
    }


def list_database_backups() -> List[Dict[str, Any]]:
    """Restituisce l'elenco cronologico di tutti i file `.json.gz` (database, daily, weekly, monthly)."""
    _ensure_private_dir(BACKUPS_BASE_DIR)
    for sub in BACKUP_SUBDIRS:
        _ensure_private_dir(BACKUPS_BASE_DIR / sub)

    results: List[Dict[str, Any]] = []
    seen_filenames: set[str] = set()

    for file_p in BACKUPS_BASE_DIR.glob("**/*.json.gz"):
        if not file_p.is_file() or file_p.name in seen_filenames:
            continue
        seen_filenames.add(file_p.name)

        try:
            stat = file_p.stat()
            mod_time = datetime.fromtimestamp(stat.st_mtime, tz=timezone.utc).isoformat()
            category = file_p.parent.name if file_p.parent != BACKUPS_BASE_DIR else "database"
            records_count: Optional[int] = None
            note: Optional[str] = None
            try:
                with gzip.open(file_p, "rt", encoding="utf-8") as gz_f:
                    chunk = gz_f.read(8192)
                    meta_start = chunk.find('"metadata":')
                    data_start = chunk.find('"data":')
                    if meta_start != -1 and data_start != -1 and data_start > meta_start:
                        meta_parsed = json.loads(chunk[meta_start + len('"metadata":') : data_start].strip().rstrip(","))
                        records_count = meta_parsed.get("total_records")
                        note = meta_parsed.get("note")
                        if "category" in meta_parsed:
                            category = meta_parsed["category"]
            except Exception:
                pass

            results.append({
                "filename": file_p.name,
                "category": category,
                "created_at": mod_time,
                "size_kb": round(stat.st_size / 1024, 2),
                "total_records": records_count,
                "note": note,
            })
        except Exception as exc:
            logger.warning("Errore lettura info backup %s: %s", file_p.name, exc)

    results.sort(key=lambda x: x["created_at"], reverse=True)
    return results


def delete_database_backup(filename: str) -> bool:
    """Elimina in modo sicuro un file di backup `.json.gz`."""
    target = find_backup_file(filename)
    if target and target.is_file():
        target.unlink()
        return True
    return False


def restore_full_database_backup(db: Session, filename: str) -> Dict[str, Any]:
    """Ripristina i dati del database da `.json.gz` in un'unica transazione atomica."""
    return restore_database_from_json_file(db, filename, find_backup_file)
