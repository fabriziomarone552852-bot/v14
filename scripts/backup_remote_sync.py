#!/usr/bin/env python3
"""
Modulo di replica remota per `auto_backup.sh` (`INFRA-011`):
- Replica SMB verso NAS QNAP (`sync_dir_to_smb`) con protezione di `pre_v15_9_*` e `conserva_*`;
- Upload e rotazione su Google Drive via `rclone` (`rclone_upload_and_rotate`) con scope
  `drive.file`, verifica post-upload prima della rotazione ed eliminazioni ESCLUSIVAMENTE
  verso il Cestino (`--drive-use-trash=true`, mai eliminazione definitiva).
"""
from __future__ import annotations

import json
import pathlib
import re
import subprocess
from typing import Dict, List, Tuple

MANAGED_DB_RE = re.compile(r"^backup_vita_(\d{8}_\d{6})\.(dump|json\.gz|sha256)$")
MANAGED_AGE_RE = re.compile(
    r"^vita_(db|uploads|config)_(daily|weekly|monthly)_(\d{8}_\d{6})\.(dump|tar\.gz)\.age$"
)
SMB_LS_LINE_RE = re.compile(
    r"^\s{2}(.+?)\s+(?:([A-Za-z]+)\s+)?(\d+)\s+[A-Z][a-z]{2}\s+[A-Z][a-z]{2}\s+[\d\s]\d\s+\d{2}:\d{2}:\d{2}\s+\d{4}\s*$"
)


def is_protected_filename(name: str) -> bool:
    """File manuali/storici che NON devono mai essere toccati o inclusi nella rotazione."""
    low = name.lower()
    return low.startswith("pre_v15_9_") or low.startswith("conserva_")


def is_managed_backup_filename(name: str) -> bool:
    if is_protected_filename(name):
        return False
    return bool(MANAGED_DB_RE.match(name) or MANAGED_AGE_RE.match(name))


def sync_dir_to_smb(
    auth_file: str,
    host: str,
    port: str,
    share: str,
    local_root: pathlib.Path,
    remote_base_raw: str,
    mirror_managed_delete: bool,
) -> Dict[str, int]:
    """
    Sincronizza `local_root` verso `//host/share/remote_base` via `smbclient`.
    - Ignora file nascosti (`.*`) e file in quarantena (`*.suspect`).
    - Se `mirror_managed_delete=True`, rimuove dal NAS SOLO file gestiti obsoleti
      (non tocca mai `pre_v15_9_*`, `conserva_*` o file manuali già sul NAS).
    """
    remote_base = remote_base_raw.strip("/").replace("\\", "/")
    service = f"//{host}/{share}"

    def run_smb(cmds: List[str], check: bool = True) -> subprocess.CompletedProcess[str]:
        joined = "; ".join(cmds)
        res = subprocess.run(
            ["smbclient", service, "-p", str(port), "-A", auth_file, "-c", joined],
            capture_output=True,
            text=True,
            check=False,
        )
        if check and res.returncode != 0:
            err = (res.stdout + "\n" + res.stderr).strip()
            raise RuntimeError(f"smbclient errore: {err}")
        return res

    def ensure_remote_dir(rdir: str) -> None:
        parts = [p for p in rdir.split("/") if p]
        cur = ""
        mk_cmds = []
        for p in parts:
            cur = f"{cur}/{p}" if cur else p
            mk_cmds.append(f'mkdir "{cur}"')
        if mk_cmds:
            run_smb(mk_cmds, check=False)

    def list_remote_files(rdir: str) -> Dict[str, int]:
        ls_res = run_smb([f'cd "{rdir}"', "ls"], check=True)
        files: Dict[str, int] = {}
        for line in ls_res.stdout.splitlines():
            m = SMB_LS_LINE_RE.match(line)
            if not m:
                continue
            fname = m.group(1).strip()
            attrs = m.group(2) or ""
            fsize = int(m.group(3))
            if fname in (".", "..") or "D" in attrs.upper():
                continue
            files[fname] = fsize
        return files

    subdirs: List[pathlib.Path] = [pathlib.Path(".")]
    for p in sorted(local_root.rglob("*")):
        if p.is_dir():
            subdirs.append(p.relative_to(local_root))

    total_uploaded = 0
    total_deleted = 0
    total_local = 0

    for rel_sub in subdirs:
        local_dir_cur = local_root if rel_sub == pathlib.Path(".") else (local_root / rel_sub)
        rel_posix = "" if rel_sub == pathlib.Path(".") else rel_sub.as_posix()
        remote_dir_cur = f"{remote_base}/{rel_posix}".strip("/")

        local_files = {
            p.name: p
            for p in sorted(local_dir_cur.iterdir())
            if p.is_file() and not p.name.startswith(".") and not p.name.endswith(".suspect")
        }
        if not local_files and not (mirror_managed_delete and rel_posix == ""):
            continue

        ensure_remote_dir(remote_dir_cur)
        remote_files = list_remote_files(remote_dir_cur)
        total_local += len(local_files)

        ops: List[str] = []
        for fname, fpath in local_files.items():
            if remote_files.get(fname) == fpath.stat().st_size:
                continue
            ops.append(f'put "{fpath}" "{fname}"')
            total_uploaded += 1

        if mirror_managed_delete:
            for rname in sorted(remote_files.keys()):
                if rname not in local_files and is_managed_backup_filename(rname):
                    ops.append(f'del "{rname}"')
                    total_deleted += 1

        header = f'cd "{remote_dir_cur}"'
        for idx in range(0, len(ops), 50):
            run_smb([header] + ops[idx : idx + 50], check=True)

    return {"uploaded": total_uploaded, "deleted": total_deleted, "local": total_local}


