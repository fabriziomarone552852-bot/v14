#!/usr/bin/env python3
"""
Helper operativo stdlib-only per `auto_backup.sh` (`INFRA-011`).

Responsabilità (100% testabili in pytest senza toccare la produzione):
1. Lettura sicura chiavi da `/opt/vita/.env` senza shell eval (`read-env`);
2. Guardia anomalia dimensione PRIMA della rotazione (`check-size-anomaly`);
3. Rotazione locale sicura per timestamp (`rotate-local`: 14 daily / 8 weekly / 12 monthly)
   con protezione categorica di `pre_v15_9_*` e `conserva_*`;
4. Delega replica SMB NAS e upload/rotazione Google Drive (Cestino) a `backup_remote_sync.py`;
5. Aggiornamento atomico `chmod 600` di `.backup_status.json` (`update-status`).
"""
from __future__ import annotations

import argparse
import json
import os
import pathlib
import sys
import tempfile
from datetime import datetime, timezone
from typing import Dict, List, Optional, Tuple

_THIS_DIR = str(pathlib.Path(__file__).resolve().parent)
if _THIS_DIR not in sys.path:
    sys.path.insert(0, _THIS_DIR)

try:
    from scripts.backup_remote_sync import (  # type: ignore[import-not-found]
        MANAGED_AGE_RE,
        MANAGED_DB_RE,
        is_managed_backup_filename,
        is_protected_filename,
        rclone_upload_and_rotate,
        sync_dir_to_smb,
    )
except ImportError:
    from backup_remote_sync import (  # type: ignore[no-redef]
        MANAGED_AGE_RE,
        MANAGED_DB_RE,
        is_managed_backup_filename,
        is_protected_filename,
        rclone_upload_and_rotate,
        sync_dir_to_smb,
    )

MIN_SIZE_RATIO = 0.5
MIN_PREV_BYTES_FOR_RATIO = 10 * 1024  # 10 KB


def read_env_key(file_path: pathlib.Path, target_key: str) -> str:
    if not file_path.is_file():
        return ""
    for raw in file_path.read_text(encoding="utf-8").splitlines():
        line = raw.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        k, v = line.split("=", 1)
        if k.strip() != target_key:
            continue
        v = v.strip()
        if len(v) >= 2 and v[0] == "'" and v[-1] == "'":
            v = v[1:-1]
        elif len(v) >= 2 and v[0] == '"' and v[-1] == '"':
            v = v[1:-1].replace("$$", "$").replace('\\"', '"').replace("\\\\", "\\")
        return v
    return ""


def check_size_anomaly(
    target_dir: pathlib.Path,
    new_file: pathlib.Path,
    *,
    min_ratio: float = MIN_SIZE_RATIO,
    min_prev_bytes: int = MIN_PREV_BYTES_FOR_RATIO,
) -> Tuple[bool, str]:
    """
    Verifica che `new_file` non sia vuoto né drasticamente più piccolo del backup buono precedente
    con la stessa estensione nella cartella target.
    """
    if not new_file.is_file():
        return False, f"File non trovato: {new_file.name}"

    new_size = new_file.stat().st_size
    if new_size <= 0:
        return False, f"File vuoto (0 byte): {new_file.name}"

    m_new = MANAGED_DB_RE.match(new_file.name)
    if not m_new:
        return True, f"OK ({new_size} B)"
    ext = m_new.group(2)

    prev_candidates: List[Tuple[str, pathlib.Path, int]] = []
    for entry in target_dir.iterdir():
        if not entry.is_file() or entry.name == new_file.name or is_protected_filename(entry.name):
            continue
        m_prev = MANAGED_DB_RE.match(entry.name)
        if not m_prev or m_prev.group(2) != ext:
            continue
        sz = entry.stat().st_size
        if sz > 0:
            prev_candidates.append((m_prev.group(1), entry, sz))

    if not prev_candidates:
        return True, f"Primo backup .{ext} nella fascia ({new_size} B)"

    prev_candidates.sort(key=lambda item: item[0], reverse=True)
    _, prev_path, prev_size = prev_candidates[0]
    if prev_size >= min_prev_bytes and new_size < int(prev_size * min_ratio):
        pct = round((new_size / prev_size) * 100.0, 1)
        return (
            False,
            f"Anomalia dimensione su {new_file.name}: {new_size} B ({pct}% rispetto al precedente valido "
            f"{prev_path.name} da {prev_size} B; soglia minima {int(min_ratio * 100)}%)",
        )
    return True, f"OK: {new_file.name}={new_size} B (precedente {prev_path.name}={prev_size} B)"


