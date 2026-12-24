# Piano `v15.9.14` — Sicurezza del Server, Segreti Fuori da Git, Ruoli PostgreSQL & `/health`

**Data**: 23 Dicembre 2026  
**Versione target**: `15.9.14` (nessuna migrazione schema Alembic)  
**Commit di partenza**: `v15.9.13.2`  
**Voci Backlog coperte**: `INFRA-003`, `INFRA-005`, `INFRA-006`, `INFRA-007`  
**Stato**: ✅ **APPROVATO & IMPLEMENTATO** (Decisioni confermate: Opzione 3A `vita_app` non-superuser + prova 7/7 superata su `test-smart`; rotazione password DB e `NAS_PASSWORD`; `vita_readonly` + `ALTER ROLE postgre NOLOGIN`; `/health` + chiusura `/docs` in `prod`; `firebase-service-account.json` in `/opt/vita/` `chmod 600` `:ro` ed escluso da `.dockerignore`; build solo-server `deploy_build_pc.ps1` con `apkVersion` invariata senza popup APK).

---

## 🎯 Obiettivi e Vincoli Inviolabili

1. **Zero segreti in Git e nelle immagini Docker** (`INFRA-003`, `INFRA-006`): spostare tutte le password, chiavi API e token da `docker-compose.proxmox.yml` e dagli altri script tracciati in un unico file **`/opt/vita/.env`** (`chmod 600`, `chown root:root`) sull'LXC App (`192.168.11.14`), lasciando nel repository solo `.env.example` con valori fittizi ed escludendo tutti i `.env*` da `.dockerignore`.
2. **`SECRET_KEY` identica al 100%**: spostarla senza modificarne neppure un carattere (firma tutti i JWT attivi e deriva via `HKDF-SHA256` la chiave Fernet `enc:v1:` delle Capsule Temporali).
3. **Rotazione password DB e principio del minimo privilegio su PostgreSQL 17 (`192.168.11.15`)**: separare l'utente usato dall'applicazione dal superuser amministrativo `"PostGre"`, mantenendo intatto e isolato il database di test (`"test-smart"`, utente `vita_test` con password separata).
4. **Utente di sola lettura `vita_readonly` (`INFRA-005`)**: dedicato a `pg_dump` e verifiche diagnostiche su `"family-smart"`, con `GRANT CONNECT` esplicito e blocco scritture a livello motore PostgreSQL, più verifica del ruolo inutilizzato `postgre` (minuscolo).
5. **Endpoint `GET /health` e chiusura `/docs` in produzione (`INFRA-007`)**: controllo di salute dedicato senza esporre Swagger/OpenAPI in `APP_ENV=prod`, con `rollback_proxmox.sh` retrocompatibile anche verso `v15.9.13.2`.
6. **Mai password in chiaro**: né nel piano, né nei log, né negli argomenti CLI (`ps aux`), né nella cronologia di `bash` o PowerShell (sempre `***`, `getpass`, `read -r -s` e `umask 077`).
7. **Divieto assoluto di toccare i vecchi database sul NAS QNAP (`192.168.11.20:5432`)** (`INFRA-002`).

---

## 1. Password e Segreti Fuori da Git → `/opt/vita/.env` (`INFRA-003` & `INFRA-006`)

### 1.1 Censimento completo dei file oggi esposti nel repository o nell'immagine
Dall'audit in sola lettura dell'intero repository (`git ls-files`) e del contesto di build Docker emergono **7 file versionati** più il contesto `.dockerignore` da bonificare:

