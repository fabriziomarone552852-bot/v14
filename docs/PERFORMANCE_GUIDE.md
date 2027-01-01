# ⚡ Guida Pratica a Prestazioni, Rete, Robustezza, Privacy & UI (Vita)

Questa guida raccoglie in regole brevi e obbligatorie le lezioni imparate sul campo tra la `v15.9.9` e la `v15.9.19`.  
Vale per **tutta l'applicazione** (Agenda, Spesa, Archivio, Notifiche, Social, Admin e tutti i Trackers, presenti e futuri), su **PC** e sull'**APK Android**.

---

## 1. DATI

### 1.1 Elenchi leggeri `1:1`, dettaglio su richiesta, storici a pagine con cursore
- **Regola**: L'apertura di una sezione carica solo un riepilogo `1:1` leggero per elemento (contatori, stato, date chiave, soli campi usati da card e filtri: **mai** array `1:N` come episodi/sessioni/lotti, **mai** trame/descrizioni lunghe o commenti). I dettagli pesanti si scaricano solo all'apertura della singola scheda su una query key separata (`['<dominio>', '<entità>-detail', id]`, fuori dal prefisso del catalogo e con limite LRU se persistita offline). Tutti gli storici, diari, feed, log e griglie Admin che crescono nel tempo usano **paginazione a cursore keyset lato server** (`useInfiniteQuery` / paginazione con cursore opaco, **mai `OFFSET`**, sola 1ª pagina salvata in IndexedDB). Un cursore non valido o scaduto deve far ripartire in sicurezza dalla pagina 1 (`cursor_reset: true`) senza mai generare `500`.
- **Esempio reale (`v15.9.9` / `v15.9.17` / `v15.9.19`)**: `GET /trackers/movies/summary` ha ridotto il catalogo Film di `dana.darc` (`762` film) da `971,6 KB` a `306,3 KB` GZip (`-68,5%`); lo storico scontrini (`/shopping/inventory-batches/paged`), i log abitudini (`/habit-log/page`, mantenendo streak/totali/calendari calcolati sull'intero storico) e le griglie Admin (`/admin/events/page`, `/admin/tasks/page`, `/feedback/reports/page`) scorrono a cursore keyset `O(1)` senza mai usare `OFFSET`.

### 1.2 Azioni rapide con risposta completa, `0 GET`, code anti-lampeggio e bulk idempotenti
- **Regola**: Sui comandi frequenti (spunte visto/fatto, avanzamento pagine, voti, preferiti), la UI si aggiorna subito in RAM a `0ms` (`onMutate` con rollback in `onError`) e il server restituisce nella risposta della mutazione la riga di riepilogo aggiornata (più l'eventuale voce di storico), applicata direttamente in cache in `onSuccess` **senza `invalidateQueries` in `onSettled` (`0 GET`)**. Aggiungere una **coda FIFO per singola entità** *solo* quando l'utente può toccare più volte di fila lo stesso elemento in pochi decimi di secondo: nessun ricaricamento intermedio finché restano operazioni pendenti sull'entità o sullo stesso item, **un solo** riallineamento finale allo svuotamento (anche dopo errore) con rollback chirurgico della sola azione fallita. Le azioni multiple (elimina/sposta/copia) usano un solo endpoint transazionale e idempotente (per differenza su copia/sposta); eventuali errori `403` nella coda offline rimuovono l'operazione vietata con messaggio chiaro evitando loop infiniti.
- **Esempio reale (`v15.9.17` / `v15.9.19`)**: La spunta Serie TV traccia `pendingByEpisode` e `pendingBySeries` in `seriesEpisodeQueue.ts`: anche con raffiche o tocchi ripetuti sullo stesso episodio la UI non lampeggia mai, ripristina la sola spunta fallita e lancia 1 solo riallineamento alla fine; `POST /shopping/items/bulk-move` e `bulk-copy` lavorano per differenza saltando gli articoli già presenti.

### 1.3 Statistiche calcolate in SQL; conteggi pre-calcolati solo se le misure li giustificano
- **Regola**: Le statistiche e i conteggi non devono **mai** caricare in memoria Python migliaia di oggetti ORM: vanno calcolati in SQL con un numero costante `O(1)` di query (`GROUP BY`, `COUNT`, `SUM`, window functions, CTE ricorsive) escludendo gli elementi rimossi (`INNER JOIN` con la tabella di tracking utente). Una tabella di **conteggi pre-calcolati con trigger** (Livello 3) si introduce **solo** se le misure reali dopo l'ottimizzazione SQL mostrano ancora tempi fuori soglia — e in quel caso richiede dati indipendenti dalla data, trigger minimali con interruttore d'emergenza, modalità `shadow` (confrontata in uno snapshot unico `REPEATABLE READ READ ONLY` su connessione breve dopo aver rilasciato la sessione principale, trattando righe `dirty` anteriori alla riconciliazione come errori reali e contando i soli salti concorrenti successivi) / `table` (con fallback anti-500) / `legacy` e controllo notturno.
- **Esempio reale (`v15.9.11` / `v15.9.12` / `v15.9.19`)**: `GET /trackers/series/full-stats` in 8 query SQL aggregate è sceso su `100.000` episodi da `26,7 s` (`295 MB` RAM) a `1,95 s` (`6,9 MB` RAM); il confronto shadow in `series_progress_reader.py` usa una singola lettura `REPEATABLE READ READ ONLY` senza mai tenere 2 connessioni DB contemporanee per richiesta.

### 1.4 Date e ore sempre in `Europe/Rome`
- **Regola**: Nel database i timestamp si salvano in UTC, ma **ogni** raggruppamento visibile all'utente (confini di giornata *"oggi"*, filtri `start_date`/`end_date`, fasce orarie, giorni della settimana, mesi, streak, scontrini di oggi, validità orari cinema/meteo e calendari) deve essere calcolato nel fuso italiano **`ZoneInfo("Europe/Rome")`** (ora legale inclusa). Calcolare i confini UTC in Python (`rome_day_bounds_utc`) prima della query: **mai** usare `AT TIME ZONE` in SQL (rompe la parità PostgreSQL/SQLite). Escludere dalle fasce orarie gli orari sintetici importati a mezzanotte esatta (`00:00:00.000`).
- **Esempio reale (`v15.9.12` / `v15.9.17` / `v15.9.19`)**: Confini di "Scontrini di oggi", limite 90 giorni di `/tasks`, calendari visioni, filtro ore/giorni passati del Meteo e validità stretta giornaliera del Cinema operano tutti su `ZoneInfo("Europe/Rome")`.

---

## 2. RETE

### 2.1 Mai una richiesta per elemento: un solo endpoint riassuntivo
- **Regola**: Un componente lista, griglia o carosello non deve **mai** lanciare una chiamata HTTP per ciascuna riga/card (`items.map(...)` / `useQuery` dentro un elemento ripetuto), né per leggere né per azioni multiple di selezione: creare sempre **un unico endpoint batch/riassuntivo** sul backend.
- **Esempio reale (`v15.9.13.2` / `v15.9.17`)**: `GET /trackers/movies/collections-summary` ha sostituito `24` chiamate per le saghe e `GET /sync/year` ha sostituito `18` chiamate simultanee nella vista Agenda Anno con 1 sola richiesta.

### 2.2 L'APK ha al massimo 6 connessioni: prima ciò che è a schermo, poi il precaricamento
- **Regola**: La WebView Android dell'APK (e il proxy locale HTTP/1.1) dispone di **massimo 6 connessioni simultanee** verso la stessa origine. All'apertura di una schermata devono partire **solo** le 1–3 richieste necessarie a disegnare ciò che l'utente vede subito; qualsiasi `prefetchQuery` (mesi adiacenti, statistiche complete, anni vicini, sync secondarie) deve partire **solo dopo** che la vista attiva ha finito di caricare o in `requestIdleCallback`.
- **Esempio reale (`v15.9.13.2` / `v15.9.17`)**: Calendario Film e Vista Anno caricano prima il mese/anno visibile a schermo e avviano il prefetch degli adiacenti solo a caricamento concluso.

### 2.3 Richieste annullate alla chiusura, `refetchOnWindowFocus: false` & rientro selettivo multi-dispositivo
- **Regola**: Passare sempre il `signal` di TanStack Query ad `api.get(url, { ..., signal })` nelle viste navigabili (calendari, ricerche, modali, griglie) così le richieste obsolete vengono abortite subito. Ogni query legata a un modale, drawer o tab non visibile deve avere `enabled: isOpen`. In `main.tsx` **`refetchOnWindowFocus` è `false` globalmente** per evitare tempeste di GET sui 6 socket APK: l'aggiornamento multi-dispositivo avviene con `useCrossDeviceResumeSync` solo dopo **`≥ 60 secondi`** di assenza (aggiornando le sole query attive con `staleTime` scaduta, rimandando se ci sono mutazioni o outbox in corso, e avanzando a mezzanotte le sole viste ferme su *"oggi"*). Impostare sempre uno `staleTime` esplicito coerente col dato (`≥ 15 min` cataloghi, `3–5 min` inbox/agenda/social, `24h` anagrafiche/generi) ed escludere le query volatili o pesanti da `shouldPersistQuery` in [`indexedDbPersister.ts`](file:///c:/Users/Fabrizio/Desktop/app/smart/v14/frontend/src/offline/indexedDbPersister.ts).
- **Esempio reale (`v15.9.15` / `v15.9.19`)**: Disattivando `refetchOnWindowFocus` globale, alzando `staleTime` di `useSocial` a 3 minuti e delegando il riallineamento a `useCrossDeviceResumeSync`, i brevi passaggi tra app su smartphone generano `0` richieste inutili mentre le modifiche fatte da PC compaiono rientrando dopo 60s.

---

## 3. SERVER

### 3.1 Unico worker Uvicorn: mai DB sincrono in `async def`, tutela pool e lock per chiave
- **Regola**: Il backend in produzione gira su **un singolo worker Uvicorn** (nel `lifespan` girano lo scheduler promemoria a 60s e il controllo notturno `04:15`: **vietato aumentare `--workers`** finché quei job non saranno estratti in un processo separato). Pertanto:
  - ogni endpoint che usa SQLAlchemy sincrono (`db: Session`) senza `await` va dichiarato **`def` sincrono**;
  - una funzione `async def` (es. con `httpx.AsyncClient`) o job in background deve eseguire DB/CPU in **`asyncio.to_thread`** (`run_with_db_in_thread` / `run_cpu_in_thread`) **senza mai tenere aperta una sessione DB durante le chiamate HTTP esterne**;
  - l'autenticazione (`get_current_app_user`) rilascia subito la sessione (`0` connessioni trattenute dopo il check utente), `/health` usa un pool dedicato e i doppi tocchi paralleli su PostgreSQL vanno protetti con lock ref-counted (`KeyedAsyncLocks` / `KeyedThreadLocks`, mai rimossi mentre in uso) e `SAVEPOINT` atomici.
- **Esempio reale (`v15.9.16`)**: Eliminando le sessioni DB durante l'attesa HTTP e introducendo semafori `get_db` + `KeyedThreadLocks` / `KeyedAsyncLocks`, la prova di carico da 100 richieste contemporanee miste con TMDB lento su PostgreSQL 17 chiude con `0` errori `QueuePool limit` e `/health` sempre reattivo.

### 3.2 Servizi esterni con timeout, cache persistente, validità temporale e anti-SSRF
- **Regola**: Nessuna funzione dell'app deve rispondere `HTTP 500` se un servizio esterno (TMDB, Open-Meteo, ComingSoon, Google Calendar, Google/Apple/Open Library/Big Book) è lento o irraggiungibile. Ogni integrazione esterna deve avere: (1) client HTTP non bloccante (`httpx`, **mai `urllib.request.urlopen`**) con timeout esplicito (`connect=5s, read=10–12s`), (2) cache persistente a 2 livelli (RAM + tabella `external_service_cache` o `config` con potatura LRU e single-flight lock), (3) fallback sull'ultima copia valida mostrando in UI la data/ora italiana dell'ultimo dato valido — **nel rispetto della validità temporale** (mai orari Cinema di ieri, mai Meteo vecchio `> 24h` o con ore/giorni già passati; su scollegamento/eliminazione account pulire sempre la cache utente), (4) per download da URL arbitrari (`POST /media/fetch-url`), validazione anti-SSRF su host/IP/redirect (rifiuto IP privati/loopback/link-local) e lettura in streaming con limite byte massimo.
- **Esempio reale (`v15.9.13` / `v15.9.19`)**: `external_cache.py` + `external_service_cache` proteggono Meteo, Cinema e Google Calendar (sincronizzazione atomica anti-duplicati); `media/service.py` blocca IP privati/LAN/redirect locali e tronca in streaming oltre 25 MB.

---

## 4. INTERFACCIA

### 4.1 Mai falsi `"0"` e mai caricamenti infiniti: cerchio in sovraimpressione e `"Riprova"`
- **Regola**: Finché una richiesta non ha restituito i dati reali, **non mostrare mai `"0 elementi"`**. Nessun caricamento può restare attivo all'infinito: usare sempre l'hook condiviso `useQueryLoadGuard` + `QueryLoadIssueBanner` (gestisce `isError`, stato `fetchStatus === 'paused'` offline su Capacitor e timeout rete lenta) mostrando nello stesso spazio il pulsante **`"Riprova"`** che riattiva `onlineManager`, annulla richieste bloccate e rilancia il fetch. Vietati `window.alert()` e `window.confirm()`: usare sempre `ConfirmDialog` (`useConfirm()`) e banner inline.
- **Esempio reale (`v15.9.15` / `v15.9.19`)**: Calendari visioni, modali Abitudini/Persone/Tag/Cinema, Archivio Spesa e Griglie Admin mostrano overlay senza spostamento e `"Riprova"` anche in stato `paused`.

### 4.2 Zero layout shift, ancoraggio deterministico & gesti Android sicuri
- **Regola**: Indicatori di caricamento ed errori vanno sempre in **overlay assoluto** (`0px` layout shift) + `placeholderData`. Nelle liste con caricamento verso l'alto compensare `scrollTop` in `useLayoutEffect` e, quando la vista deve restare ancorata a una sezione (es. *"I prossimi da guardare"*), usare `ResizeObserver` rispettando sempre scorrimento manuale e inerzia (`touchstart`/`wheel` + quiete `scrollend`). Tutte le superfici swipe mobile devono passare da **`touchSwipeGuard.ts`**: ignorare tocchi nella zona bordi dinamica di sistema Android (`WindowInsetsCompat.Type.systemGestures()`, `0px` con navigazione a 3 pulsanti), tocchi annullati (`onTouchCancel`), multi-touch, portali esterni e modali con back handler attivo.
- **Esempio reale (`v15.9.15` / `v15.9.19`)**: `MainActivity.java` propaga live gli inset di sistema a `touchSwipeGuard.ts` su tutte e 11 le aree swipe mobile, eliminando cambi slide accidentali sul gesto "Indietro" Android; la Home Serie TV resta ancorata su *"I prossimi da guardare"* in ogni rientro (preservando la posizione solo da dettaglio storico o assenza `< 60s`).

### 4.3 Prima di creare un componente, riusare quelli esistenti
- **Regola**: Cercare sempre i componenti, hook e animazioni già presenti nell'app (e in [`docs/TRACKERS_STYLE_GUIDE.md`](file:///c:/Users/Fabrizio/Desktop/app/smart/v14/docs/TRACKERS_STYLE_GUIDE.md)) prima di crearne di nuovi. Su mobile usare sempre `SelectModalDialog` / `MobileModalSelect` per i menu, `useFadeScrollbar` (`.fade-scrollbar`) senza doppie barre annidate, e `type="text" inputMode="decimal"` con [`decimalUtils.ts`](file:///c:/Users/Fabrizio/Desktop/app/smart/v14/frontend/src/utils/decimalUtils.ts) (mai `<input type="number">`).
- **Esempio reale (`v15.9.15` / `v15.9.19`)**: Riuso di `DatePicker`, `ChevronDown`, `HorizontalTagStrip`, `useQueryLoadGuard` / `QueryLoadIssueBanner`, `ConfirmDialog` e `useFadeScrollbar` su tutta l'app.

### 4.4 Android Edge-to-Edge & Aree di Sicurezza Mobile (`MobileFullscreenModalShell`)
- **Regola**: Su Android (`targetSdk >= 35`, Pixel e Android 10–16) l'app usa edge-to-edge con `EdgeToEdge.enable(...)` in `MainActivity.java`, `viewport-fit=cover` in `index.html` e il plugin built-in Capacitor 8 `SystemBars` (`insetsHandling: 'css'`, `initialViewportFitValueHint: 'cover'`, `style: 'LIGHT'`).
  - **Ordine obbligatorio in `MainActivity.java` (anti-ActionBar/splash)**: chiamare **SEMPRE** `super.onCreate(savedInstanceState)` **PRIMA** di `EdgeToEdge.enable(...)` e di qualsiasi accesso a `getWindow().getDecorView()`. `BridgeActivity` passa da `AppTheme.NoActionBarLaunch` (con `@drawable/splash`) a `AppTheme.NoActionBar` dentro `super.onCreate()`; toccare il `DecorView` prima fa comparire la ActionBar nativa con lo splash deformato in alto. Anche `AppTheme.NoActionBarLaunch` in `styles.xml` deve dichiarare `windowActionBar=false`, `windowNoTitle=true` e `postSplashScreenTheme`.
  - **Vietato** registrare `ViewCompat.setOnApplyWindowInsetsListener` su `decorView` in `MainActivity.java`: sovrascrive il listener di Capacitor `SystemBars` facendo sparire sia i margini delle barre di sistema sia il ridimensionamento della tastiera (`IME`). Gli inset dei gesti laterali (`systemGestures`) vanno letti da una vista sentinella `0×0` in `android.R.id.content`.
  - **Unica fonte di verità CSS (`index.css`) e gestore icone barra di stato (`statusBarManager.ts`)**: usare sempre `--vita-safe-top/right/bottom/left` (`max(env(...), var(--safe-area-inset-*))` → zero doppio margine anche su WebView `< 140`) e le classi `.pt-safe-top`, `.pb-safe-bottom`, `.px-safe-x`, `.safe-dialog-viewport`, `.safe-sheet-max-h`. Il colore delle icone della barra di stato è gestito esclusivamente da [`statusBarManager.ts`](file:///c:/Users/Fabrizio/Desktop/app/smart/v14/frontend/src/utils/statusBarManager.ts) (stack per priorità/LIFO collegato a `MobileFullscreenModalShell`): icone bianche + `StatusBarPhotoScrim` (`pointer-events-none`) su schermate con foto/testata scura; icone scure su schermate chiare o foto mancante.
  - **Modali mobile full-screen e barre inferiori**: usare sempre [`MobileFullscreenModalShell`](file:///c:/Users/Fabrizio/Desktop/app/smart/v14/frontend/src/mobile/components/common/MobileFullscreenModalShell.tsx) con un **unico proprietario** (`shell` oppure `child`) per ogni bordo (`topSafeArea`, `bottomSafeArea`, `horizontalSafeArea`). Le barre inferiori fisse (es. `MobileTrackerPaginationDots`) devono estendere lo sfondo fino al bordo fisico dello schermo tenendo i controlli sopra `--vita-safe-bottom`.
- **Esempio reale (`v15.9.19.1` / `v15.9.19.2`)**: Spostato `EdgeToEdge.enable(...)` dopo `super.onCreate()` eliminando la fascia ActionBar/splash in alto, estesa fino in fondo la barra bianca dei puntini dei Trackers e centralizzato il colore delle icone status bar con `statusBarManager.ts` + `StatusBarPhotoScrim`.

---

## 5. DATABASE

### 5.1 Migrazioni solo additive, compatibili con il rollback e senza privilegi superuser
- **Regola**: Ogni migrazione Alembic deve restare compatibile con `rollback_proxmox.sh` verso l'immagine precedente (**Expand / Contract**): **solo modifiche additive** (`CREATE TABLE IF NOT EXISTS`, `CREATE INDEX IF NOT EXISTS`, `ADD COLUMN` nullable o con `SERVER DEFAULT`; eventuali `DROP`/`RENAME` solo in una versione successiva con `if_exists=True`). Verificare duplicati prima di nuovi `UNIQUE`. Poiché `vita_app` (prod) e `vita_test` (test) **non sono superuser**, sono vietate in Alembic tutte le istruzioni privilegiate (`CREATE EXTENSION`, `ALTER SYSTEM`, `CREATE/ALTER ROLE`, `COPY ... PROGRAM`). Collaudare sempre `downgrade` + `upgrade` su `test-smart` tramite `alembic-test.bat` e mantenere **un solo head Alembic**.
- **Esempio reale (`v15.9.14` / `v15.9.19`)**: Le migrazioni `i7d8e9f0a1b2` (`external_service_cache`) e `j8e9f0a1b2c3` (indici compositi Admin) si applicano e si annullano senza errori con il ruolo non privilegiato `vita_test` e mantengono 100% compatibilità con i client `v15.9.18`.

---

## 6. PRIVACY & PERMESSI (CROSS-UTENTE & ADMIN)

### 6.1 Mascheramento lato server (`***`) e blocco cambio proprietario in Admin
- **Regola**: Anche per gli account `SuperUser`, i testi personali di altri utenti (`user_id != current_user.id`) nelle viste di gestione Admin — Eventi, Attività, Abitudini/Routine, Countdown, Liste Media `private`, Citazioni e note personali degli acquisti Spesa — devono essere **mascherati lato server con `"***"`** su **tutti** gli endpoint (nuovi `/page` e legacy). Ricerca testuale e ordinamento sui campi mascherati si applicano solo agli elementi propri/condivisi (anti-deduzione). Il server deve **rifiutare con `403`** qualsiasi tentativo di: modificare campi testuali altrui (mai salvare `"***"` nel DB), cambiare `user_id`/proprietario, assegnare categorie di un altro utente, cambiare visibilità a liste private altrui o trasferire gruppi non orfani. Le conferme di eliminazione Admin mostrano conteggi per proprietario e numero di attività collegate **senza mai esporre titoli**.
- **Esempio reale (`v15.9.19`)**: `data_grid_privacy.py` e i router Admin proteggono tutti i 9 endpoint Admin con mascheramento `"***"` (verificato da test canarino su tutte le risposte, vecchie e nuove) e restituiscono `403` su cambio proprietario/testi anche da client `v15.9.18` o coda offline.

### 6.2 Controlli per `id`, backup/export riservati e isolamento sociale
- **Regola**: Ogni endpoint Admin deve richiedere esplicitamente `require_superuser`; le operazioni ad alto impatto su **backup DB, ripristino ed export seed** devono usare la dependency dedicata **`require_backup_admin`**, che controlla rigorosamente `user.id` (mai `username`, default `1,2` configurabile via `PRIVILEGED_BACKUP_ADMIN_IDS`) e impedisce agli altri SuperUser di modificare, resettare password, disattivare o purgare gli account protetti (`403` + controlli nascosti in UI). Fuori dall'Admin valgono sempre l'isolamento stretto per proprietario/membro/amico accettato (giudizi marche personali per utente, catalogo negozi/marche modificabile solo da Admin, notifiche/push/commenti autorizzati, pool prezzi comune anonimizzato a `MM/AAAA` e ID opachi `HKDF-SHA256`).
- **Esempio reale (`v15.9.18` / `v15.9.19`)**: I 7 endpoint `/admin/maintenance/database-*`, `dump-seeds` e `download-seeds-zip` richiedono `require_backup_admin`; i giudizi marche vivono in `shopping_user_brand_judgments` isolati per utente.

---

## 7. TEST AUTOMATICI DELLE REGOLE (ANTI-REGRESSIONE)

Le regole critiche sono presidiate da test automatici che **falliscono** se una modifica futura introduce violazioni (le poche eccezioni legacy sono dichiarate in allowlist esplicite e motivate):
- **Backend — [`test_performance_rules_guard_v15_9_19.py`](file:///c:/Users/Fabrizio/Desktop/app/smart/v14/backend/tests/test_performance_rules_guard_v15_9_19.py)** e **[`test_async_db_routes_v15_9_16.py`](file:///c:/Users/Fabrizio/Desktop/app/smart/v14/backend/tests/test_async_db_routes_v15_9_16.py)**: vietano nuovi `.offset(`, `AT TIME ZONE`, `urllib.request.urlopen`, `async def` con `Session`, DDL da superuser in Alembic e nuovi endpoint `GET List[...]` senza `limit`; verificano `require_superuser` su ogni route Admin, `require_backup_admin` sui 7 endpoint backup/seed, `0` leak di testi altrui su tutti gli endpoint Admin, `O(1)` query SQL (nessun N+1 tra `N=3` e `N=18`), blocco SSRF su `/media/fetch-url` e compatibilità client precedente.
- **Test di carico e velocità PG17 in processo dedicato (OBBLIGATORI)**: i test di carico da 100 richieste concorrenti (`test_pg17_100_concurrent_mixed_requests_with_slow_series_tmdb_and_fast_health` in `test_pg17_load_100_v15_9_16.py` e `test_pg17_100_concurrent_requests_in_shadow_mode_pool_safe` in `test_pg17_shadow_repeatable_read_v15_9_19.py`) e il benchmark statistiche 500 libri / 5000 sessioni (`test_block5_pg17_o1_queries_and_500_books_5000_sessions_benchmark` in `test_books_stats_oracle_pg17_block5_v15_10_0.py`, tutti marcati `@pytest.mark.load_pg17`) mantengono le **stesse richieste e le stesse soglie** (`/health < 500 ms`, benchmark 500 libri `< 2000 ms`), ma nella suite normale compaiono esplicitamente come `SKIPPED` indicando il comando da eseguire **subito dopo** in un processo Python pulito e separato (senza altro in esecuzione):
  ```powershell
  $env:APP_ENV='test'; $env:RUN_PG17_LOAD_TESTS='1'; python -m pytest backend/tests/test_pg17_load_100_v15_9_16.py backend/tests/test_pg17_shadow_repeatable_read_v15_9_19.py backend/tests/test_books_stats_oracle_pg17_block5_v15_10_0.py -k "100_concurrent or 500_books_5000_sessions_benchmark" -v
  ```
- **Frontend — [`performanceRulesGuard.test.tsx`](file:///c:/Users/Fabrizio/Desktop/app/smart/v14/frontend/src/tests/performanceRulesGuard.test.tsx)** e **[`mobileSafeAreaGuard.test.tsx`](file:///c:/Users/Fabrizio/Desktop/app/smart/v14/frontend/src/tests/mobileSafeAreaGuard.test.tsx)**: vietano con **zero eccezioni** qualsiasi `<input type="number">` e qualsiasi `window.alert`/`window.confirm`/`window.prompt` (o `alert`/`prompt`/`confirm("...")` nativo), oltre a vietare raffiche `.map(... api.get/fetch)`, viste swipe senza `onTouchCancel`, nuovi loader `"Caricamento"` senza `"Riprova"`/gestione errore, listener `WindowInsets` sul `decorView` di `MainActivity.java`, usi sparsi di `env(safe-area-inset-*)` e nuovi modali mobile a tutto schermo privi di `MobileFullscreenModalShell` / margini safe-area; verificano `refetchOnWindowFocus: false` in `main.tsx` e il mascheramento UI per SuperUser non autorizzati ai backup.

---

## 8. ✅ Checklist Obbligatoria (Nel Piano e Prima di `"PRONTO PER LA BUILD"`)

Per **ogni nuova sezione** e per **ogni rifacimento importante** (a partire da `v15.10.0` Libri), questa tabella va compilata **due volte**:
1. **Nel piano in `docs/plans/`** (con i valori attesi/progettati prima di scrivere codice);
2. **Nel messaggio finale prima di `"PRONTO PER LA BUILD"`** (con i numeri reali misurati su `test-smart`, ricordando che i benchmark pesanti su `stress_series` si lanciano **solo dopo le 22:00**).

```markdown
### Checklist Prestazioni, Robustezza & Privacy
- [ ] **1. Richieste HTTP all'apertura**: ___ chiamate totali (elenco: `...`). Zero chiamate 1-per-elemento, zero query per modali/tab chiusi (`enabled: isOpen`), `AbortSignal` (`signal`) collegato, `refetchOnWindowFocus: false` rispettato.
- [ ] **2. Query SQL per endpoint**: ___ query costanti `O(1)` su `/summary` (o lista/pagina), ___ su `/stats` (verificato che con 3 o 18+ elementi il numero di query non cambia; zero `OFFSET`, zero ORM nelle statistiche, date/ore in `Europe/Rome`).
- [ ] **3. Misure con molti dati (`test-smart`)**: tempo risposta `___ ms` e peso `___ KB GZip` su utente ricco (`dana.darc` / dataset alto volume).
- [ ] **4. Prova limite 6 connessioni (APK Android)**: i dati visibili a schermo partono per primi e non restano mai in coda dietro `prefetchQuery`, immagini o sync secondarie.
- [ ] **5. Prova server / API esterna lenta o assente**: zero falsi `"0"`, zero `"Caricamento..."` infiniti (`"Riprova"` anche in stato `paused`), `0px` di spostamento layout, fallback `external_service_cache` con data/ora italiana e limiti di validità rispettati.
- [ ] **6. Privacy, Permessi & Test Regole**: isolamento proprietario/amici verificato, testi altrui in Admin mascherati `"***"` con blocco cambio proprietario `403`, backup/export protetti da `require_backup_admin`, suite guardie regole verdi (`test_performance_rules_guard_v15_9_19.py` + `performanceRulesGuard.test.tsx`).
- [ ] **7. Database, Segreti & Post-Deploy**: 1 solo head Alembic, migrazione solo additiva compatibile con rollback testata con `alembic-test.bat` (non-superuser), `scan_secrets.py --all-tracked` = `0` segreti, eventuale sezione `"DOPO IL DEPLOY — PASSI OBBLIGATORI"` con verifica `"TUTTO OK"`.
```
