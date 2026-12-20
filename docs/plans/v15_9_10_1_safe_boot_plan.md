# Piano `v15.9.10.1` — Installazione & Avvio Sicuro Backend (`container_entrypoint.py` + `deploy_proxmox.sh`)

> [!IMPORTANT]
> **Stato: Approvato con prescrizioni — NESSUN CODICE prima della pubblicazione di `v15.9.10`**
> - Lo sviluppo avverrà nel worktree interno al progetto `c:\Users\Fabrizio\Desktop\app\smart\v14\scratch\worktree-15-9-10-1` **solo dopo** che la `v15.9.10` sarà stata pubblicata e committata su `main`.
> - La `v15.9.10.1` verrà pubblicata **prima** di iniziare la `v15.9.11` (`user_series_progress`).

---

## 1. Audit Completo dei File `.env*` nell'Immagine `vxame14_backend` (Verifica Pre-`.dockerignore`)

Ispezione eseguita in sola lettura sull'immagine reale `vxame14_backend:latest` (`sha256:b04951186203...`) confrontata con `docker-compose.proxmox.yml` e con tutte le letture di configurazione in `backend/` (nessun valore esposto):

### A. File `.env*` oggi copiati dentro `/app` da `COPY . .`
1. `/app/backend/.env.prod` *(l'unico letto in produzione, perché `docker-compose.proxmox.yml` imposta `APP_ENV=prod` e `backend/core/env.py` esegue `load_dotenv(".env.prod", override=False)`)*
2. `/app/backend/.env.dev` *(ignorato quando `APP_ENV=prod`)*
3. `/app/backend/.env.test` *(ignorato quando `APP_ENV=prod`)*
4. `/app/backend/.env.prod.foggia` e `/app/backend/.env.prod.vieste` *(mai caricati dal codice)*
5. `/app/frontend/.env`, `/app/frontend/.env.example`, `/app/frontend/.env.mobile` *(mai letti dal backend)*

### B. Confronto Completo di Tutte le Variabili Lette dal Backend in Produzione

| Variabile | In `docker-compose.proxmox.yml`? | In `/app/backend/.env.prod`? | Default nel codice (`Settings` / `os.environ`) | Da dove la legge OGGI la produzione (`override=False`)? |
| :--- | :---: | :---: | :--- | :--- |
| `APP_ENV` | **Sì** | Sì | `"dev"` | `docker-compose.proxmox.yml` |
| `DATABASE_URL` | **Sì** | Sì | *(obbligatoria)* | `docker-compose.proxmox.yml` |
| `SECRET_KEY` *(firma JWT + chiave derivata `time_capsules`!)* | **Sì** (`${SECRET_KEY:-...}`) | Sì | *(obbligatoria se `!= dev`)* | `docker-compose.proxmox.yml` *(o `.env` di Compose sul server se `SECRET_KEY` è esportata)* |
| `ALGORITHM` | **Sì** | Sì | `"HS256"` | `docker-compose.proxmox.yml` |
| `ACCESS_TOKEN_EXPIRE_MINUTES` | **Sì** | Sì | `60` | `docker-compose.proxmox.yml` |
| `REFRESH_TOKEN_EXPIRE_DAYS` | **Sì** | Sì | `7` | `docker-compose.proxmox.yml` |
| `DB_POOL_RECYCLE` | **Sì** | Sì | `1800` | `docker-compose.proxmox.yml` |
| `DB_POOL_TIMEOUT` | **Sì** | Sì | `30` | `docker-compose.proxmox.yml` |
| `DEFAULT_MAX_SUBTASK_DEPTH` | **Sì** | Sì | `3` | `docker-compose.proxmox.yml` |
| `GOOGLE_CLIENT_ID` | **Sì** | Sì | `None` | `docker-compose.proxmox.yml` |
| `GOOGLE_CLIENT_SECRET` | **Sì** | Sì | `None` | `docker-compose.proxmox.yml` |
| `GOOGLE_REDIRECT_URI` | **Sì** | Sì | `http://localhost:8000/...` | `docker-compose.proxmox.yml` |
| `TMDB_API_KEY` | **Sì** | Sì | `None` | `docker-compose.proxmox.yml` |
| `TMDB_READ_ACCESS_TOKEN` | **Sì** | Sì | `None` | `docker-compose.proxmox.yml` |
| `BIG_BOOK_API_KEY` | **Sì** | Sì | `None` | `docker-compose.proxmox.yml` |
| `GOOGLE_BOOKS_API_KEY` | **Sì** | Sì | `None` | `docker-compose.proxmox.yml` |
| `FIREBASE_CREDENTIALS_PATH` | **Sì** | No | `"firebase-service-account.json"` | `docker-compose.proxmox.yml` |
| `DB_POOL_SIZE` | **No** | **Sì** | `10` *(identico a `.env.prod`)* | **Oggi da `/app/backend/.env.prod`** (poi fallback `Settings` = `10`) |
| `DB_MAX_OVERFLOW` | **No** | **Sì** | `20` *(identico a `.env.prod`)* | **Oggi da `/app/backend/.env.prod`** (poi fallback `Settings` = `20`) |
| `DEFAULT_HABIT_LOG_LOOKBACK_DAYS` | **No** | **Sì** | `30` *(identico a `.env.prod`)* | **Oggi da `/app/backend/.env.prod`** (poi fallback `Settings` = `30`) |
| `DEFAULT_COMPLETED_TASK_LOOKBACK_DAYS` | **No** | **Sì** | `90` *(identico a `.env.prod`)* | **Oggi da `/app/backend/.env.prod`** (poi fallback `Settings` = `90`) |
| `PASSWORD_MIN_LENGTH` | **No** | **Sì** | `5` *(identico a `.env.prod`)* | **Oggi da `/app/backend/.env.prod`** (poi fallback `Settings` = `5`) |
| `PASSWORD_MAX_LENGTH` | **No** | **Sì** | `128` *(identico a `.env.prod`)* | **Oggi da `/app/backend/.env.prod`** (poi fallback `Settings` = `128`) |
| `TIME_CAPSULE_ENCRYPTION_KEY` | No | No | `None` → **deriva Fernet da `SECRET_KEY`!** (`time_capsules/crypto.py:45`) | Derivata da `SECRET_KEY` |
| `DEFAULT_PRICE_STATS_LOOKBACK_DAYS` | No | No | `365` | Default `Settings` (`365`) |
| `UPLOAD_DIR` | No | No | `"uploads"` | Default `Settings` (`"uploads"`) |
| `BACKUP_STORAGE_DIR` | No | No | `"/app/backups"` | Default `os.environ.get` (`"/app/backups"`) |

*(Nota: non esiste alcuna variabile SMTP nel backend).*

### C. Strategia Sicura a 2 Fasi (Coordinata con `INFRA-003`)
1. **Nella `v15.9.10.1` NON aggiungiamo ancora `backend/.env.prod` a `.dockerignore`** (possiamo escludere subito solo `backend/.env.test`, `backend/.env.dev`, `backend/.env.prod.*` e `frontend/.env*`, che non vengono mai letti da `APP_ENV=prod`, oppure rimandare l'intera regola `.env*` in `.dockerignore` a `INFRA-003`).
2. **In `INFRA-003` (Spostamento segreti sul server Proxmox + `.dockerignore` completo)**:
   - Creiamo sul server Proxmox (`/opt/vita/.env`, permessi `chmod 600`, mai tracciato da Git) il file completo con **tutte le 23 variabili** (le 17 già in `docker-compose.proxmox.yml` + le 6 soglie numeriche `DB_POOL_SIZE`, `DB_MAX_OVERFLOW`, `DEFAULT_HABIT_LOG_LOOKBACK_DAYS`, `DEFAULT_COMPLETED_TASK_LOOKBACK_DAYS`, `PASSWORD_MIN_LENGTH`, `PASSWORD_MAX_LENGTH`), referenziandolo in `docker-compose.proxmox.yml` tramite `env_file: [ ./.env ]`.
   - **Attenzione critica su `SECRET_KEY` e `TIME_CAPSULE_ENCRYPTION_KEY`**: `SECRET_KEY` non firma solo i JWT (la cui modifica disconnetterebbe tutti gli utenti), ma in `backend/domains/time_capsules/crypto.py:45` viene usata anche per derivare la chiave Fernet delle Capsule Temporali quando `TIME_CAPSULE_ENCRYPTION_KEY` non è impostata! Quindi in `/opt/vita/.env` va **copiato l'identico valore attuale di `SECRET_KEY`** in uso su Proxmox (e, se in futuro si vorrà ruotare `SECRET_KEY` per invalidare i JWT, basterà prima salvare la vecchia chiave in `TIME_CAPSULE_ENCRYPTION_KEY` per non perdere la decifratura delle capsule sigillate!).
   - Solo **dopo** che `/opt/vita/.env` è attivo e verificato su Proxmox, aggiungiamo `.env` / `.env.*` / `backend/.env*` a `.dockerignore` e rimuoviamo i segreti hardcoded da `docker-compose.proxmox.yml`.

---

## 2. Verifica Endpoint di Salute (`Health Check`) in Produzione

Verificato in sola lettura contro il server Proxmox reale (`192.168.11.14`):
- **`GET http://192.168.11.14:8000/docs` → `HTTP 200` (`1.007 byte`)**: **è attivo in produzione**, è già esentato dal middleware in `BOOT_PUBLIC_PATHS` (`system_boot/guards.py:21`) e risponde solo quando FastAPI/Uvicorn ha completato il `lifespan` ed è pronto ad accettare traffico HTTP.
- *Perché scartiamo le alternative*: `/version.json` (`:8181/version.json`) è servito direttamente da Nginx (`vita_frontend`) anche se `vita_backend` è spento; `/api/system-boot/status` è una `POST` con body obbligatorio.
- In `deploy_proxmox.sh` useremo quindi **`curl -fsS http://127.0.0.1:8000/docs >/dev/null`** (con retry fino a 15 secondi).

---

## 3. Architettura Entrypoint, Deploy Zero-Downtime & Comportamento su Riavvio LXC

### A. Flusso durante `deploy_proxmox.sh` (Deploy manuale di una nuova versione)
1. **`[4/5]` Migrazione Pre-Flight in container one-shot (mentre il vecchio `vita_backend` è ancora attivo!)**:
   ```bash
   docker compose -f "$COMPOSE_FILE" run --rm --no-deps backend \
     python -m backend.scripts.container_entrypoint --migrate-only
   ```
   - Se la migrazione fallisce (es. guardia pre-flight o errore SQL), il container temporaneo esce con `exit 1`, lo script `deploy_proxmox.sh` si interrompe subito e **il vecchio `vita_backend` non viene mai spento** (zero disservizio per gli utenti).
2. **`[5/5]` Switch dei container e check `/docs`**:
   - Solo dopo `exit 0` del passo `[4/5]`, `deploy_proxmox.sh` esegue `docker compose -f "$COMPOSE_FILE" up -d --remove-orphans` e verifica `curl -fsS http://127.0.0.1:8000/docs >/dev/null`.

### B. Matrice di `backend/scripts/container_entrypoint.py`
All'avvio stampa sempre `[BOOT] Host=<host>:<port> | DB=<db> | DB_Rev=<db_revs> | Image_Head=<img_heads>` usando `make_url(url).render_as_string(hide_password=True)` (`***`):
1. **`DB_Rev == Image_Head`**: nessuna migrazione da eseguire → avvia subito `os.execvp("uvicorn", ...)` (`PID 1`).
2. **`DB_Rev` nota in `ScriptDirectory` e antenata di `Image_Head`**: esegue `command.upgrade(alembic_cfg, "head")` prima di aprire `:8000`.
3. **`DB_Rev` NON presente in `ScriptDirectory` (rollback a immagine precedente con DB più avanti)**: grazie alla regola di migrazioni solo additive, **non si blocca** con `Can't locate revision`, stampa `[BOOT][COMPAT] WARNING: DB alla revisione <DB_Rev> più recente dell'immagine (<Image_Head>), avvio in compatibilità additiva` ed esegue `uvicorn` (o `exit 0` se `--migrate-only`).
4. **Pulizia `system_boot/migrations.py`**: rimozione del blocco `except Exception: command.stamp(alembic_cfg, "head")` e mascheramento password nel log.

### C. Comportamento su Riavvio Autonomo del Container / Reboot LXC (`restart: unless-stopped`)
- **Caso normale (99,9% dei riavvii LXC)**: il DB è già a `Image_Head` (o a una revisione additiva più recente); l'entrypoint lo verifica in pochi millisecondi e avvia `uvicorn`. Se PostgreSQL (`192.168.11.15`) si sta ancora avviando dopo un reboot generale di Proxmox e non risponde subito, il container esce e Docker lo riavvia con backoff finché PostgreSQL non è online.
- **Caso anomalo (migrazione pendente che fallisce durante un riavvio autonomo)**:
  - L'entrypoint **non avvia `uvicorn`** ed esce con codice `1`;
  - Con `restart: unless-stopped`, Docker entra in un **ciclo di riavvii con backoff esponenziale** (fino a 1 tentativo ogni ~60s), mentre `vita_frontend` (Nginx) restituisce `502 Bad Gateway` sulle chiamate API (evitando scritture parziali o errori `500` incoerenti su uno schema a metà).
  - Per rendere immediata la diagnosi e la risoluzione, il log `[BOOT][FATAL]` stamperà esplicitamente le istruzioni operative:
    ```text
    [BOOT][FATAL] Migrazione Alembic fallita (DB=<host>/<db>, DB_Rev=<rev>, Target=<head>): <errore>
    [BOOT][AZIONE RICHIESTA] Il backend NON e' stato avviato per proteggere l'integrita' dei dati (Docker riprovera' in automatico).
      1) Ispeziona i log completi:   docker logs --tail 100 vita_backend
      2) Verifica stato DB/Alembic:  docker compose -f docker-compose.proxmox.yml run --rm --no-deps --entrypoint alembic backend current
      3) Per ripristinare subito il servizio: risolvi la causa segnalata sopra oppure ricarica il .tar della versione backend precedente (che partira' in modalita' [BOOT][COMPAT]).
    ```

---

## 4. Test Automatici Previsti (`backend/tests/test_container_entrypoint.py`)
1. Mascheramento password (`***`) in tutti i log `[BOOT]`, `[BOOT][COMPAT]` e `[BOOT][FATAL]`.
2. Upgrade normale `rev_A -> rev_B` prima di `execvp("uvicorn")`.
3. Errore migrazione → `SystemExit(1)`, nessun `uvicorn` avviato, nessun `stamp("head")`, messaggio `[BOOT][AZIONE RICHIESTA]` presente nei log.
4. Immagine più vecchia del DB (`DB_Rev` sconosciuta) → log `[BOOT][COMPAT]` e avvio regolare sia in modalità server sia con `--migrate-only`.
5. DB vuoto iniziale (`EMPTY`) → delega pulita a `system_boot`.