def rotate_local_managed(target_dir: pathlib.Path, keep: int) -> List[str]:
    """
    Ruota i soli file gestiti nella cartella target mantenendo gli ultimi `keep` timestamp
    per ogni famiglia (`backup_vita_*` e `vita_<kind>_<freq>_*`).
    Preserva categoricamente `pre_v15_9_*`, `conserva_*` e qualsiasi file manuale.
    """
    if not target_dir.is_dir():
        return []

    deleted: List[str] = []
    db_groups: Dict[str, List[pathlib.Path]] = {}
    age_groups: Dict[Tuple[str, str], List[Tuple[str, pathlib.Path]]] = {}

    for entry in target_dir.iterdir():
        if not entry.is_file() or is_protected_filename(entry.name):
            continue
        m_db = MANAGED_DB_RE.match(entry.name)
        if m_db:
            db_groups.setdefault(m_db.group(1), []).append(entry)
            continue
        m_age = MANAGED_AGE_RE.match(entry.name)
        if m_age:
            age_groups.setdefault((m_age.group(1), m_age.group(2)), []).append((m_age.group(3), entry))

    for old_ts in sorted(db_groups.keys(), reverse=True)[keep:]:
        for fpath in sorted(db_groups[old_ts]):
            fpath.unlink()
            deleted.append(fpath.name)

    for _, items in sorted(age_groups.items()):
        items.sort(key=lambda x: x[0], reverse=True)
        for _, fpath in items[keep:]:
            fpath.unlink()
            deleted.append(fpath.name)

    return deleted


def update_backup_status(
    status_path: pathlib.Path,
    *,
    freq: str,
    local_ok: bool,
    nas_status: str,
    offsite_enabled: bool,
    offsite_status: str,
    dump_size_bytes: int,
    json_size_bytes: int,
    last_error: str,
) -> Dict[str, object]:
    now_iso = datetime.now(timezone.utc).isoformat()
    data: Dict[str, object] = {}
    if status_path.is_file():
        try:
            loaded = json.loads(status_path.read_text(encoding="utf-8"))
            if isinstance(loaded, dict):
                data = loaded
        except Exception:
            data = {}

    data["last_run_at"] = now_iso
    data["last_freq"] = freq
    data["offsite_enabled"] = offsite_enabled
    data["last_local_status"] = "ok" if local_ok else "failed"
    data["last_nas_status"] = nas_status
    data["last_offsite_status"] = offsite_status
    if local_ok:
        data["last_local_success_at"] = now_iso
        data["last_dump_size_bytes"] = dump_size_bytes
        data["last_json_size_bytes"] = json_size_bytes
    if nas_status == "ok":
        data["last_nas_success_at"] = now_iso
    if offsite_status == "ok":
        data["last_offsite_success_at"] = now_iso
    data["last_error"] = last_error

    status_path.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp_name = tempfile.mkstemp(prefix=".tmp_status_", suffix=".json", dir=str(status_path.parent))
    tmp_path = pathlib.Path(tmp_name)
    try:
        os.close(fd)
        try:
            os.chmod(tmp_path, 0o600)
        except OSError:
            pass
        tmp_path.write_text(json.dumps(data, indent=2, ensure_ascii=False), encoding="utf-8")
        os.replace(tmp_path, status_path)
        try:
            os.chmod(status_path, 0o600)
        except OSError:
            pass
    except Exception:
        tmp_path.unlink(missing_ok=True)
        raise
    return data


