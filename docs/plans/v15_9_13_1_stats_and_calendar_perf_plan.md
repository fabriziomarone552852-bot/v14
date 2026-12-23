# Piano `v15.9.13.1` — Velocizzazione Statistiche Mobile (Serie TV & Film) e Prefetch Calendario Visioni

**Data**: 23 Dicembre 2026  
**Versione Target**: `v15.9.13.1` (Patch su `main`, nessuna migrazione DB, nessuno script dati post-deploy)  
**Commit di partenza**: `483200f2` (`v15.9.13`)

---

## 1. Contesto e Diagnosi Misurata

### 1.1 Misure Lato Server su PostgreSQL 17 (`192.168.11.15`)
- `GET /trackers/series/full-stats`: **`~38–42 ms`** su `fap_distro` (`41` serie, `3,4 KB` / `1,1 KB` GZip) e **`~96–105 ms`** su `dana.darc` (`216` serie, `10.489` visioni, `5,4 KB` / `1,5 KB` GZip), con 9 query SQL (`8` di calcolo + `1` `find_series_ids_needing_runtime_backfill`).
- `GET /trackers/series/stats`: **`~5 ms`** (`fap_distro`) / **`~13 ms`** (`dana.darc`).
- `GET /trackers/series/watch-calendar`: **`~2–5 ms`** sul mese corrente (`2026-12`), **`~75–90 ms`** sul mese di picco import (`2026-08` di `dana.darc`, `10.358` visioni, `198 KB` GZip).

