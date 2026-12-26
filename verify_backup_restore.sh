#!/bin/bash
# ==========================================================================
#  Vita (VxAme14) - Controllo Automatico Mensile di Ripristinabilita' Backup
#  Posizione: /opt/docker-apps/vita/verify_backup_restore.sh  (INFRA-011)
#
#  Eseguito automaticamente dal cron il 2 di ogni mese alle 04:00 UTC
#  (= 05:00 ora italiana inverno CET / 06:00 estate CEST), oppure a mano:
#    bash verify_backup_restore.sh
#    bash verify_backup_restore.sh --dump /opt/docker-apps/vita/backups/daily/backup_vita_....dump
#
#  Sicurezza:
#  - Avvia un container Docker effimero `postgres:17-alpine` completamente isolato
#    (`--rm --network none`, nessuna porta esposta, zero contatto con la produzione).
#  - Crea i ruoli `vita_app` (non-superuser) e `vita_readonly`, ripristina il `.dump`
#    e verifica tabelle (incl. alembic_version), righe, trigger, funzioni, indici,
#    sequenze e privilegi dei ruoli.
#  - Distrugge SEMPRE il container temporaneo nel trap EXIT.
#  - Se qualcosa fallisce invia `SYSTEM_ALERT` + Push Android agli Admin.
# ==========================================================================

set -u
umask 077

DEPLOY_DIR="$(cd "$(dirname "$0")" && pwd)"
BACKUP_DIR="${VITA_BACKUP_DIR:-$DEPLOY_DIR/backups}"
CONTAINER_NAME="${CONTAINER_NAME:-vita_backend}"
PG_IMAGE="${VITA_PG_IMAGE:-postgres:17-alpine}"
MIN_FREE_MB="${VITA_DRILL_MIN_FREE_MB:-1500}"
DRILL_STATUS_FILE="$BACKUP_DIR/.restore_drill_status.json"

DUMP_OVERRIDE=""
NO_ALERT=0

while [ $# -gt 0 ]; do
    case "$1" in
        --dump)
            DUMP_OVERRIDE="${2:-}"
            shift 2
            ;;
        --no-alert)
            NO_ALERT=1
            shift
            ;;
        *)
            echo "Argomento sconosciuto: $1"
            exit 2
            ;;
    esac
done

DRILL_CONTAINER="vita_restore_drill_$$"
cleanup_drill() {
    docker rm -f "$DRILL_CONTAINER" >/dev/null 2>&1 || true
}
trap cleanup_drill EXIT

record_drill_status() {
    local status="$1" dump_file="$2" detail="$3"
    python3 - "$DRILL_STATUS_FILE" "$status" "$dump_file" "$detail" <<'PY' 2>/dev/null || true
import json, os, pathlib, sys, tempfile
from datetime import datetime, timezone

path, st, dfile, detail = pathlib.Path(sys.argv[1]), sys.argv[2], sys.argv[3], sys.argv[4]
payload = {
    "checked_at": datetime.now(timezone.utc).isoformat(),
    "status": st,
    "dump_file": dfile,
    "detail": detail,
}
path.parent.mkdir(parents=True, exist_ok=True)
fd, tmp = tempfile.mkstemp(prefix=".tmp_drill_", suffix=".json", dir=str(path.parent))
os.close(fd)
os.chmod(tmp, 0o600)
pathlib.Path(tmp).write_text(json.dumps(payload, indent=2, ensure_ascii=False), encoding="utf-8")
os.replace(tmp, path)
os.chmod(path, 0o600)
PY
}

fail_drill() {
    local msg="$1"
    local dfile="${2:-none}"
    echo "❌ [RESTORE DRILL FALLITO] $msg"
    record_drill_status "failed" "$dfile" "$msg"
    if [ "$NO_ALERT" -eq 0 ]; then
        docker exec "$CONTAINER_NAME" python -m backend.scripts.notify_backup_failure \
            --stage restore_drill --freq drill --reason "$msg" >/dev/null 2>&1 || true
    fi
    exit 1
}

echo "==========================================================="
echo " 🧪 Controllo Automatico Ripristinabilita' Backup Vita"
echo " Data UTC: $(date -u '+%Y-%m-%d %H:%M:%S UTC')"
echo "==========================================================="

# 1. Controllo spazio disco (>= 1,5 GB)
FREE_MB="$(df -Pm / | awk 'NR==2 {print $4}')"
if [ -n "$FREE_MB" ] && [ "$FREE_MB" -lt "$MIN_FREE_MB" ]; then
    fail_drill "Spazio libero su / insufficiente per test ripristino: ${FREE_MB} MB (< ${MIN_FREE_MB} MB)"
fi

# 2. Individua il dump da verificare
TARGET_DUMP="$DUMP_OVERRIDE"
if [ -z "$TARGET_DUMP" ]; then
    TARGET_DUMP="$(ls -1t "$BACKUP_DIR"/daily/backup_vita_*.dump "$BACKUP_DIR"/monthly/backup_vita_*.dump 2>/dev/null | head -n 1 || true)"
