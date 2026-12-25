# ⚡ Guida Pratica a Prestazioni, Rete, Robustezza & UI (Vita)

Questa guida raccoglie in regole brevi e obbligatorie le lezioni imparate sul campo tra la `v15.9.9` e la `v15.9.15`.  
Vale per **tutta l'applicazione** (Agenda, Spesa, Archivio, Notifiche, Social, Admin e tutti i Trackers, presenti e futuri), su **PC** e sull'**APK Android**.

---

## 1. DATI

### 1.1 Elenchi leggeri `1:1`, dettaglio su richiesta, storici a pagine con cursore
- **Regola**: L'apertura di una sezione carica solo un riepilogo `1:1` leggero per elemento (contatori, stato, date chiave, soli campi usati da card e filtri: **mai** array `1:N` come episodi/sessioni/lotti, **mai** trame/descrizioni lunghe o commenti). I dettagli pesanti si scaricano solo all'apertura della singola scheda su una query key separata (`['<dominio>', '<entità>-detail', id]`, fuori dal prefisso del catalogo e con limite LRU se persistita offline). Tutti gli storici, diari, feed e archivi che crescono nel tempo usano **paginazione a cursore lato server** (`useInfiniteQuery`, **mai `OFFSET`**, sola 1ª pagina salvata in IndexedDB).
- **Esempio reale (`v15.9.9` / `v15.9.13`)**: `GET /trackers/movies/summary` ha ridotto il catalogo Film di `dana.darc` (`762` film) da `971,6 KB` a `306,3 KB` GZip (`-68,5%`), spostando trama, cast esteso, citazioni e recensioni su `['trackers', 'movie-detail', tmdbId]` (offline 7 giorni, LRU 25 schede); lo storico visioni (`/trackers/diary/history`) e l'archivio notifiche (`/interactions?before_id=...`) scorrono a cursore senza mai rallentare anche con 80.000+ righe.

