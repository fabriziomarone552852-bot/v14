# Piano Punto B (Opzione C) — Nuovo Server PostgreSQL 17 di Test (`192.168.11.20:5433`)

> [!IMPORTANT]
> **Stato: Approvato — In attesa della creazione manuale del container su Container Station**
> - Nessuna password viene mai scritta nei file di documentazione, negli script o nella cronologia della shell (`***`).
> - La password del nuovo database di test sarà **diversa da quella di produzione** e verrà inserita manualmente dall'utente solo in `backend/.env.test` (file locale escluso da Git).
> - Per il `pg_dump` iniziale da produzione, le credenziali verranno lette **esclusivamente dalla variabile volatile di sessione `$env:PROD_READONLY_DATABASE_URL`** impostata dall'utente nel proprio terminale (mai stampata, mai loggata, mai salvata su disco; vedi anche `INFRA-005` per l'utente PostgreSQL di sola lettura).

---

## 1. Architettura: Container `postgres:17` su QNAP (`192.168.11.20:5433`)

- **Isolamento fisico totale**: CPU, RAM e dischi fisicamente separati da Proxmox (`192.168.11.14` / `192.168.11.15`), così benchmark e stress test da `100.000` episodi non possono mai rallentare l'app reale.
- **Tripla barriera contro errori di configurazione**:
  1. IP diverso dalla produzione (`192.168.11.20` vs `192.168.11.15`);
  2. Porta diversa (`5433` vs `5432`), così non tocca neanche il vecchio container `PostGre-Server` (`:5432`, copia dismessa del `5/11/2026`);
  3. **Password diversa dalla produzione** (un tentativo accidentale di connessione verso produzione con le credenziali di `.env.test` fallirà già in autenticazione PostgreSQL).
- **Parità motore SQL**: `PostgreSQL 17.x` con server encoding nativo **`UTF8`**.

---

## 2. Passi Operativi: Cosa Fai Tu a Mano vs Cosa Faccio Io

### 🛠️ Passo 1 (A MANO — Tu dall'interfaccia grafica di Container Station + `backend/.env.test`)
1. **Su QNAP → Container Station (GUI, senza usare SSH/CLI per non lasciare la password nella history)**, crea un nuovo container con questi parametri:
   - **Immagine**: `postgres:17`
   - **Nome container**: `postgres17-test`
   - **Riavvio automatico**: `unless-stopped` (o *Sempre*)
   - **Rete / Port Forwarding**: porta host **`5433`** → porta container **`5432`** (TCP)
   - **Variabili d'ambiente**:
     - `POSTGRES_USER` = `PostGre`
     - `POSTGRES_PASSWORD` = *(nuova password dedicata scelta da te, **diversa** da quella di produzione)*
     - `POSTGRES_DB` = `test-smart`
     - `POSTGRES_INITDB_ARGS` = `--encoding=UTF8 --locale=C.UTF-8`
   - **Volume persistente**: nuova cartella dedicata sul NAS (es. `/share/CACHEDEV1_DATA/Container/postgres17-test-data` → `/var/lib/postgresql/data`), separata dal vecchio `PostGre-Server`.
2. **Sul PC Windows**, aggiorna la riga `DATABASE_URL` in `backend/.env.test` (non tracciato da Git):
   ```env
   APP_ENV=test
   DATABASE_URL=postgresql+psycopg://PostGre:***@192.168.11.20:5433/test-smart?client_encoding=utf8
   ```
   *(sostituendo `***` con la password scelta al punto 1).*
