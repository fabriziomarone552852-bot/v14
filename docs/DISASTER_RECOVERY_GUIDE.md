# 🆘 Il server è morto: come riparto da zero (Guida Disaster Recovery)

Questa guida spiega **passo dopo passo**, senza bisogno di ricordare nulla a memoria, come rimettere in piedi **Vita** in qualsiasi emergenza:
- se hai cancellato dati per sbaglio,
- se si è rotto solo il database o solo il container dell'app su Proxmox,
- **se è morto tutto il server Proxmox (e perfino il NAS QNAP)**,
- **anche partendo da un computer nuovo qualsiasi (Windows, Linux o Mac), SENZA Proxmox e SENZA NAS**.

---

## 🧰 0. Prima di iniziare: cosa ti serve in mano

Per ripartire da zero ti bastano **3 cose**:
1. **Il tuo Gestore di Password** (dove hai salvato la voce *"Vita — Disaster Recovery"*):
   - la **chiave privata `age`** (una sola riga che inizia con `AGE-SECRET-KEY-1...`);
   - come seconda rete di sicurezza, la copia dei segreti di `/opt/vita/.env` (`SECRET_KEY`, password DB, chiavi API) e del file `firebase-service-account.json`.
2. **Accesso a Google Drive** (cartella `Vita-Backups-Encrypted/`, che contiene i backup cifrati `.age`) **oppure** al **NAS QNAP** (`//192.168.11.20/VitaBackups/`).
3. **Il codice dell'app** (dal tuo account GitHub oppure dalla cartella locale sul PC).

> 🔒 **Regola d'oro**: non copiare mai la chiave privata `age` dentro chat, email, Git o cartelle condivise. Usala solo in un file temporaneo sul computer su cui fai il ripristino ed elimina quel file temporaneo appena finito.

---

## 🧭 1. Scegli il tuo caso

| Cosa è successo? | Vai al capitolo |
| :--- | :--- |
| Ho cancellato dati per sbaglio, ma Proxmox funziona | **Scenario A** (solo ripristino database) |
| Si è rotto solo PostgreSQL (`192.168.11.15`) | **Scenario B** (nuovo PostgreSQL + ripristino) |
| Si è rotto solo l'LXC dell'app (`192.168.11.14`) | **Scenario C** (nuovo LXC App + segreti + uploads) |
| **È morto TUTTO (Proxmox + eventualmente NAS)** e vuoi ripartire su un **nuovo Proxmox** | **Capitolo 2 → Scenario B → Scenario C** |
| **È morto TUTTO** e vuoi far ripartire subito Vita su un **computer nuovo (Windows/Linux/Mac) SENZA Proxmox né NAS** | **Capitolo 2 → Scenario D (PC nuovo autonomo)** |

---

## 🔓 2. Come scaricare e decifrare i backup da Google Drive (passo comune)

Se il backup non è già in chiaro in locale o sul NAS (file `.dump`), prendi gli ultimi file cifrati da Google Drive nella cartella **`Vita-Backups-Encrypted/`**:
- Da `daily/` (o `weekly/` / `monthly/`): l'ultimo **`vita_db_*.dump.age`** (tutto il database completo).
- Da `uploads/weekly/` (o `uploads/monthly/`): l'ultimo **`vita_uploads_*.tar.gz.age`** (tutte le immagini e gli allegati).
- Da `config/`: l'ultimo **`vita_config_*.tar.gz.age`** (contiene `/opt/vita/.env`, `firebase-service-account.json`, `docker-compose.proxmox.yml` e `crontab.txt`).

### Passo 2.1 — Installa `age` (1 minuto)
- **Su Windows (PowerShell)**:
  ```powershell
  winget install FiloSottile.age
  ```
  *(Oppure scarica lo zip ufficiale da `https://github.com/FiloSottile/age/releases` ed estrai `age.exe`).*
- **Su Linux / Debian / Ubuntu / Proxmox**:
  ```bash
  sudo apt-get update && sudo apt-get install -y age
  ```
