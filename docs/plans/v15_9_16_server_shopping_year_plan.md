# 📋 Piano Approvato `v15.9.16` (Server `TECH-011`) & `v15.9.17` (Spesa & Vista Anno `PERF-003`, `PERF-004`, `SHOPPING-004`)

- **Suddivisione Versioni Approvata**:
  - **`v15.9.16` (QUESTA VERSIONE — SOLO BLOCCO A)**: **`TECH-011`** — build **solo server** (`deploy_build_pc.ps1`), **`apkVersion` e `apkVersionCode` invariati** (`15.9.15` / `16`), nessuna migrazione DB, `1` singolo commit.
  - **`v15.9.17` (QUESTA VERSIONE — BLOCCHI B, B2, C e `SHOPPING-004`, CON APK — 🟢 COMPLETATA)**: **`PERF-003`**, **`Blocco B2`**, **`PERF-004`**, **`SHOPPING-004`** — consegnata in **4 commit separati** (*Commit 1*: Blocco B `PERF-003`; *Commit 2*: Blocco B2 Privacy & Storico Prezzi; *Commit 3*: Blocco C `PERF-004`; *Commit 4 finale*: `SHOPPING-004`).
  - **Prima della `v15.9.18`**: lavoro sui **backup** (`INFRA-011`).
  - **`v15.9.18`**: privacy e permessi (**`PRIV-001`**, con assegnazione dei `6` giudizi esistenti: `2` ad `admin`, `4` a `marcello`).
  - **`v15.9.19`**: **`PERF-005`**, **`PERF-006`**, **`PERF-007`**, test automatici sulle regole, consolidamento guida e audit finale.
  - **`v15.10.0`**: Modulo **Libri** (`FEAT-004B / LIBRI-PERF`).
  - **`v15.10.x`**: Pulizia Serie TV (`TRACKERS-065`) dopo il passaggio da `shadow` a `table` (+ `TRACKERS-071`).

---

## 📊 0. Misure Reali "PRIMA" su `test-smart` (PG17 `192.168.11.15`)

### 0.1 Prova di Carico "PRIMA" (`v15.9.15` — `100` Richieste Contemporanee Miste + TMDB Lento `0,8 s`)
Composizione raffica simultanea (`100` richieste su `test-smart` in sola lettura):
- `35` route Serie TV in allowlist (`GET /trackers/series/{id}/providers` con `Depends(get_db)` + TMDB lento simulato `0,8 s`);
- `25` route `async def` Film/Libri con HTTP esterno lento `0,8 s` (`15` `/movies/{id}/providers` + `10` `/books/search`);
- `30` route `def` sincrone su DB (`10` `/shopping/products` + `10` `/tasks` + `10` `/trackers/series/summary`);
- `10` sonde `GET /health` scaglionate ogni `50 ms` durante il picco.

| Categoria Richieste (`v15.9.15` PRIMA) | Richieste | Esiti HTTP | `min` | `p50` | `p95` | `max` | Causa del Guasto |
| :--- | :-: | :---: | :-: | :-: | :-: | :-: | :--- |
| `serie_tv_async` *(allowlist + TMDB 0,8s)* | `35` | `27×200`, **`8×500`** | `20.064 ms` | `29.809 ms` | `37.470 ms` | `37.472 ms` | Trattiene la connessione durante `httpx` e attende `QueuePool` **sull'event loop**, congelando tutto il server |
| `movie_async` *(TMDB 0,8s)* | `15` | `12×200`, **`3×500`** | `20.092 ms` | `33.873 ms` | `37.450 ms` | `37.450 ms` | `get_current_app_user` + `get_db` tengono occupata la connessione durante `httpx` |
| `book_async` *(HTTP 0,8s)* | `10` | `7×200`, **`3×500`** | `20.056 ms` | `37.439 ms` | `37.837 ms` | `37.837 ms` | Come sopra + query DB sincrone sull'event loop |
| `sync_db` *(`/products`, `/tasks`, `/summary`)* | `30` | `12×200`, **`18×500`** | `37.068 ms` | `37.316 ms` | `37.445 ms` | `37.446 ms` | `db.close()` finisce in fondo alla coda FIFO `CapacityLimiter(40)` dietro le nuove richieste + `QueuePool` esaurito |
| **`/health`** *(sonde durante il picco)* | `10` | `2×200`, **`8×503`** | `61 ms` | **`36.133 ms`** | **`37.077 ms`** | `37.077 ms` | Event loop bloccato dalle route async su `QueuePool` + `/health` in coda dietro AnyIO e `QueuePool` (`30/30`) |
| **TOTALE RAFFICA (`100` richieste)** | **`100`** | **`40` errori `5xx`** | — | — | — | **`37,90 s`** | **Picco connessioni: `30/30` (`QueuePool` saturo al 100%)** |

### 0.1-bis Prova di Carico "DOPO" (`v15.9.16` — Stessa Raffica `100` Richieste + TMDB Lento `0,8 s` sullo Stesso Pool `10+20=30` di `test-smart`)