3. **Per la sola sessione del terminale** in cui eseguiremo il dump iniziale da produzione (`192.168.11.15/family-smart`), imposterai tu nella finestra PowerShell:
   ```powershell
   $env:PROD_READONLY_DATABASE_URL = "postgresql://..."
   ```
   *(ideale abbinarlo all'utente PostgreSQL di sola lettura previsto da `INFRA-005`; a fine operazione la variabile viene rimossa con `Remove-Item Env:PROD_READONLY_DATABASE_URL`).*

---

### 🤖 Passo 2 (IO — Scansione Diagnostica Byte `SQL_ASCII → UTF8` in Sola Lettura)
Poiché `192.168.11.15/family-smart` usa `SQL_ASCII`, lo script legge `os.environ["PROD_READONLY_DATABASE_URL"]` (senza mai stamparne il valore né salvarlo), apre una connessione con **`SET TRANSACTION READ ONLY`** e verifica tutte le colonne `TEXT` / `VARCHAR` / `JSON` tentando `.decode("utf-8", errors="strict")`.
- Restituisce il report esatto di eventuali righe con byte non UTF-8 (`tabella`, `id`, `colonna`), utile anche per il task `INFRA-001`.

---

### 🤖 Passo 3 (IO — `pg_dump` da Produzione e Ripristino in `UTF8` su `192.168.11.20:5433/test-smart`)
1. Verifica preliminare tramite `APP_ENV=test` che la destinazione sia `192.168.11.20:5433`, `PostgreSQL 17.x`, `current_database() = 'test-smart'` e `server_encoding = 'UTF8'`.
2. Esecuzione di `pg_dump --no-owner --no-acl` in sola lettura usando client `postgres:17-alpine` (passando l'URL/password al container effimero solo via variabile d'ambiente di processo `-e PGPASSWORD` letta da `PROD_READONLY_DATABASE_URL` in memoria, mai sulla riga di comando visibile nei processi).
3. Normalizzazione encoding del dump (`SET client_encoding = 'UTF8';` + eventuale transcodifica chirurgica di singoli byte Latin-1/CP1252 rilevati al Passo 2, segnalando ogni riga convertita).
4. Ripristino in `192.168.11.20:5433/test-smart` (`ON_ERROR_STOP=1`), riallineamento sequenze, rimozione immediata del file dump temporaneo e verifica `1:1` dei conteggi tabelle e di `alembic_version`.

---

### 🤖 Passo 4 (IO — Guardie Anti-Produzione in `alembic-test.bat` e negli Script di Stress)
1. **[alembic-test.bat](file:///c:/Users/Fabrizio/Desktop/app/smart/v14/alembic-test.bat)**:
   - Mostra `Host:Port/DB` di destinazione **con password mascherata (`***`)**;
   - Rifiuta di proseguire (`exit /b 1`) se l'URL punta a `192.168.11.15`, `192.168.11.14`, `PostGreSqlFG`, `:5432` o `family-smart`.
2. **[stress_env_guard.py](file:///c:/Users/Fabrizio/Desktop/app/smart/v14/backend/scripts/stress_env_guard.py)**:
   - Rafforza `assert_test_smart_only(db)` verificando live su PostgreSQL (`SELECT current_database(), inet_server_addr(), inet_server_port()`) che:
     - `current_database() == 'test-smart'`
     - `inet_server_addr()` non sia mai `192.168.11.15` né `192.168.11.14`
     - `inet_server_port() == 5433`
3. Esecuzione di `alembic-test.bat upgrade head` per applicare la migrazione `9f10b2c4e6a8` (`v15.9.10`) sul nuovo `test-smart`.

---

### 🤖 Passo 5 (IO — Seed `stress_series` e Rimisurazione Finale `v15.9.10` sugli Utenti Reali)
1. Nel nuovo `test-smart` clonato dalla produzione saranno presenti gli **utenti reali** (es. **`dana.darc`** al posto del vecchio profilo `signora`): lo script `backend/scripts/stress_profile_and_signora.py` rileva già automaticamente `dana.darc` (o `BENCH_REAL_USER`) e il suo giorno/mese con più visioni.
2. Creazione dell'utente sintetico `stress_series` (`1.500` serie, `100.000` episodi, `80.500` visioni con `tmdb_id >= 900.000.000`):
   ```powershell
   $env:APP_ENV = "test"
   python -m backend.scripts.stress_seed_series
   ```
3. `VACUUM ANALYZE` e riesecuzione delle tabelle di benchmark `v15.9.10` (`dana.darc` + `stress_series`) su PostgreSQL 17.