- **Su macOS**:
  ```bash
  brew install age
  ```

### Passo 2.2 — Decifra i file con la tua chiave privata dal Gestore di Password
1. Crea una cartella temporanea di lavoro (es. `C:\vita_recovery` su Windows oppure `/tmp/vita_recovery` su Linux) e mettici dentro i file `.age` scaricati da Google Drive.
2. Apri il tuo Gestore di Password, copia la riga `AGE-SECRET-KEY-1...` e salvala temporaneamente in un file `chiave_privata.txt` dentro quella cartella (su Linux imposta `chmod 600 chiave_privata.txt`).
3. Lancia questi 3 comandi:

**Su Linux / macOS:**
```bash
cd /tmp/vita_recovery
age -d -i chiave_privata.txt -o database.dump vita_db_*.dump.age
age -d -i chiave_privata.txt -o uploads.tar.gz vita_uploads_*.tar.gz.age
age -d -i chiave_privata.txt -o config.tar.gz vita_config_*.tar.gz.age
mkdir -p config_estratta && tar -xzf config.tar.gz -C config_estratta
tar -xzf uploads.tar.gz
```

**Su Windows (PowerShell):**
```powershell
cd C:\vita_recovery
$dbAge  = (Get-ChildItem vita_db_*.dump.age | Sort-Object LastWriteTime -Descending | Select-Object -First 1).Name
$upAge  = (Get-ChildItem vita_uploads_*.tar.gz.age | Sort-Object LastWriteTime -Descending | Select-Object -First 1).Name
$cfgAge = (Get-ChildItem vita_config_*.tar.gz.age | Sort-Object LastWriteTime -Descending | Select-Object -First 1).Name

age -d -i chiave_privata.txt -o database.dump $dbAge
age -d -i chiave_privata.txt -o uploads.tar.gz $upAge
age -d -i chiave_privata.txt -o config.tar.gz $cfgAge

New-Item -ItemType Directory -Force config_estratta | Out-Null
tar -xzf config.tar.gz -C config_estratta
tar -xzf uploads.tar.gz
```

**Cosa devi vedere se è andato bene**:
- Nessun errore di decifratura.
- Nella cartella compaiono `database.dump` (diversi MB), la cartella `uploads/` con i tuoi file, e `config_estratta/` con `vita.env` e `firebase-service-account.json`.
- **Subito dopo la decifratura, cancella `chiave_privata.txt`** (su Windows: `Remove-Item chiave_privata.txt`; su Linux: `rm -f chiave_privata.txt`).

---

## 🖥️ Scenario D — Ripartire su un COMPUTER NUOVO (senza Proxmox e senza NAS)

Questo è lo scenario più estremo: casa senza Proxmox e senza NAS, hai solo un computer nuovo (Windows, Linux o Mac) con internet. In circa **15 minuti** hai Vita di nuovo accesa con tutti i tuoi dati!

### Passo D.1 — Installa gli strumenti base sul computer nuovo
1. Installa **Docker Desktop** (Windows/Mac) oppure **Docker Engine + Compose** (Linux) e avvialo.
2. Installa **Git** e scarica il codice di Vita:
   ```bash
   git clone <URL_DEL_TUO_REPO_GITHUB> vita
   cd vita
   ```
3. Copia nella cartella `vita/` i file decifrati al Capitolo 2:
   - `database.dump` → `vita/recovery/database.dump`
   - `uploads/` → `vita/uploads/`
   - `config_estratta/vita.env` → `vita/recovery/vita.env`
   - `config_estratta/firebase-service-account.json` → `vita/recovery/firebase-service-account.json`

