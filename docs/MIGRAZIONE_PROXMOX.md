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

## 🛡️ 8. Strategia & Pianificazione Backup Automatici (Proxmox + NAS QNAP + Google Drive Cifrato)

Per garantire la massima sicurezza dei dati (strategia **3-2-1 cifrata**, `INFRA-011` / `v15.9.17.1`), l'infrastruttura include `auto_backup.sh` (affiancato da `scripts/backup_ops_helper.py` e `scripts/backup_remote_sync.py`) e il controllo mensile `verify_backup_restore.sh`:
- **Doppio formato completo**: ogni esecuzione crea sia **`pg_dump --format=custom`** (`.dump`, 100% del database: tutte le 62 tabelle inclusa `alembic_version`, 250 indici, 10 trigger, 10 funzioni e 55 sequenze, verificato subito con `pg_restore --list`) sia **`.json.gz`** (tutte le 62 tabelle/colonne in transazione `REPEATABLE READ`) + impronte **`.sha256`**.
- **Conservazione (Locale + NAS QNAP + Google Drive)**:
  - **`daily`**: **14** copie (solo DB);
  - **`weekly`**: **8** copie (DB + `uploads/` + bundle cifrato `.age` con `/opt/vita/.env`, Firebase, `docker-compose.proxmox.yml`, `crontab`);
  - **`monthly`**: **12** copie (DB + `uploads/` + bundle segreti cifrato `.age`).
- **Sicurezza, permessi & guardia rotazione**:
  - `umask 077`, cartelle `chmod 700`, file `chmod 600`.
  - La rotazione elimina i vecchi file **solo dopo** verifica integrità e controllo dimensione (`>= 50%` del backup buono precedente), **senza mai toccare** file manuali/storici come `pre_v15_9_*.dump` o `conserva_*`.
  - NAS QNAP (`smbclient`, utente dedicato `vita_backup`) e Google Drive (`rclone` con client OAuth dedicato `scope=drive.file`, eliminazioni **solo nel Cestino** `--drive-use-trash=true`, archivi cifrati con **`age`** a sola chiave pubblica `/opt/vita/backup.age.pub`, chiave privata MAI sul server) operano in modo **indipendente**: se fallisce uno, l'altro prosegue.
- **Avvisi & Controllo Mensile**:
  - Notifica permanente `SYSTEM_ALERT` + Push Android su fallimento di qualsiasi fase e **watchdog `> 48 ore`** nel backend (`09:00 Europe/Rome`) + ping opzionale `BACKUP_HEALTHCHECK_URL`.
  - `verify_backup_restore.sh` ripristina ogni mese l'ultimo `.dump` in un container `postgres:17-alpine` effimero isolato (`--network none`) verificando tabelle, righe, trigger, funzioni e permessi `vita_app`/`vita_readonly`.
  - Per la ripartenza da zero (anche su un computer nuovo senza Proxmox né NAS), fare riferimento a **[`docs/DISASTER_RECOVERY_GUIDE.md`](file:///c:/Users/Fabrizio/Desktop/app/smart/v14/docs/DISASTER_RECOVERY_GUIDE.md)**.

### Configurazione su `crontab` dell'LXC Proxmox (`192.168.11.14` — server in **UTC**)

> ⏰ **Verifica fuso orario**: l'LXC lavora in **UTC**, mentre il controllo notturno Serie TV (`series_progress_jobs.py`) gira alle **`04:15 Europe/Rome`** (`03:15 UTC` d'inverno CET / `02:15 UTC` d'estate CEST). Gli orari sotto garantiscono **zero sovrapposizioni** sia con ora solare sia con ora legale:

| Attività | `cron` (UTC) | Ora italiana (Inverno CET / Estate CEST) |
| :--- | :--- | :--- |
| Backup giornaliero (`14` copie) | `30 0 * * *` (`00:30 UTC`) | **`01:30`** inverno / **`02:30`** estate |
| Backup settimanale + `uploads` + segreti (`8` copie) | `0 1 * * 0` (`01:00 UTC` dom) | **`02:00`** inverno / **`03:00`** estate |
| Backup mensile + `uploads` + segreti (`12` copie) | `30 1 1 * *` (`01:30 UTC` 1° mese) | **`02:30`** inverno / **`03:30`** estate |
| Controllo Serie TV *(automatico nel backend)* | *`04:15 Europe/Rome`* | **`04:15`** tutto l'anno (`03:15`/`02:15 UTC`) |
| Controllo mensile ripristino PG17 isolato | `0 4 2 * *` (`04:00 UTC` 2 mese) | **`05:00`** inverno / **`06:00`** estate |

```bash
crontab -e
```
```cron
# Backup Giornaliero Vita (00:30 UTC = 01:30 inverno / 02:30 estate, 14 copie)
30 0 * * * /opt/docker-apps/vita/auto_backup.sh daily >> /var/log/vita_backup.log 2>&1

# Backup Settimanale Vita + uploads + bundle segreti cifrato (dom 01:00 UTC = 02:00/03:00, 8 copie)
0 1 * * 0 /opt/docker-apps/vita/auto_backup.sh weekly >> /var/log/vita_backup.log 2>&1

# Backup Mensile Vita + uploads + bundle segreti cifrato (1° mese 01:30 UTC = 02:30/03:30, 12 copie)
30 1 1 * * /opt/docker-apps/vita/auto_backup.sh monthly >> /var/log/vita_backup.log 2>&1

# Controllo automatico mensile di ripristinabilita' su PG17 isolato (2 del mese 04:00 UTC = 05:00/06:00)
0 4 2 * * /opt/docker-apps/vita/verify_backup_restore.sh >> /var/log/vita_restore_drill.log 2>&1
```
