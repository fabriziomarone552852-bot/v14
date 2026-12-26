#!/bin/bash
# ==========================================================================
#  Vita (VxAme14) - Backup Completo (Proxmox + NAS QNAP + Google Drive Cifrato)
#  Posizione: /opt/docker-apps/vita/auto_backup.sh  (INFRA-011 / v15.9.17.1)
#  Frequenze: daily (14, 00:30 UTC) | weekly (8, 01:00 UTC dom) | monthly (12, 01:30 UTC 1° mese)
#  Garanzie: umask 077 (600/700), pg_dump -Fc + .json.gz + .sha256, rotazione solo DOPO verifica
#  e guardia dimensione (>=50%), esclusi pre_v15_9_* e conserva_*, NAS e Drive indipendenti,
#  cifratura age a sola chiave pubblica, rclone scope drive.file con eliminazioni nel Cestino.
# ==========================================================================

set -u
umask 077

FREQ="${1:-daily}"
case "$FREQ" in
    daily)   KEEP=14 ;;
    weekly)  KEEP=8  ;;
    monthly) KEEP=12 ;;
    *) echo "⚠️ Frequenza '$FREQ' non valida. Usa 'daily', 'weekly' o 'monthly'."; exit 1 ;;
esac

DEPLOY_DIR="$(cd "$(dirname "$0")" && pwd)"
HELPER_PY="${VITA_BACKUP_HELPER:-$DEPLOY_DIR/scripts/backup_ops_helper.py}"
BACKUP_DIR="${VITA_BACKUP_DIR:-$DEPLOY_DIR/backups}"
TARGET_LOCAL_DIR="$BACKUP_DIR/$FREQ"
CONFIG_LOCAL_DIR="$BACKUP_DIR/config"
UPLOADS_DIR="${VITA_UPLOADS_DIR:-$DEPLOY_DIR/uploads}"
ENV_SECRET_FILE="${VITA_ENV_FILE:-/opt/vita/.env}"
FIREBASE_SECRET_FILE="${VITA_FIREBASE_FILE:-/opt/vita/firebase-service-account.json}"
CONTAINER_NAME="${CONTAINER_NAME:-vita_backend}"
STATUS_FILE="$BACKUP_DIR/.backup_status.json"
MIN_FREE_MB="${VITA_BACKUP_MIN_FREE_MB:-500}"

[ -f "$HELPER_PY" ] || { echo "❌ Helper non trovato: $HELPER_PY"; exit 1; }

read_env_val() { python3 "$HELPER_PY" read-env --file "$ENV_SECRET_FILE" --key "$1" 2>/dev/null || true; }

if [ -f "$ENV_SECRET_FILE" ]; then
    ENV_PERMS="$(stat -c '%a' "$ENV_SECRET_FILE" 2>/dev/null || true)"
    [ -n "$ENV_PERMS" ] && [ "$ENV_PERMS" != "600" ] && echo "⚠️ [AVVISO SICUREZZA] $ENV_SECRET_FILE ha permessi '$ENV_PERMS' invece di '600'!"
    for var_name in DATABASE_URL NAS_PROTOCOL NAS_HOST NAS_PORT NAS_SHARE NAS_USER NAS_PASSWORD \
        NAS_BACKUP_DIR NAS_UPLOADS_DIR BACKUP_AGE_PUBLIC_KEY_FILE BACKUP_OFFSITE_ENABLED \
        BACKUP_RCLONE_CONFIG BACKUP_RCLONE_REMOTE BACKUP_HEALTHCHECK_URL; do
        [ -z "${!var_name:-}" ] && printf -v "$var_name" '%s' "$(read_env_val "$var_name")"
    done
fi

