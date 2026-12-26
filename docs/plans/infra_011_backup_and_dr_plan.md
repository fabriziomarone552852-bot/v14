# Piano INFRA-011 — Sistema Backup Completo, Cifratura Off-Site & Disaster Recovery

**Data**: 26 Dicembre 2026 (Rev. 2 — Decisioni Utente Integrate)  
**Target**: **`v15.9.17.1` solo-server** (`INFRA-011`, prima della `v15.9.18`; `apkVersion` invariata `15.9.17`, `apkVersionCode` invariata `17`, 0 migrazioni DB)  
**Vincoli**: zero modifiche ai backup esistenti (esclusi categoricamente dalla rotazione `pre_v15_9_*.dump` e `conserva_*`), nessuna operazione in produzione senza approvazione esplicita dell'utente, consegna in due parti (Parte 1: codice, script e prove di ripristino; Parte 2: procedura guidata passo-passo chiavi `age`, Google Drive `rclone`, Healthchecks, `crontab`).

---

## 1. Analisi Completezza: Perché ~37.000 Record in Produzione vs 223.401 su `test-smart`

Audit in sola lettura su `test-smart` (`62` tabelle in `public`, `223.459` righe totali, `78,73 MB` su disco PostgreSQL):

### A. Differenza `~37.000` vs `223.401`
La differenza di **`+185.000` record** è dovuta quasi interamente ai dati sintetici dell'utente di benchmark **`stress_series`** (`id = 8`) creati su `test-smart`:
- `tmdb_episodes` (`series_tmdb_id >= 9000000`): **`100.000`** righe
- `tv_user_episode_logs` (`user_id = stress_series`): **`80.500`** righe
- `tmdb_series` (`tmdb_id >= 9000000`): **`1.500`** righe
- `user_series_tracking` (`user_id = stress_series`): **`1.500`** righe
- `user_series_progress` (`user_id = stress_series`): **`1.500`** righe
- **Totale sintetico**: **`185.000`** righe (+ `1` riga utente `stress_series`).
- Sottraendo le `185.000` righe sintetiche restano **`38.458` righe reali**, coerenti con le **`~37.000`** righe del backup notturno di produzione (lo scarto residuo di ~1.400 righe è dato dalle righe di `user_series_progress` popolate e dai record di test su `test-smart`).

### B. Cosa manca oggi nel backup `.json.gz` (`backend/core/backup_manager.py`)
1. **Tabella esclusa (`1` su `62`)**:
   - **`alembic_version`** (`1` riga) — assente da `Base.metadata`, quindi non viene mai salvata.
2. **Colonne fisiche del DB silenziosamente scartate (`3` colonne — analisi di dettaglio)**:
   - `tv_user_series_logs.viewing_platform` (`VARCHAR(100)`): **`0` righe valorizzate su `450`** su `test-smart`. Colonna legacy della migrazione `a007ba13ba83`, sostituita poi da `viewing_platform_id` su `tv_user_episode_logs` (`b3c4d5e6f7a8`); il `drop_column` in `9887b53d6bfe` fu commentato per prudenza.
   - `user_book_tracking.custom_title` (`VARCHAR(300)`) e `user_book_tracking.custom_authors` (`JSON`): **`0` righe totali** in `user_book_tracking` su `test-smart`. Create dalla migrazione `z5a6b7c8d9e0_add_book_custom_title_authors.py` (13/12/2026) e poi omesse dal modello `UserBookTracking` quando la personalizzazione titolo/autore edizione fu rimandata (nota utile per la `v15.10.0` Libri: le colonne esistono già nel DB).
