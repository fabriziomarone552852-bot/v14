# 📚 Piano `v15.10.0` (Rev. 2) — Modulo Libri (`Opera + Edizioni`, Prestazioni `O(1)`, Ricerca Ibrida & Parità Web/Mobile)

> [!IMPORTANT]
> **Stato del Piano, Dati Confermati & Invarianti Intoccabili**
> - **Stato**: Rev. 2 aggiornata con tutte le correzioni `A–I` (**solo piano e backlog, nessun codice o migrazione toccati**).
> - **Dati confermati in sola lettura (`v15.9.20` chiusa)**:
>   - Nel tag pubblicato **`v15.9.20`** (commit `cbe3a291`), [`featureFlags.ts`](file:///c:/Users/Fabrizio/Desktop/app/smart/v14/frontend/src/config/featureFlags.ts) aveva **`ENABLE_BOOKS_TRACKER = false`**.
>   - **Produzione `family-smart`** (`SQL_ASCII`): `book_catalog = 0`, `user_book_tracking = 0`, `book_user_logs = 0`, `book_reading_sessions = 0`, `tracker_book_quotes = 0`, `media_list_items (book) = 0`, `tracker_review_tags (book) = 0` (`0` righe per tutti gli utenti).
>   - **Test `test-smart`** (`vita_test`, `SHOW server_encoding = SQL_ASCII`): `book_catalog = 0`, `user_book_tracking = 0`, `book_user_logs = 0`, `book_reading_sessions = 0`, `tracker_book_quotes = 0`, `media_list_items (book) = 0`, `tracker_review_tags (book) = 0` (`0` righe).
> - **Flusso su `main` a blocchi piccoli** ([`AGENTS.md`](file:///c:/Users/Fabrizio/Desktop/app/smart/v14/AGENTS.md) §5.3): lavoro solo nella cartella principale su `main` (niente `git worktree`), diviso in **15 blocchi piccoli** (`1`, `2A`, `2B`, `3`, `4A`, `4B`, `4C`, `5`, `6`, `7A`, `7B`, `7C`, `8A`, `8B`, `9`). Alla fine di ogni blocco: test automatici verdi → report breve in italiano semplice → elenco file → messaggio di commit suggerito → **STOP** in attesa del tuo commit da VS Code.
> - **Sezione spenta fino al Blocco 9 + anteprima solo-sviluppo blindata**: il Blocco 1 riporta subito il flag di rilascio a `false` (annullando l'accensione di `1f77e4f7`) e introduce un interruttore **solo per `vite dev` locale** (`import.meta.env.DEV && import.meta.env.VITE_DEV_PREVIEW_BOOKS === 'true'`), eliminato staticamente a compile-time da tutte le build di pubblicazione (`vite build` / `vite build --mode mobile` / Docker) e presidiato da test automatici, così puoi provare le schermate dal PC su `test-smart` già dai Blocchi `7A–8B` senza emulatore Android.
> - **Invarianti intoccabili**: `user_series_progress`, `user_series_progress_dirty`, gli 8 trigger Serie TV, `series_progress_mismatch_log`, `series_progress_check_runs` e i criteri di promozione `shadow → table` non vengono mai toccati. `SECRET_KEY` resta immutabile; `GOOGLE_BOOKS_API_KEY` e `BIG_BOOK_API_KEY` vivono solo in `.env` / `/opt/vita/.env` (`chmod 600`), mai in chat, log o Git.

---

## 1. Schema Finale delle Tabelle, Migrazione Semplificata & Regole `SQL_ASCII`

### 1.1 Modello Relazionale (`Opera` Condivisa + `Edizioni` Concrete)

```mermaid
erDiagram
    BOOK_WORKS ||--o{ BOOK_EDITIONS : "1:N edizioni"
    BOOK_WORKS ||--o{ USER_BOOK_TRACKING : "tracking per utente"
    BOOK_EDITIONS |o--o{ USER_BOOK_TRACKING : "edizione corrente"
    BOOK_WORKS ||--o{ BOOK_USER_LOGS : "letture / riletture / recensioni"
    BOOK_EDITIONS |o--o{ BOOK_USER_LOGS : "edizione letta"
    BOOK_WORKS ||--o{ BOOK_READING_SESSIONS : "sessioni giornaliere"
    BOOK_EDITIONS |o--o{ BOOK_READING_SESSIONS : "snapshot edizione"
    BOOK_USER_LOGS |o--o{ BOOK_READING_SESSIONS : "ciclo completato"
    BOOK_WORKS ||--o{ TRACKER_BOOK_QUOTES : "citazioni"
    BOOK_WORKS ||--o{ BOOK_WORK_SAGAS : "0..N saghe"
    BOOK_SAGAS ||--o{ BOOK_WORK_SAGAS : "volumi (pos. 1.5)"
    BOOK_WORKS ||--o{ USER_MEDIA_OWNERSHIPS : "Ce l'ho per formato"
```

- **Tre formati operativi ovunque in app**: **`Carta`** (`'paper'`), **`eBook`** (`'ebook'`), **`Audiolibro`** (`'audiobook'`). Il dettaglio di rilegatura (*Brossura* `'paperback'` / *Copertina rigida* `'hardcover'`) vive **solo** come campo facoltativo `binding_detail` sulla scheda Edizione.
- **Nessun ciclo Foreign Key tra tabelle diverse**: `book_works` non ha alcuna FK verso `book_editions` (solo la self-FK `merged_into_work_id -> book_works.id`, già supportata in 2 passaggi da `backup_restore.py`). Tutte le FK verso `users(id)` sono `ON DELETE CASCADE` (dati personali dell'utente) oppure `ON DELETE SET NULL` (riferimenti autore/audit sul catalogo condiviso: **zero `RESTRICT`**).

### 1.2 Schema Finale Completo delle Nuove Tabelle (`CREATE TABLE IF NOT EXISTS`)

1. **`book_works` (L'Opera astratta — 1 riga per libro)**
   - `id` (`SERIAL PRIMARY KEY`)
   - `canonical_title` (`VARCHAR(300) NOT NULL`), `subtitle` (`VARCHAR(300) NULL`), `original_title` (`VARCHAR(300) NULL`)
   - `normalized_title` (`VARCHAR(300) NOT NULL`, indicizzato — normalizzato in Python)
   - `authors` (`JSON NOT NULL DEFAULT '[]'`), `authors_text` (`VARCHAR(500) NULL`), `primary_author_norm` (`VARCHAR(200) NULL`, indicizzato — normalizzato in Python)
   - `overview` (`TEXT NULL` — letta solo nel dettaglio on-demand, mai in `/summary`)
   - `genres` (`VARCHAR(255) NULL`), `first_published_year` (`INTEGER NULL`)
   - `italy_release_date` (`DATE NULL`, indicizzata — **modificabile solo da Admin**)
   - `default_cover_url` (`VARCHAR(500) NULL` — solo URL testuale), `average_rating` (`FLOAT NULL`)
   - `openlibrary_work_id` (`VARCHAR(64) NULL` — `UNIQUE` parziale `WHERE openlibrary_work_id IS NOT NULL`)
   - `big_book_id` (`INTEGER NULL`, indicizzato — **unico dato Big Book conservabile per i ToS**; nessun risultato/lista simili viene mai salvato)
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
   - `cover_url` (`VARCHAR(500) NULL`)
   - `source` (`VARCHAR(32) NOT NULL` — `'apple_books'`, `'google_books'`, `'open_library'`, `'manual'`, `'goodreads_import'`, `'storygraph_import'`)
   - `source_url` (`VARCHAR(500) NULL` — link diretto alla pagina Google Books / Apple Books / Open Library per attribuzione)
   - `apple_track_id` (`VARCHAR(64) NULL`), `google_books_id` (`VARCHAR(64) NULL`), `openlibrary_edition_key` (`VARCHAR(64) NULL`)
   - `goodreads_book_id` (`VARCHAR(64) NULL`), `storygraph_book_uid` (`VARCHAR(64) NULL`)
   - `is_default_italian` (`BOOLEAN NOT NULL DEFAULT FALSE`)
   - `created_by_user_id` (`INTEGER NULL REFERENCES users(id) ON DELETE SET NULL`), `created_at` (`TIMESTAMPTZ NOT NULL`), `updated_at` (`TIMESTAMPTZ NULL`)
   - **Indici `UNIQUE` parziali anti-doppioni concorrenti**:
     - `uq_book_editions_isbn_13 ON book_editions (isbn_13) WHERE isbn_13 IS NOT NULL`
     - `uq_book_editions_google_books_id ON book_editions (google_books_id) WHERE google_books_id IS NOT NULL`
     - `uq_book_editions_apple_track_id ON book_editions (apple_track_id) WHERE apple_track_id IS NOT NULL`
     - `uq_book_editions_openlibrary_key ON book_editions (openlibrary_edition_key) WHERE openlibrary_edition_key IS NOT NULL`
     - `uq_book_editions_goodreads_id ON book_editions (goodreads_book_id) WHERE goodreads_book_id IS NOT NULL`
     - `uq_book_editions_storygraph_uid ON book_editions (storygraph_book_uid) WHERE storygraph_book_uid IS NOT NULL`

3. **`book_sagas` & `book_work_sagas` (Saghe N:M, numeri intermedi `1.5`, più saghe per libro)**
   - `book_sagas`:
     - `id` (`SERIAL PRIMARY KEY`), `name` (`VARCHAR(255) NOT NULL`), `normalized_name` (`VARCHAR(255) NOT NULL UNIQUE` — normalizzato in Python)
     - `description` (`TEXT NULL`), `total_planned_volumes` (`INTEGER NULL`)
     - `source` (`VARCHAR(32) NOT NULL DEFAULT 'manual'`), `external_saga_key` (`VARCHAR(120) NULL`)
     - `created_by_user_id` (`INTEGER NULL REFERENCES users(id) ON DELETE SET NULL`), `created_at` (`TIMESTAMPTZ NOT NULL`), `updated_at` (`TIMESTAMPTZ NULL`)
   - `book_work_sagas`:
     - `id` (`SERIAL PRIMARY KEY`)
     - `saga_id` (`INTEGER NOT NULL REFERENCES book_sagas(id) ON DELETE CASCADE`)
     - `work_id` (`INTEGER NOT NULL REFERENCES book_works(id) ON DELETE CASCADE`)
     - `position` (`NUMERIC(6,2) NULL` — es. `1.00`, `1.50`, `2.00`), `position_label` (`VARCHAR(32) NULL`)
     - `created_by_user_id` (`INTEGER NULL REFERENCES users(id) ON DELETE SET NULL`), `created_at` (`TIMESTAMPTZ NOT NULL`)
     - `UNIQUE (saga_id, work_id)` + indice `(saga_id, position, work_id)`

4. **`user_media_ownerships` ("Ce l'ho" con formato, predisposto per Film e Prestiti `TRACKERS-051`)**
   - `id` (`SERIAL PRIMARY KEY`)
   - `user_id` (`INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE`, indicizzato)
   - `media_type` (`VARCHAR(20) NOT NULL` — `'book'` in `v15.10.0`; pronto per `'movie'`)
   - `book_work_id` (`INTEGER NULL REFERENCES book_works(id) ON DELETE CASCADE`, indicizzato)
   - `book_edition_id` (`INTEGER NULL REFERENCES book_editions(id) ON DELETE SET NULL`)
   - `movie_tmdb_id` (`INTEGER NULL REFERENCES tmdb_movies(tmdb_id) ON DELETE CASCADE`, indicizzato)
   - `owned_format` (`VARCHAR(30) NOT NULL` — `'paper'`, `'ebook'`, `'audiobook'` per i Libri)
   - `copies_count` (`INTEGER NOT NULL DEFAULT 1`)
   - `location_label` (`VARCHAR(120) NULL`), `loaned_to` (`VARCHAR(120) NULL`), `loaned_at` (`DATE NULL`), `loan_notes` (`TEXT NULL`)
   - `obtained_at` (`TIMESTAMPTZ NOT NULL DEFAULT NOW()`), `created_at` (`TIMESTAMPTZ NOT NULL DEFAULT NOW()`)
   - Indice univoco parziale `uq_user_book_ownership_format ON user_media_ownerships (user_id, book_work_id, owned_format) WHERE media_type = 'book' AND book_work_id IS NOT NULL`

5. **`book_work_merge_proposals` & `book_work_merge_ledger` (Proposte e Unioni/Separazioni Reversibili solo Admin)**
   - `book_work_merge_proposals`:
     - `id` (`SERIAL PRIMARY KEY`)
     - `left_work_id` (`INTEGER NOT NULL REFERENCES book_works(id) ON DELETE CASCADE`)
     - `right_work_id` (`INTEGER NOT NULL REFERENCES book_works(id) ON DELETE CASCADE`)
     - `match_reason` (`VARCHAR(64) NOT NULL` — es. `'user_declined_same_title_author'`)
     - `status` (`VARCHAR(20) NOT NULL DEFAULT 'pending'` — `'pending'`, `'approved'`, `'dismissed'`)
     - `resolved_by_user_id` (`INTEGER NULL REFERENCES users(id) ON DELETE SET NULL`), `resolved_at` (`TIMESTAMPTZ NULL`), `created_at` (`TIMESTAMPTZ NOT NULL`)
     - `UNIQUE (left_work_id, right_work_id)` + `CHECK (left_work_id < right_work_id)`
   - `book_work_merge_ledger`:
     - `id` (`SERIAL PRIMARY KEY`)
     - `operation_type` (`VARCHAR(20) NOT NULL` — `'merge_works'` | `'split_edition'`)
     - `target_work_id` (`INTEGER NOT NULL REFERENCES book_works(id) ON DELETE CASCADE`)
     - `source_work_id` (`INTEGER NULL REFERENCES book_works(id) ON DELETE SET NULL`)
     - `affected_edition_ids` (`JSON NOT NULL`)
     - `reversal_snapshot` (`JSON NOT NULL` — **contiene esclusivamente ID interi e stati tecnici numerici minimi**, **zero testi personali** e **mai restituito dalle API**)
     - `performed_by_user_id` (`INTEGER NULL REFERENCES users(id) ON DELETE SET NULL` — **nullable con `SET NULL`**, non blocca mai l'eliminazione di un account)
     - `performed_at` (`TIMESTAMPTZ NOT NULL DEFAULT NOW()`)
     - `reverted_at` (`TIMESTAMPTZ NULL`), `reverted_by_user_id` (`INTEGER NULL REFERENCES users(id) ON DELETE SET NULL`)

### 1.3 Schema Finale delle Tabelle Esistenti (Colonne Preesistenti + Nuove Colonne Additive)

- **`user_book_tracking`** *(conserva `book_id` reso `NULLABLE`, `custom_title` e `custom_authors` inutilizzati)*:
  - *Chiavi & Stato*: `id` (PK), `user_id` (`FK users CASCADE`), `work_id` (`FK book_works CASCADE`, `UNIQUE (user_id, work_id)`), `edition_id` (`FK book_editions SET NULL`), `book_id` (`NULLABLE`), `status` (`'to_read' | 'reading' | 'read' | 'on_hold' | 'dropped'`), `preferred_format` (`'paper' | 'ebook' | 'audiobook'`), `is_rereading` (`BOOLEAN`).
  - *Valore originale del progresso & Override personali*:
    - `progress_unit` (`VARCHAR(16) NOT NULL DEFAULT 'pages'` — `'pages' | 'percent' | 'minutes'`)
    - `current_page` (`INTEGER NOT NULL DEFAULT 0`)
    - `progress_percent` (`FLOAT NOT NULL DEFAULT 0.0` — conserva il valore `%` esatto inserito o la `%` calcolata `0..100`)
    - `current_minutes` (`INTEGER NOT NULL DEFAULT 0` — minuti originali per audiolibri)
    - `total_pages_override` (`INTEGER NULL`), `total_minutes_override` (`INTEGER NULL`)
    - `personal_italy_release_date` (`DATE NULL` — override personale dell'utente)
  - *Tratti per cambio edizione a metà lettura (UNA sola architettura a tratti)*:
    - `current_segment_number` (`INTEGER NOT NULL DEFAULT 1`)
    - `segment_start_page` (`INTEGER NOT NULL DEFAULT 0`)
    - `segment_start_minutes` (`INTEGER NOT NULL DEFAULT 0`)
    - `prior_segments_unlogged_pages` (`INTEGER NOT NULL DEFAULT 0`)
    - `prior_segments_unlogged_audio_minutes` (`INTEGER NOT NULL DEFAULT 0`)
  - *Date ciclo & Abbandono*:
    - `started_at` (`TIMESTAMPTZ NULL`), `started_rome_date` (`DATE NULL`)
    - `dropped_rome_date` (`DATE NULL`), `dropped_unlogged_pages` (`INTEGER NOT NULL DEFAULT 0`)
    - `obtained_at` (`TIMESTAMPTZ NULL` — sincronizzato con `MAX(user_media_ownerships.obtained_at)`), `custom_poster_path`, `custom_backdrop_path`, `added_at`, `updated_at`.

- **`book_user_logs`** *(diario letture, riletture e recensioni)*:
  - `id` (PK), `user_id` (`FK users CASCADE`), `work_id` (`FK book_works CASCADE`, indicizzato), `edition_id` (`FK book_editions SET NULL`), `book_id` (`NULLABLE`)
  - `reading_format` (`VARCHAR(30) NULL` — `'paper' | 'ebook' | 'audiobook'`)
  - `rating` (`FLOAT NULL` — `1..10`, mezze stelle `0.5..5.0★`), `review_visibility` (`'private' | 'friends_only' | 'group' | 'public'`)
  - `notes` (`TEXT NULL` — testo recensione), **`private_notes` (`TEXT NULL` — note sempre e solo del proprietario, MAI inviate ad amici o Admin)**
  - `started_at` (`TIMESTAMPTZ NULL`), `started_rome_date` (`DATE NULL`)
  - `finished_at` (`TIMESTAMPTZ NULL`), `finished_date_precision` (`VARCHAR(16) NOT NULL DEFAULT 'day'` — `'day' | 'year' | 'unknown'`), `finished_rome_date` (`DATE NULL`, indicizzato), `finished_year` (`INTEGER NULL`, indicizzato)
  - `has_reading_sessions` (`BOOLEAN NOT NULL DEFAULT FALSE`)
  - `residual_pages` (`INTEGER NOT NULL DEFAULT 0`), `residual_audio_minutes` (`INTEGER NOT NULL DEFAULT 0`)
  - `raw_imported_rating` (`NUMERIC(4,2) NULL`), `import_source` (`VARCHAR(32) NULL`), `import_external_key` (`VARCHAR(120) NULL`, indicizzato per `v15.10.1`)
  - `created_at`, `updated_at`.

- **`book_reading_sessions`** *(sessioni giornaliere con conservazione valore originale e tratto)*:
  - `id` (PK), `user_id` (`FK users CASCADE`), `work_id` (`FK book_works CASCADE`, indicizzato), `edition_id` (`FK book_editions SET NULL` — snapshot immutabile), `reading_log_id` (`FK book_user_logs SET NULL`, indicizzato), `book_id` (`NULLABLE`)
  - `segment_number` (`INTEGER NOT NULL DEFAULT 1` — tratto di edizione in cui è avvenuta la sessione)
  - `reading_format` (`VARCHAR(20) NOT NULL DEFAULT 'paper'` — `'paper' | 'ebook' | 'audiobook'`)
  - `input_unit` (`VARCHAR(16) NOT NULL DEFAULT 'pages'` — `'pages' | 'percent' | 'minutes'`)
  - `from_page` (`INTEGER NULL`), `to_page` (`INTEGER NULL`), `pages_read` (`INTEGER NOT NULL DEFAULT 0`)
  - `from_percent` (`FLOAT NULL`), `to_percent` (`FLOAT NULL`), `percent_delta` (`FLOAT NULL`)
  - `from_minutes` (`INTEGER NULL`), `to_minutes` (`INTEGER NULL`), `audio_minutes_delta` (`INTEGER NOT NULL DEFAULT 0`), `duration_minutes` (`INTEGER NULL` — durata facoltativa sessione)
  - `session_date` (`TIMESTAMPTZ NOT NULL`), `session_rome_date` (`DATE NOT NULL`, indicizzato con `user_id`), `session_rome_hour` (`SMALLINT NULL`)
  - `note` (`TEXT NULL`), `created_at`.

- **`tracker_book_quotes`** & **`media_list_items`**:
  - `tracker_book_quotes`: aggiunto `work_id` (`FK book_works CASCADE`, indicizzato), `book_id` reso `NULLABLE`.
  - `media_list_items`: aggiunto `book_work_id` (`FK book_works CASCADE`, indicizzato) + indice univoco parziale `uq_media_list_items_list_book_work ON media_list_items (list_id, book_work_id) WHERE book_work_id IS NOT NULL` (`book_id` è già `NULLABLE`).

### 1.4 Migrazione Semplificata Senza Backfill, Convivenza `book_id IS NULL`, Rollback `v15.9.20` & `downgrade()`

1. **Guardia pre-migrazione a zero modifiche se esistono righe**:
   - Poiché sia `family-smart` sia `test-smart` hanno `0` righe in tutte e 7 le tabelle Libri, la migrazione (`k9f0a1b2c3d4_v15_10_0_books_works_editions.py`, 1 solo head sopra `j8e9f0a1b2c3`, ruolo non-superuser) **non contiene alcun backfill** ed **esegue come primissima istruzione** il conteggio delle 7 query (`book_catalog`, `user_book_tracking`, `book_user_logs`, `book_reading_sessions`, `tracker_book_quotes`, `media_list_items` book, `tracker_review_tags` book).
   - Se trova anche una sola riga (`COUNT > 0`), interrompe immediatamente `upgrade()` con un `RuntimeError` esplicito **prima di eseguire qualsiasi DDL** (su Proxmox `deploy_proxmox.sh` si ferma allo step `[3/5] --migrate-only` lasciando attivo il container precedente).
2. **Verifica di tutti i vincoli `CHECK` e `UNIQUE` esistenti su `test-smart` con `book_id = NULL`**:
   - `user_book_tracking.ux_user_book_tracking` (`UNIQUE (user_id, book_id)`): in PostgreSQL (`NULLS DISTINCT` standard) ammette `N` righe `(user_id, NULL)` per lo stesso utente senza collisioni; l'unicità `1:1` è garantita dal nuovo `ux_user_book_tracking_work` (`UNIQUE (user_id, work_id)`).
   - `tracker_review_tags.ck_tracker_review_tag_single_target` e `uq_tracker_review_tag_book`: puntano a **`book_log_id`** (`book_user_logs.id`, sempre `NOT NULL`), **non** a `book_id` → funzionano invariati al 100%.
   - `media_list_items`: verificato su `pg_constraint` che **non** ha `CHECK` o `UNIQUE` su `book_id` e ha già `book_id` nullable; aggiungiamo `uq_media_list_items_list_book_work` parziale su `(list_id, book_work_id)`.
   - `book_user_logs`, `book_reading_sessions`, `tracker_book_quotes`: hanno solo PK `id` e FK `book_id REFERENCES book_catalog(id)` che in SQL standard accetta `NULL` quando `book_id` diventa nullable.
3. **Compatibilità Rollback al codice `v15.9.20` anche con libri nuovi già inseriti (`book_id IS NULL`)**:
   - Verificato sul codice reale `v15.9.20`:
     - `GET /trackers/lists` (`service.py:1659`): controlla `if item.book:`, restituendo `book=None`, `book_id=None`, `media_type="book"` con `HTTP 200` (e il frontend `v15.9.20` in `trackerListUtils.ts` filtra via gli item `book` senza errori);
     - `bingers_export.py:320`: ignora le righe senza `movie` e `series` (`HTTP 200`);
     - `GET /trackers/tags/{tag_id}/reviews` (`tag_reviews_service.py`): usa `INNER JOIN movie_user_logs` / `tv_user_series_logs`, ignorando i `book_log_id` (`HTTP 200`);
     - `GET /trackers/quotes`, `GET /trackers/movies/quotes`, `GET /admin/media/lists`, `GET /admin/media/quotes`: leggono solo `TVQuote` / `MovieQuote` e `COUNT(MediaListItem.id)` (`HTTP 200`).
   - **Test automatico di rollback nel Blocco 1**: inserisce libri nuovi (`book_id = NULL`, `work_id = W`), li collega a liste personali, citazioni, recensioni e tag, ed esegue tutte le query condivise verificando **`0` errori `500`**.
4. **Comportamento esplicito di `downgrade()`**:
   - All'ingresso di `downgrade()`, la migrazione conta le righe in `book_works` e le righe con `book_id IS NULL` nelle 4 tabelle rese nullable.
   - Se `COUNT == 0` (es. test `upgrade → downgrade` o DB ancora vuoto), ripristina `SET NOT NULL` su `book_id` e rimuove con `IF EXISTS` indici, colonne e tabelle nuove.
   - Se `COUNT > 0` (libri reali già creati in `v15.10.0`), **rifiuta il downgrade distruttivo con messaggio chiaro** indicando di usare `rollback_proxmox.sh` (che opera in `[BOOT][COMPAT]` senza toccare né perdere i dati del DB).
5. **Gestione `SQL_ASCII` (`family-smart` e `test-smart`)**:
   - Poiché entrambi i DB usano server encoding `SQL_ASCII`:
     - **Tutta** la normalizzazione di titoli, autori e saghe (`normalized_title`, `primary_author_norm`, `normalized_name`) avviene **in Python** (`unicodedata.normalize("NFKC", ...)` + `.casefold()` + rimozione diacritici Unicode), usando in SQL solo confronti esatti `=` sulle colonne normalizzate (**mai** `LOWER()`, `UPPER()` o `ILIKE` in SQL).
     - Ogni campo `VARCHAR(N)` passa da un helper centralizzato `utf8_safe_truncate(value, max_bytes=N)` che conta i **byte UTF-8** (`len(s.encode("utf-8")) <= N`) tagliando sempre a confine di carattere intero, così da non generare mai `StringDataRightTruncation` e non spezzare mai a metà lettere accentate o simboli multi-byte.

### 1.5 Backup, Ripristino & Eliminazione Definitiva Account (`purge-user`)

- **`pg_dump -Fc` (`auto_backup.sh`), `verify_backup_restore.sh` e `verify_restore_parity.py`**: non hanno liste statiche di tabelle; riflettono automaticamente l'intero schema `public` (e i `DEFAULT PRIVILEGES` di `vita_app` concedono automaticamente `SELECT` a `vita_readonly` sulle nuove tabelle).
- **Backup `.json.gz` (`backup_manager.py`) e Restore (`backup_restore.py`)**: usano `reflect_all_tables(bind)` + `sync_all_table_sequences`. **Unico elenco Python da aggiornare**: registrare i nuovi moduli modelli in [`backend/core/models.py`](file:///c:/Users/Fabrizio/Desktop/app/smart/v14/backend/core/models.py) (`import_all_models()`) e [`backend/domains/trackers/models.py`](file:///c:/Users/Fabrizio/Desktop/app/smart/v14/backend/domains/trackers/models.py).
- **Eliminazione definitiva account (`DELETE /admin/maintenance/purge-user/{user_id}`)**: tutte le FK utente sono `ON DELETE CASCADE` (dati personali) o `ON DELETE SET NULL` (catalogo/audit). In aggiunta, `purge_deleted_user` ripulisce eventuali riferimenti numerici `user_id` dell'account eliminato da `book_work_merge_ledger.reversal_snapshot` non ancora annullati, così un futuro `revert` Admin non troverà mai un `user_id` inesistente.

---

## 2. Fonti Esterne, Verifica Termini Ufficiali, Anti-Doppioni & Big Book On-Demand

### 2.1 Verifica Termini Ufficiali delle 4 Fonti (Link, Conservazione & Attribuzione)

| Fonte & Link Ufficiali | Conservazione Consentita & Scelta in Vita | Regole di Attribuzione & Uso in Vita |
| :--- | :--- | :--- |
| **Open Library API**<br>• https://openlibrary.org/developers/api<br>• https://archive.org/about/terms.php | **CC0 / Public Domain**: sia la cache in `external_service_cache` (`TTL 7gg`, `max_stale 30gg`) sia il **catalogo permanente** (`book_works` / `book_editions`) sono **espressamente consentiti e raccomandati**. Header `User-Agent` dedicato e max `≤ 3 req/s`. | Credito *"Fonte: Open Library"* con link diretto alla scheda `openlibrary.org/works/...` o `/books/...`. |
| **Google Books API**<br>• https://developers.google.com/books/terms<br>• https://developers.google.com/terms<br>• https://developers.google.com/books/branding<br>• https://developers.google.com/books/docs/overview | • **App gratuita**: vietato far pagare gli utenti (*Fees*) → **rispettato**.<br>• **Rimozione su richiesta** (*Content Removal*) → **rispettata** da Admin.<br>• **Cache ricerca**: breve (`TTL 6h`, `max_stale 24h` solo emergenza rete).<br>• **Catalogo permanente**: i fatti bibliografici (`title`, `authors`, `isbn`, `publisher`, `year`, `pages`) + `google_books_id` sono dati fattuali; per `description` e `cover_url` licenziati a Google da terzi vedi **Dubbio #1**. Funziona anche **senza chiave**. | • Mostrare **"Powered by Google"** e link diretto a Google Books (`infoLink`) quando si mostrano risultati o dati Google Books.<br>• **Regola Branding**: il logo Google **non** può mai apparire accanto a loghi di altri servizi di ricerca → non affiancare loghi grafici concorrenti nella barra di ricerca; mostrare attribuzione e link sulla singola scheda/risultato Google. |
| **Apple Books / iTunes Search API**<br>• https://performance-partners.apple.com/search-api *(sezione Legal)*<br>• https://developer.apple.com/library/archive/documentation/AudioVideo/Conceptual/iTuneSearchAPI/index.html | • La documentazione prevede espressamente: *"call an ID-based lookup request to create mappings between your content library and the digital catalog"* (`apple_track_id`).<br>• Il divieto *"not downloaded, saved, cached"* nella clausola `(iv)` riguarda **solo** *"song or music video previews"* (mai usate in Vita; anche per le copertine salviamo solo l'URL `mzstatic.com`, zero file scaricati).<br>• Cache ricerca: `TTL 12h`, `max_stale 48h`. Per l'uso delle copertine Apple come *Promo Content* vedi **Dubbio #1**. | Clausole `(i)-(ii)` *Legal*: gli asset promozionali (`album art`) vanno mostrati in prossimità di un badge/link diretto alla pagina dello store Apple (`trackViewUrl`, *"Vedi su Apple Books ↗"*), con rimozione immediata da Admin su eventuale richiesta. |
| **Big Book API**<br>• https://bigbookapi.com/terms<br>• https://bigbookapi.com/pricing | **Divieto totale di conservazione**: vietato salvare o copiare qualsiasi dato Big Book (anche derivato o trasformato); la cache di 1h richiede permesso scritto preventivo. **Esenti solo gli ID numerici**: salviamo **unicamente `book_works.big_book_id`**. **Eliminato `books_recs_resolved` e qualsiasi salvataggio** in DB, `external_service_cache`, RAM condivisa server o IndexedDB client! | • Piano Free: `50 req/giorno UTC` (contatore server **`45/50`** con solo intero data + `1 req/s`).<br>• **Link visibile a `https://bigbookapi.com`** sotto i risultati.<br>• Usata **SOLO** su click esplicito **`"Altri libri simili"`**; dati tenuti solo nella vista aperta e **scartati alla chiusura**. |

### 2.2 Consigliati Predefiniti (Motore Vita) vs Pulsante `"Altri libri simili"` (Big Book Effimero)

1. **All'apertura della scheda libro**:
   - I consigliati vengono generati **esclusivamente dal motore di Vita** (`VitaCatalogAndSearchRecommendationProvider`: **stessa saga non ancora letta → stesso autore → combinazioni di generi**, usando catalogo locale + Open Library / Apple Books IT / Google Books, collegando ogni titolo al catalogo Vita, preferendo l'edizione italiana ed escludendo i libri già nella libreria dell'utente). **Zero chiamate automatiche a Big Book API**.
2. **Solo quando l'utente preme il pulsante `"Altri libri simili"`**:
   - Parte `POST /trackers/books/{work_id}/similar-live` dietro la stessa interfaccia unica `BookRecommendationProvider` (così in futuro potrà essere sostituita da `AI-002` senza cambiare la UI):
     - Se `BIG_BOOK_API_KEY` è presente e il contatore giornaliero (`45/50` req/giorno UTC, `1 req/s`) ha disponibilità: interroga Big Book API (salvando solo l'eventuale `big_book_id` numerico su `book_works` se mancante), risolve al volo in memoria l'edizione italiana escludendo i libri già dell'utente e restituisce i risultati con `Cache-Control: no-store` e link visibile a `bigbookapi.com`.
     - Il frontend tiene questi risultati **solo nello stato locale React (`useState`) del modale aperto** (mai in TanStack Query persistita, mai in IndexedDB) e li **azzera immediatamente alla chiusura del modale o al cambio libro**.
     - Se la chiave manca, il servizio non risponde o la quota giornaliera è esaurita, risponde senza errori espandendo la ricerca tramite il motore di Vita.

### 2.3 Verifica Reale Apple Books / ISBN & Soluzione Anti-Doppioni in 3 Punti

- **Esito verifica empirica su Apple Books IT (`itunes.apple.com/search` e `/lookup?isbn=...`)**:
  - Le risposte reali JSON di Apple Books **non contengono mai alcun campo `isbn` / `isbn13` / `ean`** (nemmeno chiamando `/lookup?isbn=...`). L'eventuale numero presente nel nome file `artworkUrl100` o manca del tutto (es. `1054775307.jpg` su *Project Hail Mary*) oppure è l'**ISBN dell'eBook**, diverso dall'ISBN cartaceo di Google Books e Open Library (es. *Il nome della rosa* eBook `9788834603284` vs cartaceo `9788830104716`).
- **Regola di unione e flusso UX in 3 punti (zero unioni automatiche su `Titolo + Autore`)**:
  1. **Unione automatica SOLO su ISBN identico o ID fonte identico** (`isbn_13`, `isbn_10` convertito in `isbn_13`, `google_books_id`, `apple_track_id`, `openlibrary_edition_key`, `openlibrary_work_id`).
  2. **Nella ricerca**:
     - i risultati esterni con stesso `normalized_title + primary_author_norm` vengono **raggruppati solo visivamente** nella UI (senza unirli nel DB), permettendo di scegliere l'edizione preferita;
     - se nel catalogo di Vita esiste già un'Opera con lo stesso `normalized_title + primary_author_norm`, viene mostrata **per prima in cima** con il badge **"Già presente in Vita"** (con numero edizioni e amici che l'hanno letta).
  3. **Al momento di aggiungere (`+`) un risultato esterno che coincide per `Titolo + Autore` con un'Opera esistente ma non ha ISBN/ID in comune**:
     - compare un dialogo centrato (`SelectModalDialog`) con due scelte esplicite:
       - ***"Aggiungi all'Opera già presente in Vita"*** (scelta consigliata: collega la nuova edizione all'`Opera` esistente → voti e recensioni degli amici restano uniti, zero doppioni);
       - ***"È un libro diverso"*** → **solo in questo caso** crea una nuova `book_works` separata **e** registra una proposta `pending` in `book_work_merge_proposals` (visibile **solo in Admin**).
- **Aggiunte contemporanee concorrenti**: protette da `KeyedAsyncLocks` + `pg_advisory_xact_lock(hashtext(lock_key))` + `SAVEPOINT` e dai 7 indici `UNIQUE` parziali sugli ID delle fonti (con test parallelo su PostgreSQL 17).

---

## 3. Endpoint API, Ordine Rotte, Progressi a Tratti & Privacy Blindata

### 3.1 Rimozione Vecchi Endpoint & Ordine Rigoroso delle Rotte in `book_router.py`

- Poiché la sezione Libri era `false` in `v15.9.20`, il vecchio `GET /trackers/books` monolitico e i doppi endpoint preview legacy vengono rimossi subito.
- **Regola ordine rotte (anti-regressione `/series/match`)**: in `book_router.py` **tutte** le rotte statiche (`/summary`, `/stats`, `/full-stats`, `/reading-calendar`, `/sagas-summary`, `/sagas`, `/quotes`, `/search`, `/preview`, `/manual`, `/logs/{log_id}`, `/sessions/{session_id}`) sono registrate **prima** di `/trackers/books/{work_id}` (con `work_id: int = Path(..., ge=1)` e test automatico dedicato che verifica l'assenza di qualsiasi intercettazione `422`).

### 3.2 Elenco Endpoint `v15.10.0` (Worker Unico Uvicorn & `0 GET` sulle Azioni Rapide)

| Metodo & Percorso *(in ordine di dichiarazione)* | Tipo | Scopo & Risposta | Budget SQL |
| :--- | :---: | :--- | :---: |
| `GET /trackers/books/summary` | `def` | Riepilogo `1:1` leggero libreria utente (zero `overview`, zero array `1:N`). | **4 query `O(1)`** |
| `GET /trackers/books/stats` | `def` | Contatori header/dashboard + obiettivi annuali (`books`, `pages`, `mode`, riletture, minuti audio) in `Europe/Rome`. | **3 query `O(1)`** |
| `GET /trackers/books/full-stats` | `def` | Statistiche complete SQL in `Europe/Rome` (include la nuova media giornaliera pagine; zero ORM, senza `calendar`). | **8 query `O(1)`** |
| `GET /trackers/books/reading-calendar` | `def` | Sessioni e completamenti con data precisa (`'day'`) del mese richiesto in `Europe/Rome`. | **2 query `O(1)`** |
| `GET /trackers/books/sagas-summary` | `def` | Riepilogo batch `O(1)` saghe utente (volumi ordinati per `1.5`, prossimo volume, volumi mancanti). | **2 query `O(1)`** |
| `POST /trackers/books/sagas` · `POST /sagas/{saga_id}/works` | `def` | **Aperto a tutti**: crea saga manuale o collega un libro con posizione decimale (`1.5`). | `0 GET` extra |
| `GET /trackers/books/quotes` · `PATCH / DELETE /quotes/{quote_id}` | `def` | Lista citazioni utente (1 query `O(1)`) e modifica/eliminazione singola citazione. | **1 query `O(1)`** |
| `GET /trackers/books/search` | `async def` | Ricerca testo/ISBN su Apple + Google + Open Library (`external_service_cache`), precedenza `"Già presente in Vita"` e gruppi visivi. | **2 query `O(1)`** in thread |
| `GET /trackers/books/preview` | `async def` | Anteprima senza auto-aggiunta di un risultato esterno non ancora in catalogo. | **1 query `O(1)`** in thread |
| `POST /trackers/books` · `POST /trackers/books/manual` | `async`/`def` | Aggiunta libro (con scelta Opera esistente vs `"È un libro diverso"`) o creazione manuale. Restituisce `{ book_summary, detail }`. | `0 GET` extra |
| `PATCH / DELETE /trackers/books/logs/{log_id}` | `def` | Modifica/elimina lettura o recensione (`inizio <= fine` validato). Restituisce `{ book_summary, log, dashboard_stats }`. | `0 GET` extra |
| `DELETE /trackers/books/sessions/{session_id}` | `def` | Elimina sessione e riallinea eventuale residuo del ciclo. Restituisce `{ book_summary, deleted_session_id, dashboard_stats }`. | `0 GET` extra |
| `GET /trackers/books/{work_id}` | `def` | Dettaglio completo on-demand (`overview`, `editions`, 1ª pagina `sessions`, `logs`, `quotes`, `sagas`, `ownerships`). | **6 query `O(1)`** |
| `PATCH / DELETE /trackers/books/{work_id}` | `def` | Cambio stato, formato, override totali, data uscita IT personale, **cambio edizione a tratti**, o rimozione dalla libreria. | `0 GET` extra |
| `GET /trackers/books/{work_id}/sessions` | `def` | Storico sessioni del libro paginato a **cursore keyset** (`cursor`, `limit=30`, `cursor_reset: true`, zero `OFFSET`). | **1 query `O(1)`** |
| `POST /trackers/books/{work_id}/progress` | `def` | Avanzamento rapido (Carta: pagine; eBook: pagine o `%`; Audiolibro: minuti) + sessione. Restituisce `{ book_summary, session, dashboard_stats }`. | `0 GET` extra |
| `POST /trackers/books/{work_id}/read-complete` | `def` | **"L'ho letto" rapido** (`day` con **`started_date` facoltativa** e `inizio <= fine`, `year`, `unknown`). Restituisce `{ book_summary, log, dashboard_stats }`. | `0 GET` extra |
| `POST /trackers/books/{work_id}/logs` · `POST /{work_id}/quotes` | `def` | Nuova lettura/recensione (`notes` + `private_notes`) o nuova citazione con pagina. | `0 GET` extra |
| `PUT /trackers/books/{work_id}/ownership` · `POST /{work_id}/editions` | `def` | Aggiorna formati *"Ce l'ho"* (`Carta`, `eBook`, `Audiolibro`) o aggiunge una nuova edizione all'Opera. | `0 GET` extra |
| `GET /trackers/books/{work_id}/recommendations` | `async def` | Consigliati predefiniti col **solo motore di Vita** (saga → autore → genere, **zero chiamate Big Book**). | **2 query `O(1)`** in thread |
| `POST /trackers/books/{work_id}/similar-live` | `async def` | **Solo su click `"Altri libri simili"`**: chiamata live Big Book API (`Cache-Control: no-store`, zero salvataggio risultati, link `bigbookapi.com`, fallback motore Vita). | **1–2 query `O(1)`** in thread |
| `GET /trackers/books/{work_id}/friends-reviews` | `def` | Voti e recensioni amici (`private` = mostra voto/stato, oscura `notes`/commenti/tag; **`private_notes` mai letta né inviata**). | **3 query `O(1)`** |
| `GET /admin/books/merge-proposals` · `POST /merge` · `POST /split` · `POST /merge-ledger/{id}/revert` · `PATCH /works/{id}` · `PATCH / DELETE /sagas/...` | `def` | **Solo Admin (`require_superuser`)**: proposte a cursore, merge/split/revert (risposte con soli conteggi, mai `reversal_snapshot`), `italy_release_date` comune e modifica/eliminazione saghe. | Protetto SU |

### 3.3 Cambio Edizione a Tratti & Caso eBook in `%` Senza Totale Pagine

1. **Modello unico a tratti (`segment_number`) sul cambio edizione a metà lettura**:
   - Ogni ciclo di lettura parte con `current_segment_number = 1`, `segment_start_page = 0`, `segment_start_minutes = 0`, `prior_segments_unlogged_pages = 0`, `prior_segments_unlogged_audio_minutes = 0`.
   - Quando nel tratto `k` l'utente cambia edizione:
     - Se il tratto `k` era *Carta* o *eBook con pagine*: calcola la somma `S_k` delle sessioni aperte con `segment_number = k` e accumula `prior_segments_unlogged_pages += max(0, (current_page - segment_start_page) - S_k)`. *(Se il tratto `k` era Audiolibro, le pagine non vengono toccate e si accumulano i soli minuti non sessionati in `prior_segments_unlogged_audio_minutes`).*
     - Passa al tratto `k + 1` mantenendo **`progress_percent` invariata**, proponendo la nuova posizione `new_page = round(progress_percent / 100 * T_new)` (o `new_minutes` se Audiolibro) e impostando `current_page = new_page`, `segment_start_page = new_page` (nessuna finta sessione creata, sessioni dei tratti `<= k` intatte).
   - Al completamento del libro (`"L'ho letto"` / `100%`):
     - Se il tratto finale `m` è *Carta/eBook con pagine* (totale `T_cur`, sessioni del tratto finale `S_m`):
       $$\text{residual\_pages} = \text{prior\_segments\_unlogged\_pages} + \max(0,\; T_{\text{cur}} - \text{segment\_start\_page} - S_m)$$
     - Se il tratto finale è *Audiolibro*, eventuali `prior_segments_unlogged_pages` già lette in un tratto cartaceo precedente vengono comunque salvate in `log.residual_pages = prior_segments_unlogged_pages` (**le pagine già lette su carta non vanno mai perse!**), mentre l'audiolibro chiude i propri minuti residui in `log.residual_audio_minutes`.
   - *Verifica sull'esempio obbligatorio*: `150` pag lette su `300` (`50%`) → cambio a `210` su `420` → completamento a `420`: `prior = 150`, tratto 2 = `420 - 210 = 210` → totale pagine lette = **`360` (`150 + 210`)**, mai `420`!
2. **Caso eBook aggiornato in `%` senza totale pagine (`eff_pages IS NULL`)**:
   - Conserva `input_unit = 'percent'`, `from_percent`, `to_percent`, `percent_delta` e imposta `pages_read = 0`, `from_page = NULL`, `to_page = NULL` (**le pagine non si inventano mai**).
   - La sessione **conta regolarmente per i giorni consecutivi (`streak`)**, per i grafici abitudini e nel Calendario di lettura (`+X,X%`), senza alterare `total_pages_read` né `avg_pages_per_day`.

### 3.4 Privacy Blindata & Reversibilità Post-Unione

- **`private_notes` invisibile a chiunque tranne il proprietario**: esclusa a livello di query SQL e schema Pydantic da `friends-reviews` (anche quando `review_visibility == 'public'`) e da **tutti** gli endpoint Admin, presidiata da **test canarino** su tutte le rotte.
- **`reversal_snapshot` minimale e riservato**: contiene solo ID numerici e stati tecnici di tracking (mai testi, note, citazioni o nomi liste) e non viene **mai** esposto nelle risposte HTTP Admin (che mostrano solo conteggi numerici).
- **Annullamento di un'unione (`revert`) senza perdita di dati creati o modificati DOPO l'unione**:
  - `revert` non sovrascrive mai i record con copie vecchie: riporta `work_id = source_work_id` sulle edizioni originarie di `B`, sui record originariamente spostati ancora esistenti **e** su tutti i nuovi log, sessioni, tracking e possessi creati **dopo** l'unione che puntano a un'`edition_id` appartenente a `B`, mantenendo intatte tutte le modifiche, recensioni, sessioni e citazioni aggiunte nel frattempo sia su `A` sia su `B`.

---

## 4. Statistiche Senza Doppi Conteggi & Nuova Media Giornaliera Pagine (`Europe/Rome`)

### 4.1 Regole Invariate su Totali, Obiettivi, Grafico Mensile, Calendario, Streak e Audiolibri

- **Totali pagine, Obiettivi annuali (*Libri*, *Pagine* o *Entrambi*, default *Libri*), Grafico mensile e Calendario**: ogni sessione conta `pages_read` nel giorno `session_rome_date`; il `residual_pages` conta **alla data di fine** (`finished_rome_date` se `'day'`; nell'anno `finished_year` ma non in mese/calendario se `'year'`; solo nel Totale Generale se `'unknown'`).
- **Riletture**: contano nell'obiettivo annuale come libri letti e pagine lette, indicate anche separatamente (*"di cui N riletture"*).
- **Abbandonati**: contano le pagine lette (sessioni + `dropped_unlogged_pages`), non il libro.
- **Giorni consecutivi (`reading_streak_days` / `best_streak_days`)**: contano **esclusivamente i giorni con sessioni reali** (`book_reading_sessions`).
- **Audiolibri**: contano come libri letti; il tempo (`minuti / ore`) resta in un indicatore **separato**, mai convertito in pagine e **sempre escluso** dalla media giornaliera pagine.

### 4.2 Formula Esatta della Media Giornaliera Pagine (`avg_pages_per_day`)

Per ogni lettura **non-audiolibro** dell'utente (eventualmente filtrata sull'intervallo `[F_start, F_end]` in `Europe/Rome`):

1. **Sessioni**: ogni sessione con `pages_read > 0` contribuisce `pages_read` nel proprio giorno reale `session_rome_date` (se dentro il filtro date).
2. **Residuo senza sessioni (`R`)**:
   - Entra nella media giornaliera **solo se** la lettura possiede **sia data di inizio esplicita (`started_rome_date = D_start`) sia data di fine precisa (`D_end`)**, dove `D_end = finished_rome_date` (per letture completate con precisione `'day'`) oppure `D_end = dropped_rome_date` (per letture abbandonate con data di abbandono).
   - Se `D_start` manca, oppure la fine è *solo anno* / *sconosciuta*, o la lettura è ancora in corso: **`R` NON entra nella media giornaliera** (entrano le sole eventuali sessioni).
   - Quando `R > 0` è incluso su `[D_start, D_end]` (`N_tot = (D_end - D_start).days + 1 ≥ 1`; se `D_start == D_end` → `1` giorno; `D_start > D_end` → errore `422` al salvataggio): si distribuisce in modo **uniforme** con quota giornaliera $q = R / N_{\text{tot}}$ su ciascun giorno di `[D_start, D_end]`. Con un filtro date attivo `[F_start, F_end]`, entra la sola quota dei $k$ giorni di intersezione $[D_{\text{start}}, D_{\text{end}}] \cap [F_{\text{start}}, F_{\text{end}}]$, pari a $R \times (k / N_{\text{tot}})$.
3. **Periodo coperto da ciascuna lettura inclusa e Denominatore (Giorni DISTINTI)**:
   - Una lettura è *inclusa* nella media se contribuisce sessioni (`pages_read > 0`) e/o un residuo valido (`R > 0` con `D_start` e `D_end` precisi):
     - Con fine precisa (`finished_rome_date` o `dropped_rome_date`): da **`COALESCE(started_rome_date, prima_sessione)`** a **`data_di_fine`** (estremi inclusi);
     - In corso (`reading` / `on_hold` con sessioni): da **`COALESCE(started_rome_date, prima_sessione)`** a **`ultima_sessione`**;
     - Completata con *solo anno* o *data sconosciuta* (se ha sessioni): dalla **`prima_sessione`** all'**`ultima_sessione`**.
   - Ogni intervallo viene tagliato sull'eventuale filtro `[F_start, F_end]`; gli intervalli risultanti vengono fusi (`interval merge` `O(K log K)` su tuple scalari SQL, zero espansione giorno-per-giorno) ottenendo il numero esatto di **giorni DISTINTI** $G_{\text{distinti}}$ (nei periodi in cui due o più libri si sovrappongono, **ogni giorno conta una sola volta**):
     $$\text{avg\_pages\_per\_day} = \text{round}\!\left(\frac{\text{Pagine sessioni nel filtro} + \text{Quote residui validi nel filtro}}{G_{\text{distinti}}},\; 1\right)$$
     (`0.0` se $G_{\text{distinti}} = 0$).

---

## 5. Bozze delle Schermate Web & Mobile e Attivazione Solo-Sviluppo

*(Le bozze grafiche di Libreria Desktop, Dettaglio Opera/Edizioni/Saghe/Possesso, Statistiche 5 Tab, Pannello Admin e Vista Mobile a 3 Slide con `MobileFullscreenModalShell`, `--vita-safe-*`, `statusBarManager.ts` + `StatusBarPhotoScrim`, `MobileTrackerPersonalListsModal` e Calendario Mobile anti-flash restano confermate, con queste integrazioni puntuali delle lettere `A–H`)*:

1. **Ricerca (Web & Mobile)**:
   - Card in cima con badge verde **`"Già presente in Vita"`** quando nel catalogo esiste un'Opera con stesso titolo e autore; raggruppamento visivo delle edizioni esterne con stesso titolo+autore; al click su `+` senza ISBN/ID comune, dialogo centrato **`"Aggiungi all'Opera esistente in Vita"`** vs **`"È un libro diverso"`**.
2. **Modale Rapido `"L'ho letto"` (Web & Mobile)**:
   - Scelta precisione fine: `Data completa` · `Solo anno` · `Data sconosciuta`.
   - Quando è selezionata `Data completa`: mostra **`Data di fine`** (`DatePicker`, default oggi `Europe/Rome`) + **`Data di inizio (facoltativa)`** (`DatePicker` svuotabile, precompilata se già presente sul libro, con controllo immediato `inizio <= fine`).
3. **Sezione Consigliati nella Scheda Dettaglio (Web & Mobile)**:
   - Mostra subito i consigli del **motore di Vita** (stessa saga, autore, generi; edizione italiana; esclusi i libri già tuoi).
   - In fondo al riquadro: pulsante **`"Altri libri simili"`** → carica live da Big Book API senza salvare nulla in cache/DB, mostra il credito cliccabile **`"Dati simili: BigBookAPI.com ↗"`** e svuota i risultati alla chiusura della scheda.
4. **Attribuzione Fonti nel Box Dettagli Edizione**:
   - Riga dedicata senza troncamenti con link diretto alla scheda originale: *"Powered by Google — Vedi su Google Books ↗"*, *"Vedi su Apple Books ↗"* oppure *"Fonte: Open Library ↗"*.
5. **Interruttore Solo-Sviluppo Locale (`featureFlags.ts`)**:
   - `BOOKS_RELEASE_ENABLED = false` nei Blocchi `1..8B`; `ENABLE_BOOKS_TRACKER = BOOKS_RELEASE_ENABLED || (import.meta.env.DEV && import.meta.env.VITE_DEV_PREVIEW_BOOKS === 'true')`.
   - In `vite build` e `vite build --mode mobile` (`deploy_build_pc.ps1`, `build_all.ps1`, `build_apk.ps1`), `import.meta.env.DEV` è compilato come costante `false`: è **impossibile** che la sezione si attivi in produzione prima del Blocco 9 (verificato da test `vitest` + controllo in `frontend/scripts/checkSync.js`). Dal tuo PC puoi invece provarla in ogni momento su `test-smart` avviando Vite in dev con `VITE_DEV_PREVIEW_BOOKS=true` (sia layout Desktop sia layout Mobile responsive nel browser, senza emulatore Android).

---

## 6. Piano Esecutivo in 15 Blocchi Piccoli (Con Test, Report, Messaggio Commit & STOP)

| Blocco | Contenuto Sintetico | Test Obbligatori Prima dello STOP & Commit Utente |
| :---: | :--- | :--- |
| **1** | Spegnimento flag (`BOOKS_RELEASE_ENABLED = false` + preview solo-DEV blindata in `checkSync.js`), modelli SQLAlchemy `Opera + Edizioni` (`< 300` righe/file, registrati in `import_all_models()`), helper `SQL_ASCII` (`utf8_safe_truncate` + normalizzatore Unicode Python) e migrazione Alembic `k9f0a1b2c3d4` senza backfill con guardia `0` righe. | • Guardia `upgrade()` si ferma a zero modifiche se una tabella ha righe `> 0`;<br>• `alembic-test.bat upgrade head` → `downgrade -1` → `upgrade head` su `test-smart` (`vita_test`);<br>• `downgrade()` rifiuta se esistono righe `book_id IS NULL`;<br>• **Test rollback `v15.9.20`** (`0` errori `500` su liste, citazioni, tag, recensioni, export e Admin con `book_id = NULL`);<br>• Test round-trip backup `.json.gz` + restore + `purge-user`;<br>• Test che in build prod `ENABLE_BOOKS_TRACKER` sia `false` anche con `VITE_DEV_PREVIEW_BOOKS=true`. |
| **2A** | Ricerca 3 fonti (`Apple + Google + Open Library`, anche senza chiave Google) su `external_service_cache`, attribuzione fonti, normalizzazione Python `SQL_ASCII`, raggruppamento visivo risultati, precedenza `"Già presente in Vita"`, scelta Opera esistente vs `"È un libro diverso"`, lock + `UNIQUE` parziali anti-doppioni. | • Test fallback con 1/2/3 fonti spente e senza chiave Google;<br>• Test `SQL_ASCII` con titoli/autori accentati lunghi (nessun taglio byte UTF-8 a metà);<br>• Test scelta Opera esistente (nuova Edizione) vs *"È un libro diverso"* (nuova Opera + proposta Admin);<br>• **Test concorrenza su PG17**: 2 aggiunte simultanee dello stesso libro creano 1 sola Opera e 1 sola Edizione. |
| **2B** | API Admin (`require_superuser`) per proposte unione a cursore, `merge` / `split` / `revert` tramite `book_work_merge_ledger` (zero testi personali, `performed_by_user_id ON DELETE SET NULL`, risposte a soli conteggi), `italy_release_date` comune solo Admin e mascheramento `"***"` citazioni libri in `/admin/media/quotes`. | • `403` a tutti gli utenti non-Admin;<br>• **Test `merge` → modifiche/nuove sessioni/recensioni/utenti DOPO l'unione → `revert`** (`100%` dati pre e post unione conservati);<br>• Verifica `0` testi personali in `reversal_snapshot` e `purge-user` dell'Admin esecutore senza blocchi FK;<br>• Test canarino `"***"` sulle citazioni libri altrui in Admin. |
| **3** | Consigliati dietro interfaccia unica `BookRecommendationProvider`: motore predefinito di Vita (saga → autore → genere, edizione IT, esclusione libri già dell'utente) + endpoint esplicito `POST /{work_id}/similar-live` su Big Book API (**zero salvataggio** in DB/cache/RAM/IndexedDB, solo `big_book_id`, contatore `45/50` UTC, `1 req/s`, link `bigbookapi.com`). | • Verifica `0` chiamate Big Book all'apertura scheda e in ricerca;<br>• Verifica `0` righe scritte in `external_service_cache` / DB per l'elenco dei simili Big Book (`Cache-Control: no-store`);<br>• Test contatore `45/50` UTC, `HTTP 402`, chiave mancante e timeout → passaggio immediato al motore di Vita; esclusione libri già dell'utente. |
| **4A** | Rimozione `GET /trackers/books` legacy, creazione `GET /trackers/books/summary` (`1:1`, 4 query SQL Core `O(1)`), `GET /trackers/books/{work_id}` on-demand, `GET /trackers/books/{work_id}/sessions` a cursore keyset (`0 OFFSET`) e ordine rotte statiche prima di `/{work_id}`. | • Guardia anti-N+1 (`N=3` vs `N=25` libri → stesse 4 query su `/summary`);<br>• **Test ordine rotte**: nessuna rotta statica sotto `/trackers/books/...` restituisce `422`;<br>• Test paginazione cursore sessioni + `cursor_reset: true` su cursore corrotto. |
| **4B** | Progressi sui 3 formati (*Carta* pagine, *eBook* pagine/`%`, *Audiolibro* minuti) con conservazione valore originale + `%` sempre visibile, **modello unico a tratti** per cambio edizione a metà lettura, `"L'ho letto"` rapido con `Data di inizio (facoltativa)` e validazione `inizio <= fine`. | • **Test obbligatorio cambio edizione**: `150/300 → 210/420 → fine = 360` pag (non `420`);<br>• Test doppio cambio edizione, sessioni parziali e **passaggio `Carta → Audiolibro → Carta`** (le pagine lette su carta restano);<br>• Test eBook in `%` senza totale pagine (vale per streak, `0` pagine inventate);<br>• Test errore `422` chiaro se `data_inizio > data_fine`. |
| **4C** | Possesso *"Ce l'ho"* multi-formato (`user_media_ownerships`), Saghe N:M (`1.5`, più saghe per libro, prossimo volume e volumi mancanti; aggiunta tutti, modifica/eliminazione solo Admin), privacy `friends-reviews` + blindatura totale `private_notes`, estensione `tag_reviews_service.py` ai libri. | • Test possesso multi-formato (*Carta + eBook*) e sincronizzazione `is_owned` / `owned_formats`;<br>• Test saghe decimali `1.5`, multi-saga, volumi mancanti e `403` su modifica/eliminazione da utente normale;<br>• **Test canarino `private_notes`** su tutti gli endpoint (inclusa recensione `public` letta da amici e da SuperUser = `0` occorrenze) + test recensione `private` (voto visibile agli amici, note/commenti/tag oscurati). |
| **5** | Statistiche SQL `O(1)` in `Europe/Rome` senza doppi conteggi, nuova **media giornaliera pagine** su giorni distinti coperti, `/reading-calendar` mensile separato e obiettivi annuali (*Libri / Pagine / Entrambi*, default *Libri*). | • **5 test obbligatori sulla media giornaliera**: (1) `300` pag dall'`1` al `10` gen = `30/gg`; (2) due libri sovrapposti (giorni comuni contati 1 volta); (3) lettura a cavallo di due anni con filtro date; (4) sessioni + residuo; (5) senza data di inizio (residuo escluso, eventuali sessioni incluse);<br>• Test `inizio == fine` (`1` giorno), audiolibri esclusi dalla media pagine, abbandonati con/senza data inizio, ora legale `Europe/Rome`. |
| **6** | Frontend Core TypeScript strict (`0 any`): `types/books.ts`, `bookKeys.ts`, LRU 25 offline 7gg su `book-detail` (esclusione totale Big Book live), `AbortSignal`, coda FIFO `bookProgressQueue.ts` con aggiornamento ottimistico `0ms` e patch canoniche `0 GET`. | • Test `vitest` su `bookProgressQueue` (tocchi rapidi ripetuti + rollback chirurgico su errore, `0` `invalidateQueries` intermedie);<br>• Test LRU IndexedDB e verifica che i simili Big Book non vengano mai persistiti;<br>• Verifica budget apertura (`≤ 3` GET). |
| **7A** | Web Desktop — Pagina Libreria, Header con obiettivo *Libri/Pagine/Entrambi* e pulsante Statistiche diretto, Top 3 Cards con onestà visiva, Ricerca con gruppi visivi + *"Già presente in Vita"* + dialogo scelta Opera vs *"È un libro diverso"* e Inserimento manuale *(testabile live dal PC su `test-smart` in dev!)*. | • Test `vitest` su Libreria, Top Cards (nessun fallback falso su slot vuoti), Ricerca (anteprima senza auto-aggiunta + dialogo scelta Opera) e `npm run build`. |
| **7B** | Web Desktop — Modale Dettaglio Libro (`< 300` righe/file): Panoramica senza troncamenti + attribuzione fonti, Consigliati Vita + pulsante *"Altri libri simili"* effimero (scartato alla chiusura), tab `Lettura` (`decimalUtils.ts`) + *"L'ho letto"* con data inizio facoltativa + cambio edizione a tratti, *"Ce l'ho"*, `Recensioni & Citazioni` (`private_notes`), `Saga`. | • Test `vitest` su apertura/chiusura `"Altri libri simili"` (stato azzerato alla chiusura + link `bigbookapi.com`), cambio edizione con proposta pagina, form *"L'ho letto"* (`inizio <= fine`), tab `Saga` e `npm run build`. |
| **7C** | Web Desktop — Modale Statistiche a 5 tab (con KPI Audiolibri separato e Calendario mensile on-demand con overlay `0px` e `"Riprova"`) + Sezione Admin Libri (proposte unione, merge/split/revert a soli conteggi, `italy_release_date` comune, gestione saghe). | • Test `vitest` su `BookStatsModal`, `BookCalendarStatsView` (`useQueryLoadGuard` + `"Riprova"` anche in `paused`) e pannello Admin Libri + `npm run build`. |
| **8A** | Mobile Android — Vista a 3 slide circolari (`touchSwipeGuard` + `onTouchCancel`, barra puntini edge-to-edge fino al bordo fisico), Ricerca/Catalogo Mobile e `MobileBookDetailModal` (`MobileFullscreenModalShell`, `statusBarIcons` `'light'`/`'dark'` + `StatusBarPhotoScrim`, bottom bar 4 tab, modali centrati `SelectModalDialog`). | • `mobileSafeAreaGuard.test.tsx` + test stack `statusBarManager` (icone bianche con copertina + `StatusBarPhotoScrim`, icone scure senza copertina o su modali chiari) + `npm run build:mobile`. |
| **8B** | Mobile Android — Liste Personali complete con `MobileTrackerPersonalListsModal`, `MobileBookStatsModal` completo in parità col Desktop + `MobileTrackerStatsCalendarModal` anti-flash (`suppressBackHandler`) e pulizia totale refusi TV (`"Cosa guardare oggi?"`, `📺`) *(testabile dal PC su `test-smart` in vista mobile!)*. | • Test `vitest` anti-flash Statistiche → Calendario Mobile, `MobileTrackerPersonalListsModal`, `performanceRulesGuard.test.tsx` e `npm run build:mobile`. |
| **9** | Accensione ufficiale `BOOKS_RELEASE_ENABLED = true`, integrazione Archivio (`QuotesPage`, `ReviewsPage`, `MediaTagsPage`), sintesi Changelog `v15.ts` + `version.json`, benchmark alto volume su `test-smart` (prove pesanti solo dopo le 22:00), `scan_secrets.py --all-tracked` (`0` segreti) e Checklist finale compilata con misure reali → `"PRONTO PER LA BUILD"`. | • Suite completa `pytest` (incl. `test-smart` PG17) + `vitest` + `npm run build` + `npm run build:mobile` + `python scripts/scan_secrets.py --all-tracked` (`0` segreti). |

---

## 7. Comportamento Offline, Rischi & Checklist Obbligatoria (`PERFORMANCE_GUIDE.md` §8)

- **Offline / Rete lenta**: Libreria, statistiche sintetiche, citazioni e ultime **25 schede libro** aperte (`['trackers', 'book-detail', workId]`, `gcTime: 7gg`) si aprono a `0ms` da IndexedDB; zero falsi `"0"`, indicatori sempre in overlay (`0px` shift) con `useQueryLoadGuard` + `QueryLoadIssueBanner` (`"Riprova"` anche su `paused`). I risultati live di Big Book (`"Altri libri simili"`) non vengono **mai** salvati offline; se offline, restano consultabili i dati già in libreria e la ricerca filtra il catalogo locale.
- **Checklist Prestazioni, Robustezza & Privacy (Valori Progettati)**:
  - [ ] **1. Richieste HTTP all'apertura**: **3** chiamate (`GET /trackers/books/summary`, `GET /trackers/books/stats`, `GET /trackers/books/quotes`; `/trackers/lists` condivisa in cache 15 min). Zero chiamate 1-per-elemento, zero query per modali/tab chiusi (`enabled: isOpen`), zero chiamate Big Book automatiche, `AbortSignal` (`signal`) collegato, `refetchOnWindowFocus: false` rispettato.
  - [ ] **2. Query SQL per endpoint**: **4** query costanti `O(1)` su `/summary` (`2` su `/sagas-summary`, `1` su `/sessions` a cursore), **3** su `/stats`, **8** su `/full-stats` e **2** su `/reading-calendar` (invarianti tra `3` e `25+` libri; zero `OFFSET`, zero ORM nelle statistiche, normalizzazione Python `SQL_ASCII`, date/ore in `Europe/Rome`).
  - [ ] **3. Misure con molti dati (`test-smart`)**: target `< 120 ms` e `< 180 KB GZip` su dataset da `500` libri + `5.000` sessioni (da misurare nel Blocco 9; prove pesanti solo dopo le 22:00).
  - [ ] **4. Prova limite 6 connessioni (APK Android)**: le 3 GET visibili partono per prime; `full-stats` e `sagas-summary` solo in idle dopo il caricamento; `reading-calendar`, `recommendations` e `similar-live` solo su azione utente.
  - [ ] **5. Prova server / API esterna lenta o assente**: zero falsi `"0"`, zero caricamenti infiniti (`"Riprova"` anche in `paused`), `0px` layout shift, fallback `external_service_cache` per le 3 fonti di ricerca (anche senza chiave Google) e zero errori se Big Book è assente o a fine quota.
  - [ ] **6. Privacy, Permessi & Test Regole**: `private_notes` mai inviata ad amici o Admin (test canarino `0` leak); recensioni `private` con voto visibile agli amici senza note/commenti/tag; `reversal_snapshot` privo di testi personali e mai esposto dalle API; `italy_release_date` comune, modifica/eliminazione saghe e merge/split protetti da `require_superuser`; citazioni libri altrui in Admin mascherate `"***"` con blocco `403`; guardie regole verdi.
  - [ ] **7. Database, Backup, Segreti & Post-Deploy**: **1 solo head Alembic** (`k9f0a1b2c3d4`), guardia `0` righe pre-migrazione, compatibilità rollback `v15.9.20` con `book_id IS NULL`, round-trip backup `.json.gz` / `pg_dump` / `purge-user` verificato, `scan_secrets.py --all-tracked` = **`0` segreti**.

---

## 8. Unico Punto Dubbio Rimasto dalla Rilettura dei Termini Ufficiali (Con Mia Proposta)

### Dubbio #1 — Conservazione Permanente nel Catalogo DB di `overview` (Trama) e `cover_url` provenienti da Google Books e Copertine Apple Books
- **Cosa dicono esattamente i termini ufficiali riletti**:
  1. **Google Books** (`https://developers.google.com/books/terms`, `https://developers.google.com/terms` §3c e `https://developers.google.com/books/docs/overview`): mentre i dati fattuali bibliografici (*titolo, autore, ISBN, editore, anno, numero di pagine, lingua*) e il `google_books_id` sono puri metadati identificativi, Google precisa che molti contenuti (come le sinossi editoriali `description` e le miniature `books.google.com/books/content`) sono concessi in licenza da terzi e non se ne acquisiscono diritti di redistribuzione permanente; inoltre le *Branding Guidelines* (`https://developers.google.com/books/branding`) vietano di affiancare il logo Google a loghi di altri servizi di ricerca e richiedono `"Powered by Google"` + link alla scheda Google Books.
  2. **Apple iTunes Search API** (`https://performance-partners.apple.com/search-api`, sezione *Legal*): mappare il catalogo con `apple_track_id` è espressamente previsto e il divieto di caching riguarda solo le preview audio/video, ma le copertine (`album art`) sono qualificate come *Promo Content* da mostrare solo nelle pagine del libro in prossimità del link/badge diretto ad Apple Books (`trackViewUrl`).
- **La mia proposta pratica (sicura e senza appesantire l'esperienza)**:
  1. **Nel catalogo permanente (`book_works` / `book_editions`)**: salviamo sempre senza scadenza tutti i **fatti bibliografici** (`title`, `authors`, `isbn_10/13`, `publisher`, `year`, `page_count`, `language`, `format`), gli **ID e link ufficiali** (`google_books_id`, `apple_track_id`, `openlibrary_work_id`, `source_url`) e tutti i contenuti provenienti da **Open Library (CC0)** o inseriti/caricati manualmente dall'utente.
  2. **Per copertine e trame da Apple Books / Google Books**:
     - quando esiste una copertina HD valida su **Open Library (CC0)** per lo stesso ISBN, la preferiamo come `default_cover_url` permanente del catalogo;
     - quando la copertina o la trama proviene da **Apple Books** o **Google Books**, mostriamo sempre nella scheda del libro l'attribuzione richiesta (*"Powered by Google — Vedi su Google Books ↗"* oppure *"Vedi su Apple Books ↗"* con link diretto `source_url`), non affianchiamo mai il logo Google ad altri loghi, teniamo la cache di ricerca breve (`6h` Google, `12h` Apple) e aggiungiamo nel pannello Admin un comando `1-click` per rinfrescare o rimuovere immediatamente trama/copertina esterna di qualsiasi scheda su richiesta.
     - *(Alternativa ultra-restrittiva, se preferisci non salvare proprio trame/copertine Google/Apple nel DB permanente: tenerle solo in `external_service_cache` a scadenza `24h` rinfrescandole all'apertura del dettaglio, salvando permanentemente in `book_works`/`book_editions` solo trame/copertine Open Library CC0 o manuali. Tra le due, per un'app privata familiare gratuita consiglio la proposta principale con preferenza copertina Open Library CC0 + attribuzione/link diretto + rimozione `1-click` Admin, ma dimmi quale preferisci!).*