NAS_PROTOCOL="${NAS_PROTOCOL:-smb}"
NAS_HOST="${NAS_HOST:-192.168.11.20}"
NAS_PORT="${NAS_PORT:-445}"
NAS_SHARE="${NAS_SHARE:-VitaBackups}"
NAS_USER="${NAS_USER:-vita_backup}"
NAS_PASSWORD="${NAS_PASSWORD:-}"
BACKUP_AGE_PUBLIC_KEY_FILE="${BACKUP_AGE_PUBLIC_KEY_FILE:-/opt/vita/backup.age.pub}"
BACKUP_OFFSITE_ENABLED="${BACKUP_OFFSITE_ENABLED:-false}"
BACKUP_RCLONE_CONFIG="${BACKUP_RCLONE_CONFIG:-/opt/vita/rclone.conf}"
BACKUP_RCLONE_REMOTE="${BACKUP_RCLONE_REMOTE:-vita_gdrive:Vita-Backups-Encrypted}"
BACKUP_HEALTHCHECK_URL="${BACKUP_HEALTHCHECK_URL:-}"
PG_IMAGE="${VITA_PG_IMAGE:-postgres:17-alpine}"

TS="$(date -u '+%Y%m%d_%H%M%S')"
DUMP_NAME="backup_vita_${TS}.dump"
JSON_NAME="backup_vita_${TS}.json.gz"
SHA_NAME="backup_vita_${TS}.sha256"
DUMP_PATH="$TARGET_LOCAL_DIR/$DUMP_NAME"
JSON_PATH="$TARGET_LOCAL_DIR/$JSON_NAME"
SHA_PATH="$TARGET_LOCAL_DIR/$SHA_NAME"

TMP_STAGE_BASE="/dev/shm"
[ -d "$TMP_STAGE_BASE" ] && [ -w "$TMP_STAGE_BASE" ] || TMP_STAGE_BASE="/tmp"
STAGE_DIR="$(mktemp -d "$TMP_STAGE_BASE/vita_bkp_stage.XXXXXX")"
chmod 700 "$STAGE_DIR"

cleanup_all() {
    rm -rf "$STAGE_DIR" 2>/dev/null || true
    unset DATABASE_URL NAS_PASSWORD DB_PG_URI 2>/dev/null || true
}
trap cleanup_all EXIT

notify_admin_alert() {
    docker exec "$CONTAINER_NAME" python -m backend.scripts.notify_backup_failure \
        --stage "$1" --freq "$FREQ" --reason "$2" \
        || echo "⚠️ Impossibile inviare notifica SYSTEM_ALERT ($1) dal container."
}

ping_healthcheck() {
    if [ -n "$BACKUP_HEALTHCHECK_URL" ] && command -v curl >/dev/null 2>&1; then
        curl -fsS -m 10 --retry 2 "${BACKUP_HEALTHCHECK_URL%/}${1:-}" >/dev/null 2>&1 || echo "⚠️ Ping healthcheck fallito (${1:-ok})."
    fi
}

update_status_safe() {
    local off_en="0"
    [ "${BACKUP_OFFSITE_ENABLED,,}" = "true" ] || [ "$BACKUP_OFFSITE_ENABLED" = "1" ] && off_en="1"
    python3 "$HELPER_PY" update-status --file "$STATUS_FILE" --freq "$FREQ" \
        --local-ok "$1" --nas-status "$2" --offsite-enabled "$off_en" \
        --offsite-status "$3" --dump-size "$4" --json-size "$5" --last-error "$6" || true
}

abort_local_stage() {
    local stage="$1" msg="$2" dsz="${3:-0}" jsz="${4:-0}" rc="${5:-1}"
    echo "❌ $msg"
    update_status_safe "0" "skipped" "skipped" "$dsz" "$jsz" "$msg"
    notify_admin_alert "$stage" "$msg"
    ping_healthcheck "/fail"
    exit "$rc"
}

