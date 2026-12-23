# Piano Hotfix `v15.9.12.1` — Fix Episodi Fantasma Import Bingers, Bonifica Catalogo `tmdb_episodes` & Vincolo `UNIQUE`

**Data**: 22 Dicembre 2026  
**Branch**: `main` (cartella principale `c:\Users\Fabrizio\Desktop\app\smart\v14`, nessun worktree)  
**Base prevista**: commit post-pubblicazione `v15.9.12` + presente piano  
**Target**: **`v15.9.12.1`** (PATCH hotfix prima della `v15.9.13`)

---

## 1. Sintesi Diagnostica & Colonne Esatte dei CSV Bingers

### 1.1 Struttura reale dell'export Bingers (`bingers-export-2026-12-13.zip`)
- **`watches.csv`**:
  `type, title, tvdb_id, tmdb_id, season_number, episode_number, first_watched_at, last_watched_at, plays`
- **`ratings.csv`**:
  `type, title, tvdb_id, tmdb_id, season_number, episode_number, rating, favorite_character, emotions`
- **`library.csv`**:
  `type, title, original_title, year, tvdb_id, tmdb_id, favorite, list_status, added_at, for_later_at, stopped_watching_at, hidden_at`
- **`lists.csv`**:
  `list_name, list_description, title, type, tvdb_id, tmdb_id`

> **Verifica sui `10.743` record episodio di `watches.csv`**: `title` e `tvdb_id` sono **sempre riferiti alla serie** (`0` righe con titolo episodio, `0` righe con `air_date` episodio, `0` ID TVDB/Trakt di singolo episodio, `0` `absolute_number`). Ogni visione episodio nel CSV dispone unicamente delle coordinate `(tmdb_id_serie, tvdb_id_serie, season_number, episode_number)`.

### 1.2 Perché sono nati gli episodi fantasma (`'Episodio N'` con campi `NULL`)
1. Durante `process_bingers_import`, `prefetch_bingers_tmdb_catalog` scaricava solo i **metadati serie** (`/tv/{id}`) rimandando il download degli episodi a `BackgroundTasks` **dopo** la fine dell'import: durante la lettura di `watches.csv`, `tmdb_episodes` era ancora vuota per le serie nuove e `bingers_sync.py` / `bingers_import_series.py` creavano righe segnaposto `TMDBEpisode(title=f"Episodio {ep_num}")` nella tabella globale condivisa.
2. Quando il background task eseguiva poi `upsert_tmdb_episodes`:
   - per **2 serie** (*Pretty Cure* `37508` e *Demon Slayer* `85937`) il sync background dell'11/12 è andato in errore/timeout lasciando tutti i `96 + 63 = 159` episodi (che pure hanno coordinate `(season, episode)` identiche a TMDB) fermi a `'Episodio N'`;
   - per **19 serie** con numerazione Bingers/TVDB diversa da TMDB (episodi doppi divisi in 2 su sitcom come *The Office US*, *Friends*, *Brooklyn Nine-Nine*, *I Cesaroni*, oppure anime multi-stagione su TVDB ma a stagione unica `S01` su TMDB come *Dragon Ball Super*, *Mew Mew*, *Il mio matrimonio felice*, *Il monologo della Speziale*), le righe extra (`269` regolari) non esistevano su TMDB e non sono mai state rimosse, inquinando il conteggio anche per gli altri utenti (`fap_distro`).
   - Analogamente, in `Stagione 0` (`season_number = 0`) sono rimaste `352` righe segnaposto su `53` serie per speciali TVDB assenti su TMDB `Season 0`.

---

## 2. Punto 1 — Fix Import Bingers (`bingers_prefetch.py`, `bingers_sync.py`, `bingers_import_series.py`, nuovo `bingers_episode_matcher.py`)

