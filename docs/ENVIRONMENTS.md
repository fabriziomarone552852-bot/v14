# Gestione Ambienti di Esecuzione (Multi-Environment)

Il sistema supporta tre ambienti isolati e distinti (`dev`, `test`, `prod`), ciascuno con il proprio database PostgreSQL target e parametri runtime dedicati.

---

## 🌍 Panoramica degli Ambienti

| Ambiente | `APP_ENV` | Configurazione | Target Server Database | Database | Porta DB | Persistenza | Avvio & Migrazioni |
| :--- | :--- | :--- | :--- | :--- | :---: | :--- | :--- |
| **Sviluppo (`dev`)** | `dev` | `backend/.env.dev` | PostgreSQL locale (Docker) | `family-smart` | `5433` | Locale / Sviluppo | `dev.bat`, `alembic-dev.bat` |
| **Test (`test`)** | `test` | `backend/.env.test` | PostgreSQL 17 su LXC Proxmox (`192.168.11.15`, utente isolato `vita_test`) | `test-smart` | `5432` | Persistente (Test isolato) | `test.bat`, `alembic-test.bat` |
| **Produzione (`prod`)** | `prod` | `/opt/vita/.env` (`chmod 600`) + [docker-compose.proxmox.yml](file:///c:/Users/Fabrizio/Desktop/app/smart/v14/docker-compose.proxmox.yml) | PostgreSQL 17 su LXC Proxmox (`192.168.11.15`, utente non-superuser `vita_app`) | `family-smart` | `5432` | Persistente (Produzione) | [deploy_proxmox.sh](file:///c:/Users/Fabrizio/Desktop/app/smart/v14/deploy_proxmox.sh) *(migrazioni applicate dal container al deploy; `/health` attivo, `/docs` chiuso)* |

> [!WARNING]
> **Script QNAP Legacy Disattivati**: `prod.bat`, `alembic-prod.bat` e `deploy_nas.sh` puntavano al vecchio ambiente di produzione sul NAS QNAP (`192.168.11.20:5432/family-smart`, dismesso al cutover Proxmox) e sono stati **disattivati intenzionalmente** (escono subito con errore esplicito) per impedire scritture o migrazioni accidentali sul server sbagliato.

> [!IMPORTANT]
> **Isolamento Ruoli PostgreSQL 17 (`192.168.11.15`) e `REVOKE CONNECT` da `PUBLIC`**:
> - Sul server `192.168.11.15:5432` coesistono `"family-smart"` (produzione) e `"test-smart"` (test/benchmark), entrambi con **`REVOKE CONNECT, TEMPORARY ON DATABASE ... FROM PUBLIC;`**.
> - **Ruoli attivi e principio del minimo privilegio (`v15.9.14`)**:
>   - **`vita_app`** (`NOSUPERUSER NOCREATEDB NOCREATEROLE NOINHERIT`): utente applicativo usato da `vita_backend` (configurato in `/opt/vita/.env`), proprietario dei soli oggetti nello schema `public` di `"family-smart"`, senza alcun accesso a `"test-smart"` né a `postgres`.
>   - **`vita_readonly`** (`NOSUPERUSER`, `default_transaction_read_only = on`): utente dedicato a `pg_dump` e verifiche diagnostiche in sola lettura su `"family-smart"` (con `GRANT CONNECT` esplicito e nessun accesso a `"test-smart"`).
>   - **`vita_test`** (`NOSUPERUSER NOCREATEDB NOCREATEROLE NOINHERIT`): proprietario esclusivo di `"test-smart"`, senza alcun accesso a `"family-smart"`.
>   - **`"PostGre"`** (`SUPERUSER`): account esclusivamente amministrativo DBA con password separata (mai salvata sull'LXC dell'app). Il vecchio ruolo inutilizzato `postgre` (tutto minuscolo) ha `NOLOGIN`.
> - **Regola per le Migrazioni Alembic**: poiché `vita_app` e `vita_test` non sono superuser, **nessuna migrazione Alembic deve mai richiedere privilegi `SUPERUSER`** (vietati `CREATE EXTENSION`, `ALTER SYSTEM`, `COPY ... PROGRAM` dentro Alembic).
> - **Regola per nuovi ruoli PostgreSQL**: poiché `PUBLIC` non concede più `CONNECT`, qualsiasi futuro ruolo dovrà ricevere esplicitamente **`GRANT CONNECT ON DATABASE "<db>" TO <nome_ruolo>;`**.

---

## ⚙️ Bootstrap Deterministico delle Variabili d'Ambiente

Il caricamento delle configurazioni avviene all'avvio in modo deterministico tramite [backend/core/env.py](file:///c:/Users/Fabrizio/Desktop/app/smart/v14/backend/core/env.py):

1. `env.py` viene importato in cima a [backend/main.py](file:///c:/Users/Fabrizio/Desktop/app/smart/v14/backend/main.py) prima di qualunque altro modulo.
2. Legge la variabile d'ambiente `APP_ENV` (default `dev`).
3. Carica l'eventuale file `backend/.env.<APP_ENV>` con `override=False` (le variabili già passate al processo o al container Docker hanno **sempre la precedenza**).
4. [backend/core/settings.py](file:///c:/Users/Fabrizio/Desktop/app/smart/v14/backend/core/settings.py) valida e converte i valori in un oggetto tipizzato tramite `Pydantic BaseSettings`.

---

## 🚀 Avvio Rapido & Flussi Operativi

- **Ambiente di Sviluppo Locale (`dev`)**:
  ```cmd
  dev.bat
  ```
  Avvia il backend FastAPI e il frontend Vite (`http://localhost:5173`) usando `APP_ENV=dev`.

- **Ambiente di Test (`test-smart` su PostgreSQL 17 Proxmox — utente isolato `vita_test`)**:
  ```cmd
  test.bat
  ```
  Avvia il backend FastAPI su `http://localhost:8014` (`APP_ENV=test`, collegato a `192.168.11.15:5432/test-smart` tramite il ruolo dedicato non-superuser `vita_test`, senza alcun permesso su `family-smart`) e il frontend Vite su `http://localhost:5173`. Per riallineare `test-smart` a una copia fresca della produzione: `python -m backend.scripts.setup_test_smart_proxmox --refresh`.

- **Ambiente di Produzione (Proxmox `192.168.11.14` + DB `192.168.11.15`)**:
  - Compilazione pacchetti sul PC Windows: `.\build_all.ps1` (Docker `.tar` + APK Android allineati) oppure `.\deploy_build_pc.ps1` (rilascio solo-server: aggiorna `serverVersion` mantenendo invariata `apkVersion` in `version.json` per non mostrare il popup d'aggiornamento APK sui telefoni).
  - Segreti sul server (`192.168.11.14`): conservati esclusivamente fuori da Git e fuori dalle immagini Docker in **`/opt/vita/.env`** (`chmod 600`, incluso `NAS_PASSWORD` per `auto_backup.sh`, `SECRET_KEY` immutabile per JWT/OAuth e per le sotto-chiavi `HKDF-SHA256` separate di Time Capsule e anonimizzazione/cursori Spesa, con eventuale override indipendente tramite `TIME_CAPSULE_ENCRYPTION_KEY` e `SHOPPING_ANON_ENCRYPTION_KEY`) e **`/opt/vita/firebase-service-account.json`** (`chmod 600`, montato `:ro`).
  - Rilascio su Proxmox (`192.168.11.14`): esecuzione di `bash deploy_proxmox.sh`, che verifica almeno **3 GB liberi** su `/` e `/var/lib/docker` e i permessi `600` dei segreti in `/opt/vita/`, carica le immagini `.tar`, allinea Alembic sul PostgreSQL 17 (`192.168.11.15:5432/family-smart` come `vita_app`), avvia `docker-compose.proxmox.yml`, verifica **`HTTP 200` su `http://127.0.0.1:8000/health`** (`/docs` è chiuso in produzione) e pulisce le sole immagini `<none>` senza tag (`docker image prune -f`, mai `-a`) stampando `df -h /` (vedi [MIGRAZIONE_PROXMOX.md](file:///c:/Users/Fabrizio/Desktop/app/smart/v14/docs/MIGRAZIONE_PROXMOX.md)).

---

## 🗄️ Gestione Migrazioni Database (Alembic)

- **Sviluppo**: `alembic-dev.bat upgrade head`
- **Test (`test-smart`)**: `alembic-test.bat upgrade head` *(usato anche per generare e collaudare nuove revisioni)*
- **Produzione (`family-smart` su Proxmox)**: **nessuno script `.bat` da Windows** — le migrazioni vengono eseguite automaticamente dal container `vita_backend` durante il deploy su Proxmox (`deploy_proxmox.sh` / entrypoint container). Ogni migrazione deve essere additiva e retrocompatibile con la versione backend precedente (regola Expand/Contract in [AGENTS.md](file:///c:/Users/Fabrizio/Desktop/app/smart/v14/AGENTS.md)).