run_smb_helper() {
    local local_dir="$1" remote_sub="$2" mirror_flag="$3"
    command -v smbclient >/dev/null 2>&1 || { echo "❌ 'smbclient' non installato sull'LXC."; return 1; }
    [ -n "$NAS_PASSWORD" ] || { echo "❌ NAS_PASSWORD mancante in $ENV_SECRET_FILE."; return 1; }
    local auth_tmp="$STAGE_DIR/smb.auth"
    printf "username=%s\npassword=%s\n" "$NAS_USER" "$NAS_PASSWORD" > "$auth_tmp"
    chmod 600 "$auth_tmp"
    local args=(--auth-file "$auth_tmp" --host "$NAS_HOST" --port "$NAS_PORT" --share "$NAS_SHARE" --local-dir "$local_dir" --remote-subdir "$remote_sub")
    [ "$mirror_flag" = "1" ] && args+=(--mirror-delete)
    python3 "$HELPER_PY" sync-smb "${args[@]}"
    local rc=$?
    rm -f "$auth_tmp"
    return $rc
}

echo "==========================================================="
echo " 🛡️ Backup Automatico Vita ($FREQ | keep=$KEEP | NAS=$NAS_PROTOCOL | Off-site=$BACKUP_OFFSITE_ENABLED)"
echo " Data UTC: $(date -u '+%Y-%m-%d %H:%M:%S UTC') | Host: $(hostname)"
echo "==========================================================="

# [1/7] Guardia spazio disco e permessi cartelle (700)
echo ""
echo "[1/7] Verifica spazio disco (>= ${MIN_FREE_MB} MB) e permessi cartelle (700)..."
mkdir -p "$BACKUP_DIR" "$TARGET_LOCAL_DIR" "$BACKUP_DIR/database" "$CONFIG_LOCAL_DIR"
chmod 700 "$BACKUP_DIR" "$TARGET_LOCAL_DIR" "$BACKUP_DIR/database" "$CONFIG_LOCAL_DIR"

FREE_MB="$(df -Pm "$BACKUP_DIR" | awk 'NR==2 {print $4}')"
if [ -n "$FREE_MB" ] && [ "$FREE_MB" -lt "$MIN_FREE_MB" ]; then
    abort_local_stage "disk_space" "Spazio libero su $BACKUP_DIR insufficiente: ${FREE_MB} MB (< ${MIN_FREE_MB} MB)"
fi
echo "  → Spazio libero: ${FREE_MB} MB | Cartella: $TARGET_LOCAL_DIR (chmod 700)"

# [2/7] pg_dump completo (-Fc) + verifica immediata pg_restore --list
echo ""
echo "[2/7] Esecuzione pg_dump completo (--format=custom)..."
[ -n "${DATABASE_URL:-}" ] || abort_local_stage "pg_dump" "DATABASE_URL non trovata in $ENV_SECRET_FILE"

DB_PG_URI="${DATABASE_URL/postgresql+psycopg:\/\//postgresql://}"
DUMP_TMP="$STAGE_DIR/$DUMP_NAME"
PG_DUMP_OK=0
if command -v pg_dump >/dev/null 2>&1 && pg_dump --version 2>/dev/null | grep -qE " 1[789]\."; then
    if PG_URI="$DB_PG_URI" bash -c 'pg_dump --format=custom --compress=6 --no-password --dbname="$PG_URI" --file="$1"' _ "$DUMP_TMP" \
        && pg_restore --list "$DUMP_TMP" >/dev/null 2>&1; then
        PG_DUMP_OK=1
    fi
else
    if (
        export PG_URI="$DB_PG_URI"
        docker run --rm --network host -e PG_URI -v "$STAGE_DIR:/stage" "$PG_IMAGE" \
            sh -c 'pg_dump --format=custom --compress=6 --no-password --dbname="$PG_URI" --file="/stage/'"$DUMP_NAME"'" && pg_restore --list "/stage/'"$DUMP_NAME"'" >/dev/null && chmod 600 "/stage/'"$DUMP_NAME"'"'
    ); then
        PG_DUMP_OK=1
    fi