### 2.1 Regola aurea: ZERO `TMDBEpisode` segnaposto
- Rimozione completa di tutte e 3 le creazioni `TMDBEpisode(title=f"Episodio ...")` in `bingers_sync.py` e `bingers_import_series.py`.
- **Pre-sync episodi reali prima del matching CSV**: per tutte le serie referenziate in `watches.csv` o `ratings.csv` prive di episodi in `tmdb_episodes` (o mai sincronizzate), l'import scarica subito in parallelo (semaforo limitato) le stagioni reali da TMDB prima di elaborare visioni e voti. Se TMDB non è raggiungibile o la serie non esiste su TMDB, le visioni episodio non creano righe finte in `tmdb_episodes` e vengono registrate tra le righe saltate / warning.

### 2.2 Motore di abbinamento affidabile a 3 livelli (`bingers_episode_matcher.py`)
Per ogni `(tmdb_id, season_number, episode_number)` del CSV:
1. **Livello 1 — Match Canonico Diretto (`O(1)`)**: `(season_number, episode_number)` esiste già in `tmdb_episodes` → abbinamento diretto.
2. **Livello 2 — TMDB `episode_groups` Ufficiali (`/tv/{tmdb_id}/episode_groups` → `/tv/episode_group/{group_id}`)**:
   - Interrogato **solo** per le serie che presentano almeno una riga `(season_number > 0, episode_number)` non trovata al Livello 1.
   - Valuta i gruppi ufficiali TMDB (`Story Arcs`, `Seasons`, `Original Order`, `Cours`, `TV`, `DVD`) i cui gruppi con `order > 0` coprono tutte le coordinate `(season_number, episode_number)` presenti nel CSV per quella serie, mappando `(group.order, posizione_1_based)` all'episodio canonico TMDB `(ep.season_number, ep.episode_number)` in `tmdb_episodes`.
   - Se più gruppi coprono le coordinate ma puntano a episodi TMDB diversi (ambiguità), l'abbinamento viene rifiutato per sicurezza.
   - *Verificato live su TMDB*: risolve 1:1 *Dragon Ball Super* (`62715`, gruppo `Story Arcs` `14+13+19+30+55 = 131`), *Il mio matrimonio felice* (`196944`, gruppo `Seasons` `12+13 = 25`), *Il monologo della Speziale* (`220542`, gruppo `Seasons` `24+24+24`) e *Non fidarti della str\*\*\*\* dell'interno 23* (`39331`, gruppo `Original Order` `7+19` → `S00E01..08`).
3. **Livello 3 — Biiezione Contigua Multi-Stagione → Singola `S01` TMDB** *(fallback matematico quando TMDB non ha `episode_groups` popolati, es. `Mew Mew` `46345`)*:
   - Si attiva **solo** se valgono contemporaneamente tutte queste condizioni stringenti:
     - su TMDB la serie ha **una sola stagione regolare `S01`** con `N` episodi (`1..N`);
     - nel CSV le stagioni regolari della serie sono contigue `1..K` (`K >= 2`), ciascuna con episodi `1..max_s`;
     - la `S01` nel CSV si ferma a `M < N` (quindi `S01` è stata spezzata, **non** già vista tutta `1..N`: questo esclude automaticamente *A tutto reality - L'isola* `6618`, dove `S01` nel CSV ha già `27 == N` episodi e la `S02` è un'altra serie TMDB);
     - la somma cumulativa degli episodi `sum(max_ep(1..K))` è `<= N`.
   - In tal caso `(s, e)` viene mappato all'indice assoluto `offset(s) + e` in `S01` (`Mew Mew`: `S02E01..26` → `S01E27..52`).
4. **Righe senza abbinamento sicuro → `skipped_unmatched_episodes`**:
   - Gli episodi in eccedenza da episodi doppi TVDB (*The Office US* `S04E15..19`, *Friends* `S04E24`, *I Cesaroni* `S01E14..26`, ecc.) o speciali `S00` inesistenti su TMDB vengono **saltati senza toccare `tmdb_episodes`**.
   - Il report JSON di `/trackers/sync/bingers/import` (e `BingersImportReport` nel frontend) espone:
     - `skipped_unmatched_episodes_count: int`
     - `skipped_unmatched_episodes: list[{tmdb_id, title, season_number, episode_number, source}]`
   - Deduplica automatica: se un episodio rimappato ha già un `UserEpisodeLog` con timestamp compatibile per lo stesso utente, non viene creato un secondo log duplicato.
