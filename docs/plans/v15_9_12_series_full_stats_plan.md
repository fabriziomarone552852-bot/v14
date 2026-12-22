# Piano `v15.9.12` — Riscrittura SQL `full-stats` & Esclusione Serie Rimosse (`TRACKERS-066`)

**Stato**: Approvato (Rev. 2 — include correzione fuso orario `Europe/Rome` + esclusione mezzanotti sintetiche da `by_time`)  
**Versione Target**: `15.9.12` (PATCH di performance, fix fuso orario & allineamento statistiche su modulo esistente)  
**Branch / Cartella**: `main` in `c:\Users\Fabrizio\Desktop\app\smart\v14` (nessun `git worktree`)  
**Migrazioni Alembic**: **Nessuna (`0` migrazioni)** — riusa integralmente gli indici già presenti in produzione (`uq_user_series_tracking_user_series`, `ix_tv_ep_logs_user_episode`, `ix_tv_ep_logs_user_watched`, `ix_tmdb_episodes_series_season_ep`).

---

## 1. Obiettivi & Vincoli Rigidi

1. **Riscrittura SQL `O(1)` di `GET /trackers/series/full-stats`**:
   - Eliminare il caricamento in RAM degli oggetti ORM di tutti gli episodi (`100.000` `TMDBEpisode`), di tutte le visioni (`80.500` `UserEpisodeLog` + relazioni) e delle serie complete (`1.500` `TMDBSeries` con `overview` e JSON pesanti), che oggi portano `stress_series` a **~15,8 s**.
   - Sostituirlo con **6–7 query SQL scalari/aggregate a numero costante `O(1)`** (`GROUP BY` e rollup su sottoquery per episodio), senza alcuna idratazione ORM.
   - **Target prestazioni**: **`< 2.000 ms`** su `stress_series` (stima attesa: **~250–500 ms**) e **`< 60 ms`** su `dana.darc`.
2. **Regola `TRACKERS-066` (Esclusione Serie Rimosse dalla Libreria)**:
   - Sia `GET /trackers/series/stats` sia `GET /trackers/series/full-stats` devono considerare **esclusivamente** episodi e recensioni appartenenti a serie attualmente presenti in `user_series_tracking` per l'utente (`INNER JOIN user_series_tracking`), preservando intatti i record storici nel DB nel caso la serie venga riaggiunta in futuro.
3. **Isolamento Totale dalla `v15.9.11`**:
   - **Nessun file** del percorso `user_series_progress`, della modalità `shadow`, dei trigger DB, del job `04:15` o del riquadro Admin `v15.9.11` verrà toccato (verificato con `git diff --name-only`).
4. **Qualità Codice & Modularità**:
   - Estrarre le ~580 righe di `get_full_stats` fuori da `backend/domains/trackers/service.py` in moduli dedicati **sotto le 300 righe ciascuno**, tipizzazione rigorosa (**zero `any`**) e `now_utc` iniettabile per test deterministici.

---

## 2. Verifica Preliminare su `test-smart`: Cosa Cambia per `dana.darc`?

Prima di progettare i test di parità, è stata eseguita una verifica **in sola lettura** su `192.168.11.15:5432/test-smart` (copia 1:1 della produzione `family-smart` + `stress_series`):

- **`dana.darc` (`user_id = 4`)**: `216` serie in `user_series_tracking`, `10.489` visioni in `tv_user_episode_logs` (`10.489` datate), **`0` visioni orfane di serie rimosse** e **`0` recensioni serie orfane**.
- **`fap_distro` (`user_id = 2`)**: `41` serie tracciate, `2.547` visioni, **`0` visioni orfane**.
- **`stress_series` (`user_id = 8`)**: `1.500` serie tracciate, `80.500` visioni, **`0` visioni orfane**.

> **Nota storica sulle 3 visioni di *Silo* e *Ghosts***: quelle 3 visioni orfane (`10.494` vs `10.491`) esistevano unicamente sul profilo sintetico `signora` del vecchio `test-smart` sul QNAP (import di prova dello ZIP Bingers del 13/12). Nel database reale di produzione (`dana.darc`), tutte le `10.489` visioni appartengono alle `216` serie attualmente in libreria.