fi
[ "$PG_DUMP_OK" -eq 1 ] && [ -s "$DUMP_TMP" ] || abort_local_stage "pg_dump" "pg_dump o verifica pg_restore --list fallita per $DUMP_NAME"

chmod 600 "$DUMP_TMP"
mv "$DUMP_TMP" "$DUMP_PATH"
chmod 600 "$DUMP_PATH"
DUMP_SIZE="$(stat -c '%s' "$DUMP_PATH")"
echo "  ✅ pg_dump verificato (pg_restore --list OK): $DUMP_NAME ($DUMP_SIZE byte, chmod 600)"

# [3/7] Backup .json.gz completo nel container + .sha256
echo ""
echo "[3/7] Generazione copia .json.gz completa (tutte le tabelle/colonne in REPEATABLE READ)..."
if ! docker ps --filter "name=^${CONTAINER_NAME}$" --filter "status=running" | grep -q "$CONTAINER_NAME"; then
    rm -f "$DUMP_PATH"
    abort_local_stage "json_gz" "Container '$CONTAINER_NAME' non in esecuzione"
fi

if ! docker exec -e BKP_FREQ="$FREQ" -e BKP_TS="$TS" "$CONTAINER_NAME" python -c '
import os
from backend.core.database import SessionLocal
from backend.core.backup_manager import create_full_database_backup
freq, ts = os.environ["BKP_FREQ"], os.environ["BKP_TS"]
with SessionLocal() as db:
    res = create_full_database_backup(db, note=f"Automatico ({freq.capitalize()})", subdir=freq, timestamp_override=ts)
    fn, kb, tc, tr = res["filename"], res["size_kb"], res["tables_count"], res["total_records"]
    print(f"  ✅ JSON creato: {fn} | {kb} KB | {tc} tabelle | {tr} record")
'; then
    abort_local_stage "json_gz" "Creazione backup .json.gz fallita nel container $CONTAINER_NAME" "$DUMP_SIZE" 0 1
fi

chmod 600 "$JSON_PATH"
JSON_SIZE="$(stat -c '%s' "$JSON_PATH")"
(cd "$TARGET_LOCAL_DIR" && sha256sum "$DUMP_NAME" "$JSON_NAME" > "$SHA_PATH")
chmod 600 "$SHA_PATH"

# [4/7] Guardia anomalia dimensione PRIMA della rotazione
echo ""
echo "[4/7] Controllo anomalia dimensione e rotazione locale sicura (keep=$KEEP)..."
ANOMALY_MSG=""
if ! OUT_D="$(python3 "$HELPER_PY" check-size-anomaly --dir "$TARGET_LOCAL_DIR" --file "$DUMP_PATH")"; then
    ANOMALY_MSG="$OUT_D"
elif ! OUT_J="$(python3 "$HELPER_PY" check-size-anomaly --dir "$TARGET_LOCAL_DIR" --file "$JSON_PATH")"; then
    ANOMALY_MSG="$OUT_J"
fi

if [ -n "$ANOMALY_MSG" ]; then
    mv "$DUMP_PATH" "${DUMP_PATH}.suspect" 2>/dev/null || true
    mv "$JSON_PATH" "${JSON_PATH}.suspect" 2>/dev/null || true
    mv "$SHA_PATH"  "${SHA_PATH}.suspect"  2>/dev/null || true
    abort_local_stage "size_anomaly" "[ANOMALIA DIMENSIONE] $ANOMALY_MSG" "$DUMP_SIZE" "$JSON_SIZE" 3
fi
echo "  → Controllo dimensione OK ($OUT_D)"
python3 "$HELPER_PY" rotate-local --dir "$TARGET_LOCAL_DIR" --keep "$KEEP"