3. **Oggetti strutturali PostgreSQL del tutto assenti dal `.json.gz`**:
   - Definizione DDL di tutte le **`62` tabelle** (tipi, `DEFAULT`, `NOT NULL`, `CHECK`, `UNIQUE`, chiavi esterne `ON DELETE CASCADE / SET NULL`);
   - **`250` indici** (compresi gli indici parziali e `uq_tmdb_episodes_series_season_ep`);
   - **`10` trigger** e **`10` funzioni PL/pgSQL** (sistema `user_series_progress` + interruttore d'emergenza);
   - **`55` sequenze** (stato esatto `last_value` / `is_called`);
   - **Ownership e permessi dei ruoli** (`vita_app`, `vita_readonly`, `REVOKE CONNECT FROM PUBLIC`);
   - **Coerenza transazionale**: oggi `.json.gz` esegue 61 `SELECT` separati senza snapshot `REPEATABLE READ`, e un `except Exception: continue` salta silenziosamente una tabella in caso di errore.

### C. Correzione pianificata
- **`pg_dump --format=custom` (`.dump`)** diventa il **backup primario completo al 100%** (snapshot `REPEATABLE READ` atomico, tutte le `62` tabelle, tutte le colonne, `alembic_version`, `250` indici, `10` trigger, `10` funzioni, `55` sequenze, tutti i vincoli).
- **`backup_manager.py` (`.json.gz`)** viene corretto per leggere **tutte le `62` tabelle e tutte le colonne fisiche** dello schema `public` tramite reflection SQLAlchemy in un'unica transazione `REPEATABLE READ`, **fallendo esplicitamente** in caso di errore su qualsiasi tabella (niente più salti silenziosi) e supportando anche la cartella `monthly`.

---

## 2. Doppio Formato nel Backup Notturno (`pg_dump` + `.json.gz`)

Ogni esecuzione di `auto_backup.sh` (`daily`, `weekly`, `monthly`) creerà in locale (con `umask 077` → file `600`, cartelle `700`):
1. **`backup_vita_YYYYMMDD_HHMMSS.dump`** — `pg_dump --format=custom --compress=6` su `"family-smart"` usando `DATABASE_URL` letto da `/opt/vita/.env` in subshell (zero password in `ps aux` e nei log), usando `pg_dump` 17 nativo (`postgresql-client-17` su LXC, ~15 MB) con fallback al container `postgres:17-alpine`. Subito dopo esegue **`pg_restore --list`** per verificare che il file non sia troncato o corrotto.
2. **`backup_vita_YYYYMMDD_HHMMSS.json.gz`** — copia secondaria portabile creata nel container `vita_backend` (ora con tutte le 62 tabelle/colonne).
3. **`backup_vita_YYYYMMDD_HHMMSS.sha256`** — impronte SHA-256 di entrambi i file.

---

## 3. Prova Reale di Ripristino da Zero (PostgreSQL 17 Temporaneo)

Prima della consegna, su un container Docker **`postgres:17-alpine` vuoto sul PC** (usando un backup reale estratto da **`test-smart`**, senza toccare la produzione né i backup esistenti):
1. **Ripristino completo da `.dump`**:
   - Creazione da zero del DB e dei ruoli `vita_app` (non-superuser, owner di `public`) e `vita_readonly` (`REVOKE CONNECT FROM PUBLIC`, `GRANT CONNECT` espliciti).
   - Esecuzione `pg_restore` con `vita_app`.
   - **Confronto automatico 1:1** contro `test-smart` su: numero di righe e hash del contenuto di tutte le `62` tabelle, stato di tutte le `55` sequenze, elenco dei `250` indici, vincoli (`PK`/`FK`/`UNIQUE`/`CHECK`), `10` trigger, `10` funzioni e permessi dei ruoli.
   - **Avvio reale dell'app** collegata a quel PostgreSQL 17 temporaneo e verifica end-to-end: **login** (`fap_distro` e `dana.darc`), **spunta e rimozione spunta di un episodio Serie TV** (incluso funzionamento trigger `user_series_progress`), **Spesa** (lettura + scrittura articolo/lista) e **Agenda** (lettura Giorno/Anno + creazione/rimozione task ed evento).
2. **Ripristino completo da `.json.gz`** in un secondo PostgreSQL 17 vuoto:
   - Schema inizializzato con `alembic upgrade head`, poi `restore_full_database_backup` (verificando anche la gestione delle FK auto-referenziali `tasks.parent_id` e `users.deleted_by_user_id` e dei trigger attivi durante il restore).
   - Stesso confronto automatico 1:1 e **tabella esplicita di ciò che manca o differisce** rispetto al `.dump`.

---

## 4. Conservazione, Permessi & Spazio Disco

| Fascia | `cron` (server in **UTC**) | Ora italiana reale (**Inverno CET** / **Estate CEST**) | Copie (Locale / NAS / Drive) | Contenuto |
| :--- | :--- | :--- | :---: | :--- |
| **`daily`** | `30 0 * * *` (`00:30 UTC`) | **`01:30`** inverno / **`02:30`** estate | **14** | DB (`.dump` + `.json.gz` + `.sha256`) + `.dump.age` su Drive |
| **`weekly`** | `0 1 * * 0` (`01:00 UTC` dom) | **`02:00`** inverno / **`03:00`** estate | **8** | DB + `uploads/` + bundle segreti cifrato `.age` |
| **`monthly`** | `30 1 1 * *` (`01:30 UTC` 1° mese) | **`02:30`** inverno / **`03:30`** estate | **12** | DB + `uploads/` + bundle segreti cifrato `.age` |
| **Test ripristino** | `0 4 2 * *` (`04:00 UTC` 2 del mese) | **`05:00`** inverno / **`06:00`** estate | — | `verify_backup_restore.sh` su PG17 effimero isolato |

> **Verifica anti-collisione con il controllo Serie TV (`04:15 Europe/Rome`)**: `04:15 Europe/Rome` corrisponde a **`03:15 UTC` d'inverno** e **`02:15 UTC` d'estate**. Tutti i backup (`00:30–01:30 UTC`) terminano almeno `45 min–2h45m` prima del controllo Serie TV, e il test mensile (`04:00 UTC`) parte sempre almeno `45 min–1h45m` dopo, sia con ora solare sia con ora legale.

- **Guardia rotazione & protezione file manuali**:
  - La rotazione rimuove i file vecchi **solo DOPO** la creazione, la verifica `pg_restore --list` e il controllo dimensione (`>= 50%` del backup buono precedente e `> 0` byte). In caso di anomalia dimensione, il file sospetto viene messo in quarantena (`*.suspect`), i vecchi backup buoni restano intatti e parte `SYSTEM_ALERT` (`--stage size_anomaly`).
  - La rotazione matcha **esclusivamente** i nomi gestiti (`backup_vita_YYYYMMDD_HHMMSS.*` e `vita_*_YYYYMMDD_HHMMSS.*.age`) ed **esclude categoricamente** `pre_v15_9_*.dump`, `conserva_*` e qualsiasi file manuale.
- **Indipendenza delle destinazioni**: se fallisce la replica NAS, la copia su Google Drive parte comunque; se fallisce Drive, la replica NAS prosegue comunque; la copia locale resta sempre intatta.
- **Permessi**: `chmod 700` su tutte le cartelle `backups/` e `/opt/vita`; `chmod 600` su tutti i file di backup, checksum, chiavi e file stato (`umask 077` in testa allo script + `os.chmod(..., 0o600)` in `backup_manager.py`).
- **Spazio necessario (misurato realmente su dataset equivalente a produzione, `36.745` righe senza `stress_series`)**:
  - Singola copia: `.dump` = **`4,41 MB`** (`9,09 s`) + `.json.gz` = **`4,26 MB`** (`14,26 s`) → totale **`8,67 MB`** per esecuzione.
  - **`34` copie totali** (`14 + 8 + 12`): **`~294,9 MB`** in locale e sul NAS (**1,7%** del disco da `17 GB` dell'LXC 103); **`~149,9 MB`** su Google Drive (`.dump.age` soli, **~1%** di uno spazio gratuito da `15 GB`).
  - Su `test-smart` con `stress_series` (`223.459` righe, ~6× la produzione): `.dump` = **`7,33 MB`**, `.dump.age` = **`7,33 MB`**, `.json.gz` = **`7,55 MB`**.
  - `uploads/` (oggi ~1,3 MB in copia locale; anche crescendo a 100 MB): spazio totale locale **< 1 GB**.
  - **Guardia spazio disco**: prima di scrivere, `auto_backup.sh` controlla che su `/` restino almeno **`500 MB`** liberi (altrimenti si ferma senza saturare l'LXC e invia `SYSTEM_ALERT`).

---

## 5. Copia Fuori Casa (Google Drive) — Cifratura Lato Server & Permessi Minimi

### A. Cifratura prima dell'invio (`age` — Opzione consigliata)
- **Perché `age`**: strumento moderno, standard, un solo eseguibile open-source disponibile su Linux/Windows/macOS, senza le complessità di GPG.
- **Architettura a chiave pubblica/privata (massima sicurezza)**:
  - Con `age-keygen` si genera **una sola volta** una coppia di chiavi:
    - **Chiave pubblica** (`age1...`) → salvata sull'LXC in `/opt/vita/backup.age.pub` (`chmod 600`). Serve **solo per cifrare**, **non può mai decifrare**.
    - **Chiave privata** (`AGE-SECRET-KEY-1...`) → **NON sta sul server**! Va salvata **nel tuo gestore di password** (più opzionale copia cartacea in casa/luogo sicuro).
  - **Vantaggio**: anche se qualcuno violasse sia il server Proxmox sia Google Drive, non potrebbe comunque leggere i backup cifrati. E se il server muore, ti basta la riga salvata nel tuo gestore password per decifrare tutto da qualunque PC.

### B. Google Drive confinato alla SOLA cartella dei backup (`rclone` + `drive.file` + Cestino)
- **Scelta approvata**: **`rclone`** con file di configurazione dedicato `/opt/vita/rclone.conf` (`chmod 600`), client OAuth2 separato da quello degli APK e scope **`drive.file`** (accesso limitato alla sola cartella `Vita-Backups-Encrypted/`, zero accesso al resto del Drive), stato pubblicazione OAuth **"In produzione"** (evita la scadenza a 7 giorni del refresh token).
- **Eliminazioni sempre nel Cestino**: ogni rotazione remota usa **`--drive-use-trash=true`** (`rclone deletefile`, **mai** `--drive-use-trash=false` né `purge`), così i file ruotati passano dal Cestino di Google Drive e non sono mai eliminati in modo definitivo immediato.
- **Prova di decifratura obbligatoria** (Parte 2): prima di fidarsi, l'utente genera la coppia di chiavi `age` sul proprio PC (la chiave privata non tocca mai il server, la chat o i log), la salva nel gestore password e verifica realmente la decifratura di un file di prova.

---

## 6. Inclusione `uploads/` e Salvataggio Sicuro di `/opt/vita/.env` + Firebase

- **`uploads/`**:
  - Replica incrementale sul NAS QNAP (`//192.168.11.20/VitaBackups/uploads`) nel backup `weekly` e `monthly`.
  - Archivio compresso e cifrato **`vita_uploads_YYYYMMDD_HHMMSS.tar.gz.age`** caricato su Google Drive nel `weekly` (`8` copie) e `monthly` (`12` copie).
- **Segreti essenziali per ricostruire tutto (`/opt/vita/.env`, `/opt/vita/firebase-service-account.json`, `docker-compose.proxmox.yml`, `crontab`)**:
  - **Livello 1 (Copia primaria manuale)**: salvati nel tuo **gestore di password** insieme alla chiave privata `age` (e a `smartagenda.keystore` / `keystore.properties`).
  - **Livello 2 (Bundle cifrato automatico `config/vita_config_YYYYMMDD.tar.gz.age`)**: creato in `/dev/shm` (`umask 077`, mai scritto in chiaro su disco persistente) e cifrato con la **chiave pubblica `age`** prima di finire su NAS e Google Drive (`12` copie) ogni settimana/mese (o quando cambia lo SHA-256 di `.env` o Firebase). Il token OAuth di Google Drive resta escluso dal bundle su Drive (si rigenera in 2 minuti).

---

## 7. Avvisi Automatici (Errori & Silenzio > 48 Ore)

Riuso completo di [`backend/scripts/notify_backup_failure.py`](file:///c:/Users/Fabrizio/Desktop/app/smart/v14/backend/scripts/notify_backup_failure.py) (`SYSTEM_ALERT` permanente sulla campanella + **Push Android** agli Admin):
1. **Avviso immediato su fallimento di qualsiasi fase** di `auto_backup.sh`: errore `pg_dump` / `pg_restore --list`, errore `.json.gz`, spazio disco `< 500 MB`, errore replica NAS SMB, errore cifratura `age`, errore upload/rotazione Google Drive.
2. **Avviso "nessun backup riuscito da oltre 48 ore" (Watchdog anti-silenzio)**:
   - A fine esecuzione `auto_backup.sh` aggiorna `/opt/docker-apps/vita/backups/.backup_status.json` (montato nel container come `/app/backups/.backup_status.json`, `chmod 600`) con timestamp dell'ultimo successo separato per **locale**, **NAS** e **Google Drive**.
   - Lo scheduler del backend ([`reminder_scheduler.py`](file:///c:/Users/Fabrizio/Desktop/app/smart/v14/backend/domains/notifications/reminder_scheduler.py)) controlla **1 volta al giorno alle `09:00` (`Europe/Rome`)** lo stato e l'età dell'ultimo `.dump` in `/app/backups/daily/`: se mancano backup riusciti (locali, NAS o off-site) da **> 48 ore**, invia `SYSTEM_ALERT` + Push Android (con deduplicazione 1 avviso/24h su `reminder_dispatches`, zero migrazioni).
   - *(Opzionale)*: supporto a `BACKUP_HEALTHCHECK_URL` in `/opt/vita/.env` (es. **Healthchecks.io** gratuito: 1 ping `curl` a fine backup riuscito che ti invia una mail anche se si spegne l'intero Proxmox!).

---

## 8. Controllo Automatico Mensile di Ripristinabilità (Zero Impatto su Produzione)

Nuovo script **`verify_backup_restore.sh`** (lanciabile a mano e schedulato in `cron` il **2 di ogni mese alle `04:00 UTC`** = `05:00 CET` / `06:00 CEST`, lontano dai backup `00:30–01:30 UTC` e dal controllo Serie TV `04:15 Europe/Rome`):
1. Controlla spazio libero (`>= 1,5 GB`) e verifica SHA-256 + `pg_restore --list` dell'ultimo `.dump` in `backups/daily/` (o `monthly/`).
2. Avvia un container Docker effimero **`postgres:17-alpine` completamente isolato** (`--rm`, `--network none`, nessuna porta esposta sull'host, volume temporaneo rimosso sempre via `trap EXIT`).
3. Crea i ruoli `vita_app` e `vita_readonly`, esegue il `pg_restore` completo, e verifica:
   - presenza di tutte le `62` tabelle (inclusa `alembic_version`), `10` trigger, `10` funzioni, indici e sequenze;
   - righe > 0 sulle tabelle chiave (`users`, `tasks`, `events`, `shopping_products`, `inventory_batch`, `tmdb_series`, `tv_user_episode_logs`, `tmdb_movies`);
   - lettura come `vita_readonly` e transazione `INSERT + ROLLBACK` come `vita_app`.
4. Distrugge il container temporaneo, scrive l'esito in `/app/backups/.restore_drill_status.json` e invia `SYSTEM_ALERT` + Push Android immediato se qualcosa fallisce (o salva `TUTTO OK` se riesce).

---

## 9. Guida Disaster Recovery in `docs/`

Nuovo manuale passo-passo per non programmatori **`docs/DISASTER_RECOVERY_GUIDE.md`** (*"Il server è morto: come riparto da zero"*):
- Lista breve di ciò che serve avere prima di iniziare (gestore password con chiave privata `age`, accesso a Google Drive / NAS, repository GitHub).
- Tabella scenari: **A)** errore dati nell'app, **B)** rottura solo PostgreSQL, **C)** rottura solo LXC App, **D)** **rottura totale server Proxmox (+ NAS)**.
- Comandi esatti pronti da incollare (zero password in chiaro), con **"Cosa devi vedere se è andato bene"** a ogni passo, fino al controllo finale `"TUTTO OK"` e prova login/app dal telefono.
- Mini-procedura semestrale (5 minuti dal PC) per verificare la decifratura reale di un `.age` scaricato da Google Drive con la chiave salvata nel gestore password.

---

## 10. Cosa Richiede una Build vs Cosa Sono Solo Script / Configurazioni

| Componente | Build App? | Note |
| :--- | :---: | :--- |
| `backend/core/backup_manager.py` + `backup_restore.py` (tutte 62 tabelle/colonne, `REPEATABLE READ`, `monthly`, `chmod 600`) | **Sì (solo server)** | `deploy_build_pc.ps1`, **`apkVersion` invariata**, 0 migrazioni DB |
| `backend/scripts/notify_backup_failure.py` + `backend/core/backup_watchdog.py` + `backend/scripts/verify_restore_parity.py` | **Sì (solo server)** | Inclusi nella stessa build solo-server (`v15.9.17.1`) |
| `frontend/.../AdminDatabaseBackupsCard.tsx` (supporto etichetta `monthly` nella lista admin) | **Sì (solo server)** | Stesso `deploy_build_pc.ps1` (nessun APK) |
| `auto_backup.sh` (`pg_dump` + `.json.gz` + `14/8/12` + `600/700` + `uploads` + `age` + NAS + Drive) | **No (solo script)** | Copiato via `scp` in `/opt/docker-apps/vita/` |
| `scripts/backup_ops_helper.py` + `scripts/backup_remote_sync.py` (rotazione, guardia dimensione, SMB NAS & `rclone` Drive Cestino) | **No (solo script)** | Copiati via `scp` in `/opt/docker-apps/vita/scripts/` |
| `verify_backup_restore.sh` (test mensile ripristino su PG17 effimero) | **No (solo script)** | Copiato via `scp` in `/opt/docker-apps/vita/` |
| Setup una tantum LXC (`postgresql-client-17`, `age`, `rclone`, chiavi, OAuth `drive.file`, `crontab`) | **No (solo server)** | Comandi PuTTY forniti passo passo nella Parte 2, lanciati da te |
| `docs/DISASTER_RECOVERY_GUIDE.md`, `docs/MIGRAZIONE_PROXMOX.md`, `.env.example`, `docs/BACKLOG.md` | **No (solo docs)** | Solo documentazione nel repo |

---

## 11. Checklist Prestazioni & Robustezza (`docs/PERFORMANCE_GUIDE.md`) — Verificata Pre-Build

- [x] **1. Richieste HTTP all'apertura**: N/A per gli script server; `0` nuove chiamate HTTP aggiunte all'apertura dell'app Web/Mobile (in `AdminDatabaseBackupsCard.tsx` aggiunto solo il badge `monthly` sui dati già caricati on-demand nella tab Admin Manutenzione).
- [x] **2. Query SQL per endpoint**: il watchdog `> 48h` ([`backend/core/backup_watchdog.py`](file:///c:/Users/Fabrizio/Desktop/app/smart/v14/backend/core/backup_watchdog.py)) gira **1 volta al giorno** (`09:00–09:09 Europe/Rome`) con `1` sola query `O(1)` di deduplicazione su `reminder_dispatches` (solo se scatta l'allarme); `backup_manager.py` esegue `1` `SELECT` per tabella in transazione `REPEATABLE READ` read-only (`test_async_db_guard_v15_9_16.py` 5/5 verde, nessuna regressione `async def`).
- [x] **3. Misure reali con molti dati (`test-smart` & equivalente produzione)**:
  - **`test-smart` (`223.459` righe, `62` tabelle)**: `pg_dump -Fc` = **`7,33 MB`** (`58,36 s` su LAN), `.dump.age` = **`7,33 MB`** (SHA-256 decifrato bit-for-bit identico), `.json.gz` = **`7,55 MB`** (`24,93–30,36 s`). Ripristino **Prova A (`pg_dump`)**: **`0` differenze** su `62` tabelle, `223.459` righe+hash, `55` sequenze, `250` indici, vincoli, `10` trigger, `10` funzioni, permessi ruoli + smoke test Uvicorn live (`fap_distro` + `dana.darc` + trigger `dirty_trigger_rows=1` + Spesa + Agenda = `200 OK`). Ripristino **Prova B (`.json.gz`)**: `61` tabelle / `223.458` righe / `55` sequenze ripristinate in `217,14 s`, documentate tutte le lacune strutturali (`alembic_version`, `10` trigger/funzioni, `23` diff indici, `3` colonne non-ORM).
  - **Equivalente produzione (`36.745` righe, `62` tabelle, senza `stress_series`)**: `pg_dump -Fc` = **`4,41 MB`** (`9,09 s`), `.json.gz` = **`4,26 MB`** (`14,26 s`); **`34` copie (`14/8/12`)** = **`~294,9 MB`** locale/NAS (**1,7%** disco LXC `17 GB`) e **`~149,9 MB`** su Google Drive.
- [x] **4. Prova limite 6 connessioni (APK Android)**: N/A (`apkVersion` invariata `15.9.17`, nessuna modifica ai flussi di rete client/APK).
- [x] **5. Prova server / API esterna lenta o assente**: verificata **realmente su Alpine (`auto_backup.sh` + `age` + helper Python)** — (a) con NAS in errore (`smbclient` fail), Google Drive carica comunque tutti e 3 gli archivi `.age` (`db`+`uploads`+`config`), permessi `700`/`600`, bundle `vita_config_*.tar.gz.age` decifrato correttamente con `age -d` e alert `--stage nas`; (b) con Drive in errore (`rclone` fail), NAS completa comunque la sync e parte alert `--stage offsite`; (c) con anomalia dimensione (`< 50%`), quarantena `*.suspect`, rotazione bloccata, `pre_v15_9_*` e `conserva_*` intatti, alert `--stage size_anomaly`; (d) `rclone` usa esclusivamente `--drive-use-trash=true` (mai `purge`) e blocca la rotazione se la verifica post-upload fallisce.
- [x] **6. Database, Segreti & Post-Deploy**: **0 migrazioni Alembic**; **`python scripts/scan_secrets.py --all-tracked` = `0` segreti** (e `0` su tutti i nuovi file, aggiunta regola anti-leak `AGE-SECRET-KEY-1...`, `*.age`, `rclone.conf` anche in `.gitignore` e `.dockerignore`); chiave privata `age` mai sul server; suite verdi (`pytest` 127/127 non-PG17 + `28/28` sicurezza/secret/async/INFRA-011 con `APP_ENV=test`, `vitest` `61/61`, `npm run build` + `checkSync.js` = `0` errori); procedura guidata **Parte 2** e comandi `"DOPO IL DEPLOY — PASSI OBBLIGATORI"` pronti.