fi
if [ -z "$TARGET_DUMP" ] || [ ! -s "$TARGET_DUMP" ]; then
    fail_drill "Nessun file backup_vita_*.dump valido trovato in $BACKUP_DIR"
fi

TARGET_DUMP="$(cd "$(dirname "$TARGET_DUMP")" && pwd)/$(basename "$TARGET_DUMP")"
DUMP_DIR="$(dirname "$TARGET_DUMP")"
DUMP_BASE="$(basename "$TARGET_DUMP")"
SHA_BASE="${DUMP_BASE%.dump}.sha256"
echo "  → Dump selezionato: $TARGET_DUMP ($(stat -c '%s' "$TARGET_DUMP") byte)"

# 3. Verifica SHA-256 se presente
if [ -f "$DUMP_DIR/$SHA_BASE" ]; then
    if ! (cd "$DUMP_DIR" && grep -F " $DUMP_BASE" "$SHA_BASE" | sha256sum -c - >/dev/null 2>&1); then
        fail_drill "Checksum SHA-256 non valido per $DUMP_BASE" "$DUMP_BASE"
    fi
    echo "  ✅ Checksum SHA-256 verificato."
fi

# 4. Avvio container PostgreSQL 17 effimero e totalmente isolato (--network none)
echo "  → Avvio container temporaneo isolato ($PG_IMAGE, --network none)..."
if ! docker run -d --rm --name "$DRILL_CONTAINER" --network none \
    -e POSTGRES_USER=drill_admin \
    -e POSTGRES_PASSWORD=dummy_drill_admin \
    -e POSTGRES_DB=postgres \
    -v "$TARGET_DUMP:/backup/target.dump:ro" \
    "$PG_IMAGE" >/dev/null; then
    fail_drill "Impossibile avviare container temporaneo $PG_IMAGE" "$DUMP_BASE"
fi

READY=0
for _ in $(seq 1 30); do
    if docker exec "$DRILL_CONTAINER" pg_isready -U drill_admin -d postgres >/dev/null 2>&1; then
        READY=1
        break
    fi
    sleep 1
done
if [ "$READY" -ne 1 ]; then
    fail_drill "Timeout avvio PostgreSQL 17 temporaneo" "$DUMP_BASE"
fi

# 5. Crea ruoli non-superuser (vita_app, vita_readonly) + DB vuoto con REVOKE CONNECT FROM PUBLIC
if ! docker exec -i "$DRILL_CONTAINER" psql -U drill_admin -d postgres -v ON_ERROR_STOP=1 <<'SQL' >/dev/null; then
CREATE ROLE vita_app LOGIN PASSWORD 'dummy_drill_app';
CREATE ROLE vita_readonly LOGIN PASSWORD 'dummy_drill_ro';
ALTER ROLE vita_readonly SET default_transaction_read_only = on;
CREATE DATABASE vita_restore_check OWNER vita_app ENCODING 'UTF8';
REVOKE CONNECT, TEMPORARY ON DATABASE vita_restore_check FROM PUBLIC;
GRANT CONNECT, TEMPORARY ON DATABASE vita_restore_check TO vita_app;
GRANT CONNECT ON DATABASE vita_restore_check TO vita_readonly;
SQL
    fail_drill "Creazione ruoli/DB temporaneo fallita" "$DUMP_BASE"
fi

if ! docker exec -i "$DRILL_CONTAINER" psql -U drill_admin -d vita_restore_check -v ON_ERROR_STOP=1 <<'SQL' >/dev/null; then
ALTER SCHEMA public OWNER TO vita_app;
GRANT USAGE ON SCHEMA public TO vita_readonly;
ALTER DEFAULT PRIVILEGES FOR ROLE vita_app IN SCHEMA public GRANT SELECT ON TABLES TO vita_readonly;
ALTER DEFAULT PRIVILEGES FOR ROLE vita_app IN SCHEMA public GRANT USAGE, SELECT ON SEQUENCES TO vita_readonly;
SQL
    fail_drill "Configurazione privilegi schema public fallita" "$DUMP_BASE"
fi

# 6. Ripristino reale con pg_restore come vita_app (non-superuser!)
#    --clean --if-exists gestisce `CREATE SCHEMA public` quando presente nel dump prod;
#    --no-owner --no-privileges evita errori su ACL di ruoli esterni (es. PostGre) assenti nel container isolato.
echo "  → Esecuzione pg_restore come ruolo non-superuser vita_app..."
if ! RESTORE_OUT="$(docker exec -e PGPASSWORD=dummy_drill_app "$DRILL_CONTAINER" \
    pg_restore --clean --if-exists --no-owner --no-privileges --role=vita_app --exit-on-error \
    -U vita_app -d vita_restore_check /backup/target.dump 2>&1)"; then
    ERR_OUT="$(printf '%s\n' "$RESTORE_OUT" | head -n 5)"
    fail_drill "pg_restore fallito su $DUMP_BASE: $ERR_OUT" "$DUMP_BASE"
fi