# [5/7] Cifratura age (sola chiave pubblica) per off-site + bundle segreti (weekly/monthly)
echo ""
echo "[5/7] Preparazione archivi cifrati 'age' (sola chiave pubblica sul server)..."
ENCRYPT_FAILED=0; ENCRYPT_REASON=""
AGE_DB_FILE="$STAGE_DIR/vita_db_${FREQ}_${TS}.dump.age"
AGE_UPLOADS_FILE="$STAGE_DIR/vita_uploads_${FREQ}_${TS}.tar.gz.age"
AGE_CONFIG_NAME="vita_config_${FREQ}_${TS}.tar.gz.age"
AGE_CONFIG_FILE="$CONFIG_LOCAL_DIR/$AGE_CONFIG_NAME"
HAS_AGE_DB=0; HAS_AGE_UPLOADS=0; HAS_AGE_CONFIG=0
OFFSITE_ACTIVE=0
([ "${BACKUP_OFFSITE_ENABLED,,}" = "true" ] || [ "$BACKUP_OFFSITE_ENABLED" = "1" ]) && OFFSITE_ACTIVE=1

if [ -f "$BACKUP_AGE_PUBLIC_KEY_FILE" ] && command -v age >/dev/null 2>&1; then
    if age -R "$BACKUP_AGE_PUBLIC_KEY_FILE" -o "$AGE_DB_FILE" "$DUMP_PATH"; then
        chmod 600 "$AGE_DB_FILE"; HAS_AGE_DB=1
        echo "  ✅ DB cifrato con age: $(basename "$AGE_DB_FILE") ($(stat -c '%s' "$AGE_DB_FILE") B)"
    else
        ENCRYPT_FAILED=1; ENCRYPT_REASON="Cifratura age del dump DB fallita"
    fi

    if [ "$FREQ" = "weekly" ] || [ "$FREQ" = "monthly" ]; then
        if [ -d "$UPLOADS_DIR" ]; then
            if tar -czf - -C "$(dirname "$UPLOADS_DIR")" "$(basename "$UPLOADS_DIR")" \
                | age -R "$BACKUP_AGE_PUBLIC_KEY_FILE" -o "$AGE_UPLOADS_FILE"; then
                chmod 600 "$AGE_UPLOADS_FILE"; HAS_AGE_UPLOADS=1
                echo "  ✅ uploads/ cifrato con age: $(basename "$AGE_UPLOADS_FILE") ($(stat -c '%s' "$AGE_UPLOADS_FILE") B)"
            else
                ENCRYPT_FAILED=1; ENCRYPT_REASON="${ENCRYPT_REASON:-Cifratura age di uploads/ fallita}"
            fi
        fi

        CFG_WORK="$STAGE_DIR/cfg_bundle"
        mkdir -p "$CFG_WORK"; chmod 700 "$CFG_WORK"
        [ -f "$ENV_SECRET_FILE" ] && cp "$ENV_SECRET_FILE" "$CFG_WORK/vita.env"
        [ -f "$FIREBASE_SECRET_FILE" ] && cp "$FIREBASE_SECRET_FILE" "$CFG_WORK/firebase-service-account.json"
        [ -f "$DEPLOY_DIR/docker-compose.proxmox.yml" ] && cp "$DEPLOY_DIR/docker-compose.proxmox.yml" "$CFG_WORK/"
        crontab -l > "$CFG_WORK/crontab.txt" 2>/dev/null || true

        if tar -czf - -C "$CFG_WORK" . | age -R "$BACKUP_AGE_PUBLIC_KEY_FILE" -o "$AGE_CONFIG_FILE"; then
            chmod 600 "$AGE_CONFIG_FILE"; HAS_AGE_CONFIG=1
            python3 "$HELPER_PY" rotate-local --dir "$CONFIG_LOCAL_DIR" --keep "$KEEP"
            echo "  ✅ Bundle segreti cifrato: $AGE_CONFIG_NAME ($(stat -c '%s' "$AGE_CONFIG_FILE") B, mai in chiaro su disco)"
        else
            ENCRYPT_FAILED=1; ENCRYPT_REASON="${ENCRYPT_REASON:-Cifratura age del bundle segreti fallita}"
        fi
        rm -rf "$CFG_WORK"
    fi
