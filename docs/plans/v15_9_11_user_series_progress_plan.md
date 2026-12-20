# Piano v15.9.11 — Tabella Progressi Serie TV (`user_series_progress`) con Dirty Marking & Modalità Ombra

> [!IMPORTANT]
> **Perimetro e Regole di Processo**
> - Questo documento è un **piano progettuale da approvare** (nessuna riga di codice della `v15.9.11` è stata scritta).
> - La `v15.9.11` partirà in un worktree dedicato interno al progetto (`scratch/worktree-15-9-11`) solo dopo la pubblicazione di `v15.9.10` e `v15.9.10.1`.
> - La riscrittura SQL di `GET /trackers/series/full-stats` e l'esclusione delle serie rimosse dalle statistiche (`TRACKERS-066`) sono spostate alla **`v15.9.12`** (registrate in [`docs/BACKLOG.md`](file:///c:/Users/Fabrizio/Desktop/app/smart/v14/docs/BACKLOG.md)).

---

## 1. Schema Dati: Solo Fatti Indipendenti dalla Data + Coda Dirty

Nessun campo salvato dipende da *"oggi"* (`today_rome`) o dalla finestra mobile di `30` giorni (`thirty_days_ago`). Tutto ciò che dipende dal calendario (`episodes_aired`, `status`, sezione del Diario `next`/`on_hold`/`unstarted` e flag `is_new_release`) viene ricavato **in lettura** a costo `O(1)`.

```sql
-- 1. Riepilogo pre-calcolato per coppia (user_id, series_tmdb_id)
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

-- 2. Tabella leggera di Dirty Marking popolata dai trigger DB
CREATE TABLE IF NOT EXISTS user_series_progress_dirty (
    user_id         INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    series_tmdb_id  INTEGER NOT NULL REFERENCES tmdb_series(tmdb_id) ON DELETE CASCADE,
    marked_at       TIMESTAMPTZ NOT NULL DEFAULT clock_timestamp(),
    PRIMARY KEY (user_id, series_tmdb_id)
);
```

### Come avviene la lettura (`GET /series/summary` e `GET /diary/next`)
1. **Riconciliazione Lazy delle sole serie "sporche" o mancanti**:
   - In un'unica query iniziale `user_series_tracking LEFT JOIN user_series_progress p LEFT JOIN user_series_progress_dirty d`, qualsiasi serie con `p.series_tmdb_id IS NULL` (mai calcolata) **oppure** `d.series_tmdb_id IS NOT NULL` (toccata da un trigger) viene ricalcolata in blocco tramite `load_progress_and_watch_counts_for_metas`, salvata con `UPSERT` in `user_series_progress` e rimossa da `user_series_progress_dirty` con guardia temporale `WHERE marked_at <= :read_started_at` (così una scrittura concorrente arrivata a metà lettura non viene mai persa).
2. **Fast-path `O(1)` in RAM (~95–97% delle serie)**:
   - Se `regular_max_air_date <= today_rome` e `regular_undated_count == 0`, tutti gli episodi regolari sono già usciti: `episodes_aired = regular_episodes_total`, `status` e sezione del Diario (`next` / `on_hold` / `unstarted`, `remaining_after`, `is_new_release`) si calcolano istantaneamente in Python senza leggere alcun episodio.
3. **Micro-fallback esatto sulle serie in corso con puntate future o TBA (~3–5% delle serie)**:
   - Solo per le serie con `regular_max_air_date > today_rome` o `regular_undated_count > 0` (`< 40` serie su `1.500` in `stress_series`), si esegue la lettura episodi su quei soli `tmdb_id`, garantendo **parità matematica al 100%** al passaggio della mezzanotte senza job schedulati obbligatori.

---

## 2. Valutazione & Design del "Dirty Marking" via Trigger PostgreSQL

### Perché è superiore all'aggiornamento manuale nei 17 percorsi
Con l'approccio manuale basta un nuovo endpoint futuro, uno script di manutenzione o una query SQL diretta per dimenticare un aggiornamento e lasciare contatori disallineati. Con i **trigger sul database**, qualsiasi `INSERT`, `UPDATE` o `DELETE` sulle 4 tabelle sorgente marca automaticamente `(user_id, series_tmdb_id)` in `user_series_progress_dirty`, anche se eseguita da admin, import Bingers, job TMDB o console `psql`.