### 1.2 Cause della Lentezza all'Apertura su Mobile
1. **Chiamata fantasma concorrente del Calendario chiuso**: `MobileSeriesStatsModal` monta `MobileSeriesStatsCalendarModal` con `isCalendarOpen = false`, ma `useSeriesWatchCalendar()` non aveva `enabled: isOpen` e sparava `GET /trackers/series/watch-calendar` in parallelo a `full-stats`.
2. **Waterfall HTTP a 2 ondate e `staleTime` mancante**:
   - Ondata 1: `GET /trackers/series/full-stats` (`staleTime` 5 min default, `refetchOnWindowFocus: true`, passaggio su IndexedDB) + `watch-calendar` inutile;
   - Ondata 2 (solo *dopo* la fine di `full-stats`, al mount dei figli dello shell): `MobileSeriesStatsHabitsSection` lanciava `useSeriesStats()` (`GET /trackers/series/stats`, ridondante perché `episodes_watched_this_year` è già la somma di `stats.time_trend[annoCorrente]`) e `GET /users/me/goals/series/2026` (anch'essa senza `staleTime: 15 min`). Lo stesso accadeva in `MobileMovieStatsHabitsSection` con `useMovieDashboardStats()` + `yearlyGoal` + scansione inutile di `myMovies`.
3. **Backfill runtime bloccante sull'unico worker Uvicorn**: `GET /trackers/series/full-stats` lanciava ad ogni apertura `background_sync_missing_episode_runtimes` (`async def`), che eseguiva chiamate TMDB multi-stagione e scritture ORM sincrone (`upsert_tmdb_series`, `upsert_tmdb_episodes`, `db.commit()`) direttamente sul main event loop di Uvicorn, rallentando le richieste successive e potendo accodare duplicati sulla stessa serie.
4. **Peso del rendering DOM/SVG in un unico frame**:
   - `setStatsModalOpen(true)` faceva ri-renderizzare tutte le slide sottostanti di `MobileTVSeriesView` / `MobileMovieView`;
   - Tutte le 4 sezioni del modale Statistiche montavano nello stesso frame (`~440–900` nodi DOM e fino a `125` `<svg>` di `StarRating` completi di state/ref/listener anche in modalità `readonly`, più `graveyard` illimitato con `30+` righe e `toLocaleDateString` ripetuto).

---

## 2. Interventi `v15.9.13.1`

### Blocco A — Backend (`full-stats` & Backfill Runtime Non Bloccante)
1. **`GET /trackers/series/full-stats` (`router.py`)**:
   - Serializzazione diretta con `TypeAdapter(TVFullStats).dump_json(stats)` (eliminato `jsonable_encoder`).
   - Esecuzione del check di backfill **solo** sulle richieste generali non filtrate per periodo e protetta da un **cooldown in memoria di 6 ore per utente** (`runtime_backfill_guard.py`), evitando la 9ª query SQL a ogni apertura e impedendo esecuzioni ripetute.
2. **Isolamento Threadpool & Guardia Anti-Duplicato Serie (`runtime_backfill_guard.py` + `service.py`)**:
   - Set in memoria thread/async-safe delle serie attualmente in sincronizzazione (`_IN_FLIGHT_RUNTIME_BACKFILL_SERIES_IDS`): la stessa `series_tmdb_id` non può mai essere sincronizzata due volte in parallelo.
   - Tutte le query/scritture SQLAlchemy sincrone del backfill (`find_series_ids_needing_runtime_backfill`, `upsert_tmdb_series`, `upsert_tmdb_episodes`) vengono eseguite in worker thread tramite `asyncio.to_thread(...)`, lasciando libero al 100% l'event loop di Uvicorn.

### Blocco B — Rete & Rendering Statistiche Mobile/Desktop (Serie TV e Film)
1. **Allineamento Query, Cache & Zero Waterfall (`useTrackersQueries.ts`, `useMovieQueries.ts`, `indexedDbPersister.ts`)**:
   - `useFullSeriesStats` e `useMovieFullStats` accettano `enabled` (default `true`), usano `staleTime: 15 min`, `refetchOnWindowFocus: false`, ed escludono `'full-stats'` e `'watch-calendar'` da IndexedDB (`VOLATILE_TRACKER_SEGMENTS`).
   - `useSeriesStats` e `['yearlyGoal', mediaType, year]` allineati a `staleTime: 15 min` e `refetchOnWindowFocus: false`.
   - `useSeriesWatchCalendar({ enabled: isOpen })` collegato in `MobileSeriesStatsCalendarModal` (`0` chiamate a calendario chiuso).
   - Rimossa la dipendenza sequenziale da `useSeriesStats()` / `useMovieDashboardStats()` e `useMyMovies()` nelle sezioni *Abitudini* (Mobile e Desktop Serie TV e Film): il progresso annuale è ricavato a `0 ms` direttamente da `stats.time_trend[String(currentYear)]`.
2. **Prefetch in Idle sulla Slide Dashboard Mobile (`MobileTVSeriesView.tsx`, `MobileMovieView.tsx`)**:
   - Quando l'utente entra sulla slide Dashboard mobile (Slide 2 per Serie TV, Slide 1 per Film), un hook condiviso `useIdlePrefetchFullStats` precarica in idle (`requestIdleCallback` / `setTimeout` 350 ms) `full-stats` generale se non già fresca in cache: al tap sulla barra obiettivo l'apertura è istantanea (`0 ms` di rete).
3. **Rendering Mobile Leggero & Progressivo**:
   - `React.memo` + callback stabili (`useCallback`) sulle slide di `MobileTVSeriesView` e `MobileMovieView`.
   - Hook condiviso `useDeferredStatsSections(isOpen, hasData)`: monta subito nel 1° frame *Panoramica* (visibile above-the-fold) e nel `requestAnimationFrame` successivo le sezioni sotto la piega (*Valutazioni*, *Abitudini*, *Rewatch*), applicato sia a `MobileSeriesStatsModal` sia a `MobileMovieStatsModal`.
   - *Cimitero delle Serie* (`MobileSeriesStatsOverviewSection`): `Intl.DateTimeFormat` unico a livello di modulo e visualizzazione iniziale delle prime **5** voci con pulsante `"Mostra tutte (N)"` / `"Mostra meno"`.
   - Fast-path statico in `StarRating.tsx` quando `readonly` è attivo (nessun hook interattivo/listener pointer, SVG leggeri senza gradienti superflui sulle stelle piene/vuote).

### Blocco C — Calendario Visioni (Serie TV e Film, Desktop e Mobile)
1. **Prefetch Mesi Adiacenti (`prefetchQuery`)**:
   - Quando il calendario mostra `(year, month)` ed è attivo (`enabled`), precarica in sottofondo:
     - il **mese precedente** `(year, month - 1)`;
     - il **mese successivo** `(year, month + 1)` **solo se non è nel futuro** (`nextMonth <= meseCorrenteReale`).
2. **`placeholderData: keepPreviousData` con Snapshot Griglia Preservato**:
   - Finché il nuovo mese sta caricando (`isPlaceholderData === true`), l'hook mantiene visibile l'ultimo `daysMap` risolto invece di mostrare una griglia svuotata (con lieve attenuazione d'opacità sulla griglia durante i salti a mesi lontani non precaricati).
3. **Mai `"0 film"` / `"0 ep"` / `"0 episodi"` durante il caricamento**:
   - Esposto `isMonthLoading = isPending || isPlaceholderData`: finché i dati del mese selezionato non sono arrivati, i badge contatore (Mobile e Desktop, Serie TV e Film) mostrano un indicatore di caricamento compatto e non mostrano mai `"0 film"` o `"0 episodi"`.
4. **Cache di Sessione**:
   - `staleTime: Infinity` e `gcTime: Infinity` in RAM per tutta la sessione (escluso da IndexedDB), con invalidazione automatica già attiva su tutte le mutazioni delle visioni.

### Blocco D — Backlog (`TECH-011`) & Verifica Completa
- Inserimento di `TECH-011` in `docs/BACKLOG.md` (audit endpoint `async def` con DB sincrono / chiamate bloccanti su Uvicorn single-worker, con nota esplicita di non aumentare i worker Uvicorn prima di aver separato i job del `lifespan`).
- Test unitari/integrazione `pytest` (cooldown 6h, anti-duplicato serie in-flight, `to_thread`, risposta JSON `/series/full-stats`) e `vitest` (zero richieste calendario chiuso, prefetch mese precedente + esclusione mese futuro, assenza `"0 film"` / `"0 ep"` durante loading/placeholder, Cimitero top 5 espandibile, `StarRating` readonly) + `npm run build` + tabella prima/dopo delle richieste e dei tempi.