elif [ "$OFFSITE_ACTIVE" -eq 1 ]; then
    ENCRYPT_FAILED=1
    ENCRYPT_REASON="age non installato o chiave pubblica mancante ($BACKUP_AGE_PUBLIC_KEY_FILE)"
    echo "❌ [ERRORE CIFRATURA] $ENCRYPT_REASON (proseguo comunque con la replica NAS)."
else
    echo "  ℹ️ Cifratura off-site non ancora attivata (BACKUP_OFFSITE_ENABLED=false o chiave pubblica assente)."
fi

# [6/7] Replica su NAS QNAP (indipendente da Google Drive!)
echo ""
echo "[6/7] Replica su NAS QNAP ($NAS_HOST | utente: $NAS_USER | modalita': $NAS_PROTOCOL)..."
NAS_FAILED=0; NAS_REASON=""
if [ "$NAS_PROTOCOL" = "smb" ]; then
    run_smb_helper "$TARGET_LOCAL_DIR" "vita/$FREQ" "1" || { NAS_FAILED=1; NAS_REASON="Replica SMB database ($FREQ) verso //$NAS_HOST/$NAS_SHARE non riuscita"; }
    if [ "$FREQ" = "weekly" ] || [ "$FREQ" = "monthly" ]; then
        if [ -d "$UPLOADS_DIR" ]; then
            run_smb_helper "$UPLOADS_DIR" "uploads" "0" || { NAS_FAILED=1; NAS_REASON="${NAS_REASON:-Replica SMB uploads verso //$NAS_HOST/$NAS_SHARE non riuscita}"; }
        fi
        if [ "$HAS_AGE_CONFIG" -eq 1 ]; then
            run_smb_helper "$CONFIG_LOCAL_DIR" "vita/config" "1" || { NAS_FAILED=1; NAS_REASON="${NAS_REASON:-Replica SMB bundle segreti cifrato non riuscita}"; }
        fi
    fi
else
    NAS_FAILED=1; NAS_REASON="Protocollo NAS '$NAS_PROTOCOL' non supportato (usa NAS_PROTOCOL='smb')"
fi
[ "$NAS_FAILED" -eq 0 ] && echo "  ✅ Replica NAS QNAP completata (pre_v15_9_* e conserva_* protetti)." \
    || echo "❌ [ERRORE NAS] $NAS_REASON (la copia locale è salva; proseguo con Google Drive)."