def _build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="Helper operativo backup Vita (INFRA-011).")
    sub = parser.add_subparsers(dest="cmd", required=True)

    p_env = sub.add_parser("read-env")
    p_env.add_argument("--file", required=True)
    p_env.add_argument("--key", required=True)

    p_sz = sub.add_parser("check-size-anomaly")
    p_sz.add_argument("--dir", required=True)
    p_sz.add_argument("--file", required=True)

    p_rot = sub.add_parser("rotate-local")
    p_rot.add_argument("--dir", required=True)
    p_rot.add_argument("--keep", type=int, required=True)

    p_smb = sub.add_parser("sync-smb")
    p_smb.add_argument("--auth-file", required=True)
    p_smb.add_argument("--host", required=True)
    p_smb.add_argument("--port", default="445")
    p_smb.add_argument("--share", required=True)
    p_smb.add_argument("--local-dir", required=True)
    p_smb.add_argument("--remote-subdir", required=True)
    p_smb.add_argument("--mirror-delete", action="store_true")

    p_rc = sub.add_parser("rclone-upload-rotate")
    p_rc.add_argument("--rclone-bin", default="rclone")
    p_rc.add_argument("--config", required=True)
    p_rc.add_argument("--remote-dir", required=True)
    p_rc.add_argument("--file", required=True)
    p_rc.add_argument("--kind", required=True, choices=("db", "uploads", "config"))
    p_rc.add_argument("--freq", required=True, choices=("daily", "weekly", "monthly"))
    p_rc.add_argument("--keep", type=int, required=True)

    p_st = sub.add_parser("update-status")
    p_st.add_argument("--file", required=True)
    p_st.add_argument("--freq", required=True)
    p_st.add_argument("--local-ok", choices=("0", "1"), required=True)
    p_st.add_argument("--nas-status", required=True)
    p_st.add_argument("--offsite-enabled", choices=("0", "1"), required=True)
    p_st.add_argument("--offsite-status", required=True)
    p_st.add_argument("--dump-size", type=int, default=0)
    p_st.add_argument("--json-size", type=int, default=0)
    p_st.add_argument("--last-error", default="")
    return parser


def main(argv: Optional[List[str]] = None) -> int:
    args = _build_parser().parse_args(argv)

    if args.cmd == "read-env":
        sys.stdout.write(read_env_key(pathlib.Path(args.file), args.key))
        return 0
    if args.cmd == "check-size-anomaly":
        ok, msg = check_size_anomaly(pathlib.Path(args.dir), pathlib.Path(args.file))
        print(msg)
        return 0 if ok else 3
    if args.cmd == "rotate-local":
        removed = rotate_local_managed(pathlib.Path(args.dir), args.keep)
        if removed:
            print(f"  🧹 Rotazione locale (keep={args.keep}): rimossi {len(removed)} file gestiti: {removed}")
        else:
            print(f"  📌 Rotazione locale (keep={args.keep}): nessun file gestito obsoleto da rimuovere.")
        return 0
    if args.cmd == "sync-smb":
        res = sync_dir_to_smb(
            args.auth_file, args.host, args.port, args.share,
            pathlib.Path(args.local_dir), args.remote_subdir, args.mirror_delete,
        )
        print(
            f"  → SMB //{args.host}/{args.share}/{args.remote_subdir}: "
            f"caricati={res['uploaded']}, rimossi_obsoleti={res['deleted']}, totale_locale={res['local']}"
        )
        return 0
    if args.cmd == "rclone-upload-rotate":
        res = rclone_upload_and_rotate(
            args.rclone_bin, args.config, args.remote_dir,
            pathlib.Path(args.file), args.kind, args.freq, args.keep,
        )
        print(
            f"  → Drive {args.remote_dir}: caricato={res['uploaded']} ({res['size_bytes']} B), "
            f"spostati_nel_cestino={res['trashed']}"
        )
        return 0
    if args.cmd == "update-status":
        update_backup_status(
            pathlib.Path(args.file),
            freq=args.freq,
            local_ok=(args.local_ok == "1"),
            nas_status=args.nas_status,
            offsite_enabled=(args.offsite_enabled == "1"),
            offsite_status=args.offsite_status,
            dump_size_bytes=args.dump_size,
            json_size_bytes=args.json_size,
            last_error=args.last_error,
        )
        return 0
    return 1


__all__ = [
    "is_protected_filename",
    "is_managed_backup_filename",
    "read_env_key",
    "check_size_anomaly",
    "rotate_local_managed",
    "sync_dir_to_smb",
    "rclone_upload_and_rotate",
    "update_backup_status",
]


if __name__ == "__main__":
    raise SystemExit(main())
