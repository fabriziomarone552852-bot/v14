#!/bin/bash
# ==========================================================================
#  Vita (VxAme14) - Script di Backup Automatico (Proxmox + NAS QNAP)
#  Posizione: /opt/docker-apps/vita/auto_backup.sh
#
#  Frequenze ammesse:
#    bash auto_backup.sh daily   (eseguito ogni notte via cron)
#    bash auto_backup.sh weekly  (eseguito ogni domenica via cron)
#
#  Sicurezza & Affidabilita' (INFRA-003, v15.9.14+):
#  - Nessuna password hardcoded nello script: configurazione letta da /opt/vita/.env (chmod 600).
#  - Modalita' predefinita NAS_PROTOCOL='smb' tramite smbclient user-space (nessun mount kernel
#    richiesto nell'LXC e zero password in ps aux grazie a file auth volatile in /dev/shm),
#    usando l'utente QNAP NON-admin 'vita_backup' confinato alla sola share 'VitaBackups'.
#  - Se la replica sul NAS fallisce: la copia locale su Proxmox resta INTATTA, viene registrato
#    l'errore nel log, viene inviata una notifica permanente SYSTEM_ALERT sulla campanella
#    agli amministratori e lo script termina con exit code 2.
# ==========================================================================

FREQ="${1:-daily}"
if [ "$FREQ" != "daily" ] && [ "$FREQ" != "weekly" ]; then
    echo "⚠️ Frequenza '$FREQ' non valida. Usa 'daily' o 'weekly'."
    exit 1
fi

DEPLOY_DIR="$(cd "$(dirname "$0")" && pwd)"
BACKUP_DIR="${VITA_BACKUP_DIR:-$DEPLOY_DIR/backups}"
TARGET_LOCAL_DIR="$BACKUP_DIR/$FREQ"
UPLOADS_DIR="${VITA_UPLOADS_DIR:-$DEPLOY_DIR/uploads}"
ENV_SECRET_FILE="${VITA_ENV_FILE:-/opt/vita/.env}"
CONTAINER_NAME="${CONTAINER_NAME:-vita_backend}"

read_env_key_safe() {
    local key="$1"
    local file_path="$2"
    if [ ! -f "$file_path" ]; then
        return 0
    fi
    python3 - "$file_path" "$key" <<'PY' 2>/dev/null || true
import sys
path, target = sys.argv[1], sys.argv[2]
with open(path, "r", encoding="utf-8") as fh:
    for raw in fh:
        line = raw.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        k, v = line.split("=", 1)
        if k.strip() != target:
            continue
        v = v.strip()
        if len(v) >= 2 and v[0] == "'" and v[-1] == "'":
            v = v[1:-1]
        elif len(v) >= 2 and v[0] == '"' and v[-1] == '"':
            v = v[1:-1].replace("$$", "$").replace('\\"', '"').replace("\\\\", "\\")
        sys.stdout.write(v)
        break
PY
}

if [ -f "$ENV_SECRET_FILE" ]; then
    ENV_PERMS="$(stat -c '%a' "$ENV_SECRET_FILE" 2>/dev/null || true)"
    if [ "$ENV_PERMS" != "600" ]; then
        echo "⚠️ [AVVISO SICUREZZA] $ENV_SECRET_FILE ha permessi '$ENV_PERMS' invece di '600'!"
    fi
    for var_name in NAS_PROTOCOL NAS_HOST NAS_PORT NAS_SHARE NAS_USER NAS_PASSWORD NAS_BACKUP_DIR NAS_UPLOADS_DIR; do
        if [ -z "${!var_name:-}" ]; then
            printf -v "$var_name" '%s' "$(read_env_key_safe "$var_name" "$ENV_SECRET_FILE")"
        fi
    done
fi

NAS_PROTOCOL="${NAS_PROTOCOL:-smb}"
NAS_HOST="${NAS_HOST:-192.168.11.20}"
NAS_PORT="${NAS_PORT:-445}"
NAS_SHARE="${NAS_SHARE:-VitaBackups}"
NAS_USER="${NAS_USER:-vita_backup}"
NAS_PASSWORD="${NAS_PASSWORD:-}"
NAS_BACKUP_DIR="${NAS_BACKUP_DIR:-/share/CACHEDEV1_DATA/Container/backups/vita}"
NAS_TARGET_DIR="$NAS_BACKUP_DIR/$FREQ"
NAS_UPLOADS_DIR="${NAS_UPLOADS_DIR:-/share/CACHEDEV1_DATA/Container/uploads}"

