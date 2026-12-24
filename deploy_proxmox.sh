#!/bin/bash
# ==========================================================================
#  Vita (VxAme14) - Script di Deploy Zero-Downtime su Server Proxmox
#  Posizione: /opt/docker-apps/vita/deploy_proxmox.sh
#
#  Uso: bash deploy_proxmox.sh
#  Flusso sicuro (v15.9.14+):
#    [1/5] Verifica spazio libero (>= 3 GB), /opt/vita/.env (600),
#          /opt/vita/firebase-service-account.json (600), file .tar e Compose
#    [2/5] Caricamento nuovi .tar e salvataggio immagini precedenti con tag :previous
#    [3/5] Pre-flight DB & Migrazione Alembic in container one-shot (--migrate-only)
#          PRIMA di spegnere il vecchio vita_backend (se fallisce: zero disservizio!)
#    [4/5] Aggiornamento servizi con docker compose up -d --remove-orphans
#    [5/5] Health check HTTP su http://127.0.0.1:8000/health + pulizia sicura (docker image prune -f)
#          e riepilogo spazio disco residuo (df -h /)
#  Per tornare subito alla versione precedente: bash rollback_proxmox.sh
# ==========================================================================

set -euo pipefail

DEPLOY_DIR="$(cd "$(dirname "$0")" && pwd)"
BACKEND_TAR="$DEPLOY_DIR/vxame14_backend.tar"
FRONTEND_TAR="$DEPLOY_DIR/vxame14_frontend.tar"
COMPOSE_FILE="$DEPLOY_DIR/docker-compose.proxmox.yml"
UPLOADS_DIR="$DEPLOY_DIR/uploads"
BACKUPS_DIR="$DEPLOY_DIR/backups"
ENV_SECRET_FILE="${VITA_ENV_FILE:-/opt/vita/.env}"
FIREBASE_SECRET_FILE="${VITA_FIREBASE_FILE:-/opt/vita/firebase-service-account.json}"

# Soglia minima di sicurezza: 3,00 GiB (3.145.728 blocchi da 1 KiB)
MIN_FREE_KB="${MIN_FREE_KB:-3145728}"
ROOT_CHECK_PATH="${ROOT_CHECK_PATH:-/}"
DOCKER_CHECK_PATH="${DOCKER_CHECK_PATH:-/var/lib/docker}"

check_min_free_space() {
    local label="$1"
    local raw_path="$2"
    local target_path="$raw_path"

    while [ ! -e "$target_path" ] && [ "$target_path" != "/" ]; do
        target_path="$(dirname "$target_path")"
    done

    local avail_kb
    avail_kb="$(df -Pk "$target_path" 2>/dev/null | awk 'NR==2 {print $4}')"
    if [[ ! "$avail_kb" =~ ^[0-9]+$ ]]; then
        echo "❌ Impossibile leggere lo spazio disco disponibile su $label ($target_path)."
        exit 1
    fi

    local avail_gb min_gb
    avail_gb="$(awk -v kb="$avail_kb" 'BEGIN {printf "%.2f", kb / 1048576}')"
    min_gb="$(awk -v kb="$MIN_FREE_KB" 'BEGIN {printf "%.2f", kb / 1048576}')"

    if [ "$avail_kb" -lt "$MIN_FREE_KB" ]; then
        echo ""
        echo "❌ [SPAZIO DISCO INSUFFICIENTE] Spazio libero sotto ${min_gb} GB su ${label} (${target_path}): disponibili solo ${avail_gb} GB."
        echo "   Deploy interrotto PRIMA di toccare file, immagini o container: l'app attuale resta attiva."
        echo ""
        echo "   Stato attuale del disco:"
        df -h "$ROOT_CHECK_PATH" "$target_path" 2>/dev/null | awk 'NR==1 || !seen[$0]++' || true
        echo ""
        echo "   👉 Comando di pulizia SICURO da eseguire ora per rimuovere solo le vecchie immagini senza nome:"
        echo "      docker system df"
        echo "      docker image prune -f"
        echo ""
        echo "   ⚠️ NON usare MAI 'docker image prune -a' o 'docker system prune -a':"
        echo "      le immagini vxame14_backend e vxame14_frontend con tag :latest e :previous devono restare sempre!"
        exit 1
    fi

    echo "  → Spazio libero su ${label} (${target_path}): ${avail_gb} GB (minimo richiesto: ${min_gb} GB)"
}