| File | Cosa contiene oggi (valori omessi `***`) | Intervento in `v15.9.14` |
| :--- | :--- | :--- |
| [`docker-compose.proxmox.yml`](file:///c:/Users/Fabrizio/Desktop/app/smart/v14/docker-compose.proxmox.yml) | `DATABASE_URL` (`PostGre:***`), fallback `SECRET_KEY:-***`, `GOOGLE_CLIENT_ID`, `GOOGLE_CLIENT_SECRET`, `TMDB_API_KEY`, `TMDB_READ_ACCESS_TOKEN`, `BIG_BOOK_API_KEY`, `GOOGLE_BOOKS_API_KEY` | Rimozione di tutti i segreti; aggiunta di `env_file: - ${VITA_ENV_FILE:-/opt/vita/.env}`; restano nel compose solo costanti non sensibili (`APP_ENV=prod`, pool, porte, volumi). |
| [`auto_backup.sh`](file:///c:/Users/Fabrizio/Desktop/app/smart/v14/auto_backup.sh) | Fallback in chiaro `NAS_PASSWORD="${NAS_PASSWORD:-***}"` per la replica SSH/rsync dei backup verso il QNAP | Rimozione totale del fallback in chiaro; caricamento sicuro di `NAS_HOST`, `NAS_USER`, `NAS_PASSWORD` da `/opt/vita/.env` (dopo verifica proprietario `root` e permessi `600`). |
| [`docker-compose.yml`](file:///c:/Users/Fabrizio/Desktop/app/smart/v14/docker-compose.yml) | File legacy QNAP dismesso che conserva ancora `SECRET_KEY`, `BIG_BOOK_API_KEY`, `GOOGLE_BOOKS_API_KEY` | Sostituzione con placeholder fittizi non funzionanti (`QNAP_DISMESSO_NON_USARE`). |
| [`alembic.proxmox.ini`](file:///c:/Users/Fabrizio/Desktop/app/smart/v14/alembic.proxmox.ini) e [`alembic-proxmox.bat`](file:///c:/Users/Fabrizio/Desktop/app/smart/v14/alembic-proxmox.bat) | `DATABASE_URL` di produzione in chiaro + `echo DATABASE_URL=%DATABASE_URL%` a terminale | Rimozione dell'URL reale e disattivazione con messaggio esplicito (*"In produzione su Proxmox le migrazioni le applica solo il container al deploy"*, allineato a `ENVIRONMENTS.md` e `alembic-prod.bat`). |
| [`alembic.localhost.ini`](file:///c:/Users/Fabrizio/Desktop/app/smart/v14/alembic.localhost.ini) | Password locale in `sqlalchemy.url` (`alembic/env.py` legge già `get_settings().database_url` da `backend/.env.dev`) | Sostituzione con placeholder neutro `postgresql+psycopg://dev_user:***@localhost:5433/family-smart`. |
| [`cutover_sync_finale.sh`](file:///c:/Users/Fabrizio/Desktop/app/smart/v14/cutover_sync_finale.sh) e [`migrate_data_qnap_to_proxmox.sh`](file:///c:/Users/Fabrizio/Desktop/app/smart/v14/migrate_data_qnap_to_proxmox.sh) | `PG_PASSWORD="***"` rimasta dagli script di migrazione Novembre 2026 | Rimozione della password e blocco immediato in testa (`exit 1` con avviso `"CUTOVER STORICO GIÀ COMPLETATO"`), come già fatto per `deploy_nas.sh`. |
| [`.dockerignore`](file:///c:/Users/Fabrizio/Desktop/app/smart/v14/.dockerignore) (`INFRA-006`) | Non esclude i file `.env*`, quindi `COPY . .` in `Dockerfile.backend` includeva nell'immagine `vxame14_backend` tutti i `backend/.env*` e `frontend/.env*` presenti sul PC | Aggiunta di `.env`, `.env.*`, `backend/.env`, `backend/.env.*`, `frontend/.env`, `frontend/.env.*` (con eccezione `!.env.example` e `!frontend/.env.example`) + controllo automatico post-build che verifica `0` file `.env` reali dentro l'immagine. |

> [!NOTE]
> **Trasparenza sulla cronologia Git e sugli altri file fuori perimetro**:
> - Rimuovere i segreti nel commit `v15.9.14` li elimina dal codice attuale e dalle future immagini Docker, ma la vecchia password del DB resta nei commit storici passati: **il cambio password sul database (Sezione 3) rende subito inutilizzabile la vecchia password presente nella cronologia**. *(In futuro, a tua scelta e senza urgenza, potrai rigenerare dalle rispettive console web anche le API key esterne TMDB / Google Books / Big Book / Google OAuth e aggiornare solo `/opt/vita/.env` senza bisogno di alcuna build).*
> - **`firebase-service-account.json`**: è già in `.gitignore` (non è mai stato su Git), ma oggi entra in `/app/firebase-service-account.json` durante `docker build` per le notifiche push Android. Per non toccare due meccanismi insieme possiamo lasciarlo invariato nella `v15.9.14`, oppure — se preferisci — copiarlo una tantum in `/opt/vita/firebase-service-account.json` (`chmod 600`), montarlo in sola lettura nel compose (`- /opt/vita/firebase-service-account.json:/app/firebase-service-account.json:ro`) ed escluderlo anch'esso da `.dockerignore`.
> - **`smartagenda.keystore` / `build.gradle`**: resta tracciato separatamente in `INFRA-008` (build APK mobile).

### 1.2 Perché `env_file: /opt/vita/.env` + controllo in `deploy_proxmox.sh`
Sull'LXC App (`192.168.11.14`) i file di deploy risiedono in **`/opt/docker-apps/vita/`**, mentre il file dei segreti sarà in **`/opt/vita/.env`**:
- Dichiarando in `docker-compose.proxmox.yml`:
  ```yaml
  env_file:
    - ${VITA_ENV_FILE:-/opt/vita/.env}
  ```
  qualsiasi comando `docker compose` (sia lanciato da `deploy_proxmox.sh` / `rollback_proxmox.sh`, sia lanciato manualmente da te in `/opt/docker-apps/vita`) carica automaticamente `/opt/vita/.env` senza bisogno di symlink o copie doppie, e **fallisce immediatamente in modo sicuro** se `/opt/vita/.env` non esiste.
- In più, `deploy_proxmox.sh` (passo `[1/5]`) e `rollback_proxmox.sh` (passo `[1/4]`) verificheranno preventivamente che `/opt/vita/.env`:
  1. esista e non sia vuoto;
  2. appartenga a `root` e abbia permessi esatti **`600`** (`stat -c '%a'`);
  3. contenga le chiavi obbligatorie (`DATABASE_URL=`, `SECRET_KEY=`) con valori non vuoti (senza mai stamparne il contenuto).
- Tutti i valori in `/opt/vita/.env` saranno scritti tra **virgolette singole** (`CHIAVE='valore'`), così eventuali caratteri `$` o `#` vengono trattati letteralmente sia da Docker Compose v2 sia da Python `dotenv`, senza espansioni involontarie.

### 1.3 Struttura di `.env.example` (versionato nel repository, solo valori finti)
Nella root del progetto verrà aggiunto [`.env.example`](file:///c:/Users/Fabrizio/Desktop/app/smart/v14/.env.example):
```dotenv
# ==========================================================================
#  Vita — Modello Configurazione Produzione (/opt/vita/.env su LXC App)
#  Permessi obbligatori sul server: chmod 700 /opt/vita && chmod 600 /opt/vita/.env
#  NON inserire mai segreti reali in questo file versionato!
# ==========================================================================

APP_ENV='prod'

# Connessione PostgreSQL 17 (192.168.11.15:5432/family-smart) — password URL-encoded
DATABASE_URL='postgresql+psycopg://vita_app:CHANGE_ME_URL_ENCODED@192.168.11.15:5432/family-smart?client_encoding=utf8'

# CRITICO: NON cambiare MAI SECRET_KEY su un'installazione esistente!
# Firma i token JWT e deriva (HKDF-SHA256) la chiave Fernet delle Time Capsules.
SECRET_KEY='CHANGE_ME_KEEP_EXISTING_PRODUCTION_SECRET_KEY_IDENTICAL'

# Google Calendar OAuth2
GOOGLE_CLIENT_ID='CHANGE_ME.apps.googleusercontent.com'
GOOGLE_CLIENT_SECRET='CHANGE_ME'
GOOGLE_REDIRECT_URI='https://tailproxfg.tailf3b58c.ts.net/api/v1/google-calendar/callback'

# API Cataloghi Media (TMDB & Libri)
TMDB_API_KEY='CHANGE_ME'
TMDB_READ_ACCESS_TOKEN='CHANGE_ME'
BIG_BOOK_API_KEY='CHANGE_ME'
GOOGLE_BOOKS_API_KEY='CHANGE_ME'

# Replica backup automatici verso NAS QNAP (letto da auto_backup.sh, solo filesystem SSH/rsync)
NAS_HOST='192.168.11.20'
NAS_USER='admin'
NAS_PASSWORD='CHANGE_ME'

# Opzionale: mantenere sempre 'false' in produzione (chiude /docs, /redoc, /openapi.json)
ENABLE_API_DOCS='false'
```
*(Nota su `GOOGLE_REDIRECT_URI`: nello spostamento in `/opt/vita/.env` copiamo il valore attualmente attivo nel container per non rompere l'URI autorizzato nella console Google Cloud; potrai aggiornarlo a `smartagenda.tailf3b58c.ts.net` quando vorrai allinearlo anche su Google Cloud Console).*

---

## 2. `SECRET_KEY`: Conservazione Identica al Bit (JWT + Time Capsule)

### Perché non deve cambiare mai
Nel codice attuale `SECRET_KEY` svolge due funzioni critiche:
1. **Autenticazione JWT (`HS256`)** in [`backend/core/deps.py`](file:///c:/Users/Fabrizio/Desktop/app/smart/v14/backend/core/deps.py): una variazione disconnetterebbe subito tutti gli smartphone e il browser, bloccando l'eventuale sincronizzazione dell'outbox offline.
2. **Cifratura Fernet delle Capsule Temporali (`enc:v1:...`)** in [`backend/domains/time_capsules/crypto.py`](file:///c:/Users/Fabrizio/Desktop/app/smart/v14/backend/domains/time_capsules/crypto.py#L21-L46): poiché `TIME_CAPSULE_ENCRYPTION_KEY` non è impostata separatamente, `_get_fernet()` deriva la chiave AES/Fernet direttamente da `SECRET_KEY` tramite `HKDF-SHA256`. Se `SECRET_KEY` cambiasse anche solo per uno spazio o un ritorno a capo, i testi già cifrati in `time_capsules` darebbero `InvalidToken`.

### Garanzia anti-errore durante lo spostamento
- **Nessun copia-incolla manuale a schermo**: uno script Python locale eseguito sull'LXC App (`192.168.11.14`) legge le variabili attuali direttamente dall'ambiente del container `vita_backend` in esecuzione (`docker inspect`), le scrive in `/opt/vita/.env` (`chmod 600`) **senza mai stamparle sul terminale**, e mostra a video **solo i primi 12 caratteri dell'hash `SHA-256` di `SECRET_KEY`** prima e dopo:
  - `SHA256(vita_backend attuale)[:12] == SHA256(/opt/vita/.env)[:12]` → **`SECRET_KEY_FINGERPRINT: MATCH OK`**.
- **Verifica post-deploy sulle Time Capsule**: al termine del deploy eseguiamo un check in sola lettura nel nuovo container che decifra in RAM tutte le righe `enc:v1:` presenti in `time_capsules` (senza stampare il testo delle lettere!) verificando `0` errori di decifratura.

---

## 3. Cambio Password DB & Valutazione Utente Non-Superuser (`192.168.11.15`)

### 3.1 Valutazione tecnica: l'app può e deve usare un utente NON superuser?
**Sì, è fortemente consigliato**, a una condizione precisa verificata sul codice:

- **Cosa esegue oggi il backend sul database `"family-smart"`**:
  1. Query applicative ordinarie (`SELECT`, `INSERT`, `UPDATE`, `DELETE`) e riallineamento sequenze all'avvio (`SELECT setval(...)` in [`sequence_sync.py`](file:///c:/Users/Fabrizio/Desktop/app/smart/v14/backend/core/sequence_sync.py)).
  2. All'avvio di Uvicorn (`lifespan`), [`ensure_database_schema_compat()`](file:///c:/Users/Fabrizio/Desktop/app/smart/v14/backend/core/models.py) esegue una serie di `ALTER TABLE <tabella> ADD COLUMN IF NOT EXISTS ...`.
  3. Al deploy (`--migrate-only`), Alembic esegue `CREATE TABLE`, `CREATE INDEX`, `ALTER TABLE`, `CREATE OR REPLACE FUNCTION` (in `plpgsql`, linguaggio `TRUSTED` consentito agli utenti normali) e `CREATE TRIGGER`.
  4. In caso d'emergenza, [`series_progress_triggers_ctl.py`](file:///c:/Users/Fabrizio/Desktop/app/smart/v14/backend/scripts/series_progress_triggers_ctl.py) esegue `ALTER TABLE ... DISABLE/ENABLE TRIGGER`.
  5. **Nessun percorso** usa `CREATE EXTENSION`, funzioni C untrusted, `ALTER SYSTEM` o accesso al filesystem del server DB.

- **Regola di PostgreSQL 17**:
  - In PostgreSQL `ALTER TABLE`, `CREATE TRIGGER` e `DISABLE TRIGGER` **non funzionano** con un semplice `GRANT ALL PRIVILEGES`: richiedono che l'utente connesso sia il **proprietario (`OWNER`)** delle tabelle nello schema `public` — ma **NON richiedono `SUPERUSER`**! (È esattamente la stessa configurazione già collaudata e funzionante su `"test-smart"`, dove `vita_test` è `NOSUPERUSER` e possiede le 58 tabelle facendo girare Alembic, trigger e app senza alcun problema).

### 3.2 Confronto Opzioni e Proposta Raccomandata (**Opzione 3A**)

| Aspetto | 🌟 **Opzione 3A (Raccomandata): Nuovo ruolo `vita_app` non-superuser + rotazione `"PostGre"`** | Opzione 3B (Conservativa): Mantenere `"PostGre"` cambiando solo la password |
| :--- | :--- | :--- |
| **Privilegi dell'app** | `NOSUPERUSER NOCREATEDB NOCREATEROLE NOINHERIT`: confinato al solo DB `"family-smart"`. Non può accedere a `"test-smart"`, non può leggere/scrivere file OS (`COPY PROGRAM`), non può creare ruoli/DB. | L'app gira come `SUPERUSER` dell'intero cluster PG17 (accesso totale a tutti i DB, ruoli e funzioni di sistema). |
| **Compatibilità Alembic / Startup** | **100%** (trasferendo a `vita_app` la proprietà degli oggetti nello schema `public` di `"family-smart"`). | **100%**. |
| **Separazione DBA vs App** | `"PostGre"` resta il tuo account amministrativo personale con **una password separata** che non viene mai salvata sull'LXC dell'app (`192.168.11.14`). | Stessa credenziale condivisa tra app web e amministrazione manuale. |
| **Continuità durante il deploy** | **Zero errori durante il cambio**: `vita_app` viene creato *prima* del deploy mentre il vecchio container continua a funzionare su `"PostGre"`; la password di `"PostGre"` viene ruotata *dopo* che la `v15.9.14` è attiva e verificata su `vita_app`! | Cambiare la password di `"PostGre"` prima del riavvio provoca errori DB sul vecchio container finché non sale il nuovo (e se il pre-flight fallisce, il vecchio container resta senza DB). |

> [!IMPORTANT]
> **Dettaglio tecnico PostgreSQL 17 sul trasferimento di proprietà (`"PostGre"` → `vita_app`)**:  
> Se `"PostGre"` è il bootstrap superuser con cui è stato inizializzato il cluster (`oid = 10`), il comando globale `REASSIGN OWNED BY "PostGre" TO vita_app;` viene rifiutato da PostgreSQL perché toccherebbe anche oggetti di catalogo.  
> Per evitarlo, lo script userà un blocco transazionale PL/pgSQL esplicito che cambia `OWNER TO vita_app` **esclusivamente** sugli oggetti utente dello schema `public` di `"family-smart"` (tabelle, sequenze, viste, funzioni trigger ed eventuali tipi enum in `public`) più `ALTER SCHEMA public OWNER TO vita_app` e `ALTER DATABASE "family-smart" OWNER TO vita_app`.  
> Poiché `"PostGre"` è `SUPERUSER`, anche dopo il cambio `OWNER` il vecchio container (ancora connesso come `"PostGre"` per pochi istanti fino al `deploy_proxmox.sh`) continua a leggere e scrivere senza alcuna interruzione.

- **Isolamento `"test-smart"` / `vita_test`**: **nessuna modifica** a `vita_test`, alla sua password in `backend/.env.test` o al database `"test-smart"`, e verifica automatica che `vita_app` riceva `permission denied` se tenta di collegarsi a `"test-smart"`.

---

## 4. Utente di Sola Lettura `vita_readonly` & Verifica Ruolo `postgre` (`INFRA-005`)

### 4.1 A cosa serve `vita_readonly`
1. **Dump e backup diagnostici (`pg_dump`)** su `"family-smart"` senza mai usare né la password di scrittura dell'app (`vita_app`) né quella di amministrazione (`"PostGre"`).
2. **Ispezioni e query di controllo in produzione** (come le indagini in sola lettura fatte nelle ultime sessioni) con protezione garantita dal motore PostgreSQL contro qualsiasi scrittura o DDL accidentale.

### 4.2 Permessi esatti (con `GRANT CONNECT` esplicito)
Poiché su `"family-smart"` e `"test-smart"` è attivo `REVOKE CONNECT, TEMPORARY ON DATABASE ... FROM PUBLIC;`, `vita_readonly` riceverà solo ed esclusivamente:
```sql
CREATE ROLE vita_readonly WITH
    LOGIN NOSUPERUSER NOCREATEDB NOCREATEROLE NOINHERIT NOREPLICATION
    PASSWORD ***;

-- Protezione a livello sessione: ogni transazione nasce in sola lettura + timeout anti-query appese
ALTER ROLE vita_readonly SET default_transaction_read_only = on;
ALTER ROLE vita_readonly SET statement_timeout = '300s';

-- Accesso ESPLICITO al solo database di produzione (nessun accesso a test-smart, nessun TEMPORARY)
REVOKE ALL ON DATABASE "test-smart" FROM vita_readonly;
GRANT CONNECT ON DATABASE "family-smart" TO vita_readonly;

-- Dentro "family-smart": sola lettura sullo schema public attuale e sulle tabelle future create da Alembic
GRANT USAGE ON SCHEMA public TO vita_readonly;
GRANT SELECT ON ALL TABLES IN SCHEMA public TO vita_readonly;
GRANT SELECT ON ALL SEQUENCES IN SCHEMA public TO vita_readonly;

ALTER DEFAULT PRIVILEGES FOR ROLE vita_app IN SCHEMA public
    GRANT SELECT ON TABLES TO vita_readonly;
ALTER DEFAULT PRIVILEGES FOR ROLE vita_app IN SCHEMA public
    GRANT SELECT ON SEQUENCES TO vita_readonly;
ALTER DEFAULT PRIVILEGES FOR ROLE "PostGre" IN SCHEMA public
    GRANT SELECT ON TABLES TO vita_readonly;
ALTER DEFAULT PRIVILEGES FOR ROLE "PostGre" IN SCHEMA public
    GRANT SELECT ON SEQUENCES TO vita_readonly;
```
**Prove reali eseguite automaticamente subito dopo la creazione**:
1. `vita_readonly` → `SELECT count(*) FROM users` su `"family-smart"` = **OK**;
2. `vita_readonly` → `DELETE FROM config WHERE false` / `CREATE TABLE` su `"family-smart"` = **BLOCCATO** (`read-only transaction` / `permission denied`);
3. `vita_readonly` → connessione a `"test-smart"` = **BLOCCATO** (`permission denied for database "test-smart"`).

### 4.3 Verifica del ruolo inutilizzato `postgre` (tutto minuscolo)
Come previsto da `INFRA-005`, lo script eseguirà una verifica in sola lettura su `postgre` (minuscolo):
- controllo connessioni attive in `pg_stat_activity`, appartenenze in `pg_auth_members` e oggetti posseduti (`pg_class`, `pg_proc`, `pg_namespace`, `pg_database`) su tutti i database del server;
- se confermato completamente vuoto (`0` oggetti, `0` connessioni), proponiamo in questo ciclo il passo prudente e **100% reversibile**: **`ALTER ROLE postgre NOLOGIN;`** (disabilita il login senza cancellare il ruolo; l'eventuale `DROP ROLE postgre;` definitivo potrà essere fatto dopo qualche settimana).

---

## 5. Endpoint `GET /health` e Chiusura `/docs` in Produzione (`INFRA-007`)

### 5.1 Nuovo endpoint `GET /health`
- **Implementazione** in [`backend/main.py`](file:///c:/Users/Fabrizio/Desktop/app/smart/v14/backend/main.py) e whitelist in `BOOT_PUBLIC_PATHS` di [`backend/domains/system_boot/guards.py`](file:///c:/Users/Fabrizio/Desktop/app/smart/v14/backend/domains/system_boot/guards.py):
  - `GET /health` (`include_in_schema=False`, header `Cache-Control: no-store`).
  - Esegue un ping ultra-leggero sul database (`SELECT 1`):
    - Se DB OK → **`HTTP 200`** `{"status": "ok"}`.
    - Se DB non raggiungibile → **`HTTP 503`** `{"status": "degraded"}` *(nessuno stacktrace, nessun hostname o dettaglio interno esposto)*.
  - Questo rende il controllo post-deploy molto più affidabile dell'attuale `/docs`: `/health` restituisce `200` solo se il container risponde **e** riesce davvero ad autenticarsi su PostgreSQL con la password di `/opt/vita/.env`.
- **Allineamento Proxy** (regola `checkSync.js`): aggiunta di `'/health': apiProxyConfig` in [`frontend/vite.config.ts`](file:///c:/Users/Fabrizio/Desktop/app/smart/v14/frontend/vite.config.ts) e di `health` nella location API di [`frontend/nginx.conf`](file:///c:/Users/Fabrizio/Desktop/app/smart/v14/frontend/nginx.conf).

### 5.2 Decisione su `/docs`, `/redoc` e `/openapi.json` in Produzione
- **Decisione proposta**: **CHIUDERLI in produzione (`APP_ENV=prod`)**, mantenendoli attivi in `dev` e `test`.
- **Motivazione**: oggi chiunque raggiunga `:8000/docs` o `:8181/docs` (anche via Tailscale) può leggere senza login l'intero schema `openapi.json` di tutti gli endpoint interni e amministrativi, mentre né la Web App né l'APK Android usano mai `/docs`.
- **Meccanismo con valvola di debug**:
  - In [`backend/core/settings.py`](file:///c:/Users/Fabrizio/Desktop/app/smart/v14/backend/core/settings.py): nuova impostazione opzionale `enable_api_docs: bool | None = None`, con proprietà `docs_enabled` che vale `False` quando `app_env == "prod"` (salvo `ENABLE_API_DOCS='true'` esplicito in `/opt/vita/.env`) e `True` in `dev`/`test`.
  - In [`backend/main.py`](file:///c:/Users/Fabrizio/Desktop/app/smart/v14/backend/main.py): quando `docs_enabled` è `False`, `FastAPI(..., docs_url=None, redoc_url=None, openapi_url=None)` → `/docs`, `/redoc` e `/openapi.json` rispondono `404`.
  - In [`frontend/nginx.conf`](file:///c:/Users/Fabrizio/Desktop/app/smart/v14/frontend/nginx.conf): rimozione di `docs|openapi\.json|redoc` dal reverse proxy pubblico sulla porta `8181`.

### 5.3 Aggiornamento di `deploy_proxmox.sh` e `rollback_proxmox.sh`
1. **[`deploy_proxmox.sh`](file:///c:/Users/Fabrizio/Desktop/app/smart/v14/deploy_proxmox.sh)**:
   - Passo `[1/5]`: verifica presenza e permessi `600` di `${VITA_ENV_FILE:-/opt/vita/.env}`.
   - Passi `[3/5]` e `[4/5]`: lavorano con il nuovo `docker-compose.proxmox.yml` collegato a `/opt/vita/.env`.
   - Passo `[5/5]`: health check su **`http://127.0.0.1:8000/health`** (attende `HTTP 200`) e aggiornamento del riepilogo finale stampato a schermo (rimosso il link `/docs`).
2. **[`rollback_proxmox.sh`](file:///c:/Users/Fabrizio/Desktop/app/smart/v14/rollback_proxmox.sh) (retrocompatibile con `v15.9.13.2`!)**:
   - Passo `[1/4]`: verifica presenza e permessi `600` di `${VITA_ENV_FILE:-/opt/vita/.env}`.
   - Passo `[4/4]`: controlla prima `http://127.0.0.1:8000/health`; **se riceve `HTTP 404`** (perché si sta facendo rollback a un'immagine pre-`v15.9.14` come la `v15.9.13.2` che non aveva ancora `/health`), verifica automaticamente `http://127.0.0.1:8000/system/version` (`HTTP 200`). Così il rollback funziona sia subito dopo la `v15.9.14` sia in tutti i rilasci futuri.

---

## 6. Procedura Operativa Passo-Passo (PowerShell & PuTTY)

### ⏱️ Tempo di fermo previsto
- **~3–5 secondi totali** (unicamente l'istante in cui `docker compose up -d` sostituisce il container `vita_backend` al Passo 6).
- Durante tutti i passi preparatori (backup, creazione di `vita_app` e `vita_readonly`, scrittura di `/opt/vita/.env` e pre-flight `[3/5]`), il container attuale `v15.9.13.2` resta acceso e connesso senza interruzioni.

### 🛡️ Regola d'Igiene Credenziali (applicata in ogni passo)
- **Zero password sulla riga di comando** (mai `-e PGPASSWORD=...` o argomenti visibili in `ps aux`), **zero `echo` di segreti**, **zero salvataggio in `.bash_history` o `ConsoleHost_history.txt`**.
- Tutte le password vengono digitate esclusivamente in prompt interattivi invisibili (`getpass` in Python o `read -r -s` con `umask 077`) e convertite automaticamente in formato URL-encoded per `DATABASE_URL`.
- Prepariamo **3 nuove password robuste distinte** (scelte da te e conservate nel tuo password manager):
  1. Password di **`vita_app`** (usata dall'app in `/opt/vita/.env`);
  2. Password di **`vita_readonly`** (usata solo per `pg_dump` / diagnosi in sola lettura);
  3. Nuova password amministrativa di **`"PostGre"`** (usata solo da te per amministrazione DBA, mai salvata sul server dell'app).

---

### Ordine Esatto delle Operazioni (Numerazione Allineata Passi 1 → 7)

#### Passo 1 — Backup completo preventivo su Proxmox *(PuTTY su `192.168.11.14`, 0s fermo)*
Esegue sia il backup applicativo `.json.gz` sia un `pg_dump -Fc` nativo PostgreSQL 17 leggendo `DATABASE_URL` direttamente dal container attivo dentro una subshell con file volatile in `/dev/shm` (nessuna password in CLI o cronologia):
```bash
cd /opt/docker-apps/vita
bash auto_backup.sh daily

(
  umask 077
  DB_RAW="$(docker exec vita_backend printenv DATABASE_URL)"
  DB_PG="${DB_RAW/postgresql+psycopg:\/\//postgresql:\/\/}"
  TMP_ENV="$(mktemp /dev/shm/vita_pg.XXXXXX)"
  trap 'rm -f "$TMP_ENV"' EXIT
  printf "DB_URI=%s\n" "$DB_PG" > "$TMP_ENV"
  docker run --rm --network host --env-file "$TMP_ENV" \
    -v /opt/docker-apps/vita/backups:/backups postgres:17-alpine \
    sh -c 'pg_dump "$DB_URI" -Fc -f /backups/pre_v15_9_14.dump && pg_restore --list /backups/pre_v15_9_14.dump | head -n 15'
)
ls -lh /opt/docker-apps/vita/backups/pre_v15_9_14.dump
```

#### Passo 2 — Utente dedicato non-admin `vita_backup` sul NAS QNAP + rotazione password `admin` (`192.168.11.20`)
> **Vincolo tecnico QNAP QTS verificato**: su QNAP QTS l'accesso SSH (`ssh` / `rsync -e ssh`) è consentito **esclusivamente** agli account del gruppo `administrators` (un utente non-admin viene bloccato da `sshd`). Per non mettere **mai** una password amministrativa del NAS su Proxmox e confinare i backup a una sola cartella, usiamo una **Cartella Condivisa dedicata via SMB (`smbclient` user-space sull'LXC, zero mount kernel)**:
1. Nel pannello web QTS (`http://192.168.11.20`) → *Pannello di controllo → Privilegi → Cartelle condivise → Crea → Cartella condivisa*: crea **`VitaBackups`**.
2. In *Pannello di controllo → Privilegi → Utenti → Crea → Crea un utente*:
   - Nome utente: **`vita_backup`**, nuova password robusta dedicata, gruppo **`everyone`** (**NON** `administrators`!).
   - *Modifica autorizzazione cartella condivisa*: spunta **`Lettura/Scrittura` (`RW`) SOLO su `VitaBackups`** e **`Nega accesso` (`Deny`) su tutte le altre cartelle** (`Public`, `Container`, `Multimedia`, `Web`, `homes`, ecc.).
   - *Modifica privilegio applicazione*: lascia attivo **solo `Microsoft Networking (SMB)`** (deseleziona File Station, FTP, WebDAV, ecc.).
3. Sempre in *Utenti → `admin` → Modifica password Account*: **cambia la password dell'utente `admin` del QNAP** (poiché la vecchia era nella cronologia Git). Da questo momento la password `admin` del QNAP **non verrà mai salvata su nessun server**.

#### Passo 3 — Creazione/riallineamento idempotente ruoli PostgreSQL `vita_app`, `vita_readonly` e `postgre NOLOGIN` *(PowerShell sul PC, 0s fermo)*
```powershell
# (Opzionale, 100% sola lettura) Ispezione stato attuale ruoli/owner prima o dopo il Passo 3:
C:\Users\Fabrizio\AppData\Local\Programs\Python\Python314\python.exe -m backend.scripts.inspect_prod_db_state_v15_9_14

# Setup/riallineamento idempotente (rilanciabile in sicurezza con le stesse password):
C:\Users\Fabrizio\AppData\Local\Programs\Python\Python314\python.exe -m backend.scripts.setup_prod_db_roles_v15_9_14
```
- Chiede con `getpass` (invisibile) la password attuale di `"PostGre"`, la nuova password di `vita_app` e quella di `vita_readonly`, stampa l'anteprima SQL con `***` e attende `SI`.
- Crea `vita_app` (`NOSUPERUSER`), gli trasferisce la proprietà dei soli oggetti di `public` in `"family-smart"`, crea `vita_readonly` (`default_transaction_read_only = on` + `GRANT CONNECT`), imposta `ALTER ROLE postgre NOLOGIN` se il ruolo minuscolo è vuoto, ed esegue le prove reali di isolamento **senza cambiare ancora la password di `"PostGre"`** (il container `v15.9.13.2` attivo continua a servire gli utenti senza interruzioni).

#### Passo 4 — Build Solo-Server `v15.9.14` (`apkVersion` invariata) e copia su Proxmox *(PowerShell sul PC, 0s fermo)*
Dopo il commit in VS Code:
```powershell
powershell -ExecutionPolicy Bypass -File .\deploy_build_pc.ps1
scp vxame14_backend.tar vxame14_frontend.tar docker-compose.proxmox.yml deploy_proxmox.sh rollback_proxmox.sh auto_backup.sh scripts/init_proxmox_env_v15_9_14.py root@192.168.11.14:/opt/docker-apps/vita/
```
- `deploy_build_pc.ps1` verifica in automatico che `vxame14_backend:latest` contenga **`0` file `.env*` o `*firebase*.json`** (`INFRA-006`) e mantiene `apkVersion=15.9.13.2` in `version.json` (nessun popup APK sui telefoni).

#### Passo 5 — Installazione `smbclient` e generazione `/opt/vita/.env` + `firebase-service-account.json` (`chmod 600`) *(PuTTY su `192.168.11.14`, 0s fermo)*
Da lanciare **prima** di `deploy_proxmox.sh`, mentre `vita_backend` `v15.9.13.2` è ancora attivo:
```bash
apt-get update && apt-get install -y smbclient
python3 /opt/docker-apps/vita/init_proxmox_env_v15_9_14.py
```
- Salva il backup `/opt/vita/docker-compose.proxmox.yml.pre_15_9_14.bak` (`600`), estrae `/opt/vita/firebase-service-account.json` (`600`) e `SECRET_KEY` identica dalla memoria del container attivo;
- Chiede tramite `getpass` la nuova password DB di **`vita_app`** e la password SMB dell'utente non-admin **`vita_backup`** (default: protocollo `smb`, share `VitaBackups`, utente `vita_backup`);
- Scrive `/opt/vita/.env` (`600`) e verifica **`✅ SECRET_KEY_FINGERPRINT: MATCH OK`**.

#### Passo 6 — Deploy `v15.9.14` e Verifica `"TUTTO OK"` *(PuTTY su `192.168.11.14`, ~3–5s fermo)*
```bash
cd /opt/docker-apps/vita
bash deploy_proxmox.sh

curl -i http://127.0.0.1:8000/health
curl -s -o /dev/null -w "8000/docs=%{http_code}\n" http://127.0.0.1:8000/docs
curl -s -o /dev/null -w "8181/docs=%{http_code}\n" http://127.0.0.1:8181/docs

docker exec vita_backend python -m backend.scripts.verify_security_v15_9_14
bash /opt/docker-apps/vita/auto_backup.sh daily
```
- Atteso: `/health` = `200 {"status":"ok"}`, `/docs` = `404`, **`TUTTO OK`** da `verify_security_v15_9_14` e `✅ Sincronizzazione SMB verso //192.168.11.20/VitaBackups/vita/daily completata`.

#### Passo 7 — Rotazione finale della password del superuser `"PostGre"` *(PowerShell sul PC, 0s fermo)*
Solo dopo `"TUTTO OK"` al Passo 6:
```powershell
C:\Users\Fabrizio\AppData\Local\Programs\Python\Python314\python.exe -m backend.scripts.setup_prod_db_roles_v15_9_14 --rotate-postgres-superuser
```

---

### ⏪ Piano di Rollback Verificato Fase per Fase (inclusa prova reale Docker sull'immagine `v15.9.13.2`)

#### Verifica empirica eseguita sull'immagine reale `vxame14_backend` `v15.9.13.2` (`sha256:460c9919186cd0...`)
Abbiamo testato realmente l'immagine `v15.9.13.2` con `docker run --rm --env-file <sim_opt_vita.env>` (`APP_ENV=prod` + `DATABASE_URL` non-superuser su `test-smart`):
1. **Dentro l'immagine `v15.9.13.2` esiste `/app/backend/.env.prod` (`baked_env_prod_exists: True`)**, che contiene il placeholder disattivato `QNAP_DISMESSO_NON_USARE@127.0.0.1:1/qnap_dismesso`.
2. **Chi ha la precedenza?** Sia `container_entrypoint.py` (`os.environ.get("DATABASE_URL")`) sia `backend/core/env.py` (`load_dotenv(..., override=False)`) danno **sempre precedenza assoluta alle variabili passate da Docker Compose (`env_file: /opt/vita/.env`)** rispetto ai file `.env*` interni all'immagine!
3. **Esito misurato**: l'immagine `v15.9.13.2` ha ignorato il `.env.prod` interno, si è collegata a PostgreSQL 17 con il nuovo utente non-superuser dell'`--env-file` (`live_pg_query: ('test-smart', 'vita_test')`), ha risposto `200` su `GET /system/version` e `404` su `GET /health` (intercettato dal fallback automatico `/health -> /system/version` di `rollback_proxmox.sh`). Anche il bind-mount `:ro` di `/opt/vita/firebase-service-account.json` sopra `/app/firebase-service-account.json` è nativamente compatibile con l'immagine `v15.9.13.2`.

#### Come fare Rollback in ciascuna delle 3 fasi

1. **Rollback DOPO IL PASSO 3** *(ruoli `vita_app` e `vita_readonly` creati sul DB, deploy `v15.9.14` non ancora eseguito)*:
   - **Impatto sull'app in produzione**: **nessuno** (`vita_backend` `v15.9.13.2` sta ancora girando regolarmente come `"PostGre"`, che essendo `SUPERUSER` legge e scrive tutte le tabelle anche se `OWNER` è `vita_app`, e la password di `"PostGre"` non è ancora stata cambiata).
   - Se vuoi fermarti qui e rimandare il deploy ad altro giorno, **non devi fare nulla**: l'app continua a funzionare così com'è.

2. **Rollback DOPO IL PASSO 6** *(`v15.9.14` deployata su `/opt/vita/.env` con `vita_app`, password di `"PostGre"` non ancora ruotata)*:
   - *(Caso 6a — il pre-flight `[3/5]` di `deploy_proxmox.sh` è fallito)*: lo script ha già rimesso i tag `:latest` e lasciato acceso il vecchio container: correggi `/opt/vita/.env` con `init_proxmox_env_v15_9_14.py` e rilancia.
   - *(Caso 6b — `v15.9.14` è partita ma vuoi tornare subito al codice `v15.9.13.2`)*:
     ```bash
     cd /opt/docker-apps/vita
     bash rollback_proxmox.sh
     ```
     L'immagine `:previous` (`v15.9.13.2`) riparte subito leggendo `/opt/vita/.env` (`vita_app` + `SECRET_KEY` identica) e supera il controllo su `/system/version`.

3. **Rollback DOPO IL PASSO 7** *(password di `"PostGre"` già ruotata!)*:
   - **Rollback rapido del codice alla `v15.9.13.2` (99% dei casi — NON serve cambiare nessuna password!)**:
     ```bash
     cd /opt/docker-apps/vita
     bash rollback_proxmox.sh
     ```
     **Funziona immediatamente anche dopo il Passo 7**, perché sul server resta il nuovo `docker-compose.proxmox.yml` che inietta `/opt/vita/.env` (`vita_app` con la nuova password, **non** `"PostGre"`!) dentro l'immagine `v15.9.13.2`, e come dimostrato dalla prova Docker sopra `/opt/vita/.env` vince sempre su `/app/backend/.env.prod`.
   - **Rollback estremo anche del file `docker-compose.proxmox.yml`** *(solo se per un motivo straordinario volessi togliere anche `/opt/vita/.env` o collegare l'app come `"PostGre"`)*:
     - **Senza mai rimettere la vecchia password finita su Git**: lascia il nuovo `docker-compose.proxmox.yml`, rilancia `python3 /opt/docker-apps/vita/init_proxmox_env_v15_9_14.py` inserendo utente `PostGre` e la *nuova* password di `"PostGre"`, poi `bash rollback_proxmox.sh`.

---

### 💻 Strumenti sul PC Windows dopo il Passo 7: chi usa `"PostGre"` e dove si inserisce la password

Nessun file versionato e **nessun file `.env` sul PC** deve contenere la nuova password di `"PostGre"`:
- **`test.bat`, `alembic-test.bat`, `pytest` e gli stress test**: **NON usano `"PostGre"`** — usano `vita_test` da `backend/.env.test` (non tracciato da Git). Non devi modificare nulla.
- **`dev.bat` e `alembic-dev.bat`**: puntano solo al DB locale Docker `localhost:5433` (`backend/.env.dev`, non tracciato).
- **`prod.bat`, `alembic-prod.bat`, `alembic-proxmox.bat` e `SEEDDB.py`**: tutti disattivati o privi di credenziali di produzione.
- **Gli UNICI 2 strumenti sul PC che usano `"PostGre"` su `192.168.11.15:5432`**:
  1. [`backend/scripts/setup_test_smart_proxmox.py`](file:///c:/Users/Fabrizio/Desktop/app/smart/v14/backend/scripts/setup_test_smart_proxmox.py) (quando lanci `--refresh` per ricreare `test-smart` da una copia fresca della produzione);
  2. [`backend/scripts/setup_prod_db_roles_v15_9_14.py`](file:///c:/Users/Fabrizio/Desktop/app/smart/v14/backend/scripts/setup_prod_db_roles_v15_9_14.py) (gestione/rotazione ruoli DB).
  - **Come si inserisce**: entrambi la chiedono **esclusivamente al momento dell'esecuzione con `getpass`** (input invisibile nel terminale, mai salvata su disco né nella history). Ti basta conservarla nel tuo password manager personale.
  - **Pulizia locale consigliata sul PC**: sul tuo disco locale esiste un vecchio file non tracciato `backend/.env.prod.vieste` (`192.168.187.87:5433`, utente `PostGre`, inutilizzato ed escluso da `.dockerignore`); se contiene la vecchia password puoi eliminarlo o sostituirne `DATABASE_URL` con un placeholder.

---

## 7. Non Toccare i Vecchi Database sul NAS QNAP (`192.168.11.20`)

- **Vincolo tassativo rispettato**: nessun comando, script o test si collegherà mai al PostgreSQL 11 dismesso su `192.168.11.20:5432` (né a `family-smart` dismesso al `5/11/2026`, né al vecchio `test-smart`, archiviati sotto `INFRA-002`).
- L'unico contatto con `192.168.11.20` rimane quello già esistente di `auto_backup.sh` via **SSH/rsync sul solo filesystem** (`/share/CACHEDEV1_DATA/Container/backups/vita/`) per depositare le copie compresse dei backup giornalieri e settimanali di Proxmox, ora leggendo `NAS_PASSWORD` da `/opt/vita/.env` anziché dallo script versionato.

---

## 8. Quali Passi Richiedono la Build e Quali Sono Solo Operazioni sul Server

| Passo / Modifica | Richiede Build sul PC? | Dove si applica |
| :--- | :---: | :--- |
| Creazione ruoli PostgreSQL `vita_app`, `vita_readonly`, verifica `postgre` e rotazione finale `"PostGre"` | **No** *(solo operazioni DB)* | PostgreSQL 17 (`192.168.11.15:5432`) tramite script interattivo da PC |
| Creazione `/opt/vita/.env` (`chmod 600`) con `SECRET_KEY` identica e nuova `DATABASE_URL` | **No** *(solo server)* | LXC App (`192.168.11.14:/opt/vita/.env`) |
| Nuovo `docker-compose.proxmox.yml` (`env_file`), `deploy_proxmox.sh`, `rollback_proxmox.sh` e `auto_backup.sh` senza segreti | **No** *(file copiati via `scp`)* | LXC App (`192.168.11.14:/opt/docker-apps/vita/`) |
| Bonifica file legacy/storici nel repo (`.env.example`, `docker-compose.yml`, `alembic*`, `cutover_*`, `migrate_*`) | **No** *(solo pulizia Git)* | Repository Git su `main` |
| Esclusione file `.env*` dall'immagine `vxame14_backend` via `.dockerignore` (`INFRA-006`) | **Sì** *(build immagine Backend)* | `vxame14_backend.tar` |
| Nuovo endpoint `GET /health`, chiusura `/docs` in `APP_ENV=prod` (`INFRA-007`) e script `verify_security_v15_9_14` | **Sì** *(build immagine Backend)* | `vxame14_backend.tar` |
| Rimozione proxy `/docs`, `/redoc`, `/openapi.json` e aggiunta `/health` in `frontend/nginx.conf` + versione `15.9.14` | **Sì** *(build immagine Frontend)* | `vxame14_frontend.tar` |

> [!TIP]
> **Nota su `.\build_all.ps1` vs `.\deploy_build_pc.ps1` per la `v15.9.14`**:  
> Nessun file del codice mobile Android cambia nella `v15.9.14`, ma in Vita `versionChecker.ts` sull'APK confronta la versione installata con `version` di `public/version.json` sul server.  
> - Se usiamo **`.\build_all.ps1`** (scelta standard di `VERSIONING_GUIDE.md`), vengono generati sia i `.tar` per Proxmox sia `vita-v15.9.14.apk` su Google Drive, mantenendo server e APK allineati.  
> - Se invece preferisci **non far scaricare un nuovo APK agli utenti mobile** quando cambiano solo sicurezza/backend del server, nella `v15.9.14` possiamo aggiungere un supporto opzionale di 2 righe a `apkVersion` in `version.json` / `versionChecker.ts` (così `deploy_build_pc.ps1` aggiorna il server a `15.9.14` lasciando `apkVersion: "15.9.13.2"` senza far comparire il popup di aggiornamento sull'app Android). Dimmi quale delle due preferisci!

---

## 9. Punti Aperti su Cui Confermare Prima dello Sviluppo

1. **Ruolo DB dell'app (Sezione 3)**: confermi l'**Opzione 3A** (nuovo utente dedicato `vita_app` non-superuser proprietario di `public` in `"family-smart"`, più rotazione finale della password del superuser `"PostGre"` come account solo amministrativo)?
2. **Ruolo inutilizzato `postgre` minuscolo (Sezione 4.3)**: se lo script conferma `0` oggetti posseduti e `0` connessioni, procediamo con `ALTER ROLE postgre NOLOGIN;` (reversibile)?
3. **Chiusura `/docs` in produzione (Sezione 5.2)**: confermi la disattivazione di `/docs`, `/redoc` e `/openapi.json` quando `APP_ENV=prod` (con `GET /health` per il deploy e `rollback_proxmox.sh` retrocompatibile)?
4. **`firebase-service-account.json` (Sezione 1.1)**: lo lasciamo com'è per ora (già fuori da Git) o vuoi spostare anche quello in `/opt/vita/firebase-service-account.json` (`chmod 600`) montato in sola lettura e aggiungerlo a `.dockerignore`?
5. **Build APK (Sezione 8)**: preferisci il normale `.\build_all.ps1` completo, oppure vuoi che `deploy_build_pc.ps1` mantenga `apkVersion` invariata per non chiedere l'aggiornamento APK ai telefoni nei rilasci solo-server?
