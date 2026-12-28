# 📋 Piano v15.9.19 — Serie TV & Gesti Android, Resilienza Servizi Esterni, Guardie UI, Paginazione Admin, Test Regole & Audit Finale

- **Versione target**: `v15.9.19` (**con nuovo APK Android**, `apkVersionCode > precedente`, ultima versione prima della `v15.10.0` Libri)
- **Stato**: ✅ **Piano approvato per intero con le 21 precisazioni dell'utente (28/12/2026)** integrate nei blocchi sottostanti.
- **Commit di partenza**: ultimo su `main` dopo il tag `v15.9.18` (`2f33c85f`)
- **Modalità di consegna**: **5 commit separati** (1 commit per blocco: Blocco 1 → Blocco 2 → Blocco 3 → Blocco 4 → Blocco 5), fermandosi dopo ogni blocco per il commit dell'utente da VS Code.
- **Vincolo non negoziabile (`INVARIATO`)**: **non toccare mai** i trigger né il calcolo di `user_series_progress` ([`progress_triggers_ddl.py`](file:///c:/Users/Fabrizio/Desktop/app/smart/v14/backend/domains/trackers/progress_triggers_ddl.py), [`series_progress_calc.py`](file:///c:/Users/Fabrizio/Desktop/app/smart/v14/backend/domains/trackers/series_progress_calc.py), [`series_progress_row_calc.py`](file:///c:/Users/Fabrizio/Desktop/app/smart/v14/backend/domains/trackers/series_progress_row_calc.py), [`series_progress_store.py`](file:///c:/Users/Fabrizio/Desktop/app/smart/v14/backend/domains/trackers/series_progress_store.py)), né cancellare `series_progress_mismatch_log`, né modificare i criteri di promozione `shadow → table`.
- **Retrocompatibilità**: i client `v15.9.18` continuano a funzionare senza interruzioni contro il server `v15.9.19` (vecchi endpoint conservati, campi nuovi opzionali o su endpoint `/page` dedicati).

---

## 🗄️ Riepilogo Migrazioni Alembic (Solo Additive, Rollback-Safe, Zero Superuser)

Sono previste **al massimo 2 piccole migrazioni additive** (entrambe `IF NOT EXISTS`, compatibili con rollback immediato alla `v15.9.18`, collaudate con `alembic-test.bat` e ruolo non privilegiato `vita_test`, e con `SELECT` automatico per `vita_readonly` tramite `ALTER DEFAULT PRIVILEGES`):

1. **Blocco 2 (`PERF-005`)**: creazione additiva tabella **`external_service_cache`** (`cache_key VARCHAR(160) PRIMARY KEY`, `namespace VARCHAR(40) NOT NULL`, `payload_json TEXT NOT NULL`, `cached_at TIMESTAMPTZ NOT NULL`, `updated_at TIMESTAMPTZ NOT NULL`, indice `ix_external_service_cache_ns_cached (namespace, cached_at)`).
   - *Perché una tabella dedicata invece di `config`*: [`backend/domains/catalogs/repository.py`](file:///c:/Users/Fabrizio/Desktop/app/smart/v14/backend/domains/catalogs/repository.py#L29-L30) esegue `SELECT * FROM config` in `GET /config` (letto dalle impostazioni Admin). Salvare i payload JSON di Meteo (`~35–45 KB`/città) e Cinema in una tabella dedicata mantiene `config` pulita, consente chiavi fino a 160 caratteri e potatura LRU `O(1)` per namespace. *(I backup `auto_backup.sh` sono dinamici via reflection e includeranno automaticamente la 64ª tabella senza modifiche).*
2. **Blocco 4 (`PERF-007`)**: `2` indici compositi additivi (`CREATE INDEX IF NOT EXISTS`) per paginazione keyset `O(log N)`:
   - `ix_events_data_inizio_id` su `events (data_inizio DESC, id DESC)`;
   - `ix_feedback_reports_created_id` su `feedback_reports (created_at DESC, id DESC)`.
   - *(Per `tasks` esiste già `tasks_pkey (id)` e `ix_tasks_user_id`; per `habit_log` esiste già `idx_habit_log_habit_date (habit_id, data_riferimento)` → **nessuna migrazione** per Blocchi 1, 3 e 5).*
- **Passi sui dati post-deploy**: **nessuno script dati obbligatorio** dopo il deploy (la tabella `external_service_cache` si popola automaticamente al primo accesso; nessun backfill richiesto).

---

## 📊 Misure Baseline "Prima" (Sola Lettura su `test-smart`, 28/12/2026)

| Endpoint / Area | Stato Attuale ("Prima") | Righe `test-smart` | Query SQL | Tempo / Peso | Problema da Risolvere |
| :--- | :--- | :---: | :---: | :---: | :--- |
| `GET /admin/events` | Lista intera senza limiti | `458` | `3` | `391,0 ms` · `199,7 KB` (`18,0 KB` GZip) | Cresce all'infinito, filtri/ordinamento lato client |
| `GET /admin/tasks` | Lista intera senza limiti | `33` | `3` | `174,4 ms` · `12,6 KB` (`2,4 KB` GZip) | Cresce all'infinito, filtri/ordinamento lato client |
| `GET /feedback/reports` | Lista intera + `OFFSET` | `1` | `1` | `66,3 ms` | Usa `.offset()` (`repository.py:50`) |
| `GET /habit-log?habit_id=2` | Lista intera senza limiti | `22` | `1` | `58,5 ms` · `1,6 KB` (`0,2 KB` GZip) | Con 3 anni di abitudini giornaliere = `1.095+` righe per apertura modale |
| Meteo / Cinema / GCal | Cache solo RAM / `urlopen` | `config`: `8`, `user_google_auth`: `3` | — | `502`/`503`/`429`/`400` se provider down | Nessuna copia persistente né data dell'ultimo dato valido in UI |
| `main.tsx` + `useSocial.ts` | `refetchOnWindowFocus: true`, `staleTime: 0` | — | — | Tempesta di GET al ritorno app | Satura le 6 connessioni APK anche su switch app brevi |

---

## 🔧 BLOCCO 1 — Serie TV e Gesti Android *(Commit 1)*

> **Regola TDD obbligatoria per tutti e 4 i punti**: per ogni punto si scrive **prima un test automatico che riproduce il difetto e fallisce sul codice attuale**, poi si applica la correzione e si verifica che il test diventi verde.

### 1.1 Spunte Lampeggianti (Episodi, Batch & Stesso Episodio Toccato Più Volte)
- **Precisazione 1 (approvata)**: dopo l'ultima operazione sulla serie viene eseguito **un solo** ricaricamento, **anche se una richiesta fallisce**. In caso di errore di una richiesta, **torna indietro solo la spunta fallita** (non le altre spunte riuscite o in volo), con un messaggio chiaro all'utente.
- **Cause esatte individuate**:
  1. In [`useEpisodeWatchMutations.ts`](file:///c:/Users/Fabrizio/Desktop/app/smart/v14/frontend/src/hooks/mutations/useEpisodeWatchMutations.ts#L131-L137) (`batchToggleEpisodesWatchedMutation.onSuccess`) e [`L229-L232`](file:///c:/Users/Fabrizio/Desktop/app/smart/v14/frontend/src/hooks/mutations/useEpisodeWatchMutations.ts#L229-L232) (`markAllEpisodesWatchedMutation.onSuccess`), viene chiamata `resetAndInvalidateSeriesBulk` **senza controllare** se ci sono ancora operazioni in coda per quella serie (`countPendingEpisodeMutationsForSeries > 0`), e `markAllEpisodesWatchedMutation` non incrementa il contatore burst.
  2. In [`seriesCacheUpdates.ts`](file:///c:/Users/Fabrizio/Desktop/app/smart/v14/frontend/src/hooks/mutations/seriesCacheUpdates.ts#L324-L342) e [`L375-L379`](file:///c:/Users/Fabrizio/Desktop/app/smart/v14/frontend/src/hooks/mutations/seriesCacheUpdates.ts#L375-L379), `applyCanonicalEpisodeMutationSuccess` controlla `pendingBefore <= 1` per `summary` e `diaryNext`, ma **non** controlla se esistono altre mutazioni pendenti sullo **stesso `episode_id`** (stesso episodio toccato più volte a raffica).
  3. In caso di errore durante un burst, `rollbackSeriesEpisodeMutation` non ripristinava chirurgicamente la sola spunta fallita, e in un batch con `failedIds` annullava anche episodi già riusciti.
  4. **Offline & chiusura app a metà burst**: se l'app viene chiusa a metà burst, lo stato ottimistico parziale in IndexedDB va riallineato alla riapertura con **una sola** riconciliazione finale.
- **Correzione progettata**:
  1. Estendere [`seriesEpisodeQueue.ts`](file:///c:/Users/Fabrizio/Desktop/app/smart/v14/frontend/src/hooks/mutations/seriesEpisodeQueue.ts) con `pendingByEpisode: Map<number, number>` + `needsBulkReconcileOnDrain: boolean`, registrando anche `markAllEpisodesWatchedMutation`.
  2. In `batchToggleEpisodesWatchedMutation.onSuccess` e `markAllEpisodesWatchedMutation.onSuccess`: **zero refetch** finché `remainingPending > 0`; solo allo svuotamento (`remainingPending === 0`) parte **UNA sola** riconciliazione leggera (`invalidateQueries`, senza `resetQueries` che smontino il diario).
  3. In `applyCanonicalEpisodeMutationSuccess`: aggiorna `detail(seriesTmdbId)` e `['trackers', 'upcoming']` per `response.id` **solo se `episodePendingAfter === 0`**.
  4. **Errori (ripristino della sola spunta fallita + 1 solo ricaricamento finale)**: se E2 fallisce in un burst `E1, E2, E3`, torna indietro **solo `E2`** (se `episodePendingAfter === 0`), mostra un messaggio chiaro, non lancia refetch finché restano operazioni in coda e fa **UN solo** ricaricamento al termine dell'ultima operazione. Nei batch con fallimento parziale (`failedIds`) ripristina solo gli `episode_id` falliti e fa **1 solo** ricaricamento finale.
  5. **Offline & chiusura app a metà**: marcatore persistente `vita_series_pending_reconcile_v1` in `localStorage` mentre `pending > 0`, rimosso a drenaggio completato; al riavvio online / fine svuotamento `syncEngine.ts`, esegue **1 solo** riallineamento finale.
- **Test TDD (prima rosso, poi verde)**: `frontend/src/hooks/mutations/v15_9_19_episode_burst.test.ts`.

### 1.2 Confronto `shadow` con Lettura Unica `REPEATABLE READ`, Contatore Saltati & Tutela Pool
- **Precisazioni 2 & 3 (approvate)**:
  - **Riga `dirty` ANTERIORE alla riconciliazione = errore vero**: viene sempre registrata come differenza reale in `series_progress_mismatch_log` e **non viene mai saltata**. Si salta (contando nei saltati) **solo** ciò che ha `marked_at` strettamente successivo all'avvio della riconciliazione.
  - **Tutela pool connessioni (mai 2 connessioni simultanee per richiesta)**: prima di aprire la connessione breve `REPEATABLE READ READ ONLY`, la sessione `db` rilascia la propria connessione al pool (`db.commit()` / `db.rollback()` su PostgreSQL), così ogni richiesta detiene al massimo **1 sola connessione alla volta**, rientrando pienamente nei limiti della `v15.9.16`. Rilancio obbligatorio della **prova di carico da 100 richieste concorrenti in modalità `shadow`** su `test-smart`.
- **Correzione progettata** (zero modifiche a trigger, calcolo, `series_progress_mismatch_log` o criteri di promozione):
  1. In [`series_progress_reader.py`](file:///c:/Users/Fabrizio/Desktop/app/smart/v14/backend/domains/trackers/series_progress_reader.py): cattura `reconcile_cutoff` via `CLOCK_TIMESTAMP()` del server PostgreSQL (zero clock-skew), riconcilia su `db` in `READ COMMITTED`, rilascia la connessione di `db` e apre la connessione breve separata `isolation_level="REPEATABLE READ", postgresql_readonly=True` per leggere `legacy_map`, `user_series_progress` e `user_series_progress_dirty` nello stesso snapshot `S`.
  2. Eventuali righe `dirty` in `S` con `marked_at <= reconcile_cutoff` sono trattate come **errore reale** (mai saltate); solo righe con `marked_at > reconcile_cutoff` innescano 1 retry e, se ancora modificate dopo il retry (`marked_at > reconcile_cutoff_2`), saltano solo quella serie incrementando `series_progress_shadow_skipped` in `Config`.
  3. [`series_progress_router.py`](file:///c:/Users/Fabrizio/Desktop/app/smart/v14/backend/domains/admin/series_progress_router.py), [`adminSeriesProgressApi.ts`](file:///c:/Users/Fabrizio/Desktop/app/smart/v14/frontend/src/api/adminSeriesProgressApi.ts) e [`AdminSeriesProgressCard.tsx`](file:///c:/Users/Fabrizio/Desktop/app/smart/v14/frontend/src/components/admin/health/AdminSeriesProgressCard.tsx): espongono e mostrano i confronti saltati (`7 gg` e `totale`).
- **Test TDD (prima rosso, poi verde)**: `backend/tests/test_pg17_shadow_repeatable_read_v15_9_19.py` (concorrenza, bug reale, dirty anteriore = errore reale non saltato, dirty successiva oltre retry = saltata e contata, picco `1` connessione/richiesta + prova di carico 100 req in modalità `shadow`).

### 1.3 Home Serie TV — *"I prossimi da guardare"* Sempre Subito Sotto l'Header
- **Precisazione 4 (approvata)**: riancora sempre a **"I prossimi da guardare"** entrando o tornando da qualsiasi punto. **Uniche eccezioni**: (1) aprendo un dettaglio dallo **storico** e chiudendolo, torno esattamente dov'ero; (2) uscendo dall'app per **`< 60 secondi`**, la posizione non cambia; (3) **mai** mentre sto scorrendo, **neanche per inerzia**.
- **Risposta alla domanda *"È una regressione della v15.9.15?"***:
  **SÌ, è in gran parte una regressione introdotta dalla `v15.9.15` (commit `8f7f0287`, [`useDiaryHistoryScroll.ts`](file:///c:/Users/Fabrizio/Desktop/app/smart/v14/frontend/src/mobile/components/trackers/series/diary/hooks/useDiaryHistoryScroll.ts))**, combinata a un difetto strutturale preesistente di [`MobileTVSeriesDiarySlide.tsx`](file:///c:/Users/Fabrizio/Desktop/app/smart/v14/frontend/src/mobile/components/trackers/series/MobileTVSeriesDiarySlide.tsx):
  1. `userHasScrolledManuallyRef` veniva avvelenato dallo `scroll` asincrono post-`rAF` di `alignToAnchor()`, bloccando il riallineamento a `120ms`.
  2. Quando `scrollTop` cadeva a `0`, lo scroll infinito in cima (`currentScroll <= 80`) caricava altri `50` episodi sopra l'ancora.
  3. Tornando dalla Ricerca dopo mutazioni/reset, `if (isInitialLoading) return <Skeleton />` smontava il `<div ref={scrollContainerRef}>` lasciando `isInitialAlignDoneRef = true`: al rimontaggio ripartiva a `scrollTop = 0`.
- **Correzione progettata**:
  1. `relative` su `scrollContainerRef`, rilevazione rimontaggio nodo DOM, rilevazione interazione fisica reale (`touchstart`/`pointerdown`/`wheel`) + stato inerzia (`isUserScrollingRef` attivo fino a `scrollend` o `350ms` di quiete).
  2. `ResizeObserver` sul blocco storico sopra `anchorRef`: finché la vista è ancorata e l'utente non sta scorrendo, ogni crescita sopra l'ancora mantiene `scrollTop = anchor.offsetTop` a `0px` sotto l'header.
  3. In [`MobileTVSeriesView.tsx`](file:///c:/Users/Fabrizio/Desktop/app/smart/v14/frontend/src/mobile/views/MobileTVSeriesView.tsx): riancora su ingresso/ritorno da qualsiasi punto (Ricerca, Catalogo, Statistiche, Liste, Random, cambio slide `0/2 → 1`, background `≥ 60s`), **tranne** dettaglio aperto dallo storico (ripristina posizione esatta) e assenza app `< 60s`.
- **Test TDD (prima rosso, poi verde)**: `frontend/src/mobile/components/trackers/series/diary/v15_9_19_diary_anchor.test.tsx`.

### 1.4 Gesto "Indietro" Android dai Bordi (Zona Dinamica di Sistema, 3 Pulsanti & Tutte le 11 Aree)
- **Precisazioni 5 & 6 (approvate)**:
  - **Zona bordi dinamica di sistema (non 32 px fissi)**: [`MainActivity.java`](file:///c:/Users/Fabrizio/Desktop/app/smart/v14/frontend/android/app/src/main/java/com/smartagenda/app/MainActivity.java) legge `WindowInsetsCompat.Type.systemGestures()` (`left`/`right` in CSS `px` via `density`) e li propaga live a `window.__VITA_SYSTEM_GESTURE_INSETS__` (`0px` con navigazione a **3 pulsanti**, larghezza reale regolata dall'utente con i **gesti**).
  - **Audit `useBackHandler` (99 occorrenze verificate)**: confermato che **nessuna pagina** registra un back handler permanente; aggiunta guardia automatica nei test + verifica scorrimento normale su **tutte e 11 le aree** (con gesti attivi e con 3 pulsanti).
- **Correzione progettata**:
  1. Listener `ViewCompat.setOnApplyWindowInsetsListener` in [`MainActivity.java`](file:///c:/Users/Fabrizio/Desktop/app/smart/v14/frontend/android/app/src/main/java/com/smartagenda/app/MainActivity.java).
  2. Esportazione `getActiveBackHandlerCount()`, `hasActiveBackHandler()`, `getLastBackExecutedAt()` in [`backButtonManager.ts`](file:///c:/Users/Fabrizio/Desktop/app/smart/v14/frontend/src/utils/backButtonManager.ts).
  3. Helper centralizzato **`frontend/src/mobile/hooks/touchSwipeGuard.ts`** (bordi dinamici sinistro/destro, `touchcancel`, multi-touch, check `currentTarget.contains(target)` per portali, `getActiveBackHandlerCount()`, cooldown `400ms` post-back) collegato su tutte e **11 le superfici swipe** (7 viste `useMobileHorizontalSlidePages` + briefing Home + Ora al Cinema + Streaming + Calendario Statistiche).
- **Test TDD (prima rosso, poi verde)**: `frontend/src/mobile/hooks/v15_9_19_touch_swipe_guard.test.ts`.

---

## 🌐 BLOCCO 2 — `PERF-005`: Resilienza Servizi Esterni (Meteo, Cinema, Google Calendar) *(Commit 2)*

- **Architettura unificata**:
  1. **Migrazione additiva** `external_service_cache` + helper centralizzato **`backend/core/external_cache.py`**:
     - Cache a 2 livelli (RAM + PostgreSQL `external_service_cache` tramite `run_with_db_in_thread`, zero connessioni DB occupate durante le chiamate HTTP).
     - Lock single-flight per chiave (`KeyedAsyncLocks`), timeout HTTP uniforme (`connect=5s, read=12s, write=5s, pool=5s`), potatura LRU automatica per namespace (max `100` voci/namespace).
     - Su errore di rete, timeout, `429` o `5xx` del provider esterno: serve automaticamente l'**ultima copia valida salvata** (anche dopo riavvio container!) con metadati `from_cache: true`, `stale: true`, `cached_at: <ISO UTC>` (formattata in `Europe/Rome` in UI).
  2. **Meteo Open-Meteo** ([`weather/service.py`](file:///c:/Users/Fabrizio/Desktop/app/smart/v14/backend/domains/weather/service.py), [`weather/history.py`](file:///c:/Users/Fabrizio/Desktop/app/smart/v14/backend/domains/weather/history.py), [`weather/schemas.py`](file:///c:/Users/Fabrizio/Desktop/app/smart/v14/backend/domains/weather/schemas.py)):
     - Forecast (`TTL 30m`) e History (`TTL 12h`) su `external_cache.py`.
     - **Precisazione 8 (approvata)**: filtrare ore e giorni già passati in `Europe/Rome` quando si servono dati da cache; oltre **`24 ore`** di età mostrare **"Previsioni non disponibili"** con `"Riprova"` (mai dati vecchi di oltre 24h).
     - Campi opzionali retrocompatibili `from_cache`, `stale`, `cached_at` (+ `updated_at` valorizzato alla data reale dei dati) e badge UI discreto con data/ora italiana quando `stale === true`.
  3. **Cinema ComingSoon** ([`trackers/cinema_service.py`](file:///c:/Users/Fabrizio/Desktop/app/smart/v14/backend/domains/trackers/cinema_service.py), [`cinema_schemas.py`](file:///c:/Users/Fabrizio/Desktop/app/smart/v14/backend/domains/trackers/cinema_schemas.py), [`movie_router.py`](file:///c:/Users/Fabrizio/Desktop/app/smart/v14/backend/domains/trackers/movie_router.py)):
     - `fetch_province_cinemas_and_movies`, `fetch_movie_showtimes`, `fetch_cinema_schedule` (`TTL 2h`) su `external_cache.py`.
     - **Precisazione 7 (approvata)**: orari validi **solo per la loro data italiana (`Europe/Rome`)**, mai mostrare gli orari di ieri come attuali. Se per oggi non c'è nulla di valido in cache, mostrare **"Orari di oggi non disponibili"** con **"Riprova"**.
     - Campi opzionali `from_cache`, `stale`, `cached_at`, `valid_for_date` (+ header `X-Vita-Cache-Stale`/`X-Vita-Cached-At`/`X-Vita-Valid-Date` su `/movie/{idf}` per retrocompatibilità array `v15.9.18`).
  4. **Google Calendar** ([`google_calendar/service.py`](file:///c:/Users/Fabrizio/Desktop/app/smart/v14/backend/domains/google_calendar/service.py), [`router.py`](file:///c:/Users/Fabrizio/Desktop/app/smart/v14/backend/domains/google_calendar/router.py), [`schemas.py`](file:///c:/Users/Fabrizio/Desktop/app/smart/v14/backend/domains/google_calendar/schemas.py)):
     - Sostituzione di `urllib.request.urlopen` (`L72`) con `httpx.Client` a timeout controllato (`connect=5s, read=10s`).
     - Salvataggio in `external_service_cache` (`gcal_sync`, `user:{id}`) dei metadati dell'ultima sincronizzazione riuscita (`last_synced_at`, `cached_events_count`, `last_sync_warning`).
     - **Precisazione 9 (approvata)**: elimina la riga in cache quando l'utente si **scollega** o **elimina l'account**; sincronizzazione protetta da lock per utente e salvataggio atomico/idempotente così una sincronizzazione interrotta non perde né duplica mai eventi.
     - Fallback `200 OK` con data ultima sincronizzazione valida se Google non risponde + sostituzione `window.confirm` con `useConfirm()`.
- **Test**: `backend/tests/test_external_resilience_v15_9_19.py` (cache RAM → svuotamento RAM → sopravvivenza da DB dopo riavvio → fallback stale-on-error con data su Meteo, Cinema e Google Calendar) + test upgrade/rollback migrazione `external_service_cache` su `test-smart` + Vitest rendering badge data stale.

---

## 📱 BLOCCO 3 — `PERF-006`: Guardie `"Riprova"`, Storico Abitudini a Pagine & Rete Multi-Dispositivo *(Commit 3)*

### 3.1 Guardia Universale `"Riprova"` / Offline `paused`
- Estrazione di un hook condiviso **`frontend/src/hooks/ui/useQueryLoadGuard.ts`** (generalizzando [`useWatchCalendarLoadGuard.ts`](file:///c:/Users/Fabrizio/Desktop/app/smart/v14/frontend/src/hooks/trackers/useWatchCalendarLoadGuard.ts), che diventa un sottile wrapper) + componente compatto **`QueryLoadIssueBanner`** (messaggio chiaro + pulsante `"Riprova"` che forza `onlineManager.setOnline(true)` + `cancelQueries` + `refetch`).
- Applicazione a tutti i punti scoperti emersi dall'audit:
  - [`MobileHabitLogsHistory.tsx`](file:///c:/Users/Fabrizio/Desktop/app/smart/v14/frontend/src/mobile/components/modals/routine/MobileHabitLogsHistory.tsx), [`HabitDetailModal.tsx`](file:///c:/Users/Fabrizio/Desktop/app/smart/v14/frontend/src/components/day/HabitDetailModal.tsx), [`RoutineDetailModal.tsx`](file:///c:/Users/Fabrizio/Desktop/app/smart/v14/frontend/src/components/day/RoutineDetailModal.tsx);
  - [`PersonDetailModal.tsx`](file:///c:/Users/Fabrizio/Desktop/app/smart/v14/frontend/src/components/trackers/shared/detail/PersonDetailModal.tsx) e [`MobilePersonDetailModal.tsx`](file:///c:/Users/Fabrizio/Desktop/app/smart/v14/frontend/src/mobile/components/trackers/shared/detail/MobilePersonDetailModal.tsx);
  - [`MediaTagModal.tsx`](file:///c:/Users/Fabrizio/Desktop/app/smart/v14/frontend/src/components/trackers/shared/detail/MediaTagModal.tsx) e [`MobileMediaTagModal.tsx`](file:///c:/Users/Fabrizio/Desktop/app/smart/v14/frontend/src/mobile/components/trackers/shared/detail/MobileMediaTagModal.tsx);
  - [`MobileCinemaScheduleModal.tsx`](file:///c:/Users/Fabrizio/Desktop/app/smart/v14/frontend/src/mobile/components/trackers/movies/cinema/MobileCinemaScheduleModal.tsx), [`MobileCinemaShowtimesView.tsx`](file:///c:/Users/Fabrizio/Desktop/app/smart/v14/frontend/src/mobile/components/trackers/movies/cinema/MobileCinemaShowtimesView.tsx), [`MobileMovieUpcomingSlide.tsx`](file:///c:/Users/Fabrizio/Desktop/app/smart/v14/frontend/src/mobile/components/trackers/movies/MobileMovieUpcomingSlide.tsx);
  - [`ShoppingArchivePricesTab.tsx`](file:///c:/Users/Fabrizio/Desktop/app/smart/v14/frontend/src/components/archive/shopping/ShoppingArchivePricesTab.tsx) (collega finalmente `summariesError`, `paused` e `refetchSummaries` a `ArchiveTableContainer`) e [`useShoppingArchivePageLogic.ts`](file:///c:/Users/Fabrizio/Desktop/app/smart/v14/frontend/src/components/archive/shopping/useShoppingArchivePageLogic.ts) (guardia `paused` per tutte le 4 tab Archivio Spesa).

### 3.2 Storico Abitudini Paginato a Cursore (`GET /habit-log/page`)
- **Precisazione 10 (approvata)**: serie consecutive (streak), totali, percentuali e calendari abitudini vanno **sempre calcolati su TUTTO lo storico**, mai sulle sole 30 voci caricate in memoria dalla pagina corrente.
- **Backend** ([`habit_log_router.py`](file:///c:/Users/Fabrizio/Desktop/app/smart/v14/backend/domains/habits/habit_log_router.py), [`habit_log_service.py`](file:///c:/Users/Fabrizio/Desktop/app/smart/v14/backend/domains/habits/habit_log_service.py), [`habit_log_repository.py`](file:///c:/Users/Fabrizio/Desktop/app/smart/v14/backend/domains/habits/habit_log_repository.py)):
  - Mantiene invariato `GET /habit-log` per retrocompatibilità `v15.9.18` e range calendario.
  - Aggiunge `GET /habit-log/page?habit_id=...&limit=30&cursor=...` (`def` sincrono, keyset `(data_riferimento DESC, id DESC)` sull'indice già esistente `idx_habit_log_habit_date`, cursore invalido → riparte da pagina 1, risposta `{ items, next_cursor, has_more, total_count }`, `2` query SQL costanti `O(1)`, **0 migrazioni**).
- **Frontend** ([`useHabitLogs.ts`](file:///c:/Users/Fabrizio/Desktop/app/smart/v14/frontend/src/hooks/useHabitLogs.ts)): `useInfiniteQuery` (`limit = 30`, `signal`, `enabled: Boolean(habitId)`, `staleTime: 5 min`) con `"Carica precedenti"` e guardia `"Riprova"`.

### 3.3 Meno Aggiornamenti Inutili Tornando nell'App (Multi-Dispositivo, Cambio Giorno & Amicizie)
- **Precisazioni 11, 12 & 13 (approvate)**:
  - **Ritorno dopo ≥ 60 secondi (Precisazione 11)**: aggiorna **tutte le query attive a schermo con `staleTime` scaduta** (`refetchQueries({ type: 'active', stale: true })`, non un elenco fisso). Se ci sono operazioni in coda (`outbox`) o mutazioni in volo (`isMutating() > 0`), **rimanda** l'aggiornamento alla fine delle operazioni invece di saltarlo.
  - **Cambio di giorno (Precisazione 12)**: le viste ferme su *"oggi"* passano automaticamente al nuovo giorno; una data diversa scelta manualmente dall'utente resta invariata.
  - **Richiesta di amicizia accettata (Precisazione 13)**: compare subito nella lista amici di chi l'ha accettata (aggiornamento immediato + refetch attivo `friends` e `pending`).
- **Implementazione**: `refetchOnWindowFocus: false` in [`main.tsx`](file:///c:/Users/Fabrizio/Desktop/app/smart/v14/frontend/src/main.tsx#L27), `staleTime: 3 min` + `signal` in [`useSocial.ts`](file:///c:/Users/Fabrizio/Desktop/app/smart/v14/frontend/src/hooks/useSocial.ts), nuovo hook **`useCrossDeviceResumeSync.ts`** (gestisce assenza `≥ 60s`, rimando su mutazioni/outbox e cambio di giorno a mezzanotte), propagazione uniforme di **`AbortSignal` (`signal`)**.
- **Test**: `backend/tests/test_habit_log_cursor_v15_9_19.py` + Vitest su `useQueryLoadGuard`, `useCrossDeviceResumeSync` (`< 60s`, `≥ 60s`, rimando, cambio giorno), accettazione amicizia immediata e guardie `"Riprova"`.

---

## 🛠️ BLOCCO 4 — `PERF-007`: Pagine Admin Paginate dal Server & Privacy Testi Altrui *(Commit 4)*

- **Precisazioni 14–21 (approvate)**:
  - **14. Selezione multipla ed eliminazione**: indica sempre quante righe sono coinvolte e se sono solo quelle caricate; mai eliminare righe non mostrate senza dirlo esplicitamente.
  - **15. Ordinamento su ogni colonna**: keyset composito `(sort_col, id)` con gestione rigorosa di valori uguali e vuoti/`NULL`, zero righe saltate o ripetute.
  - **16–17. Privacy lato SERVER (`"***"`)**: per eventi e attività di altri utenti (`user_id != current_user.id`), il server maschera con `"***"` titolo, descrizione, luogo e ogni testo personale su **tutti** gli endpoint nuovi e vecchi (`v15.9.18`), esportazioni e dettagli. I miei restano visibili.
  - **18. Ricerca e ordinamento per titolo anti-deduzione**: ricerca sui testi e ordinamento per titolo valgono solo sui propri elementi, impedendo di dedurre testi altrui.
  - **19. Metadati e anomalie senza leak**: restano visibili utente, date, categoria, stato, priorità e tipo di anomalia (mai il contenuto testuale).
  - **20. Modifiche Admin su elementi altrui**: titolo e testi personali non modificabili in UI e rifiutati lato server (mai salvare `"***"` al posto del titolo reale); altri campi modificabili.
  - **21. Audit sola lettura altre sezioni Admin**: censire in sola lettura note, abitudini, umore, Time Capsule, messaggi, ricerca globale, log e consegnare l'elenco (senza modificarli ora).
- **Migrazione additiva**: `2` indici compositi `IF NOT EXISTS` (`ix_events_data_inizio_id`, `ix_feedback_reports_created_id`).
- **Backend** (`backend/domains/admin/data_grid_service.py` + `feedback/repository.py` senza `.offset()`):
  - `GET /admin/events/page` + mascheramento anche su `GET /admin/events` e `PATCH /admin/events/{id}`;
  - `GET /admin/tasks/page` + mascheramento anche su `GET /admin/tasks` e `PATCH /admin/tasks/{id}`;
  - `GET /feedback/reports/page` + rimozione `.offset()` in `feedback/repository.py:50` + KPI SQL.
- **Frontend Admin Desktop**: aggiornamento Eventi, Attività e Segnalazioni con cursore, campi testuali altrui in sola lettura `"***"`, conteggi espliciti sulle selezioni/eliminazioni, `AbortSignal`, `"Riprova"`, `useConfirm()` e file snelli `< 300` righe.
- **Test**: `backend/tests/test_admin_pagination_v15_9_19.py` (ordinamento su ogni colonna con valori uguali/vuoti, mascheramento `"***"` su endpoint vecchi/nuovi, anti-deduzione ricerca/ordinamento, rifiuto modifica testi altrui, `O(1)` SQL, upgrade + rollback indici, compatibilità `v15.9.18`).

---

## 🛡️ BLOCCO 5 — Test Automatici Regole, `PERFORMANCE_GUIDE.md` & Audit Finale *(Commit 5)*

1. **Suite di Test Automatici delle Regole**:
   - **Backend** (`backend/tests/test_performance_rules_guard_v15_9_19.py`):
     - Zero `.offset(` in `backend/domains/`;
     - Zero `AT TIME ZONE` in SQL in `backend/domains/`;
     - Zero `urllib.request.urlopen` sincrono in `backend/domains/`;
     - Conferma guardia `async def` + `Session` (esatte 9 route Serie TV in allowlist) e migrazioni senza privilegi elevati;
     - Budget query SQL `O(1)` (`assert_constant_sql_queries`) su `/habit-log/page`, `/admin/events/page`, `/admin/tasks/page`, `/feedback/reports/page`, `/sync/year`, `/shopping/batches/page`, `/trackers/movies/summary`, `/trackers/series/summary`.
   - **Frontend** (`frontend/src/tests/performanceRulesGuard.test.ts`):
     - Zero `<input type="number"` in `frontend/src/`;
     - `refetchOnWindowFocus: false` verificato in `frontend/src/main.tsx`;
     - Ogni vista che usa `useMobileHorizontalSlidePages` collega `onTouchCancel`;
     - Guardia anti-regressione su nuovi `window.alert(` / `window.confirm(` (con allowlist esplicita dei pochi file legacy non toccati, da svuotare gradualmente).
2. **Aggiornamento [`docs/PERFORMANCE_GUIDE.md`](file:///c:/Users/Fabrizio/Desktop/app/smart/v14/docs/PERFORMANCE_GUIDE.md)**:
   - Consolida in forma sintetica le lezioni apprese tra `v15.9.16` e `v15.9.19` (worker Uvicorn e lock per chiave, cursori opachi con reset a pagina 1, bulk idempotenti + offline 403, `REPEATABLE READ` shadow snapshot + contatore salti, ancoraggio deterministico con `ResizeObserver`, guardia gesto Android edge-back su portali/bordi, cache persistente `external_service_cache` con data ultimo dato valido, resume cross-dispositivo intelligente, guardie automatiche in CI/test).
3. **Audit Finale Confrontato con l'Audit del 25/12/2026 (`v15.9.15`)**:
   - Report comparativo punto-per-punto delle 7 voci dell'audit del 25/12 (`Audit #1`..`#7`) + le nuove aree verificate (`v15.9.16`–`v15.9.19`).
   - Qualsiasi problema minore emerso nell'audit viene registrato in [`docs/BACKLOG.md`](file:///c:/Users/Fabrizio/Desktop/app/smart/v14/docs/BACKLOG.md) (e **non** corretto in `v15.9.19`), lasciando la roadmap pulita per la `v15.10.0` (Libri).

---

## ✅ Checklist Prestazioni & Robustezza (`docs/PERFORMANCE_GUIDE.md`) — Stima di Piano

- [ ] **1. Richieste HTTP all'apertura**:
  - Home Serie TV: invariate (`3` chiamate visibili: `summary`, `diary/next`, `diary/history`); **0 GET intermedie** durante burst di spunte + **1 sola** riconciliazione finale.
  - Rientro nell'app `< 60s`: **`0` chiamate** (oggi raffica `refetchOnWindowFocus: true`); rientro `≥ 60s`: **1–3 chiamate** per la sola vista attiva.
  - Modali Abitudine/Persona/Tag/Cinema: `enabled: isOpen` + `AbortSignal` (`signal`) su tutte le query; zero chiamate 1-per-elemento.
- [ ] **2. Query SQL per endpoint**:
  - `GET /habit-log/page`: `2` query `O(1)` costanti (`page` + `count`), zero `OFFSET`.
  - `GET /admin/events/page` e `/admin/tasks/page`: `≤ 4` query `O(1)` costanti (`page` + `selectinload` + aggregati SQL), zero `OFFSET`, date in `Europe/Rome`.
  - `GET /feedback/reports/page`: `2` query `O(1)` costanti (`page` + `GROUP BY status`), zero `OFFSET`.
  - `shadow` Serie TV: confronto atomico in 1 connessione breve `REPEATABLE READ READ ONLY` senza toccare la sessione richiesta.
- [ ] **3. Misure con molti dati (`test-smart`)**:
  - `GET /admin/events/page?limit=50`: atteso `≤ 60 ms`, `~3 KB` GZip (da `391 ms` / `18,0 KB` GZip per 458 righe).
  - `GET /admin/tasks/page?limit=50`: atteso `≤ 40 ms`, `~2 KB` GZip (da `174 ms`).
  - `GET /habit-log/page?limit=30`: atteso `≤ 30 ms`, `~0,3 KB` GZip anche con `1.000+` log storici.
  - *(Benchmark pesanti su `stress_series` solo dopo le 22:00 se richiesti; misure ordinarie su `test-smart`.)*
- [ ] **4. Prova limite 6 connessioni (APK Android)**:
  - Disattivazione `refetchOnWindowFocus: true` + `staleTime` su `useSocial` + resume selettivo riducono drasticamente la contesa sui 6 socket WebView; nessun prefetch o storm al cambio app blocca la vista a schermo.
- [ ] **5. Prova server / API esterna lenta o assente**:
  - Meteo, Cinema e Google Calendar servono l'ultimo dato valido da `external_service_cache` (anche dopo riavvio server) mostrando la data/ora italiana dell'ultimo aggiornamento valido.
  - Zero falsi `"0"`, zero `"Caricamento..."` infiniti (`"Riprova"` attivo anche su `paused` / timeout su Abitudini, Persone, Tag, Cinema, Archivio Spesa, Griglie Admin), `0px` di layout shift.
- [ ] **6. Database, Segreti & Post-Deploy**:
  - `2` migrazioni solo additive (`external_service_cache` + `2` indici `IF NOT EXISTS`), testate in upgrade + rollback con `alembic-test.bat` (ruolo non privilegiato `vita_test`), zero segreti (`python scripts/scan_secrets.py --all-tracked` = `0`), nessun passo manuale dati post-deploy necessario.
