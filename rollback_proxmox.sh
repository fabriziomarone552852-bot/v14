#!/bin/bash
# ==========================================================================
#  Vita (VxAme14) - Rollback Rapido alla Versione Precedente su Proxmox
#  Posizione suggerita: /opt/docker-apps/vita/rollback_proxmox.sh (o /opt/vita/)
#
#  Uso: bash rollback_proxmox.sh
#  Ripristina le immagini vxame14_backend:previous e vxame14_frontend:previous
#  come :latest e riavvia i container senza toccare il database (il backend
#  precedente si avvia in modalita' [BOOT][COMPAT] sulle migrazioni additive).
# ==========================================================================

set -euo pipefail

DEPLOY_DIR="$(cd "$(dirname "$0")" && pwd)"
COMPOSE_FILE="$DEPLOY_DIR/docker-compose.proxmox.yml"

echo "==========================================================="
echo " ⏪ Rollback Vita (VxAme14) alla Versione Precedente"
echo " Host: $(hostname) ($(hostname -I | awk '{print $1}'))"
echo " Data: $(date '+%Y-%m-%d %H:%M:%S')"
echo "==========================================================="

# ------------------------------------------------------------------
# [1/4] Verifica prerequisiti e presenza tag :previous
# ------------------------------------------------------------------
echo ""
echo "[1/4] Verifica immagini :previous disponibili..."
command -v docker >/dev/null 2>&1 || { echo "❌ Docker non trovato!"; exit 1; }
docker compose version >/dev/null 2>&1 || { echo "❌ Docker Compose plugin non trovato!"; exit 1; }

if [ ! -f "$COMPOSE_FILE" ]; then
    echo "❌ File Compose non trovato: $COMPOSE_FILE"
    exit 1
fi
if ! docker image inspect vxame14_backend:previous >/dev/null 2>&1; then
    echo "❌ Immagine 'vxame14_backend:previous' non trovata! Nessun backup :previous disponibile."
    exit 1
fi
if ! docker image inspect vxame14_frontend:previous >/dev/null 2>&1; then
    echo "❌ Immagine 'vxame14_frontend:previous' non trovata! Nessun backup :previous disponibile."
    exit 1
fi
echo "✅ Immagini vxame14_backend:previous e vxame14_frontend:previous presenti"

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
# [4/4] Health check HTTP su /docs
# ------------------------------------------------------------------
echo ""
echo "[4/4] Verifica salute backend (http://127.0.0.1:8000/docs)..."
HEALTH_OK=0
for attempt in $(seq 1 20); do
    if command -v curl >/dev/null 2>&1; then
        if curl -fsS http://127.0.0.1:8000/docs >/dev/null 2>&1; then
            HEALTH_OK=1
            break
        fi
    else
        if docker exec vita_backend curl -fsS http://127.0.0.1:8000/docs >/dev/null 2>&1; then
            HEALTH_OK=1
            break
        fi
    fi
    sleep 1
done

if [ "$HEALTH_OK" -ne 1 ]; then
    echo "❌ [ERRORE HEALTHCHECK] Il backend non risponde su http://127.0.0.1:8000/docs dopo 20s!"
    docker logs --tail 60 vita_backend || true
    exit 1
fi
echo "✅ Rollback completato: backend precedente operativo (HTTP 200 su /docs)"

echo ""
docker compose -f "$COMPOSE_FILE" ps
echo "==========================================================="