### I 4 Trigger PostgreSQL (ottimizzati per PostgreSQL 17)
1. **`user_series_tracking` (`AFTER INSERT OR UPDATE OF status, is_rewatching OR DELETE`)**:
   - `INSERT` / `UPDATE`: `INSERT INTO user_series_progress_dirty (user_id, series_tmdb_id, marked_at) VALUES (NEW.user_id, NEW.series_tmdb_id, clock_timestamp()) ON CONFLICT (user_id, series_tmdb_id) DO UPDATE SET marked_at = EXCLUDED.marked_at`.
   - `DELETE`: elimina `(OLD.user_id, OLD.series_tmdb_id)` da `user_series_progress` e `user_series_progress_dirty`.
2. **`tv_user_episode_logs` (Statement-level con Transition Tables `REFERENCING NEW TABLE / OLD TABLE`)**:
   - Usando le transition tables native di PostgreSQL (`AFTER INSERT`, `AFTER DELETE`, `AFTER UPDATE OF episode_id, watched_at, viewing_platform_id`), anche un import Bingers da `20.000` righe esegue **una sola `INSERT ... SELECT DISTINCT l.user_id, e.series_tmdb_id` set-based** invece di `20.000` invocazioni per riga.
   - Modifiche a `rating`, `notes` o `review_visibility` **non** attivano il trigger perché non cambiano contatori, minuti, prossimo episodio o piattaforme.
3. **`tmdb_episodes` (Statement-level con Transition Tables su `INSERT`, `DELETE`, `UPDATE OF season_number, episode_number, air_date, runtime, series_tmdb_id`)**:
   - Marca in un solo statement tutti gli `(ust.user_id, ust.series_tmdb_id)` di `user_series_tracking` che seguono le serie toccate. Aggiornamenti a `overview`, `title`, `still_path` o `vote_average` vengono ignorati a costo zero.