### Effetto concreto su `dana.darc` e sui test di parità
1. **Su `dana.darc` reale (così come su `fap_distro` e `stress_series`) oggi cambiano `0` numeri (`Δ = 0`)**:
   - Sia su `/series/stats` (tutti i 6 campi) sia su `/series/full-stats` (tutti i 21 campi, sia globale sia con filtro periodo `start_date`/`end_date`), il nuovo motore SQL deve produrre **il 100,0% dello stesso JSON bit-per-bit (`0` differenze)** rispetto al vecchio calcolo ORM `v15.9.11`.
2. **Differenze esatte quando un utente rimuove serie già viste (test dedicato "caso *Silo* + *Ghosts*": 2 serie rimosse con 3 visioni, es. 2 ep da `50 min` + 1 ep da `30 min` = `130 min` nell'anno corrente)**:

| Endpoint / Campo | Vecchio (`v15.9.11`) | Nuovo (`v15.9.12` con `JOIN user_series_tracking`) | Delta Esatto |
|---|---|---|---|
| `/series/stats` → `episodes_watched_this_year` | Include serie rimosse | Esclude serie rimosse | **`-3`** (numero visioni nell'anno solare `Europe/Rome` delle serie rimosse) |
| `/series/stats` → `last_watched_episode` | Poteva mostrare una serie rimossa | Mostra l'ultimo episodio di una serie in libreria | Cambia **solo se** l'ultima visione assoluta apparteneva a una serie rimossa |
| `/series/full-stats` → `general_stats.episodes_last_month` / `episodes_last_year` | Include serie rimosse | Esclude serie rimosse | **`-K_30d`** / **`-K_365d`** (es. **`-3`** negli ultimi 365 gg) |
| `/series/full-stats` → `time_trend[anno][mese]` | Include serie rimosse | Esclude serie rimosse | **`-count`** episodi e **`-round(min/60, 1)`** ore nei mesi delle 3 visioni |
| `/series/full-stats` → `total_watch_time` | Include i `130 min` rimossi | Esclude i `130 min` rimossi | **`-130 min`** complessivi (`days`, `hours`, `minutes` ricalcolati) |
| `/series/full-stats` → `watchlist_forecast` | `remaining_minutes` già solo tracciate, ma `daily_pace` includeva i `130 min` | `daily_pace` usa solo i minuti delle serie in libreria | `remaining_minutes`: **`0` diff**; `daily_pace`: **`-round(min_365d/365, 1)`** min/gg |
| `/series/full-stats` → `platform_distribution` | Conta piattaforme dei 3 log | Esclude i 3 log | **`-count`** sulle piattaforme dei 3 log + ricalcolo `%` |
| `/series/full-stats` → `viewing_habits` (`by_time`, `by_day*`) | Conta i 3 log | Esclude i 3 log | **`-count`** nelle fasce orarie UTC (e nei giorni se negli ultimi 7 gg / periodo) |
| `/series/full-stats` → `episode_ratings_distribution` | Conta i voti episodio dei 3 log | Esclude i 3 log | **`-count`** nei rispettivi bucket `0.5..5.0★` |
| `/series/full-stats` → `personal_records` | Conta i 3 log nel totale giornaliero | Esclude i 3 log | Cambia **solo se** cadevano nel giorno record assoluto |
| `/series/full-stats` → `rewatch_comparison`, `most_rewatched*`, `guilty_pleasures` | Include ore/conteggi serie rimosse (e voti `UserSeriesLog` orfani) | Esclude serie rimosse | `first_watch_hours`: **`-round(min_first/60, 1)`**; `rewatch_hours`/classifiche: calano se c'erano rewatch sulla serie rimossa |
| Contatori di libreria (`completion_rate`, `graveyard`, `satisfaction_index`, `top_10_series`, `genres_*` globale, `general_stats.series_*`) | Già filtrati su `trackings` | Filtrati su `trackings` | **`0` diff (`Δ = 0`)** |

---

## 3. Architettura delle Query SQL (`O(1)` Costanti, Zero ORM)

### A. `GET /trackers/series/stats` (`backend/domains/trackers/repository.py` → `get_dashboard_stats`)
- **`ep_count`**: `SELECT COUNT(l.id) FROM tv_user_episode_logs l JOIN tmdb_episodes e ON e.id = l.episode_id JOIN user_series_tracking ust ON ust.user_id = l.user_id AND ust.series_tmdb_id = e.series_tmdb_id WHERE l.user_id = :uid AND l.watched_at IS NOT NULL AND l.watched_at >= :year_start_utc AND l.watched_at < :next_year_utc`.
- **`last_ep`**: `SELECT s.title, e.season_number, e.episode_number FROM tv_user_episode_logs l JOIN tmdb_episodes e ON e.id = l.episode_id JOIN user_series_tracking ust ON ust.user_id = l.user_id AND ust.series_tmdb_id = e.series_tmdb_id JOIN tmdb_series s ON s.tmdb_id = e.series_tmdb_id WHERE l.user_id = :uid AND l.watched_at IS NOT NULL ORDER BY l.watched_at DESC, l.id DESC LIMIT 1` (con analogo fallback `ORDER BY l.id DESC LIMIT 1` con `JOIN user_series_tracking` se l'utente ha solo visioni storiche senza data).
- Tutte le query usano `Index Scan` + `Nested Loop` su PK/unique index (`< 5 ms`).

### B. `GET /trackers/series/full-stats` (nuovi moduli `series_stats_queries.py` + `series_stats_service.py`)

#### Correzione Fuso Orario `UTC → Europe/Rome` & Visioni Senza Orario Reale (`00:00:00.000`)
- **Audit del vecchio calcolo ORM (`v15.9.11`)**: mentre `/series/watch-calendar` e `/series/stats` usavano già `Europe/Rome`, in `/series/full-stats` `viewing_habits` (`by_time`, `by_day`, `by_day_episodes`), `time_trend`, `personal_records`, `graveyard.abandoned_date`, `watchlist_forecast` (`today` + `estimated_date`) e i confini del filtro `start_date`/`end_date` (`normalize_period_bounds`) venivano calcolati in `UTC` (`PG TimeZone = Etc/UTC`).
  - Su `dana.darc` (`10.489` visioni, tutte con secondi/millisecondi reali), il passaggio a `Europe/Rome` corregge la fascia oraria di `3.153` visioni e riallinea il giorno record da `2026-08-13` (`2.689` ep UTC) a **`2026-08-07` (`2.207` ep `Europe/Rome`)**, identico a Calendario Visioni e Diario.
- **Implementazione senza `AT TIME ZONE` in SQL**:
  - I confini del filtro `start_date`/`end_date` sono calcolati in Python con `rome_day_bounds_utc` (`[start_utc, end_utc_excl)`).
  - In SQL si raggruppa per ora UTC intera (`date_trunc('hour', l.watched_at)` su PostgreSQL 17, `STRFTIME('%Y-%m-%dT%H:00:00+00:00', l.watched_at)` su SQLite) senza mai usare `AT TIME ZONE` in SQL, e in Python ogni bucket orario viene convertito in `ZoneInfo("Europe/Rome")` per sommare ora, giorno, giorno della settimana, mese e anno (ora legale inclusa).
- **Esclusione Mezzanotti Sintetiche (`00:00:00.000`) da `viewing_habits.by_time`**:
  - Le visioni inserite scegliendo solo una data passata `YYYY-MM-DD` (o importate con sola data) hanno `watched_at` salvato a `00:00:00.000000 UTC` (es. `20` visioni su `54` datate per `fap_distro`; `0` per `dana.darc`) o `00:00:00.000000 Europe/Rome`, mentre le spunte reali dall'app hanno sempre secondi/microsecondi diversi da zero.
  - La Query 4 conta anche `exact_zero_cnt` (`l.watched_at = date_trunc('hour', l.watched_at)` su PG / `STRFTIME('%M:%f', l.watched_at) = '00:00.000'` su SQLite): quando `utc_dt.hour == 0` oppure `rome_dt.hour == 0`, tali visioni vengono **escluse unicamente da `viewing_habits.by_time`**, continuando a contare regolarmente in giorni, mesi, totali, record e previsioni.

Le 182.500 entità ORM vengono sostituite da **7 query SQL scalari/aggregate a numero fisso**:

1. **Query 1 — Serie Tracciate Lite (`<= 1.500` tuple scalari da 8 campi)**:
   - `SELECT ust.series_tmdb_id, ust.status, ust.added_at, ust.updated_at, s.title, s.tmdb_status, s.genres, s.total_episodes FROM user_series_tracking ust JOIN tmdb_series s ON s.tmdb_id = ust.series_tmdb_id WHERE ust.user_id = :uid ORDER BY ust.id ASC`.
   - Alimenta: contatori serie di `general_stats`, `completion_rate`, `graveyard`, `genres_distribution` (non filtrata) e `genres_completed_distribution`.
2. **Query 2 — Rollup Episodi Regolari & Backlog Forecast per Serie (`GROUP BY e.series_tmdb_id`, `<= 1.500` righe invece di `100.000` `TMDBEpisode`)**:
   - Con `LEFT JOIN (SELECT DISTINCT episode_id FROM tv_user_episode_logs WHERE user_id = :uid) w ON w.episode_id = e.id` su `e.season_number > 0`:
     - `reg_ep_count = COUNT(e.id)`
     - `reg_total_minutes = SUM(CASE WHEN e.runtime > 0 THEN e.runtime ELSE 45 END)` *(per `satisfaction_index`)*
     - `unwatched_released_minutes = SUM(...)` sugli episodi regolari non visti già usciti secondo `is_episode_released_for_forecast` *(per `watchlist_forecast`)*.
3. **Query 3 — Totali Rolling (`30d` / `365d`), Minuti Senza Data & Serie Viste nel Periodo**:
   - Singola query aggregata `SUM(CASE WHEN ...)` su `tv_user_episode_logs JOIN tmdb_episodes JOIN user_series_tracking` per `episodes_last_month`, `episodes_last_year`, `minutes_last_year`, e minuti dei log con `watched_at IS NULL` (quando `not period_active`), più `SELECT DISTINCT e.series_tmdb_id` nel periodo quando `period_active = True`.
4. **Query 4 — Rollup Ora UTC (`GROUP BY date_trunc('hour', watched_at)`, `<= ~3.500` tuple su 5 anni, zero `AT TIME ZONE` in SQL)**:
   - Restituisce `(hour_bucket_utc, ep_count, sum_minutes, MIN(l.id) AS first_log_id, exact_zero_cnt)` sui log datati (filtrati su `[start_utc, end_utc_excl)` se `period_active`), e converte ogni bucket in Python con `ZoneInfo("Europe/Rome")`.
   - Alimenta in `< 1 ms` in RAM: `time_trend` (tutti i 12 mesi `Gen..Dic` per ogni anno italiano), `viewing_habits` (`by_day`, `by_day_episodes` in `Europe/Rome`, e `by_time` escludendo le mezzanotti sintetiche `00:00:00.000` `UTC`/`Europe/Rome`), `personal_records` (`max_episodes_in_day`, `max_episodes_day` in `Europe/Rome`) e la quota datata di `total_watch_time`.
5. **Query 5 — Rollup Prima Visione vs Rewatch (`CTE per_episode` con `GROUP BY l.episode_id`)**:
   - Per ogni episodio visto di serie tracciate calcola `cnt_all`, `cnt_period`, `eff_rt`, `has_null_watched` e `min_watched_at`:
     - Poiché l'ordinamento storico è `(NULLS FIRST, watched_at ASC, id ASC)` e `eff_rt` è costante per episodio, la prima visione assoluta (`rn = 1`) cade nel periodo se e solo se `(not period_active)` oppure `(has_null_watched = 0 AND min_watched_at BETWEEN :start_dt AND :end_dt)`.
     - Dalla stessa CTE, due rollup SQL compatti restituiscono:
       - **5a**: `total_first_watch_minutes`, `total_rewatch_minutes` e l'aggregato per serie `(series_tmdb_id, watched_reg_eps, total_reg_watches, rewatched_in_period)` (`<= 1.500` righe) per `rewatch_comparison`, `most_rewatched` e `guilty_pleasures`;
       - **5b**: `TOP 10` episodi con `rewatch_in_period > 0` (`ORDER BY GREATEST(cnt_all, 2) DESC, first_rewatch_log_id ASC LIMIT 10`), leggendo `TMDBEpisode.title` **solo per quei 10 episodi** anziché per 100.000!
6. **Query 6 — Distribuzione Piattaforme & Voti Episodio (`<= 30` righe totali)**:
   - `GROUP BY TRIM(p.name)` per `platform_distribution` (top 10) + `GROUP BY l.rating` (`l.rating > 0`) per `episode_ratings_distribution`.
7. **Query 7 — Recensioni Serie Scalari (`<= 450` tuple da 3 campi, senza `notes`)**:
   - `SELECT sl.series_tmdb_id, sl.rating, sl.watched_at FROM tv_user_series_logs sl JOIN user_series_tracking ust ON ust.user_id = sl.user_id AND ust.series_tmdb_id = sl.series_tmdb_id WHERE sl.user_id = :uid ORDER BY sl.id ASC`.
   - Alimenta: `satisfaction_index`, `series_ratings_distribution`, `ratings_by_genre`, `top_10_series` e `series_ratings_map` (usata da `most_rewatched` / `guilty_pleasures`).

---

## 4. Struttura dei File & Dimensioni Attese (< 300–350 righe)

- **Nuovi file**:
  - `backend/domains/trackers/series_stats_queries.py` (~260 righe): query SQL aggregate/CTE `O(1)` compatibili PostgreSQL 17 e SQLite 3.
  - `backend/domains/trackers/series_stats_service.py` (~260 righe): assemblaggio `TVFullStats` e `get_series_dashboard_stats` con `now_utc` opzionale.
  - `backend/tests/test_series_full_stats_v15_9_12.py` (~280 righe): test SQLite + test PG17 su `test-smart` (parità bit-per-bit su `dana.darc`, `fap_distro` e `stress_series` con e senza filtro periodo + test delta esatto sulle serie rimosse + verifica numero costante di query SQL `O(1)`).
  - `backend/scripts/bench_series_full_stats_ab.py` (~180 righe): benchmark A/B a 3 giri alternati vecchio ORM vs nuovo SQL (`assert_test_smart_only` + guardia oraria serale `22:00–08:00` per `stress_series`, con `tracemalloc` e contatore query SQL).
- **File modificati**:
  - `backend/domains/trackers/repository.py`: aggiunta `JOIN user_series_tracking` in `get_dashboard_stats` (`ep_count` e `last_ep`).
  - `backend/domains/trackers/service.py`: sostituzione del corpo monolitico di `get_full_stats` (~580 righe rimosse!) con delega a `series_stats_service.get_full_stats`.
  - `frontend/package.json`, `frontend/src/data/changelogs/v15.ts` (`published: false`), `frontend/public/version.json`: bump a `15.9.12`.
- **File rigorosamente NON toccati**:
  - Tutti i file `v15.9.11` (`progress_models.py`, `progress_triggers_*`, `series_progress_row_calc.py`, `series_progress_store.py`, `series_progress_diagnostics.py`, `series_progress_reader.py`, `series_progress_jobs.py`, `admin/series_progress_router.py`, `series_summary_loader.py`, `diary_service.py`).

---

## 5. Piano di Test & Misure A/B

1. **Test SQLite veloci (`pytest`)**:
   - Parità vecchio/nuovo su libreria mista (serie concluse, in corso, dropped, episodi `S00`, episodi `runtime=NULL`, log storici con `watched_at=NULL`, cicli multipli di rewatch, piattaforme, voti a mezze stelle, filtro `start_date`/`end_date`).
   - Test `TRACKERS-066` "caso *Silo* & *Ghosts*" (rimozione di 2 serie con 3 visioni e recensione): verifica puntuale di tutti i delta della tabella in Sezione 2 sia su `/series/stats` sia su `/series/full-stats`.
   - Verifica `O(1)` con contatore `before_cursor_execute` (`<= 8` query SQL costanti).
2. **Test d'integrazione PostgreSQL 17 su `test-smart` (`pytest`)**:
   - Parità **100% bit-per-bit (`0` differenze)** tra calcolo vecchio ORM e nuovo SQL su `dana.darc` (`216` serie, `10.489` log), `fap_distro` (`41` serie, `2.547` log) e `stress_series` (`1.500` serie, `100.000` ep, `80.500` log), sia globale sia con filtro periodo (`2025-01-01..2025-12-31` e `2026-08-01..2026-08-31`).
   - Verifica `EXPLAIN ANALYZE` sulle query principali.
3. **Misure A/B Vecchio vs Nuovo (`bench_series_full_stats_ab.py`)**:
   - 3 giri alternati `A (legacy ORM) → B (SQL v15.9.12)` nelle stesse condizioni su `dana.darc` e (**di sera dopo le `22:00`**) su `stress_series`, riportando mediana (ms), numero di query SQL e picco RAM Python (`MB`).
4. **Suite completa del progetto**:
   - `pytest backend/tests -q`, `npm test` (`vitest`) e `npm run build` tutti verdi prima di dichiarare `"PRONTO PER LA BUILD"`.
