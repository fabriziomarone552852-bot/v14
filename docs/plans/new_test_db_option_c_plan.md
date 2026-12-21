# Piano Punto B (Opzione D) — Database `test-smart` e Utente Isolato `vita_test` su PostgreSQL 17 Proxmox (`192.168.11.15:5432`)

> [!IMPORTANT]
> **Stato: Piano Opzione D pronto per approvazione — NESSUNA modifica eseguita prima dell'OK**
> - Sostituisce la precedente Opzione C (container `postgres:17` su QNAP scartato perché il motore Docker del QNAP è troppo datato).
> - Nessuna password viene mai scritta in chiaro nei documenti, negli script, nei log o nella cronologia della shell (`***`).
> - Sia la copia dismessa di `family-smart` (al `5/11/2026`) sia il vecchio `test-smart` sul QNAP (`192.168.11.20:5432`) restano intatti e contrassegnati come **da archiviare** (`INFRA-002`).

---

## 0. Fotografia Reale in Sola Lettura del Server `192.168.11.15:5432` (Appena Verificata)

Ispezione eseguita con `SET TRANSACTION READ ONLY` per progettare i permessi senza ipotesi:
- **Versione server**: `PostgreSQL 17.12 (Debian 17.12-0+deb13u1) x86_64`
- **Database di produzione `"family-smart"`**:
  - Dimensione attuale: **`30 MB`** (`58` tabelle in `public` + estensione standard `plpgsql` `1.0`)
  - Proprietario (`datdba` e `tableowner` di tutte le 58 tabelle): **`"PostGre"`** (`rolsuper=True, rolcreatedb=True, rolcreaterole=True, rolcanlogin=True`)
  - Encoding / Collation / CType: **`SQL_ASCII`**, `LC_COLLATE = 'C'`, `LC_CTYPE = 'C'`
  - Connessioni attive (`pg_stat_activity`): esclusivamente **`"PostGre"`** (sia per `vita_backend` sia per `auto_backup.sh`)
  - Permessi attuali verso `PUBLIC` dentro `"family-smart"`:
    - `datacl = NULL` (default PostgreSQL: `CONNECT` + `TEMPORARY` concessi a `PUBLIC`)
    - Schema `public`: `pg_database_owner=UC`, `PUBLIC=U` (**nessun** permesso `CREATE` per `PUBLIC`)
    - Tabelle e sequenze in `public`: **`0` grant a `PUBLIC`** (`role_table_grants = 0`, `usage_privileges = 0`)

---

## 1. Utente Dedicato `vita_test` & Doppia Barriera di Isolamento da `"family-smart"`

### A. Creazione del ruolo `vita_test` (minimo privilegio)
```sql
CREATE ROLE vita_test WITH
    LOGIN
    PASSWORD '***'          -- Password scelta dall'utente, mai stampata
    NOSUPERUSER
    NOCREATEDB
    NOCREATEROLE
    NOINHERIT
    NOREPLICATION
    NOBYPASSRLS;
```

### B. Blindatura di `"family-smart"` senza toccare i permessi di `"PostGre"`
1. **Perché `"PostGre"` non viene toccato in alcun modo**:
   - `"PostGre"` è sia `SUPERUSER` sia proprietario (`datdba`) di `"family-smart"` e di tutte le 58 tabelle/sequenze.
   - Prima di revocare i permessi impliciti di `PUBLIC` a livello database, esplicitiamo comunque `GRANT ALL PRIVILEGES ON DATABASE "family-smart" TO "PostGre";`, così l'ACL esplicita di `"PostGre"` resta identica a quella predefinita (`=CTc/"PostGre"`), rimuovendo solo la voce pubblica `=Tc/"PostGre"`.
   - Lo script registrerà uno **snapshot prima/dopo** di `pg_roles`, `has_database_privilege`, `has_schema_privilege` e `has_table_privilege` per `"PostGre"` su tutte le 58 tabelle di `"family-smart"`, verificando uguaglianza `100%`.