4. **`tv_user_platforms` (`AFTER UPDATE OF name` e `BEFORE DELETE`)**:
   - Dettaglio critico: `tv_user_episode_logs.viewing_platform_id` ha `ON DELETE SET NULL`. Il trigger `BEFORE DELETE` su `tv_user_platforms` intercetta le serie coinvolte *prima* che la FK annulli `viewing_platform_id` (e il trigger su `tv_user_episode_logs` copre comunque anche l'`UPDATE OF viewing_platform_id` a cascata).

### Come gestiamo i test su SQLite
SQLite (`3.45+`) supporta nativamente `CREATE TRIGGER` con `INSERT ... ON CONFLICT DO UPDATE`, ma **non** la sintassi PostgreSQL `REFERENCING NEW TABLE` né `clock_timestamp()`.
Gestiremo quindi i test su doppio binario pulito, senza mai duplicare logica applicativa nei `service.py`:
1. **Helper DDL dialetto-consapevole `install_progress_dirty_triggers(conn)`**:
   - Se `conn.dialect.name == "postgresql"` (migrazione Alembic + test su `test-smart`): installa i 4 trigger PostgreSQL con transition tables e `clock_timestamp()`.
   - Se `conn.dialect.name == "sqlite"` (fixture `sqlite:///:memory:` di `pytest`): installa 4 trigger `FOR EACH ROW` equivalenti in sintassi SQLite (`STRFTIME('%Y-%m-%dT%H:%M:%fZ', 'now')`), che scrivono nella stessa identica tabella `user_series_progress_dirty`.
2. **Doppia esecuzione nei test (`pytest`)**:
   - I test unitari veloci girano in-memory su SQLite verificando l'intero ciclo `scrittura → trigger dirty → lettura riconciliata`.
   - Un test d'integrazione dedicato gira su PostgreSQL 17 (`test-smart`) per certificare i trigger PostgreSQL reali con transition tables, bulk insert e concorrenza `marked_at`.

---

## 3. Modalità Ombra (`Shadow Mode`) & Interruttore Lato Server (0 Deploy)

Un'impostazione runtime lato server (`series_progress_mode` salvata nella tabella `config` con cache in memoria da `5` secondi + endpoint admin `PATCH /admin/system/series-progress-mode`, con fallback su variabile ambiente `SERIES_PROGRESS_MODE`) governa tre stati:

```mermaid
stateDiagram-v2
  [*] --> shadow: Rilascio v15.9.11
  shadow --> table: Dopo periodo a 0 differenze (1 click/API admin, 0 deploy)
  table --> legacy: Rollback istantaneo in caso di anomalia (0 deploy)
  shadow --> legacy: Spegnimento completo shadow (0 deploy)
  legacy --> shadow: Riattivazione verifica
```

| Modalità | Cosa calcola il server | Cosa restituisce all'app | Effetto su errori / differenze |
| :--- | :--- | :--- | :--- |
| **`shadow`** *(default iniziale)* | Esegue **sia** il calcolo attuale (`v15.9.10`) **sia** la lettura da `user_series_progress` (+ riconciliazione dirty) | **Sempre il risultato attuale (`v15.9.10`)** | Registra ogni minima differenza campo-per-campo (`status`, contatori, minuti, `next_episode_id`, sezione/episodio Diario, piattaforme) nel log strutturato e in una tabella/contatore diagnostico leggibile da Admin; qualsiasi eccezione del nuovo percorso viene catturata senza mai impattare l'utente. |
| **`table`** *(regime)* | Legge solo da `user_series_progress` (+ sole serie dirty o con episodi futuri) | **Il risultato della tabella (`O(1)`)** | Abbatte `summary` da `2,84 s → ~0,4 s` e `diary/next` da `1,80 s → ~0,12 s` su `100.000` episodi. |
| **`legacy`** *(rollback)* | Esegue solo il calcolo `v15.9.10` | **Il risultato `v15.9.10`** | Ritorno immediato al comportamento precedente senza riavviare container né rifare deploy. |

---

## 4. Controllo di Coerenza Periodico (Notturno, Auto-Riparante)

Nel loop asincrono di background del backend (`lifespan`, accanto a `reminder_scheduler_loop`), un job leggero eseguito **ogni notte alle `03:30 Europe/Rome`** (e invocabile manualmente da endpoint Admin):
1. Scorre gli utenti con serie tracciate a piccoli blocchi;
2. Confronta tutte le righe di `user_series_progress` (escluse quelle già marcate in `user_series_progress_dirty`) con il ricalcolo fresco di `load_progress_and_watch_counts_for_metas`;
3. Se trova una qualsiasi discrepanza:
   - registra un warning dettagliato (`user_id`, `series_tmdb_id`, valore atteso vs trovato),
   - **corregge automaticamente** la riga tramite `UPSERT` in `user_series_progress`,
   - aggiorna il riepilogo dell'ultima verifica (`last_check_at`, `checked_series_count`, `mismatches_found_and_fixed`) consultabile prima di passare da `shadow` a `table`.

---

## 5. Piano dei Test di Parità (`pytest` su SQLite + `test-smart` PG 17)

1. **Passaggio della mezzanotte (`Europe/Rome`) senza scritture DB**:
   - Stessa riga in `user_series_progress`, chiamata con `now_utc = 23:59:50` Roma (episodio futuro non ancora uscito → escluso da `episodes_aired` e dal Diario) e subito dopo con `now_utc = 00:00:10` Roma (episodio appena uscito → incluso in `episodes_aired`, `status` aggiornato da `watched` a `watching`, card presente in `diary/next` con `is_new_release` esatto).
2. **Importazione massiva Bingers**:
   - Import ZIP/CSV multi-serie (con visioni datate, `watched_at = NULL` in Modalità Storico e serie `dropped`) → verifica che il trigger statement-level marchi tutte le serie importate e che la prima lettura produca `0` differenze rispetto al calcolo live.
3. **Sync TMDB di nuovi episodi, cambio `air_date` e backfill `runtime`**:
   - Aggiunta di una nuova stagione/episodio su `tmdb_episodes` e aggiornamento di `runtime` → verifica che **tutti** gli utenti che tracciano quella serie vengano marcati dirty dal trigger e riallineati al 100%.
4. **Rinomina e cancellazione piattaforme di visione**:
   - Sia da utente (`PATCH/DELETE /trackers/platforms/{id}`) sia da admin (`PATCH/DELETE /admin/media/platforms/{id}`) → verifica allineamento immediato di `episode_platforms` (incluso il `ON DELETE SET NULL`).
5. **Parità completa sui dataset reali e sintetici**:
   - `0` differenze su tutte le serie dell'utente reale (`dana.darc` / `signora`) e su tutte le `1.500` serie (`100.000` episodi, `80.500` log, rewatch multi-ciclo, speciali `S00`, TBA) di `stress_series`.