### 1.2 Azioni rapide con risposta completa e `0 GET` successive
- **Regola**: Sui comandi frequenti (spunte visto/fatto, avanzamento pagine, voti, preferiti), la UI si aggiorna subito in RAM a `0ms` (`onMutate` con rollback in `onError`) e il server restituisce nella risposta della mutazione la riga di riepilogo aggiornata (più l'eventuale voce di storico), applicata direttamente in cache in `onSuccess` **senza `invalidateQueries` in `onSettled` (`0 GET`)**. Aggiungere una **coda FIFO per singola entità** *solo* quando l'utente può toccare più volte di fila lo stesso elemento in pochi decimi di secondo.
- **Esempio reale (`v15.9.9.1` / `v15.9.13`)**: La spunta degli episodi Serie TV usa risposte canoniche `0 GET` **con** coda FIFO per serie (perché si spuntano molti episodi consecutivi; in caso di errore a coda piena marca `dirtyAfterError` e riallinea a fine coda). La spunta `"Visto"` di un Film usa invece la sola risposta canonica `0 GET` su `summary` + `movie-detail` **senza** coda FIFO, perché su un film non avvengono tocchi ripetuti a raffica.

### 1.3 Statistiche calcolate in SQL; conteggi pre-calcolati solo se le misure li giustificano
- **Regola**: Le statistiche e i conteggi non devono **mai** caricare in memoria Python migliaia di oggetti ORM: vanno calcolati in SQL con un numero costante `O(1)` di query (`GROUP BY`, `COUNT`, `SUM`, window functions) escludendo gli elementi rimossi dalla libreria (`INNER JOIN` con la tabella di tracking utente). Una tabella di **conteggi pre-calcolati con trigger** (Livello 3) si introduce **solo** se le misure reali dopo l'ottimizzazione SQL mostrano ancora tempi fuori soglia per via di migliaia di figli aggiornati anche da fonti esterne — e in quel caso richiede dati indipendenti dalla data, trigger minimali con interruttore d'emergenza, modalità `shadow` / `table` (con fallback automatico anti-500) / `legacy` e controllo notturno.
- **Esempio reale (`v15.9.11` / `v15.9.12`)**: Riscrivendo `GET /trackers/series/full-stats` in 8 query SQL aggregate senza ORM, il tempo su `100.000` episodi è sceso da `26,7 s` (`295 MB` RAM) a `1,95 s` (`6,9 MB` RAM). La tabella `user_series_progress` è stata introdotta solo per il riepilogo/diario Serie TV (validata da stress test 100k), mentre per Film e altri moduli senza migliaia di figli esterni è vietata.

### 1.4 Date e ore sempre in `Europe/Rome`
- **Regola**: Nel database i timestamp si salvano in UTC, ma **ogni** raggruppamento visibile all'utente (confini di giornata *"oggi"*, filtri `start_date`/`end_date`, fasce orarie, giorni della settimana, mesi, streak e calendari) deve essere calcolato nel fuso italiano **`ZoneInfo("Europe/Rome")`** (ora legale inclusa). Raggruppare per ora UTC in SQL e convertire in Python (o calcolare i confini UTC con `rome_day_bounds_utc` prima della query): **mai** usare `AT TIME ZONE` in SQL (rompe la parità PostgreSQL/SQLite). Escludere dalle fasce orarie gli orari sintetici importati a mezzanotte esatta (`00:00:00.000`).
- **Esempio reale (`v15.9.12` / `v15.9.13`)**: Una visione alle `00:30` italiane del `1° agosto` (`22:30 UTC` del `31 luglio`) finiva nel mese e nel giorno sbagliati; con i bucket orari UTC convertiti in `Europe/Rome` e l'esclusione delle mezzanotti sintetiche degli import CSV, fasce orarie, calendari e record di Serie TV e Film coincidono al minuto con l'orologio dell'utente.

---

## 2. RETE

### 2.1 Mai una richiesta per elemento: un solo endpoint riassuntivo
- **Regola**: Un componente lista, griglia o carosello non deve **mai** lanciare una chiamata HTTP per ciascuna riga/card (`items.map(...)` / `useQuery` dentro un elemento ripetuto), né per leggere né per azioni multiple di selezione: creare sempre **un unico endpoint batch/riassuntivo** sul backend.
- **Esempio reale (`v15.9.13.2`)**: La scheda *Saghe & Collezioni* lanciava `24` richieste `GET /trackers/movies/{id}/extras` in parallelo all'apertura dei Film; sostituendole con l'unico endpoint batch `GET /trackers/movies/collections-summary` (con cache a 7 giorni), il traffico all'apertura è sceso da 24 chiamate a 1.

### 2.2 L'APK ha al massimo 6 connessioni: prima ciò che è a schermo, poi il precaricamento
- **Regola**: La WebView Android dell'APK (e il proxy locale HTTP/1.1) dispone di **massimo 6 connessioni simultanee** verso la stessa origine. All'apertura di una schermata devono partire **solo** le 1–3 richieste necessarie a disegnare ciò che l'utente vede subito; qualsiasi `prefetchQuery` (mesi adiacenti, statistiche complete, anni vicini, sync secondarie) deve partire **solo dopo** che la vista attiva ha finito di caricare o in `requestIdleCallback`.
- **Esempio reale (`v15.9.13.1` / `v15.9.13.2`)**: Sull'APK Android il Calendario Visioni Film restava bloccato su `"Caricamento..."` perché le chiamate delle saghe e dei mesi adiacenti occupavano tutti i 6 socket lasciando in coda il mese visibile; dando priorità esclusiva al mese a schermo e spostando i prefetch a caricamento completato (e `full-stats` in idle dalla Dashboard), l'apertura è diventata immediata.

### 2.3 Richieste annullate alla chiusura, `staleTime` adeguato, nessuna query per finestre chiuse
- **Regola**: Passare sempre il `signal` di TanStack Query ad `api.get(url, { ..., signal })` nelle viste navigabili (calendari, ricerche, tab) così le richieste obsolete vengono abortite subito. Ogni query legata a un modale, drawer o tab non visibile deve avere `enabled: isOpen` (zero chiamate a finestra chiusa). Impostare sempre uno `staleTime` esplicito coerente col dato (`≥ 15 min` cataloghi con `refetchOnWindowFocus: false`, `3–5 min` inbox/agenda, `24h` anagrafiche/generi) ed escludere le query volatili o pesanti da `shouldPersistQuery` in [`indexedDbPersister.ts`](file:///c:/Users/Fabrizio/Desktop/app/smart/v14/frontend/src/offline/indexedDbPersister.ts).
- **Esempio reale (`v15.9.13.1` / `v15.9.15`)**: Nelle Statistiche Mobile la query del calendario visioni partiva anche a calendario chiuso e senza `AbortSignal`; aggiungendo `enabled: isOpen` e `signal`, aprendo le Statistiche parte 1 sola richiesta invece di 3 e scorrendo rapidamente `Dic → Nov → Ott` le risposte vecchie vengono cancellate restando sempre sul mese giusto.

---

## 3. SERVER

### 3.1 Mai lavoro sincrono su DB o chiamate esterne bloccanti dentro endpoint `async`
- **Regola**: Il backend in produzione gira su **un singolo worker Uvicorn** (perché nel `lifespan` girano lo scheduler promemoria a 60s e il controllo notturno delle `04:15`: **vietato aumentare `--workers`** finché quei job non saranno estratti in un processo dedicato). Pertanto:
  - un endpoint che usa SQLAlchemy sincrono (`db: Session`) senza `await` deve essere dichiarato **`def` sincrono** (così FastAPI lo esegue nel threadpool senza bloccare l'event loop);
  - se una funzione `async def` (es. con `httpx.AsyncClient`) o un job in background deve eseguire query/commit SQLAlchemy o parsing pesanti, deve incapsularli in **`await asyncio.to_thread(...)`** con una guardia in memoria che impedisca esecuzioni duplicate in parallelo.
- **Esempio reale (`v15.9.13.1`)**: Il backfill delle durate episodi girava sull'event loop rallentando le altre richieste API delle Statistiche Mobile; isolandolo in `asyncio.to_thread` con un `set` delle serie già in sync e cooldown di 6 ore (`runtime_backfill_guard.py`), non rallenta più nessuna richiesta concorrente.

### 3.2 Servizi esterni con timeout, cache e alternativa se non rispondono
- **Regola**: Nessuna funzione dell'app deve rispondere `HTTP 500` se un servizio esterno (TMDB, Google Books, Apple Books, Open Library, Big Book, Open-Meteo, ComingSoon) è lento o irraggiungibile. Ogni chiamata esterna deve avere: (1) **timeout esplicito e uniforme** (`5–12s`), (2) **cache** (RAM + tabella `config` su DB per i dati condivisi, così sopravvive ai riavvii), (3) **fallback sull'ultima copia salvata** (o risposta vuota degradata con avviso chiaro nei log che includa il tipo/motivo dell'errore).
- **Esempio reale (`v15.9.13`)**: Quando TMDB andava in `ConnectTimeout`, `GET /trackers/movies/genres` e `/providers` restituivano `500` bloccando i filtri; con `tmdb_resilience.py` (cache 24h in RAM + `config` e fallback automatico all'ultima copia salvata in caso di errore TMDB), i filtri continuano a funzionare anche a TMDB spento.

---

## 4. INTERFACCIA

### 4.1 Mai falsi `"0"` e mai caricamenti infiniti: cerchio in sovraimpressione e `"Riprova"`
- **Regola**: Finché una richiesta non ha restituito i dati reali, **non mostrare mai `"0 elementi"`** (nascondere il badge o mostrare stato neutro). Nessun caricamento può restare attivo all'infinito: gestire sempre errore (`isError`), richiesta in pausa offline su Capacitor (`fetchStatus === 'paused'` con `networkMode: 'offlineFirst'`) e timeout di rete lenta spegnendo lo spinner e mostrando nello stesso spazio un messaggio compatto con il pulsante **`"Riprova"`**.
- **Esempio reale (`v15.9.13.1` / `v15.9.13.2` / `v15.9.15`)**: Aprendo il Calendario Film compariva per un istante `"0 film"` e su rete bloccata `"Caricamento..."` restava per sempre; ora il contatore appare solo a dati ricevuti, durante l'attesa compare il solo cerchio `LoadingIcon` in sovraimpressione sulla griglia e, dopo pochi secondi senza risposta o in stato `paused`, `useWatchCalendarLoadGuard` mostra `"Riprova"` lasciando frecce mese e chiusura sempre cliccabili.

### 4.2 Nessuno spostamento del layout; sezioni pesanti disegnate dopo
- **Regola**: Indicatori di caricamento ed errori non devono mai inserirsi sopra o dentro il flusso spostando in basso il contenuto (`0px` di layout shift): usare sempre un **overlay assoluto** sopra l'area interessata + `placeholderData` nei cambi pagina/mese. Nelle liste a scorrimento verso l'alto compensare `scrollTop` in `useLayoutEffect` prima del paint (con auto-riempimento una pagina alla volta se la lista iniziale non riempie lo schermo). Nelle viste mobile ricche di grafici o elenchi lunghi, montare subito l'intestazione/riepilogo e differire al frame successivo i grafici pesanti o troncare gli elenchi lunghi alle prime `5` voci con *"Mostra tutte (N)"*.
- **Esempio reale (`v15.9.13.1` / `v15.9.15`)**: Nel Diario Serie TV Mobile l'utente risale nello storico scorrendo verso l'alto senza che l'episodio osservato si muova di `1px`; nelle Statistiche Serie TV Mobile il montaggio a due frame + `StarRating` statico + prime 5 voci nel *Cimitero delle Serie* ha eliminato lo scatto iniziale su smartphone.

### 4.3 Prima di creare un componente, riusare quelli esistenti
- **Regola**: Prima di introdurre un nuovo selettore, loader, freccia accordion, campo tag, scrollbar o grafico, cercare come lo stesso problema è già risolto nell'app (e in [`docs/TRACKERS_STYLE_GUIDE.md`](file:///c:/Users/Fabrizio/Desktop/app/smart/v14/docs/TRACKERS_STYLE_GUIDE.md)) e **riusare lo stesso componente, hook e animazione**. Su mobile usare sempre `SelectModalDialog` / `MobileModalSelect` per i menu e `useFadeScrollbar` (`.fade-scrollbar`) per tutti i contenitori scorrevoli (senza doppie barre annidate).
- **Esempio reale (`v15.9.15`)**: Invece di scrivere componenti nuovi, il calendario statistiche mobile ha riusato `DatePicker` (`selectionMode="month"`, `overlay={true}`) dell'Agenda, gli episodi raggruppati hanno riusato `ChevronDown` animato delle stagioni, il filtro attori/registi desktop ha riusato la striscia orizzontale di `HorizontalTagStrip` in `h-[38px]` (con menu suggerimenti esterno a `overflow-x-auto`) e `useFadeScrollbar` è stato uniformato su tutti i contenitori mobile.

---

## 5. DATABASE

### 5.1 Migrazioni solo additive, compatibili con il rollback e senza privilegi superuser
- **Regola**: Ogni migrazione Alembic deve funzionare anche se subito dopo il deploy si esegue `rollback_proxmox.sh` tornando all'immagine backend precedente (**Expand / Contract**): sono ammesse **solo modifiche additive** (`CREATE TABLE IF NOT EXISTS`, `CREATE INDEX IF NOT EXISTS`, `ADD COLUMN` nullable o con `SERVER DEFAULT`; eventuali `DROP` o `RENAME` si fanno solo in una versione successiva separata, sempre con `if_exists=True`). Prima di aggiungere un vincolo `UNIQUE` su dati esistenti, la migrazione deve controllare se esistono duplicati e, in caso affermativo, fermarsi con un messaggio chiaro senza modificare nulla. Poiché `vita_app` (produzione) e `vita_test` (test) **non sono superuser**, è vietata in Alembic qualsiasi istruzione da superuser (`CREATE EXTENSION`, `ALTER SYSTEM`, `COPY ... PROGRAM`).
- **Esempio reale (`v15.9.10.1` / `v15.9.12.1` / `v15.9.14`)**: `deploy_proxmox.sh` esegue le migrazioni in pre-flight prima di spegnere il vecchio container, salva il tag `:previous` e, in caso di rollback con `rollback_proxmox.sh`, il backend precedente si avvia regolarmente in modalità `[BOOT][COMPAT]` sul database già migrato usando il ruolo a minimo privilegio `vita_app`.

---

## 6. ✅ Checklist Obbligatoria (Nel Piano e Prima di `"PRONTO PER LA BUILD"`)

Per **ogni nuova sezione** e per **ogni rifacimento importante** (a partire da `v15.10.0` Libri), questa tabella va compilata **due volte**:
1. **Nel piano in `docs/plans/`** (con i valori attesi/progettati prima di scrivere codice);
2. **Nel messaggio finale prima di `"PRONTO PER LA BUILD"`** (con i numeri reali misurati su `test-smart`, ricordando che i benchmark pesanti su `stress_series` si lanciano **solo dopo le 22:00**).

```markdown
### Checklist Prestazioni & Robustezza
- [ ] **1. Richieste HTTP all'apertura**: ___ chiamate totali (elenco: `...`). Zero chiamate 1-per-elemento, zero query per modali/tab chiusi (`enabled: isOpen`), `AbortSignal` (`signal`) collegato.
- [ ] **2. Query SQL per endpoint**: ___ query costanti `O(1)` su `/summary` (o lista), ___ su `/stats` (verificato che con 10 o 500 elementi il numero di query non cambia; zero `OFFSET`, zero ORM nelle statistiche, date/ore in `Europe/Rome`).
- [ ] **3. Misure con molti dati (`test-smart`)**: tempo risposta `___ ms` e peso `___ KB GZip` su utente ricco (`dana.darc` / dataset alto volume).
- [ ] **4. Prova limite 6 connessioni (APK Android)**: i dati visibili a schermo partono per primi e non restano mai in coda dietro `prefetchQuery`, immagini o sync secondarie.
- [ ] **5. Prova server / API esterna lenta o assente**: zero falsi `"0"`, zero `"Caricamento..."` infiniti (compare `"Riprova"` anche in stato `paused`), `0px` di spostamento layout, fallback cache attivo sui servizi esterni.
- [ ] **6. Database, Segreti & Post-Deploy**: migrazione solo additiva compatibile con rollback e testata con ruolo non-superuser (`alembic-test.bat`), `scan_secrets.py --all-tracked` = `0` segreti, eventuale sezione `"DOPO IL DEPLOY — PASSI OBBLIGATORI"` con verifica `"TUTTO OK"`.
```