- **Test `pytest` dedicati**:
  - caso *The Office (US)* con episodi doppi (`S04E15..19` saltati ed elencati in `skipped_unmatched_episodes`, `0` righe fantasma, serie `watched`);
  - caso anime multi-stagione → `S01` (*Dragon Ball Super* con `episode_groups` + *Mew Mew* con biiezione contigua, `100%` visioni mappate su `S01`, `0` righe fantasma);
  - re-import idempotente dello stesso CSV senza raddoppio visioni.

---

## 3. Punto 2 — Script di Pulizia `backend/scripts/cleanup_bingers_phantom_episodes.py`

### 3.1 Modalità e sicurezza
- **Dry-run in sola lettura di default** (nessuna scrittura senza `--apply` + conferma interattiva `SI`).
- Selettori CLI:
  - `--series <tmdb_id>` per analizzare/pulire una singola serie, oppure tutte se omesso;
  - **Speciali `Stagione 0` (`S00`) inclusi con regola prudente**: se il segnaposto `S00` corrisponde in modo sicuro a uno speciale reale TMDB (`Season 0` o `episode_groups`), viene aggiornato in-place o rimappato; **se non c'è un abbinamento sicuro su TMDB, NON viene cancellato** e viene lasciato intatto (`KEEP_UNMATCHED_S00`) segnalandolo nel report, così nessuna visione va persa;
  - `--apply` per eseguire in **un'unica transazione atomica** rimappatura log + eliminazione dei soli episodi fantasma sicuri + ricalcolo `user_series_tracking.status` (stessa logica di fine import Bingers) + riallineamento `user_series_progress`.
- **Regola anti-doppia visione in rimappatura**:
  - Se l'episodio reale di destinazione non è ancora visto dall'utente (`R = 0`), sposta i log (`MOVE_TO_UNWATCHED` / `MOVE_REWATCH_PLAYS`).
  - Se l'episodio reale è già visto dall'utente (`R >= 1`), **non crea un secondo log**: mantiene `max(R, P)` visioni (cioè `1` solo log con la **`watched_at` più vecchia** quando `P = 1` e `R = 1`, `MERGE_KEEP_OLDEST_DATE`, preservando più log solo quando `P >= 2` o `R >= 2` indica una vera rivisione `plays >= 2`, `MERGE_PRESERVE_REWATCH_PLAYS`). La regola applicata è mostrata nell'anteprima serie per serie.

### 3.2 Classificazione verificata sulle `21` serie regolari in produzione (`428` episodi fantasma, tutti con `0` voti e `0` note sui log fantasma)