### Passo D.2 — Compila le immagini e avvia PostgreSQL 17 locale in Docker
1. Compila le due immagini locali e crea la rete Docker dell'app (5–8 minuti la prima volta):
   ```bash
   docker build -f Dockerfile.backend -t vxame14_backend:latest .
   docker build -f frontend/Dockerfile.frontend -t vxame14_frontend:latest ./frontend
   VITA_ENV_FILE="$(pwd)/recovery/vita.env" \
   VITA_FIREBASE_FILE="$(pwd)/recovery/firebase-service-account.json" \
   docker compose -f docker-compose.proxmox.yml up --no-start
   ```
   *(Su PowerShell Windows imposta prima `$env:VITA_ENV_FILE="$PWD\recovery\vita.env"` e `$env:VITA_FIREBASE_FILE="$PWD\recovery\firebase-service-account.json"`, poi lancia `docker compose -f docker-compose.proxmox.yml up --no-start`.)*

2. Avvia PostgreSQL 17 dentro la rete `vita_net` appena creata:
   ```bash
   docker volume create vita_pg_data
   docker run -d --name vita_pg17 --network vita_net \
     -e POSTGRES_USER=PostGre \
     -e POSTGRES_PASSWORD=CHANGE_ME_ADMIN_PASSWORD \
     -e POSTGRES_DB=postgres \
     -v vita_pg_data:/var/lib/postgresql/data \
     -v "$(pwd)/recovery/database.dump:/backup/database.dump:ro" \
     --restart unless-stopped \
     postgres:17-alpine
   ```
   *(Su PowerShell Windows sostituisci `$(pwd)` con `${PWD}` e i `\` di fine riga con il backtick `` ` ``).*

3. Attendi 5 secondi, poi crea i ruoli `vita_app` e `vita_readonly` e il database `"family-smart"` (sostituendo `CHANGE_ME_APP_PASSWORD` e `CHANGE_ME_RO_PASSWORD` con due nuove password scelte da te — la stessa `CHANGE_ME_APP_PASSWORD` andrà in `DATABASE_URL` al passo D.3):
   ```bash
   docker exec -i vita_pg17 psql -U PostGre -d postgres -v ON_ERROR_STOP=1 <<'SQL'
   CREATE ROLE vita_app LOGIN PASSWORD 'CHANGE_ME_APP_PASSWORD';
   CREATE ROLE vita_readonly LOGIN PASSWORD 'CHANGE_ME_RO_PASSWORD';
   ALTER ROLE vita_readonly SET default_transaction_read_only = on;
   CREATE DATABASE "family-smart" OWNER vita_app ENCODING 'UTF8';
   REVOKE CONNECT, TEMPORARY ON DATABASE "family-smart" FROM PUBLIC;
   GRANT CONNECT, TEMPORARY ON DATABASE "family-smart" TO vita_app;
   GRANT CONNECT ON DATABASE "family-smart" TO vita_readonly;
   SQL

   docker exec -i vita_pg17 psql -U PostGre -d "family-smart" -v ON_ERROR_STOP=1 <<'SQL'
   ALTER SCHEMA public OWNER TO vita_app;
   GRANT USAGE ON SCHEMA public TO vita_readonly;
   ALTER DEFAULT PRIVILEGES FOR ROLE vita_app IN SCHEMA public GRANT SELECT ON TABLES TO vita_readonly;
   ALTER DEFAULT PRIVILEGES FOR ROLE vita_app IN SCHEMA public GRANT USAGE, SELECT ON SEQUENCES TO vita_readonly;
   SQL
   ```

