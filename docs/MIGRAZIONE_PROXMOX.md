# 🚀 Infrastruttura Vita su Proxmox (Migrazione Completata)

Questo documento traccia l'architettura attiva di **Vita** su **Proxmox** (migrazione dal NAS QNAP completata a **Novembre 2026**), lo storico della procedura di cutover eseguita e la configurazione dei backup automatici.

---

## ✅ Stato Attuale: Proxmox Operativo in Produzione

1. **Ambiente di Produzione Attivo**: Il nuovo **server Proxmox** (`192.168.11.19`) è il server di produzione primario operativo per Web e App Android (via Tailscale `smartagenda.tailf3b58c.ts.net`):
   - LXC App Python / Docker: `192.168.11.14:8181` (`http://192.168.11.14:8181`) — legge tutti i segreti da **`/opt/vita/.env`** (`chmod 600`) e monta in sola lettura **`/opt/vita/firebase-service-account.json`** (`chmod 600`); `/health` è attivo per i controlli di deploy, mentre `/docs`, `/redoc` e `/openapi.json` sono chiusi in produzione (`APP_ENV=prod`).
   - LXC PostgreSQL 17: `192.168.11.15:5432` — ospita `"family-smart"` (produzione: utente applicativo non-superuser **`vita_app`** proprietario dello schema `public`, utente diagnostico **`vita_readonly`** con `default_transaction_read_only = on`, e account solo-DBA **`"PostGre"`** con password separata; ruolo inutilizzato `postgre` minuscolo in `NOLOGIN`) e `"test-smart"` (ambiente di test isolato, proprietario esclusivo **`vita_test`** non-superuser). Su tutti i database è attivo **`REVOKE CONNECT, TEMPORARY ON DATABASE ... FROM PUBLIC`**: i ruoli non possono attraversare i confini del proprio database, nessuna migrazione Alembic può usare istruzioni riservate a `SUPERUSER` (es. `CREATE EXTENSION`), e ogni futuro ruolo dovrà ricevere un **`GRANT CONNECT`** esplicito.
   - LXC Tailscale Gateway: `192.168.11.16` (con inoltro porte `8181`/`8000` verso `192.168.11.14`)
2. **Ruolo NAS QNAP (`192.168.11.20`)**: Vecchio server dismesso dalla produzione e mantenuto come nodo di **replica esterna per i backup automatici** (strategia 3-2-1).

---

## 🚀 Deploy Ordinario Aggiornamenti & Passi Post-Deploy sui Dati

Per ogni rilascio ordinario sull'LXC App (`192.168.11.14`), dopo aver copiato i nuovi `vxame14_backend.tar` e `vxame14_frontend.tar` in `/opt/docker-apps/vita`:
```bash
cd /opt/docker-apps/vita
bash deploy_proxmox.sh
```

### 💾 Gestione Spazio Disco LXC (17 GB), Pulizia Immagini & Comando di Emergenza
Il disco rootfs dell'LXC applicativo (`192.168.11.14`, LXC 103) ha una capienza di **17 GB**. Per evitare errori `"disk quota exceeded"` durante `docker load`, `deploy_proxmox.sh` applica tre protezioni automatiche:
1. ** Guardia iniziale (`[1/5]`, soglia 3,00 GB)**: prima di toccare cartelle, tag o container, controlla lo spazio libero sia su `/` sia su `/var/lib/docker`. Se uno dei due ha **meno di 3,00 GB liberi**, lo script si ferma immediatamente lasciando attiva l'app corrente.
2. **Pulizia automatica sicura post-deploy**: solo **dopo** un deploy riuscito (`HTTP 200` su `/health`), esegue **`docker image prune -f`** per rimuovere unicamente le vecchie immagini `<none>` senza tag (generate dai cicli precedenti), mantenendo sempre intatte le 4 immagini taggate `vxame14_backend:latest`, `vxame14_backend:previous`, `vxame14_frontend:latest` e `vxame14_frontend:previous`.
3. **Riepilogo spazio residuo**: a fine deploy stampa sempre **`df -h /`**.