NAS_SYNC_FAILED=0
NAS_FAILURE_REASON=""

sync_dir_to_smb() {
    # Sincronizza ricorsivamente local_dir -> //NAS_HOST/NAS_SHARE/<remote_subdir> usando smbclient
    # con file credenziali volatile in /dev/shm (0600). Se mirror_delete=1, rimuove i file remoti obsoleti.
    local local_dir="$1"
    local remote_subdir="$2"
    local mirror_delete="$3"

    if ! command -v smbclient >/dev/null 2>&1; then
        echo "❌ 'smbclient' non installato sull'LXC! Installalo con: apt-get update && apt-get install -y smbclient"
        return 1
    fi
    if [ -z "$NAS_PASSWORD" ]; then
        echo "❌ NAS_PASSWORD mancante in $ENV_SECRET_FILE!"
        return 1
    fi

    (
        umask 077
        TMP_BASE="/dev/shm"
        [ -d "$TMP_BASE" ] && [ -w "$TMP_BASE" ] || TMP_BASE="/tmp"
        AUTH_TMP="$(mktemp "$TMP_BASE/vita_smb.XXXXXX")"
        trap 'rm -f "$AUTH_TMP"' EXIT
        printf "username=%s\npassword=%s\n" "$NAS_USER" "$NAS_PASSWORD" > "$AUTH_TMP"

        python3 - "$AUTH_TMP" "$NAS_HOST" "$NAS_PORT" "$NAS_SHARE" "$local_dir" "$remote_subdir" "$mirror_delete" <<'PY'
import pathlib
import re
import subprocess
import sys

auth_file, host, port, share, local_root_s, remote_base_raw, mirror_del_s = sys.argv[1:8]
local_root = pathlib.Path(local_root_s)
remote_base = remote_base_raw.strip("/").replace("\\", "/")
mirror_del = mirror_del_s == "1"
service = f"//{host}/{share}"

# Formato riga `ls` di smbclient (Samba 4.x, con o senza attributi DOS es. N / A / D / DA):
# "  filename.ext                       N     7821  Thu Dec 24 08:55:00 2026"
LS_LINE_RE = re.compile(
    r"^\s{2}(.+?)\s+(?:([A-Za-z]+)\s+)?(\d+)\s+[A-Z][a-z]{2}\s+[A-Z][a-z]{2}\s+[\d\s]\d\s+\d{2}:\d{2}:\d{2}\s+\d{4}\s*$"
)

def run_smb(cmds: list[str], check: bool = True) -> subprocess.CompletedProcess:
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

def list_remote_files(rdir: str) -> dict[str, int]:
    ls_res = run_smb([f'cd "{rdir}"', "ls"], check=True)
    files: dict[str, int] = {}
    for line in ls_res.stdout.splitlines():
        m = LS_LINE_RE.match(line)
        if not m:
            continue
        fname = m.group(1).strip()
        attrs = m.group(2) or ""
        fsize = int(m.group(3))
        if fname in (".", "..") or "D" in attrs.upper():
            continue
        files[fname] = fsize
    return files

# Raccogli tutte le sottocartelle locali (inclusa la radice "")
subdirs: list[pathlib.Path] = [pathlib.Path(".")]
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

    local_files = {p.name: p for p in sorted(local_dir_cur.iterdir()) if p.is_file()}
    if not local_files and not (mirror_del and rel_posix == ""):
        continue

    ensure_remote_dir(remote_dir_cur)
    remote_files = list_remote_files(remote_dir_cur)
    total_local += len(local_files)

    ops: list[str] = []
    for fname, fpath in local_files.items():
        if not mirror_del and remote_files.get(fname) == fpath.stat().st_size:
            continue
        ops.append(f'put "{fpath}" "{fname}"')
        total_uploaded += 1

    if mirror_del:
        for rname in sorted(remote_files.keys()):
            if rname not in local_files:
                ops.append(f'del "{rname}"')
                total_deleted += 1

    header = f'cd "{remote_dir_cur}"'
    for i in range(0, len(ops), 50):
        run_smb([header] + ops[i : i + 50], check=True)

print(
    f"  → SMB //{host}/{share}/{remote_base}: "
    f"caricati={total_uploaded}, rimossi_obsoleti={total_deleted}, totale_locale={total_local}"
)
PY
    )
}

