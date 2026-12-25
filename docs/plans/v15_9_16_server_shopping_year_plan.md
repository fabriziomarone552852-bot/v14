# 📋 Piano di Sviluppo `v15.9.16` — Server Non-Bloccante (`TECH-011`), Spesa Scalabile (`PERF-003` + `SHOPPING-004`) & Vista Agenda Anno (`PERF-004`)

- **Versione Target**: `15.9.16` (incremento **PATCH** rispetto a `15.9.15`; lavorazione su `main` nella cartella principale senza worktree, `published: false`)
- **Voci Backlog Coperte**: **`TECH-011`**, **`PERF-003`**, **`SHOPPING-004`**, **`PERF-004`**
- **Consegna**: **3 commit Git separati** (**Blocco A — Server**, **Blocco B — Spesa**, **Blocco C — Agenda Anno & Task**), ognuno con suite di test verde e `scan_secrets.py --all-tracked` = `0` segreti
- **Compatibilità Telefoni `v15.9.15`**: **100% retrocompatibile** — tutti i vecchi endpoint restano attivi e funzionanti, marcati come deprecati per rimozione futura in `v15.10.x`
- **Stato**: 🟡 **In attesa di approvazione e commit di partenza** *(zero modifiche al codice applicate)*

---

## 📊 0. Misure Reali "PRIMA" (Rilevate in Sola Lettura su `test-smart`, PG17 `192.168.11.15`)

Tutte le misure sono state raccolte in sola lettura (`current_database() = 'test-smart'`, `current_user = 'vita_test'`, `TestClient` + contatore `before_cursor_execute` + compressione GZip reale).