> 🚨 **Comando di Emergenza in caso di Disco Pieno (`< 3 GB` liberi o errore `scp` / `disk quota exceeded`)**:  
> Collegarsi via PuTTY all'LXC App (`192.168.11.14`) ed eseguire:
> ```bash
> df -h / /var/lib/docker
> docker system df
> docker image prune -f
> docker images vxame14_*
> df -h /
> ```
> ⚠️ **NON eseguire MAI `docker image prune -a` né `docker system prune -a`**: l'opzione `-a` cancellerebbe anche `vxame14_backend:previous` e `vxame14_frontend:previous`, rendendo impossibile il rollback rapido con `rollback_proxmox.sh`.

> ⚠️ **Regola Operativa — Script sui Dati Post-Deploy (`DOPO IL DEPLOY — PASSI OBBLIGATORI`)**:  
> `deploy_proxmox.sh` carica le nuove immagini Docker ed esegue automaticamente le sole migrazioni schema di Alembic (`alembic upgrade head`), ma **non esegue da solo eventuali script sui dati** (pulizie, backfill, ricalcoli).  
> Quando una versione richiede operazioni sui dati dopo il deploy, il messaggio **`"PRONTO PER LA BUILD"`** riporta sempre una sezione ben visibile **`"DOPO IL DEPLOY — PASSI OBBLIGATORI"`** contenente:
> 1. I **comandi esatti da eseguire in PuTTY** sull'LXC App (`192.168.11.14`) e **cosa devono stampare** a ogni passo;
> 2. Uno **script finale di verifica in sola lettura** (es. `docker exec vita_backend python -m backend.scripts.verify_...`) che conferma con **`"TUTTO OK"`** (oppure segnala cosa manca) che tutti i passi post-deploy sono stati completati.