echo "==========================================================="
echo " 🛡️ Avvio Backup Automatico Vita ($FREQ | protocollo NAS: $NAS_PROTOCOL)"
echo " Data: $(date '+%Y-%m-%d %H:%M:%S')"
echo " Host: $(hostname)"
echo "==========================================================="

# ------------------------------------------------------------------
# [1/4] Verifica e creazione cartelle locali
# ------------------------------------------------------------------
echo ""
echo "[1/4] Verifica e creazione cartelle locali..."
mkdir -p "$TARGET_LOCAL_DIR" "$BACKUP_DIR/database"
echo "  → Cartella locale pronta: $TARGET_LOCAL_DIR"

# ------------------------------------------------------------------
# [2/4] Generazione dump nel container backend (solo "family-smart")
# ------------------------------------------------------------------
echo ""
echo "[2/4] Esecuzione backup nel container '$CONTAINER_NAME'..."

if ! docker ps --filter "name=^${CONTAINER_NAME}$" --filter "status=running" | grep -q "$CONTAINER_NAME"; then
    echo "❌ [ERRORE CRITICO] Il container '$CONTAINER_NAME' non è in esecuzione!"
    unset NAS_PASSWORD
    exit 1
fi

if ! docker exec "$CONTAINER_NAME" python -c "
from backend.core.database import SessionLocal
from backend.core.backup_manager import create_full_database_backup, rotate_backups

freq = '$FREQ'
with SessionLocal() as db:
    res = create_full_database_backup(db, note=f'Automatico ({freq.capitalize()})', subdir=freq)
    print(f'✅ Backup locale creato con successo: {res[\"filename\"]}')
    print(f'   Dimensione: {res[\"size_kb\"]} KB | Record: {res[\"total_records\"]}')

    deleted = rotate_backups(subdir=freq, keep=2)
    if deleted:
        print(f'🧹 Rotazione locale (max 2 copie): rimossi vecchi file: {deleted}')
    else:
        print('📌 Nessun file locale obsoleto da rimuovere (entro limite di 2 copie).')
"; then
    echo "❌ [ERRORE CRITICO] Creazione del backup locale fallita!"
    unset NAS_PASSWORD
    exit 1
fi

# ------------------------------------------------------------------
# [3/4] Sincronizzazione copia verso il NAS QNAP
# ------------------------------------------------------------------
echo ""
echo "[3/4] Sincronizzazione verso il NAS ($NAS_HOST | utente: $NAS_USER | modalita': $NAS_PROTOCOL)..."

if [ "$NAS_PROTOCOL" = "smb" ]; then
    if sync_dir_to_smb "$TARGET_LOCAL_DIR" "vita/$FREQ" "1"; then
        echo "✅ Sincronizzazione SMB verso //$NAS_HOST/$NAS_SHARE/vita/$FREQ completata"
    else
        NAS_SYNC_FAILED=1
        NAS_FAILURE_REASON="Replica SMB database ($FREQ) verso //$NAS_HOST/$NAS_SHARE non riuscita"
        echo "❌ [ERRORE REPLICA NAS] $NAS_FAILURE_REASON (la copia locale in $TARGET_LOCAL_DIR è SALVA)."
    fi