check_secret_file_600() {
    local file_path="$1"
    local label="$2"

    if [ ! -f "$file_path" ]; then
        echo "❌ [SEGRETI MANCANTI] File non trovato (o non regolare): $file_path ($label)"
        echo "   Creare prima /opt/vita/.env e /opt/vita/firebase-service-account.json con:"
        echo "     python3 $DEPLOY_DIR/init_proxmox_env_v15_9_14.py"
        exit 1
    fi
    if [ ! -s "$file_path" ]; then
        echo "❌ [SEGRETI VUOTI] Il file $file_path ($label) è vuoto!"
        exit 1
    fi

    local perms
    perms="$(stat -c '%a' "$file_path" 2>/dev/null || true)"
    if [ "$perms" != "600" ]; then
        echo "❌ [PERMESSI NON SICURI] $file_path ha permessi '$perms' invece di '600'!"
        echo "   Correggere subito con: chmod 600 '$file_path' && chown root:root '$file_path'"
        exit 1
    fi
    echo "  → Segreto verificato ($label): $file_path (chmod 600)"
}

check_required_env_keys() {
    local file_path="$1"
    local key
    for key in DATABASE_URL SECRET_KEY; do
        if ! grep -Eq "^${key}=.+" "$file_path"; then
            echo "❌ [CONFIG INCOMPLETA] Chiave obbligatoria '$key' mancante o vuota in $file_path!"
            exit 1
        fi
        if grep -Eq "^${key}=.*CHANGE_ME" "$file_path"; then
            echo "❌ [PLACEHOLDER RILEVATO] La chiave '$key' in $file_path contiene ancora il valore finto CHANGE_ME!"
            exit 1
        fi
    done
}

echo "==========================================================="
echo " 🚀 Deployment Vita (VxAme14) su Proxmox"
echo " Host: $(hostname) ($(hostname -I | awk '{print $1}'))"
echo " Data: $(date '+%Y-%m-%d %H:%M:%S')"
echo "==========================================================="

# ------------------------------------------------------------------
# [1/5] Verifica spazio disco, segreti /opt/vita e prerequisiti
# ------------------------------------------------------------------
echo ""
echo "[1/5] Verifica spazio disco libero, segreti /opt/vita e prerequisiti..."
check_min_free_space "/" "$ROOT_CHECK_PATH"
check_min_free_space "/var/lib/docker" "$DOCKER_CHECK_PATH"

command -v docker >/dev/null 2>&1 || { echo "❌ Docker non trovato!"; exit 1; }
docker compose version >/dev/null 2>&1 || { echo "❌ Docker Compose plugin non trovato!"; exit 1; }

if [ ! -f "$COMPOSE_FILE" ]; then
    echo "❌ File Compose non trovato: $COMPOSE_FILE"
    exit 1
fi
check_secret_file_600 "$ENV_SECRET_FILE" "Variabili segrete ambiente"
check_required_env_keys "$ENV_SECRET_FILE"
check_secret_file_600 "$FIREBASE_SECRET_FILE" "Credenziali Firebase FCM"

if [ ! -f "$BACKEND_TAR" ]; then
    echo "❌ File non trovato: $BACKEND_TAR"
    echo "   Eseguire prima 'deploy_build_pc.ps1' o 'build_all.ps1' dal PC Windows."
    exit 1