2. **Verifica e dimostrazione reale che `vita_test` NON può leggere né scrivere nulla in `"family-smart"` (2 livelli di prova reale)**:
   - **Prova Reale Livello 1 — Tabelle e Schema (prima ancora di chiudere `CONNECT` a `PUBLIC`)**: collegandosi realmente come `vita_test` a `192.168.11.15:5432/family-smart`, lo script esegue e riporta gli errori reali restituiti da PostgreSQL:
     1. Lettura tabella (`SELECT COUNT(*) FROM public.users`) → **`ERROR: permission denied for table users`** *(+ verifica `has_table_privilege('vita_test', tbl, 'SELECT,INSERT,UPDATE,DELETE,TRUNCATE') = FALSE` su tutte le 58 tabelle)*;
     2. Scrittura tabella (`DELETE FROM public.users WHERE 1=0` / `INSERT`) → **`ERROR: permission denied for table users`**;
     3. Creazione oggetti (`CREATE TABLE public._probe_forbidden (id INT)`) → **`ERROR: permission denied for schema public`**.
   - **Prova Reale Livello 2 — Blocco `CONNECT` sul Database `"family-smart"`**:
     ```sql
     GRANT ALL PRIVILEGES ON DATABASE "family-smart" TO "PostGre";
     REVOKE CONNECT, TEMPORARY ON DATABASE "family-smart" FROM PUBLIC;
     REVOKE ALL PRIVILEGES ON DATABASE "family-smart" FROM vita_test;
     ```
     Subito dopo, un nuovo tentativo reale di connessione di `vita_test` a `"family-smart"` viene respinto già all'handshake da PostgreSQL con **`FATAL: permission denied for database "family-smart"`**, mentre la verifica live con `"PostGre"` conferma accesso e permessi invariati.
     *(Nota per `INFRA-005`: quando creeremo il futuro utente `vita_readonly`, gli daremo un `GRANT CONNECT ON DATABASE "family-smart" TO vita_readonly` esplicito, che è la pratica più pulita in PostgreSQL).*

---

## 2. Creazione Database `"test-smart"` con Stessa Codifica della Produzione (`SQL_ASCII`)

Creato su `192.168.11.15:5432` partendo da `template0` con gli **identici parametri** rilevati su `"family-smart"` (nessuna conversione caratteri necessaria; la futura migrazione a `UTF8` resta tracciata in `INFRA-001`):

```sql
CREATE DATABASE "test-smart"
    WITH OWNER = vita_test
    TEMPLATE = template0
    ENCODING = 'SQL_ASCII'
    LC_COLLATE = 'C'
    LC_CTYPE = 'C';

GRANT ALL PRIVILEGES ON DATABASE "test-smart" TO vita_test;
REVOKE CONNECT, TEMPORARY ON DATABASE "test-smart" FROM PUBLIC;
```
*(In PostgreSQL 17 lo schema `public` appartiene a `pg_database_owner`, quindi in `"test-smart"` appartiene automaticamente a `vita_test` con pieni permessi `USAGE` + `CREATE` senza bisogno di `SUPERUSER`).*

---

## 3. Copia dei Dati `family-smart` → `test-smart` (Zero Fermo App) & Verifica `1:1`

