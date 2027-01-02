# 📚 Piano `v15.10.0` (Rev. 3 — Approvato) — Modulo Libri (`Opera + Edizioni`, Prestazioni `O(1)`, Ricerca Ibrida & Parità Web/Mobile)

> [!IMPORTANT]
> **Stato del Piano, Commit di Partenza & Invarianti Intoccabili**
> - **Stato**: **Rev. 3 Approvato** — integra le precisazioni definitive su (1) Trame/Copertine/Cache Google, Apple e Open Library, (2) Abbandono e Ripartenza a cicli con `book_abandoned_attempts`, (3) Riuso deterministico di ISBN/ID fonte già esistenti (mai `500`).
> - **Commit di partenza su `main`**: **`12b0be5c`** (`12b0be5c074f042a229aa471cdcd03351b8c6dcb` — `docs(books): piano v15.10.0 rev.2 e allineamento backlog`).
> - **Dati confermati in sola lettura (`v15.9.20` chiusa)**:
>   - Nel tag pubblicato **`v15.9.20`** (commit `cbe3a291`), [`featureFlags.ts`](file:///c:/Users/Fabrizio/Desktop/app/smart/v14/frontend/src/config/featureFlags.ts) aveva **`ENABLE_BOOKS_TRACKER = false`**.
>   - **Produzione `family-smart`** (`SQL_ASCII`): `book_catalog = 0`, `user_book_tracking = 0`, `book_user_logs = 0`, `book_reading_sessions = 0`, `tracker_book_quotes = 0`, `media_list_items (book) = 0`, `tracker_review_tags (book) = 0`.
>   - **Test `test-smart`** (`vita_test`, `SHOW server_encoding = SQL_ASCII`): tutte e 7 le tabelle/query Libri = **`0`**.
> - **Flusso su `main` a blocchi piccoli** ([`AGENTS.md`](file:///c:/Users/Fabrizio/Desktop/app/smart/v14/AGENTS.md) §5.3): lavoro solo nella cartella principale su `main` (niente `git worktree`), diviso in **19 blocchi piccoli** (`1`, `2A`, `2B`, `3`, `4A`, `4B`, `4C-1`, `4C-2`, `4D`, `5`, `6`, `7A`/`7A-BIS`, `7B-1`, `7B-1-BIS`, `7B-2`, `7B-3`, `7C`, `8A`, `8B`, `9`). Dopo ogni blocco: test automatici verdi → report semplice → elenco file → messaggio commit suggerito → **STOP**.
> - **Sezione spenta fino al Blocco 9 + anteprima solo-sviluppo blindata**: `BOOKS_RELEASE_ENABLED = false` nei Blocchi `1..8B` + `import.meta.env.DEV && import.meta.env.VITE_DEV_PREVIEW_BOOKS === 'true'` eliminata staticamente a compile-time da tutte le build di pubblicazione (`vite build` / `vite build --mode mobile` / Docker) e presidiata da `checkSync.js` + test `vitest`.
> - **Invarianti intoccabili**: `user_series_progress`, `user_series_progress_dirty`, gli 8 trigger Serie TV, `series_progress_mismatch_log`, `series_progress_check_runs` e i criteri di promozione `shadow → table` non vengono mai toccati. `SECRET_KEY` resta immutabile; `GOOGLE_BOOKS_API_KEY` e `BIG_BOOK_API_KEY` vivono solo in `.env` / `/opt/vita/.env` (`chmod 600`), mai in chat, log o Git.

---

## 1. Schema Finale delle Tabelle, Migrazione Semplificata & Regole `SQL_ASCII`

### 1.1 Modello Relazionale (`Opera` Condivisa + `Edizioni` Concrete + Cicli & Tentativi Abbandonati)

```mermaid
erDiagram
    BOOK_WORKS ||--o{ BOOK_EDITIONS : "1:N edizioni"
    BOOK_WORKS ||--o{ USER_BOOK_TRACKING : "tracking per utente"
    BOOK_EDITIONS |o--o{ USER_BOOK_TRACKING : "edizione corrente"
    BOOK_WORKS ||--o{ BOOK_USER_LOGS : "letture completate e recensioni"
    BOOK_EDITIONS |o--o{ BOOK_USER_LOGS : "edizione letta"
    BOOK_WORKS ||--o{ BOOK_ABANDONED_ATTEMPTS : "tentativi abbandonati"
    BOOK_EDITIONS |o--o{ BOOK_ABANDONED_ATTEMPTS : "edizione tentativo"
    BOOK_WORKS ||--o{ BOOK_READING_SESSIONS : "sessioni giornaliere"
    BOOK_EDITIONS |o--o{ BOOK_READING_SESSIONS : "snapshot edizione"
    BOOK_USER_LOGS |o--o{ BOOK_READING_SESSIONS : "ciclo completato"
    BOOK_WORKS ||--o{ TRACKER_BOOK_QUOTES : "citazioni"
    BOOK_WORKS ||--o{ BOOK_WORK_SAGAS : "0..N saghe"
    BOOK_SAGAS ||--o{ BOOK_WORK_SAGAS : "volumi (pos. 1.5)"
    BOOK_WORKS ||--o{ USER_MEDIA_OWNERSHIPS : "Ce l'ho per formato"
```

- **Tre formati operativi ovunque in app**: **`Carta`** (`'paper'`), **`eBook`** (`'ebook'`), **`Audiolibro`** (`'audiobook'`). Il dettaglio rilegatura (*Brossura* `'paperback'` / *Copertina rigida* `'hardcover'`) vive **solo** come campo facoltativo `binding_detail` sulla scheda Edizione.
- **Nessun ciclo Foreign Key tra tabelle diverse**: `book_works` non ha alcuna FK verso `book_editions` (solo la self-FK `merged_into_work_id -> book_works.id`, già gestita in 2 passaggi da `backup_restore.py`). Tutte le FK verso `users(id)` sono `ON DELETE CASCADE` (dati utente) oppure `ON DELETE SET NULL` (riferimenti autore/audit: **zero `RESTRICT`**).

### 1.2 Schema Finale Completo delle Nuove Tabelle (`CREATE TABLE IF NOT EXISTS`)

1. **`book_works` (L'Opera astratta — 1 riga per libro)**
   - `id` (`SERIAL PRIMARY KEY`)
   - `canonical_title` (`VARCHAR(300) NOT NULL`), `subtitle` (`VARCHAR(300) NULL`), `original_title` (`VARCHAR(300) NULL`)
   - `normalized_title` (`VARCHAR(300) NOT NULL`, indicizzato — normalizzato in Python)
   - `authors` (`JSON NOT NULL DEFAULT '[]'`), `authors_text` (`VARCHAR(500) NULL`), `primary_author_norm` (`VARCHAR(200) NULL`, indicizzato — normalizzato in Python)
   - `overview` (`TEXT NULL` — **mai** salvata da Google Books; salvabile solo da Apple Books, Open Library o inserimento manuale; letta solo nel dettaglio on-demand)
   - `overview_source` (`VARCHAR(32) NULL` — `'apple_books'`, `'open_library'`, `'manual'`, `NULL`: consente all'Admin di rimuovere o aggiornare le trame di una singola fonte)
   - `genres` (`VARCHAR(255) NULL`), `first_published_year` (`INTEGER NULL`)
   - `italy_release_date` (`DATE NULL`, indicizzata — **modificabile solo da Admin**)
   - `default_cover_url` (`VARCHAR(500) NULL` — solo URL testuale, **mai** copertina Google Books e **mai** file binario)
   - `cover_source` (`VARCHAR(32) NULL` — `'open_library'`, `'apple_books'`, `'manual'`, `NULL`: consente all'Admin di rimuovere o aggiornare le copertine di una singola fonte)
   - `average_rating` (`FLOAT NULL` — **mai** popolata da Google Books)
   - `openlibrary_work_id` (`VARCHAR(64) NULL` — `UNIQUE` parziale `WHERE openlibrary_work_id IS NOT NULL`)
   - `big_book_id` (`INTEGER NULL`, indicizzato — **unico dato Big Book conservabile per i ToS**)
   - `goodreads_work_id` (`VARCHAR(64) NULL`, indicizzato — pronto per import `v15.10.1`)
   - `merged_into_work_id` (`INTEGER NULL REFERENCES book_works(id) ON DELETE SET NULL`, indicizzato; `NULL` = Opera attiva)
   - `created_by_user_id` (`INTEGER NULL REFERENCES users(id) ON DELETE SET NULL`), `created_at` (`TIMESTAMPTZ NOT NULL`), `updated_at` (`TIMESTAMPTZ NULL`)
   - Indice composito `ix_book_works_norm_title_author ON book_works (normalized_title, primary_author_norm)`

2. **`book_editions` (Le Edizioni concrete — N righe per Opera, zero `legacy_book_catalog_id`)**
   - `id` (`SERIAL PRIMARY KEY`)
   - `work_id` (`INTEGER NOT NULL REFERENCES book_works(id) ON DELETE CASCADE`, indicizzato)
   - `title` (`VARCHAR(300) NOT NULL`), `subtitle` (`VARCHAR(300) NULL`)
   - `authors` (`JSON NULL`), `publisher` (`VARCHAR(255) NULL`)
   - `published_date` (`VARCHAR(32) NULL`), `published_year` (`INTEGER NULL`), `language` (`VARCHAR(16) NULL`)
   - `format` (`VARCHAR(20) NOT NULL DEFAULT 'paper'` — `'paper'`, `'ebook'`, `'audiobook'`)
   - `binding_detail` (`VARCHAR(30) NULL` — facoltativo: `'paperback'` | `'hardcover'`)
   - `page_count` (`INTEGER NULL`), `audio_duration_minutes` (`INTEGER NULL`)
   - `isbn_10` (`VARCHAR(20) NULL`, indicizzato), `isbn_13` (`VARCHAR(20) NULL`)
   - `cover_url` (`VARCHAR(500) NULL` — solo URL testuale da Open Library Cover ID/OLID, Apple Books o manuale; **mai** URL/file Google Books salvati nel DB)
   - `cover_source` (`VARCHAR(32) NULL` — `'open_library'`, `'apple_books'`, `'manual'`, `NULL`)
   - `openlibrary_cover_id` (`INTEGER NULL` — usato per comporre `https://covers.openlibrary.org/b/id/{cover_id}-L.jpg?default=false` senza mai interrogare Open Library per ISBN)
   - `source` (`VARCHAR(32) NOT NULL` — `'apple_books'`, `'google_books'`, `'open_library'`, `'manual'`, `'goodreads_import'`, `'storygraph_import'`)
   - `source_url` (`VARCHAR(500) NULL` — link diretto alla pagina della fonte per attribuzione)
   - `apple_track_id` (`VARCHAR(64) NULL`), `google_books_id` (`VARCHAR(64) NULL`), `openlibrary_edition_key` (`VARCHAR(64) NULL`)
   - `goodreads_book_id` (`VARCHAR(64) NULL`), `storygraph_book_uid` (`VARCHAR(64) NULL`)
   - `is_default_italian` (`BOOLEAN NOT NULL DEFAULT FALSE`)
   - `created_by_user_id` (`INTEGER NULL REFERENCES users(id) ON DELETE SET NULL`), `created_at` (`TIMESTAMPTZ NOT NULL`), `updated_at` (`TIMESTAMPTZ NULL`)
   - **Indici `UNIQUE` parziali anti-doppioni concorrenti** (e riuso automatico senza `500` quando già esistenti):
     - `uq_book_editions_isbn_13 ON book_editions (isbn_13) WHERE isbn_13 IS NOT NULL`
     - `uq_book_editions_google_books_id ON book_editions (google_books_id) WHERE google_books_id IS NOT NULL`
     - `uq_book_editions_apple_track_id ON book_editions (apple_track_id) WHERE apple_track_id IS NOT NULL`
     - `uq_book_editions_openlibrary_key ON book_editions (openlibrary_edition_key) WHERE openlibrary_edition_key IS NOT NULL`
     - `uq_book_editions_goodreads_id ON book_editions (goodreads_book_id) WHERE goodreads_book_id IS NOT NULL`
     - `uq_book_editions_storygraph_uid ON book_editions (storygraph_book_uid) WHERE storygraph_book_uid IS NOT NULL`

3. **`book_abandoned_attempts` (Tentativi abbandonati storicizzati su "Ricomincia da capo" — separati da `book_user_logs`)**
   - `id` (`SERIAL PRIMARY KEY`)
   - `user_id` (`INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE`, indicizzato)
   - `work_id` (`INTEGER NOT NULL REFERENCES book_works(id) ON DELETE CASCADE`, indicizzato)
   - `edition_id` (`INTEGER NULL REFERENCES book_editions(id) ON DELETE SET NULL`)
   - `cycle_number` (`INTEGER NOT NULL` — numero del ciclo abbandonato, es. `1`, `2`)
   - `reading_format` (`VARCHAR(20) NOT NULL DEFAULT 'paper'` — `'paper'`, `'ebook'`, `'audiobook'`)
   - `started_rome_date` (`DATE NULL`)
   - `dropped_rome_date` (`DATE NULL`, indicizzato con `user_id`)
   - `stopped_page` (`INTEGER NOT NULL DEFAULT 0`), `stopped_percent` (`FLOAT NOT NULL DEFAULT 0.0`), `stopped_minutes` (`INTEGER NOT NULL DEFAULT 0`)
   - `unlogged_pages` (`INTEGER NOT NULL DEFAULT 0` — pagine senza sessioni lette prima dell'abbandono nel ciclo `cycle_number`)
   - `unlogged_audio_minutes` (`INTEGER NOT NULL DEFAULT 0`)
   - `created_at` (`TIMESTAMPTZ NOT NULL DEFAULT NOW()`)
   - `UNIQUE (user_id, work_id, cycle_number)` + indice `ix_book_abandoned_attempts_user_dropped (user_id, dropped_rome_date)`

4. **`book_sagas` & `book_work_sagas` (Saghe N:M, numeri intermedi `1.5`, più saghe per libro)**
   - `book_sagas`: `id`, `name` (`VARCHAR(255)`), `normalized_name` (`VARCHAR(255) UNIQUE`), `description`, `total_planned_volumes`, `source`, `external_saga_key`, `created_by_user_id` (`SET NULL`), `created_at`, `updated_at`.
   - `book_work_sagas`: `id`, `saga_id` (`CASCADE`), `work_id` (`CASCADE`), `position` (`NUMERIC(6,2)`), `position_label` (`VARCHAR(32)`), `created_by_user_id` (`SET NULL`), `created_at`, `UNIQUE (saga_id, work_id)` + indice `(saga_id, position, work_id)`.

5. **`user_media_ownerships` ("Ce l'ho" con formato, predisposto per Film e Prestiti `TRACKERS-051`)**
   - `id`, `user_id` (`CASCADE`), `media_type` (`'book'` / futuro `'movie'`), `book_work_id` (`CASCADE`), `book_edition_id` (`SET NULL`), `movie_tmdb_id` (`CASCADE`), `owned_format` (`'paper' | 'ebook' | 'audiobook'`), `copies_count` (`DEFAULT 1`), `location_label`, `loaned_to`, `loaned_at`, `loan_notes`, `obtained_at`, `created_at`.
   - `uq_user_book_ownership_format ON user_media_ownerships (user_id, book_work_id, owned_format) WHERE media_type = 'book' AND book_work_id IS NOT NULL`.

6. **`book_work_merge_proposals` & `book_work_merge_ledger` (Proposte e Unioni/Separazioni Reversibili solo Admin)**
   - `book_work_merge_proposals`: `id`, `left_work_id` (`CASCADE`), `right_work_id` (`CASCADE`), `match_reason`, `status` (`'pending' | 'approved' | 'dismissed'`), `resolved_by_user_id` (`SET NULL`), `resolved_at`, `created_at`, `UNIQUE (left_work_id, right_work_id)` + `CHECK (left_work_id < right_work_id)`.
   - `book_work_merge_ledger`: `id`, `operation_type` (`'merge_works' | 'split_edition'`), `target_work_id` (`CASCADE`), `source_work_id` (`SET NULL`), `affected_edition_ids` (`JSON`), `reversal_snapshot` (`JSON` — **solo ID interi e valori tecnici minimi, mai testi personali e mai esposto dalle API**), `performed_by_user_id` (`NULLABLE`, `ON DELETE SET NULL`), `performed_at`, `reverted_at`, `reverted_by_user_id` (`SET NULL`).

### 1.3 Schema Finale delle Tabelle Esistenti (Colonne Preesistenti + Nuove Colonne Additive)

- **`user_book_tracking`** *(conserva `book_id` reso `NULLABLE`, `custom_title` e `custom_authors` inutilizzati)*:
  - *Chiavi & Stato*: `id`, `user_id` (`CASCADE`), `work_id` (`FK book_works CASCADE`, `UNIQUE (user_id, work_id)`), `edition_id` (`FK book_editions SET NULL`), `book_id` (`NULLABLE`), `status` (`'to_read' | 'reading' | 'read' | 'on_hold' | 'dropped'`), `preferred_format` (`'paper' | 'ebook' | 'audiobook'`), `is_rereading`.
  - *Ciclo attivo & Valore originale del progresso*:
    - `current_cycle_number` (`INTEGER NOT NULL DEFAULT 1` — incrementa su *"Ricomincia da capo"* o su nuova rilettura, resta invariato su *"Riprendi"*)
    - `progress_unit` (`'pages' | 'percent' | 'minutes'`), `current_page`, `progress_percent`, `current_minutes`
    - `total_pages_override`, `total_minutes_override`, `personal_italy_release_date`
  - *Tratti per cambio edizione a metà lettura (modello unico a tratti)*:
    - `current_segment_number` (`DEFAULT 1`), `segment_start_page` (`DEFAULT 0`), `segment_start_minutes` (`DEFAULT 0`), `prior_segments_unlogged_pages` (`DEFAULT 0`), `prior_segments_unlogged_audio_minutes` (`DEFAULT 0`)
  - *Date ciclo & Abbandono attivo*:
    - `started_at`, `started_rome_date`, `dropped_rome_date`, `dropped_unlogged_pages` (`DEFAULT 0`), `dropped_unlogged_audio_minutes` (`DEFAULT 0`)
    - `obtained_at`, `custom_poster_path`, `custom_backdrop_path`, `added_at`, `updated_at`.
- **`book_user_logs`** *(SOLO letture completate, riletture e recensioni — MAI righe di abbandono)*:
  - `id`, `user_id`, `work_id`, `edition_id`, `book_id` (`NULLABLE`), `cycle_number` (`INTEGER NOT NULL DEFAULT 1`), `reading_format`, `rating` (`1..10`), `notes`, **`private_notes` (sempre e solo proprietario, mai amici né Admin)**, `review_visibility`, `started_at`, `started_rome_date`, `finished_at`, `finished_date_precision` (`'day' | 'year' | 'unknown'`), `finished_rome_date`, `finished_year`, `has_reading_sessions`, `residual_pages`, `residual_audio_minutes`, `raw_imported_rating`, `import_source`, `import_external_key`, `created_at`, `updated_at`.
- **`book_reading_sessions`**:
  - `id`, `user_id`, `work_id`, `edition_id`, `reading_log_id`, `book_id` (`NULLABLE`), **`cycle_number` (`INTEGER NOT NULL DEFAULT 1`)**, `segment_number` (`DEFAULT 1`), `reading_format`, `input_unit`, `from_page`, `to_page`, `pages_read`, `from_percent`, `to_percent`, `percent_delta`, `from_minutes`, `to_minutes`, `audio_minutes_delta`, `duration_minutes`, `session_date`, `session_rome_date`, `session_rome_hour`, `note`, `created_at`.
- **`tracker_book_quotes`** (`work_id`, `book_id` `NULLABLE`) & **`media_list_items`** (`book_work_id`, indice univoco parziale `uq_media_list_items_list_book_work`).

### 1.4 Migrazione Additiva Senza Backfill, Convivenza `book_id IS NULL`, Rollback `v15.9.20` & `SQL_ASCII`

1. **Guardia pre-migrazione (`upgrade`)**: primissima istruzione in `k9f0a1b2c3d4_v15_10_0_books_works_editions.py` (head unico sopra `j8e9f0a1b2c3`, nessuna istruzione superuser) conta le 7 query Libri (`book_catalog`, `user_book_tracking`, `book_user_logs`, `book_reading_sessions`, `tracker_book_quotes`, `media_list_items` book, `tracker_review_tags` book). Se trova anche 1 sola riga (`COUNT > 0`), interrompe immediatamente con `RuntimeError` **prima di eseguire qualsiasi DDL**.
2. **Guardia `downgrade()`**: conta tutte le righe nelle nuove tabelle Libri e le righe con `book_id IS NULL` / `work_id IS NOT NULL` / `book_work_id IS NOT NULL` nelle tabelle esistenti. Se `COUNT > 0`, rifiuta il downgrade distruttivo con messaggio chiaro (usare `rollback_proxmox.sh` in `[BOOT][COMPAT]`); se `COUNT == 0`, ripristina `SET NOT NULL` su `book_id` e rimuove in ordine sicuro gli oggetti creati.
3. **Vincoli esistenti con `book_id IS NULL` & Rollback `v15.9.20`**: `ux_user_book_tracking (user_id, book_id)` consente multipli `(user_id, NULL)` (`NULLS DISTINCT`); `tracker_review_tags` punta a `book_log_id` (`NOT NULL`); `media_list_items` ha già `book_id` nullable. Test automatico sul codice reale del tag `v15.9.20` con righe nuove (`book_id IS NULL`) garantisce `0` errori `500` su liste, citazioni, tag, recensioni, export e Admin.
4. **`SQL_ASCII` (`family-smart` e `test-smart`)**: tutta la normalizzazione (`normalized_title`, `primary_author_norm`, `normalized_name`) avviene in Python (`book_text_utils.py`, **mai** `LOWER`/`UPPER`/`ILIKE` in SQL) e ogni `VARCHAR(N)` usa `utf8_safe_truncate(value, max_bytes=N)` che conta i **byte UTF-8** senza mai spezzare a metà lettere accentate.
5. **Backup & `purge-user`**: `pg_dump`, `.json.gz` (`backup_manager.py`/`backup_restore.py` con reflection + self-FK 2-pass per `merged_into_work_id`), `verify_backup_restore.sh` e `verify_restore_parity.py` includono automaticamente le nuove tabelle; `import_all_models()` registra tutti i modelli; `purge_deleted_user` rimuove l'account via `CASCADE`/`SET NULL` e ripulisce l'ID utente da eventuali `reversal_snapshot` non revertiti.

---

## 2. Fonti Esterne, Trame & Copertine (Termini Ufficiali), Anti-Doppioni & Big Book On-Demand

### 2.1 Regole Rigide su Trame, Copertine, Cache & Attribuzione per Singola Fonte

| Fonte & Link Ufficiali | Cosa Salviamo nel DB Permanente | Cache Ricerca / Dettaglio | Copertine & Attribuzione |
| :--- | :--- | :--- | :--- |
| **Google Books API**<br>• https://developers.google.com/books/terms<br>• https://developers.google.com/terms (§5e)<br>• https://developers.google.com/books/branding | **SOLO** dati bibliografici essenziali (`title`, `authors`, `publisher`, `published_date`/`year`, `page_count`, `language`), ISBN e `google_books_id`. **VIETATO salvare** trama (`overview`), copertina (`cover_url`), voto medio (`average_rating`) o altri testi Google nel DB. | **Solo se e quanto permesso dagli header `Cache-Control` / `Expires`** della risposta HTTP: **niente durata fissa 6h** e **nessuna copia scaduta 24h**. Senza direttiva cache valida, **zero cache persistente**. Se Google non risponde, si usano le altre fonti. Funziona anche **senza chiave**. | • **Trama Google**: caricata on-demand all'apertura della scheda tramite endpoint separato **`GET /trackers/books/{work_id}/google-overview`**, **escluso** da IndexedDB e dalla cache offline 7gg (offline mostra *"Trama non disponibile senza connessione"*, senza errori).<br>• **Copertina Google**: URL derivata a runtime da `google_books_id` (`https://books.google.com/books/content?id={gb_id}&printsec=frontcover&img=1&zoom=1`) e caricata direttamente dal dispositivo.<br>• Attribuzione `"Powered by Google"` + link diretto `infoLink`; mai affiancare il logo Google a loghi concorrenti. |
| **Apple Books / iTunes Search API**<br>• https://performance-partners.apple.com/search-api *(Legal)* | Fatti bibliografici, `apple_track_id`, `source_url` (`trackViewUrl`), **trama (`overview`, `overview_source='apple_books'`)** e **URL copertina (`cover_url`, `cover_source='apple_books'`)** — **mai** scaricare o salvare il file immagine. | Cache ricerca in `external_service_cache` (`TTL 12h`, `max_stale 48h`, cooldown `60s` su `403/429`). | Nella scheda mostrare **sempre il link diretto `"Vedi su Apple Books ↗"`** (`trackViewUrl`); Admin può rimuovere/aggiornare i contenuti con `source='apple_books'`. |
| **Open Library API**<br>• https://openlibrary.org/developers/api<br>• https://openlibrary.org/dev/docs/api/covers | Fatti bibliografici, `openlibrary_work_id`, `openlibrary_edition_key`, `openlibrary_cover_id`, trama (`overview_source='open_library'`) e **solo URL copertina** (`cover_source='open_library'`, **nessuna assunzione che le copertine siano CC0**). | Cache in `external_service_cache` (`TTL 7gg`, `max_stale 30gg`), `User-Agent` dedicato (`≤ 3 req/s`). | • **Solo Cover ID o OLID** (`.../b/id/{cover_id}-L.jpg?default=false` o `.../b/olid/{olid}-L.jpg?default=false`), **MAI ISBN** (l'endpoint `/b/isbn/` ha il limite 100 req/5min per IP → `403`).<br>• `?default=false` per riconoscere le copertine mancanti.<br>• Mostrare sempre il link alla fonte (`openlibrary.org/...`). |
| **Big Book API**<br>• https://bigbookapi.com/terms<br>• https://bigbookapi.com/pricing | **SOLO `book_works.big_book_id`** (esente per i ToS). **Zero salvataggio** di elenchi simili o dati derivati in DB, `external_service_cache`, RAM condivisa o IndexedDB. | **Nessuna cache** (`Cache-Control: no-store`). | Parte **SOLO** al click esplicito su **`"Altri libri simili"`** (`POST /{work_id}/similar-live`), tenuto nello stato locale della schermata aperta e scartato alla chiusura; contatore `45/50` UTC + `1 req/s` + link visibile `bigbookapi.com` + fallback motore Vita. |

### 2.2 Ordine Prioritario di Risoluzione della Copertina
1. **Scelta personale dell'utente** (`user_book_tracking.custom_poster_path`);
2. **Open Library** (`openlibrary_cover_id` / `openlibrary_edition_key` con `?default=false`) **solo se riferita alla stessa edizione**;
3. **Apple Books** (`cover_url` con `cover_source = 'apple_books'`);
4. **Google Books** (URL derivata a runtime da `edition.google_books_id`, caricata direttamente dal dispositivo senza salvarla nel DB);
5. **Segnaposto** nativo di Vita.

### 2.3 Anti-Doppioni, Riuso ISBN/ID Fonte (Mai `500`), Flusso Ricerca in 3 Punti & Contratto di Completamento (`/search/complete`)
- **Riuso deterministico su ISBN o ID fonte già esistente**: se `isbn_13` (o `isbn_10` convertito in `isbn_13`), `google_books_id`, `apple_track_id`, `openlibrary_edition_key`, `goodreads_book_id` o `storygraph_book_uid` esiste già in `book_editions`, `POST /trackers/books` **riusa sempre quell'edizione e la sua Opera** (anche sotto race condition concorrente tramite `KeyedAsyncLocks` + `pg_advisory_xact_lock` + `SAVEPOINT` + recupero da `IntegrityError`), **senza mai restituire HTTP `500`** per violazione del vincolo `UNIQUE`.
- **Stesso `Titolo + Autore` senza ISBN/ID in comune**: (1) raggruppamento solo visivo dei risultati esterni; (2) Opera già in catalogo mostrata per prima con badge **"Già presente in Vita"**; (3) all'aggiunta, dialogo centrato **"Aggiungi all'Opera esistente in Vita"** vs **"È un libro diverso"** (solo nel secondo caso crea una nuova Opera + proposta `pending` visibile solo in Admin).
- **Contratto di completamento ricerca progressiva (per Blocchi 6 e 7A — max 2 richieste contemporanee)**:
  1. **Fase 1 (max 2 richieste in parallelo)**: all'avvio di una ricerca il client invia `GET /trackers/books/search/local?query=...` (`< 300ms`, solo catalogo Vita) + `GET /trackers/books/search?query=...&page=1&lang=it` (budget morbido `2,5s` sulle 3 fonti esterne).
  2. **Fase 2 (al massimo 1 richiesta successiva)**: SOLO se `/search` risponde con `pending_sources` non vuoto (es. `["open_library"]`), **dopo** che `/search` ha risposto il client invia UNA sola richiesta `GET /trackers/books/search/complete?query=...&sources=open_library&page=1&lang=it`, che attende fino al timeout normale (`7,5s`) esclusivamente le fonti elencate.
  3. **Zero ripetizioni**: il server non richiama mai fonti già arrivate; per Apple/Open Library sfrutta la cache scaldata in sottofondo o il coalescing single-flight; per Google Books (se gli header vietano la cache) richiama **solo** Google.
  4. **Stabilità visiva (append-only)**: i risultati e i gruppi già mostrati a schermo **non spariscono e non cambiano posizione**; i nuovi elementi di `/search/complete` vengono fusi dentro i gruppi già esistenti (per `group_key` o `isbn_13`, deduplicando su `(source, external_id)`) oppure accodati in fondo come nuovi gruppi.
  5. **Annullamento immediato**: ogni cambio testo o chiusura della modale ricerca annulla tutte le richieste precedenti tramite `AbortController`/`AbortSignal` (lato backend `CancelledError` annulla pulitamente le chiamate pendenti senza lasciare sessioni DB aperte).

### 2.4 Regole Consigliati (Blocco 3 — Motore di Vita & Big Book On-Demand)
- **Quali libri possono comparire (sostituisce la vecchia esclusione generica dei libri in libreria, valida sia per Motore di Vita sia per Big Book)**:
  - **Ammessi**: libri non presenti nella libreria dell'utente collegato **e** libri già in libreria con stato **`to_read` ("Da leggere")** che **non sono mai stati letti** (`0` righe in `book_user_logs`). I libri `"Da leggere"` espongono `in_user_library = true`, `user_status = "to_read"`, etichetta **`"Nella tua libreria"`**, `show_add_button = false` e `open_work_id` per aprire subito la scheda.
  - **Esclusi**: il libro aperto; libri in stato `reading`, `on_hold`, `read` o `dropped`; libri già letti almeno una volta (`≥ 1` log) anche se riportati in `to_read`. La regola vale sull'**intera Opera** (tutte le edizioni) e segue eventuali **Opere unite** (`merged_into_work_id`). Ogni Opera compare **al massimo una volta**.
  - **Privacy**: la risposta dipende esclusivamente dall'utente collegato e non rivela mai librerie, stati o recensioni di altri utenti.
- **Motore di Vita (predefinito, `GET /trackers/books/works/{work_id}/recommendations`)**:
  - Ordine: (1) volumi non letti della/e stessa/e saga/e a partire dal prossimo volume (supporto `1.5`, più saghe per libro; dentro la saga vince sempre l'ordine dei volumi); (2) stesso autore; (3) generi simili. A parità di motivo (autore/genere), precedono i libri `"Da leggere"` già in libreria.
  - Motivi in italiano: `"Prossimo della saga"`, `"Stesso autore"`, `"Genere simile"`. Edizione mostrata: per libri in libreria quella scelta dall'utente; altrimenti preferenza italiana. Zero scritture DB e zero chiamate Big Book; fallback al solo catalogo locale se fonti esterne assenti (mai `500`).
- **Big Book on-demand (`POST /trackers/books/works/{work_id}/similar-live`, SOLO al click su `"Altri libri simili"`)**:
  - Risposta con header **`Cache-Control: no-store`**, zero salvataggi in DB/`external_service_cache`/RAM condivisa/log (conservabile solo `big_book_id`), contatore atomico persistente **`45/giorno UTC`** valido per tutti gli utenti + rate-limit `1 req/s`, chiave solo in header `x-api-key`, match stretto titolo+autore (prova `original_title` solo se noto), fallback automatico al motore di Vita se mancano chiave/quota/match, link attribuzione `https://bigbookapi.com`, pulsante `"Aggiungi"` che apre la normale ricerca di Vita con titolo+autore (mai copia dei dati Big Book).
  - Interfaccia interna sostituibile (`BookRecommendationProvider`) pronta per un futuro provider AI senza toccare le schermate.

---

## 3. Abbandono, Ripartenza a Cicli, Cambio Edizione a Tratti & Statistiche (`Europe/Rome`)

### 3.1 Distinzione Netta: `"Riprendi"` vs `"Ricomincia da capo"`
1. **Quando un libro viene messo in `dropped` (Abbandonato)**:
   - Su `user_book_tracking` si registrano `status = 'dropped'`, `dropped_rome_date = today_rome`, `dropped_unlogged_pages` (pagine lette nel ciclo corrente non coperte da sessioni, inclusi eventuali tratti precedenti del ciclo) e `dropped_unlogged_audio_minutes`.
   - **Nessuna riga viene scritta in `book_user_logs`** → un abbandono **non conta mai** come libro letto né come rilettura e **non compare mai** come recensione.
2. **Azione `"Riprendi"`** (continua dalla stessa pagina/minuti):
   - Mantiene **`current_cycle_number` invariato**, riparte dalla stessa `current_page` / `progress_percent` / `current_minutes` e dallo stesso `current_segment_number`, impostando `status = 'reading'`, `dropped_rome_date = NULL`, `dropped_unlogged_pages = 0`, `dropped_unlogged_audio_minutes = 0`.
3. **Azione `"Ricomincia da capo"`** (nuovo ciclo da pagina `0`):
   - **Cristallizza** il tentativo abbandonato creando 1 riga in **`book_abandoned_attempts`** per `(user_id, work_id, cycle_number = current_cycle_number)` con `started_rome_date`, `dropped_rome_date`, `stopped_page`, `stopped_percent`, `stopped_minutes`, `unlogged_pages = dropped_unlogged_pages`, `unlogged_audio_minutes = dropped_unlogged_audio_minutes`.
   - Le sessioni passate in `book_reading_sessions` conservano il vecchio `cycle_number` (contano nelle statistiche generali e nella media del loro periodo, **ma sono completamente isolate** dal residuo, dal periodo e dalla media del nuovo ciclo!).
   - Su `user_book_tracking`: incrementa `current_cycle_number += 1`, azzera `current_page = 0`, `progress_percent = 0.0`, `current_minutes = 0`, `current_segment_number = 1`, `segment_start_page = 0`, `segment_start_minutes = 0`, `prior_segments_unlogged_pages = 0`, `prior_segments_unlogged_audio_minutes = 0`, `dropped_rome_date = NULL`, `dropped_unlogged_pages = 0`, `dropped_unlogged_audio_minutes = 0`, `started_at = now_utc`, `started_rome_date = today_rome`, `status = 'reading'`.
   - *Esempio verificato*: `100` pag lette (ciclo 1) → abbandono → *"Ricomincia da capo"* (ciclo 2 da pag. `0`, tentativo ciclo 1 salvato in `book_abandoned_attempts`) → `300` pag finite → `1` riga in `book_user_logs` (`cycle_number = 2`, totale ciclo 2 = `300` pag) + ciclo 1 (`100` pag) = **`400` pagine totali e `1` libro letto**. Funziona identicamente anche con pagine senza sessioni e con due o più abbandoni consecutivi (`cycle_number = 1, 2, 3...`).

### 3.2 Cambio Edizione a Tratti (`segment_number`) & Media Giornaliera Pagine
- **Cambio edizione**: a tratti dentro `current_cycle_number` (`prior_segments_unlogged_pages` + `max(0, T_cur - segment_start_page - sessioni_del_ciclo_e_tratto)`). Esempio obbligatorio: `150/300 → 210/420 → fine = 360` pag (non `420`), più doppio cambio, sessioni parziali e `Carta → Audiolibro → Carta` (le pagine lette su carta restano).
- **eBook in `%` senza totale pagine**: conserva `%` originale (`input_unit = 'percent'`, `from/to_percent`), `pages_read = 0` (pagine mai inventate), conta per lo streak.
- **Media giornaliera pagine (`avg_pages_per_day`)**:
  - Sessioni nel loro giorno reale; residui (da `book_user_logs`, `book_abandoned_attempts` o abbandono aperto su `user_book_tracking`) solo se esistono **sia `started_rome_date` esplicita sia data di fine/abbandono precisa**, distribuiti uniformemente su `[inizio, fine]` estremi inclusi (senza inizio il residuo non entra nella media; le sessioni sì).
  - Ogni ciclo (`log`, tentativo abbandonato o lettura aperta) ha il proprio periodo indipendente; unione intervalli su giorni **DISTINTI** (sovrapposizioni contate una sola volta, taglio esatto di giorni e quote sul filtro date, `inizio == fine` = 1 giorno, `inizio > fine` = errore `422`).
  - Totali, obiettivi, grafico mensile e calendario: il residuo resta alla data di fine; streak = solo sessioni reali; audiolibri = sempre esclusi dalla media pagine.

### 3.3 Endpoint Definitivi Unici, Rimozione Vecchie Rotte & Censimento Usi Residui (`BookCatalog` / `book_id`)

#### A. Elenco Definitivo e Unico delle Rotte `/trackers/books` (Statiche PRIMA di `/{work_id}`)
- **Catalogo, Ricerca & Anteprima**:
  - `GET /trackers/books/summary` (`def`, Blocco **4A**) — riepilogo leggero `1:1` libreria utente (`≤ 4` query `O(1)`, zero `OFFSET`, zero testi lunghi/array 1:N)
  - `POST /trackers/books` (`async def`, definitivo dal Blocco **4A**, unifica il temporaneo `/works`) — aggiunta/collegamento Opera + Edizioni (sostituisce il vecchio `POST /trackers/books` su `book_catalog`)
  - `POST /trackers/books/manual` (`async def`, definitivo dal Blocco **4A**, unifica il temporaneo `/works/manual`) — inserimento manuale su Opera + Edizioni
  - `GET /trackers/books/search/local` (`def`, `< 300ms`) — catalogo locale Vita
  - `GET /trackers/books/search` (`async def`, soft budget `2,5s`) — 3 fonti + locale
  - `GET /trackers/books/search/complete` (`async def`, timeout normale) — completamento fonti `pending`
  - `GET /trackers/books/preview` (`async def`, sola lettura) — anteprima senza scritture DB
- **Dettaglio, Trama Google, Sessioni & Consigliati**:
  - `GET /trackers/books/{work_id}` (`def`, Blocco **4A**) — scheda completa Opera + Edizioni + dati personali utente + 1ª pagina sessioni (`10` query fisse `O(1)` verificate costanti con 1 e 50 letture/sessioni/citazioni/edizioni/saghe; `merge` redirect automatico)
  - `GET /trackers/books/{work_id}/google-overview` (`async def`, Blocco **4A**) — trama Google on-demand (rispetta `Cache-Control`/`Expires` o `no-store`, MAI salvata in DB)
  - `GET /trackers/books/{work_id}/sessions` (`def`, Blocco **4A**) — sessioni a cursore (`30/pagina`, `cursor_reset: true` su cursore invalido/scaduto)
  - `GET /trackers/books/{work_id}/recommendations` (`async def`, Blocco **3/4A**, unifica `/works/{work_id}/recommendations`) — Motore di Vita con varietà (`max 2` saga, `max 3` autore, resto generi in comune)
  - `POST /trackers/books/{work_id}/similar-live` (`async def`, Blocco **3/4A**, unifica `/works/{work_id}/similar-live`) — Big Book on-demand (`Cache-Control: no-store`)
- **Progressi, Cambio Edizione, "L'ho letto", Stati, Correzioni ed Eliminazioni (Blocco 4B)**:
  - `POST /trackers/books/{work_id}/progress`, `GET /trackers/books/{work_id}/switch-edition/preview`, `POST /trackers/books/{work_id}/switch-edition`, `POST /trackers/books/{work_id}/read-complete`, `POST /trackers/books/{work_id}/resume`, `POST /trackers/books/{work_id}/restart`, `POST /trackers/books/{work_id}/reread`, `GET /trackers/books/{work_id}/remove-preview`, `PATCH /trackers/books/{work_id}`, `DELETE /trackers/books/{work_id}`
  - Rotte statiche (montate PRIMA di `/{work_id}`): `GET /trackers/books/logs/{log_id}/delete-preview`, `POST /trackers/books/logs/{log_id}/recalculate-residual`, `PATCH /trackers/books/logs/{log_id}`, `DELETE /trackers/books/logs/{log_id}`, `PATCH /trackers/books/sessions/{session_id}`, `DELETE /trackers/books/sessions/{session_id}`
- **Possesso, Saghe e Citazioni (Blocco 4C-1)**:
  - `PUT /trackers/books/{work_id}/ownership`, `DELETE /trackers/books/{work_id}/ownership/{owned_format}`
  - `GET /trackers/books/sagas-summary`, `GET /trackers/books/sagas/{saga_id}`, `POST /trackers/books/sagas`, `POST /trackers/books/sagas/{saga_id}/works`, `PATCH /trackers/books/sagas/{saga_id}` (Admin), `DELETE /trackers/books/sagas/{saga_id}/works/{work_id}` (Admin), `GET /trackers/books/sagas/{saga_id}/delete-preview` (Admin), `DELETE /trackers/books/sagas/{saga_id}` (Admin)
  - `GET /trackers/books/quotes` (paginato a cursore `0 OFFSET`, sostituisce la vecchia rotta provvisoria), `GET /trackers/books/quotes/daily` (risposta leggera `O(1)` Citazione del giorno), `POST /trackers/books/{work_id}/quotes`, `PATCH /trackers/books/quotes/{quote_id}`, `DELETE /trackers/books/quotes/{quote_id}`
- **Rotte sostituite / pianificate**:
  - **Blocco 4C-2**: commenti e notifiche recensioni libri su `BookWork`, liste personali (`book_work_id`), estensione `tag_reviews_service.py` e pulizia vecchi file legacy. *(La rotta provvisoria `GET /trackers/books/{work_id}/friends-reviews` — mai pubblicata — viene rimossa e sostituita nel **Blocco 4D** dalle rotte unificate sotto `/trackers/friends/...`.)*
  - **Blocco 4D (Sezione Amici Unificata — Film, Serie TV, Puntate e Libri)**:
    - `GET /trackers/friends/{media_type}/{target_id}` (`def`, `media_type ∈ {movie, series, episode, book}`, `limit: 1..200`) — **Livello 1**: elenco riassuntivo 1 riga/amico + media riquadro `"AMICI"` calcolata come **media delle medie dei singoli amici** (ogni amico pesa 1 volta). Aggregazioni interamente in SQL, numero di query costante `O(1)`.
    - `GET /trackers/friends/{media_type}/{target_id}/{friend_id}` (`def`, `cursor`, `limit: 1..50`, `focus_log_id` opzionale) — **Livello 2**: dettaglio on-demand di tutte le visioni/letture di quell'amico dal più recente, paginato a cursore keyset opaco cifrato (`0 OFFSET`, `cursor_reset: true` su cursore alterato/scaduto).
    - **Rotte legacy Film, Serie TV e Puntate (`GET /trackers/movies/{tmdb_id}/friends-reviews`, `GET /trackers/series/{tmdb_id}/friends-reviews`, `GET /trackers/episodes/{episode_id}/friends-reviews`)**: lasciate **100% identiche** nel formato finché restano attivi APK `< v15.10.0`; deprecazione pianificata dopo la migrazione completa degli utenti a `v15.10.0+` (insieme alla pulizia `TRACKERS-065`).
  - **Blocco 5 (Statistiche SQL `O(1)`, Calendario Mensile e Obiettivi Annuali — completato)**:
    - `GET /trackers/books/stats` (`def`, `5` query SQL Core `O(1)`, `Europe/Rome`) — contatori annuali/all-time, streak e obiettivo annuale (anche restituito automaticamente come `stats_delta` ricalcolato dal server in tutte le mutazioni 4B/4C).
    - `GET /trackers/books/full-stats` (`def`, `6` query SQL Core `O(1)`, `Europe/Rome`) — statistiche complete con filtro periodo, media giornaliera su giorni distinti (`None` se dati insufficienti), trend mensile + contatore libri senza mese, abitudini (ora solo quando nota), formati, lingue, generi unificati, autori (con nota multi-conteggio), voti, riletture, libro più lungo/votato e obiettivo.
    - `GET /trackers/books/reading-calendar` (`def`, **esattamente `2` query SQL Core**) — calendario mensile con sessioni, minuti audio e libri completati giorno per giorno in `Europe/Rome`.
    - `GET /trackers/books/goal` & `PUT /trackers/books/goal` (`def`) — obiettivi annuali su `user_yearly_goals` (`books`, `books_pages`, `books_goal_mode`: `books`/`pages`/`both`, un obiettivo per anno, nessun `0 su 0`, cambio modalità non cancella l'altra).
    - Pulizia legacy completata: eliminato `book_repository.py`, riscritto `book_stats_service.py` su SQL Core e rimossi tutti gli schemi legacy `BookCatalog` da `book_schemas.py`.
- **Admin**: `GET /admin/books/purge-source-content/preview` + `POST /admin/books/purge-source-content` (`require_superuser`, `confirm=true`, mai `manual`/copertine utente), `merge`/`split`/`revert`, `italy-release-date`.
- `private_notes` **mai** inviata ad amici (nemmeno con recensione `public`) né agli Admin (test canarino su tutti gli endpoint); `reversal_snapshot` solo ID/valori minimi, mai testi personali e mai esposto dalle API; `performed_by_user_id` nullable con `ON DELETE SET NULL`.

#### B. Censimento Completo Usi Residui di `BookCatalog` / `book_id` / Vecchie Rotte (Piano di Migrazione per Blocco)
| Area / File | Uso attuale | Blocco di sistemazione |
| :--- | :--- | :---: |
| `book_router.py` (lettura/scrittura catalogo, dettaglio, consigliati) | Vecchie rotte su `book_catalog` / `book_id` | **Blocco 4A** (rimosse/sostituite; 0 scritture su `book_catalog`) |
| `test_pg17_double_tap_v15_9_16.py` | Test doppio tocco su `POST /trackers/books` (`BookCatalog`) | **Blocco 4A** (adattato a `book_works`/`book_editions`) |
| `book_service.py`, `book_log_service.py`, `book_repository.py`, `book_response_builder.py` | Servizi legacy progressi, log, sessioni, citazioni | **Blocchi 4B e 4C** (sostituiti da servizi su `work_id`, rimossi al termine del 4C) |
| `book_recommendations_client.py`, `book_recommendations_service.py` | Vecchio motore consigliati su `BookCatalog` | **Blocco 4A/4C** (non più montato sul router dal 4A; file legacy ripulibili a chiusura backend) |
| `book_stats_service.py`, `book_repository.py`, `book_schemas.py` | Statistiche legacy su `BookCatalog` / UTC e vecchi schemi | **Completato (Blocco 5)**: `book_repository.py` eliminato, `book_stats_service.py` riscritto SQL Core `O(1)` in `Europe/Rome` (`5`/`6`/`2` query), vecchi schemi `BookCatalog` rimossi da `book_schemas.py`. |
| `backend/domains/trackers/service.py` (`MediaListItem`) + `schemas.py` | Aggiunta libri in liste tramite `book_id` → `BookCatalog` | **Blocco 4C** (esteso a `book_work_id`, mantenendo retrocompatibilità TV/Film) |
| `backend/domains/trackers/review_tag_service.py` | Tag recensioni tramite `book_log_id` | **Blocco 4C** (già compatibile; estensione `tag_reviews_service` per Libri) |
| `backend/domains/notifications/hydration_loaders.py`, `hydration.py`, `push_service.py`, `schemas.py` | Join notifiche commenti recensioni libri su `UserBookLog.book_id == BookCatalog.id` e link `?book_id=` | **Blocco 4C** (LEFT JOIN su `BookWork.id == UserBookLog.work_id` con fallback compat) |
| `backend/domains/admin/admin_media_privacy_service.py` | Citazioni Admin con `selectinload(BookQuote.work)` + fallback `book` | **Già pronto** (Blocco 2B) |
| `backend/domains/trackers/book_purge_cleanup.py`, `backup_manager.py`, `backup_restore.py` | Eliminazione account (`purge-user`) e backup `.json.gz` | **Già pronto** (Blocco 1; tabelle vecchie mantenute per compatibilità rollback) |
| `backend/domains/trackers/book_models.py`, `book_legacy_catalog_model.py`, `models.py` | Modelli ORM `BookCatalog` e colonna `book_id` nullable | **Mantenuti** (tabelle vecchie NON eliminate, Expand/Contract rollback `v15.9.20`) |
| `frontend/src/types/books.ts`, `hooks/queries/useBookQueries.ts`, `hooks/mutations/useBookMutations.ts`, `views/BookPage.tsx`, `components/trackers/books/*`, `mobile/**/books/*`, `mobile/views/MobileBookView.tsx` | Frontend Libri (spento dietro `BOOKS_RELEASE_ENABLED = false`) | **Blocchi 6, 7A, 7B, 7C, 8A, 8B** |
| `frontend/src/components/trackers/shared/detail/TrackerList*`, `useMediaListAndPlatformMutations.ts`, `trackerListUtils.ts`, `notificationUtils.ts` | Condivisi liste/notifiche con campi opzionali `book_id` | **Blocchi 6 e 9** (estensione a `book_work_id` mantenendo TV/Film intatti) |

### 3.4 Blocco 4D — Sezione Amici Unificata (Film, Serie TV, Puntate e Libri)

#### A. Verifica dello Stato Attuale sui 4 Domini (Passo 1 — Nessun Cambio Schema)
| Media | Tabelle e colonne reali | Più voti / più visioni possibili oggi? | Cosa vedono oggi gli amici | Schermate Web & Mobile che usano le rotte attuali | Cosa è possibile oggi / cosa manca senza toccare lo schema |
| :--- | :--- | :--- | :--- | :--- | :--- |
| **Film** (`movie`) | `user_movie_tracking` (`status`, `added_at`, `updated_at`) + `movie_user_logs` (`rating` 1..10, `notes`, `review_visibility`, `watched_at`, `created_at`, `updated_at`, `viewing_platform_id`) + `tracker_review_tags.movie_log_id` + `interactions (MOVIE_REVIEW_COMMENT)`. | **Sì (N righe)**: nessun `UNIQUE` su `(user_id, movie_tmdb_id)`. Ogni visione/ri-visione è una riga. | Backend ritorna `UserMovieTracking LEFT JOIN UserMovieLog`, ma il frontend (`ratingUtils.ts:263`) scarta chi ha `rating == null` e `notes` vuote → chi ha solo segnato "Visto" sparisce da *Recensioni Amici*. Inoltre il riquadro `AMICI` media tutti i singoli log (chi vota 10 volte pesa 10×). | Web: `MovieReviewTab.tsx` (`useMovieReviewTabLogic.ts`); Mobile: `MobileMovieReviewTab.tsx`, `MobileTrackerFriendsDrawer.tsx` (`GET /trackers/movies/{tmdb_id}/friends-reviews`). | **Tutto completo oggi**: N visioni, N voti, piattaforma, tag, commenti, data in `Europe/Rome`. |
| **Serie TV** (`series`) | `user_series_tracking` (`status`, `is_rewatching`, `added_at`, `updated_at`) + `tv_user_series_logs` (`rating` 1..10, `notes`, `review_visibility`, `watched_at`, `created_at`, `updated_at`) + `tracker_review_tags.series_log_id` + `interactions (SERIES_REVIEW_COMMENT)`. Visioni complete derivate da `tmdb_episodes` (`season_number > 0`) + `tv_user_episode_logs`. | **Sì (N righe)** per voti/recensioni in `tv_user_series_logs` (nessun `UNIQUE`). Visioni complete calcolate dagli episodi (`MIN(watch_count)` su tutti gli episodi regolari disponibili; `0` se in corso o incompleta). | Backend ritorna `UserSeriesTracking LEFT JOIN UserSeriesLog`, frontend scarta chi non ha voto/testo; `AMICI` faceva già media delle medie ma arrotondata a mezzo punto senza decimale preciso (`"4,2"`). | Web: `SeriesReviewTab.tsx` (`useSeriesReviewTabLogic.ts`); Mobile: `MobileSeriesReviewTab.tsx`, `MobileTrackerFriendsDrawer.tsx` (`GET /trackers/series/{tmdb_id}/friends-reviews`). | **Possibile oggi**: N voti/recensioni serie (separati dalle puntate), visioni complete reali (`MIN` episodi regolari disponibili) e stato `watching`/`completed`/`on_hold`/`dropped`/`plan_to_watch`. **Manca senza toccare lo schema**: `viewing_platform_id` su `tv_user_series_logs` (non previsto per la scheda serie) e un eventuale legame esplicito recensione ↔ numero ciclo di rewatch (in futuro basterebbe 1 colonna opzionale additiva). |
| **Singole Puntate** (`episode`) | `tv_user_episode_logs` (`rating` 1..10, `notes`, `review_visibility`, `watched_at` nullable per "Visto nel passato", `viewing_platform_id`) + `interactions (EPISODE_REVIEW_COMMENT)` + `user_series_tracking` (libreria serie padre). | **Sì (N righe)**: nessun `UNIQUE` su `(user_id, episode_id)`. Ogni visione della puntata è una riga. | `get_friends_episode_logs` legge `tv_user_episode_logs` (senza filtrare se la serie è stata rimossa dalla libreria); `AMICI` faceva media delle medie ma senza decimale preciso (`"4,2"`). | Web: `EpisodeDetailView.tsx` (`useEpisodeDetailLogic.ts`); Mobile: `MobileEpisodeDetailView.tsx` (`GET /trackers/episodes/{episode_id}/friends-reviews`). | **Possibile oggi**: N visioni, N voti, recensioni, commenti, piattaforma, data `watched_at` (o `null` se "Visto nel passato"). **Manca senza toccare lo schema**: colonne `created_at`/`updated_at` su `tv_user_episode_logs` (l'ordine usa `watched_at DESC, id DESC`) e supporto `tracker_review_tags` (oggi assente sugli episodi). |
| **Libri** (`book`) | `user_book_tracking` (`work_id`, `status`, `preferred_format`, `added_at`, `updated_at`) + `book_user_logs` (`cycle_number`, `rating` 1..10, `notes`, `private_notes`, `review_visibility`, `reading_format`, `finished_rome_date`, `finished_year`, `finished_date_precision`, `finished_at`, `updated_at`) + `tracker_review_tags.book_log_id` + `interactions (BOOK_REVIEW_COMMENT)`. | **Sì (N righe)**: ogni lettura/rilettura completata è 1 riga in `book_user_logs`; i tentativi abbandonati vivono in `book_abandoned_attempts` e **non contano mai** come letture. | Nel Blocco 4C-2 la rotta provvisoria `/trackers/books/{work_id}/friends-reviews` (mai pubblicata) mostrava solo il voto/recensione più recente per amico. Rimossa e sostituita nel 4D. | Web/Mobile Libri spenti dietro `BOOKS_RELEASE_ENABLED = false` (collegamento ai nuovi endpoint 4D nei Blocchi 6, 7B e 8A). | **Tutto completo oggi**: N letture/riletture, esclusione abbandoni, formato, edizioni diverse e redirect automatico su Opere unite, blindatura totale `private_notes`. |

- **Spiegazione e regola definitiva per il badge accanto a `"Recensioni & Citazioni"` (Blocchi 7B e 8A — vale per Film, Serie TV e Libri)**: oggi in `useMovieDetailModalLogic.tsx:355-357` `reviewsCount` vale `logs.length` (include anche visioni segnate "Visto" senza voto né testo). Nei Blocchi **7B** e **8A**, il badge accanto a `"Recensioni & Citazioni"` dovrà contare **solo** le proprie voci con voto **o** testo, più le citazioni; se il conteggio è **`0`**, il badge **non si mostra**. Vale uniformemente per **Film, Serie TV e Libri**.
- **Distinzione etichette Serie TV (Blocchi 7B e 8A)**: per le Serie TV, `"Vista N volte"` (visioni complete reali da episodi regolari, `activity_label`) e il **numero di recensioni/voti** (`ratings_count` / recensioni serie) sono **due dati diversi** e vanno mostrati con etichette chiaramente distinte (es. `"Vista 2 volte · 3 recensioni"` o `"In corso · 1 recensione"`).
- **Cambiamento nel riquadro `"AMICI"`**: per **Film** passa da media piatta di tutti i log (dove chi votava 10 volte pesava 10×) a **media delle medie dei singoli amici** (ogni amico pesa 1 volta); per **Serie TV** e **Puntate** conserva il peso uguale per amico e aggiunge il numero preciso a 1 decimale (es. `"4,2"`) accanto alle stelle a mezzo punto; per **Libri** considera la media di tutti i voti di tutte le letture dell'amico invece del solo ultimo voto.

#### B. Regole del Backend Unificato (`friends_section_*`)
- **Unico formato di risposta e unica logica condivisa** per `movie`, `series`, `episode`, `book` (`friends_section_schemas.py`, `friends_section_queries.py`, `friends_section_service.py`, `friends_section_router.py`).
- **Livello 1 (`GET /trackers/friends/{media_type}/{target_id}`)**: 1 riga per amico accettato (`Friendship.status == 'accepted'`, utente attivo `deleted_at IS NULL`) che ha il titolo in libreria (`UserMovieTracking` / `UserSeriesTracking` / `UserBookTracking`; per `episode`: `UserEpisodeLog` unito a `UserSeriesTracking` della serie padre così chi rimuove la serie sparisce coerentemente). Include anche amici che hanno visto/letto senza votare né recensire (`average_rating = null`, `display_stars = null` → `"Nessun voto"`, mai `0`). Aggregazioni `AVG`/`COUNT`/`MAX` in SQL (`O(1)` query costanti con 1 o 25 amici).
- **Livello 2 (`GET /trackers/friends/{media_type}/{target_id}/{friend_id}`)**: caricato on-demand al tocco sull'amico, paginato a cursore keyset opaco cifrato (`HKDF-SHA256` + Fernet, `0 OFFSET`, `cursor_reset: true` su cursore alterato/scaduto). Query costanti `O(1)` (1 pagina log + 1 batch tag + 1 batch commenti solo sui log non privati) con 1 o 50 visioni. Supporta `focus_log_id` opzionale per l'apertura diretta dalla notifica verso l'amico e la recensione esatta.
- **Privacy rigorosa su `review_visibility == 'private'`**:
  - Livello 1: il voto entra nella media e `ratings_count`, la visione/lettura entra in `activity_count`, ma **`last_visible_activity_date` ignora totalmente i log privati** (`NULL` se l'amico ha solo recensioni private).
  - Livello 2: le righe private compaiono **sempre in fondo dopo tutte le altre**, senza data e ordinate con una permutazione deterministica non cronologica (così la loro posizione non rivela né la data né l'ordine di creazione); ogni riga mostra `is_private: true`, `display_note: "Recensione privata"`, `notes: null`, `activity_date: null`, `activity_year: null`, `activity_date_precision: null`, `platform_name: null`, `format: null`, `tags: []`, `comments: []`, `comments_count: 0`, mantenendo visibile solo l'eventuale `rating` (`stars`/`rounded_half_stars`). Cursore keyset e `focus_log_id` attraversano tutti i bucket senza salti né doppioni.
  - `private_notes` (Libri) è assente dagli schemi: mai esposta a nessuno oltre al proprietario.
  - Non-amici e SuperUser non amici ricevono lista vuota al Livello 1 e `403 Forbidden` al Livello 2.

#### C. Bozza Grafica Condivisa Web & Mobile (Passo 3 — Da Realizzare nei Blocchi 7B e 8A)
Un **unico componente condiviso** (`UnifiedFriendsSection` in `frontend/src/components/trackers/shared/friends/`) usato da Film, Serie TV, Singole Puntate e Libri sia su Desktop sia su Mobile, senza introdurre nuovi stili o nuovi token visivi:

- **Componenti esistenti da riusare integralmente**: `StarRating` (stelle a mezzo punto), `UserAvatar` (avatar con bordo colore stato), `EmptyState`, `QueryLoadIssueBanner` + `useQueryLoadGuard` (overlay `0px` shift con `"Riprova"` anche in `paused` offline), `FriendsReviewsListView` (evolutivo), `ReviewCommentsThread` / `ReviewTagChips`, `MobileFullscreenModalShell` / `useFadeScrollbar` (`.fade-scrollbar`), pulsante indietro con freccia circolare grigia già presente negli screenshot.
- **Cache client (Blocco 6)**: escludere la chiave `['trackers', 'friends-section', ...]` da `indexedDbPersister.ts` (`shouldPersistQuery`, esattamente come `'friends-reviews'`), `enabled: isOpen` sul Livello 2 (zero chiamate finché non si tocca un amico) e `AbortSignal` (`signal`) collegato.

```text
┌──────────────────────────────────────────────────────────────────────┐
│  WEB DESKTOP (stessa area destra degli screenshot del modale)        │
├──────────────────────────────────────────────────────────────────────┤
│  [1] Scheda Panoramica / Tab "Recensioni & Citazioni"                │
│  ┌────────────────────────────────────────────────────────────────┐  │
│  │    TMDB/FONTE        │        AMICI         │   IL TUO VOTO    │  │
│  │   ★★★½☆  3,5         │   ★★★★☆  4,2  (3)    │    ★★★★½  4,5    │  │
│  └────────────────────────────────────────────────────────────────┘  │
│  (Click su riquadro AMICI -> apre Livello 1 nella stessa colonna)    │
│                                                                      │
│  [2] LIVELLO 1 — Elenco Amici (1 riga per amico)                     │
│  ←  Recensioni Amici  [3]                                            │
│  ──────────────────────────────────────────────────────────────────  │
│  ┌────────────────────────────────────────────────────────────────┐  │
│  │ (Avatar)  Mario Rossi                  ★★★★☆  4,2  (6 voti)   │  │
│  │           Visto 10 volte · Ultima attività: 18/12/2026     ›  │  │
│  ├────────────────────────────────────────────────────────────────┤  │
│  │ (Avatar)  Lucia Bianchi                Nessun voto            │  │
│  │           Visto 1 volta · 02/11/2026                       ›  │  │
│  ├────────────────────────────────────────────────────────────────┤  │
│  │ (Avatar)  Paolo Verdi                  ★★★½☆  3,5  (1 voto)   │  │
│  │           Letto 1 volta                                    ›  │  │
│  │           (solo recensione privata -> nessuna data mostrata)  │  │
│  └────────────────────────────────────────────────────────────────┘  │
│                                                                      │
│  [3] LIVELLO 2 — Dettaglio di un Amico (caricato al tocco, cursore)  │
│  ←  (Avatar) Mario Rossi · Visto 10 volte · ★★★★☆ 4,2                │
│  ──────────────────────────────────────────────────────────────────  │
│  ┌────────────────────────────────────────────────────────────────┐  │
│  │ ★★★★½  4,5   ·  18/12/2026  ·  [Disney+]                      │  │
│  │ "Rivisto in 4K, ritmo perfetto dall'inizio alla fine..."      │  │
│  │ [Espandi testo]  #azione #cult   💬 2 commenti                │  │
│  ├────────────────────────────────────────────────────────────────┤  │
│  │ ★★★★☆  4,0   ·  🔒 Recensione privata                         │  │
│  │ (nessuna data, nessun testo, nessun tag, nessun commento)     │  │
│  ├────────────────────────────────────────────────────────────────┤  │
│  │ Nessun voto  ·  10/05/2024  ·  [Cinema]                       │  │
│  │ (visione registrata senza voto né testo)                      │  │
│  └────────────────────────────────────────────────────────────────┘  │
│                 [ Carica visioni precedenti ] (cursore)              │
└──────────────────────────────────────────────────────────────────────┘
```

```text
┌─────────────────────────────────────┐
│  MOBILE ANDROID (stesso percorso)   │
├─────────────────────────────────────┤
│  Header fisso in alto (safe-area):  │
│  ←  Recensioni Amici [3]            │
│  (Tasto Back Android / swipe back   │
│   gestiti dal BackHandler esistente:│
│   Livello 2 -> Livello 1 -> Scheda) │
├─────────────────────────────────────┤
│  Lista scorrevole (.fade-scrollbar) │
│  Card full-width compatte:          │
│  • Riga 1: Avatar + Nome + ›        │
│  • Riga 2: Stato / "Visto 10 volte" │
│  • Riga 3: ★★★★☆ 4,2 (6) o          │
│            "Nessun voto" + data     │
├─────────────────────────────────────┤
│  Tap su amico -> Livello 2          │
│  Header fisso: ← Avatar + Nome      │
│  + pill riepilogo (media + volte)   │
│  Timeline verticale visioni/letture │
│  + "Carica altre" a cursore         │
│  + Apertura diretta da notifica     │
│    su (friend_id, focus_log_id)     │
└─────────────────────────────────────┘
```

- **Stati gestiti in modo uniforme (Web & Mobile)**:
  - **Caricamento**: cerchio discreto in sovraimpressione (`0px` layout shift, nessun falso `"0"` o `"--"` prima della risposta).
  - **Errore / offline (`paused`)**: `QueryLoadIssueBanner` con pulsante `"Riprova"` esplicito.
  - **Nessun amico**: `EmptyState` (*"Nessun amico ha ancora tracciato questo film/serie/puntata/libro."*).
  - **Visto/letto senza voto**: riga visibile con `"Nessun voto"` (mai `0` stelle), conteggio (`"Visto 1 volta"` / `"Letto 1 volta"` / `"In corso"`) e data visibile se presente.
  - **Recensione privata**: nel Livello 1 contribuisce a media/conteggio senza esporre data; nel Livello 2 card neutra con badge lucchetto `"Recensione privata"` e solo l'eventuale voto.
  - **Testo lungo**: anteprima troncata a 4 righe (`line-clamp-4`) con toggle locale `"Mostra tutto"` / `"Mostra meno"` a `0ms`.
  - **Stelle e numero preciso**: `StarRating` usa `rounded_half_stars` per disegnare le stelle a mezzo punto, affiancato dal numero preciso formattato in italiano con 1 decimale (`display_stars`, es. `"4,2"`).

---

## 4. Piano Esecutivo in 16 Blocchi Piccoli (Con Test, Report, Commit & STOP)

| Blocco | Contenuto Sintetico | Test Obbligatori Prima dello STOP & Commit Utente |
| :---: | :--- | :--- |
| **1** | Spegnimento flag (`BOOKS_RELEASE_ENABLED = false` + preview solo-DEV blindata in `checkSync.js`), modelli SQLAlchemy (`book_work_models.py`, `book_saga_models.py`, `media_ownership_models.py`, `book_models.py`, `book_text_utils.py`, `import_all_models()`, `purge_deleted_user`), migrazione Alembic `k9f0a1b2c3d4` con guardia `0` righe e `downgrade()` sicuro. | • `alembic-test.bat upgrade head → downgrade -1 → upgrade head` su `test-smart` (`vita_test`), 1 solo head;<br>• Guardia `upgrade()` si ferma prima di ogni DDL con righe temporanee; `downgrade()` si ferma con dati nuovi (rimossi alla fine → `0` righe su `test-smart`);<br>• **Rollback reale `v15.9.20`** (copia temporanea fuori progetto poi eliminata) sul nuovo schema con `book_id = NULL`: `0` errori `500` su liste, citazioni, tag, recensioni, Admin;<br>• Backup `.json.gz` + restore con nuove tabelle e `merged_into_work_id` su DB isolato + `purge-user` con dati Libri;<br>• Libri invisibili Web/Mobile (menu + URL diretto) + impossibilità attivazione preview in build prod;<br>• Suite `pytest` + `vitest` + `npm run build` + `scan_secrets.py --all-tracked = 0`. |
| **2A** | Ricerca 3 fonti (`Apple + Google + Open Library`), cache Google solo da `Cache-Control`/`Expires` (no 6h/24h fisse), no salvataggio trama/copertina/voto Google in DB, copertine Open Library solo via Cover ID/OLID + `default=false` (mai ISBN), ordine copertine, riuso deterministico ISBN/ID fonte (mai `500`), raggruppamento visivo, `"Già presente in Vita"`, scelta Opera vs `"È un libro diverso"`, lock + `UNIQUE` parziali. | • Fallback con 1/2/3 fonti spente e senza chiave Google; verifica header cache Google; verifica `0` trame/copertine/voti Google salvati nel DB e `0` URL `/b/isbn/` Open Library;<br>• **Test riuso ISBN/ID già esistenti** (mai `500`) + 2 aggiunte simultanee su PG17;<br>• Test `SQL_ASCII` byte UTF-8 + scelta Opera esistente vs `"È un libro diverso"`. |
| **2B** | API Admin (`require_superuser`) proposte unione a cursore, `merge`/`split`/`revert` (conservando dati creati/modificati dopo l'unione), `italy_release_date` comune, rimozione/refresh trama/copertina per singola fonte (`overview_source`/`cover_source`) e mascheramento `"***"` citazioni libri. | • `403` non-Admin; `merge → modifiche post-unione → revert`; `0` testi personali in `reversal_snapshot`; `purge-user` dell'Admin esecutore; test rimozione contenuti per singola fonte; test canarino `"***"` citazioni libri. |
| **3** | Consigliati dietro interfaccia `BookRecommendationProvider`: regole di ammissibilità §2.4 (ammessi non in libreria + `to_read` mai letti con badge `"Nella tua libreria"`; esclusi libro aperto, `reading`/`on_hold`/`read`/`dropped` e libri già letti in passato su qualsiasi edizione/Opera unita); motore predefinito di Vita (`GET /works/{work_id}/recommendations`) + `POST /works/{work_id}/similar-live` Big Book on-demand (`no-store`, zero salvataggio, contatore atomico persistente `45/giorno UTC`, `1 req/s`, link `bigbookapi.com`, fallback motore Vita). | • Tutti gli stati + letto→`to_read` + altra edizione + Opera unita + 2 utenti (zero leak); saga `1.5`, 2 saghe, ordine `to_read` prima; `0` chiamate Big Book automatiche; `0` dati Big Book in DB/cache/RAM/log (test canarino); `402`/`429`/timeout/malformata/chiave assente/quota 45/riavvio/cambio giorno UTC/2 richieste sull'ultima; query `O(1)` 3 vs 25. |
| **4A** | Rimozione `GET /trackers/books` legacy, `GET /summary` (`4` query `O(1)`), `GET /{work_id}` dettaglio on-demand, `GET /{work_id}/google-overview` separato, `GET /{work_id}/sessions` a cursore keyset (`0 OFFSET`) e ordine rotte statiche prima di `/{work_id}`. | • Anti-N+1 (`N=3` vs `N=25` → 4 query su `/summary`); test ordine rotte (nessun `422`); cursore sessioni + `cursor_reset: true`; endpoint `google-overview` separato con `Cache-Control` fedele. |
| **4B** | Progressi 3 formati (valore originale + `%`), cambio edizione a tratti, **`"Riprendi"` vs `"Ricomincia da capo"` (`book_abandoned_attempts` + `current_cycle_number`)**, `"L'ho letto"` con `Data di inizio (facoltativa)` e validazione `inizio <= fine`. | • `150/300 → 210/420 → 360`, doppio cambio, `Carta → Audiolibro → Carta`, eBook `%` senza pagine;<br>• **`100` pag → abbandono → ricomincio → `300` pag finite = `400` pag e `1` libro** (anche senza sessioni e con 2 abbandoni); `"Riprendi"` continua dalla stessa pagina; `inizio > fine` → `422`. |
| **4C-1** | Possesso *"Ce l'ho"* multi-formato (`user_media_ownerships`), Saghe N:M (`1.5`, multi-saga, prossimo volume/abbandonati/mancanti, `sagas-summary` `6` query `O(1)`; aggiunta tutti, modifica/scollega/elimina solo Admin) e Citazioni Libri a cursore (`0 OFFSET`) + `/quotes/daily` leggero. | • Più formati insieme, copie, ultimo formato tolto, doppio tocco PG17;<br>• Volumi `1, 1.5, 2, 4` = manca `3`, posizioni uguali/assenti, libro in 2 saghe, abbandonato, totale noto/ignoto, 2 utenti stessa saga, `403` non-Admin, query costanti `3` vs `25` saghe;<br>• Citazioni UTF-8/non-latini `SQL_ASCII`, cursore, `/quotes/daily`, merge/revert Admin. |
| **4C-2** | Commenti e notifiche recensioni libri su `BookWork`, liste personali (`book_work_id`), estensione `tag_reviews_service.py` e pulizia vecchi file legacy. | • **Test canarino `private_notes`** su tutti gli endpoint (amici anche su `public` + Admin = `0` leak); privacy recensione `private`; commenti, notifiche, liste e tag Libri; pulizia vecchi file senza rompere Film/Serie TV. |
| **4D** | **Sezione Amici Unificata** (Film, Serie TV, Puntate, Libri — solo backend + bozza grafica nel piano): Livello 1 (`GET /trackers/friends/{media_type}/{target_id}` con aggregazioni SQL `O(1)` e media `AMICI` a peso uguale per amico) + Livello 2 on-demand a cursore keyset opaco (`GET /trackers/friends/{media_type}/{target_id}/{friend_id}`, `0 OFFSET`, supporto `focus_log_id`), rimozione rotta provvisoria `/trackers/books/{work_id}/friends-reviews`, rotte legacy Film/TV intatte. | • Film visto 10 volte / 6 voti, peso uguale `10 vs 1` nel riquadro `AMICI`, visto senza voto, solo private, miste, divenuta privata, amicizia terminata;<br>• Equivalenti per Serie TV, Puntate e Libri (riletture, abbandono escluso, edizioni diverse, Opere unite);<br>• 4 ruoli + test canarino testi privati in elenco, dettaglio, conteggi, notifiche e log; query costanti `1 vs 25` amici e `1 vs 50` visioni; rotte legacy Film/TV identiche. |
| **5** | Statistiche SQL `O(1)` in `Europe/Rome` senza doppi conteggi, media giornaliera su giorni distinti coperti, inclusione `book_abandoned_attempts` nelle pagine (mai nei libri/riletture/recensioni), `/reading-calendar` mensile e obiettivi (*Libri/Pagine/Entrambi*). | • **5 test media giornaliera** (`300` pag `1..10` gen = `30/gg`, due libri sovrapposti, cavallo due anni con filtro, sessioni+residuo, senza data inizio) + **`100` abbandonato + `300` ricominciato = `400` pag e `1` libro** (anche senza sessioni e 2 abbandoni) + ora legale `Europe/Rome`. |
| **6** | Frontend Core TypeScript strict (`0 any`): `types/books.ts`, `bookKeys.ts`, LRU 25 offline 7gg su `book-detail` (**esclusi** `google-overview` e `similar-live`), `AbortSignal`, `bookProgressQueue.ts` (`0ms` ottimistico + `0 GET`). | • `vitest` su `bookProgressQueue`, LRU IndexedDB, esclusione totale di `google-overview` e `similar-live` dalla cache offline, budget `≤ 3` GET all'avvio. |
| **7A / 7A-BIS** | Web Desktop Libreria, Header obiettivi, Top Cards, Ricerca a griglia `TMDBMediaCard` con `Formati`, calendario laterale e Inserimento manuale allineati 1:1 ai Film. | • Test `vitest` + controllo browser affiancato Film vs Libri (`1280`, `1440`, `1920`) + `npm run build` (**Completato**). |
| **7B-1** | **Web Desktop Scheda del Libro Unificata** (`BookDetailModal` al posto di anteprima e scheda provvisoria): banner sfocato, generi, liste, menu `⋮`, copertina con `+`/`✓` e cambia copertina, tab **`Panoramica`**, tab **`Lettura`**, tab **`Saga`** e menu `⋮`. | • Completato e approvato (`HEAD 64e15c2b`). |
| **7B-1-BIS** | **Web Desktop Rifiniture & Unificazione UI + `Esc` Sicuro**: fix taglio bordo hover nel catalogo Libri; Panoramica edizione su 1 riga + icona `ⓘ`; componente condiviso Consigliati su Film/Serie/Libri; rimozione standard (`"Sei sicuro di voler rimuovere questo libro dalla tua libreria?"` + casella storico solo se presente); `+` manuale; schermata unica `Personalizza edizione e saga`; `Esc` stratificato con conferma modifiche non salvate. | • Completato e approvato (`HEAD 61f46c4c`). |
| **7B-2** | **Web Desktop Scheda Libro, Incrocio Fonti, Saghe Automatiche & Scheda Autore**: protezione globale anti-scrittura PG17 nei test non PG17; edizione proposta dal `+` più completa; etichetta `FORMATO` con 1 voce; anno prima pubblicazione Opera in alto; generi unificati ovunque; consigliati senza traduzioni/edizioni dello stesso libro + sfumatura scura ad alto contrasto; incrocio fonti non bloccante (Opera + match stretto ISBN/ID per Edizione, max 1 volta/30gg); proposta automatica saga da Wikidata (CC0); Scheda Autore su `PersonDetailModal`. | • Completato e approvato (`HEAD 5d1ac3e1`). |
| **7B-2-BIS** | **Correzioni Qualità Ricerca, Anteprima, Scheda, Autore, Saghe & `/summary < 80 ms`**: (1) identità autore canonica (`John Ronald Reuel Tolkien` = `J. R. R. Tolkien`, protezione omonimi e padre/figlio); (2) raggruppamento visivo edizioni/illustrati in ricerca e scheda Autore senza unioni DB automatiche; (3) guardia copertine segnaposto Google/OL/Apple + fallback edizione italiana + unico segnaposto Vita (`/no-poster.png`); (4) passaggio immediato `+` → `✓` e ritorno su griglia/scheda/consigliati/Autore senza nuove ricerche né lampeggi; (5) anteprima completa in sola lettura prima dell'aggiunta (trama IT/Google live `no-store`, pagine in riga 1, consigliati senza Opera salvata, 0 scritture DB); (6) aggiunta e rimozione dalla scheda senza ricaricamento né smontaggio DOM (arricchimento background non sostituisce mai copertina/trama visibili); (7) caricamento allineato 1:1 a Film/Serie TV; (8) titolo + sottotitolo sulla stessa riga `h2`, sotto solo `Titolo originale`, selettore edizioni compatto sulla prima riga solo in anteprima con `> 1` edizione; (9) Scheda Autore con sole 2 tab (`Tutti` e `Nella tua libreria`, eliminata `In Vita`); (10) warning avvio `WIKIMEDIA_CONTACT`, no cache errori/timeout saghe, nome italiano saga (`Il cimitero dei libri dimenticati`), verifica 18 libri reali (`8/12` primi volumi, `0` errori, `0/6` falsi positivi) e **STOP sul collegamento automatico** finché non si decide una nuova migrazione additiva per ricordare gli scollegamenti Admin; (11) `/summary` 500 libri `< 80 ms` (`74,2 ms`) e fix spazio `LIBRI` / `Imposta obiettivo` in `TrackerHeader`. | • Test backend/frontend dedicati (identità autori, raggruppamento, copertine, anteprima read-only, 0-unmount su `+`/rimozione, saghe anti-cache errori, header), 5 ricerche reali + 6 anteprime reali, 18 libri saghe, verifica browser via `test.bat` (`1280`/`1440`/`1920`, affiancato ai Film), suite `vitest`, `npm run build`, suite `pytest`, load tests PG17 separati, `scan_secrets.py = 0`. |
| **7B-3** | **Saghe Automatiche, Recensioni & Citazioni e Sezione Amici Unificata (backend + Web Desktop)**: (1) propagazione pagine/editore fra record con stesso `ISBN-13` + proposta edizione IT con pagine + fallback Open Library Books API per stesso ISBN; benchmark 500 libri spostato nel processo dedicato `RUN_PG17_LOAD_TESTS=1`; `useBookDetailModalLogic.ts < 400` righe; (2) migrazione additiva `l0a1b2c3d4e5` (`saga_auto_link_blocked` su `book_works`) + auto-link saga in sottofondo dopo aggiunta e apertura scheda (throttle 30gg, check coerenza ordine di pubblicazione anti-cronologia *"Fondazione"*, blocco permanente su modifica/scollegamento Admin con riattivazione manuale `PATCH /admin/books/works/{work_id}/saga-auto-link`, lock anti-doppioni multilingua/concorrenti); (3) tab `Recensioni & Citazioni` Libri (voto fonte consentito solo se presente, `AMICI`, `IL TUO VOTO`, 1 recensione per lettura finita, elimina solo recensione senza cancellare la lettura, `"Aggiungi recensione"` su libro non finito apre `"L'ho letto"` con campi recensione, note private solo utente (escluse anche da IndexedDB), citazioni con pagina facoltativa, commenti `BOOK_REVIEW_COMMENT` caricati in batch `O(1)` (`11` query costanti sulla scheda tra `1` e `50` record) + deep-link `?book_id=...&open_review_log_id=...`, badge conteggio uniforme su Film, Serie TV e Libri); (4) Sezione Amici Unificata 4D condivisa (`FriendsReviewsListView`, `FriendDetailReviewsView`, `useUnifiedFriendsSection`, `locate-log/{log_id}`) su Film, Serie TV (con `"Vista N volte"` e `"N recensioni"` distinti), Puntate e Libri (avatar header Film/Serie TV lasciati sul drawer esistente; avatar header Libri aprono il dettaglio amico; Mobile invariato e allineato nel Blocco 8A). | • Test migrazione `l0a1b2c3d4e5` (`upgrade`/`downgrade -1`/`upgrade`, rollback `v15.9.20`, backup/ripristino), saghe automatiche + *"Fondazione"* + Admin block + concorrenza PG17, Sezione Amici 4 media (10/6, peso 10 vs 1, visto senza voto, private in fondo senza data, canarino 0 leak, deep-link notifica), CRUD recensioni/citazioni/commenti, verifica browser (`1280`/`1440`/`1920`), suite sequenziali `vitest` + `build` + `pytest` + `RUN_PG17_LOAD_TESTS=1` + `scan_secrets.py = 0`. |
| **7C** | **Web Desktop Statistiche 5 tab + Calendario + Pannello Admin Libri**: pulsante Statistiche in testata, `BookStatsModal` completo su `MediaStatsModalShell`, e viste Admin Libri (proposte unione, merge/split/revert, `italy_release_date`, purge per fonte, **correzione dati di un'edizione esistente**: titolo, autori, editore, lingua, formato, ISBN, pagine, durata, anno, e **correzione manuale di una saga**: nascondere un volume, aggiungerne uno, cambiare numero o nome della saga). | • Test `vitest` + backend Admin modifica edizione e correzione manuale saghe (`require_superuser`) + `npm run build`. |
| **8A–8B** | Mobile Android in 2 passi (applicando anche su Mobile tutte le scelte approvate nel **7B-1-BIS**, **7B-2**, **7B-2-BIS** e **7B-3**: nome autore canonico unico, raggruppamento visivo edizioni/illustrati, unico segnaposto copertina Vita + fallback edizione italiana, passaggio immediato `+` → `✓` senza lampeggi, anteprima completa read-only prima dell'aggiunta, aggiunta/rimozione dalla scheda senza ricaricare, caricamento allineato ai Film, titolo+sottotitolo sulla stessa riga con solo `Titolo originale` sotto, riga compatta edizione con `FORMATO`/`EDIZIONE` + icona `ⓘ` multi-fonte, componente Consigliati condiviso ad alto contrasto senza motivi sui Libri, rimozione standard `"Sei sicuro di voler rimuovere questo libro dalla tua libreria?"` + casella storico solo se presente, `+` manuale, schermata unica *"Personalizza edizione e saga"* con proposta automatica Wikidata, Scheda Autore su `PersonDetailModal` mobile con sole 2 tab `Tutti` / `Nella tua libreria`, e **migrazione di Mobile Film, Serie TV, Puntate e Libri alle rotte 4D della Sezione Amici Unificata e al badge conteggio `"Recensioni & Citazioni"`**): **8A** 3 slide circolari (`touchSwipeGuard` + `onTouchCancel`, barra puntini edge-to-edge), Ricerca/Catalogo e `MobileBookDetailModal` (`MobileFullscreenModalShell`, `statusBarIcons` `'light'`/`'dark'` + `StatusBarPhotoScrim`) + Scheda Autore & Sezione Amici Unificata; **8B** `MobileTrackerPersonalListsModal`, `MobileBookStatsModal` completo + `MobileTrackerStatsCalendarModal` anti-flash e pulizia refusi TV. | • `mobileSafeAreaGuard.test.tsx`, `performanceRulesGuard.test.tsx`, test stack `statusBarManager`, anti-flash Statistiche → Calendario e `npm run build:mobile`. |
| **9** | Accensione ufficiale `BOOKS_RELEASE_ENABLED = true`, Archivio (`QuotesPage`, `ReviewsPage`, `MediaTagsPage`), Changelog `v15.ts` + `version.json`, benchmark alto volume su `test-smart` (dopo le 22:00 se pesante), `scan_secrets.py --all-tracked = 0` e Checklist finale con misure reali → `"PRONTO PER LA BUILD"`. | • Suite completa `pytest` + `vitest` + `npm run build` + `npm run build:mobile` + `scan_secrets.py --all-tracked = 0`. |

---

## 5. ✅ Checklist Prestazioni, Robustezza & Privacy (Valori Progettati `v15.10.0`)

- [ ] **1. Richieste HTTP all'apertura**: **3** chiamate (`GET /trackers/books/summary`, `GET /trackers/books/stats`, `GET /trackers/books/quotes`; `/trackers/lists` condivisa in cache 15 min). Zero chiamate 1-per-elemento, zero query per modali/tab chiusi (`enabled: isOpen`), zero chiamate Big Book automatiche, `AbortSignal` (`signal`) collegato, `refetchOnWindowFocus: false` rispettato.
- [ ] **2. Query SQL per endpoint**: **4** query costanti `O(1)` su `/summary` (`2` su `/sagas-summary`, `1` su `/sessions` a cursore), **3** su `/stats`, **8** su `/full-stats` e **2** su `/reading-calendar` (invarianti tra `3` e `25+` libri; zero `OFFSET`, zero ORM nelle statistiche, normalizzazione Python `SQL_ASCII`, date/ore in `Europe/Rome`).
- [ ] **3. Misure con molti dati (`test-smart`) & Prova `/health` Pre-Pubblicazione**: target `< 120 ms` e `< 180 KB GZip` su dataset da `500` libri + `5.000` sessioni (da misurare nel Blocco 4A e ricontrollare nel Blocco 9; prove pesanti solo dopo le 22:00); **prova OBBLIGATORIA `/health` prima della pubblicazione: 10 esecuzioni per versione (codice finale vs tag `v15.9.20`), processo nuovo per esecuzione, in ordine alternato e invertito, dopo le 22:00 e a computer scarico, riportando mediana delle mediane, mediana dei massimi, massimo assoluto e superamenti `>= 500 ms` su `load_100` e `shadow_load_100` senza alzare la soglia né indebolire i test** (criterio di stop: mediana dei massimi `> +25%` **E** `>= +3` superamenti in più su 10, oppure risorse aperte dal codice app).
  - *Misura intermedia eseguita prima del Blocco 4C-2 (`HEAD 8c4bfe46` vs tag `v15.9.20`, 10+10 processi nuovi alternati su `test-smart`, RTT DB mediano `2,1–2,3 ms`, CPU PC mediana `44–48%`)*:
    - **`load100`**: Attuale `mediana p50 = 44,4 ms`, `mediana max = 273,0 ms`, `max = 471,4 ms`, **`0/10`** superamenti `>= 500 ms` | `v15.9.20` `mediana p50 = 63,7 ms`, `mediana max = 172,1 ms`, `max = 328,5 ms`, **`0/10`** superamenti.
    - **`shadow100`**: Attuale `mediana p50 = 366,7 ms`, `mediana max = 845,8 ms`, `max = 1168,0 ms`, **`8/10`** superamenti | `v15.9.20` `mediana p50 = 175,2 ms`, `mediana max = 813,2 ms`, `max = 1438,5 ms`, **`7/10`** superamenti (problema **preesistente** su `v15.9.20`, invariato anche nel confronto `3x da solo` vs `3x dopo i test Libri`: `2/3` vs `2/3`; rivalutazione tracciata in `BACKLOG.md` dopo il passaggio `shadow → table`).
    - *Risorse*: nella stessa misura erano emersi 2 `httpx.AsyncClient` rimasti aperti da `book_provider_runtime.py` fuori dal `lifespan`, corretti nel Passo 1 del Blocco 4C-2 (`acquire_book_http_client()` con riuso condiviso solo nel loop del `lifespan` e chiusura automatica altrove; `0` client aperti a fine test).
- [ ] **4. Prova limite 6 connessioni (APK Android)**: le 3 GET visibili partono per prime; `full-stats` e `sagas-summary` solo in idle dopo il caricamento; `reading-calendar`, `recommendations`, `google-overview` e `similar-live` solo su azione utente.
- [ ] **5. Prova server / API esterna lenta o assente**: zero falsi `"0"`, zero caricamenti infiniti (`"Riprova"` anche in `paused`), `0px` layout shift, cache Google solo su `Cache-Control`/`Expires` (offline `"Trama non disponibile senza connessione"`), Open Library solo Cover ID/OLID + `default=false`, zero errori se Google o Big Book mancano.
- [ ] **6. Privacy, Permessi & Test Regole**: `private_notes` mai inviata ad amici o Admin (`0` leak); recensioni `private` con voto visibile senza note/commenti/tag; `reversal_snapshot` senza testi personali e mai esposto dalle API; `italy_release_date` comune, modifica/eliminazione saghe, purge per fonte e merge/split protetti da `require_superuser`; citazioni libri altrui in Admin mascherate `"***"` (`403` modifica); guardie regole verdi.
- [ ] **7. Database, Backup, Segreti & Post-Deploy**: **1 solo head Alembic** (`k9f0a1b2c3d4`), guardia `0` righe pre-migrazione, compatibilità rollback `v15.9.20` con `book_id IS NULL`, round-trip backup `.json.gz` / `pg_dump` / `purge-user` verificato, **prova OBBLIGATORIA prima della pubblicazione: ripristino del backup `.json.gz` su un database PostgreSQL 17 isolato e temporaneo (mai su `test-smart` o produzione) con chiavi esterne attive e `merged_into_work_id` ripristinato anche in ordine inverso**, `scan_secrets.py --all-tracked` = **`0` segreti**.
  - **Passi di deploy server (`/opt/vita/.env` su Proxmox)**: prima della pubblicazione `v15.10.0`, verificare/impostare in `/opt/vita/.env` (`chmod 600`, mai in Git) le tre variabili:
    - `GOOGLE_BOOKS_API_KEY` (ricerca e trama live Google Books; se assente l'app continua comunque con le altre fonti o quota pubblica senza errori);
    - `BIG_BOOK_API_KEY` (bottone opzionale *"Altri libri simili"*; se assente il motore consigliati di Vita resta pienamente operativo);
    - `WIKIMEDIA_CONTACT` (User-Agent obbligatorio Wikimedia/Wikidata per Scheda Autore e saghe; se assente il server scrive un `WARNING` chiaro all'avvio e l'app funziona comunque senza saghe/biografie Wikidata).
    Dopo ogni modifica a `/opt/vita/.env` ricreare **entrambi** i container: `docker compose -f docker-compose.proxmox.yml up -d --force-recreate backend frontend`.
  - **Operazioni manuali Admin post-pubblicazione (`TRACKERS-074`)**: subito dopo la pubblicazione dei Libri, eseguire a mano dal pannello Admin (zero eccezioni nel codice) la creazione delle saghe *I Bastardi di Pizzofalcone*, *Rocco Schiavone* e *Il commissario Ricciardi*, e la correzione dei titoli imprecisi di *The Witcher* e *Mistborn*.
  - **Nota Saghe Automatiche (STOP Blocco 7B-2-BIS)**: lo schema congelato `k9f0a1b2c3d4` non ha una colonna permanente su `book_works` per ricordare se un Admin ha scollegato o corretto una saga (`book_work_sagas` elimina la riga fisicamente, mentre `external_service_cache` è transitoria e non entra nei backup). Per rispettare la regola *"se un Admin toglie o corregge una saga, non rimetterla mai da sola"*, il collegamento automatico delle saghe resta spento finché non verrà approvata una piccola migrazione additiva dedicata (es. `saga_auto_link_blocked BOOLEAN NOT NULL DEFAULT FALSE` o `saga_admin_locked_at` su `book_works`). Nel frattempo resta attiva la proposta Wikidata precompilata in *"Personalizza edizione e saga"*.

---

## 🔧 Aggiornamenti Operativi Blocco 6 (Preferenze, Test di Carico e Anteprima Locale su PC)

### 1. Preferenza `books_goal_mode` e Test di Carico PG17 Separati
- **`module_preferences.books_goal_mode`**: la modalità obiettivo (`"books" | "pages" | "both"`) vive in `users.module_preferences["books_goal_mode"]`; in `user_yearly_goals` restano esclusivamente i target numerici `books` e `books_pages` (verificato che né l'app attuale né `v15.9.20` elencano `books_pages` come obiettivo sconosciuto).
- **Test di carico e velocità PG17 (`load100`, `shadow100`, benchmark 4A e 5)**: nella suite backend normale risultano esplicitamente `SKIPPED` con il comando esatto; vanno lanciati **subito dopo** in processo dedicato e senza altri processi attivi:
  ```powershell
  $env:APP_ENV='test'; $env:RUN_PG17_LOAD_TESTS='1'; python -m pytest backend/tests/test_pg17_load_100_v15_9_16.py backend/tests/test_pg17_shadow_repeatable_read_v15_9_19.py backend/tests/test_books_read_block4a_v15_10_0.py backend/tests/test_books_stats_oracle_pg17_block5_v15_10_0.py -k "100_concurrent or 500_books_5000_sessions_benchmark" -v
  ```
- **Conflitto offline multi-dispositivo (`409 STALE_PROGRESS_CONFLICT`)**: `POST /trackers/books/{work_id}/progress` accetta i campi facoltativi `client_base_updated_at`, `expected_cycle_number` e `allow_stale_override` (zero modifiche DB). Se un altro dispositivo (es. PC) è già più avanti sul server, il backend rifiuta l'aggiornamento obsoleto con `409` strutturato e il client presenta la scelta all'utente tramite `bookSyncConflictStore.ts`.

### 2. Come Provare la Sezione Libri in Anteprima Locale dal PC (su `test-smart`)
`BOOKS_RELEASE_ENABLED` resta `false` in ogni build di rilascio (`vite build` e `vite build --mode mobile` eliminano `VITE_DEV_PREVIEW_BOOKS` a compile-time: è impossibile includerlo per errore in produzione o nell'APK).

Per provarla in locale dal tuo PC contro il database `test-smart`:
- **Modo rapido (consigliato)**: avvia semplicemente **`test.bat`** dalla cartella principale (`c:\Users\Fabrizio\Desktop\app\smart\v14\test.bat`). Imposta in automatico `APP_ENV=test`, `VITE_API_BASE_URL=http://localhost:8014` e `VITE_DEV_PREVIEW_BOOKS=true` solo per quella finestra (`setlocal`), apre il backend e lancia `npm run dev`. Poi apri `http://localhost:5173/trackers/libri`.
- **In alternativa manuale (2 terminali PowerShell)**:
1. **Avvia il backend di test** in un primo terminale PowerShell dalla cartella `c:\Users\Fabrizio\Desktop\app\smart\v14`:
   ```powershell
   $env:APP_ENV='test'
   python -m uvicorn backend.main:app --host 127.0.0.1 --port 8014 --reload
   ```
2. **Avvia il frontend con l'anteprima Libri accesa** in un secondo terminale PowerShell dalla cartella `frontend`:
   ```powershell
   cd c:\Users\Fabrizio\Desktop\app\smart\v14\frontend
   $env:VITE_DEV_PREVIEW_BOOKS='true'
   npm run dev
   ```
3. **Apri nel browser**: `http://localhost:5173/trackers/libri` (dopo aver fatto login con il tuo account di test su `test-smart`).
4. **Per spegnere l'anteprima**:
   - Premi `Ctrl+C` nei due terminali (o riavvia `npm run dev` senza `VITE_DEV_PREVIEW_BOOKS='true'`, eseguendo `Remove-Item Env:VITE_DEV_PREVIEW_BOOKS -ErrorAction SilentlyContinue` se riutilizzi lo stesso terminale).
   - Non salvare mai `VITE_DEV_PREVIEW_BOOKS=true` in `.env` permanenti.

---

## 🧩 Mappa Elementi & Componenti Comuni — Blocco 7B-1 (Scheda del Libro vs Film & Serie TV)

Confronto elemento-per-elemento eseguito prima della scrittura del codice tra `MovieDetailModal` / `SeriesDetailModal` e la nuova `BookDetailModal` unificata (che sostituisce sia `BookPreviewModal` sia `BookProvisionalDetailModal`):

| Elemento della Scheda | Riferimento Film / Serie TV | Componente Comune / Scelta per Libri (`7B-1`) |
| :--- | :--- | :--- |
| **Contenitore, Esc, backdrop e z-index** | `BaseModal` (`maxWidthClass="max-w-5xl"`, `hideHeader={true}`, `-m-6 min-h-[70vh] max-h-[85vh] rounded-2xl overflow-hidden bg-gray-50`) | **Stesso `BaseModal`** con `zIndexClass` (`z-[10020]` o `z-[10042]` in stack) e chiusura `Esc` + click esterno |
| **Banner superiore sfocato (`h-48 bg-gray-900`)** | `MovieDetailHeader` / `SeriesDetailHeader` (backdrop sfocato `opacity-50 blur-sm scale-105`, gradiente fallback) | `BookDetailHeader` con stessa identica struttura `h-48 bg-gray-900`, backdrop sfocato dalla copertina |
| **Generi cliccabili in alto a sinistra** | Pill glass `bg-black/40 border-white/20 rounded-full` (`onGenreClick`) | Stesse pill glass cliccabili → chiudono scheda e filtrano libreria per genere |
| **Menu `⋮` e pulsante Chiudi `X` in alto a destra** | Pulsanti glass rotondi (`MoreVertical` solo se in libreria + `X`); dropdown `w-72 rounded-2xl bg-gray-900/95` | Stesso menu `⋮` (nascosto in anteprima): `Segna come posseduto` / `Rimuovi da posseduti` (multi-formato), `Inserimento Storico`, `Personalizza edizione`, `Aggiungi a una saga`, `Metti in pausa`/`Riprendi`, `Abbandona`/`Riprendi` |
| **Liste personali in basso a destra del banner** | `TrackerDetailListsBar` + `TrackerDetailListsDrawer` + `TrackerListManagerModal` + `TrackerListDetailModal` | **Stessi 4 componenti condivisi** (nascosti in anteprima), estesi in modo retrocompatibile a `bookWorkId` / `book_work_id` senza toccare Film/Serie TV |
| **Sidebar sinistra + Copertina sovrapposta** | `MovieDetailSidebar` (`w-1/3 min-w-[260px] max-w-[300px]`, poster `aspect-[2/3]` `-mt-32`, `border-4` da `getMediaStatusConfig`, `MediaPosterFolderTab`, tasto quadrato `+`/`✓` con pressione prolungata azione rapida completamento) | `BookDetailSidebar` con **stessi `getMediaStatusConfig` e `MediaPosterFolderTab`**, click su copertina → **`TrackerImageModal`** (solo se in libreria), tasto quadrato `+`/`✓` (anteprima → aggiunge edizione e passa a scheda senza chiudere; in libreria → apre anteprima rimozione con opzione spenta `"Elimina anche tutto lo storico"`; pressione prolungata → apre `"L'ho letto"`) |
| **Tab di navigazione laterali** | `Panoramica`, `Stagioni ed Episodi` (Serie TV), `Saga` (Film, solo se > 1 titolo), `Recensioni & Citazioni` | `Panoramica`, `Lettura` (solo se in libreria), `Saga` (solo se almeno una saga ha > 1 libro). `Recensioni & Citazioni` assente fino al Blocco `7B-2` |
| **Tab `Panoramica` — Colonna sinistra** | `MovieOverviewTab`: riga `Anno • Durata • Creatore`, titolo `text-2xl font-extrabold`, trama scrollabile, sezione inferiore | `BookOverviewTab`: riga `Anno • Pagine/Durata • ✍️ Autore cliccabile`, titolo `text-2xl font-extrabold`, selettore compatto edizione (solo in anteprima se > 1 edizione), trama scrollabile (con `useBookGoogleOverview` on-demand offline-safe), box dati edizione in sola lettura + link fonte |
| **Tab `Panoramica` — Colonna destra Consigliati** | Colonna destra `border-l border-gray-200 pl-5` con copertine cliccabili e spunta verde se in libreria | `BookRecommendationsColumn`: stessa colonna destra `aspect-[2/3]` con spunta verde se già in libreria, motivo discreto (`"Stesso autore"`, `"Generi in comune: ..."`), pulsante discreto `"Altri libri simili"` (Big Book on-demand con credito `bigbookapi.com`, mai automatico) |
| **Tab `Lettura` (equivalente di `Stagioni ed Episodi`)** | Card bianche `rounded-2xl border border-gray-100 shadow-xs` in stile `SeasonsTab` / `SeriesSeasonAccordionItem` | `BookReadingTab`: card stato corrente con azioni contestuali (`Inizia a leggere`, `Aggiorna`, `L'ho letto`, `Riprendi`, `Ricomincia da capo`, `Avvia rilettura`), elenco sessioni della lettura attuale a pagine (`useBookSessionsInfinite`, modifica/eliminazione), letture passate e tentativi abbandonati distinti con conferme via `ConfirmDialog` |
| **Tab `Saga`** | `MovieSagaTab`: banner gradiente `from-blue-900 via-indigo-900 to-purple-900` con barra avanzamento + griglia `grid-cols-2 sm:grid-cols-3 md:grid-cols-4 lg:grid-cols-5` con bordo stato e tasto `+`/`✓` | `BookSagaTab`: stessa grafica di `MovieSagaTab` + selettore saga se > 1, badge prossimo volume, segnalazione volumi abbandonati e volumi mancanti |
| **Finestre operative sovrapposte & Stack** | `TrackerModalStackContext` / `TrackerModalStackHost` (`z-[10042]`, `z-[10050]`), `BaseModal`, `ConfirmDialog`, `DatePicker`, `StarRating`, `EmptyState` | **Stessi componenti condivisi** + stack di navigazione tra schede Libro (consigliati / saga) con ripristino tab e `scrollTop` alla chiusura |

---

## 🔧 Aggiornamenti Blocco 7B-3-BIS, Migrazione `m1b2c3d4e5f6`, Regola Globale Toast & Note per `8A` / `v15.10.1`

1. **Migrazione `m1b2c3d4e5f6`** (sopra `l0a1b2c3d4e5`; `k9f0a1b2c3d4` e `l0a1b2c3d4e5` restano congelate):
   - Rimuove esclusivamente la colonna `private_notes` da `book_user_logs`.
   - Si ferma prima di qualsiasi DDL se esistono righe con `private_notes` non vuote (`TRIM(private_notes) <> ''`).
   - `downgrade()` ricrea la colonna `private_notes TEXT NULL` (idempotente, zero privilegi superuser).
   - Compatibilità verificata con codice `v15.9.20` e backup/ripristino `.json.gz`.
2. **Stato unico libreria (`bookLibraryMembership.ts`)**: ricerca, scheda, consigliati, scheda Autore e tab Saga condividono una sola fonte di verità (`allUserBooks` + registro alias `tempWorkId -> realWorkId`) così l'aggiunta via `+` e l'apertura immediata della scheda risultano sempre coerenti anche con rete lenta.
3. **Edizione proposta**: priorità Carta italiana con pagine > eBook italiano con pagine > altri criteri; filtro formato attivo sempre rispettato per primo.
4. **Saga completa subito (`GET /trackers/books/sagas/full`)**:
   - Mostra tutti i volumi conosciuti già con 1 solo libro in libreria e anche in anteprima, senza mai scrivere gli altri volumi in DB.
   - Elenco Wikidata (`P179`) + arricchimento batch Apple Books IT / Open Library (cache `external_service_cache` nel rispetto dei termini), esclusione cofanetti/raccolte/fanfiction/non-libri, prologhi/novelle solo se confermati con edizione italiana, ordine incerto (*Fondazione*) ordinato per anno di pubblicazione senza numeri, fallback sui volumi noti in DB se Wikidata non risponde.
5. **Recensioni inline, date semplificate, citazioni ottimistiche, amici solo stelle & badge conteggio**:
   - Scrittura/modifica recensione, `"L'ho letto"` e `"Inserimento Storico"` usano tutti lo stesso form inline dentro `Recensioni & Citazioni` (`BookReviewForm` identico a `MovieReviewForm`), con data di fine + inizio facoltativo oppure `"Non ricordo il giorno"` → solo anno facoltativo (vuoto = sconosciuta). Eliminare una recensione elimina anche la lettura (conferma standard).
   - Citazioni con salvataggio/modifica/eliminazione ottimistici a `0ms`, chiusura immediata, anti-doppio clic e ripristino su errore su **Libri, Film e Serie TV**.
   - Voti amici: **solo stelle** (arrotondate alla mezza stella, mai numeri come `"4,2"`) su **Film, Serie TV, Puntate e Libri**.
   - Badge accanto a `"Recensioni & Citazioni"`: conta **solo** le letture/visioni registrate (per le serie: recensioni della serie), anche senza voto, **mai** le citazioni; nascosto a `0` su **Film, Serie TV e Libri**.
   - **Regola Globale Toast (Web & Mobile)**: vietati toast di successo o informazione su tutta l'app; restano solo errori/avvisi/conflitti offline (`warning`) e push foreground (`push`), con guardia automatica in `performanceRulesGuard.test.tsx`.
6. **Da riportare nel Blocco `8A` (Mobile)**:
   - Applicare le stesse regole UI anche alle viste Mobile di Libri, Film e Serie TV: amici solo stelle (senza numeri), badge `"Recensioni & Citazioni"` = solo letture/visioni registrate (mai citazioni), form recensione con date semplificate (`"Non ricordo il giorno"`), citazioni ottimistiche anti-doppio clic e zero toast di successo/info.
7. **Proposta per `v15.10.1` — Importazione Goodreads (`Private Notes`)** *(solo proposta nel piano, non implementata ora)*:
   - Poiché Vita non ha più un campo `private_notes` separato su `book_user_logs`, durante l'anteprima dell'importazione CSV da Goodreads nella `v15.10.1`:
     - di default la colonna Goodreads `"Private Notes"` viene **ignorata** (mostrando nel riepilogo quante righe CSV la contengono, così l'utente lo sa prima di importare);
     - in alternativa facoltativa (casella spenta di base) l'utente può scegliere di importarla nel campo recensione **forzando automaticamente la visibilità della riga a `"Solo io"` (`private`)** quando non è già presente una recensione pubblica, così nessuna nota privata può mai diventare visibile agli amici.

---

## 🔧 Aggiornamenti Blocco 7B-4 — Chiusura della Scheda Libro, Migrazione `n2c3d4e5f6a7` & Resilienza Server

1. **Arricchimento affidabile, copertine e auto-link saghe (fix Azkaban)**:
   - I suffissi editoriali (`. Ediz. a colori`, `(Enhanced Edition)`, `- romanzo`) vengono rimossi prima di cercare l'Opera su Apple Books, Open Library e Wikidata (`clean_title_for_external_lookup`), garantendo lo stesso risultato completo aggiungendo da ricerca, scheda, Saga, consigliati, Autore o a mano.
   - Open Library non genera più URL `/b/olid/{olid}-L.jpg?default=false` alla cieca senza `openlibrary_cover_id` confermato (evitando 404 salvati sul DB); `resolve_book_cover` + `BookDetailSidebar` + `BookSagaTab` provano le edizioni italiane di fallback e poi le altre edizioni valide.
   - Errori di rete, timeout o riavvii del server non bruciano più il throttle di 30 giorni (`status: "failed_retryable"` con backoff breve di 120s, mai tentativi continui in loop).
   - Auto-link saghe sorelle: se un'Opera in libreria corrisponde con certezza a un volume di una saga già riconosciuta per un altro libro in Vita, viene collegata automaticamente alla stessa saga.
2. **Saghe pulite**:
   - `"In uscita"` compare **solo** con una data futura certa e nessuna edizione già pubblicata; data mancante = nessuna etichetta.
   - Escluse in SPARQL tutte le traduzioni/edizioni (`FILTER NOT EXISTS { ?item wdt:P629 ?origWork }`), fanfiction, cofanetti e libri di contorno; in *Montalbano* i romanzi precedono in ordine di pubblicazione le raccolte di racconti; in *Cronache del ghiaccio e del fuoco* solo i 7 volumi principali (eventuali racconti solo con edizione italiana, dopo i principali).
3. **Migrazione `n2c3d4e5f6a7` (sopra `m1b2c3d4e5f6`) & `"Le mie edizioni"`**:
   - Cambia esclusivamente il vincolo di unicità del possesso dei Libri su `user_media_ownerships`: sostituisce `uq_user_book_ownership_format` con due indici parziali (`uq_user_book_ownership_edition` su `(user_id, book_work_id, owned_format, book_edition_id) WHERE book_edition_id IS NOT NULL` e `uq_user_book_ownership_no_edition` su `(user_id, book_work_id, owned_format) WHERE book_edition_id IS NULL`). Film invariati; downgrade bloccato se esistono più edizioni nello stesso formato che andrebbero perse.
   - `books_admin_merge_service` e `books_admin_revert_service` combinano i possessi per `(user_id, owned_format, book_edition_id)` preservando più edizioni di carta distinte; `detach_edition_ownerships_before_delete_sync` protegge il `SET NULL` se un'edizione viene eliminata.
   - Dal menu `⋮` si apre **`"Le mie edizioni"`**: elenco delle edizioni possedute con formato, editore, anno, copie modificabili, badge `"In lettura"` sull'edizione attiva, aggiunta da edizioni conosciute o `"La mia edizione non c'è"`.
4. **Riga `"Nuova recensione"` identica a Film e Serie TV & Data di inizio in `Lettura`**:
   - Unica riga di testata: Menu Edizione (possedute → in lettura → altre → `"Altra edizione"`, es. `"Carta · Salani · 1998"`, preselezionata quella in lettura o l'unica posseduta), `DatePicker` con oggi e `"✕"` (vuoto = sconosciuta), Privacy.
   - Rimossi `"Inizio (facoltativo)"`, `"Non ricordo il giorno"` e campo Anno dal form; una lettura salvata con solo anno mostra `"Anno YYYY"` e conserva l'anno se si modificano altri campi.
   - Data di inizio presa in automatico da `"Inizia a leggere"` o dalla prima sessione, modificabile solo nella tab `Lettura` (anche per letture passate con data completa).
   - **Note per `8A` (Mobile)**: riportare su Mobile Libri sia `"Le mie edizioni"` (multi-edizione posseduta) sia il selettore Edizione + DatePicker singolo nella recensione mobile.
5. **Resilienza `test.bat` e `"Riprova"` anti-caricamento infinito (Web & Mobile)**:
   - `test.bat` + `scripts/test_dev_ports.ps1` controllano porte `8014` e `5173` all'avvio (chiudendo vecchi server di Vita con i figli e avvisando senza toccare programmi esterni) e ripuliscono tutti i processi di Vita alla chiusura.
   - `PageLoadingState.tsx` integra il timeout massimo (`DEFAULT_QUERY_SLOW_TIMEOUT_MS = 7000 ms`) con `QueryLoadIssueBanner` + `"Riprova"` su **ogni pagina Web e Mobile** anche al primo caricamento (mantenendo la richiesta attiva in sottofondo per reti lente), e `AuthContext` applica timeout esplicito `15s` a login/register.

---

## 🔧 Aggiornamenti Blocco 7B-4-BIS & Piano Modifica Manuale Saghe Admin (Blocco 7C)

1. **Saghe solo con regole generali (zero eccezioni)**:
   - Rimosse tutte le eccezioni per singole saghe/libri (`_WIKIDATA_SAGA_IT_FALLBACK` per `Q12168238`, titoli specifici Montalbano in `_STORY_COLLECTION_TITLE_RE`, titoli specifici ASOIAF in `_EXCLUDED_TITLE_RE`).
   - Supporto multi-autore generale (`GROUP_CONCAT(DISTINCT ?authorLabel)` + `collect_core_saga_authors`), catene nome italiano generali (`labels.it > sitelinks.itwiki > aliases.it > labels.mul > labels.en`) e date future segnaposto (es. `2030-01-01` → `"In uscita"` senza mostrare una data finta).
2. **Auto-link saghe, cofanetti/fumetti, pagine sospette e spunta volume aperto**:
   - Cofanetti/trilogie/raccolte e adattamenti a fumetti vengono separati in gruppi dedicati (`:boxset` / `:adaptation`), declassati dopo i romanzi singoli nella ricerca e mai proposti per primi dal `+`; edizioni con numero di pagine fuori scala rispetto alle altre dello stesso gruppo vengono declassate nella proposta senza modificare né inventare i dati.
   - `extract_title_lookup_variants` estrae i titoli puliti anche con prefissi di collana (`<Saga> - 1. <Titolo>`, `<Saga>: <Titolo>`) per il collegamento automatico Wikidata; la regola "saga sorella" verifica sempre l'effettiva appartenenza all'elenco Wikidata della saga (mai per solo autore).
   - Corretto il bug in `book_saga_full_db.py` (codice irraggiungibile nel matching) e reso canonico l'elenco/copertine/spunte della Saga da qualunque volume lo si apra; il volume aperto riconosce sempre sé stesso anche con suffissi editoriali (`Ediz. a colori`, `illustrata`, sottotitoli, titolo originale).
   - `my_rating` su `/summary` allineato al criterio esatto dei Film (`AVG(rating) FILTER (WHERE rating > 0)`, senza il bug `NULLS FIRST`), con aggiornamento immediato a `0 GET` su salvataggio/rimozione.
3. **Piano per Blocco 7C — Correzione manuale di una saga da parte dell'Admin (SOLO PIANO, nessuno sviluppo ora)**:
   - **Operazioni previste (solo `require_superuser`)**:
     1. **Cambiare il nome della saga** (già salvabile in `book_sagas.name`, con aggiornamento `normalized_name`);
     2. **Nascondere un volume** errato o indesiderato proveniente da Wikidata (identificato per `wikidata_qid` o `work_id`);
     3. **Aggiungere un volume mancante** (collegando un'Opera esistente in `book_works` oppure aggiungendo una voce manuale con titolo/anno/posizione/autore per volumi non ancora nel catalogo);
     4. **Cambiare numero/posizione** (o togliere il numero) di un volume esistente.
   - **Serve spazio nel database? Sì, minimo e additivo**: oggi `book_sagas` memorizza solo `name`, `normalized_name`, `created_by_user_id` e `book_work_sagas` collega solo Opere già presenti nel DB (`work_id`). Manca uno spazio dove ricordare **quali QID Wikidata sono stati nascosti** o **quali volumi/posizioni manuali sovrascrivono Wikidata** in modo persistente (sopravvivendo a riavvii, cache scadute e backup/ripristino).
   - **Soluzione più semplice proposta (1 sola colonna additiva, zero nuove tabelle)**:
     - Una piccola migrazione additiva su `book_sagas`: **`admin_overrides_json TEXT NULL`** (oppure `JSONB NULL` su PG17, compatibile al 100% con backup `.json.gz`, ripristino e rollback `v15.9.20`), con struttura compatta validata via Pydantic:
       ```json
       {
         "wikidata_qid": "Q12345",
         "hidden_qids": ["Q99999"],
         "position_overrides": { "Q11111": "2", "work:42": "3" },
         "added_volumes": [
           { "key": "manual:1", "work_id": 42, "title": "Titolo", "position": "4", "published_year": 2024 }
         ]
       }
       ```
     - **Perché è la soluzione più semplice e pulita**:
       - Nessuna nuova tabella, nessuna FK complessa da ordinare nei ripristini backup, 100% additiva e ignorata da `v15.9.20`;
       - `book_sagas.name` gestisce già il cambio nome;
       - `book_saga_full_service.py` applica le correzioni dell'Admin come ultimo passo deterministico dopo il merge DB + Wikidata (`hidden_qids` filtra i volumi nascosti, `position_overrides` sovrascrive i numeri, `added_volumes` aggiunge i volumi mancanti) con **0 query SQL aggiuntive** (`book_sagas` è già caricata!).
     - *Nota per `8A` (Mobile)*: la vista Saga mobile erediterà automaticamente le correzioni Admin perché legge lo stesso endpoint `/trackers/books/sagas/full`.
4. **Nota per `8A` (Mobile)**: riportare su Mobile Libri la stessa logica per boxset/fumetti/pagine sospette nella ricerca, riconoscimento volume aperto in Saga e criterio medio `my_rating` dei Film.

---

## 🔧 Aggiornamenti Blocco 7C — Statistiche, Calendario, Obiettivi, Migrazione `p3d4e5f6a7b8` & Admin Libri (Web Desktop + Backend)

1. **Parità Griglia Libri con Film e Serie TV (Parte 0)**:
   - Rimossi stellina voto (`★`), barra di avanzamento e testo di progresso dalle schede nella griglia libreria (`BookCatalogSections.tsx`): né Film né Serie TV mostrano voto o barra di avanzamento sulle copertine della griglia Desktop. Rimossi i prop morti (`topBadges`, `progressMetaLabel`, `progressPercent`) da `TrackerCard.tsx` e l'helper inutilizzato `formatBookStarsFromRating`.
   - Riconfermato il benchmark PG17 `/summary` con 500 libri dopo la modifica `my_rating`: `4` query SQL, `88,1 ms` totali (`16,9 KB` GZip).
2. **Statistiche, Calendario e Obiettivi (`BookStatsModal`)**:
   - Riabilitato il pulsante Statistiche nella testata Libri (`hideStatsButton={false}`) e allineato il clic sulla barra dell'obiettivo ai Film (quando impostato alterna frazione ↔ percentuale; se non impostato apre la finestra Obiettivo).
   - `BookStatsModal` riusa `MediaStatsModalShell`, `useStatsPeriodState`, le 5 schede (`Generale`, `Voti`, `Abitudini`, `Rilettura`, `Calendario`) e i grafici condivisi (`StatsKpiCard`, `HorizontalBarList`, `MonthlyTrendBarChart`, `RatingDistributionChart`, `WeekdayBarChart`, `CalendarMonthView`, `CalendarDayDetailModal`).
   - Zero calcoli sul browser: tutti i numeri provengono dal backend Blocco 5 (`/trackers/books/stats/full` caricato solo all'apertura del modale, `/trackers/books/calendar` caricato solo all'apertura della scheda `Calendario`). Spiegazioni compatte dentro icone `ⓘ`. Clic su un libro nel dettaglio giorno apre `BookDetailModal`.
3. **Migrazione Additiva `p3d4e5f6a7b8` (sopra `n2c3d4e5f6a7`)**:
   - Aggiunge 3 colonne JSON nullable: `book_sagas.admin_overrides`, `book_works.admin_locked_fields` e `book_editions.admin_locked_fields`.
   - Downgrade protetto: si ferma con errore esplicito se esistono correzioni Admin che andrebbero perse. Compatibile con backup `.json.gz`, ripristino e rollback `v15.9.20`.
   - `book_enrichment_service.py` rispetta sempre `admin_locked_fields` (anche se un campo è stato svuotato manualmente dall'Admin).
4. **Admin Libri (`require_superuser`, `403` lato server per non-Admin)**:
   - Nuova scheda `Libri` dentro `AdminPage.tsx` (con badge conteggio proposte pendenti) articolata in 4 sotto-schede: `Catalogo` (ricerca, elenco paginato a cursore, modifica Opera/Edizione con blocco campi, controllo `409 ISBN_CONFLICT` con proposta di unione e avviso impatti su pagine/formato), `Possibili doppioni` (proposte affiancate con scelta destinazione, unione manuale, separazione edizione e registro unioni con `Annulla` + anteprima conteggi), `Saghe` (rinomina, nascondi/ripristina volume, aggiungi volume da catalogo o manuale, modifica numero, unisci due saghe, collega/scollega Opera, riattiva auto-link — applicato subito a tutti gli utenti) e `Fonti esterne` (pulisci/aggiorna trama o copertina di una fonte con anteprima conteggi).
   - Voce `"Correggi dati"` nel menu `⋮` della scheda libro (`BookDetailModal`), visibile esclusivamente ai SuperUser.
   - Privacy garantita lato server: nessun username, recensione, citazione, nota privata o lista privata altrui è mai esposto negli endpoint Admin Libri (solo conteggi numerici).
5. **Note per `8A` / `8B` (Mobile)**:
   - Il pannello **Admin Libri** resta **solo Desktop**, coerentemente con l'intera `AdminPage.tsx` di Vita; le correzioni Admin su Opere, Edizioni e Saghe si riflettono automaticamente anche su Mobile.
   - **Statistiche e Obiettivi su Mobile (`8B`)** dovranno seguire esattamente la versione definitiva dei **Blocchi 7C-BIS + 7C-TER** qui sotto (obiettivi predefiniti `24` libri e `7.200` pagine senza selettore di modalità, barra che alterna libri ↔ pagine in numeri assoluti, numeri `>= 10.000` in formato compatto per difetto `"10,2K"` con intero nel tooltip e nei campi di modifica tramite `formatCompactCount`, **6 schede** allineate a Serie TV/Film senza icone `ⓘ`: `Generale`, `Voti`, `Abitudini` con obiettivo nella testata di `Andamento Mensile` sincronizzato con l'anno delle frecce, **`Autori e saghe`** caricata on-demand con `"I tuoi autori"` e `"Le tue saghe"` `In corso / Completate`, `Rilettura` e `Calendario`; periodo che trasforma `Velocità di lettura` in `"media del periodo"` su giorni trascorsi mai futuri, `Proiezioni future` sempre allineata alla stessa velocità e `Giorni consecutivi` in `"migliore nel periodo"` senza `"In corso"`).

---

## 🔧 Aggiornamenti Blocco 7C-BIS — Obiettivi Predefiniti 24/7200 & Statistiche Libri Allineate 1:1 a Serie TV e Film

1. **Obiettivi annuali (zero migrazioni DB)**:
   - Predefiniti per tutti: **`24` libri** e **`7.200` pagine** (stesso meccanismo con fallback per anno `<= target_year` di Film e Serie TV su `user_yearly_goals`). Chi ha già salvato uno o entrambi gli obiettivi li conserva; l'altro usa il predefinito.
   - Rimossa la scelta di modalità `libri / pagine / entrambi`: esistono sempre entrambi.
   - Barra nella pagina Libri: il clic alterna **`X / Y libri`** ↔ **`X / Y pagine`** sempre in numeri assoluti (mai percentuale). Film e Serie TV invariati.
2. **Statistiche Libri (`5` query SQL Core fisse `O(1)`, split di `book_stats_service.py` sotto 400 righe, rimosse tutte le icone `ⓘ`)**:
   - **Generale**: 4 riquadri (`Velocità di lettura` 30g con denominatore `[7..30]` sulla distribuzione approvata, `Completamento`, `Proiezioni future` escludendo pausa/abbandonati/audiolibri con fallback media utente o `300`, `Binge record` solo sessioni reali + letture iniziate e finite lo stesso giorno); sotto a sinistra le due barre `Negli ultimi 30 giorni` / `Negli ultimi 365 giorni` (`X libri | X pagine`), a destra `Il Cimitero dei Libri` (`Abbandonati / In pausa`, clic apre la scheda).
   - **Voti**: rimossi `Voto Medio` e `Libro Più Votato`; layout identico a Film e Serie TV (`Il Profilo del Critico`, `Hall of Fame Top 10`, `Top 5 Generi`).
   - **Abitudini**: Riga 1 `Ultimi 7 Giorni` (`Media per Giorno` nel periodo) con selettore `Pagine / Ascolto` + `Andamento Mensile`; Riga 2 `Obiettivo pagine annuale` e `Obiettivo libri annuale` modificabili inline (aggiornano subito anche la barra della pagina); Riga 3 `I Tuoi Generi Preferiti (Top 5)` (`In lista / Completati`), `Giorni consecutivi` (nasconde la nota se in corso == record) + `Media pagine per libro`, `Top Formato`.
   - **Rilettura**: `Comfort Zone` senza selettore, `Il Test del Tempo` (riletture con voto ordinate dal voto medio più basso in su, max 5, identico a Serie TV), `Esplorazione vs Nostalgia`.
   - **Calendario**: invariato.
3. **Pulizia server**: rimossi da `BookFullStatsResponse` i dati non più mostrati né usati altrove (`by_hour`, `top_authors`, `language_distribution`, `highlights`, note multi-conteggio), eliminando anche la 5ª query SQL (`hour_buckets` → da `6` a `5` query `O(1)`).

---

## 🔧 Aggiornamenti Blocco 7C-TER — Ritocchi Statistiche, Numeri Compatti `10,2K`, Scheda "Autori e saghe" & Ottimizzazione `full-stats`

1. **Obiettivi nella testata di `Andamento Mensile` (come Serie TV)**:
   - Rimosse le due card separate `Obiettivo pagine annuale` e `Obiettivo libri annuale` (`BookHabitsGoalCards.tsx` eliminato).
   - Inserito `"Obiettivo annuale: X / Y libri · A / B pagine"` direttamente nella testata di `Andamento Mensile` (`BookHabitsMonthlyGoalInline.tsx`), modificabile inline con numeri interi e sincronizzato con l'anno selezionato dalle frecce `< >`.
2. **Coerenza filtro Periodo**:
   - `Velocità di lettura`: in `Generale` resta la media ultimi 30g; con periodo scelto diventa la media del periodo (`"MEDIA DEL PERIODO"`) dividendo per i soli giorni già trascorsi nel periodo (mai giorni futuri, compresi i giorni vuoti), usando solo la distribuzione approvata (stato vuoto senza dati).
   - `Proiezioni future`: usa sempre la stessa velocità mostrata nel riquadro accanto.
   - `Giorni consecutivi`: con periodo scelto mostra la serie migliore strettamente dentro quel periodo (`"MIGLIORE NEL PERIODO"`, senza `"In corso"`).
3. **Numeri grandi (`frontend/src/utils/numberFormatUtils.ts` → `formatCompactCount`)**:
   - Funzione comune riutilizzabile in futuro anche da Film e Serie TV: fino a `9.999` intero con punto (`7.200`, `9.999`); da `10.000` in su compatto con virgola e max 1 decimale **sempre arrotondato per difetto** (`10K`, `10,2K`, `125K`), con numero intero completo nel tooltip e nei campi di modifica.
4. **Nuova scheda `"Autori e saghe"` (`GET /trackers/books/stats/authors-sagas`, zero chiamate esterne, zero migrazioni, 7 SELECT fisse `O(1)`)**:
   - Posizionata tra `Abitudini` e `Rilettura`, caricata **solo aprendo la scheda** (`enabled: activeTab === 'authors_sagas'`, esclusa da IndexedDB).
   - Sinistra **`"I tuoi autori"`**: Top 10 per libri diversi finiti (riletture escluse, multi-autore conta per ognuno, dedup con `book_author_identity`, tie-break lettura più recente, foto solo da `external_service_cache` verificata altrimenti iniziali, clic → `PersonDetailModal`).
   - Destra **`"Le tue saghe"`** (`In corso / Completate`): riusa `_build_full_saga_from_wikidata`, `build_db_only_saga_item` e `apply_admin_saga_overrides` dalla sola cache/DB; totale non affidabile mostra solo `"N letti"` senza barra né percentuale; ordinamento per lettura più recente; filtro periodo seleziona le saghe con un volume finito nel periodo mantenendo l'avanzamento totale; clic → `BookDetailModal` sull'ultimo volume letto aperto direttamente sul tab `Saga`.
   - **Mobile (`8B`)**: dovrà replicare la scheda `"Autori e saghe"`, i ritocchi di periodo/obiettivi e `formatCompactCount`.
5. **Ottimizzazione `full-stats` (500 libri / 5.000 sessioni)**:
   - Unificati i passaggi ripetuti sulle sessioni in un singolo ciclo in `book_stats_service.py`, aggiunti `slots=True` + `is_audiobook` precalcolato in `book_stats_queries.py` e risoluzione lazy di `authors`/`cover_url` sui soli Top 10 votati.

---

## 🔧 Aggiornamenti Blocco 7C-QUATER — Riquadro Saghe Unico Film & Libri, Regola Unica Totali Saghe & Foto Autori in Sottofondo

1. **Riquadro Saghe Unico Condiviso (`MediaSagasStatsCard.tsx`)**:
   - Un solo componente condiviso usato da Statistiche Film (tramite l'adattatore `FranchiseTrackerList.tsx`, con calcoli e ordinamenti Film 100% invariati) e Statistiche Libri (`BookAuthorsSagasStatsView.tsx`): titolo `"Le tue saghe"`, icona `🪐`, sottotitolo `"Saghe e collezioni che stai seguendo"`, selettore `"Completate N / Da finire N"` (apertura su `"Da finire"`, nessun numero accanto al titolo), righe con stessa altezza/copertina/etichetta `"3/4"` (o `"N letti"` senza barra se totale non affidabile), barra sfumata `from-blue-500 to-indigo-600` (o verde completata), scorrimento interno e stato vuoto.
   - Differenza ammessa: nei Libri resta `"Prossimo: #2 · titolo"`; nei Film non viene aggiunta perché `GET /trackers/movies/collections-summary` invia solo `part_ids` e `poster_path` (senza i titoli dei film non visti fuori libreria).
   - `"I tuoi autori"` allineato allo stesso stile di card, testata con sottotitolo breve, riga, badge pill blu e barra sfumata.
   - **Mobile (`8B`)**: `MobileMovieStatsOverviewSection.tsx` usa già `"Le tue saghe"` / `"Saghe e collezioni che stai seguendo"` su `FranchiseTrackerList` (`MediaSagasStatsCard`); nel Blocco **8B**, anche le Statistiche Libri Mobile dovranno usare lo stesso identico stile di `MediaSagasStatsCard` e `"I tuoi autori"`.
2. **Unica regola server per il totale saghe & fix `"2 letti"` (zero eccezioni per singole saghe)**:
   - `compute_saga_main_progress` in `book_saga_full_rules.py` è l'unica regola server condivisa tra scheda Libro (`/sagas/full`) e Statistiche (`/stats/authors-sagas`).
   - `book_saga_auto_link_service.py` salva e valorizza `book_sagas.external_saga_key = "wikidata:{qid}"` (pre-scaldando anche la cache 30gg dei volumi), `book_saga_full_service.py` esegue il backfill quando assente e `book_stats_authors_sagas_service.py` risolve eventuali saghe già in DB prive di `external_saga_key` dai suggerimenti Wikidata in `external_service_cache` nella stessa query SQL (`7` SELECT fisse, `0` chiamate HTTP).
3. **Foto autori in sottofondo (`book_author_photo_warm_service.py`)**:
   - Recupero non bloccante (zero migrazioni, `Semaphore(1)`, single-flight, cache 14gg nel namespace dedicato `book_author_photo_profile_v1` letto insieme a `book_author_profile` nella stessa 1 SELECT) usando solo `fetch_wikidata_and_wikipedia_author` e salvando la foto **solo** con `identity_certain=True`.
   - Parte su aggiunta libro (`schedule_book_work_enrichment`), su completamento lettura (`POST /{work_id}/read-complete`) e con passaggio graduale limitato per gli autori già in libreria (`GET /summary`, max 2 autori mancanti, cooldown 10 min/utente). **Mai** chiamate esterne durante `GET /stats/authors-sagas`.
