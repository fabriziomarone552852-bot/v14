#!/bin/bash
# ==========================================================================
#  Vita (VxAme14) - Script di Deploy Zero-Downtime su Server Proxmox
#  Posizione suggerita: /opt/docker-apps/vita/deploy_proxmox.sh (o /opt/vita/)
#
#  Uso: bash deploy_proxmox.sh
#  Flusso sicuro (v15.9.10.1+):
#    [1/5] Verifica prerequisiti, file .tar, docker-compose.proxmox.yml e cartelle
#    [2/5] Salvataggio immagini correnti con tag :previous e caricamento nuovi .tar
#    [3/5] Pre-flight DB & Migrazione Alembic in container one-shot (--migrate-only)
#          PRIMA di spegnere il vecchio vita_backend (se fallisce: zero disservizio!)
#    [4/5] Aggiornamento servizi con docker compose up -d --remove-orphans
#    [5/5] Health check HTTP su http://127.0.0.1:8000/docs
#  Per tornare subito alla versione precedente: bash rollback_proxmox.sh
# ==========================================================================

set -euo pipefail

DEPLOY_DIR="$(cd "$(dirname "$0")" && pwd)"
BACKEND_TAR="$DEPLOY_DIR/vxame14_backend.tar"
FRONTEND_TAR="$DEPLOY_DIR/vxame14_frontend.tar"
COMPOSE_FILE="$DEPLOY_DIR/docker-compose.proxmox.yml"
UPLOADS_DIR="$DEPLOY_DIR/uploads"
BACKUPS_DIR="$DEPLOY_DIR/backups"

echo "==========================================================="
echo " 🚀 Deployment Vita (VxAme14) su Proxmox"
echo " Host: $(hostname) ($(hostname -I | awk '{print $1}'))"
echo " Data: $(date '+%Y-%m-%d %H:%M:%S')"
echo "==========================================================="

# ------------------------------------------------------------------
# [1/5] Verifica prerequisiti
# ------------------------------------------------------------------
echo ""
echo "[1/5] Verifica prerequisiti..."
command -v docker >/dev/null 2>&1 || { echo "❌ Docker non trovato!"; exit 1; }
docker compose version >/dev/null 2>&1 || { echo "❌ Docker Compose plugin non trovato!"; exit 1; }

if [ ! -f "$COMPOSE_FILE" ]; then
    echo "❌ File Compose non trovato: $COMPOSE_FILE"
    exit 1
fi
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
echo "✅ Prerequisiti OK — cartelle uploads e backups pronte"

# ------------------------------------------------------------------
# [2/5] Backup tag :previous e caricamento nuove immagini Docker
# ------------------------------------------------------------------
echo ""
echo "[2/5] Salvataggio immagini attuali (:previous) e caricamento nuove immagini..."
PREV_BACKEND_IMAGE="$(docker image inspect -f '{{.Id}}' vxame14_backend:latest 2>/dev/null || true)"
PREV_FRONTEND_IMAGE="$(docker image inspect -f '{{.Id}}' vxame14_frontend:latest 2>/dev/null || true)"
OLD_PREV_BACKEND="$(docker image inspect -f '{{.Id}}' vxame14_backend:previous 2>/dev/null || true)"
OLD_PREV_FRONTEND="$(docker image inspect -f '{{.Id}}' vxame14_frontend:previous 2>/dev/null || true)"

if [ -n "$PREV_BACKEND_IMAGE" ]; then
    docker tag "$PREV_BACKEND_IMAGE" vxame14_backend:previous
    echo "  → Salvato vxame14_backend:previous ($PREV_BACKEND_IMAGE)"
fi
if [ -n "$PREV_FRONTEND_IMAGE" ]; then
    docker tag "$PREV_FRONTEND_IMAGE" vxame14_frontend:previous
    echo "  → Salvato vxame14_frontend:previous ($PREV_FRONTEND_IMAGE)"
fi

echo "  → Caricamento nuovo Backend..."
docker load -i "$BACKEND_TAR"
echo "  → Caricamento nuovo Frontend..."
docker load -i "$FRONTEND_TAR"

# Se viene ricaricato lo stesso identico .tar, preserva il vero :previous precedente
NEW_BACKEND_IMAGE="$(docker image inspect -f '{{.Id}}' vxame14_backend:latest 2>/dev/null || true)"
NEW_FRONTEND_IMAGE="$(docker image inspect -f '{{.Id}}' vxame14_frontend:latest 2>/dev/null || true)"
if [ -n "$OLD_PREV_BACKEND" ] && [ "$NEW_BACKEND_IMAGE" = "$PREV_BACKEND_IMAGE" ]; then
    docker tag "$OLD_PREV_BACKEND" vxame14_backend:previous
fi
if [ -n "$OLD_PREV_FRONTEND" ] && [ "$NEW_FRONTEND_IMAGE" = "$PREV_FRONTEND_IMAGE" ]; then
    docker tag "$OLD_PREV_FRONTEND" vxame14_frontend:previous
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
    echo "❌ [ERRORE PRE-FLIGHT / ALEMBIC] Migrazione fallita!"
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
# [5/5] Health check HTTP su /docs
# ------------------------------------------------------------------
echo ""
echo "[5/5] Verifica salute backend (http://127.0.0.1:8000/docs)..."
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
    echo "   Ultimi log di vita_backend:"
    docker logs --tail 60 vita_backend || true
    echo "   Per tornare subito alla versione precedente: bash rollback_proxmox.sh"
    exit 1
fi
echo "✅ Backend operativo e raggiungibile (HTTP 200 su /docs)"

# ------------------------------------------------------------------
# Riepilogo finale
# ------------------------------------------------------------------
echo ""
echo "==========================================================="
echo " ✅ Deployment completato!"
echo ""
echo " 🌐 Web App:   http://192.168.11.14:8181"
echo " 📚 API Docs:  http://192.168.11.14:8000/docs"
echo " 🔒 Tailscale: http://smartagenda.tailf3b58c.ts.net:8181"
echo " ⏪ Rollback:  bash rollback_proxmox.sh"
echo ""
docker compose -f "$COMPOSE_FILE" ps
echo "==========================================================="
