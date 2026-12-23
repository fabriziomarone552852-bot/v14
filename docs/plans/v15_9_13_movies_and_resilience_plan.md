# Piano `v15.9.13` — Film (Livello 1 + 2), Statistiche `Europe/Rome` in SQL, Notifiche, Resilienza TMDB & Pulizia Documenti

- **Data**: 23 Dicembre 2026
- **Branch di lavoro**: `main` (cartella principale `c:/Users/Fabrizio/Desktop/app/smart/v14`, nessun worktree)
- **Commit di partenza**: `5039ac5b` (`docs(deploy): add mandatory post-deploy data scripts & verification rule`)
- **Versione SemVer target**: **`15.9.13`** (da `15.9.12.1` con `published: true` → nuova bozza `15.9.13` con `published: false`)
- **Vincolo inviolabile**: nessuna modifica a `user_series_progress`, alla modalità `shadow`, ai trigger PL/pgSQL o al job notturno della `v15.9.11`.

---

## 1. Film — Livello 1 (Riepilogo `1:1` + Dettaglio On-Demand Offline 7gg) & Livello 2 sulla Spunta "Visto" (`TRACKERS-065`)

### 1.1 Esito Verifiche Preliminari sui Filtri e Misure Reali Prima / Dopo

#### A. Verifica `watch_providers`, Piattaforme Personali, Attori/Registi e Consumatori di `logs`
1. **Filtro Piattaforma (Desktop & Mobile) e Vetrina Mobile**:
   - Nel DB `TMDBMovie.watch_providers` salva già i soli provider italiani `("flatrate", "free", "ads")` (escludendo `rent` e `buy`), deduplicati per `provider_id` nella forma `{ provider_id, provider_name, logo_path }`.
   - `matchesMoviePlatformFilter` (`frontend/src/utils/platformFilterUtils.ts`) e `useMovieFilterOptions` (`frontend/src/hooks/trackers/useMovieFilterOptions.ts`) leggono sia `movie.watch_providers` (`provider_id` e `provider_name`) sia le piattaforme registrate sulle visioni (`log.viewing_platform_name`).
   - Su Mobile, `useMobileMovieUpcomingLogic.ts` e `MobileMovieStreamingFallbackView.tsx` filtrano per `provider_id` e **renderizzano `logo_path` e `provider_name`**.
   - **Scelta progettuale**: `MovieSummary` mantiene `watch_providers: MovieWatchProvider[] | null` (`{ provider_id, provider_name, logo_path }`) + `providers_synced_at`, e aggiunge `viewing_platforms: string[]` (nomi piattaforma deduplicati dai log dell'utente per quel film, identico a `SeriesSummary.episode_platforms`).
2. **Filtro Attori/Registi & `usePersonDetailData`**:
   - `matchesPeopleCreditsFilter` (`frontend/src/utils/trackerPeopleUtils.ts`) legge **esclusivamente `member.id` e `member.name`**.
   - `usePersonDetailData` (`frontend/src/hooks/trackers/usePersonDetailData.ts`) non legge `credits_summary` dal catalogo (usa `GET /trackers/people/{id}` e incrocia `myMovies` solo per `tmdb_id`, `status` e `custom_poster_path`).
   - **Scelta progettuale**: `MovieSummary.credits_summary` viene ridotto a **`{ id: number, name: string }[] | null`** (rimuovendo `role`, `department`, `profile_path`), e `useMoviePageLogic` passa `{ compactCredits: true }` a `useAutoSyncTrackerCredits`.
3. **Altri punti che oggi leggevano `movie.logs` fuori dal modale dettaglio (parità 100%)**:
   - **Voto personale (`ratingUtils.ts`)**: nel backend `MovieSummary.my_rating` diventa la **media** dei log con voto (scala DB `1..10`) anziché il solo ultimo voto, così `calculateMovieRating` dà lo stesso risultato esatto senza `logs`.
   - **Ordinamento *"Data ultima recensione"* e card *"Ultimo guardato"* (`trackerReviewSortUtils.ts`)**: usano già `my_last_watched_at` (`MAX(watched_at)` sui log datati) quando `logs` non è presente.
   - **Filtro Tag Recensione & Pagina Archivio Tag (`useFilteredMovies`, `useMovieFilterOptions`, `useMediaTagArchiveData`, `MediaTagModal`)**:
     - `MovieSummary` espone `review_tags: { id: number; category_name: string; colore?: string | null; count: number }[]` e `reviews_count: number` (0 B extra quando non ci sono tag).
     - Per l'apertura di un singolo tag in `MediaTagModal` / `MobileMediaTagModal` (che mostra e cerca i testi `notes` delle recensioni di quel tag), aggiungiamo un endpoint on-demand `GET /trackers/tags/{tag_id}/reviews`, evitando qualsiasi testo `notes` nel catalogo (Regola 6.1).
   - **Calendario Visioni nelle Statistiche Film (`useMovieWatchCalendar.ts`)**:
     - Oggi scorreva `myMovies[].logs` in RAM tagliando la data in UTC (`watched_at.substring(0, 10)`). Viene sostituito da un endpoint on-demand `GET /trackers/movies/watch-calendar?start_date=...&end_date=...` (gemello di `/trackers/series/watch-calendar`, in ora italiana `Europe/Rome` e con `JOIN user_movie_tracking`), chiamato solo quando si apre la tab Calendario delle Statistiche Film.

#### B. Misure Reali Prima / Dopo su `test-smart` (`dana.darc` = `762` film, `fap_distro` = `73` film)

| Utente (`N` film) | Metrica | PRIMA (`GET /trackers/movies`) | DOPO (`GET /trackers/movies/summary`) | Riduzione |
| :--- | :--- | :---: | :---: | :---: |
| **`dana.darc`** (`762` film) | Peso Grezzo JSON | `3.518.685 B` (`3.436,2 KB`) | `~1.410.365 B` (`~1.377,3 KB`) | **`-60,0%`** |
| **`dana.darc`** (`762` film) | Peso **GZip (liv. 6)** | **`994.932 B` (`971,6 KB`)** | **`~312.000 B` (`~305–319 KB`)** | **`-67% / -69%`** |
| **`dana.darc`** (`762` film) | Tempo Server (`p50`) & Query SQL | `3.613,5 ms` (`5` query ORM pesanti) | `< 150 ms` (`3` query Core scalari + `TypeAdapter`) | **`> 20×`** |
| **`fap_distro`** (`73` film) | Peso Grezzo / **GZip** | `304,3 KB` / **`86,5 KB`** | `~125 KB` / **`~29–30 KB`** | **`-65%`** |

**Composizione del peso residuo su `dana.darc` (`MovieSummary`, grezzo UTF-8)**:
1. `credits_summary` (`[{id, name}]`, ~21 persone/film): **`561,7 KB` (`~40%`)** — necessario per ricerca/filtro attori e registi a `0ms` in RAM;
2. `watch_providers` (`[{provider_id, provider_name, logo_path}]` IT flatrate/free/ads): **`176,1 KB` (`~12,5%`)** — necessario per filtro piattaforma e loghi vetrina Mobile;
3. Metadati `1:1` film e tracking (`title`, `original_title`, `poster_path`, `backdrop_path`, `collection_id/name/poster_path`, `genres`, `runtime`, `release_date`, `italy_release_date`, `vote_average`, `status`, `obtained_at`, `added_at`, `updated_at`, `providers_synced_at`, `watch_count`, `my_rating`, `my_last_watched_at`, `viewing_platforms`, `review_tags`, `reviews_count`; omessi `overview`, `logs`, `quotes`, `collection_backdrop_path` e `last_sync_at`): **`~47,5%`** (~`400 B` GZip/film).

### 1.2 Contratto API & Architettura Frontend Film
1. **Backend (`backend/domains/trackers/`)**:
   - `GET /trackers/movies/summary` → `List[MovieSummaryResponse]` assemblata con query SQLAlchemy Core scalari (`O(1)`, zero idratazione ORM di `TMDBMovie`/`UserMovieLog`, serializzazione `Response` con `TypeAdapter(List[MovieSummaryResponse]).dump_json(...)`).
   - `GET /trackers/movies/watch-calendar?start_date=YYYY-MM-DD&end_date=YYYY-MM-DD` → voci calendario visioni Film in `Europe/Rome` (con `JOIN user_movie_tracking`).
   - `GET /trackers/tags/{tag_id}/reviews` → recensioni Film e Serie dell'utente per il singolo tag cliccato in `MediaTagModal`.
   - `GET /trackers/movies` **resta attivo e invariato** per le app non ancora aggiornate e per eventuale rollback frontend.
   - Piccola bonifica contestuale in `get_tmdb_movie_extras` (`movie_service.py:646–649`): sostituire il caricamento ORM di tutti i film dell'utente con una query `IN (part_tmdb_ids)` sui soli film della saga.
2. **Frontend — Chiavi Isolate & Offline 7 Giorni (`movieKeys.ts` + `indexedDbPersister.ts`)**:
   - `movieKeys.summary()` → `['trackers', 'movies', 'summary']` (`staleTime: 15 min`, `refetchOnWindowFocus: false`).
   - `movieKeys.detail(tmdbId)` → **`['trackers', 'movie-detail', tmdbId]`** (fuori da `['trackers', 'movies']` e fuori da `VOLATILE_TRACKER_SEGMENTS`):
     - rimozione del `catch { return null }` in `useMovieDetail` così in assenza di rete TanStack Query conserva la scheda salvata in IndexedDB;
     - `staleTime: 15 min`, `gcTime: 7 giorni`, `networkMode: 'offlineFirst'`, `refetchOnWindowFocus: false`;
     - limite LRU di **25 schede Film** in `indexedDbPersister.ts` (`MAX_PERSISTED_MOVIE_DETAILS = 25`, `pruneMovieDetailLru`, `evictPersistedMovieDetails` su delete / replay `syncEngine`, e rimozione automatica della vecchia chiave monolitica `["trackers","movies"]` in `cleanupLegacyMonolithicCache`);
     - caricamento sempre attivo `useMovieDetail(tmdbId, isOpen)` nei modali dettaglio Desktop e Mobile, con avviso offline standard `!isRestoring && !movieDetail && (isError || fetchStatus === 'paused')`.
3. **Livello 2 — Risposte Canoniche `0 GET` sulla Spunta "Visto" (Senza Coda FIFO)**:
   - `POST /trackers/movies/{tmdb_id}/watched-all` e `DELETE /trackers/movies/{tmdb_id}/watched` restituiscono già il `MovieResponse` completo aggiornato:
     - **Nessuna coda FIFO** (a differenza degli episodi Serie TV non ci sono tap rapidi ripetuti sullo stesso film);
     - `onMutate`: aggiornamento ottimistico a `0ms` sia su `movieKeys.summary()` sia su `movieKeys.detail(tmdbId)` (se presente), salvando gli snapshot per eventuale rollback in `onError`;
     - `onSuccess`: scrittura diretta del `MovieResponse` canonico in `movieKeys.detail(tmdbId)` e del `MovieSummary` proiettato (`toMovieSummary(movieResponse)`) in `movieKeys.summary()`, **senza `invalidateQueries` su `summary` né su `movie-detail` in `onSettled` (`0 GET` per catalogo e scheda!)**; invalidazione `refetchType: 'active'` solo su `stats` / `full-stats` / `upcoming` / `watch-calendar`.
     - Stesso aggiornamento canonico (`0 GET` su catalogo e scheda) applicato anche a `addMovie`, `updateMovie`, `addMovieLog`, `updateMovieLog`, `deleteMovieLog` e alle mutazioni `quotes`.

---

## 2. Statistiche Film (`TRACKERS-069`) — `Europe/Rome`, Mezzanotti Sintetiche & Riscrittura SQL `O(1)`

### 2.1 Motivazione della Riscrittura SQL `O(1)` (Misure Reali)
Su `test-smart` (da PC verso Proxmox `192.168.11.15`):
- `dana.darc` (`762` film, `718` visioni):
  - `GET /trackers/movies/stats`: **`p50 = 3.427,1 ms`** (`p95 = 4.346,0 ms`);
  - `GET /trackers/movies/full-stats`: **`p50 = 3.930,8 ms`** (`p95 = 5.043,2 ms`).
- `fap_distro` (`73` film, `65` visioni):
  - `GET /trackers/movies/stats`: **`p50 = 397,2 ms`**;
  - `GET /trackers/movies/full-stats`: **`p50 = 401,8 ms`**.
- **Causa**: entrambi gli endpoint chiamano `repo.list_user_movie_trackings` e `repo.get_user_movie_logs`, idratando in ORM l'intera tabella `TMDBMovie` due volte (~`7 MB` di JSON `credits_summary` + `watch_providers` + `overview` trasferiti e deserializzati a ogni richiesta) solo per usare `(tmdb_id, title, runtime, genres)`.
- **Soluzione**: riscrivere `get_movie_dashboard_stats` e `get_movie_full_stats` (suddivisi in moduli snelli `< 300` righe: `movie_stats_service.py` + `movie_stats_queries.py`) con query SQLAlchemy Core scalari/aggregate a numero costante (`O(1)`), **con `JOIN user_movie_tracking`** per escludere le visioni di film rimossi dalla libreria (come `TRACKERS-066`) e fallback durata identico (`CASE WHEN m.runtime IS NOT NULL AND m.runtime > 0 THEN m.runtime ELSE 100 END`). Obiettivo: **`< 50 ms`** sia su `dana.darc` sia su `fap_distro`.

### 2.2 Allineamento Fuso Orario `Europe/Rome` & Mezzanotti Sintetiche
- Conversione in Python tramite `ZoneInfo("Europe/Rome")` (zero `AT TIME ZONE` in SQL, comportamento identico su SQLite e PostgreSQL 17):
  - `get_upcoming_movies`: `today = datetime.now(ROME_TZ).date()`;
  - `get_movie_dashboard_stats`: `movies_watched_this_year` calcolato sui confini `rome_day_bounds_utc(date(today_rome.year, 1, 1))[0] .. rome_day_bounds_utc(date(today_rome.year, 12, 31))[1]`;
  - `get_movie_full_stats`:
    - filtro `start_date` / `end_date` con `normalize_rome_period` (`rome_day_bounds_utc`);
    - `viewing_habits.by_hour`: ora italiana `'0'..'23'`, **escludendo** le visioni con `00:00:00.000 UTC` oppure `00:00:00.000 Europe/Rome` (che continuano invece a contare in giorni, mesi, totali, record e forecast);
    - `viewing_habits.by_day`: giorni della settimana in ora italiana con nomi standard italiani `WEEKDAYS_ITA` (`"Lunedì".."Domenica"`, già supportati da `DayOfWeekHabitsChart` sia con sia senza filtro periodo);
    - `personal_records`: giorno `YYYY-MM-DD` in `Europe/Rome` (con tie-breaker deterministico sul primo `log_id`);
    - `time_trend`: anno e mese in `Europe/Rome`;
    - `watchlist_forecast`: data stimata calcolata a partire da `today_rome`.

### 2.3 Differenze Esatte Misurate su `dana.darc` e `fap_distro` (Sola Lettura)
*(Oggi in produzione ci sono `0` log orfani di film rimossi dalla libreria; tutte le differenze seguenti sono quelle attese dal fix `UTC → Europe/Rome` e dall'esclusione delle mezzanotti esatte da `by_hour`)*:
- **`dana.darc` (`762` film, `718` log datati, `0` mezzanotti esatte)**:
  - Invariati: `movies_watched_this_year` (`718`), `total_watch_time` (`76.740` min), `completion_rate` (`94,1%`), `watchlist_forecast` (`2027-01-14`), `general_stats`, voti, rewatch, generi, piattaforme e **`time_trend`** (Ago 2026 resta `692` film / `1232.8` ore).
  - `personal_records`: da `276` film il `2026-08-06` (`UTC`) → **`270` film il `2026-08-07`** (`Europe/Rome`, giorno reale dell'import estivo).
  - `viewing_habits.by_hour` (somma `718` invariata, shift `+2h` estivo / `+1h` invernale): da `{'11':7, '13':39, '16':25, '17':27, '18':94, '19':8, '20':25, '21':166, '22':289, '23':38}` → **`{'0':287, '1':38, '13':7, '15':39, '18':25, '19':27, '20':94, '21':8, '22':27, '23':166}`**.
  - `viewing_habits.by_day`: da EN `UTC` `{'Tuesday':138, 'Wednesday':177, 'Thursday':320, 'Friday':42, 'Saturday':23, 'Sunday':18}` → IT `Europe/Rome` **`{'Martedì':77, 'Mercoledì':238, 'Giovedì':56, 'Venerdì':306, 'Sabato':23, 'Domenica':18}`**.
- **`fap_distro` (`73` film, `65` log totali di cui `48` datati e **`47` a `00:00:00.000 UTC`** da sola data / Letterboxd)**:
  - Invariati: `movies_watched_this_year` (`22`), `total_watch_time` (`7.596` min), `completion_rate` (`89,0%`), `watchlist_forecast` (`2027-05-04`), `personal_records` (`3` film il `2024-10-03`), `general_stats`, voti, rewatch, generi, piattaforme e `time_trend`.
  - `viewing_habits.by_hour`: da `{'0': 47, '23': 1}` (picco artificiale di `47` visioni senza orario) → **`{'0': 1}`** (le `47` visioni a mezzanotte esatta vengono escluse dalle fasce orarie, e l'unica visione con orario reale alle `23:xx UTC` invernali cade all'ora `'0'` italiana).
  - `viewing_habits.by_day`: da EN `UTC` `{'Monday':6, ..., 'Sunday':12}` → IT `Europe/Rome` **`{'Lunedì':7, 'Martedì':8, 'Mercoledì':6, 'Giovedì':8, 'Venerdì':2, 'Sabato':6, 'Domenica':11}`**.

---

## 3. Notifiche (`interactions`) — `staleTime`, `limit=50` sulla Campanella & Cursore `before_id` in Archivio

1. **Backend (`backend/domains/notifications/`)**:
   - Aggiungere il parametro opzionale `before_id: Optional[int] = Query(None, ge=1)` a `GET /interactions` (tipo di risposta invariato `List[InteractionResponse]`, 100% compatibile all'indietro).
   - Ordinamento deterministico `ORDER BY created_at DESC, id DESC` (aggiungendo il tie-breaker `id DESC` oggi assente) e filtro keyset `(created_at < anchor_ts) OR (created_at == anchor_ts AND id < before_id)` (1 lookup PK su `before_id`).
   - Eseguire `deliver_due_capsules_for_user` solo sulla prima pagina (`before_id is None`).
   - Migrazione Alembic additiva e idempotente (`e3f4a5b6c7d8_v15_9_13_interactions_cursor_idx.py`): `CREATE INDEX IF NOT EXISTS ix_interactions_recipient_created_id ON interactions (recipient_id, created_at DESC, id DESC)`.
2. **Frontend (`useNotifications.ts`, `useNotificationsInbox.ts`, `NotificationsPage.tsx`)**:
   - Separare `useCreateInteractionMutation()` in un hook leggero usato dai 5 tab Recensioni (`Movie`, `Series`, `Season`, `Episode`, `Book`), così aprire una scheda media non monta né invalida inutilmente le query della campanella.
   - **Campanella & Drawer (`NotificationsSidebar` / `MobileNotificationsSheet`)**:
     - `GET /interactions?unread_only=true&limit=50` e `GET /interactions?limit=50`;
     - `staleTime: 3 * 60 * 1000` (3 minuti) e `refetchOnWindowFocus: false` (l'apertura del drawer `isOpen === true` e le push Android continuano a invalidare `['interactions']` per l'aggiornamento immediato);
     - pulsante/link *"Apri archivio completo"* in fondo a `NotificationsTab` quando sono presenti 50 notifiche.
   - **Pagina Archivio (`/archivio/notifiche`, `NotificationsPage.tsx` + `useNotificationsPageLogic.ts`)**:
     - `useInfiniteQuery` (`['interactions', 'archive']`) con pagine da `50` (`limit=50`, `getNextPageParam`: se `lastPage.length === 50` → `lastPage[lastPage.length - 1].id`, altrimenti `undefined`), deduplica per `id` e pulsante **"Mostra precedenti"** sotto la tabella per caricare i blocchi storici più vecchi su richiesta.
     - `'interactions'` resta escluso da `indexedDbPersister.ts` (`VOLATILE_ROOT_KEYS`).

---

## 4. Resilienza TMDB (`TRACKERS-068`) — Cache 24h Anti-500, Timeout Uniformi & Log Espliciti

1. **Modulo Centralizzato `backend/domains/trackers/tmdb_resilience.py`**:
   - **Timeout uniforme**: `TMDB_TIMEOUT = httpx.Timeout(connect=5.0, read=12.0, write=5.0, pool=5.0)` adottato in tutti i punti di chiamata TMDB (`service.py`, `movie_service.py`, `tmdb_filter_utils.py`, `people_service.py`, `bingers_prefetch.py`, `bingers_episode_matcher.py`, `bingers_phantom_tmdb_loader.py`, `letterboxd_resolver.py`).
   - **Formattazione errori leggibile**: `format_tmdb_error(exc)` (`f"{type(exc).__name__}: {exc}"` o `repr(exc)` quando `str(exc)` è vuoto, come accade su `httpx.ConnectTimeout`), applicato a `service.py:843` (`"Backfill runtime fallito per serie %s: %s"`), `service.py:757` e a tutti i warning di sync/import TMDB.
   - **Cache ≥ 24h con Fallback Stale-on-Error (mai errore `500`)** sui 4 endpoint di catalogo statico:
     - `GET /trackers/tmdb/genres` (`{"genres": [...]}`)
     - `GET /trackers/tmdb/providers` (`{"results": [...]}`)
     - `GET /trackers/movies/genres` (`[...]`)
     - `GET /trackers/movies/providers` (`[...]`)
     - Doppia cache **RAM (TTL 24h) + copia JSON in `app_system_config`** (`key = "tmdb_cache:<endpoint>"`, tabella già introdotta in `v15.9.11` senza bisogno di nuove tabelle!): se TMDB va in timeout o risponde `5xx`/`429` anche subito dopo un riavvio del container, il backend serve l'ultima copia salvata (o contenitore vuoto `200 OK` al primo avvio assoluto) registrando un warning esplicito, **mai `500`**.
   - **Gestione errori uniforme sulle altre rotte foreground TMDB**:
     - Ricerca, discover, `/providers` singolo, `/preview` di titoli non ancora in DB: cattura di `httpx.HTTPError` → risposta controllata `503 Service Unavailable` con dettaglio chiaro in italiano anziché `500` non gestito;
     - `/movies/{id}/extras`: se fallisce solo la sotto-chiamata `/collection/{coll_id}`, restituisce comunque cast, registi e consigliati;
     - `POST /trackers/movies/sync-providers`: se TMDB risponde `404`, salva `watch_providers = []` e `providers_synced_at = now` così i film `404` non vengono ritentati ad ogni apertura.

---

## 5. Verifica Import / Sync Film (Bingers & Letterboxd — Lezione dalla `v15.9.12.1`)

### 5.1 Cosa è Emerso in Sola Lettura su Produzione (`test-smart`) e Codice
1. **Stato attuale del database (`813` film, `835` tracking, `783` log)**:
   - **`0` duplicati** in `tmdb_movies` (`tmdb_id` PK, `0` collisioni `(titolo, anno)`) e **`0` duplicati** in `user_movie_tracking` (`ux_user_movie_tracking`).
   - **`3` film segnaposto** in `tmdb_movies`, tutti creati il `13/12/2026` dall'import Bingers di **`dana.darc`** (`poster_path = NULL`, `overview = NULL`, `genres = NULL`, `runtime = NULL`, `vote_average = NULL`, `release_date = YYYY-01-01`, `1` log del `07/08/2026` senza voto né recensione), e **tutti e 3 restituiscono `404 Not Found` su TMDB**:
     1. **`1638523`** — *"Arthur and the Great Adventure"* (`2010-01-01`): su TMDB il film reale è **`42949`** (*Arthur e la guerra dei due mondi*, orig. *Arthur 3: la guerre des deux mondes*, titolo EN *Arthur and the Great Adventure*, `2010-08-22`), non ancora presente nella libreria di `dana.darc` (che ha `26505`, il 2° film).
     2. **`1717644`** — *"X-Men: Days of Future Past - Kitchen Sequence"* (`2014-01-01`): clip extra cancellata da TMDB (`dana.darc` ha già `127585` *X-Men - Giorni di un futuro passato* come `watched`).
     3. **`1729698`** — *"X-Men: Days of Future Past - The Rogue Cut"* (`2015-01-01`): versione alternativa cancellata da TMDB (`dana.darc` ha già `127585` come `watched`).
2. **Vulnerabilità trovate nel codice**:
   - **Bingers (`bingers_prefetch.py` & `bingers_utils.py`)**: quando `/movie/{mid}` dà `404` o timeout, `build_fallback_tmdb_movie` crea un `TMDBMovie` segnaposto permanente con `last_sync_at = now()`; inoltre `resolve_missing_tmdb_ids_by_tvdb` preferisce `tv_results` a `movie_results` senza guardare `row["type"]`, e `import_movie_rating_row` (`bingers_import_movies.py`) crea un finto rewatch se il log esistente ha già sia `notes` sia un `rating` diverso.
   - **Letterboxd (`letterboxd_resolver.py` & `letterboxd_sync.py`)**: non crea segnaposto, ma se `/movie/{tid}` va in timeout dopo il match della ricerca, lascia `tid` in `resolved` senza inserire la riga in `tmdb_movies`, causando un crash `500` (`ForeignKey IntegrityError` su `user_movie_tracking`); inoltre carica in RAM l'intera tabella `TMDBMovie` ORM (`select(TMDBMovie)`) e confronta i giorni di `diary.csv` in `UTC` invece che in `Europe/Rome`.

### 5.2 Correzioni Previste nel Codice (`v15.9.13`) + Decisione Aperta sulle 3 Righe in DB
1. **Prevenzione nel codice (`v15.9.13`)**:
   - **Bingers Film**: non creare **mai** `TMDBMovie` segnaposto. Se `/movie/{mid}` risponde `404` e il CSV fornisce `title` (+ `year`), tentare un fallback deterministico `/search/movie` (match esatto su titolo/titolo originale normalizzato + anno `±1`); se non c'è match univoco (o se TMDB è irraggiungibile), saltare la riga e riportarla in `skipped_unmatched_movies` (`skipped_unmatched_movies_count`). Correggere `resolve_missing_tmdb_ids_by_tvdb` (`movie_results` per `type == "movie"`) e `import_movie_rating_row` (aggiornare il voto sull'ultimo log esistente senza creare nuovi log).
   - **Letterboxd**: registrare `tid` in `resolved` **solo se** il `TMDBMovie` esiste già o è stato salvato con successo (altrimenti inserirlo in `unmatched_titles`, zero `IntegrityError`), sostituire `select(TMDBMovie)` con query scalare leggera `(tmdb_id, title, original_title, release_date)` e usare `Europe/Rome` in `_same_calendar_day`.
2. **Decisione approvata dall'utente per le 3 righe già in produzione (`Opzione 5A`)**:
   - Script post-deploy con anteprima `dry-run` di default, `--apply` con conferma interattiva `SI` (in un'unica transazione DB dopo il pre-fetch TMDB fuori transazione) e script finale di verifica in sola lettura `"TUTTO OK"`, documentati nella sezione `"DOPO IL DEPLOY — PASSI OBBLIGATORI"` (testati preventivamente su `test-smart`):
     - `1638523` (*Arthur and the Great Adventure*) → rimappa tracking e visione su **`42949`** (*Arthur e la guerra dei due mondi*, inserito in `tmdb_movies` con metadati TMDB completi) ed elimina `1638523`;
     - `1717644` (*Kitchen Sequence*) e `1729698` (*The Rogue Cut*) → eliminati (extra/alternate cut cancellati da TMDB, `0` voti e `0` note; `127585` *X-Men - Giorni di un futuro passato* già `watched`).

---

## 6. Pulizia Finale Documentazione

- **Già conformi**: `docs/ENVIRONMENTS.md`, `docs/DEPLOYMENT_NAS_QNAP.md` (banner `DISMESSO` presente), `docs/DOMAINS.md` (29 domini + Argon2), `docs/BACKLOG.md` (tabella e `INFRA-008` su `smartagenda.keystore` già presenti).
- **Da aggiornare in `v15.9.13`**:
  1. `docs/ARCHITECTURE.md` (riga 29: `Test QNAP PG 17 :5433` → `Test Proxmox PG 17 test-smart isolato con vita_test`);
  2. `docs/MANUALE_OPERATIVO.md` (sezione 13 `notifications` allineata a `Interaction` e `/interactions/*`, rimozione riferimento `auth_tokens` inesistente, campi reali `UserCategory`, fix typo `\resolveImageUrl`);
  3. `docs/BOOTSTRAP.md` e `docs/walkthrough.md` (percorsi `c:/Users/Fabrizio/Desktop/app/smart/v14`, **Argon2** al posto di `bcrypt`, `29` domini);
  4. `docs/GUIDA_APK_ANDROID.md` (nome app `Vita` e `apk/vita-vX.Y.Z.apk`).

---

## 7. Ordine di Sviluppo a Blocchi & Verifiche Prima di `"PRONTO PER LA BUILD"`

Sviluppo sequenziale in **6 blocchi** (ciascuno con test verdi prima di passare al successivo):
- **Blocco a)**: Catalogo Film leggero (`GET /trackers/movies/summary`, `movie-detail` on-demand offline 7gg + LRU 25, `review_tags`, `GET /trackers/tags/{id}/reviews`, `viewing_platforms`, `my_rating` come media, risposte canoniche `0 GET` senza coda FIFO) + parità filtri/ordinamenti Desktop & Mobile → **checkpoint intermedio con invio misure di peso e tempo su `dana.darc` e `fap_distro` prima di proseguire**;
- **Blocco b)**: Statistiche Film in SQL `O(1)` + `GET /trackers/movies/watch-calendar` in `Europe/Rome` (con esclusione film rimossi ed esclusione mezzanotti esatte da `by_hour`);
- **Blocco c)**: Notifiche (`staleTime` 3 min + `limit=50` sulla campanella, separazione `useCreateInteractionMutation`, cursore `before_id` + indice additivo `IF NOT EXISTS` per `"Mostra precedenti"` in Archivio);
- **Blocco d)**: Cache 24h generi/provider TMDB (RAM + `app_system_config` stale-on-error anti-500), `TMDB_TIMEOUT` uniforme e log esplicito `format_tmdb_error`;
- **Blocco e)**: Fix import Bingers Film e Letterboxd + script bonifica **Opzione 5A** (`cleanup_bingers_placeholder_movies.py` + `verify_movies_cleanup_prod.py`, provati su `test-smart`);
- **Blocco f)**: Pulizia documenti residui + verifica finale completa + `"PRONTO PER LA BUILD"` con sezione `"DOPO IL DEPLOY — PASSI OBBLIGATORI"`.