4. Ripristina l'intero database dal dump:
   ```bash
   (
     export PGPASSWORD='CHANGE_ME_APP_PASSWORD'
     docker exec -e PGPASSWORD vita_pg17 \
       pg_restore --clean --if-exists --no-owner --no-privileges --role=vita_app --exit-on-error \
       -U vita_app -d "family-smart" /backup/database.dump
   )

   docker exec -i vita_pg17 psql -U PostGre -d "family-smart" -v ON_ERROR_STOP=1 -c \
     "GRANT USAGE ON SCHEMA public TO vita_readonly; GRANT SELECT ON ALL TABLES IN SCHEMA public TO vita_readonly; GRANT USAGE, SELECT ON ALL SEQUENCES IN SCHEMA public TO vita_readonly;"
   ```
   *(Su PowerShell Windows: `$env:PGPASSWORD='CHANGE_ME_APP_PASSWORD'; docker exec -e PGPASSWORD vita_pg17 pg_restore --clean --if-exists --no-owner --no-privileges --role=vita_app --exit-on-error -U vita_app -d family-smart /backup/database.dump; Remove-Item Env:PGPASSWORD`.)*

   **Cosa devi vedere**: il comando termina senza errori (`exit code 0`). Verifica veloce:
   ```bash
   docker exec vita_pg17 psql -U PostGre -d "family-smart" -c "SELECT count(*) AS utenti FROM users; SELECT version_num FROM alembic_version;"
   ```
   Devi vedere tutti i tuoi utenti e l'ultima revisione Alembic.