fi
if [ ! -f "$FRONTEND_TAR" ]; then
    echo "❌ File non trovato: $FRONTEND_TAR"
    exit 1
fi

mkdir -p "$UPLOADS_DIR"
mkdir -p "$BACKUPS_DIR/database" "$BACKUPS_DIR/daily" "$BACKUPS_DIR/weekly"
chmod +x "$DEPLOY_DIR/auto_backup.sh" "$DEPLOY_DIR/rollback_proxmox.sh" 2>/dev/null || true
echo "✅ Prerequisiti e segreti OK — cartelle uploads e backups pronte"

# ------------------------------------------------------------------
# [2/5] Caricamento nuove immagini Docker e salvataggio tag :previous
# ------------------------------------------------------------------
echo ""
echo "[2/5] Caricamento nuove immagini e aggiornamento tag :previous..."
PREV_BACKEND_IMAGE="$(docker image inspect -f '{{.Id}}' vxame14_backend:latest 2>/dev/null || true)"
PREV_FRONTEND_IMAGE="$(docker image inspect -f '{{.Id}}' vxame14_frontend:latest 2>/dev/null || true)"
OLD_PREV_BACKEND="$(docker image inspect -f '{{.Id}}' vxame14_backend:previous 2>/dev/null || true)"
OLD_PREV_FRONTEND="$(docker image inspect -f '{{.Id}}' vxame14_frontend:previous 2>/dev/null || true)"

restore_latest_on_load_error() {
    echo "❌ [ERRORE CARICAMENTO IMMAGINI] Caricamento .tar fallito! Ripristino tag :latest precedenti..."
    if [ -n "$PREV_BACKEND_IMAGE" ]; then
        docker tag "$PREV_BACKEND_IMAGE" vxame14_backend:latest 2>/dev/null || true
    fi
    if [ -n "$PREV_FRONTEND_IMAGE" ]; then
        docker tag "$PREV_FRONTEND_IMAGE" vxame14_frontend:latest 2>/dev/null || true
    fi
    exit 1
}

echo "  → Caricamento nuovo Backend..."
docker load -i "$BACKEND_TAR" || restore_latest_on_load_error
echo "  → Caricamento nuovo Frontend..."
docker load -i "$FRONTEND_TAR" || restore_latest_on_load_error

NEW_BACKEND_IMAGE="$(docker image inspect -f '{{.Id}}' vxame14_backend:latest 2>/dev/null || true)"
NEW_FRONTEND_IMAGE="$(docker image inspect -f '{{.Id}}' vxame14_frontend:latest 2>/dev/null || true)"

if [ -n "$PREV_BACKEND_IMAGE" ] && [ "$NEW_BACKEND_IMAGE" != "$PREV_BACKEND_IMAGE" ]; then
    docker tag "$PREV_BACKEND_IMAGE" vxame14_backend:previous
    echo "  → Salvato vxame14_backend:previous ($PREV_BACKEND_IMAGE)"
fi
if [ -n "$PREV_FRONTEND_IMAGE" ] && [ "$NEW_FRONTEND_IMAGE" != "$PREV_FRONTEND_IMAGE" ]; then
    docker tag "$PREV_FRONTEND_IMAGE" vxame14_frontend:previous
    echo "  → Salvato vxame14_frontend:previous ($PREV_FRONTEND_IMAGE)"
fi
echo "✅ Immagini caricate"

# ------------------------------------------------------------------
# [3/5] Pre-flight DB & Migrazione Alembic (vecchio backend ancora attivo)
# ------------------------------------------------------------------
echo ""
echo "[3/5] Pre-flight DB & migrazione Alembic (--migrate-only, vecchio container attivo)..."
cd "$DEPLOY_DIR"

if docker compose -f "$COMPOSE_FILE" run --rm --no-deps backend \
    python -m backend.scripts.container_entrypoint --migrate-only; then
    echo "✅ Connettività PostgreSQL e allineamento schema Alembic completati"