1. **Parità Catalogo Film (pytest + vitest)**:
   - Parità `1:1` su tutti i filtri (keyword titolo/titolo originale, generi include/exclude, piattaforme TMDB + piattaforme personali log, attori/registi, saghe, anno, posseduto, voto personale, tag recensione) e tutti gli ordinamenti (`last_review_desc`, `date_added_desc`, `rating_desc`, `release_date_desc/asc`, `obtained_desc`, `name_asc/desc`) tra `MovieResponse` vecchio e `MovieSummary` nuovo su `dana.darc` e `fap_distro`.
   - Test vitest per risposte canoniche `0 GET` sulla spunta visto/unwatch (senza coda FIFO), rollback su errore, LRU 25 schede `movie-detail` e stato offline `!isRestoring && !data && (isError || fetchStatus === 'paused')`.
2. **Statistiche Film `Europe/Rome` & Parità SQL (pytest + PG17 `test-smart`)**:
   - Test orari dedicati: visione alle `22:30` ora italiana in inverno (`CET`) e in estate (`CEST`) → ora `'22'`; visione alle `00:30` del 1° del mese → mese/anno nuovo; giorni del cambio d'ora di marzo e ottobre; esclusione `00:00:00.000` (`UTC` e `Europe/Rome`) solo da `by_hour`; esclusione visioni di film rimossi da `user_movie_tracking`.
   - Test di parità su `test-smart` (PG17) per `dana.darc` e `fap_distro` (tutti i campi non temporali identici bit-per-bit; campi temporali verificati contro il riferimento `Europe/Rome`) + misura tempi prima/dopo.
3. **Notifiche, Resilienza TMDB & Import Film (pytest + PG17 `test-smart`)**:
   - Test paginazione keyset `GET /interactions?limit=...&before_id=...` (anche con timestamp identici nello stesso secondo: zero duplicati, zero buchi, ordine monotono) e verifica `Index Scan` su PG17 `test-smart`.
   - Test cache 24h generi/provider TMDB: popolamento, hit in cache senza rete, timeout TMDB dopo scadenza 24h → `200 OK` con ultima copia salvata (anche dopo riavvio simulato leggendo da `app_system_config`), e formattazione `ConnectTimeout("")` non vuota nel log backfill.
   - Test import Bingers Film (`404` TMDB → nessun segnaposto creato + fallback titolo/anno o `skipped_unmatched_movies`) e Letterboxd (`timeout` su dettaglio → nessun `IntegrityError` FK).
4. **Suite Completa**: `pytest backend/tests -q`, `vitest run` e `npm run build` (`checkSync.js` + `tsc -b` + `vite build`) tutti verdi, file nuovi/modificati snelli (`< 350–400` righe) e `zero any`.