### Passo D.3 — Aggiorna `DATABASE_URL` e avvia Backend + Frontend
1. Apri `recovery/vita.env` con un editor di testo e cambia **solo la riga `DATABASE_URL`** puntandola al container `vita_pg17` appena creato (lascia **`SECRET_KEY` IDENTICA** all'originale, altrimenti le Time Capsules non si decifrano!):
   ```env
   DATABASE_URL='postgresql+psycopg://vita_app:CHANGE_ME_APP_PASSWORD@vita_pg17:5432/family-smart?client_encoding=utf8'
   ```
2. Avvia l'app puntando ai file in `recovery/`:
   ```bash
   VITA_ENV_FILE="$(pwd)/recovery/vita.env" \
   VITA_FIREBASE_FILE="$(pwd)/recovery/firebase-service-account.json" \
   docker compose -f docker-compose.proxmox.yml up -d
   ```
   *(Su PowerShell Windows imposta prima `$env:VITA_ENV_FILE="$PWD\recovery\vita.env"` e `$env:VITA_FIREBASE_FILE="$PWD\recovery\firebase-service-account.json"` e poi lancia `docker compose -f docker-compose.proxmox.yml up -d`).*

### Passo D.4 — Verifica finale
1. Apri il browser su **`http://localhost:8181`** (oppure verifica `curl http://localhost:8000/health` → deve rispondere `{"status":"ok","database":"ok"}`).
2. Fai login con il tuo account e controlla **Agenda**, **Spesa**, **Serie TV** (prova a spuntare e togliere la spunta a un episodio) e **Film**.
3. *(Se vuoi usarlo anche dal telefono)*: installa **Tailscale** sul nuovo computer, rinomina la vecchia macchina su `login.tailscale.com` in `smartagenda-old` e la nuova in `smartagenda`, poi espone la porta `8181` (come in `docs/MIGRAZIONE_PROXMOX.md`).

---

## 🛠️ Scenario A — Ripristino del solo database su Proxmox (server vivo)

Usalo se hai cancellato dati per sbaglio e vuoi tornare al backup di stanotte (`backup_vita_*.dump` già presente in `/opt/docker-apps/vita/backups/daily/`).

1. **Ferma il backend** sull'LXC App (`192.168.11.14`) per evitare scritture durante il ripristino:
   ```bash
   cd /opt/docker-apps/vita
   docker stop vita_backend
   ```
2. **Fai un dump di sicurezza dello stato attuale** prima di sovrascrivere (non si sa mai!):
   ```bash
   (
     set -a; source /opt/vita/.env; set +a
     export PG_URI="${DATABASE_URL/postgresql+psycopg:\/\//postgresql://}"
     docker run --rm --network host -e PG_URI -v /opt/docker-apps/vita/backups:/bkp postgres:17-alpine \
       sh -c 'pg_dump --format=custom --compress=6 --no-password --dbname="$PG_URI" --file="/bkp/conserva_prima_del_ripristino.dump"'
   )
   ```
3. **Ripristina il `.dump` scelto** (sostituendo `<FILE.dump>` con il nome del file in `backups/daily/`):
   ```bash
   (
     set -a; source /opt/vita/.env; set +a
     export PG_URI="${DATABASE_URL/postgresql+psycopg:\/\//postgresql://}"
     docker run --rm --network host -e PG_URI -v /opt/docker-apps/vita/backups/daily:/bkp:ro postgres:17-alpine \
       sh -c 'pg_restore --clean --if-exists --no-owner --exit-on-error --dbname="$PG_URI" "/bkp/<FILE.dump>"'
   )
   ```
4. **Riavvia backend e frontend** e verifica `/health`:
   ```bash
   docker compose -f docker-compose.proxmox.yml up -d --force-recreate backend frontend
   curl -fsS http://127.0.0.1:8000/health
   ```
   **Cosa devi vedere**: `{"status":"ok","database":"ok"}` e i tuoi dati ripristinati nell'app.

---

## 🗄️ Scenario B & C — Ricostruzione su un nuovo Proxmox

1. **LXC PostgreSQL 17 (`192.168.11.15`)** (*Scenario B*):
   - Installa PostgreSQL 17, abilita ascolto sulla LAN (`listen_addresses = '*'`, `pg_hba.conf` verso `192.168.11.14/32`), crea i ruoli `vita_app` e `vita_readonly` e `"family-smart"` con gli stessi comandi SQL del **Passo D.2** (usando la password di `DATABASE_URL` in `config_estratta/vita.env`), poi esegui `pg_restore` da `database.dump`.
2. **LXC App (`192.168.11.14`)** (*Scenario C*):
   - Installa Docker, `smbclient`, `age`, `rclone`, `postgresql-client-17` (opzionale).
   - Crea `/opt/vita` (`chmod 700`) e copia `vita.env` → `/opt/vita/.env` (`chmod 600`), `firebase-service-account.json` → `/opt/vita/firebase-service-account.json` (`chmod 600`) e la chiave pubblica `backup.age.pub` → `/opt/vita/backup.age.pub` (`chmod 600`).
   - Copia il codice/tar in `/opt/docker-apps/vita/`, ripristina `uploads/` in `/opt/docker-apps/vita/uploads/`, lancia `bash deploy_proxmox.sh`, e ripristina il `crontab` da `config_estratta/crontab.txt`.
   - Riconfigura `rclone` (`drive.file`) per i futuri backup off-site.

---

## 🧪 Appendice 1 — Come verificare il PRIMO backup vero di produzione (in un container temporaneo, senza toccare la produzione)

Dopo aver lanciato il primo backup notturno (o manuale `bash /opt/docker-apps/vita/auto_backup.sh daily`) sull'LXC App (`192.168.11.14`), puoi verificarlo da zero in due modi senza toccare `family-smart`:

### Verifica rapida automatica (`verify_backup_restore.sh`)
```bash
cd /opt/docker-apps/vita
bash verify_backup_restore.sh
```
**Output atteso**:
`✅ TUTTO OK — Backup 'backup_vita_....dump' ripristinabile e integro!`

### Confronto 1:1 completo contro la produzione (in sola lettura)
Per confrontare riga per riga (e hash del contenuto, sequenze, indici, vincoli, trigger, funzioni e permessi) il primo `.dump` di produzione contro `family-smart` senza modificare nulla:
```bash
cd /opt/docker-apps/vita
DUMP_FILE="$(ls -1t /opt/docker-apps/vita/backups/daily/backup_vita_*.dump | head -n 1)"

# 1. Avvia un PG17 temporaneo sulla porta locale 55432 (solo localhost)
docker run -d --rm --name vita_prod_verify_pg17 -p 127.0.0.1:55432:5432 \
  -e POSTGRES_USER=verify_admin -e POSTGRES_PASSWORD=dummy_verify_admin -e POSTGRES_DB=postgres \
  -v "$DUMP_FILE:/backup/prod.dump:ro" postgres:17-alpine
sleep 4

# 2. Crea ruoli e DB vuoto + ripristina il dump
docker exec -i vita_prod_verify_pg17 psql -U verify_admin -d postgres -v ON_ERROR_STOP=1 <<'SQL'
CREATE ROLE vita_app LOGIN PASSWORD 'dummy_verify_app';
CREATE ROLE vita_readonly LOGIN PASSWORD 'dummy_verify_ro';
ALTER ROLE vita_readonly SET default_transaction_read_only = on;
CREATE DATABASE family_smart_verify OWNER vita_app ENCODING 'UTF8';
REVOKE CONNECT, TEMPORARY ON DATABASE family_smart_verify FROM PUBLIC;
GRANT CONNECT, TEMPORARY ON DATABASE family_smart_verify TO vita_app;
GRANT CONNECT ON DATABASE family_smart_verify TO vita_readonly;
SQL

docker exec -i vita_prod_verify_pg17 psql -U verify_admin -d family_smart_verify -v ON_ERROR_STOP=1 <<'SQL'
ALTER SCHEMA public OWNER TO vita_app;
GRANT USAGE ON SCHEMA public TO vita_readonly;
ALTER DEFAULT PRIVILEGES FOR ROLE vita_app IN SCHEMA public GRANT SELECT ON TABLES TO vita_readonly;
ALTER DEFAULT PRIVILEGES FOR ROLE vita_app IN SCHEMA public GRANT USAGE, SELECT ON SEQUENCES TO vita_readonly;
SQL

docker exec -e PGPASSWORD=dummy_verify_app vita_prod_verify_pg17 \
  pg_restore --clean --if-exists --no-owner --no-privileges --role=vita_app --exit-on-error \
  -U vita_app -d family_smart_verify /backup/prod.dump

docker exec -i vita_prod_verify_pg17 psql -U verify_admin -d family_smart_verify -v ON_ERROR_STOP=1 -c \
  "GRANT USAGE ON SCHEMA public TO vita_readonly; GRANT SELECT ON ALL TABLES IN SCHEMA public TO vita_readonly; GRANT USAGE, SELECT ON ALL SEQUENCES IN SCHEMA public TO vita_readonly;"

# 3. Confronto 1:1 in SOLA LETTURA contro family-smart (zero password in CLI)
(
  export SOURCE_DB_URL="$(python3 /opt/docker-apps/vita/scripts/backup_ops_helper.py read-env --file /opt/vita/.env --key DATABASE_URL)"
  export RESTORED_DB_URL="postgresql+psycopg://verify_admin:dummy_verify_admin@127.0.0.1:55432/family_smart_verify"
  docker run --rm --network host --add-host PostGreSqlFG:192.168.11.15 -e SOURCE_DB_URL -e RESTORED_DB_URL \
    vxame14_backend:latest python -m backend.scripts.verify_restore_parity
)

# 4. Distrugge il container temporaneo
docker rm -f vita_prod_verify_pg17
```
**Output atteso**: `TUTTO OK — PARITÀ 1:1 VERIFICATA` (su tutte le 62 tabelle, righe, hash contenuto, sequenze, indici, vincoli, trigger, funzioni e permessi).

---

## 🗓️ Appendice 2 — Controllo semestrale della chiave (5 minuti dal PC)

Una volta ogni 6 mesi, fai questa piccola prova dal tuo PC:
1. Scarica da Google Drive (`Vita-Backups-Encrypted/daily/`) l'ultimo `vita_db_*.dump.age`.
2. Decifralo con la chiave privata salvata nel tuo gestore password (`age -d -i chiave.txt -o prova.dump vita_db_*.dump.age`).
3. Verifica che sia un dump valido (con Docker: `docker run --rm -v "${PWD}:/bkp:ro" postgres:17-alpine pg_restore --list /bkp/prova.dump | head -n 20`).
4. Cancella subito `chiave.txt` e `prova.dump`. Se ha funzionato, hai la certezza matematica che la tua chiave di emergenza funziona davvero.