1. **Zero impatto sull'app in produzione**: `"family-smart"` pesa **`30 MB`**. `pg_dump` lavora in snapshot MVCC di sola lettura (pochi secondi in LAN, nessun blocco alle scritture o letture degli utenti reali, nessun riavvio di `vita_backend`).
2. **Allineamento versione `17` e proprietà `vita_test`**: usando il container ufficiale effimero `postgres:17-alpine` dal PC Windows (passando `PGPASSWORD` solo nell'ambiente volatile del sottoprocesso, mai sulla riga di comando):
   - **Export**: `pg_dump -h 192.168.11.15 -p 5432 -U PostGre -d family-smart --format=custom --no-owner --no-privileges` su file temporaneo locale rimosso automaticamente nel blocco `finally`.
   - **Restore collegandosi direttamente come `vita_test`**: `pg_restore -h 192.168.11.15 -p 5432 -U vita_test -d test-smart --no-owner --no-privileges --exit-on-error`. Poiché il restore gira come `vita_test`, **tutte le 58 tabelle, gli indici, le sequenze e i vincoli nascono direttamente di proprietà di `vita_test`**.
3. **Verifica automatica `1:1` post-ripristino**:
   - Confronto `alembic_version` (`family-smart` vs `test-smart` → entrambi `9f10b2c4e6a8`);
   - Confronto `pg_tables` (`58` tabelle su `58`, tutte con `tableowner = 'vita_test'` su `test-smart`);
   - Confronto conteggio righe `COUNT(*)` su tutte le tabelle principali (`users`, `tmdb_series`, `tmdb_episodes`, `user_series_tracking`, `tv_user_episode_logs`, `tmdb_movies`, `user_movie_tracking`, `tasks`, `events`, `shopping_lists`, `shopping_products`, `interactions`, ecc.).

---

## 4. Configurazione Locale & Guardie Rigide (`test-smart` + `vita_test`)

1. **`backend/.env.test`** *(modificato solo da te sul PC, non tracciato da Git)*:
   ```env
   APP_ENV=test
   DATABASE_URL=postgresql+psycopg://vita_test:***@192.168.11.15:5432/test-smart?client_encoding=utf8
   ```
2. **[alembic-test.bat](file:///c:/Users/Fabrizio/Desktop/app/smart/v14/alembic-test.bat)**:
   - Aggiornato l'header descrittivo (`test-smart su Proxmox PG17`) e aggiunto un pre-check Python prima di invocare `alembic %*` che:
     - stampa `Host:Port/DB` e `User` con password mascherata (`***`);
     - interroga live PostgreSQL (`SELECT current_database(), current_user`) e **blocca subito l'esecuzione (`exit /b 1`)** se `current_database() != 'test-smart'` **oppure** `current_user != 'vita_test'`;
     - nessun controllo sulla vecchia porta `5433`.
3. **[backend/scripts/stress_env_guard.py](file:///c:/Users/Fabrizio/Desktop/app/smart/v14/backend/scripts/stress_env_guard.py)**:
   - `assert_test_smart_only(db)` verifica live con `SELECT current_database(), current_user` che **`current_database() == 'test-smart'` E `current_user == 'vita_test'`** (nessun controllo sulla porta `5433`), abortendo con `RuntimeError` in qualsiasi altro caso.

---

## 5. Guardia Fascia Oraria Diurna (`08:00–22:00`) sugli Script di Stress e Benchmark Pesanti

Poiché `"test-smart"` risiede sullo stesso LXC PostgreSQL 17 (`192.168.11.15`) di `"family-smart"`:
- Aggiungiamo in [stress_env_guard.py](file:///c:/Users/Fabrizio/Desktop/app/smart/v14/backend/scripts/stress_env_guard.py) la funzione `enforce_evening_window_confirmation(script_name: str)` richiamata all'avvio di:
  - [stress_seed_series.py](file:///c:/Users/Fabrizio/Desktop/app/smart/v14/backend/scripts/stress_seed_series.py)
  - [stress_benchmark_series.py](file:///c:/Users/Fabrizio/Desktop/app/smart/v14/backend/scripts/stress_benchmark_series.py)
  - [stress_profile_and_signora.py](file:///c:/Users/Fabrizio/Desktop/app/smart/v14/backend/scripts/stress_profile_and_signora.py)
  - [stress_explain_series.py](file:///c:/Users/Fabrizio/Desktop/app/smart/v14/backend/scripts/stress_explain_series.py)
- **Comportamento** (fuso `Europe/Rome`):
  - Stampa sempre un avviso esplicito che ricorda di eseguire seed da 100k episodi e benchmark pesanti preferibilmente di sera (`22:00–08:00`).
  - Se l'ora locale è compresa tra le **`08:00` e le `22:00`** (`8 <= hour < 22`):
    - su terminale interattivo chiede conferma esplicita (`Digita 'SI' per procedere comunque in fascia diurna [08:00-22:00]: `) e interrompe senza toccare il DB se non viene confermato;
    - su esecuzione non interattiva (senza TTY) si rifiuta di partire a meno che non sia passato il flag esplicito `--allow-daytime` (o `STRESS_ALLOW_DAYTIME=1`).
- Aggiunto anche test unitario in `backend/tests/test_stress_env_guard.py` per verificare sia il blocco `current_database() / current_user` sia la guardia oraria `08:00–22:00`.

---

## 6. Come Passare le Credenziali Admin per la Sola Sessione (Zero Salvataggi, Zero Stampe, Zero History)

Nota tecnica importante: ogni comando lanciato dall'assistente gira in un sottoprocesso separato dal tuo terminale di VS Code, quindi una variabile `$env:...` impostata nella tua finestra PowerShell non è visibile ai comandi dell'assistente.

Per evitare qualsiasi salvataggio permanente, stampa a video o traccia nella cronologia di PowerShell (`ConsoleHost_history.txt`) e nella chat, il flusso più pulito e sicuro è questo:

1. **Tu imposti la password scelta per `vita_test` solo in `backend/.env.test`** (file locale già in `.gitignore`, mai committato):
   ```env
   APP_ENV=test
   DATABASE_URL=postgresql+psycopg://vita_test:LA_TUA_PASSWORD@192.168.11.15:5432/test-smart?client_encoding=utf8
   ```
2. **Io preparo lo script one-shot trasparente `backend/scripts/setup_test_smart_proxmox.py`** (senza alcun segreto nel codice), che legge la password di `vita_test` direttamente da `backend/.env.test` in memoria.
3. **Modalità consigliata (Esecuzione da parte tua con input invisibile `getpass`)**:
   - Nel tuo terminale PowerShell lanci un solo comando senza argomenti segreti:
     ```powershell
     python -m backend.scripts.setup_test_smart_proxmox
     ```
   - Lo script ti chiede **`Password admin PostgreSQL (PostGre su 192.168.11.15, input nascosto): `** tramite `getpass.getpass()` (nessun carattere mostrato a schermo, zero tracce nella history di PowerShell, zero invio alla chat AI, zero file scritti), esegue automaticamente i Passi 1 → 3 + tutte le prove di isolamento e conteggi `1:1`, e stampa a schermo solo il report di verifica con password mascherate (`***`).
   - *(Alternativa se preferisci che lanci io lo script al posto tuo)*: nel tuo terminale esegui una riga con `Read-Host -AsSecureString` che scrive temporaneamente la sola password admin in `$env:TEMP\vita_pg_admin.secret` (fuori dal progetto); appena mi dai l'ok, lo script la legge in RAM e **cancella immediatamente il file nel primo millisecondo (`finally: unlink`)** prima ancora di connettersi al DB. Dimmi quale delle due modalità preferisci.

---

## 7. Aggiornamento `INFRA-002` in `docs/BACKLOG.md` & Fix URL Tailscale in `deploy_proxmox.sh`

Subito dopo il tuo OK al piano, applicherò anche queste due modifiche:
1. **[docs/BACKLOG.md](file:///c:/Users/Fabrizio/Desktop/app/smart/v14/docs/BACKLOG.md) (`INFRA-002`)**: aggiornare la voce in modo che includa esplicitamente **sia** la copia dismessa di `family-smart` (al `5/11/2026`) **sia** il vecchio database `test-smart` sul NAS QNAP (`192.168.11.20:5432`) come **"non toccare, da archiviare"**.
2. **[deploy_proxmox.sh](file:///c:/Users/Fabrizio/Desktop/app/smart/v14/deploy_proxmox.sh#L171)**: correggere l'indirizzo Tailscale nel riepilogo finale da `http://tailproxfg.tailf3b58c.ts.net:8181` a **`http://smartagenda.tailf3b58c.ts.net:8181`** (mantenendo fine riga Unix `LF`).

---

## 8. Riepilogo Ordine Operativo (Dopo il Tuo OK)

1. **Io** aggiorno `alembic-test.bat`, `backend/scripts/stress_env_guard.py`, i 4 script `stress_*.py` (avviso/conferma `08:00–22:00`), `backend/scripts/setup_test_smart_proxmox.py`, `backend/tests/test_stress_env_guard.py`, `docs/BACKLOG.md` (`INFRA-002`), `docs/ENVIRONMENTS.md` (allineando `test-smart` all'Opzione D) e `deploy_proxmox.sh` (`smartagenda.tailf3b58c.ts.net`).
2. **Tu** aggiorni `DATABASE_URL` con `vita_test` e la nuova password in `backend/.env.test`.
3. **Eseguiamo** `setup_test_smart_proxmox.py` (con `getpass` nel tuo terminale, o tramite file effimero auto-cancellato se preferisci che lo lanci io) e verifichiamo:
   - errori reali di permesso (`permission denied`) di `vita_test` su `"family-smart"` (tabelle, schema e `CONNECT`);
   - invarianza `100%` dei permessi di `"PostGre"`;
   - parità `1:1` di `alembic_version` (`9f10b2c4e6a8`) e dei conteggi tabelle tra `"family-smart"` e `"test-smart"`;
   - funzionamento di `alembic-test.bat current` come `vita_test` su `"test-smart"`.