else
    echo "❌ [ERRORE PRE-FLIGHT / ALEMBIC] Migrazione o autenticazione DB fallita!"
    echo "   Il container 'vita_backend' precedente NON è stato spento e continua a servire gli utenti."
    if [ -n "$PREV_BACKEND_IMAGE" ]; then
        docker tag "$PREV_BACKEND_IMAGE" vxame14_backend:latest 2>/dev/null || true
        echo "   Tag vxame14_backend:latest ripristinato all'immagine precedente."
    fi
    if [ -n "$PREV_FRONTEND_IMAGE" ]; then
        docker tag "$PREV_FRONTEND_IMAGE" vxame14_frontend:latest 2>/dev/null || true
        echo "   Tag vxame14_frontend:latest ripristinato all'immagine precedente."
    fi
    if [ -n "$OLD_PREV_BACKEND" ]; then
        docker tag "$OLD_PREV_BACKEND" vxame14_backend:previous 2>/dev/null || true
    fi
    if [ -n "$OLD_PREV_FRONTEND" ]; then
        docker tag "$OLD_PREV_FRONTEND" vxame14_frontend:previous 2>/dev/null || true
    fi
    exit 1
fi

# ------------------------------------------------------------------
# [4/5] Aggiornamento e riavvio container con Docker Compose
# ------------------------------------------------------------------
echo ""
echo "[4/5] Aggiornamento servizi con Docker Compose..."
docker compose -f "$COMPOSE_FILE" up -d --remove-orphans
echo "✅ Container aggiornati e avviati"

# ------------------------------------------------------------------
# [5/5] Health check HTTP su /health
# ------------------------------------------------------------------
echo ""
echo "[5/5] Verifica salute backend (http://127.0.0.1:8000/health)..."
HEALTH_OK=0
for attempt in $(seq 1 20); do
    if command -v curl >/dev/null 2>&1; then
        if curl -fsS http://127.0.0.1:8000/health >/dev/null 2>&1; then
            HEALTH_OK=1
            break
        fi
    else
        if docker exec vita_backend curl -fsS http://127.0.0.1:8000/health >/dev/null 2>&1; then
            HEALTH_OK=1
            break
        fi
    fi
    sleep 1
done

if [ "$HEALTH_OK" -ne 1 ]; then
    echo "❌ [ERRORE HEALTHCHECK] Il backend non risponde su http://127.0.0.1:8000/health dopo 20s!"
    echo "   Ultimi log di vita_backend:"
    docker logs --tail 60 vita_backend || true
    echo "   Per tornare subito alla versione precedente: bash rollback_proxmox.sh"
    exit 1
fi
echo "✅ Backend operativo e connesso al DB (HTTP 200 su /health)"

# ------------------------------------------------------------------
# Pulizia automatica post-deploy delle sole immagini senza nome (<none>)
# IMPORTANTE: MAI usare -a / --all! I tag :latest e :previous devono restare sempre.
# ------------------------------------------------------------------
echo ""
echo "🧹 Pulizia immagini Docker vecchie senza tag (docker image prune -f)..."
docker image prune -f || echo "⚠️ Pulizia immagini non riuscita (deploy comunque operativo)."

# ------------------------------------------------------------------
# Riepilogo finale e spazio disco residuo
# ------------------------------------------------------------------
echo ""
echo "==========================================================="
echo " ✅ Deployment completato!"
echo ""
echo " 🌐 Web App:     http://192.168.11.14:8181"
echo " 🩺 Healthcheck: http://127.0.0.1:8000/health"
echo " 🔒 Tailscale:   http://smartagenda.tailf3b58c.ts.net:8181"
echo " ⏪ Rollback:    bash rollback_proxmox.sh"
echo ""
docker compose -f "$COMPOSE_FILE" ps
echo ""
echo "💾 Spazio libero rimasto su /:"
df -h /
echo "==========================================================="