| Categoria nello Script | Serie Coinvolte | Episodi Fantasma | Azione con `--apply` | Effetto Utenti |
| :--- | :--- | :---: | :--- | :--- |
| **1. `HYDRATE_IN_PLACE`** *(coordinate identiche a TMDB, sync mancata l'11/12)* | `37508` *Pretty Cure* (`96`), `85937` *Demon Slayer* (`63`) | **`159`** | Sync da TMDB e aggiornamento in-place di `title, overview, air_date, runtime, still_path` (`0` delete, `0` log toccati) | `dana.darc`: resta `96/96` e `63/63` `watched`, ora con titoli e trame reali |
| **2. `REMAP_TO_REAL_TMDB`** *(stagioni TVDB → episodi reali TMDB)* | `46345` *Mew Mew* (`26` → `S01E27..52`), `62715` *Dragon Ball Super* (`117` → `S01E15..131`), `196944` *Il mio matrimonio felice* (`13` → `S01E13..25`), `220542` *Il monologo della Speziale* (`24` → `S01E25..48`), `39331` *Non fidarti della str\*\*\*\** (`8` → `S00E01..08`) | **`188`** | Sposta `tv_user_episode_logs.episode_id` (ed eventuali `tracker_tv_quotes`) sull'episodio reale TMDB **solo se non già visto** (zero doppie visioni), poi elimina le righe fantasma | **`fap_distro`**: *Mew Mew* (`to_watch`) torna a `0/52` reali (da `0/78`).<br>**`dana.darc`**: *Mew Mew* (`52/52`), *DB Super* (`131/131`) e *Mio matrimonio felice* (`25/25`) passano da `watching` a **`watched` complete**; *Monologo Speziale* `48` reali visti; *Non fidarti* resta `18/18` `watched` + `8` speciali `S00` |
| **3. `DUPLICATE_OVERFLOW_DROP`** *(doppioni eliminabili: stagioni reali già viste al 100%)* | **`2316` *The Office (US)*** (`9`), **`48891` *Brooklyn Nine-Nine*** (`1`), `1668` *Friends* (`8`), `41280` *I Cesaroni* (`23`, S1 `13/13` e S2 `16/16` già viste), `6618` *A tutto reality - L'isola* (`27`, `S01` `27/27` già vista, `dropped` — la `S02` TVDB su TMDB è la serie separata `8616` *A tutto reality - Azione!*), `114695` *Marvel Studios Legends* (`3`), `2352` *La tata* (`2`), `5371` *iCarly* (`2`), `3498` *I maghi di Waverly* (`1`), `4610` *Hannah Montana* (`1`), `33873` *Sonny tra le stelle* (`1`), `39340` *2 Broke Girls* (`1`), `45666` *Sam & Cat* (`1`), `60554` *Star Wars Rebels* (`1`) | **`81`** | Verifica che l'utente abbia già visto il `100%` degli episodi reali delle stagioni coinvolte e `0` voti/note/quote sui fantasma; elimina gli episodi fantasma e i relativi log in eccedenza | **`fap_distro`**: *The Office (US)* torna **`186/186` completa** (`0` log persi), *Brooklyn Nine-Nine* torna **`152/152` completa** (`0` log persi).<br>**`dana.darc`**: tutte le 13 serie completate restano `100%` `watched` (e *I Cesaroni* resta `58/114` `watching`, *A tutto reality* resta `27/27` `dropped`), con `-81` log doppioni rimossi dallo storico |
| **4. `UNSAFE_SKIP`** *(guardia di sicurezza)* | Qualsiasi serie non verificata al 100% o con voti/note non rimappabili | `0` attesi | Lasciata intatta e segnalata nel report | Nessuna modifica |

- A fine `--apply`, lo script esegue `_sync_series_status`, lascia scattare i trigger `v15.9.11` (`ON DELETE SET NULL` è già attivo su `user_series_progress.first_unwatched_ep_id` / `next_rewatch_ep_id`) e lancia `run_full_coherence_check` verificando **`0` discrepanze residue**.

---

## 4. Punto 3 & 4 — Ordine Operativo (`test-smart` → Produzione) & Migrazione `UNIQUE INDEX`

1. **Riallineamento `test-smart` (prima di applicare qualsiasi pulizia)**:
   - Dopo il commit di partenza, lanci `python -m backend.scripts.setup_test_smart_proxmox --refresh` per copiare la produzione di oggi (`22/12`) su `test-smart`.
2. **Prova completa su `test-smart`**:
   - Esecuzione dry-run di `cleanup_bingers_phantom_episodes.py` su `test-smart` → ti mostro l'anteprima completa serie per serie.
   - Esecuzione `--apply` su `test-smart` + verifica `0` differenze in `user_series_progress` + verifica puntuale di `fap_distro` (*The Office US* `186/186`, *Brooklyn Nine-Nine* `152/152`, *Mew Mew* `0/52` `to_watch`) e `dana.darc` sulle `21` serie.
   - Esecuzione `alembic-test.bat upgrade head` per testare la nuova migrazione `UNIQUE INDEX`.
3. **Migrazione additiva `d2e3f4a5b6c7_v15_9_12_1_unique_tmdb_episodes.py`** (`down_revision = "c1d2e3f4a5b6"`):
   - **Controllo preventivo duplicati**: esegue `SELECT series_tmdb_id, season_number, episode_number, COUNT(*) ... HAVING COUNT(*) > 1`; se trova anche un solo duplicato, interrompe la migrazione con errore esplicito senza modificare nulla (come `9f10b2c4e6a8` su `user_series_tracking`).
   - Crea `CREATE UNIQUE INDEX IF NOT EXISTS uq_tmdb_episodes_series_season_ep ON tmdb_episodes (series_tmdb_id, season_number, episode_number)` mantenendo l'indice preesistente `ix_tmdb_episodes_series_season_ep` per piena compatibilità Expand/Contract in caso di `rollback_proxmox.sh` alla `v15.9.12`.
   - In `repository.upsert_tmdb_episodes`: pre-caricamento batch in `1` sola query `SELECT` degli episodi esistenti della serie + deduplica per `(season_number, episode_number)` (zero N+1 e zero collisioni sul vincolo `UNIQUE`).
4. **Applicazione in Produzione (solo dopo il tuo ok sul report di `test-smart`)**:
   - Backup completo `pg_dump` di `family-smart` appena prima;
   - Esecuzione di `cleanup_bingers_phantom_episodes.py --apply` in produzione;
   - Build e deploy `v15.9.12.1` (`deploy_proxmox.sh` applicherà `d2e3f4a5b6c7` in `--migrate-only` sul catalogo già ripulito).

---

## 5. Punto 5 — Robustezza Backfill Runtime (`find_series_ids_needing_runtime_backfill`)

In [`backend/domains/trackers/service.py`](file:///c:/Users/Fabrizio/Desktop/app/smart/v14/backend/domains/trackers/service.py#L762-L786):
- Escludere dalla selezione delle serie da risincronizzare gli episodi con `runtime IS NULL` che sono:
  1. **segnaposto / privi di metadati TMDB** (`air_date IS NULL AND still_path IS NULL AND vote_average IS NULL AND COALESCE(BTRIM(overview), '') = ''`), oppure
  2. **non ancora usciti / futuri** (`air_date > today_rome`, oppure `air_date IS NULL` su serie in corso `Returning Series` / `In Production` / `Planned` / `Pilot`).
- Test `pytest` dedicato che verifica che una serie con episodio segnaposto o futuro a `runtime = NULL` non venga selezionata per il backfill giornaliero.

---

## 6. File Previsti & Limite Dimensioni (`< 300–350` righe, `zero any`)

- **Nuovi**:
  - `backend/domains/trackers/bingers_episode_matcher.py` (~190 righe)
  - `backend/scripts/cleanup_bingers_phantom_episodes.py` (~290 righe)
  - `backend/alembic/versions/d2e3f4a5b6c7_v15_9_12_1_unique_tmdb_episodes.py` (~95 righe)
  - `backend/tests/test_bingers_phantom_fix_v15_9_12_1.py` (~260 righe)
- **Modificati**:
  - `backend/domains/trackers/bingers_prefetch.py` (pre-sync episodi reali serie in `watches`/`ratings`)
  - `backend/domains/trackers/bingers_sync.py` & `bingers_import_series.py` (rimozione placeholder + uso matcher + `skipped_unmatched_episodes`)
  - `backend/domains/trackers/repository.py` (`upsert_tmdb_episodes` batch `O(1)` deduplicato)
  - `backend/domains/trackers/service.py` (filtro robusto in `find_series_ids_needing_runtime_backfill`)
  - `frontend/src/hooks/useBingersSync.ts` (tipizzazione opzionale `skipped_unmatched_episodes_count` / `skipped_unmatched_episodes`)
  - `frontend/package.json`, `frontend/src/data/changelogs/v15.ts` (`published: false`), `frontend/public/version.json`