| Categoria Richieste (`v15.9.16` DOPO) | Richieste | Esiti HTTP | `min` | `p50` | `p95` | `max` | Miglioramento Misurato |
| :--- | :-: | :---: | :-: | :-: | :-: | :-: | :--- |
| `serie_tv_async` *(allowlist + TMDB 0,8s)* | `35` | **`35×200` (`0` errori)** | `1.681,5 ms` | `7.303,0 ms` | `9.126,8 ms` | `9.126,8 ms` | Gate asincrono `max 8` + `SSLContext` condiviso: `0` errori `500`, `4,1×` più veloce |
| `movie_async` *(TMDB 0,8s)* | `15` | **`15×200` (`0` errori)** | `1.636,5 ms` | `1.653,1 ms` | `3.592,9 ms` | `3.592,9 ms` | `0` connessioni DB durante `httpx`: `p50` **`20,5×` più veloce** |
| `book_async` *(cascata 4 hop HTTP 0,8s)* | `10` | **`10×200` (`0` errori)** | `5.394,4 ms` | `5.666,0 ms` | `5.738,8 ms` | `5.738,8 ms` | `0` connessioni DB durante `httpx`: `p50` **`6,6×` più veloce** |
| `sync_db` *(`/products`, `/tasks`, `/summary`)* | `30` | **`30×200` (`0` errori)** | `950,5 ms` | `4.942,6 ms` | `5.391,2 ms` | `5.399,8 ms` | `0` errori (contro `18×500`), `p50` **`7,5×` più veloce** |
| **`/health`** *(sonde durante il picco)* | `10` | **`10×200` (`0` errori)** | **`20,5 ms`** | **`66,5 ms`** | **`317,4 ms`** | `317,4 ms` | Da `8×503` (`p50 = 36.133 ms`) a `10×200` (`p50 = 66,5 ms`, **`543×` più veloce**) |
| **TOTALE RAFFICA (`100` richieste)** | **`100`** | **`100/100` `200 OK` (`0` `5xx`)** | — | — | — | **`9,18 s`** | **Picco connessioni: `16/30` (`53%`, `0` residue a fine raffica; in prod capienza `44`)** |

### 0.2 Misure Singole "PRIMA" per Spesa & Vista Anno (Baseline per `v15.9.17`)
- `GET /shopping/inventory-batches` (`833` righe): `10` query SQL, `164–228 ms`, `238,64 KB` raw (`17,71 KB` GZip).
- `GET /shopping/products` (`285` prodotti): `8` query SQL, `173–276 ms`, `194,82 KB` raw (`20,45 KB` GZip).
- `GET /shopping/lists` (`9` liste): `20` query SQL (`138,9 ms`) per cascata `lazy="selectin"`.
- Apertura Archivio Spesa: `7` GET simultanee (`> 6` socket APK), `51` query SQL, `509,39 KB` raw.
- Apertura Vista Anno (`useAgendaYear` con prefetch immediato `2026+2027+2025`): **`18` GET simultanee**, `48–51` query SQL, `490–790 ms`.

---

## 🛠️ `v15.9.16` — BLOCCO A: SERVER, CONCORRENZA & POOL DB (`TECH-011`)

### A.5 Zona Intoccabile: Le `9` Route Serie TV in Periodo di Prova `shadow`
> [!IMPORTANT]
> Durante il periodo di prova `shadow` di `user_series_progress`, **NON vengono toccati** `user_series_progress`, `shadow`/`table`/`legacy`, i trigger, il job notturno `04:15`, `runtime_backfill_guard` e le **`9` route Serie TV** (`#27–#34` e `#40` della Tabella A.1), elencate in `SERIES_SHADOW_TRIAL_ALLOWLIST` (`len == 9`) nel test statico `backend/tests/test_async_db_guard.py`:
> 1. `POST /trackers/series` (`#27`, `add_series`)
> 2. `POST /trackers/series/sync-providers` (`#28`, `sync_series_providers`)
> 3. `POST /trackers/series/sync-credits` (`#29`, `sync_series_credits`)
> 4. `GET /trackers/series/{tmdb_id}` (`#30`, `get_series_detail`)
> 5. `POST /trackers/series/{tmdb_id}/seasons/{season_number}/logs` (`#31`, `add_season_log`)
> 6. `POST /trackers/lists/{list_id}/items` (`#32`, `add_item_to_list`)
> 7. `GET /trackers/series/{tmdb_id}/providers` (`#33`, `get_series_providers`)
> 8. `GET /trackers/series/{tmdb_id}/preview` (`#34`, `get_series_preview`)
> 9. `POST /trackers/sync/bingers/import` (`#40`, `import_bingers_data`)

### A.1 Tabella Completa delle `45` Route `async def` + `3` Middleware/Handler

- **Route `#01–02`, `#08`, `#13`, `#20`, `#38–39`, `#42–45` (`11` route)**: puro `httpx` senza `get_db` → restano `async def` (e grazie alla nuova autenticazione effimera tengono **`0` connessioni DB** durante `httpx`).
- **Route `#18` (`1` route — `GET /trackers/movies/collections-summary`)**: già priva di `get_db` e già isolata con `asyncio.to_thread`.
- **Route `#37` (`1` route — `GET /trackers/tmdb/discover`)**: rimosso `Depends(get_db)` inutilizzato; eventuale lookup cache provider isolato in thread.
- **Route `#03–04` (`2` route — `POST /media/upload`, `POST /media/fetch-url`)**: ridimensionamento/conversione Pillow WebP e scrittura su disco spostati in `run_cpu_in_thread`.
- **Route `#05–07`, `#09–12`, `#14–17`, `#19`, `#21–26`, `#35–36`, `#41` (`21` route — Libri, Film, Cinema, Cache Generi/Provider, Letterboxd, Ricerca/Extras Serie in sola lettura)**: rimosso `Depends(get_db)` dalla firma della route; tutte le letture/scritture DB girano in `run_with_db_in_thread` con sessioni `SessionLocal()` aperte e chiuse in pochi millisecondi, tenendo **`0` connessioni DB** durante le chiamate `httpx`.
- **Route `#27–34` e `#40` (`9` route — Serie TV sync/tracking/Bingers)**: **INVARIATE** nel codice di dominio (`SERIES_SHADOW_TRIAL_ALLOWLIST`), protette a monte dal gate asincrono in `get_db`.
- **Middleware & Handler `#46–48` (`system_boot_guard`, `global_exception_handler`, `validation_exception_handler`)**: check boot protetto da `asyncio.Lock` + `run_with_db_in_thread`; scrittura `error_500.log` eseguita fuori dall'event loop; **`GET /health`** convertito in `async def` su `_health_executor` dedicato a `2` thread.