# [7/7] Copia Off-Site cifrata su Google Drive via rclone (indipendente dal NAS!)
echo ""
echo "[7/7] Copia Off-Site cifrata su Google Drive (rclone, scope drive.file, Cestino attivo)..."
OFFSITE_FAILED=0; OFFSITE_REASON=""; OFFSITE_STATUS="disabled"
if [ "$OFFSITE_ACTIVE" -eq 1 ]; then
    OFFSITE_STATUS="ok"
    if [ "$ENCRYPT_FAILED" -ne 0 ] || [ "$HAS_AGE_DB" -ne 1 ]; then
        OFFSITE_FAILED=1; OFFSITE_STATUS="failed"; OFFSITE_REASON="${ENCRYPT_REASON:-Archivio cifrato DB non disponibile}"
    elif ! command -v rclone >/dev/null 2>&1; then
        OFFSITE_FAILED=1; OFFSITE_STATUS="failed"; OFFSITE_REASON="rclone non installato sull'LXC"
    elif [ ! -f "$BACKUP_RCLONE_CONFIG" ]; then
        OFFSITE_FAILED=1; OFFSITE_STATUS="failed"; OFFSITE_REASON="Configurazione rclone mancante: $BACKUP_RCLONE_CONFIG"
    else
        python3 "$HELPER_PY" rclone-upload-rotate --config "$BACKUP_RCLONE_CONFIG" \
            --remote-dir "$BACKUP_RCLONE_REMOTE/$FREQ" --file "$AGE_DB_FILE" --kind db --freq "$FREQ" --keep "$KEEP" \
            || { OFFSITE_FAILED=1; OFFSITE_STATUS="failed"; OFFSITE_REASON="Upload/rotazione Drive DB ($FREQ) fallito"; }
        if [ "$HAS_AGE_UPLOADS" -eq 1 ]; then
            python3 "$HELPER_PY" rclone-upload-rotate --config "$BACKUP_RCLONE_CONFIG" \
                --remote-dir "$BACKUP_RCLONE_REMOTE/uploads/$FREQ" --file "$AGE_UPLOADS_FILE" --kind uploads --freq "$FREQ" --keep "$KEEP" \
                || { OFFSITE_FAILED=1; OFFSITE_STATUS="failed"; OFFSITE_REASON="${OFFSITE_REASON:-Upload/rotazione Drive uploads ($FREQ) fallito}"; }
        fi
        if [ "$HAS_AGE_CONFIG" -eq 1 ]; then
            python3 "$HELPER_PY" rclone-upload-rotate --config "$BACKUP_RCLONE_CONFIG" \
                --remote-dir "$BACKUP_RCLONE_REMOTE/config" --file "$AGE_CONFIG_FILE" --kind config --freq "$FREQ" --keep "$KEEP" \
                || { OFFSITE_FAILED=1; OFFSITE_STATUS="failed"; OFFSITE_REASON="${OFFSITE_REASON:-Upload/rotazione Drive config cifrato fallito}"; }
        fi
    fi
    [ "$OFFSITE_FAILED" -eq 0 ] && echo "  ✅ Copia off-site cifrata su Google Drive completata e verificata." \
        || echo "❌ [ERRORE GOOGLE DRIVE] $OFFSITE_REASON (locale e NAS restano intatti)."
else
    echo "  ℹ️ Copia off-site Google Drive disabilitata (imposta BACKUP_OFFSITE_ENABLED='true' dopo il setup guidato)."
fi

# Chiusura, aggiornamento stato (.backup_status.json), notifiche e healthcheck
NAS_STATUS="ok"; [ "$NAS_FAILED" -ne 0 ] && NAS_STATUS="failed"
COMBINED_ERR="$NAS_REASON"
[ -n "$OFFSITE_REASON" ] && COMBINED_ERR="${COMBINED_ERR:+$COMBINED_ERR | }$OFFSITE_REASON"
update_status_safe "1" "$NAS_STATUS" "$OFFSITE_STATUS" "$DUMP_SIZE" "$JSON_SIZE" "$COMBINED_ERR"

EXIT_CODE=0
[ "$NAS_FAILED" -ne 0 ] && { notify_admin_alert "nas" "$NAS_REASON"; EXIT_CODE=2; }
if [ "$OFFSITE_FAILED" -ne 0 ]; then
    [ "$ENCRYPT_FAILED" -ne 0 ] && notify_admin_alert "encrypt" "$OFFSITE_REASON" || notify_admin_alert "offsite" "$OFFSITE_REASON"
    EXIT_CODE=2
fi

if [ "$EXIT_CODE" -eq 0 ]; then
    ping_healthcheck ""
    echo ""
    echo "==========================================================="
    echo " 🎉 Backup ($FREQ) completato e verificato alle $(date -u '+%H:%M:%S UTC')"
    echo "==========================================================="
else
    ping_healthcheck "/fail"
    echo ""
    echo "==========================================================="
    echo " ⚠️ Backup ($FREQ) salvato IN LOCALE ma con errori remoti (exit $EXIT_CODE)"
    echo "==========================================================="
fi
exit "$EXIT_CODE"