else
    if [ -n "$NAS_PASSWORD" ] && command -v sshpass >/dev/null 2>&1; then
        export SSHPASS="$NAS_PASSWORD"
        SSH_CMD="sshpass -e ssh -o ConnectTimeout=10 -o StrictHostKeyChecking=accept-new"
        SCP_CMD="sshpass -e scp -o ConnectTimeout=10 -o StrictHostKeyChecking=accept-new"
        RSYNC_SSH="sshpass -e ssh -o ConnectTimeout=10 -o StrictHostKeyChecking=accept-new"
    else
        SSH_CMD="ssh -o BatchMode=yes -o ConnectTimeout=10 -o StrictHostKeyChecking=accept-new"
        SCP_CMD="scp -o BatchMode=yes -o ConnectTimeout=10 -o StrictHostKeyChecking=accept-new"
        RSYNC_SSH="ssh -o BatchMode=yes -o ConnectTimeout=10 -o StrictHostKeyChecking=accept-new"
    fi

    $SSH_CMD "$NAS_USER@$NAS_HOST" "mkdir -p '$NAS_TARGET_DIR' '$NAS_BACKUP_DIR/database'" 2>/dev/null || true
    if command -v rsync >/dev/null 2>&1; then
        if rsync -avz --delete -e "$RSYNC_SSH" "$TARGET_LOCAL_DIR/" "$NAS_USER@$NAS_HOST:$NAS_TARGET_DIR/" 2>/dev/null; then
            echo "✅ Sincronizzazione rsync SSH verso $NAS_TARGET_DIR completata"
        else
            NAS_SYNC_FAILED=1
            NAS_FAILURE_REASON="Replica SSH/rsync database ($FREQ) verso $NAS_HOST non riuscita"
            echo "❌ [ERRORE REPLICA NAS] $NAS_FAILURE_REASON (la copia locale in $TARGET_LOCAL_DIR è SALVA)."
        fi
    else
        if $SCP_CMD "$TARGET_LOCAL_DIR/"*.json.gz "$NAS_USER@$NAS_HOST:$NAS_TARGET_DIR/" 2>/dev/null; then
            echo "✅ Copia remota SCP su NAS completata"
        else
            NAS_SYNC_FAILED=1
            NAS_FAILURE_REASON="Copia SCP database ($FREQ) verso $NAS_HOST non riuscita"
            echo "❌ [ERRORE REPLICA NAS] $NAS_FAILURE_REASON (la copia locale in $TARGET_LOCAL_DIR è SALVA)."
        fi
    fi
fi

# ------------------------------------------------------------------
# [4/4] Copia settimanale allegati/immagini (se frequenza weekly)
# ------------------------------------------------------------------
if [ "$FREQ" = "weekly" ]; then
    echo ""
    echo "[4/4] Sincronizzazione settimanale uploads multimediali verso il NAS..."
    if [ -d "$UPLOADS_DIR" ]; then
        if [ "$NAS_PROTOCOL" = "smb" ]; then
            if sync_dir_to_smb "$UPLOADS_DIR" "uploads" "0"; then
                echo "✅ Cartella uploads sincronizzata via SMB su //$NAS_HOST/$NAS_SHARE/uploads"
            else
                NAS_SYNC_FAILED=1
                NAS_FAILURE_REASON="${NAS_FAILURE_REASON:-Replica SMB cartella uploads verso //$NAS_HOST/$NAS_SHARE non riuscita}"
                echo "❌ [ERRORE REPLICA NAS] Sincronizzazione uploads via SMB fallita."
            fi
        else
            $SSH_CMD "$NAS_USER@$NAS_HOST" "mkdir -p '$NAS_UPLOADS_DIR'" 2>/dev/null || true
            if rsync -avz -e "$RSYNC_SSH" "$UPLOADS_DIR/" "$NAS_USER@$NAS_HOST:$NAS_UPLOADS_DIR/" 2>/dev/null; then
                echo "✅ Cartella uploads sincronizzata sul NAS con successo"
            else
                NAS_SYNC_FAILED=1
                NAS_FAILURE_REASON="${NAS_FAILURE_REASON:-Replica SSH/rsync cartella uploads non riuscita}"
                echo "❌ [ERRORE REPLICA NAS] Sincronizzazione uploads verso il NAS fallita."
            fi
        fi
    fi
else
    echo ""
    echo "[4/4] Backup giornaliero completato (la sincronizzazione uploads avviene nel backup settimanale)."
fi

unset SSHPASS NAS_PASSWORD

if [ "$NAS_SYNC_FAILED" -ne 0 ]; then
    echo ""
    echo "⚠️ [ALERT REPLICA NAS] Backup locale salvato in $TARGET_LOCAL_DIR, invio notifica SYSTEM_ALERT agli admin..."
    docker exec "$CONTAINER_NAME" python -m backend.scripts.notify_backup_failure \
        --freq "$FREQ" --reason "$NAS_FAILURE_REASON" \
        || echo "⚠️ Impossibile registrare la notifica SYSTEM_ALERT nel container."
    echo "==========================================================="
    echo " ⚠️ Backup ($FREQ) salvato IN LOCALE, ma REPLICA NAS FALLITA alle $(date '+%H:%M:%S') (exit 2)"
    echo "==========================================================="
    exit 2
fi

echo ""
echo "==========================================================="
echo " 🎉 Backup ($FREQ) terminato regolarmente alle $(date '+%H:%M:%S')"
echo "==========================================================="
