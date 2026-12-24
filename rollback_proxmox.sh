#!/bin/bash
# ==========================================================================
#  Vita (VxAme14) - Rollback Rapido alla Versione Precedente su Proxmox
#  Posizione: /opt/docker-apps/vita/rollback_proxmox.sh
#
#  Uso: bash rollback_proxmox.sh
#  Ripristina le immagini vxame14_backend:previous e vxame14_frontend:previous
#  come :latest e riavvia i container senza toccare il database (il backend
#  precedente si avvia in modalita' [BOOT][COMPAT] sulle migrazioni additive
#  e continua a leggere /opt/vita/.env).
#  Retrocompatibile con immagini pre-v15.9.14 (fallback da /health a /system/version).
# ==========================================================================

set -euo pipefail

DEPLOY_DIR="$(cd "$(dirname "$0")" && pwd)"
COMPOSE_FILE="$DEPLOY_DIR/docker-compose.proxmox.yml"
ENV_SECRET_FILE="${VITA_ENV_FILE:-/opt/vita/.env}"
FIREBASE_SECRET_FILE="${VITA_FIREBASE_FILE:-/opt/vita/firebase-service-account.json}"

check_secret_file_600() {
    local file_path="$1"
    local label="$2"
    if [ ! -f "$file_path" ] || [ ! -s "$file_path" ]; then
        echo "❌ [SEGRETI MANCANTI] File non trovato o vuoto: $file_path ($label)"
        exit 1
    fi
    local perms
    perms="$(stat -c '%a' "$file_path" 2>/dev/null || true)"
    if [ "$perms" != "600" ]; then
        echo "❌ [PERMESSI NON SICURI] $file_path ha permessi '$perms' invece di '600'!"
        exit 1
    fi
}

probe_backend_health() {
    # Prova prima /health (v15.9.14+); se risponde 404 (immagine precedente es. v15.9.13.2),
    # accetta /system/version (200 OK).
    local code
    if command -v curl >/dev/null 2>&1; then
        code="$(curl -s -o /dev/null -w '%{http_code}' http://127.0.0.1:8000/health 2>/dev/null || echo '000')"
        if [ "$code" = "200" ]; then
            echo "/health"
            return 0
        fi
        if [ "$code" = "404" ]; then
            if curl -fsS http://127.0.0.1:8000/system/version >/dev/null 2>&1; then
                echo "/system/version (compat pre-v15.9.14)"
                return 0
            fi
        fi
    else
        code="$(docker exec vita_backend curl -s -o /dev/null -w '%{http_code}' http://127.0.0.1:8000/health 2>/dev/null || echo '000')"
        if [ "$code" = "200" ]; then
            echo "/health"
            return 0
        fi
        if [ "$code" = "404" ]; then
            if docker exec vita_backend curl -fsS http://127.0.0.1:8000/system/version >/dev/null 2>&1; then
                echo "/system/version (compat pre-v15.9.14)"
                return 0
            fi
        fi
    fi
    return 1
}

echo "==========================================================="
echo " ⏪ Rollback Vita (VxAme14) alla Versione Precedente"
echo " Host: $(hostname) ($(hostname -I | awk '{print $1}'))"
echo " Data: $(date '+%Y-%m-%d %H:%M:%S')"
echo "==========================================================="

# ------------------------------------------------------------------
# [1/4] Verifica prerequisiti, segreti /opt/vita e presenza tag :previous
# ------------------------------------------------------------------
echo ""
echo "[1/4] Verifica segreti /opt/vita e immagini :previous disponibili..."
command -v docker >/dev/null 2>&1 || { echo "❌ Docker non trovato!"; exit 1; }
docker compose version >/dev/null 2>&1 || { echo "❌ Docker Compose plugin non trovato!"; exit 1; }

if [ ! -f "$COMPOSE_FILE" ]; then
    echo "❌ File Compose non trovato: $COMPOSE_FILE"
    exit 1
fi
if grep -q "/opt/vita/.env" "$COMPOSE_FILE" 2>/dev/null; then
    check_secret_file_600 "$ENV_SECRET_FILE" "Variabili segrete ambiente"
fi
if grep -q "firebase-service-account.json" "$COMPOSE_FILE" 2>/dev/null && grep -q "/opt/vita/" "$COMPOSE_FILE" 2>/dev/null; then
    check_secret_file_600 "$FIREBASE_SECRET_FILE" "Credenziali Firebase FCM"
fi
if ! docker image inspect vxame14_backend:previous >/dev/null 2>&1; then
    echo "❌ Immagine 'vxame14_backend:previous' non trovata! Nessun backup :previous disponibile."
    exit 1
fi
if ! docker image inspect vxame14_frontend:previous >/dev/null 2>&1; then
    echo "❌ Immagine 'vxame14_frontend:previous' non trovata! Nessun backup :previous disponibile."
    exit 1
fi
echo "✅ Segreti e immagini vxame14_backend:previous / vxame14_frontend:previous presenti"

# ------------------------------------------------------------------
# [2/4] Ripristino tag :previous -> :latest
# ------------------------------------------------------------------
echo ""
echo "[2/4] Ripristino tag :previous come :latest..."
docker tag vxame14_backend:previous vxame14_backend:latest
docker tag vxame14_frontend:previous vxame14_frontend:latest
echo "✅ Tag :latest ripristinati alla versione precedente"

# ------------------------------------------------------------------
# [3/4] Riavvio container (nessuna modifica al database)
# ------------------------------------------------------------------
echo ""
echo "[3/4] Riavvio container con Docker Compose (database invariato, modalita' [BOOT][COMPAT])..."
cd "$DEPLOY_DIR"
docker compose -f "$COMPOSE_FILE" up -d --remove-orphans
echo "✅ Container riavviati sulla versione precedente"

# ------------------------------------------------------------------
# [4/4] Health check HTTP su /health (o /system/version per immagini pre-v15.9.14)
# ------------------------------------------------------------------
echo ""
echo "[4/4] Verifica salute backend..."
HEALTH_OK=0
HEALTH_ENDPOINT=""
for attempt in $(seq 1 20); do
    if HEALTH_ENDPOINT="$(probe_backend_health)"; then
        HEALTH_OK=1
        break
    fi
    sleep 1
done

if [ "$HEALTH_OK" -ne 1 ]; then
    echo "❌ [ERRORE HEALTHCHECK] Il backend non risponde dopo 20s!"
    docker logs --tail 60 vita_backend || true
    exit 1
fi
echo "✅ Rollback completato: backend precedente operativo (HTTP 200 su ${HEALTH_ENDPOINT})"

echo ""
docker compose -f "$COMPOSE_FILE" ps
echo "==========================================================="