def _select_remote_age_deletions(
    remote_entries: List[Dict[str, object]],
    kind: str,
    freq: str,
    keep: int,
) -> List[str]:
    """Seleziona i soli file gestiti `.age` della stessa famiglia (kind, freq) eccedenti `keep`."""
    matched: List[Tuple[str, str]] = []
    for item in remote_entries:
        if item.get("IsDir"):
            continue
        name = str(item.get("Name") or "")
        if is_protected_filename(name):
            continue
        m = MANAGED_AGE_RE.match(name)
        if m and m.group(1) == kind and m.group(2) == freq:
            matched.append((m.group(3), name))
    matched.sort(key=lambda x: x[0], reverse=True)
    return [name for _, name in matched[keep:]]


def rclone_upload_and_rotate(
    rclone_bin: str,
    rclone_config: str,
    remote_dir: str,
    local_file: pathlib.Path,
    kind: str,
    freq: str,
    keep: int,
) -> Dict[str, object]:
    """
    Carica un archivio cifrato `.age` su Google Drive tramite `rclone` (con scope `drive.file`),
    verifica esistenza e dimensione sul remoto, e SOLO DOPO sposta nel Cestino di Drive
    (`--drive-use-trash=true`) le copie gestite eccedenti `keep`.
    """
    if not local_file.is_file() or local_file.stat().st_size <= 0:
        raise RuntimeError(f"File locale mancante o vuoto per upload Drive: {local_file}")

    local_size = local_file.stat().st_size
    remote_clean = remote_dir.rstrip("/")
    remote_target = f"{remote_clean}/{local_file.name}"
    base_flags = [
        rclone_bin,
        "--config",
        rclone_config,
        "--drive-use-trash=true",
        "--retries",
        "3",
        "--low-level-retries",
        "5",
        "--contimeout",
        "30s",
        "--timeout",
        "300s",
    ]

    subprocess.run(base_flags + ["mkdir", remote_clean], capture_output=True, text=True, check=False)
    up = subprocess.run(
        base_flags + ["copyto", str(local_file), remote_target],
        capture_output=True,
        text=True,
        check=False,
    )
    if up.returncode != 0:
        raise RuntimeError(f"rclone copyto fallito: {(up.stderr or up.stdout).strip()[:240]}")

    ls = subprocess.run(
        base_flags + ["lsjson", "--files-only", remote_clean],
        capture_output=True,
        text=True,
        check=False,
    )
    if ls.returncode != 0:
        raise RuntimeError(f"rclone lsjson fallito dopo upload: {(ls.stderr or ls.stdout).strip()[:240]}")

    entries = json.loads(ls.stdout or "[]")
    uploaded_entry = next((e for e in entries if e.get("Name") == local_file.name), None)
    if uploaded_entry is None or int(uploaded_entry.get("Size", -1)) != local_size:
        raise RuntimeError(
            f"Verifica post-upload Drive fallita per {local_file.name}: "
            f"attesi {local_size} B, trovati {uploaded_entry.get('Size') if uploaded_entry else 'assente'}"
        )

    to_trash = _select_remote_age_deletions(entries, kind=kind, freq=freq, keep=keep)
    trashed: List[str] = []
    for old_name in to_trash:
        rm = subprocess.run(
            base_flags + ["deletefile", f"{remote_clean}/{old_name}"],
            capture_output=True,
            text=True,
            check=False,
        )
        if rm.returncode != 0:
            raise RuntimeError(
                f"rclone deletefile (Cestino) fallito per {old_name}: {(rm.stderr or rm.stdout).strip()[:200]}"
            )
        trashed.append(old_name)

    return {"uploaded": local_file.name, "size_bytes": local_size, "trashed": trashed}
