# Piano `v15.9.11` (Rev. 3 — Approvato) — Tabella Progressi Serie TV (`user_series_progress`), Trigger Minimali & Modalità Ombra

> [!IMPORTANT]
> **Regole di Processo & Stato Approvazione**
> - **Stato**: Approvato (Rev. 3 con fallback automatico in `table`, gestione `lock_timeout` 3s, checklist `shadow → table`, istruzioni backfill PuTTY/Admin e pulizia immediata + notturna orfani).
> - **Flusso su `main` senza `git worktree`** ([AGENTS.md](file:///c:/Users/Fabrizio/Desktop/app/smart/v14/AGENTS.md) §5.2): si lavora esclusivamente nella cartella principale `c:\Users\Fabrizio\Desktop\app\smart\v14` sul branch `main` (commit di partenza `a6fd802b`).
> - **Commit di partenza**: prima di scrivere qualsiasi riga di codice della `v15.9.11`, l'assistente chiederà il commit di partenza su `main`; durante lo sviluppo non verranno lanciate build di pubblicazione finché tutti i test (inclusi quelli reali su PostgreSQL 17 `test-smart`) non saranno verdi con consegna `"PRONTO PER LA BUILD"`.
> - `full-stats` in SQL + esclusione serie rimosse (`TRACKERS-066`) restano pianificati nella **`v15.9.12`**.

---

## 1. Schema Dati Additivo (Expand / Contract)

Tutte le strutture introdotte dalla migrazione Alembic della `v15.9.11` sono **puramente additive** (`CREATE TABLE IF NOT EXISTS`, `CREATE INDEX IF NOT EXISTS`, funzioni/trigger di solo dirty marking): nessuna colonna o tabella esistente viene rimossa, rinominata o alterata.

```sql
-- 1. Riepilogo 1:1 indipendente dalla data per coppia (user_id, series_tmdb_id)
CREATE TABLE IF NOT EXISTS user_series_progress (
    user_id                     INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    series_tmdb_id              INTEGER NOT NULL REFERENCES tmdb_series(tmdb_id) ON DELETE CASCADE,
    regular_episodes_total      INTEGER NOT NULL DEFAULT 0,   -- S > 0
    regular_episodes_watched    INTEGER NOT NULL DEFAULT 0,   -- S > 0 con watch_count > 0
    watched_minutes             INTEGER NOT NULL DEFAULT 0,   -- include speciali S00 visti
    last_watched_at             TIMESTAMPTZ NULL,             -- MAX(watched_at) su tutti i log
    first_unwatched_ep_id       INTEGER NULL REFERENCES tmdb_episodes(id) ON DELETE SET NULL,
    first_unwatched_air_date    DATE NULL,
    next_rewatch_ep_id          INTEGER NULL REFERENCES tmdb_episodes(id) ON DELETE SET NULL,
    rewatch_remaining_in_cycle  INTEGER NOT NULL DEFAULT 0,
    regular_max_air_date        DATE NULL,                    -- sentinella episodi futuri
    regular_undated_count       INTEGER NOT NULL DEFAULT 0,   -- sentinella episodi TBA/NULL
    episode_platforms           JSONB NOT NULL DEFAULT '[]'::jsonb,
    computed_at                 TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    PRIMARY KEY (user_id, series_tmdb_id)
);

-- 2. Coda compatta di Dirty Marking (limitata superiormente dalla PK (user_id, series_tmdb_id))
CREATE TABLE IF NOT EXISTS user_series_progress_dirty (
    user_id         INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    series_tmdb_id  INTEGER NOT NULL REFERENCES tmdb_series(tmdb_id) ON DELETE CASCADE,
    marked_at       TIMESTAMPTZ NOT NULL DEFAULT clock_timestamp(),
    PRIMARY KEY (user_id, series_tmdb_id)
);

-- 3. Registro compatto e deduplicato per giorno delle eventuali differenze in Shadow Mode
CREATE TABLE IF NOT EXISTS series_progress_mismatch_log (
    rome_day        DATE NOT NULL,
    user_id         INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    series_tmdb_id  INTEGER NOT NULL REFERENCES tmdb_series(tmdb_id) ON DELETE CASCADE,
    endpoint        VARCHAR(32) NOT NULL,
    occurrences     INTEGER NOT NULL DEFAULT 1,
    diff_sample     JSONB NOT NULL,
    first_seen_at   TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    last_seen_at    TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    PRIMARY KEY (rome_day, user_id, series_tmdb_id)
);

-- 4. Storico esecuzioni del controllo notturno di coerenza (04:15 Europe/Rome)
CREATE TABLE IF NOT EXISTS series_progress_check_runs (
    id                  SERIAL PRIMARY KEY,
    started_at          TIMESTAMPTZ NOT NULL,
    finished_at         TIMESTAMPTZ NOT NULL,
    trigger_source      VARCHAR(20) NOT NULL, -- 'nightly' | 'manual_admin'
    checked_users       INTEGER NOT NULL DEFAULT 0,
    checked_series      INTEGER NOT NULL DEFAULT 0,
    mismatches_fixed    INTEGER NOT NULL DEFAULT 0,
    orphans_cleaned     INTEGER NOT NULL DEFAULT 0,
    details_sample      JSONB NOT NULL DEFAULT '[]'::jsonb
);
```

---

## 2. Architettura dei Trigger DB (Punti 1–6)

Poiché i trigger vengono eseguiti dentro la stessa transazione delle scritture reali dell'utente (spunta episodio, import Bingers, sync TMDB), sono progettati con **6 garanzie rigide**:

### 2.1 Corpo Minimale Assoluto (Punto 1)
Ogni funzione trigger esegue **esclusivamente una singola `INSERT INTO user_series_progress_dirty ... ON CONFLICT (user_id, series_tmdb_id) DO UPDATE SET marked_at = EXCLUDED.marked_at`** (con `EXISTS` difensivo su `users` e `tmdb_series` così che i `DELETE ... ON DELETE CASCADE` di un intero utente o di una serie non causino mai errori di Foreign Key). Nessun calcolo, nessuna aggregazione, nessuna modifica a `user_series_progress`.

### 2.2 Doppio Interruttore d'Emergenza & Semantica in `legacy` (Punto 2)
1. **Interruttore GUC in RAM a zero letture (`~50 ns`, 0 accessi a tabella)**:
   Ogni funzione trigger inizia con:
   ```sql
   IF COALESCE(current_setting('vita.progress_triggers_enabled', true), 'on') = 'off' THEN
       RETURN NULL;
   END IF;
   ```
   Consente di disattivare i trigger nella singola transazione (`SET LOCAL vita.progress_triggers_enabled = 'off'`) o a livello database per le nuove connessioni (`ALTER DATABASE "family-smart" SET vita.progress_triggers_enabled = 'off'`), senza fare `SELECT` su `config` a ogni scrittura.
2. **Script & Comando d'Emergenza Istantaneo anche sulle Connessioni Già nel Pool (`DISABLE TRIGGER`)**:
   Poiché `ALTER DATABASE ... SET` si applica alle nuove connessioni mentre SQLAlchemy mantiene un pool aperto (`DB_POOL_SIZE=10`), viene fornito e testato il comando CLI/SQL `python -m backend.scripts.series_progress_triggers_ctl --disable | --enable | --status` (oltre al pulsante/stato leggibile in Admin) che esegue `ALTER TABLE ... DISABLE TRIGGER trg_...` su tutti gli 8 trigger delle 4 tabelle con effetto immediato su tutte le sessioni aperte. Alla riattivazione (`--enable`), marca automaticamente dirty tutte le coppie di `user_series_tracking` per riallineare eventuali scritture avvenute durante la sospensione.
3. **Comportamento in modalità `legacy`**:
   Quando da Admin si imposta `series_progress_mode = 'legacy'`, **i trigger DB restano ATTIVI** di default (e il riquadro Admin mostra separatamente `Modalità lettura: legacy` e `Trigger DB: Attivi 8/8`). In questo modo `user_series_progress_dirty` continua a tracciare le serie toccate (al massimo 1 riga per coppia grazie alla PK) mentre il backend serve il calcolo `v15.9.10`, permettendo di tornare a `shadow` o `table` senza dover ricostruire l'intera tabella. Se invece si vuole spegnere anche i trigger, si usa `--disable`.

### 2.3 Scatto Solo su Modifiche Reali (`IS DISTINCT FROM`) & Gestione Spostamenti (Punti 3 e 4)
Tutti i trigger su `UPDATE` sono **statement-level con transition tables** (`REFERENCING OLD TABLE AS old_rows NEW TABLE AS new_rows FOR EACH STATEMENT`) e filtrano con `IS DISTINCT FROM` sulle sole colonne che influenzano il progresso, marcando **sia la coppia vecchia sia la nuova** in caso di spostamento:

| Tabella | Trigger installati | Colonne controllate in `UPDATE` (`IS DISTINCT FROM`) | Colonne ignorate (`0` righe dirty) | Gestione spostamenti (`OLD` + `NEW`) |
| :--- | :--- | :--- | :--- | :--- |
| **`user_series_tracking`** | `AFTER INSERT`, `AFTER UPDATE`, `AFTER DELETE` | `user_id`, `series_tmdb_id`, `status`, `is_rewatching` | `custom_poster`, `custom_backdrop`, `updated_at`, `added_at` | `UNION` di `(o.user_id, o.series_tmdb_id)` e `(n.user_id, n.series_tmdb_id)` |
| **`tv_user_episode_logs`** | `AFTER INSERT`, `AFTER UPDATE`, `AFTER DELETE` | `user_id`, `episode_id`, `watched_at`, `viewing_platform_id` | `rating`, `notes`, `review_visibility`, `updated_at` | Se cambia `user_id` o `episode_id`, marca sia `(o.user_id, e_old.series_tmdb_id)` sia `(n.user_id, e_new.series_tmdb_id)` |
| **`tmdb_episodes`** | `AFTER INSERT`, `AFTER UPDATE`, `AFTER DELETE` | `series_tmdb_id`, `season_number`, `episode_number`, `air_date`, `runtime` | `title`, `overview`, `still_path`, `vote_average` *(letti live per PK sul solo `next_episode_id`)* | Se cambia `series_tmdb_id`, marca tutti gli utenti in `user_series_tracking` sia su `o.series_tmdb_id` sia su `n.series_tmdb_id` |
| **`tv_user_platforms`** | **Solo `AFTER UPDATE`** *(vedi Punto 2.4)* | `name` | `icon_name`, `color_hex`, `is_default`, `sort_order` | Marca tutte le `(l.user_id, e.series_tmdb_id)` dei log collegati a `n.id` |

- **Verifica sync TMDB invariata**: quando `upsert_tmdb_episodes` riscrive episodi senza variazioni su `(series_tmdb_id, season_number, episode_number, air_date, runtime)` (o aggiorna solo `vote_average` / `overview` / `still_path` / `title`), la query con `IS DISTINCT FROM` produce **`0` righe dirty** (verificato da test automatico dedicato).

### 2.4 Verifica Empirica `ON DELETE SET NULL` su `tv_user_platforms` (Punto 5)
Verificato sperimentalmente sia su **PostgreSQL 17.12 (`test-smart`)** sia su **SQLite 3 (`PRAGMA foreign_keys = ON`)**:
- La cancellazione di una riga da `tv_user_platforms` attiva il vincolo `ON DELETE SET NULL` su `tv_user_episode_logs.viewing_platform_id`, che **fa scattare regolarmente il trigger `AFTER UPDATE` statement-level (con transition tables) su `tv_user_episode_logs`**, marcando correttamente `(user_id, series_tmdb_id)` in `user_series_progress_dirty`.
- Di conseguenza, il trigger `BEFORE DELETE` su `tv_user_platforms` è **ridondante e viene eliminato** (totale: **8 trigger** invece di 9).

### 2.5 Test Obbligatorio su PostgreSQL 17 (`test-smart`) & Equivalenza SQLite ↔ PG17 (Punto 6)
1. **Obbligatorietà pre-rilascio**: la suite d'integrazione reale su PostgreSQL 17 (`backend/tests/test_series_progress_pg17_integration.py`, eseguita su `test-smart` come `vita_test`) è **obbligatoria prima di dichiarare `"PRONTO PER LA BUILD"`**.
2. **Test di equivalenza SQLite ↔ PostgreSQL 17**: una suite condivisa di 10 scenari identici (spunta, rimozione spunta, sync TMDB senza modifiche → `0` dirty, sync TMDB con nuova `air_date`/`runtime`, spostamento `episode_id`/`user_id` su log, spostamento `series_tmdb_id` su episodio, rinomina piattaforma, `DELETE` piattaforma via `ON DELETE SET NULL`, cambio `status`/`is_rewatching` vs `custom_poster`, `DELETE CASCADE` di utente/serie) viene eseguita sia contro i trigger SQLite (`FOR EACH ROW`) sia contro i trigger PostgreSQL 17 (`FOR EACH STATEMENT` + transition tables), verificando che l'insieme `(user_id, series_tmdb_id)` presente in `user_series_progress_dirty` sia **identico passo dopo passo**.

---

## 3. Lettura, Concorrenza, `now_utc` Unico, Log Shadow & Backfill (Punti 7–10)

### 3.1 Concorrenza tra `GET /series/summary` e `GET /diary/next` in Parallelo (Punto 7)
All'apertura dell'app, `/series/summary` e `/diary/next` arrivano contemporaneamente per lo stesso `user_id`. La riconciliazione usa una micro-transazione dedicata `reconcile_user_series_progress(db, user_id)` con doppia protezione:
1. **Coordinamento per singolo utente senza lavoro doppio (`pg_try_advisory_xact_lock`)**:
   - Su PostgreSQL la prima richiesta acquisisce `pg_try_advisory_xact_lock(20261511, user_id) = true`, legge `:read_cutoff = clock_timestamp()` **prima** di interrogare episodi e log, ricalcola le sole serie mancanti/dirty, esegue `UPSERT` in `user_series_progress`, cancella da `user_series_progress_dirty` con guardia **`WHERE user_id = :uid AND series_tmdb_id = ANY(:sids) AND marked_at <= :read_cutoff`** e fa subito `COMMIT` (rilasciando il lock).
   - La richiesta gemella arrivata in parallelo sullo stesso `user_id` trova `try = false`, attende il rilascio dentro un `SAVEPOINT` con `SET LOCAL lock_timeout = '3s'` e `pg_advisory_xact_lock_shared(20261511, user_id)`: appena la prima committa, trova già **0 serie dirty** evitando completamente il doppio ricalcolo (utenti diversi hanno `user_id` diverso e non si attendono mai).
   - **Scelta documentata in caso di scadenza del `lock_timeout` di 3s**: il `SAVEPOINT` viene annullato mantenendo integra la sessione, la richiesta **non fallisce mai** e **non cancella alcun flag dirty**; calcola direttamente in RAM le sole serie mancanti/dirty della richiesta corrente (o usa il fallback `legacy` se il DB è sotto contesa), lasciando la scrittura della tabella al detentore del lock o alla lettura successiva.
2. **Pulizia immediata e notturna delle serie rimosse dalla libreria**:
   - Quando l'utente rimuove una serie da `user_series_tracking`, il trigger `AFTER DELETE` fa solo `UPSERT` in `user_series_progress_dirty` (corpo minimale).
   - **Alla prima lettura successiva dell'utente** (`reconcile_user_series_progress`), eventuali righe di quell'utente in `user_series_progress` e `user_series_progress_dirty` non più presenti in `user_series_tracking` vengono **eliminate subito** (con guardia `marked_at <= :read_cutoff`).
   - **Nel controllo notturno delle `04:15`**, una passata globale elimina comunque qualsiasi riga orfana di utenti che non hanno più riaperto l'app, registrando il conteggio in `series_progress_check_runs.orphans_cleaned`.
3. **Fallback automatico anti-500 in modalità `table`**:
   - In modalità `table`, qualsiasi eccezione o timeout nel nuovo percorso (riconciliazione, lettura `user_series_progress`, calcolo in RAM) fa eseguire rollback pulito della sessione, registra l'evento nel registro diagnostico (`series_progress_mismatch_log` con tipo `table_fallback_error`, visibile nel contatore Admin) e **risponde immediatamente a quella richiesta con il calcolo `v15.9.10` (`legacy`)**. L'utente non riceve mai un errore `500` a causa del nuovo percorso.
4. **Cosa verificano i test di concorrenza e resilienza**:
   - *Test A (Apertura parallela)*: 2 thread invocano contemporaneamente `/series/summary` e `/diary/next` su un utente con serie dirty → le query SQL sugli episodi vengono eseguite **una sola volta** e le due risposte sono coerenti al 100%.
   - *Test B (Spunta durante la riconciliazione)*: una nuova scrittura su `tv_user_episode_logs` avviene dopo `:read_cutoff` ma prima della `DELETE` su `user_series_progress_dirty` → grazie a `marked_at <= :read_cutoff`, il nuovo dirty mark **non viene cancellato** e viene riconciliato alla lettura successiva.
   - *Test C (`lock_timeout` scaduto)*: con lock esclusivo trattenuto oltre il timeout, la richiesta parallela risponde `200 OK` senza errori e senza cancellare i dirty.
   - *Test D (Fallback automatico in `table`)*: un errore iniettato sul lettore della tabella produce risposta `legacy` valida e incrementa il contatore errori in Admin.

### 3.2 Stesso Identico `now_utc` in Modalità `shadow` (Punto 8)
All'ingresso di `GET /trackers/series/summary` e `GET /trackers/diary/next`, il server cattura **un unico `now_utc = datetime.now(timezone.utc)`** per l'intera richiesta e lo passa identico sia al calcolo `v15.9.10` sia al lettore `user_series_progress`. Questo elimina alla radice qualsiasi falsa differenza a cavallo della mezzanotte `Europe/Rome` o della soglia mobile di `30` giorni (`thirty_days_ago`).

### 3.3 Registrazione Aggregata delle Differenze in `shadow` (Punto 9)
Nessun log emesso a ogni richiesta:
- Se in `shadow` viene rilevata una differenza su `(user_id, series_tmdb_id)`:
  - Il server aggiorna `series_progress_mismatch_log` tramite `UPSERT` su **`PRIMARY KEY (rome_day, user_id, series_tmdb_id)`** incrementando `occurrences = occurrences + 1` e salvando `diff_sample` (al massimo **1 riga per serie al giorno**, con pulizia automatica oltre 30 giorni nel job notturno).
  - Sul log testuale di container (`logger.warning`) viene emessa **al massimo 1 riga alla prima occorrenza giornaliera della serie**, con un tetto globale di **massimo 5 righe di esempio al giorno**, così i log Docker restano sempre puliti.
- Qualsiasi eccezione imprevista nel ramo `shadow` viene catturata, contata e restituisce sempre all'utente la risposta `v15.9.10`.

### 3.4 Costo del Backfill Iniziale & Comando Una Tantum Post-Deploy (Punto 10)
- **Come funziona di base**: alla prima lettura di un utente, le serie con `p.series_tmdb_id IS NULL` vengono calcolate e salvate in blocco:
  - Per **`dana.darc`** (`216` serie, `15.804` episodi): costo una tantum alla prima apertura **`~160–220 ms` su Proxmox** (`~400 ms` da PC in Wi-Fi); dalle aperture successive scende a poche decine di millisecondi.
  - Per **`stress_series`** (`1.500` serie, `100.000` episodi): costo una tantum **`~2,2–3,5 s` su Proxmox** (`~4,2 s` da PC in Wi-Fi); dalle aperture successive scende a `~150–350 ms`.
  - In tutto il database di produzione `"family-smart"` esistono oggi **`257` righe totali in `user_series_tracking`** sommando tutti gli utenti reali.
- **Comando una tantum post-deploy (PuTTY sull'LXC App `192.168.11.14` o pulsante Admin)**:
  Subito dopo `bash deploy_proxmox.sh` (o premendo **"⚡ Popola / Verifica Ora"** nel riquadro Admin `"Progressi Serie TV"`), eseguire in PuTTY sull'LXC App:
  ```bash
  docker exec vita_backend python -m backend.scripts.backfill_series_progress
  ```
  Output atteso se va tutto bene (`< 0,5 s` sulle `257` righe di produzione):
  ```text
  [Backfill Progressi Serie TV] Avvio controllo e popolamento completo...
  [Backfill Progressi Serie TV] Completato in 0.XX s | Utenti: N | Serie controllate/popolate: 257 | Discrepanze corrette: M | Orfani rimossi: K
  [Backfill Progressi Serie TV] OK (esito registrato in series_progress_check_runs).
  ```

### 3.5 Criterio Ufficiale di Passaggio `shadow → table` (Checklist Admin)
Il passaggio da `shadow` a `table` viene effettuato dal pannello Admin **solo quando risultano soddisfatti tutti e 5 i criteri** (mostrati come checklist direttamente nel riquadro Admin `"Progressi Serie TV"`):
1. **10–14 giorni consecutivi con `0` differenze e `0` fallback d'errore** registrati in `shadow`;
2. **Almeno un nuovo episodio uscito** (passaggio di data `air_date`) per una serie seguita nello stesso periodo;
3. **Almeno una sincronizzazione TMDB di episodi** eseguita nello stesso periodo;
4. **Almeno una spunta ("visto") e una rimozione di spunta** eseguite nello stesso periodo;
5. **Almeno un controllo notturno (`04:15`) completato con `0` discrepanze**.

---

## 4. Compatibilità Rollback, Job Notturno (`04:15`), Diagnostica Admin & Benchmark (Punti 11–14)

### 4.1 Compatibilità Rollback `v15.9.11` → `v15.9.10.1` (`Expand / Contract`, Punto 11)
- Se dopo il deploy della `v15.9.11` si esegue `bash rollback_proxmox.sh` tornando all'immagine `v15.9.10.1`:
  1. `container_entrypoint.py` della `v15.9.10.1` rileva la revisione DB più recente e avvia Uvicorn in modalità **`[BOOT][COMPAT]`**;
  2. Tutte le API di lettura e scrittura della `v15.9.10.1` continuano a funzionare senza conoscere le nuove tabelle;
  3. I trigger restano nel DB e continuano solo a fare `UPSERT` in `user_series_progress_dirty`, la cui dimensione massima non può mai superare `COUNT(*) FROM user_series_tracking` (`257` righe in produzione, `< 20 KB`);
  4. Al successivo ritorno alla `v15.9.11`, tutte le serie modificate durante il rollback risultano già marcate dirty e si riallineano da sole.
- **Test automatico dedicato**: su schema migrato alla `v15.9.11` con trigger attivi, esegue tutte le scritture del vecchio codice (spunta, unwatch, aggiunta/rimozione serie, sync TMDB, rinomina/eliminazione piattaforma, `DELETE` utente) senza mai invocare il lettore `v15.9.11`, verificando `0` errori e `COUNT(dirty) <= COUNT(tracking)`.

### 4.2 Job Notturno alle `04:15 Europe/Rome` con Advisory Lock (Punto 12)
- Schedulato nel loop di background alle **`04:15 Europe/Rome`**, lontano sia dal backup giornaliero (`03:00`) sia dal backup settimanale della domenica (`03:30`).
- Protetto all'ingresso da **`pg_try_advisory_lock(20261512, 1)`** (rilasciato nel blocco `finally`), così due istanze non possono mai sovrapporsi (né tra worker né con un avvio manuale da Admin).
- Confronta a piccoli lotti `user_series_progress` con il ricalcolo fresco, corregge con `UPSERT` eventuali discrepanze, pulisce eventuali righe orfane e i log `series_progress_mismatch_log` > 30 giorni, e salva il resoconto in `series_progress_check_runs`.

### 4.3 Riquadro Diagnostico Admin Desktop `"Progressi Serie TV"` (Punto 13)
Nuovo sotto-componente snello e tipizzato (`AdminSeriesProgressCard.tsx` + `useAdminSeriesProgress.ts`, zero `any`, `< 200` righe ciascuno) nella sezione **Diagnostica & System Health** del pannello Admin Desktop, collegato a `GET /admin/system/series-progress` e `PATCH /admin/system/series-progress/mode` (+ `POST /admin/system/series-progress/check` — tutte sotto `/admin`, già coperte da `nginx.conf` e `vite.config.ts`):
- **Modalità attiva**: badge `shadow` / `table` / `legacy` + stato live dei trigger DB (`Attivi 8/8` / `Disattivati`).
- **Differenze in `shadow`**: conteggio **Totale** e **Ultimi 7 giorni** (con anteprima espandibile degli ultimi campioni se `> 0`).
- **Ultimo controllo notturno (`04:15`)**: data/ora, **serie controllate**, **discrepanze corrette** e pulsante *"Esegui controllo / backfill ora"*.
- **Cambio modalità con conferma integrata**: pulsanti per passare tra `shadow`, `table` e `legacy` con riquadro di conferma inline (senza `confirm()` nativo del browser).

### 4.4 Misure Prima/Dopo a Parità di Condizioni (Punto 14)
Poiché la `v15.9.11` include nello stesso codice sia `legacy` (`v15.9.10`) sia `table` (`user_series_progress`), lo script di benchmark `backend/scripts/bench_series_progress_ab.py` eseguirà **3 giri alternati `legacy → table → legacy → table → legacy → table`** su **`dana.darc`** e **`stress_series`** (`100.000` episodi) su `test-smart`:
1. **Dal PC Windows verso `192.168.11.15:5432/test-smart` (`vita_test`)**, confrontabile riga per riga con [v15_9_10_pg17_baseline_report.md](file:///c:/Users/Fabrizio/Desktop/app/smart/v14/docs/plans/v15_9_10_pg17_baseline_report.md);
2. **Comando pronto anche da container temporaneo sull'LXC App (`192.168.11.14`)**: eseguibile con `docker run --rm --network vita_net -e APP_ENV=test -e DATABASE_URL="postgresql+psycopg://vita_test:***@192.168.11.15:5432/test-smart?client_encoding=utf8" vxame14_backend:latest python -m backend.scripts.bench_series_progress_ab` (auto-rimosso da `--rm` e collegato **esclusivamente come `vita_test` a `test-smart`**, quindi fisicamente impossibilitato da PostgreSQL a toccare `"family-smart"`), per misurare la latenza reale server-to-server (`< 0,2 ms` RTT) senza Wi-Fi.

---

## 5. Riepilogo Suite di Test Obbligatori Prima di `"PRONTO PER LA BUILD"`

1. **Equivalenza trigger SQLite ↔ PostgreSQL 17 (`test-smart`)** sui 10 scenari (incluso `0` righe dirty su sync TMDB invariata, spostamenti `OLD + NEW`, `ON DELETE SET NULL` piattaforme e `DELETE CASCADE` utente/serie).
2. **Interruttore d'emergenza**: verifica sia della GUC `vita.progress_triggers_enabled = 'off'` sia di `DISABLE TRIGGER` / `ENABLE TRIGGER` con riallineamento dirty.
3. **Concorrenza su PG17 (`test-smart`)**: chiamate parallele `/series/summary` + `/diary/next` (nessun doppio ricalcolo grazie all'advisory lock per utente) e scrittura concorrente durante riconciliazione (preservata da `marked_at <= :read_cutoff`).
4. **Parità matematica al 100%**: passaggio mezzanotte `Europe/Rome` (`23:59:50 → 00:00:10`), `now_utc` condiviso in `shadow`, deduplicazione log `shadow`, tutte le `216` serie di `dana.darc` e tutte le `1.500` serie (`100.000` ep) di `stress_series` (`0` differenze tra `legacy` e `table`).
5. **Compatibilità Rollback Expand/Contract**: scritture complete stile `v15.9.10.1` su DB migrato `v15.9.11` con `0` errori e dimensione `user_series_progress_dirty` limitata dalla PK.
6. **Job `04:15` + Advisory Lock + API Admin + `vitest` card Admin + `npm run build`**.