# Riallinea USAGE/SELECT per vita_readonly sullo schema public e sugli oggetti appena creati
docker exec -i "$DRILL_CONTAINER" psql -U drill_admin -d vita_restore_check -v ON_ERROR_STOP=1 <<'SQL' >/dev/null
GRANT USAGE ON SCHEMA public TO vita_readonly;
GRANT SELECT ON ALL TABLES IN SCHEMA public TO vita_readonly;
GRANT USAGE, SELECT ON ALL SEQUENCES IN SCHEMA public TO vita_readonly;
SQL

# 7. Verifiche di integrita': tabelle, alembic_version, righe chiave, trigger, funzioni, permessi
CHECK_OUT="$(docker exec -i "$DRILL_CONTAINER" psql -U drill_admin -d vita_restore_check -At -F '|' -v ON_ERROR_STOP=1 <<'SQL'
SELECT
  (SELECT count(*) FROM pg_class c JOIN pg_namespace n ON n.oid=c.relnamespace WHERE n.nspname='public' AND c.relkind IN ('r','p')),
  (SELECT version_num FROM public.alembic_version LIMIT 1),
  (SELECT count(*) FROM public.users),
  (SELECT count(*) FROM public.shopping_products),
  (SELECT count(*) FROM public.tmdb_series),
  (SELECT count(*) FROM public.tv_user_episode_logs),
  (SELECT count(*) FROM pg_trigger t JOIN pg_class c ON c.oid=t.tgrelid JOIN pg_namespace n ON n.oid=c.relnamespace WHERE n.nspname='public' AND NOT t.tgisinternal),
  (SELECT count(*) FROM pg_proc p JOIN pg_namespace n ON n.oid=p.pronamespace WHERE n.nspname='public'),
  (SELECT count(*) FROM pg_indexes WHERE schemaname='public'),
  (SELECT count(*) FROM pg_class c JOIN pg_namespace n ON n.oid=c.relnamespace WHERE n.nspname='public' AND c.relkind='S');
SQL
)" || fail_drill "Query di verifica post-ripristino fallita" "$DUMP_BASE"

IFS='|' read -r TBL_CNT ALEMBIC_REV USR_CNT PROD_CNT SER_CNT EPLOG_CNT TRG_CNT FN_CNT IDX_CNT SEQ_CNT <<< "$CHECK_OUT"
echo "  → Tabelle=$TBL_CNT | Alembic=$ALEMBIC_REV | Utenti=$USR_CNT | Prodotti=$PROD_CNT | Serie=$SER_CNT | LogEp=$EPLOG_CNT"
echo "  → Trigger=$TRG_CNT | Funzioni=$FN_CNT | Indici=$IDX_CNT | Sequenze=$SEQ_CNT"

if [ "${TBL_CNT:-0}" -lt 60 ] || [ -z "${ALEMBIC_REV:-}" ] || [ "${USR_CNT:-0}" -lt 1 ] || [ "${TRG_CNT:-0}" -lt 10 ]; then
    fail_drill "Conteggi anomali dopo ripristino: tabelle=$TBL_CNT, alembic=$ALEMBIC_REV, utenti=$USR_CNT, trigger=$TRG_CNT" "$DUMP_BASE"
fi

# 8. Verifica reale permessi ruoli: vita_readonly (SELECT OK, scrittura negata) e vita_app (RW OK con ROLLBACK)
if ! docker exec -e PGPASSWORD=dummy_drill_ro "$DRILL_CONTAINER" \
    psql -U vita_readonly -d vita_restore_check -At -c "SELECT count(*) FROM public.users;" >/dev/null 2>&1; then
    fail_drill "Ruolo vita_readonly non riesce a leggere public.users dopo il ripristino" "$DUMP_BASE"
fi
if docker exec -e PGPASSWORD=dummy_drill_ro "$DRILL_CONTAINER" \
    psql -U vita_readonly -d vita_restore_check -c "DELETE FROM public.config WHERE false;" >/dev/null 2>&1; then
    fail_drill "Ruolo vita_readonly ha permessi di scrittura imprevisti!" "$DUMP_BASE"
fi
if ! docker exec -e PGPASSWORD=dummy_drill_app "$DRILL_CONTAINER" \
    psql -U vita_app -d vita_restore_check -v ON_ERROR_STOP=1 -c "BEGIN; UPDATE public.users SET username = username WHERE id = (SELECT id FROM public.users LIMIT 1); ROLLBACK;" >/dev/null 2>&1; then
    fail_drill "Ruolo vita_app non riesce a eseguire transazioni RW dopo il ripristino" "$DUMP_BASE"
fi

SUMMARY="tables=$TBL_CNT alembic=$ALEMBIC_REV users=$USR_CNT products=$PROD_CNT series=$SER_CNT ep_logs=$EPLOG_CNT triggers=$TRG_CNT functions=$FN_CNT indexes=$IDX_CNT sequences=$SEQ_CNT"
record_drill_status "ok" "$DUMP_BASE" "$SUMMARY"

echo ""
echo "==========================================================="
echo " ✅ TUTTO OK — Backup '$DUMP_BASE' ripristinabile e integro!"
echo " ($SUMMARY)"
echo "==========================================================="
exit 0