### Esempio storico: Backfill Una Tantum post-deploy `v15.9.11` (`user_series_progress`)
Subito dopo il deploy della `v15.9.11` (in PuTTY sull'LXC App `192.168.11.14`, oppure cliccando **"⚡ Popola / Verifica Ora"** nel riquadro **"Progressi Serie TV"** in *Admin → Diagnostica & System Health*):
```bash
docker exec vita_backend python -m backend.scripts.backfill_series_progress
```
Output atteso (`< 1 s`):
```text
[Backfill Progressi Serie TV] Avvio controllo e popolamento completo...
[Backfill Progressi Serie TV] Completato in 0.XX s | Utenti: N | Serie controllate/popolate: ... | Discrepanze corrette: ... | Orfani rimossi: ...
[Backfill Progressi Serie TV] OK (esito registrato in series_progress_check_runs).
```

---

## ⏪ Rollback Rapido alla Versione Precedente (`rollback_proxmox.sh`)

Ogni esecuzione di `deploy_proxmox.sh` salva automaticamente i container in uso sotto i tag `vxame14_backend:previous` e `vxame14_frontend:previous` prima di caricare i nuovi `.tar`.  
Per tornare subito alla versione precedente dall'LXC App (`192.168.11.14`), spostarsi nella cartella dell'app (`/opt/docker-apps/vita`) ed eseguire `bash rollback_proxmox.sh`.  
Lo script ripristina `:previous` come `:latest`, riavvia i container continuando a usare `/opt/vita/.env` e verifica `/health` (con fallback automatico su `/system/version` se l'immagine `:previous` è antecedente alla `v15.9.14`) senza toccare il database (il backend precedente si avvia automaticamente in modalità `[BOOT][COMPAT]`).

---

## 🌟 Storico Procedura di Cutover (Riferimento)

Al momento stabilito per la messa in servizio definitiva (orario notturno a minimo disservizio):

### 1. Build Congiunta e Allineata su PC Windows (`build_all.ps1`)
Dal PC Windows, eseguire la build totale congiunta che unifica sia i container Docker per il server sia il nuovo pacchetto APK per gli smartphone, incrementando e allineando la versione in tutto l'ecosistema:
```powershell
powershell -ExecutionPolicy Bypass -File .\build_all.ps1
```
* Genera: `vxame14_backend.tar` e `vxame14_frontend.tar`.
* Genera: `apk/vita-vX.Y.Z.apk`.

### 2. Caricamento APK Mobile su Google Drive
Caricare il nuovo file `apk/vita-vX.Y.Z.apk` nella cartella condivisa Google Drive:
`https://drive.google.com/drive/folders/1UrahhXpwuU4xPXjF1aT83LflnhIeEkPz?usp=sharing`  
*(Gli utenti riceveranno il popup in-app per scaricare l'aggiornamento appena apriranno l'app).*

### 3. Trasferimento dei Nuovi `.tar` su Proxmox
Dal PC Windows:
```powershell
scp vxame14_backend.tar root@192.168.11.14:/opt/docker-apps/vita/
scp vxame14_frontend.tar root@192.168.11.14:/opt/docker-apps/vita/
```

### 4. Congelamento del QNAP (Inizio Fermo Macchina ~2-3 min)
Dal terminale del NAS QNAP:
```bash
docker stop backend vxame14_frontend
```

### 5. Sincronizzazione Dati Finale & Aggiornamento Container su Proxmox
Dal terminale dell'LXC Python (`192.168.11.14`):
```bash
cd /opt/docker-apps/vita

# Sincronizza l'ultimo dump DB, il delta uploads e allinea Alembic
bash cutover_sync_finale.sh

# Ricarica i nuovi container compilati al punto 1
bash deploy_proxmox.sh
```

### 6. Switch Hostname su Console Tailscale & Port Forwarding LXC
1. Nel browser su **https://login.tailscale.com/admin/machines**:
   - Ridenominare il vecchio nodo QNAP da `smartagenda` a `smartagenda-old`.
   - Ridenominare il nuovo nodo LXC da `tailproxfg` a `smartagenda`.
2. **Configurazione Port Forwarding sul container Tailscale (`192.168.11.16`)**:
   L'APK mobile include al suo interno un micro-nodo Tailscale autonomo (`tsnet`) che invia il traffico a `smartagenda.tailf3b58c.ts.net:8181`. Poiché il nodo Tailscale Proxmox risiede su `192.168.11.16` mentre le app risiedono su `192.168.11.14`, sul container `192.168.11.16` è necessario inoltrare le porte verso `192.168.11.14`:
   ```bash
   apt-get update && apt-get install -y rinetd
   echo "0.0.0.0 8181 192.168.11.14 8181" >> /etc/rinetd.conf
   echo "0.0.0.0 8000 192.168.11.14 8000" >> /etc/rinetd.conf
   systemctl restart rinetd && systemctl enable rinetd
   ```
   *(Oppure nativamente via Tailscale: `tailscale serve --bg --tcp 8181 192.168.11.14:8181`)*

### 7. Fine Fermo & Verifica
* Aprire l'app mobile sullo smartphone: si collegherà automaticamente al nuovo server.
* Disattivare l'auto-restart dei vecchi container sul QNAP:
  ```bash
  docker update --restart=no backend vxame14_frontend
  ```

---

## 🛡️ 8. Strategia & Pianificazione Backup Automatici (Proxmox + NAS QNAP)

Per garantire la massima sicurezza dei dati (principio 3-2-1), l'infrastruttura include lo script automatizzato `auto_backup.sh`:
- **Backup Giornaliero (`daily`)**: eseguito ogni notte, genera il dump compresso (`.json.gz`) dell'intero DB in locale (`./backups/daily/`) e lo replica istantaneamente sul NAS QNAP (`/share/CACHEDEV1_DATA/Container/backups/vita/daily/`).
- **Backup Settimanale (`weekly`)**: eseguito ogni domenica notte, genera il dump in `./backups/weekly/`, lo replica sul NAS e sincronizza in modo incrementale anche la cartella immagini/allegati `uploads/`.
- **Politica di Retention (Max 2 copie)**: sia per il giornaliero che per il settimanale vengono conservati unicamente il backup corrente e quello precedente (FIFO), rimuovendo automaticamente i file più vecchi per non saturare lo spazio.
- **Creazione Difensiva delle Cartelle**: lo script crea preventivamente con `mkdir -p` sia le cartelle locali su Proxmox che quelle remote sul NAS prima di avviare il salvataggio o la sincronizzazione.

### Configurazione su `crontab` dell'LXC Proxmox (`192.168.11.14`):
```bash
crontab -e
```
Aggiungere le due righe seguenti:
```cron
# Backup Giornaliero Vita (ogni notte alle 03:00) + replica NAS (max 2 copie)
0 3 * * * /opt/docker-apps/vita/auto_backup.sh daily >> /var/log/vita_backup.log 2>&1

# Backup Settimanale Vita + uploads (ogni domenica alle 03:30) + replica NAS (max 2 copie)
30 3 * * 0 /opt/docker-apps/vita/auto_backup.sh weekly >> /var/log/vita_backup.log 2>&1
```