### A.2 & A.3 Architettura Anti-Saturazione Connessioni & Lock Ref-Counted Sicuri

1. **Perché `24 + 6 + 2 = 32` non bastava (4 cause risolte alla radice)**:
   - *Causa 1 — Autenticazione*: `get_current_app_user` usava `Depends(get_db)`, trattenendo una connessione dal `QueuePool` per tutta la vita della richiesta (anche mentre la richiesta aspettava un thread o attendeva `httpx`).  
     **Soluzione**: `get_current_user` / `get_current_app_user` / `get_current_password_change_user` aprono e **chiudono subito** una `SessionLocal()` effimera (`~1,5 ms`) su `_auth_executor` dedicato (`max 6` simultanei) restituendo l'istanza `User` dopo `expunge` (`users/repository.py` usa `db.merge` quando aggiorna `User`). A fine autenticazione le connessioni trattenute sono **`0`**.
   - *Causa 2 — Cleanup `db.close()` in fondo alla coda FIFO di AnyIO*: nelle route `def` sincrone, `solve_dependencies`, `endpoint` e `AsyncExitStack.__aexit__` (`db.close()`) erano 3 hop separati sulla stessa coda FIFO `CapacityLimiter`: sotto raffica da 100 richieste, i `db.close()` finivano dietro tutte le 100 esecuzioni dell'endpoint!  
     **Soluzione**: `get_db` diventa `async def get_db(request: Request)` protetto da semaforo asincrono `_request_db_semaphore` (**max `20`** sessioni totali, adattivo se il pool locale è più piccolo) ed esegue `db.close()` in `finally` su un **`_db_cleanup_executor` dedicato (`8` thread)** *prima* di rilasciare il semaforo.
   - *Causa 3 — Le `9` route `async def` Serie TV*: tengono aperta `Depends(get_db)` durante `httpx` e, se il pool si riempisse, attenderebbero `QueuePool` bloccando l'event loop.  
     **Soluzione**: in `async def get_db(request: Request)`, se `inspect.iscoroutinefunction(endpoint)`, la richiesta acquisisce prima in `await` non-bloccante un sotto-semaforo `_legacy_async_db_semaphore` (**max `10`** in produzione, `req_budget // 2` su pool ridotti), lasciando sempre metà degli slot liberi per le route `def` veloci e garantendo che, una volta entrata nella route Serie TV, il `QueuePool` abbia **sempre** connessioni immediatamente pronte (`0 ms` di attesa sull'event loop).
   - *Causa 4 — `/health`*: gira su `_health_executor` dedicato (`2` thread) senza passare né da AnyIO né da `_request_db_semaphore`.
   - *Causa 5 — Inizializzazione TLS `httpx` sincrona sull'event loop (`backend/core/http_client.py`)*: ogni `httpx.AsyncClient()` con `verify=True` rileggeva e faceva il parsing dell'intero bundle `certifi/cacert.pem` da disco sull'event loop (`35,68 s` per `60` istanze, `~595 ms` ciascuna). Pre-riscaldando e condividendo in modo thread-safe un unico `ssl.SSLContext` predefinito all'avvio (`install_shared_httpx_ssl_context`), `60` istanze scendono a `221,7 ms` (`161×` più veloce), eliminando il blocco anche sulle `9` route Serie TV in allowlist senza toccarne il codice.

2. **Bilancio Matematico Rigoroso delle Connessioni (`--workers 1` invariato, tarato sulle misure PG17)**:
   - `Depends(get_db)` (`10` sync `def` + `10` Serie TV `async def` max in prod): **max `20`**
   - `run_with_db_in_thread` (route `async def` isolate + `system_boot_guard`): **max `8`**
   - `run_auth_db_in_thread` (lookup utente effimero `~1,5 ms`): **max `6`**
   - `GET /health` (`_health_executor`): **max `2`**
   - Job `lifespan` (`reminder_scheduler_loop` + `runtime_backfill_guard`): **max `2`**
   - **Tetto massimo sessioni attive controllate**: **`20 + 8 + 6 + 2 + 2 = 38` connessioni**
   - **Capienza `QueuePool` (`settings.py`)**: `db_pool_size = 16`, `db_max_overflow = 28` → **`44` connessioni max** (`+6` di margine per eventuali `BackgroundTasks` Serie TV post-risposta, e `< 45%` di `max_connections = 100` di PostgreSQL 17; su ambienti con pool ridotto `10+20=30` i gate si ridimensionano automaticamente a `12 + 8 + 6 + 2 + 2 = 30`, con picco reale misurato `16–17/30`).
   - **AnyIO `threadpool_max_tokens`**: **`24`** (`> 20` slot `get_db`, così i thread non-DB non restano bloccati).

3. **Pulizia Sicura dei Lock per Chiave (`KeyedThreadLocks` & `KeyedAsyncLocks` in `backend/core/concurrency.py`)**:
   - Ogni chiave mantiene un contatore di riferimenti attivi `active_refs` (chi detiene il lock + chi è in coda in attesa di acquisirlo, incrementato atomicamente prima dell'`acquire` e decrementato nel `finally`, gestendo anche `asyncio.CancelledError`).
   - La voce viene rimossa dal dizionario **esclusivamente quando `active_refs == 0`**: è matematicamente impossibile eliminare un lock mentre è detenuto o mentre un altro thread/task lo sta attendendo, e a riposo la memoria occupata torna esattamente a `0`.

4. **Protezioni Doppio Tocco Testate in Parallelo Reale su PostgreSQL 17 (`test-smart`)**:
   - `POST /trackers/movies` (`status="watched"`): `KeyedAsyncLocks` su `(user_id, tmdb_id)` e `tmdb_id` + `SAVEPOINT` (`IntegrityError`) + `FOR UPDATE` sul tracking prima di inserire il log iniziale → `1` solo `TMDBMovie`, `1` solo `UserMovieTracking`, `1` solo `UserMovieLog`.
   - `POST /trackers/books` (con e senza `google_books_id`): `KeyedAsyncLocks` su chiave libro e `(user_id, book_key)` + `SAVEPOINT` → `1` solo `BookCatalog` e `1` solo `UserBookTracking`.
   - Cache statica TMDB (`config`): single-flight `KeyedAsyncLocks` per `cache_name` + `SAVEPOINT` upsert su `config`.
   - Sync Film (`/movies/sync-providers`, `/movies/sync-credits`) e Import Letterboxd (`/sync/letterboxd/import`): `InProgressSet` per `user_id`.
   - Spesa (`get_or_create_product_by_name`, `get_or_create_product_brand_link`, `_resolve_brand_id`/`create_supplier`, `create_item`): `KeyedThreadLocks` per nome normalizzato + `SAVEPOINT` / conversione `IntegrityError` in `HTTP 409`.

---

## 🛒📅 `v15.9.17` — BLOCCHI B & C + `SHOPPING-004` (Con Nuovo APK — 3 Commit Separati)

Consegna in **3 commit separati** nella `v15.9.17`, con stop dopo ciascun blocco per il commit dell'utente:

### Commit 1 (`v15.9.17`) — Blocco B: Spesa Scalabile & Azioni Multiple (`PERF-003`)
1. **Migrazione additiva indici `inventory_batch`** (`f4a5b6c7d8e9_v15_9_17_inventory_batch_indexes.py`):
   - `ix_inventory_batch_active_date_id` su `(purchase_date DESC, id DESC) WHERE deleted_at IS NULL`
   - `ix_inventory_batch_active_product_date` su `(product_id, purchase_date DESC, id DESC) WHERE deleted_at IS NULL`
   - `ix_inventory_batch_active_supplier_date` su `(supplier_id, purchase_date DESC, id DESC) WHERE deleted_at IS NULL`
   - `CREATE INDEX IF NOT EXISTS ...` / `DROP INDEX IF EXISTS ...`: zero istruzioni da superuser (`vita_test` / `vita_app`), `100%` compatibile con rollback (`upgrade` → `downgrade -1` → `upgrade` verificato su `test-smart`).
2. **Storico scontrini a cursore (`GET /shopping/inventory-batches/paged`)**:
   - Cursore keyset deterministico `(sort_val, purchase_date, id)` su tutti gli ordinamenti (`purchaseDate`, `productName`, `purchasePrice`, `unitPrice`, `quantityPurchased`, `asc`/`desc`) così **nessuno scontrino manca o si ripete**, anche a parità di data o prezzo;
   - Ricerca testuale (`search` su prodotto, marca, negozio, note) e filtri (`start_date`, `end_date`, `today_rome`, `supplier_id`, `brand_id`, `product_id`, `only_offers`, `only_anomalies`) eseguiti sul server sull'**intero** storico visibile all'utente;
   - `summary` calcolato dal server su **tutto** lo storico filtrato (`total_count`, `total_amount`, `anomalies_count`, `offers_count`);
   - `?today_rome=true` calcolato sul server con `ZoneInfo("Europe/Rome")` per *"Scontrini di oggi"* (`useAdminReceiptSessionBatches.ts`).
3. **Riepiloghi `1:1` SQL & rimozione dei `6` `lazy="selectin"`**:
   - `GET /shopping/products/price-summaries?cutoff_date=YYYY-MM-DD`: aggregazione `1:1` per la tab *Storico Prezzi* (`lowest_price`, `lowest_supplier`, `lowest_date`, `avg_price`, `latest_price`, `latest_supplier`, `latest_date`, `unit_name`, `purchase_count`, con fallback automatico allo storico completo se `0` acquisti dopo `cutoff_date`, garantendo parità `1:1` esatta con il calcolo precedente) + caricamento lotti per singolo prodotto on-demand (`GET /shopping/products/{product_id}/inventory-batches`) all'apertura dei modali;
   - Conteggi acquisti e ultima data (`purchase_count`, `last_purchase_date`, `last_unit_price`, `last_unit_name`) pre-aggregati in `O(1)` su `/shopping/products`, `/shopping/suppliers` e `/shopping/brands`, eliminando `fetchAllInventoryBatches()` da Archivio Spesa, Archivio Negozi/Brand e pannelli Admin Entità/Merge;
   - Rimozione dei `6` `lazy="selectin"` dai modelli ORM (`ShoppingProduct.product_brands`, `ShoppingGroup.members`, `ShoppingGroup.shopping_lists`, `InventoryBatch.brand`, `ShoppingList.items`, `ShoppingListItem.inventory_batches`) mantenendo `.options(selectinload(...))` espliciti dove richiesti dagli endpoint legacy per compatibilità `100%` con i client `v15.9.15`.
4. **Azioni Multiple in Una Sola Richiesta & Regola `"PER DIFFERENZA"` (`bulk-delete`, `bulk-move`, `bulk-copy` — Punti 5–9 Aggiornati)**:
   - **`POST /shopping/items/bulk-delete`**:
     - Una sola transazione atomica; un articolo già eliminato (`deleted_at IS NOT NULL` o non più presente) **conta come riuscito** (`already_deleted_ids`) e non annulla l'operazione (rollback completo solo per errori veri o permessi mancanti `403`/`404`).
     - **(Punto 6 — Preservazione Storico Prezzi)**: come `delete_item` singolo, esegue soft-delete **solo** degli `InventoryBatch` con `list_item_id IN (deleted_ids)`, lasciando intatti tutti gli altri acquisti dello stesso prodotto e gli scontrini `quick-add` (`list_item_id IS NULL`).
     - **(Punto 7 — Ripristino Spunte Offline se Rifiutato)**: eventuali `PATCH /shopping/items/{id}` pendenti nell'outbox vengono marcate `supersededByBulkId = bulkOutboxId`, scartate definitivamente solo a `2xx` di `bulk-delete`, e **ripristinate a `'pending'`** se il server rifiuta `bulk-delete` (`403`/`4xx`).
   - **`POST /shopping/items/bulk-copy` e `POST /shopping/items/bulk-move` — LAVORO PER DIFFERENZA (Zero `409`)**:
     - **Articolo già aperto nella lista di destinazione** (stesso `name_normalized` con `deleted_at IS NULL AND is_purchased = false` in `target_list_id`): **viene saltato**, senza modificarne quantità, marca, unità o note.
     - **Duplicati dentro la selezione**: si tiene il **primo** articolo selezionato; gli altri con lo stesso `name_normalized` contano come **saltati**.
     - **`bulk-copy`**: copia nella lista di destinazione (come da comprare `is_purchased = false`) **solo i mancanti**.
     - **`bulk-move`**: sposta nella lista di destinazione **solo i mancanti**; **quelli saltati restano intatti nella lista di origine**.
     - **Transazione unica**: rollback completo solo per errori veri o permessi mancanti (`403`/`404`).
     - **Risposta strutturata & Messaggio UI (Desktop e Mobile)**: la risposta restituisce `processed_items`, `processed_ids`, `skipped_items` (con `source_item_id`, `display_name`, `name_normalized`, `reason`), `processed_count` e `skipped_count`. L'app mostra un messaggio uniforme:
       - es. `"12 articoli copiati, 3 già presenti: latte, pane, uova"` (o `"spostati"`); se i saltati sono più di `3`, mostra i primi `3` e `"+ altri N"`;
       - se sono tutti già presenti (`processed_count == 0` e `skipped_count > 0`): `"Tutti gli articoli sono già nella lista"`.
     - **Offline & Retry dopo Risposta Persa**: offline la UI applica subito la differenza prevista in cache locale mostrando lo stesso messaggio e si riallinea alla risposta del server al ritorno online; `client_operation_id` (UUID nell'outbox) + la logica intrinseca per differenza garantiscono che un retry dopo risposta persa non crei mai doppioni né falsi errori.
   - **(Punto 8 — Coda Offline Intatta al Cambio `QUERY_CACHE_BUSTER`)**: `QUERY_CACHE_BUSTER` aggiornato a `'v15.9.17'`, esclusione di `['shopping', 'batches', ...]` da `shouldPersistQuery` + pulizia della vecchia chiave `SMART_AGENDA_PER_QUERY_V1-["shopping","batches","all"]`, con guardia esplicita che protegge sempre `IDB_OUTBOX_KEY = 'SMART_AGENDA_OUTBOX_QUEUE_V14'`.
   - **(Punto 9 — Retrocompatibilità `quick-add` per Client `v15.9.15`)**: `POST /shopping/inventory-batches/quick-add` continua a restituire `list_all_batches` se chiamato senza `?only_created=true` (client `v15.9.15`), e restituisce i soli lotti appena creati quando il frontend `v15.9.17` passa `?only_created=true`.

### Commit 2 (`v15.9.17`) — Blocco B2 (+ B2-fix): Pool Prezzi Comune Anonimo & Prezzo Separato dall'Articolo in Lista
- Pool prezzi comune su tutti gli endpoint Spesa e Analytics (inclusi i legacy `v15.9.15`) con anonimizzazione server-side degli acquisti altrui (`YYYY-MM`, ID negativo opaco tramite permutazione Feistel biunivoca a 6 round entro `Number.MAX_SAFE_INTEGER` con `0` collisioni e disgiunta da `-Date.now()`, cursori Fernet e ID derivati con sotto-chiavi `HKDF-SHA256` separate da `SECRET_KEY` o da `SHOPPING_ANON_ENCRYPTION_KEY`, fallback automatico alla 1ª pagina `200 OK` / `cursor_reset=true` su cursore non valido, filtro `is_accessible` su `/shopping/items/{id}/inventory-batches` + guardie client/Outbox per impedire che ID negativi altrui finiscano in mutazioni o `syncEngine` in `v15.9.15` e `v15.9.17`, `notes`/`list_name`/`shopping_list_id`/`list_item_id`/user IDs azzerati, ricerca `notes`/`list_name` solo sui propri/condivisi, filtri data a granularità mensile sugli altrui, `summary.total_amount` solo personale fuori da `admin_view=true`, `403` su `PATCH`/`DELETE` di acquisti altrui).
- Prezzo separato dall'articolo in lista: `DELETE /shopping/items/{id}`, `POST /shopping/items/bulk-delete`, `DELETE /shopping/lists/{id}` e `DELETE /shopping/groups/{id}` conservano gli `InventoryBatch` nello storico prezzi (`0` sparizioni, `0` doppi conteggi); togliere la spunta `is_purchased: false` e `DELETE /shopping/inventory-batches/{id}` continuano a rimuovere i prezzi errati.

### Commit 3 (`v15.9.17`) — Blocco C: Vista Agenda Anno & Cutoff 90gg Task (`PERF-004` — 🟢 Completato)
- `GET /sync/year?year=YYYY` (`def` sincrono, query SQL `O(1)` a numero costante `12–13` incluso auth, `daily_entries` filtrati su `tipo='PX'` in SQL), `1` sola GET all'apertura con `AbortSignal` (`signal`), prefetch di `year ± 1` solo dopo `isSuccess` (`150 ms` idle), overlay condiviso `YearSyncLoadOverlay` (`0px` shift, cerchio `LoadingIcon` + `"Riprova"` su errore/pausa/timeout, frecce anno sempre attive e nessuna contaminazione tra anni durante cambi rapidi), rimozione di `useYearAgendaData.ts` inutilizzato e soglia 90 giorni di `/tasks` e `/sync/*` portata da UTC alla mezzanotte `Europe/Rome` (`recent_completed_task_cutoff_utc`).

### Commit 4 Finale (`v15.9.17`) — `SHOPPING-004`: Ricerca & Prezzi per Brand nel Modale Prodotto (🟢 Completato)
- Endpoint unificato `GET /shopping/products/{product_id}/price-insights` (`def` sincrono `O(1)`, **`4` query SQL costanti** + `1` auth effimera = `5` totali, `44–110 ms` su `test-smart`, `1` sola GET all'apertura invece delle `2` GET legacy `inventory-batches` + `community-prices` troncate a 50/200 righe), `enabled: isOpen && productId > 0`, `AbortSignal`, escluso da IndexedDB (`['shopping', 'batches', 'product-insights', ...]`).
- Ricerca server-side su **tutto lo storico** del prodotto: marca e negozio su tutti i prezzi del pool comune; lista e note **solo** sui propri acquisti / liste condivise attive (`is_accessible == True`).
- Viste **"Per Brand"** (accordion con `ChevronDown` animato, `"Miglior prezzo"`, `"Ultimo prezzo"` e `batch_count` calcolati dal server su tutto lo storico con confronto omogeneo quantità/unità ed esclusione prezzi `<= 0 €`) e **"Cronologico"** (paginata a cursore Fernet cifrato su tutto lo storico, acquisti altrui `MM/AAAA` senza pulsanti modifica) in `ShoppingCatalogProductDetailModal`, `ShoppingProductPriceModal` e `MobileShoppingProductPriceModal` (Desktop e Mobile), con caricamento in sovraimpressione `0px` shift (`YearSyncLoadOverlay`), `"Riprova"` (`useWatchCalendarLoadGuard`), zero falsi `"0"` e lettura centralizzata del giudizio marca via `getBrandJudgmentForDisplay`.

### 🧪 Verifiche Obbligatorie per la `v15.9.17`
1. **Parità dei dati `1:1` su `test-smart`** (`fap_distro` e `dana.darc`): confronto vecchio vs nuovo sistema su totali, ultimo prezzo, prezzo minimo e medio, numero di acquisti e contenuto della vista Anno (ogni eventuale differenza voluta, es. cutoff `Europe/Rome`, documentata esplicitamente).
2. **Completezza paginazione a cursore**: scorrimento completo di tutto lo storico scontrini su tutti gli ordinamenti (anche con stessa data o stesso prezzo) verificando `0` scontrini mancanti e `0` ripetuti.
3. **Compatibilità reale client `v15.9.15` vs server `v15.9.17`**: esecuzione dei flussi legacy (`GET /shopping/inventory-batches`, `/products`, `/suppliers`, `/brands`, `/lists`, `/items`, `quick-add` senza `only_created`, `POST/PATCH/DELETE /shopping/items*` singoli).
4. **Coda offline (Outbox)**: i 4 scenari del piano (`bulk-delete` con spunte pendenti approvato e rifiutato `403`, `bulk-copy`/`bulk-move` per differenza offline con riallineamento server, creazione/modifica offline), più **azione ripetuta dopo risposta persa** (`0` doppioni, `0` falsi errori) e **aggiornamento app (`QUERY_CACHE_BUSTER`) con operazioni ancora in coda**.
5. **Migrazione Alembic**: prova reale `upgrade head` → `downgrade -1` → `upgrade head` su `test-smart` come `vita_test` (non-superuser).
6. **Zero regressioni `v15.9.16`**: rilancio della prova di carico da `100` richieste contemporanee miste e dell'intera suite `pytest` + `vitest` + `npm run build` + `scan_secrets.py --all-tracked`.

### ✅ Checklist Prestazioni & Robustezza (`docs/PERFORMANCE_GUIDE.md`) — `v15.9.17` (Tutti i 4 Commit Verificati con Misure Reali)
- [x] **1. Richieste HTTP all'apertura (Blocchi B, B2, C e `SHOPPING-004` verificati — sempre `<= 6` socket APK)**:
  - apertura `/shopping` e `/archive/shopping` ridotta da `7` GET simultanee (`> 6` socket APK) a **`3` GET primarie iniziali** (`lists`, `groups`, `config`) + `3` cataloghi secondari (`products`, `suppliers`, `brands`) differiti con `refetchOnWindowFocus: false`, eliminando ovunque `fetchAllInventoryBatches()`;
  - apertura Vista Anno (`/anno` Desktop e Mobile) ridotta da **`18` GET simultanee** a **`1` sola GET `GET /sync/year?year=YYYY`** con `AbortSignal`, e prefetch di `year ± 1` (`2` GET) eseguito solo dopo `isSuccess`;
  - apertura Modale Dettaglio Prodotto (`ShoppingCatalogProductDetailModal`, `ShoppingProductPriceModal`, `MobileShoppingProductPriceModal` — `SHOPPING-004`) ridotta da `2` GET (`inventory-batches` + `community-prices` troncate a 50/200) a **`1` sola GET `GET /shopping/products/{id}/price-insights`** (`enabled: isOpen`, `AbortSignal`, `refetchOnWindowFocus: false`).
- [x] **2. Query SQL & Assenza `N+1` (Blocchi B, B2, C e `SHOPPING-004` verificati)**: rimossi tutti i `6` `lazy="selectin"` nei modelli `shopping` (verificato staticamente in `test_pg17_shopping_parity_and_cursor_v15_9_17.py`); `GET /shopping/lists` sceso da `20` a **`10` query SQL `O(1)`** (`-50%`), `GET /shopping/groups` da `7` a **`3` query SQL**, `GET /shopping/inventory-batches/paged?limit=50` **`6` query SQL** (contro `10–19`), `GET /shopping/products/price-summaries` **`5` query SQL**, `GET /shopping/products/{id}/price-insights` **`4` query SQL `O(1)`** (+ `1` auth effimera = `5` totali, invariante anche con `> 50` rilevazioni per prodotto), e `GET /sync/year?year=2026` **`12–13` query SQL `O(1)`** (contro **`54–57` query SQL** delle `18` GET precedenti, `-77,5%`).
- [x] **3. Tempi & Peso Risposte con Molti Dati (Blocchi B, B2, C e `SHOPPING-004` misurati su `test-smart` PG17)**:
  - Storico scontrini (`fap_distro` / `dana.darc`, `787` righe): da `1.568,8 ms` / `398,0 ms` e `238,64 KB` a **`104,5 ms` / `88,6 ms` (`15,0×` / `4,5×` più veloce) e `21,37 KB` (`-91,0%`)** con paginazione keyset senza `OFFSET`;
  - `"Scontrini di oggi"` (`?today_rome=true` in `Europe/Rome`): **`5` query SQL, `61,1–69,4 ms`, `0,16 KB` (`-99,93%`)**;
  - Tab Storico Prezzi (`278` prodotti): da `433,46 KB` (`/products` + `/inventory-batches`) a **`79,43 KB` (`-81,7%`), `5` query SQL, `76,8–93,4 ms`** con parità `1:1` verificata su tutti i `278` prodotti e tutti i `787` scontrini;
  - `GET /shopping/products` (`285` prodotti): da `377,1 ms` / `336,9 ms` a **`156,2 ms` (`2,4×` / `2,2×` più veloce)**;
  - Dettaglio Prodotto `GET /shopping/products/{id}/price-insights` (`SHOPPING-004`): **`44,1–109,7 ms`** e **`8,00–29,78 KB`** (`panini integrali` `46` rilevazioni / `4` marche, `mozzarella` `27` rilevazioni / `7` marche, `pasta` `6` rilevazioni incl. `0,00 €` escluso da miglior prezzo);
  - Vista Agenda Anno (`test-smart` PG17, parità `1:1` verificata su tutti gli `8` utenti attivi × `3` anni `2025, 2026, 2027` = `24/24` combinazioni identiche): `fap_distro` da `3.337,5 ms` / `52,90 KB` (`18` GET) a **`239,7 ms` (`13,9×` più veloce) / `28,69 KB` (`-45,8%`)**; `dana.darc` da `1.795,5 ms` / `30,95 KB` (`18` GET) a **`230,1 ms` (`7,8×` più veloce) / `11,28 KB` (`-63,6%`)**.
- [x] **4. Prova con Limite `6` Connessioni & Azioni Rapide `1` Richiesta (Blocchi B, C e `SHOPPING-004` verificati)**: `bulk-delete`, `bulk-move` e `bulk-copy` **per differenza** eseguono **`1` sola `POST` atomica** anziché `N` chiamate parallele (mai `409`, articoli saltati intatti e rimasti in origine su `move`, toast uniforme Desktop e Mobile); Vista Anno e Modale Dettaglio Prodotto usano ciascuno **`1` sola GET** all'apertura (`<= 6` connessioni APK).
- [x] **5. Prova Offline, Server Lento/Assente, Zero Falsi `"0"` & Outbox (Blocchi B, C e `SHOPPING-004` verificati)**: verificati in `v15_9_17_shopping_bulk_and_outbox.test.tsx`, `v15_9_17_year_sync_and_fast_switch.test.tsx`, `v15_9_17_shopping_004_modal.test.tsx` e su PG17 tutti gli scenari Outbox, il recupero `"Riprova"` su errore/pausa/timeout con spinner in sovraimpressione (`0px` shift) e l'assenza di falsi `"0"` durante il caricamento iniziale.
- [x] **6. Migrazione Additiva, Retrocompatibilità `v15.9.15` & Segreti (Tutti i 4 Commit verificati)**: migrazione `f4a5b6c7d8e9` collaudata con `upgrade head` → `downgrade -1` → `upgrade head` su `test-smart` come `vita_test` (non-superuser); client `v15.9.15` provato contro server `v15.9.17`; `scan_secrets.py --all-tracked` = `0` segreti; nessun passo manuale sui dati richiesto dopo `deploy_proxmox.sh`.

---

## ✅ Checklist Prestazioni & Robustezza — `v15.9.16` (Blocco A — Verificata con Misure Reali)

- [x] **1. Richieste HTTP all'apertura**: invariate lato client (`0` modifiche alle API pubbliche; rilascio solo-server retrocompatibile `100%` con i telefoni `v15.9.15`).
- [x] **2. Query SQL & Sessioni**: autenticazione effimera (`1` query su `users` con rilascio immediato della sessione in `~1,5 ms`, `0` connessioni trattenute dopo l'auth); tutte le `21` route `async def` miste HTTP+DB rimosse da `Depends(get_db)` ed eseguite in `run_with_db_in_thread`; le `9` route Serie TV in allowlist verificate da `test_async_db_guard_v15_9_16.py` (`len == 9`) + `SQLQueryCounter` attivo.
- [x] **3. Prova di Carico 100 Richieste Contemporanee Miste su `test-smart` (con `35` Serie TV + TMDB lento `0,8 s`, stesso pool `10+20=30` del test PRIMA, rieseguita dopo le verifiche `deps.py`)**:
  - **`0` errori `QueuePool limit` e `0` errori `5xx`** (`100/100` `200 OK`, contro `40` errori `5xx` in `v15.9.15`);
  - **`0` blocchi dell'event loop**: tempo totale raffica **`13,72 s`** (`9,18 s` a server scarico, contro `37,90 s` prima; `SSLContext` condiviso `161×` più veloce);
  - **`/health` sempre `200 OK` e rapido** su pool dedicato pre-riscaldato (`pool_size=2, max_overflow=0`): `10/10` `200 OK`, `min = 37,6 ms`, **`p50 = 102,3 ms`**, **`p95 = 175,0 ms`**, **`max = 175,0 ms`** (contro `8/10` errori `503` e `p50 = 36.133 ms` prima);
  - **Picco reale connessioni DB**: **`18 / 30`** (`60%`, con `0` connessioni attive a fine raffica; in produzione `Settings` ha capienza `16 + 28 = 44` `< 45%` di `max_connections = 100` PG17 + `2` connessioni dedicate `/health`, e i semafori si adattano automaticamente se un `.env` locale configura un pool più piccolo).
- [x] **4. Prova Concorrenza & Doppio Tocco su PostgreSQL 17 (`test-smart`)**: eseguite richieste realmente parallele in `test_pg17_double_tap_v15_9_16.py` (con prova di carico 100 richieste separata in `test_pg17_load_100_v15_9_16.py`) su `10` `POST /trackers/movies` (`status="watched"`), `10+10` `POST /trackers/books` (con e senza `google_books_id`), `10` `GET /trackers/movies/genres` a cache fredda (`1` sola chiamata TMDB) e `8` `POST /shopping/items` simultanee su nuovo prodotto/marca/lista (`1×201` + `7×409`, `0` duplicati, `0` errori `500`, `KeyedThreadLocks` rientranti con `threading.RLock` e `0` eliminazioni di lock in uso).
- [x] **5. Prova Server / API Esterna Lenta o Assente**: verificato sotto `60` chiamate esterne lente contemporanee (`0,8 s` per hop) che le route DB sincrone (`p50 = 8,11 s` vs `37,32 s` + `18×500` prima) e `/health` (`p50 = 102,3 ms`, `max = 175,0 ms`) rispondono senza blocchi sull'unico worker Uvicorn (`--workers 1` invariato).
- [x] **6. Verifica Approfondita `deps.py` (`current_user` staccato + `async def get_db`) su `test-smart`**:
  - Confronto a tappeto `v15.9.15` vs `v15.9.16` su **`157 / 159` route `GET`** × `2` utenti (`fap_distro` + `dana.darc` = `314` confronti): **`314 / 314` risposte identiche** (escluse solo le `2` callback pubbliche OAuth Google redirect senza `current_user`);
  - Audit AST completo: `0` relazioni lazy su `current_user`, `2` soli punti di persistenza (`users/service.py:update_settings` e `soft_delete_user`, entrambi con `db.merge`), unificato `get_db` in `social/router.py` (con guardia AST statica) e corretta la deduplicazione seed categorie su registrazione (`autoflush=False`);
  - Scritture CRUD complete su PostgreSQL 17 (`test_pg17_deps_crud_v15_9_16.py`), `BackgroundTasks` su sessioni indipendenti, rollback a metà scrittura con `checkedout() == 0` e coerenza `user_series_progress` (`0` dirty, `0` mismatch di coerenza, `0` mismatch shadow dopo spunta, modifica e rimozione episodio in `test_pg17_rollback_and_progress_v15_9_16.py`).
- [x] **7. Database, Segreti & Post-Deploy**: `0` migrazioni DB in `v15.9.16`, `apkVersion` invariata (`15.9.15`, `apkVersionCode = 16`), `scan_secrets.py --all-tracked` = `0` segreti, nessuno script post-deploy sui dati necessario.