### 0.1 Stato Attuale Server, Pool & Volumi `test-smart`
- **Route FastAPI registrate**: `369` totali (`324` `def` sincrone + **`45` `async def`**) + **`3` middleware/exception handler `async def`** (`48` punti `async def` totali).
- **Dimensionamento Thread vs Connessioni DB attuale**:
  - Uvicorn: `1` worker singolo (non modificabile per presenza scheduler promemoria `60s` e controllo notturno `04:15` nel `lifespan`);
  - Threadpool Starlette/AnyIO (`current_default_thread_limiter()`): **`40` thread** + `ThreadPoolExecutor` di `asyncio.to_thread`;
  - SQLAlchemy `QueuePool` ([`backend/core/settings.py`](file:///c:/Users/Fabrizio/Desktop/app/smart/v14/backend/core/settings.py)): `db_pool_size = 10` + `db_max_overflow = 20` = **max `30` connessioni** (`timeout = 30s`);
  - PostgreSQL 17 (`SHOW max_connections`): **`100` connessioni** totali sul server.
  - ⚠️ **Disallineamento rilevato**: `40+` thread potenziali contro un tetto di `30` connessioni nel `QueuePool` (rischio `QueuePool limit reached` sotto raffica, aggravato dalle route `async def` che trattengono aperta `Depends(get_db)` per tutta la durata delle chiamate HTTP esterne `httpx`).
- **Righe attuali su `test-smart`**: `inventory_batch = 833`, `shopping_products = 285`, `shopping_suppliers = 169`, `shopping_product_brands = 397`, `shopping_lists = 9`, `shopping_list_items = 44`, `events = 458`, `tasks = 33`, `daily_entries = 36`.
- **Indici mancanti rilevati su `inventory_batch`**: oggi esistono **solo** `inventory_batch_pkey (id)`, `ix_inventory_batch_brand_id` e `ix_inventory_batch_list_item_id`. **Mancano** indici su `(purchase_date, id)`, su `product_id` e su `supplier_id`.

### 0.2 Tabella Misure "PRIMA" (`fap_distro` e `dana.darc` su `test-smart`)

| Ambito / Operazione | Utente | Richieste HTTP | Query SQL | Tempo (`ms`) | Peso Raw (`KB`) | Peso GZip (`KB`) | Problema Architetturale |
| :--- | :---: | :---: | :---: | :---: | :---: | :---: | :--- |
| `GET /shopping/inventory-batches` *(intero storico 833 lotti)* | `fap_distro` | `1` | `10` | `227,5 ms` | `238,64 KB` | `17,71 KB` | Crescita illimitata `O(N)` (`~2,9 MB` raw a 10k scontrini) + salvato in IndexedDB |
| `GET /shopping/inventory-batches` *(intero storico 833 lotti)* | `dana.darc` | `1` | `10` | `164,2 ms` | `238,64 KB` | `17,71 KB` | Scaricato anche per filtrare "oggi" o contare acquisti negozio/brand |
| `GET /shopping/products` *(285 prodotti)* | `dana.darc` | `1` | `8` | `275,6 ms` | `194,82 KB` | `20,45 KB` | `_enrich_products_with_last_purchases` carica **tutti gli 833 ORM `InventoryBatch`** + cascata `lazy="selectin"` su `list_item`! |
| `GET /shopping/lists` *(9 liste, 44 articoli)* | `fap_distro` | `1` | **`20`** | `138,9 ms` | `4,62 KB` | `0,76 KB` | Cascata `lazy="selectin"` tra `ShoppingList`, `ShoppingGroup`, `ShoppingListItem`, `InventoryBatch`, `ShoppingProductBrand` |
| **Apertura Archivio Spesa** (`groups`+`lists`+`products`+`suppliers`+`brands`+`config`+`inventory-batches`) | `fap_distro` | **`7` GET** (> 6 socket APK!) | **`51`** | `687,5 ms` *(somma)* | **`509,39 KB`** | **`47,63 KB`** | `7` GET simultanee superano le 6 connessioni APK; scarica tutti i lotti anche aprendo la tab *Gruppi* |
| **Apertura "Scontrini di oggi"** (`useAdminReceiptSessionBatches`) | `fap_distro` | `1` *(globale)* | `10` | `227,5 ms` | `238,64 KB` | `17,71 KB` | Scarica tutto lo storico e filtra in JS con `toISOString().slice(0,10)` (**bug UTC 00:00–02:00**) |
| **Elimina / Sposta / Copia multipla** di `15` articoli | entrambi | **`15` POST/PATCH/DELETE** + **`30+` GET** invalidazione | `120+` | Raffica serializzata sui 6 socket | — | — | Non atomica (può fallire a metà) e accoda `15` voci separate nell'outbox offline |
| **Vista Anno — 1 singolo anno** (`6` endpoint separati `2026`) | `fap_distro` | `6` GET | `19` | `291,9 ms` *(somma)* | `28,87 KB` | `5,25 KB` | `6` round-trip separati + `/daily-entries` scarica tutte le note dell'anno per tenere solo `tipo='PX'` |
| **Vista Anno — 1 singolo anno** (`6` endpoint separati `2026`) | `dana.darc` | `6` GET | `18` | `176,3 ms` *(somma)* | `11,43 KB` | `2,10 KB` | `6` round-trip separati |
| **Apertura Pagina Anno (`useAgendaYear` con prefetch immediato `2026`+`2027`+`2025`)** | `fap_distro` / `dana.darc` | **`18` GET simultanee!** | **`51` / `48`** | `489,6` / `790,0 ms` | `52,90` / `31,08 KB` | `11,70` / `5,60 KB` | **Satura 3× il limite di 6 socket dell'APK Android**: i prefetch `2025`/`2027` bloccano `2026` |

---

## 🛠️ BLOCCO A — SERVER, CONCORRENZA & POOL DB (`TECH-011` — Commit 1)

### A.5 Zona Intoccabile: Serie TV in Periodo di Prova `shadow`
> [!IMPORTANT]
> Il periodo di prova `shadow` (10–14 giorni consecutivi a `0` discrepanze) di `user_series_progress` è attualmente **in corso in produzione**.  
> In `v15.9.16` **NON verrà modificata una sola riga** di:
> - `user_series_progress`, `user_series_progress_dirty`, modalità `shadow`/`table`/`legacy`, trigger PostgreSQL/SQLite e job notturno delle `04:15`;
> - tutte le route e funzioni di sincronizzazione/scrittura Serie TV (`add_series`, `get_series_detail`, `get_series_preview`, `add_season_log`, `add_item_to_list`, `sync_series_providers`, `sync_series_credits`, `import_bingers_data`, `sync_tmdb_series_lazy`, `sync_tmdb_series_metadata_only`, `sync_tmdb_episodes_for_seasons`, `background_full_sync_series`, `background_sync_tmdb_episodes`, `runtime_backfill_guard`).
>
> Queste `8` route sono inserite in una lista esplicita e documentata `SERIES_SHADOW_TRIAL_ALLOWLIST` nel nuovo test statico `test_async_db_guard.py`, da svuotare in `v15.10.x` dopo il passaggio a `"table"`.

---

### A.1 Censimento Completo dei `45` Endpoint `async def` + `3` Middleware/Handler e Correzione per Ciascuno

Principio applicato:
1. **Nessun `await` reale + solo DB/file sincrono** → convertire in **`def` sincrono** (eseguito nel threadpool FastAPI).
2. **`await` verso API esterne (`httpx`) o `await UploadFile.read()` + operazioni DB/CPU sincrone** → mantenere `async def`, **rimuovere `db: Session = Depends(get_db)` dalla firma** (così la connessione del pool non resta bloccata per `5–15 s` durante l'attesa HTTP!) ed eseguire ogni lettura/scrittura DB o calcolo CPU (es. compressione Pillow WebP) dentro **`await asyncio.to_thread(...)`** aprendo e chiudendo una `SessionLocal()` dedicata di pochi millisecondi.
3. **Solo `httpx.AsyncClient` + RAM, zero DB e zero I/O disco** → resta **`async def` puro** (è il caso d'uso ideale dell'event loop).
4. **Flussi sync/scrittura Serie TV (vincolo A.5)** → **INVARIATO in `v15.9.16`** (`SERIES_SHADOW_TRIAL_ALLOWLIST`).

#### Tabella Completa delle `45` Route `async def`

| # | File : Riga | Metodo & Path | Funzione | Uso DB / I/O Attuale | Azione in `v15.9.16` |
| :-: | :--- | :--- | :--- | :--- | :--- |
| 01 | `horoscope/router.py:15` | `GET /horoscope/daily` | `get_all_daily_horoscopes` | Solo `httpx` + cache RAM (`no get_db`) | **Resta `async def`** *(puro I/O HTTP asincrono)* |
| 02 | `horoscope/router.py:26` | `GET /horoscope/daily/{sign}` | `get_single_sign_horoscope` | Solo `httpx` + cache RAM (`no get_db`) | **Resta `async def`** *(puro I/O HTTP asincrono)* |
| 03 | `media/router.py:11` | `POST /media/upload` | `upload_image` | `await file.read()` + **Pillow resize/WebP e scrittura disco sincrona** (`process_and_save_image`) | **`asyncio.to_thread`**: `await file.read()`, poi `await asyncio.to_thread(process_and_save_image, ...)` |
| 04 | `media/router.py:30` | `POST /media/fetch-url` | `fetch_image_from_url` | `httpx.get` + **Pillow resize/WebP e scrittura disco sincrona** | **`asyncio.to_thread`**: download `httpx`, poi `await asyncio.to_thread(process_and_save_image, ...)` |
| 05 | `trackers/book_router.py:53` | `POST /trackers/books` | `add_book` | `httpx` (`enrich_book_on_save`) + query/commit `BookCatalog` e `UserBookTracking` sincroni su event loop | **`asyncio.to_thread` + rimozione `Depends(get_db)`**: lookup iniziale in `to_thread`, `await enrich_book_on_save`, salvataggio atomico in `to_thread` con guardia anti-duplicato |
| 06 | `trackers/book_router.py:75` | `GET /trackers/books/search` | `search_books` | `httpx` (Apple/Google/OL) + 4 query DB sincrone `find_catalog_ids_*` | **`asyncio.to_thread` + rimozione `Depends(get_db)`**: `await search_external_books(...)`, poi 1 blocco `to_thread` per arricchire `existing_book_id` |
| 07 | `trackers/book_router.py:87` | `GET /trackers/books/recommendations/preview` | `get_preview_book_recommendations` | `httpx` cascata generi + query DB sincrone catalogo locale | **`asyncio.to_thread` + rimozione `Depends(get_db)`**: letture DB catalogo isolate in `to_thread` |
| 08 | `trackers/book_router.py:108` | `GET /trackers/books/enrich-preview` | `enrich_book_preview` | Solo `httpx` (`no get_db`) | **Resta `async def`** *(puro I/O HTTP asincrono)* |
| 09 | `trackers/book_router.py:135` | `GET /trackers/books/resolve-preview` | `resolve_book_preview` | `httpx` + lettura/scrittura DB sincrona | **`asyncio.to_thread` + rimozione `Depends(get_db)`**: accesso DB isolato in `to_thread` |
| 10 | `trackers/book_router.py:289` | `GET /trackers/books/{book_id}/recommendations` | `get_book_recommendations` | Lettura DB libro/cache + `httpx` BigBook/Google + commit cache DB | **`asyncio.to_thread` + rimozione `Depends(get_db)`**: lettura cache DB in `to_thread`, fetch HTTP async con single-flight lock per `book_id`, persistenza cache in `to_thread` |
| 11 | `trackers/movie_router.py:78` | `POST /trackers/movies` | `add_movie` | Query DB + eventuale `httpx` TMDB + commit `TMDBMovie`/`UserMovieTracking`/`UserMovieLog` | **`asyncio.to_thread` + rimozione `Depends(get_db)`**: check DB in `to_thread`, fetch TMDB fuori sessione se mancante, upsert protetto da lock + `IntegrityError` in `to_thread` |
| 12 | `trackers/movie_router.py:90` | `GET /trackers/movies/search` | `search_movies` | `httpx` TMDB + eventuale lettura cache `config` (`db`) | **`asyncio.to_thread` + rimozione `Depends(get_db)`**: letture/scritture cache `tmdb_resilience` eseguite via `to_thread` con `SessionLocal()` |
| 13 | `trackers/movie_router.py:123` | `GET /trackers/movies/discover` | `discover_movies` | Solo `httpx` TMDB (`no get_db`) | **Resta `async def`** *(puro I/O HTTP asincrono)* |
| 14 | `trackers/movie_router.py:152` | `GET /trackers/movies/genres` | `get_movie_genres` | Cache RAM/DB `config` (`tmdb_resilience`) + `httpx` TMDB | **`asyncio.to_thread` + rimozione `Depends(get_db)`**: lettura/salvataggio `config` in `tmdb_resilience` isolati in `to_thread` |
| 15 | `trackers/movie_router.py:161` | `GET /trackers/movies/providers` | `get_movie_providers` | Cache RAM/DB `config` (`tmdb_resilience`) + `httpx` TMDB | **`asyncio.to_thread` + rimozione `Depends(get_db)`**: come #14 |
| 16 | `trackers/movie_router.py:170` | `POST /trackers/movies/sync-providers` | `sync_my_movie_providers` | Query DB film mancanti + `asyncio.gather` `httpx` + `db.commit()` sincrono | **`asyncio.to_thread` + rimozione `Depends(get_db)` + guardia `in_progress`**: carica ID in `to_thread`, fetch HTTP parallelo senza sessione aperta, salva batch in `to_thread` |
| 17 | `trackers/movie_router.py:179` | `POST /trackers/movies/sync-credits` | `sync_my_movie_credits` | Query DB film senza crediti + `httpx` + `db.commit()` sincrono | **`asyncio.to_thread` + rimozione `Depends(get_db)` + guardia `in_progress`**: come #16 |
| 18 | `trackers/movie_router.py:254` | `GET /trackers/movies/collections-summary` | `get_movie_collections_summary` | Già senza `get_db` e già usa `asyncio.to_thread` per lettura/scrittura DB! | **Già conforme** *(resta `async def`)* |
| 19 | `trackers/movie_router.py:272` | `GET /trackers/movies/cinema/province/{province_slug}` | `get_province_cinemas` | `httpx` ComingSoon + **ciclo sincrono `_find_tmdb_id_for_title(db, ...)`** su ogni film in sala! | **`asyncio.to_thread` + rimozione `Depends(get_db)`**: fetch HTML async, poi **1 sola funzione `to_thread` batch** che risolve tutti i titoli sul DB |
| 20 | `trackers/movie_router.py:282` | `GET /trackers/movies/cinema/province/{province_slug}/movie/{idf}` | `get_movie_showtimes` | Solo `httpx` + BeautifulSoup (`no get_db`; parsing BS4 leggero) | **Resta `async def`** *(nessun accesso DB)* |
| 21 | `trackers/movie_router.py:292` | `GET /trackers/movies/cinema/province/{province_slug}/theater/{cinema_slug}/{cinema_id}` | `get_cinema_schedule` | `httpx` ComingSoon + ciclo sincrono `_find_tmdb_id_for_title(db, ...)` | **`asyncio.to_thread` + rimozione `Depends(get_db)`**: come #19 |
| 22 | `trackers/movie_router.py:355` | `GET /trackers/movies/{tmdb_id}/extras` | `get_movie_extras` | `httpx` TMDB + query DB collezione/stato utente sincrone | **`asyncio.to_thread` + rimozione `Depends(get_db)`**: fetch TMDB async, arricchisci stato DB utente in `to_thread` |
| 23 | `trackers/movie_router.py:375` | `GET /trackers/movies/{tmdb_id}` | `get_movie_detail` | Se il film è già in `tmdb_movies`: solo DB; se manca: `httpx` TMDB + DB | **`asyncio.to_thread` + rimozione `Depends(get_db)`**: lettura DB in `to_thread` (`0` attese HTTP nel 99% dei casi); se `movie is None`, fetch TMDB async + upsert e lettura dettaglio in `to_thread` |
| 24 | `trackers/movie_router.py:467` | `GET /trackers/movies/{tmdb_id}/providers` | `get_movie_single_providers` | Lettura/salvataggio cache `watch_providers` su `TMDBMovie` + `httpx` | **`asyncio.to_thread` + rimozione `Depends(get_db)`**: lettura cache e salvataggio isolati in `to_thread` |
| 25 | `trackers/router.py:76` | `GET /trackers/series/{tmdb_id}/extras` | `get_series_extras` | `httpx` TMDB + eventuale lettura sola-lettura `TMDBSeries` *(zero sync episodi, zero progress)* | **`asyncio.to_thread` + rimozione `Depends(get_db)`** *(sola lettura metadati extras, zero tocco a sync/progress Serie TV)* |
| 26 | `trackers/router.py:84` | `GET /trackers/series/search` | `search_series` | `httpx` TMDB (`db` passato ma usato solo per cache statica) | **`asyncio.to_thread` + rimozione `Depends(get_db)`** *(nessun tocco a sync/progress Serie TV)* |
| 27 | `trackers/router.py:184` | `POST /trackers/series` | `add_series` | Chiama `sync_tmdb_series_lazy` + crea `UserSeriesTracking` (scatta trigger `user_series_progress`) |  🛡️ **INVARIATO per vincolo A.5** (`SERIES_SHADOW_TRIAL_ALLOWLIST`) |
| 28 | `trackers/router.py:251` | `POST /trackers/series/sync-providers` | `sync_series_providers` | Sincronizzazione Serie TV (`TMDBSeries`) | 🛡️ **INVARIATO per vincolo A.5** (`SERIES_SHADOW_TRIAL_ALLOWLIST`) |
| 29 | `trackers/router.py:259` | `POST /trackers/series/sync-credits` | `sync_series_credits` | Sincronizzazione Serie TV (`TMDBSeries`) | 🛡️ **INVARIATO per vincolo A.5** (`SERIES_SHADOW_TRIAL_ALLOWLIST`) |
| 30 | `trackers/router.py:266` | `GET /trackers/series/{tmdb_id}` | `get_series_detail` | Innesca `background_full_sync_series` (sync episodi TMDB + trigger dirty) | 🛡️ **INVARIATO per vincolo A.5** (`SERIES_SHADOW_TRIAL_ALLOWLIST`) |
| 31 | `trackers/router.py:344` | `POST /trackers/series/{tmdb_id}/seasons/{season_number}/logs` | `add_season_log` | Chiama `add_series` → `sync_tmdb_series_lazy` | 🛡️ **INVARIATO per vincolo A.5** (`SERIES_SHADOW_TRIAL_ALLOWLIST`) |
| 32 | `trackers/router.py:545` | `POST /trackers/lists/{list_id}/items` | `add_item_to_list` | Chiama `sync_tmdb_series_lazy` quando `series_tmdb_id` è presente | 🛡️ **INVARIATO per vincolo A.5** (`SERIES_SHADOW_TRIAL_ALLOWLIST`) |
| 33 | `trackers/router.py:591` | `GET /trackers/series/{tmdb_id}/providers` | `get_series_providers` | Aggiorna `TMDBSeries.watch_providers` | 🛡️ **INVARIATO per vincolo A.5** (`SERIES_SHADOW_TRIAL_ALLOWLIST`) |
| 34 | `trackers/router.py:600` | `GET /trackers/series/{tmdb_id}/preview` | `get_series_preview` | Chiama `sync_tmdb_series_metadata_only` + `background_sync_tmdb_episodes` | 🛡️ **INVARIATO per vincolo A.5** (`SERIES_SHADOW_TRIAL_ALLOWLIST`) |
| 35 | `trackers/router.py:649` | `GET /trackers/tmdb/genres` | `get_tmdb_genres` | Cache `config` (`tmdb_resilience`) + `httpx` TMDB *(zero tabelle Serie TV)* | **`asyncio.to_thread` + rimozione `Depends(get_db)`** *(usa lo stesso helper `tmdb_resilience` di #14)* |
| 36 | `trackers/router.py:656` | `GET /trackers/tmdb/providers` | `get_tmdb_providers` | Cache `config` (`tmdb_resilience`) + `httpx` TMDB *(zero tabelle Serie TV)* | **`asyncio.to_thread` + rimozione `Depends(get_db)`** *(come #35)* |
| 37 | `trackers/router.py:663` | `GET /trackers/tmdb/discover` | `discover_tmdb_series` | Solo `httpx` TMDB (`db` non usato per scritture) | **Rimuovi `Depends(get_db)` inutilizzato** → resta `async def` puro HTTP |
| 38 | `trackers/router.py:695` | `GET /trackers/people/search` | `search_people` | Solo `httpx` TMDB (`no get_db`) | **Resta `async def`** *(puro I/O HTTP asincrono)* |
| 39 | `trackers/router.py:704` | `GET /trackers/people/{person_id}` | `get_person_detail` | Solo `httpx` TMDB (`no get_db`) | **Resta `async def`** *(puro I/O HTTP asincrono)* |
| 40 | `trackers/router.py:861` | `POST /trackers/sync/bingers/import` | `import_bingers_data` | Sincronizzazione massiva episodi Serie TV + trigger `user_series_progress` | 🛡️ **INVARIATO per vincolo A.5** (`SERIES_SHADOW_TRIAL_ALLOWLIST`) |
| 41 | `trackers/router.py:894` | `POST /trackers/sync/letterboxd/import` | `import_letterboxd_data` | **Solo Film**: `await file.read()`, `httpx` TMDB film, poi persistenza DB sincrona | **`asyncio.to_thread` + rimozione `Depends(get_db)` + guardia `in_progress` per utente**: estrazione ZIP + fetch TMDB async, scrittura DB film in `to_thread` |
| 42 | `weather/router.py:21` | `GET /weather/forecast` | `get_forecast` | Solo `httpx` Open-Meteo + cache RAM (`no get_db`) | **Resta `async def`** *(puro I/O HTTP asincrono)* |
| 43 | `weather/router.py:42` | `GET /weather/history` | `get_history` | Solo `httpx` Open-Meteo + cache RAM (`no get_db`) | **Resta `async def`** *(puro I/O HTTP asincrono)* |
| 44 | `weather/router.py:61` | `GET /weather/search` | `search_locations` | Solo `httpx` Open-Meteo + cache RAM (`no get_db`) | **Resta `async def`** *(puro I/O HTTP asincrono)* |
| 45 | `weather/router.py:73` | `GET /weather/reverse` | `reverse_location` | Solo `httpx` Nominatim + cache RAM (`no get_db`) | **Resta `async def`** *(puro I/O HTTP asincrono)* |

#### Middleware, Exception Handlers & Job Lifespan (`+3` funzioni `async def`)

| # | File : Riga | Componente | Problema Attuale | Azione in `v15.9.16` |
| :-: | :--- | :--- | :--- | :--- |
| 46 | [`system_boot/guards.py:72`](file:///c:/Users/Fabrizio/Desktop/app/smart/v14/backend/domains/system_boot/guards.py#L72-L98) | `system_boot_guard` (middleware HTTP) | Al primo avvio (`_cached_ready == False`) apre `SessionLocal()` ed esegue `9` query sincrone sull'event loop (e senza lock se arrivano 6 richieste insieme) | `asyncio.Lock` globale `_boot_check_lock` + `await asyncio.to_thread(_compute_boot_status_with_own_session)` |
| 47 | [`backend/main.py:173`](file:///c:/Users/Fabrizio/Desktop/app/smart/v14/backend/main.py#L173-L178) | `global_exception_handler` | `async def` con scrittura sincrona su file `open("error_500.log", "a")` | Converti in **`def` sincrono** (supportato nativamente da Starlette) o `await asyncio.to_thread(_append_error_log, ...)` |
| 48 | [`backend/main.py:181`](file:///c:/Users/Fabrizio/Desktop/app/smart/v14/backend/main.py#L181-L186) | `validation_exception_handler` | `async def` con scrittura sincrona su file `open("error_500.log", "a")` | Come #47 |

*(Verifica job background: `reminder_scheduler_loop` in [`reminder_scheduler.py:308`](file:///c:/Users/Fabrizio/Desktop/app/smart/v14/backend/domains/notifications/reminder_scheduler.py#L308-L320) usa **già** `await asyncio.to_thread(_run_tick_sync)`.)*

---

### A.2 Analisi Concorrenza & Doppio Tocco (Cosa Cambia Passando all'Esecuzione Parallela su Thread)

Finché i blocchi DB sincroni giravano dentro `async def` sull'event loop, nessun'altra coroutine poteva eseguire codice tra una `SELECT` ("esiste già?") e la successiva `INSERT` + `COMMIT` (a meno di un `await` intermedio). Spostando i blocchi DB nei thread (`def` o `asyncio.to_thread`), due richieste ravvicinate (es. **doppio tocco** su *"Aggiungi"*, due schede aperte o retry automatico) girano in parallelo su due connessioni PostgreSQL diverse.

Ecco **tutti i punti a rischio individuati** verificando gli indici reali su `test-smart` e la protezione prevista per ciascuno:

1. **Aggiunta Film & Sync Metadati (`POST /trackers/movies`, `GET /trackers/movies/{tmdb_id}`)**:
   - *Rischio*:
     - `tmdb_movies` ha `PRIMARY KEY (tmdb_id)` e `user_movie_tracking` ha `UNIQUE (user_id, movie_tmdb_id)` (`ux_user_movie_tracking`): un doppio tocco che superi il check `SELECT` iniziale farebbe fallire il secondo thread con `IntegrityError` (`HTTP 500`);
     - se `payload.status == "watched"`, `add_movie` (`movie_service.py:1007-1015`) controlla `if not logs:` e inserisce un `UserMovieLog` iniziale (tabella `user_movie_logs` senza vincolo `UNIQUE`, perché sono ammessi rewatch): un doppio tocco creerebbe **2 visioni identiche**!
   - *Protezione*:
     - dizionario di lock per chiave `_movie_user_locks[(user_id, tmdb_id)]` e `_movie_catalog_locks[tmdb_id]` (protetto da mutex leggero con pulizia LRU) + cattura di `IntegrityError` con `db.rollback()` e rilettura della riga già inserita: il doppio tocco diventa **idempotente (`200/201` con 1 sola riga e max 1 log iniziale, zero `500`)**.

2. **Aggiunta Libro & Raccomandazioni (`POST /trackers/books`, `GET /trackers/books/{book_id}/recommendations`)**:
   - *Rischio*:
     - `book_catalog` ha `UNIQUE` **solo** su `google_books_id` (`ix_book_catalog_google_books_id`), mentre `isbn_13` e `open_library_key` hanno indici non-unici! Durante i `1–3 s` di `await enrich_book_on_save(...)`, un doppio tocco su un libro Apple Books / Open Library creerebbe **2 righe duplicate in `book_catalog`**, mentre su un libro Google Books causerebbe `IntegrityError` (`500`). Anche `user_book_tracking` ha `ux_user_book_tracking (user_id, book_id)`.
   - *Protezione*:
     - lock per chiave libro normalizzata (`google_books_id` / `isbn_13` / `open_library_key` / `titolo+autore`) + lock `(user_id, book_key)` attorno a `add_book`, più `SAVEPOINT` (`db.begin_nested()`) con recupero su `IntegrityError`;
     - single-flight lock per `book_id` in `get_book_recommendations` così due aperture simultanee non chiamano due volte Big Book API.

3. **Sync Massivi Crediti/Provider Film & Import Letterboxd (`POST /trackers/movies/sync-providers`, `/sync-credits`, `/trackers/sync/letterboxd/import`)**:
   - *Rischio*: due chiamate concorrenti dello stesso utente (es. mount Desktop + cambio scheda o doppio click) eseguono il doppio delle chiamate TMDB e fanno commit concorrenti sulle stesse righe `tmdb_movies` / `user_movie_logs`.
   - *Protezione*: guardia in memoria per utente (`_in_progress_movie_provider_sync: set[int]`, `_in_progress_movie_credit_sync: set[int]`, `_in_progress_letterboxd_import: set[int]` con `threading.Lock`, stesso pattern collaudato di `runtime_backfill_guard.py`). Per i due sync automatici risponde subito `{"synced": 0, "already_running": True}`; per l'import Letterboxd risponde `409 Conflict` (*"Importazione Letterboxd già in corso"*).

4. **Cache Persistente `config` (`tmdb_resilience.py`: `/movies/genres`, `/movies/providers`, `/tmdb/genres`, `/tmdb/providers`)**:
   - *Rischio*: a cache scaduta, due richieste simultanee chiamano entrambe TMDB e tentano entrambe `INSERT INTO config (key, ...)` causando `IntegrityError` sulla PK `key`.
   - *Protezione*: `asyncio.Lock` per `cache_name` (una sola richiesta contatta TMDB, la seconda attende e legge la cache fresca) + salvataggio DB con `SAVEPOINT` / `IntegrityError` fallback su `UPDATE`.

5. **Creazione al Volo di Prodotti, Brand e Fornitori nella Spesa (`shopping/service.py` & `repository.py`)**:
   - *Rischio*:
     - `shopping_products` ha `uq_shopping_products_name_normalized`, `shopping_product_brands` ha `uq_shopping_product_brands`, `shopping_list_items` ha `ux_shopping_list_items_open_name` (articoli aperti della stessa lista), mentre **`shopping_suppliers` NON ha un vincolo `UNIQUE` su `name_normalized`**! Due thread paralleli che creano lo stesso nuovo brand/fornitore possono generare un duplicato in `shopping_suppliers`, o sollevare `IntegrityError` (`500`) su `shopping_products` / `shopping_product_brands` / `shopping_list_items`.
   - *Protezione*:
     - `threading.Lock` per nome normalizzato in `_resolve_brand_id` / `create_supplier` + recupero `IntegrityError` con `db.begin_nested()` in `get_or_create_product_by_name` e `get_or_create_product_brand_link`, e conversione pulita di `IntegrityError` su `ux_shopping_list_items_open_name` in `HTTP 409` (*"Esiste già un articolo aperto con questo prodotto nella lista"*).

---

### A.3 Verifica Compatibilità Threadpool vs Pool Connessioni DB (Senza Aumentare `--workers`)

| Parametro | Valore Attuale (`v15.9.15`) | Valore Proposto (`v15.9.16`) | Motivazione |
| :--- | :---: | :---: | :--- |
| Worker Uvicorn (`--workers`) | `1` | **`1` (INVARIATO)** | Obbligatorio: `reminder_scheduler_loop` e controllo notturno `04:15` girano nel `lifespan` |
| Token Threadpool FastAPI/AnyIO (`total_tokens`) | `40` *(default Starlette)* | **`24`** (`settings.threadpool_max_tokens`) | Impedisce che una raffica di richieste apra più thread di quanti ne regga il pool DB |
| Concorrenza `asyncio.to_thread` su DB (`_db_thread_semaphore`) | Illimitata *(default executor)* | **Max `6` simultanei** (`Semaphore(6)`) | Limita le sessioni `SessionLocal()` aperte dai blocchi `to_thread` delle route `async def` |
| Picco massimo sessioni DB contemporanee nel processo | `40 + N > 30` ❌ | **`24 + 6 + 2 (scheduler/health) = 32`** ✅ | Strettamente inferiore alla capienza massima del `QueuePool` (`36`) |
| SQLAlchemy `db_pool_size` + `db_max_overflow` | `10 + 20 = 30` | **`12 + 24 = 36`** | `36 > 32` (zero `QueuePool limit reached`) e `36 << 100` (`max_connections` di PG17 su `192.168.11.15`, lasciando >60 connessioni libere per backup, admin e `test-smart`) |
| Connessione DB tenuta aperta durante `await httpx` | **Sì (`5–15 s`)** ❌ | **No (`2–15 ms` solo nel `to_thread`)** ✅ | Riduce di oltre 100× il tempo di occupazione delle connessioni sulle chiamate esterne |

---

### A.4 Guardie Automatiche nei Test (`pytest`)

1. **Test Statico `backend/tests/test_async_db_guard.py`**:
   - Ispeziona a ogni `pytest` tutte le `APIRoute` di `backend.main:app` e i middleware HTTP:
     - **fallisce** se una route `async def` (fuori dalla `SERIES_SHADOW_TRIAL_ALLOWLIST` delle `8` route Serie TV protette da A.5) dichiara un parametro `Session` / `Depends(get_db)` nella firma o nelle dipendenze dirette;
     - **fallisce** via analisi AST se una funzione `async def` fuori allowlist istanzia `SessionLocal()` direttamente nel corpo della coroutine anziché passarla a `asyncio.to_thread(...)`;
     - verifica anche che `SERIES_SHADOW_TRIAL_ALLOWLIST` non cresca mai oltre le `8` route attuali.
2. **Contatore Query SQL `O(1)` (`SQLQueryCounter` / `count_sql_queries` in `backend/tests/conftest.py`)**:
   - Helper riutilizzabile basato su `sqlalchemy.event.listen(engine, "before_cursor_execute", ...)` che conta le query eseguite da una chiamata e verifica l'invarianza `O(1)` (`queries(N=10) == queries(N=150)`), usato nei test di questo piano per Spesa e Vista Anno.

---

## 🛒 BLOCCO B — SPESA: STORICO SCONTRINI A CURSORE, `SHOPPING-004` & AZIONI MULTIPLE ATOMICHE (`PERF-003` + `SHOPPING-004` — Commit 2)

### B.1 Storico Scontrini a Pagine con Cursore + Filtri e Totali Lato Server + Rimozione `fetchAllInventoryBatches` & `lazy="selectin"`

L'ispezione del frontend mostra che oggi `fetchAllInventoryBatches()` viene chiamata in **6 punti diversi** per 3 scopi differenti. Li separiamo in modo pulito così nessuna schermata scarica mai l'intero storico:

1. **Nuovo Endpoint Paginato a Cursore per gli Scontrini/Lotti — `GET /shopping/inventory-batches/paged`**:
   - **Parametri**:
     - `cursor: Optional[str] = None` — cursore opaco keyset `(sort_value, purchase_date, id)` (**zero `OFFSET`**);
     - `limit: int = 50` (`1..200`);
     - `start_date: Optional[date] = None`, `end_date: Optional[date] = None`, `today_rome: bool = False`;
     - `supplier_id: Optional[int] = None`, `brand_id: Optional[int] = None`, `product_id: Optional[int] = None`;
     - `q: Optional[str] = None` *(ricerca case-insensitive su nome prodotto, brand, negozio e note articolo)*;
     - `only_offers: bool = False`, `only_anomalies: bool = False` *(stessa regola esatta in SQL: `quantity_purchased <= 0 OR purchase_price <= 0 OR (purchase_price / NULLIF(quantity_purchased, 0)) > 45 OR (purchase_price / NULLIF(quantity_purchased, 0)) < 0.15 OR supplier_id IS NULL`)*;
     - `sort_field: Literal["purchaseDate", "productName", "purchasePrice", "unitPrice"] = "purchaseDate"`, `sort_dir: Literal["asc", "desc"] = "desc"`;
     - `include_summary: bool = True` *(calcolato sulla 1ª pagina / cambio filtri)*.
   - **Risposta (`InventoryBatchesPageResponse`)**:
     - `items: List[ItemBatchResponse]` *(la pagina richiesta, caricata con query SQL / join espliciti senza cascata `lazy="selectin"`)*;
     - `next_cursor: Optional[str]`, `has_more: bool`;
     - `summary: Optional[InventoryBatchesSummary]` calcolato **in SQL su TUTTO lo storico che rispetta i filtri attivi** (`total_count`, `total_amount`, `anomalies_count`, `offers_count`): in questo modo **ricerca, filtri e totali del Data Grid Admin e dei modali Fornitore/Brand valgono sempre sull'intero archivio storico**, non solo sulle 50 righe visibili!

2. **Riepiloghi `1:1` in SQL per Tab Prezzi, Prodotti, Negozi, Brand e Admin Anagrafiche/Merge**:
   - **Tab Prezzi (`ShoppingArchivePricesTab`)**: nuovo endpoint `1:1` leggero **`GET /shopping/products/price-summaries?lookback_days=365&q=...`** (`enabled: activeTab === 'prezzi'`) che calcola in SQL per ogni prodotto con acquisti: `batches_count`, `lowest_price`, `lowest_supplier`, `lowest_date`, `avg_price`, `latest_price`, `latest_supplier`, `latest_date`, `unit_name` (con fallback automatico su tutto lo storico se un prodotto non ha acquisti nella finestra `lookback`, mantenendo parità 1:1 con la logica attuale).
   - **Anagrafiche Prodotti, Negozi e Brand (`GET /shopping/products`, `/shopping/suppliers`, `/shopping/brands`)**:
     - Sostituiamo in `_enrich_products_with_last_purchases` (`shopping/service.py:1801`) il caricamento in memoria di tutti gli `833+` oggetti ORM `InventoryBatch` con **2 query SQL scalari aggregate** (`GROUP BY` + `DISTINCT ON` / window function `ROW_NUMBER()` compatibile PG17 + SQLite), aggiungendo i campi leggeri `purchase_count` e `last_unit_name` su `ShoppingProductResponse` e `purchase_count` + `last_purchase_date` su `ShoppingSupplierResponse`.
     - Effetto immediato: `ShoppingArchivePage` (all'apertura sulla tab *Gruppi*), `ShoppingArchiveProductsTab`, `SuppliersPage`, `AdminShoppingEntitiesSection` e `AdminShoppingMergeProductsSection` **non chiamano più `fetchAllInventoryBatches()`** (`7` GET all'apertura Archivio Spesa scendono a **`5` GET**, sotto il limite di `6` connessioni dell'APK, e il payload scende da `509 KB` a `~265 KB` raw!).

3. **Rimozione dei `6` `lazy="selectin"` nei Modelli Spesa & Esclusione IndexedDB**:
   - Rimuoviamo `lazy="selectin"` dalle 6 relazioni ORM (`InventoryBatch.brand`, `ShoppingProduct.product_brands`, `ShoppingList.items`, `ShoppingListItem.inventory_batches`, `ShoppingGroup.members`, `ShoppingGroup.shopping_lists`), mantenendo `selectinload(...)` esplicito solo nei metodi repository che espongono davvero quelle relazioni: le query SQL di `GET /shopping/lists` scendono da `20` a `~8` costanti `O(1)` e quelle di `GET /shopping/products` da `8` a `4`.
   - In [`indexedDbPersister.ts`](file:///c:/Users/Fabrizio/Desktop/app/smart/v14/frontend/src/offline/indexedDbPersister.ts) escludiamo da `shouldPersistQuery` i segmenti storici/volatili di `'shopping'` (`'batches'`, `'batches-paged'`, `'price-summaries'`, `'product-batches'`, `'community-prices'`, `'admin'`) e aggiorniamo `QUERY_CACHE_BUSTER = 'v15.9.16'` rimuovendo l'eventuale chiave legacy `["shopping","batches","all"]`.

4. **`SHOPPING-004` — Ricerca & Consultazione Prezzi per Brand nel Modale Dettaglio Prodotto (Desktop & Mobile)**:
   - **Caricamento On-Demand**: all'apertura di [`ShoppingCatalogProductDetailModal.tsx`](file:///c:/Users/Fabrizio/Desktop/app/smart/v14/frontend/src/components/archive/shopping/products/ShoppingCatalogProductDetailModal.tsx) (e di `ShoppingProductPriceModal` / `MobileShoppingProductPriceModal` nella tab Prezzi), lo storico del singolo prodotto viene caricato su chiave separata `['shopping', 'product-batches', productId]` tramite **`GET /shopping/products/{product_id}/inventory-batches?cursor=...&limit=50`** (`enabled: isOpen && productId > 0`, `AbortSignal` `signal` collegato, caricamento successivo con `"Mostra altri"` / scroll se un singolo prodotto supera i 50 acquisti).
   - **Componenti Riusati & UI (Desktop e Mobile)**:
     - All'interno di [`ShoppingItemPriceHistoryPanel.tsx`](file:///c:/Users/Fabrizio/Desktop/app/smart/v14/frontend/src/components/shared/shopping/ShoppingItemPriceHistoryPanel.tsx) (usato sia nella colonna centrale Desktop di `ShoppingCatalogProductDetailModal` sia dentro `MobileShoppingItemInsightsTabs` nel `MobileBaseModal` con `.fade-scrollbar` su Mobile):
       1. **Barra di ricerca compatta** (stesso stile input con lente `SearchIcon` e pulsante `CloseIcon` già usato nelle toolbar Spesa) per cercare istantaneamente tra i prezzi registrati per **Brand/Marca, Negozio, Lista o Note**;
       2. **Selettore vista `"Per Brand"` | `"Cronologico"`** (riusando lo stesso pill-switcher compatto `bg-gray-100 p-1 rounded-xl` già presente in cima al pannello):
          - nella vista **"Per Brand"** (predefinita nel modale dettaglio prodotto catalogo), le rilevazioni di prezzo sono raggruppate per **Marca** (con gruppo finale *"Senza marca"* per gli acquisti generici): ogni intestazione Brand mostra nome marca, eventuale badge giudizio già esistente (`parseBrandPreference`), numero rilevazioni, **miglior prezzo** (e negozio) e **ultimo prezzo**, e si espande/chiude con la freccia `ChevronDown` animata (`transition-transform duration-200 rotate-180`) standardizzata nell'app;
          - nella vista **"Cronologico"**, mantiene la lista temporale dal più recente al più vecchio filtrata dalla barra di ricerca.
       3. **Stati di caricamento onesti (`0px` shift)**: nessun falso `"0"` sui contatori durante il fetch iniziale, cerchio `LoadingIcon` centrato nell'area lista e messaggio compatto con pulsante **`"Riprova"`** in caso di errore o query `paused` offline.
       4. **Fix Input Numerici**: nei due modali prezzo esistenti ([`ShoppingProductPriceModal.tsx:103`](file:///c:/Users/Fabrizio/Desktop/app/smart/v14/frontend/src/components/archive/shopping/ShoppingProductPriceModal.tsx#L102-L109) e [`MobileShoppingProductPriceModal.tsx:92`](file:///c:/Users/Fabrizio/Desktop/app/smart/v14/frontend/src/mobile/components/modals/shopping/MobileShoppingProductPriceModal.tsx#L91-L98)) sostituiamo `<input type="number">` con `type="text" inputMode="numeric"` in conformità alle regole UI del progetto.

---

### B.2 "Scontrini di oggi" Chiesti al Server in `Europe/Rome`

- **Problema attuale**: [`useAdminReceiptSessionBatches.ts:32-37`](file:///c:/Users/Fabrizio/Desktop/app/smart/v14/frontend/src/components/admin/useAdminReceiptSessionBatches.ts#L32-L37) calcola `todayStr = new Date().toISOString().slice(0, 10)` (**in UTC**: tra mezzanotte e l'1:00/2:00 di notte ora italiana restituisce ancora la data di ieri!) e chiama `fetchAllInventoryBatches()` scaricando tutto lo storico. Inoltre nel backend [`shopping/service.py:319`](file:///c:/Users/Fabrizio/Desktop/app/smart/v14/backend/domains/shopping/service.py#L319-L320) `_today()` usa `date.today()` (legato al fuso UTC del container Docker).
- **Correzione**:
  1. Nel backend `shopping/service.py`, `_today()` usa `datetime.now(ZoneInfo("Europe/Rome")).date()`.
  2. `GET /shopping/inventory-batches/paged?today_rome=true&limit=200` calcola in Python `today_rome = datetime.now(ZoneInfo("Europe/Rome")).date()` (zero `AT TIME ZONE` in SQL) e restituisce direttamente i soli lotti con `purchase_date == today_rome` ordinati per `id DESC` (`0,3–1,5 KB` invece di `238,6 KB`).
  3. Anche i preset data del Data Grid Admin (`Oggi`, `Ultimi 7 giorni`, `Questo mese`, `Quest'anno` in [`useAdminShoppingDataGridLogic.ts:132-160`](file:///c:/Users/Fabrizio/Desktop/app/smart/v14/frontend/src/components/admin/shopping/useAdminShoppingDataGridLogic.ts#L132-L160), che oggi usavano `toISOString().slice(0, 10)` in UTC!) vengono calcolati in data locale `Europe/Rome` (`formatDateString`).
  4. `POST /shopping/inventory-batches/quick-add` restituisce i soli lotti appena inseriti nello scontrino (anziché richiamare `list_all_batches` su tutto il DB a riga `1418`), già compatibile con `addSessionBatches(newBatches)`.

---

### B.3 Elimina, Sposta e Copia di Più Articoli: 1 Sola Richiesta "Tutto o Niente" + Offline & Spunte in Attesa

#### 1. Endpoint Atomici Backend (Tutto o Niente in Un'Unica Transazione)
Aggiungiamo in `backend/domains/shopping/router.py` tre endpoint batch tipizzati (tutti coperti dal prefisso `/shopping` già presente in `frontend/nginx.conf`):
- **`POST /shopping/items/bulk-delete`** — body `{ source_list_id: int, item_ids: list[int] }` (`1..500` ID)
- **`POST /shopping/items/bulk-move`** — body `{ source_list_id: int, target_list_id: int, item_ids: list[int] }`
- **`POST /shopping/items/bulk-copy`** — body `{ source_list_id: Optional[int], target_list_id: int, items: list[ShoppingListItemBulkCopyEntry] }`

**Garanzia Transazionale "Tutto o Niente"**:
1. Tutte le righe `ShoppingListItem` coinvolte vengono lette e bloccate in ordine crescente di ID (`SELECT ... WHERE id IN (...) ORDER BY id ASC FOR UPDATE`) per impedire race condition e deadlock tra richieste parallele.
2. **Validazione completa prima di qualsiasi modifica**:
   - se anche un solo `item_id` non esiste, è già cancellato o appartiene a una lista/gruppo dove l'utente non ha i permessi richiesti (`owner` per eliminare in gruppo; non-`reader` per spostare; `owner` per creare/copiare in gruppo), **nessun articolo viene toccato** (`db.rollback()` + `HTTP 403/404`);
   - per **`bulk-move`** e **`bulk-copy`**, il backend controlla in una sola query SQL se nella `target_list_id` esistono già articoli aperti (`deleted_at IS NULL AND is_purchased = false`) con lo stesso `name_normalized` di uno qualunque degli articoli selezionati (o duplicati interni alla selezione): se c'è anche un solo conflitto, **l'intera operazione viene annullata (`db.rollback()` + `HTTP 409`)** indicando nel messaggio il nome del prodotto già presente nella lista di destinazione (mai spostamenti o copie parziali a metà!).
3. **Un solo `db.commit()` finale** e **risposta canonica completa** (`deleted_ids` / `moved_items` / `created_items`), applicata direttamente nella cache di React Query (`items(sourceListId)`, `items(targetListId)`, `lists()`) con **`0 GET` successive** sia su Mobile (`useMobileShoppingLogic.ts`) sia su Desktop (`useShoppingItemsColumn.ts`).

#### 2. Comportamento Offline e Interazione con le Spunte in Attesa (`outboxStore` + `syncEngine`)

Ecco esattamente cosa accade in ciascuno dei **4 scenari offline / outbox**:

1. **Azione multipla eseguita mentre il telefono è offline (articoli già esistenti sul server, `id > 0`)**:
   - `onMutate` aggiorna **subito a `0ms`** la cache in RAM (rimuovendo gli articoli eliminati/spostati dalla lista sorgente, aggiungendoli nella lista destinazione — con `tempId` negativi univoci `-Date.now() - idx` nel caso di `bulk-copy` — e aggiornando i contatori `openItemsCount`/`totalItemsCount` delle liste).
   - L'interceptor offline di [`client.ts`](file:///c:/Users/Fabrizio/Desktop/app/smart/v14/frontend/src/api/client.ts#L233-L268) intercetta l'errore di rete e accoda in `useOutboxStore` (IndexedDB) **1 sola richiesta atomica** (`POST /shopping/items/bulk-delete`, `bulk-move` o `bulk-copy`) invece di `N` richieste separate.
   - Al ritorno della connessione, [`syncEngine.ts`](file:///c:/Users/Fabrizio/Desktop/app/smart/v14/frontend/src/offline/syncEngine.ts) invia quell'unica richiesta in FIFO e riallinea le liste.

2. **Articoli con spunte `"acquistato"` (`PATCH /shopping/items/{id}` `{ is_purchased }`) già in attesa nell'outbox offline**:
   - **Spunta in attesa → poi `bulk-delete` sullo stesso articolo**:
     Prima di accodare (o inviare) `bulk-delete`, un helper dedicato `compactOutboxForBulkDelete(itemIds)` in `outboxStore` **rimuove dalla coda tutte le `PATCH /shopping/items/{id}` ancora in stato `'pending'`** relative agli ID eliminati. In questo modo al ritorno online non partono spunte inutili su articoli che vengono subito cancellati. *(Se una spunta era già `status === 'syncing'`, cioè partita proprio in quell'istante, il server eseguirà prima la spunta e subito dopo `bulk-delete`, che fa soft-delete sia dell'articolo sia di eventuali lotti collegati, producendo comunque lo stesso stato finale eliminato).*
   - **Spunta in attesa → poi `bulk-move` sullo stesso articolo**:
     Le `PATCH /shopping/items/{id}` pendenti **restano in coda prima di `bulk-move` (ordine FIFO)**: poiché l'`id` dell'articolo non cambia quando cambia `shopping_list_id`, al ritorno online `syncEngine` applica prima la spunta sull'articolo e subito dopo sposta l'articolo (già col nuovo stato `is_purchased`) nella lista di destinazione, preservando esattamente sia la spunta sia lo spostamento fatti dall'utente!
   - **Spunta in attesa → poi `bulk-copy` sullo stesso articolo**:
     `bulk-copy` clona gli articoli nella lista di destinazione sempre come *"da acquistare"* (`is_purchased = false`), leggendo nome/brand/quantità/unità/note dalla cache ottimistica corrente; le eventuali spunte pendenti sugli articoli originali nella lista sorgente vengono eseguite regolarmente senza alcuna interferenza.

3. **Selezione multipla che include articoli creati offline non ancora inviati al server (`id < 0`, ID temporaneo negativo)**:
   - Un articolo creato offline ha `id < 0` in cache ed esiste nell'outbox come `POST /shopping/items` pendente (il server non conosce quell'ID negativo):
     - **`bulk-delete`**: per gli `id < 0` selezionati, rimuoviamo direttamente dall'outbox la corrispondente `POST /shopping/items` pendente (e relative `PATCH` su quell'`id < 0`), così non verrà mai creata sul server; se nella selezione ci sono anche `id > 0` reali, `bulk-delete` viene inviata solo con gli `id > 0`.
     - **`bulk-move`**: per gli `id < 0` selezionati, aggiorniamo direttamente `data.shopping_list_id = targetListId` dentro la `POST /shopping/items` pendente nell'outbox (così al ritorno online nasceranno direttamente nella lista di destinazione); per gli `id > 0` inviamo `bulk-move`.
     - **`bulk-copy`**: poiché il payload di `bulk-copy` porta i dati descrittivi di ciascun articolo (`product_name`, `brand_id`, `brand_name`, `unit_id`, `quantity`, `notes`) e non dipende dagli ID sorgente sul DB, clona in un'unica richiesta atomica sia articoli con `id > 0` sia articoli con `id < 0`!

4. **Conflitto al ritorno online (`HTTP 409` / `403` durante il replay dell'outbox)**:
   - Se mentre il telefono era offline un altro membro del gruppo ha inserito lo stesso prodotto nella lista di destinazione, al ritorno online `bulk-move` o `bulk-copy` riceverà `409 Conflict` (tutto o niente: zero modifiche parziali sul DB). `syncEngine` rimuove la voce `4xx` non ripetibile dalla coda, invalida le query delle liste spesa ripristinando lo stato reale del server ed emette un toast di avviso chiaro all'utente.

---

## 📅 BLOCCO C — AGENDA, VISTA ANNO & LIMITE 90 GIORNI `/tasks` (`PERF-004` — Commit 3)

### C.1 Un Solo Endpoint `GET /sync/year` + Prefetch Differito degli Anni Adiacenti

1. **Backend (`backend/domains/sync/`)**:
   - Nuovo endpoint **`GET /sync/year?year=YYYY`** (`year: int = Query(..., ge=1970, le=2100)`, **`def` sincrono**, già coperto dalla regola `/sync` in [`frontend/nginx.conf:48`](file:///c:/Users/Fabrizio/Desktop/app/smart/v14/frontend/nginx.conf#L48) e in `vite.config.ts`).
   - Costruisce `YearSyncBundle` (`SyncYearResponse`) in una singola sessione DB con **un numero costante `O(1)` di query SQL (`9` query totali per l'intero anno, inclusa autenticazione, contro le `18–19` query di 1 anno e le `48–51` query al mount attuale!)**:
     - `year`: `YYYY`;
     - `entries`: `yearly_entries` dell'utente per `year`;
     - `bingo`: `bingo` dell'utente per `year` ordinati per `(posizione, id)`;
     - `events`: eventi espansi nell'intervallo `YYYY-01-01 .. YYYY-12-31` (`get_expanded_events`);
     - `tasks`: task attivi + completati negli ultimi 90 giorni in `Europe/Rome` + eventuali task completati con `data_scadenza` nell'anno `YYYY` richiesto (così le statistiche annuali di produttività in `useYearPageLogic.ts:84-110` restano esatte anche consultando anni passati!);
     - `daily_entries` (`dailyEntries`): filtrati **direttamente in SQL** su `DailyEntry.tipo == 'PX'` (pixel dell'umore dell'anno, usando l'indice parziale già esistente `ux_daily_entries_one_px_per_day`!), evitando di scaricare e scartare in JS tutte le note/obiettivi giornalieri dell'anno;
     - `habits`: abitudini dell'utente con periodi.

2. **Frontend ([`frontend/src/hooks/useAgendaYear.ts`](file:///c:/Users/Fabrizio/Desktop/app/smart/v14/frontend/src/hooks/useAgendaYear.ts))**:
   - `fetchYearData(year, signal)` chiama **1 solo endpoint**: `api.get<SyncYearResponse>(`/sync/year?year=${year}`, { signal })` (con `AbortSignal` collegato per annullare subito la richiesta se l'utente scorre rapidamente più anni).
   - **Prefetch differito**: il `useEffect` di `prefetchQuery` per `year + 1` e `year - 1` scatta **solo quando `isSuccess && !isFetching`** sull'anno visibile (avvolto in `requestIdleCallback` con fallback `setTimeout(..., 150)` e cancellazione al cambio anno).
   - **Risultato sull'APK Android**: all'apertura della Vista Anno (Desktop `YearPage` e Mobile `MobileYearView`) parte **1 sola richiesta HTTP** sui 6 socket (invece di `18` simultanee!), seguita in sottofondo da `2` sole richieste leggere a schermo già disegnato.
   - **Pulizia codice morto**: rimozione di [`frontend/src/hooks/uiYear/useYearAgendaData.ts`](file:///c:/Users/Fabrizio/Desktop/app/smart/v14/frontend/src/hooks/uiYear/useYearAgendaData.ts) (verificato inutilizzato in tutto il codebase).
   - **IndexedDB**: in `indexedDbPersister.ts` salviamo offline solo l'anno corrente (`new Date().getFullYear()`) di `['yearSync', year]` (o limitiamo gli anni adiacenti precaricati) per non accumulare decenni in IndexedDB.

---

### C.2 Correzione del Limite dei 90 Giorni di `/tasks` da UTC a `Europe/Rome`

- **Problema attuale**:
  - [`backend/domains/tasks/repository.py:18`](file:///c:/Users/Fabrizio/Desktop/app/smart/v14/backend/domains/tasks/repository.py#L17-L29): `threshold = datetime.now(timezone.utc) - timedelta(days=lookback_days)`
  - [`backend/domains/sync/repository.py:63-64`](file:///c:/Users/Fabrizio/Desktop/app/smart/v14/backend/domains/sync/repository.py#L63-L64): `datetime.now(UTC) - timedelta(days=DEFAULT_COMPLETED_TASK_LOOKBACK_DAYS)`
  Tra le `00:00` e le `01:00`/`02:00` italiane (e sul confine del 90° giorno), il taglio cade in UTC invece che sulla mezzanotte italiana.
- **Correzione**:
  - Helper condiviso `rome_completed_tasks_cutoff_utc(lookback_days: int, now_utc: Optional[datetime] = None) -> datetime` (in `backend/core/time_utils.py` o `tasks/repository.py` riusato anche da `sync/repository.py`):
    1. converte `now_utc` in `ZoneInfo("Europe/Rome")`;
    2. prende la data italiana `today_rome = now_rome.date()` e sottrae `timedelta(days=lookback_days)`;
    3. costruisce la mezzanotte italiana `datetime(cutoff_date.year, cutoff_date.month, cutoff_date.day, 0, 0, 0, tzinfo=ROME_TZ)` e la converte in UTC (`.astimezone(timezone.utc)`).
  - **Zero `AT TIME ZONE` in SQL**: la query SQL confronta `Task.data_fatto >= threshold_utc` usando un parametro UTC puro, funzionando in modo identico su PostgreSQL 17 e SQLite.
  - **Test dedicati**: completamento alle `00:30` italiane (`23:30 UTC` d'inverno CET / `22:30 UTC` d'estate CEST) esattamente sul giorno di confine dei 90 giorni e nei giorni del cambio d'ora di marzo e ottobre.

---

## 📱 Compatibilità con i Telefoni `v15.9.15` (Zero Breaking Changes)

I dispositivi con l'APK `v15.9.15` continueranno a funzionare senza alcun disservizio contro il nuovo server `v15.9.16`:

| Vecchio Endpoint usato dall'APK `v15.9.15` | Stato nel Server `v15.9.16` | Quando verrà rimosso |
| :--- | :--- | :--- |
| `GET /shopping/inventory-batches` | ✅ **Attivo e invariato** *(marcato `[DEPRECATED v15.9.16]` in docstring)* | `v15.10.x` (insieme a `TRACKERS-065` dopo aggiornamento APK) |
| `POST /shopping/items`, `PATCH /shopping/items/{id}`, `DELETE /shopping/items/{id}` | ✅ **Attivi e invariati** *(continuano a servire le azioni sul singolo articolo e i vecchi client)* | Restano permanentemente per le azioni su singolo articolo |
| `GET /yearly-entries`, `GET /bingo`, `GET /events`, `GET /tasks`, `GET /daily-entries`, `GET /habits` | ✅ **Attivi e invariati** *(usati anche dalle viste Giorno/Settimana/Mese/Abitudini e dai telefoni `v15.9.15`)* | Restano attivi per le rispettive sezioni singole |
| Nuovi campi opzionali (`purchase_count`, `last_unit_name`, `last_purchase_date`) su `/shopping/products`, `/suppliers`, `/brands` | ✅ **Puramente additivi** *(ignorati senza errori dai client `v15.9.15`)* | — |

---

## 🗄️ Serve una Migrazione Database?

- **Per la logica applicativa (A, B, C)**: **nessuna modifica di colonne o tabelle è obbligatoria**.
- **Per le prestazioni SQL di `inventory_batch` al crescere dello storico (Blocco B)**: **SÌ, 1 migrazione Alembic puramente additiva di soli indici** (`e4f5a6b7c8d9_add_inventory_batch_perf_indexes.py`), perché su `test-smart` e `family-smart` la tabella `inventory_batch` oggi è priva di indici su `purchase_date`, `product_id` e `supplier_id`:
  1. `CREATE INDEX IF NOT EXISTS ix_inventory_batch_active_date_id ON inventory_batch (purchase_date DESC, id DESC) WHERE deleted_at IS NULL;` *(cursore keyset `/inventory-batches/paged` e `"scontrini di oggi"`)*
  2. `CREATE INDEX IF NOT EXISTS ix_inventory_batch_active_product_date ON inventory_batch (product_id, purchase_date DESC, id DESC) WHERE deleted_at IS NULL;` *(`SHOPPING-004` storico prezzi prodotto e riepilogo `price-summaries`)*
  3. `CREATE INDEX IF NOT EXISTS ix_inventory_batch_active_supplier_date ON inventory_batch (supplier_id, purchase_date DESC, id DESC) WHERE deleted_at IS NULL;` *(filtro e conteggi per negozio)*
- **Sicurezza migrazione**:
  - **100% additiva e idempotente (`IF NOT EXISTS` / `if_exists=True` in `downgrade`)**;
  - **zero privilegi superuser** (collaudata con `alembic-test.bat` come utente `vita_test` su `test-smart`);
  - **100% compatibile con `rollback_proxmox.sh` alla `v15.9.15`** (`[BOOT][COMPAT]`: il codice `v15.9.15` funziona senza alcuna differenza con i 3 indici presenti);
  - **nessuno script post-deploy sui dati necessario** (nessun backfill richiesto).

---

## 📦 Piano di Consegna in 3 Commit Separati

1. **Commit 1 — Blocco A (`perf(server): isolate sync DB/CPU work from async event loop and align DB pool [TECH-011]`)**:
   - Allineamento `threadpool_max_tokens = 24`, semaforo `to_thread` DB (`6`) e `QueuePool` (`12 + 24 = 36`) senza toccare `--workers=1`;
   - Conversione/isolamento in `def` o `asyncio.to_thread` (senza `Depends(get_db)` trattenuto durante `httpx`) delle route e dei 3 middleware/handler elencati in Tabella A.1, lasciando **intatte** le `8` route Serie TV di `SERIES_SHADOW_TRIAL_ALLOWLIST` e tutti i flussi `user_series_progress` / `shadow` / trigger;
   - Protezioni anti-doppio-tocco / concorrenza (A.2) con test di richieste parallele simultanee;
   - `backend/tests/test_async_db_guard.py` + helper `SQLQueryCounter` in `backend/tests/conftest.py`.
   - *Pausa per il tuo commit da VS Code prima di iniziare il Blocco B.*

2. **Commit 2 — Blocco B (`feat(shopping): cursor receipt history, brand price search modal and atomic bulk item actions [PERF-003, SHOPPING-004]`)**:
   - Migrazione additiva indici `inventory_batch` (testata con `alembic-test.bat` su `test-smart`);
   - `GET /shopping/inventory-batches/paged` (cursore keyset + filtri + `summary` SQL su tutto lo storico + `today_rome=true` in `Europe/Rome`), `GET /shopping/products/price-summaries`, `GET /shopping/products/{id}/inventory-batches`, arricchimento SQL `O(1)` di `/products`, `/suppliers`, `/brands` e rimozione dei 6 `lazy="selectin"`;
   - `SHOPPING-004` (barra ricerca + vista raggruppata per Brand con `ChevronDown` animato in `ShoppingCatalogProductDetailModal` Desktop e Mobile, on-demand `enabled: isOpen`, overlay spinner + `"Riprova"`, fix `<input type="number">`);
   - Endpoint atomici "tutto o niente" `POST /shopping/items/bulk-delete`, `bulk-move`, `bulk-copy` + compattazione/gestione `outboxStore` offline per spunte pendenti e `id < 0`;
   - Esclusione batch da `indexedDbPersister.ts`.
   - *Pausa per il tuo commit da VS Code prima di iniziare il Blocco C.*

3. **Commit 3 — Blocco C (`perf(year): unified /sync/year endpoint, deferred prefetch and Europe/Rome tasks cutoff [PERF-004]`)**:
   - `GET /sync/year?year=YYYY` (`def` sincrono, `daily_entries` filtrati su `tipo='PX'` in SQL);
   - `useAgendaYear.ts` aggiornato a `1` sola GET all'apertura + `prefetchQuery` di `year ± 1` differito a caricamento completato + `AbortSignal` + rimozione `useYearAgendaData.ts` inutilizzato;
   - Fix soglia 90 giorni dei task completati da UTC a `Europe/Rome` in `tasks/repository.py` e `sync/repository.py` con test invernali/estivi/cambio ora;
   - Aggiornamento versione `15.9.16` (`published: false`) in `frontend/package.json`, `frontend/src/data/changelogs/v15.ts` e verifica finale completa (`pytest`, `vitest`, `npm run build` + `checkSync.js`, `scan_secrets.py --all-tracked` = `0` segreti, rimisura tabella PRIMA/DOPO su `test-smart`).

---

## ✅ Checklist Prestazioni & Robustezza (`docs/PERFORMANCE_GUIDE.md`)

- [ ] **1. Richieste HTTP all'apertura**:
  - **Vista Anno (`YearPage` / `MobileYearView`)**: da **`18` GET simultanee** a **`1` sola GET** all'apertura (`GET /sync/year?year=YYYY`), con `2` GET di prefetch (`year ± 1`) avviate **solo dopo** `isSuccess` dell'anno visibile.
  - **Archivio Spesa (`ShoppingArchivePage`, tab iniziale *Gruppi*)**: da **`7` GET** (`509 KB` raw) a **`5` GET** (`groups`, `lists`, `products`, `suppliers`, `brands`/`config` — zero `inventory-batches` all'apertura); `price-summaries` caricato solo su `enabled: activeTab === 'prezzi'`, storico prezzi prodotto caricato solo su `enabled: isOpen` del modale (`SHOPPING-004`).
  - **Azioni multiple articoli Spesa (elimina/sposta/copia di `N` articoli)**: da **`N` richieste + `2N` GET** a **`1` sola richiesta POST atomica + `0` GET**.
  - `AbortSignal` (`signal`) collegato su `/sync/year`, `/inventory-batches/paged`, `/products/price-summaries` e `/products/{id}/inventory-batches`.
- [ ] **2. Query SQL per endpoint**:
  - **`GET /sync/year`**: **`9` query SQL costanti `O(1)`** (contro le `18–19` attuali per 1 anno e `48–51` al mount).
  - **`GET /shopping/inventory-batches/paged`**: **`4` query SQL costanti `O(1)`** (autenticazione + pagina SQL + conteggi/somme `summary` SQL su tutto lo storico filtrato; zero `OFFSET`, zero `lazy="selectin"`).
  - **`GET /shopping/products`**: da **`8` query** (con full-scan ORM di tutti gli `833` `InventoryBatch`) a **`4` query SQL costanti `O(1)`**; **`GET /shopping/lists`**: da **`20` query** a **`≤ 8` query SQL costanti `O(1)`**.
  - Tutte le date e soglie (`today_rome` scontrini di oggi, preset Data Grid, cutoff 90 giorni `/tasks` e `/sync/*`) calcolate in **`ZoneInfo("Europe/Rome")`** senza `AT TIME ZONE` in SQL.
- [ ] **3. Misure con molti dati (`test-smart`)**:
  - *PRIMA (rilevato su `test-smart`)*: `/inventory-batches` = `227,5 ms` (`238,64 KB` raw / `17,71 KB` GZip); `/products` = `275,6 ms` (`194,82 KB` raw); mount Vista Anno (18 GET) = `489–790 ms` (`51` query SQL).
  - *OBIETTIVO DOPO (`v15.9.16` su `test-smart`, verificato anche con dataset sintetico di `5.000` lotti)*: `/inventory-batches/paged` (50 righe + totali SQL) **`< 60 ms`** (`< 4 KB` GZip); `"scontrini di oggi"` **`< 35 ms`** (`< 1,5 KB` GZip); `/products` **`< 90 ms`**; `/sync/year` **`< 90 ms`** (`~2–5 KB` GZip).
- [ ] **4. Prova limite 6 connessioni (APK Android)**:
  - All'ingresso in **Vista Anno** parte `1` sola connessione (`5` socket liberi) anziché `18`; all'ingresso in **Archivio Spesa** partono `5` connessioni (`≤ 6`); le azioni multi-selezione articoli usano `1` sola connessione anziché `N`. I dati a schermo non attendono mai dietro prefetch o chiamate massive.
- [ ] **5. Prova server / API esterna lenta o assente**:
  - Mentre una chiamata `httpx` esterna lenta (TMDB / ComingSoon / Google Books) o una compressione immagine Pillow è in corso, gli altri endpoint dell'app rispondono senza blocchi sull'unico worker Uvicorn e senza esaurire il `QueuePool` (`36` connessioni > `32` sessioni max);
  - Nel modale `SHOPPING-004` e nelle viste paginazione scontrini: zero falsi `"0"`, spinner in overlay con `0px` di layout shift e pulsante `"Riprova"` in caso di errore o stato `paused` offline.
- [ ] **6. Database, Segreti & Post-Deploy**:
  - Unica migrazione `e4f5a6b7c8d9` con 3 indici parziali `CREATE INDEX IF NOT EXISTS` su `inventory_batch`, compatibile con rollback alla `v15.9.15` e testata con ruolo non-superuser `vita_test` (`alembic-test.bat`);
  - `python scripts/scan_secrets.py --all-tracked` = `0` segreti;
  - Nessuno script post-deploy sui dati necessario per la `v15.9.16`.
