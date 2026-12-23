# 📌 Backlog Funzionalità & Roadmap Progetto

Questo documento traccia in modo strutturato, prioritizzato e costantemente aggiornato tutte le **funzionalità aperte, in corso e pianificate** per l'applicazione **Vita**.

> 🗄️ **Storico Task Completati**: Tutte le attività completate con successo sono state archiviate e documentate in dettaglio in [`docs/BACKLOG_ARCHIVE.md`](file:///c:/Users/Fabrizio/Desktop/app/smart/v14/docs/BACKLOG_ARCHIVE.md). Il presente file contiene unicamente le attività aperte o future per garantire massima leggibilità e chiarezza operativa.

---

## 📊 Matrice di Stato Rapida (Attività Aperte & Future)

| ID | Attività / Funzionalità | Target | Ambito | Stato Backend | Stato Frontend | Priorità |
| :--- | :--- | :---: | :--- | :---: | :---: | :--- |
| **INFRA-003** | Rotazione Password DB Produzione & Spostamento Segreti fuori da `docker-compose.proxmox.yml` in `.env` non tracciato | **`v15.9.1x`** | `infra` / security | 🔴 Da Eseguire | — | 🔴 **Alta** |
| **INFRA-004** | Variante Build Android di Test (`applicationId` `.test`, nome `"Vita TEST"`) installabile accanto all'app di produzione | **`v15.9.1x`** | `mobile` / build | — | 🔴 Da Strutturare | 🟡 **Media-Alta** |
| **INFRA-005** | Utente PostgreSQL di Sola Lettura in Produzione (`pg_read_all_data`) & Valutazione Rimozione Ruolo Inutilizzato `postgre` (minuscolo) | **`v15.9.1x`** | `infra` / db | 🔴 Da Configurare | — | 🟡 **Media-Alta** |
| **INFRA-006** | Esclusione file `.env*` dall'immagine `vxame14_backend` via `.dockerignore` (coordinata con `INFRA-003` e `/opt/vita/.env`) | **`v15.9.1x`** | `infra` / security | 🔴 Da Eseguire | — | 🔴 **Alta** |
| **INFRA-007** | Endpoint dedicato `GET /health` per controlli di salute & valutazione disattivazione `/docs` in produzione | **`v15.9.1x`** | `infra` / backend | 🔴 Da Implementare | — | 🟡 **Media** |
| **INFRA-008** | Backup Sicuro Keystore Firma APK (`smartagenda.keystore`), Rimozione Credenziali da `build.gradle` & Valutazione Build Release | **`v15.9.1x`** | `mobile` / security | — | 🔴 Da Eseguire | 🔴 **Alta** |
| **TRACKERS-068** | Cache 24h Generi/Provider TMDB (Film & Serie) con Fallback Anti-500, Timeout Uniformi & Logging Esplicito Backfill Runtime | `Versione Film` | `trackers` / tmdb | 🔴 Da Implementare | — | 🟡 **Media-Alta** |
| **TRACKERS-069** | Statistiche Film (`movie_stats_service.py`): Conversione Fuso `Europe/Rome`, Esclusione Mezzanotti Sintetiche (`00:00:00.000`) da `by_hour` & Esclusione Film Rimossi | `Versione Film` | `trackers` / movies | 🔴 Da Implementare | — | 🟡 **Media-Alta** |
| **TRACKERS-070** | Valutazione Spostamento Visioni `S02` di *A tutto reality - L'isola* (`6618`) sulla Serie TMDB `8616` (*A tutto reality - Azione!*, solo su richiesta utente) | `Su Richiesta` | `trackers` / data | 🔴 Opzionale | — | 🟢 **Bassa** |
| **TRACKERS-065** | Pulizia Post-Split Serie TV (rimozione `GET /trackers/series` legacy), Job Sync Server-Side Crediti/Provider & Riepilogo Leggero Film + Notifiche | `v15.9.1x / v15.10.0` | `trackers` / performance | 🔴 Da Strutturare | 🔴 Da Implementare | 🟡 **Media-Alta** |
| **TRACKERS-056** | Homepage Trackers: Feed Update Amici (Film visti, Serie viste/completate, Libri letti, ecc.) | `v15.x` | `trackers` / social | 🔴 Da Strutturare | 🔴 Da Implementare | 🔴 **Alta** |
| **TRACKERS-051** | Possesso & Collocazione Media (Film & Libri: Piattaforma/PC/Supporto, Organizer Librerie & Scaffali, Prestiti) | `v15.x / Media` | `trackers` / media | 🔴 Da Strutturare | 🔴 Da Implementare | 🟡 **Media-Alta** |
| **TRACKERS-053** | Pagina Profilo Media per Utente (Film, Serie TV, Tracker Futuri, Liste, Preferiti & Copertine Personalizzate) | `v15.x / Media` | `trackers` / social | 🔴 Da Strutturare | 🔴 Da Implementare | 🟡 **Media-Alta** |
| **FEAT-001** | Liste Spesa: Preferite & Pinnate (`pin_status` desktop & mobile) | `v15.x` | `shopping` / lists | 🟢 Completato | 🔴 Da Implementare | 🟡 **Media-Alta** |
| **SHOPPING-004** | Ricerca & Consultazione Prezzi nel Modale Dettaglio Prodotto (per Brand) | `v15.x` | `shopping` / UI | 🔴 Da Iniziare | 🔴 Da Iniziare | 🟡 **Media-Alta** |
| **CAL-002** | Filtro Categorie Eventi nel Calendario Homepage (Menu Ingranaggio ⚙️) | `v15.x / v16` | `calendar` / UI | 🔴 Da Iniziare | 🔴 Da Iniziare | 🟡 **Media-Alta** |
| **STUDY-001** | Sezione Studio: Esami, Libri/Sbobine con Ritmo Pagine/Ora, Spaced Repetitions & Studio Libero | **`v16.0`** | `study` / planner | 🔴 Da Strutturare | 🔴 Da Implementare | 🔴 **Massima (Passo Fondamentale)** |
| **FEAT-011** | Sezione Lavoro: Turni di Lavoro (es. 8h, 12h, reperibilità 24h) su Calendario & Task Lavoro | **`v16.0`** | `work` / shifts | 🔴 Da Definire | 🔴 Da Definire | 🔴 **Massima (Passo Fondamentale)** |
| **FEAT-006** | Sezione Cibo: Hub Spesa, Ricettario, Meal Prep, Dispensa & Alert Scadenze | **`v17.0`** | `shopping` / food | 🔴 Da Strutturare | 🔴 Da Implementare | 🔴 **Massima (Passo Fondamentale)** |
| **FEAT-005** | Sezione Liste Tematiche & Personalizzate (Posti, Siti, Wishlist, Giochi, **Giardino/Piante**) | **`v18.0`** | `custom_lists` | 🟡 Parziale | 🟡 Parziale | 🔴 **Massima (Passo Fondamentale)** |
| **FIN-001** | Sezione Finanze: Gestione Finanziaria & Collegamento Bancario (Import Movimenti Conto) | `Futura` | `finance` / banking | 🔴 Da Analizzare | 🔴 Da Strutturare | 🟡 **Media-Alta** |
| **FEAT-003** | Dashboard Analytics & Storico Prezzi Spesa | `Futura` | `analytics` / shopping | 🟢 Completato | 🔴 Da Implementare | 🟢 **Bassa** |
| **AI-001** | Studio & Integrazione Intelligenza Artificiale (Voice, Breakdown, Briefing) | `Futura` | `ai` / assistant | 🔴 Da Analizzare | 🔴 Da Analizzare | 🟡 **Media-Alta (Ricerca)** |
| **HOME-001** | Widget Homepage con Oroscopo & Modale "Oggi in pillole" (Backend & UI pronti nel cassetto) | `In Pausa` | `home` / UI | 🟢 Pronto (in pausa) | 🟡 In Pausa (nel cassetto) | 🟢 **Bassa** |

*Legenda Stati:*
- 🟢 **Completato / Supportato**: Già sviluppato, presente nel DB o API pronta.
- 🟡 **In Corso / Parziale**: In fase di sviluppo o parzialmente integrato.
- 🔴 **Da Implementare / Da Iniziare**: Attività da sviluppare ex-novo.

### 🗺️ Roadmap Pianificata per Versione
- **v15.x.x (Trackers & Rifiniture)**: **Homepage Trackers** con feed aggiornamenti degli amici (`TRACKERS-056`), possesso/scaffali (`TRACKERS-051`), profili media (`TRACKERS-053`) e completamenti spesa/calendario.
- **v16.0.0 — Studio & Lavoro**: Nuovo macro-modulo **Studio** (`STUDY-001` con esami, suddivisione libri/sbobine su ritmo pagine/ora, Spaced Repetitions +1/+3/+7 giorni e studio libero) e **Lavoro** (`FEAT-011` con turni personalizzabili 8h/12h/24h su calendario e task dedicate).
- **v17.0.0 — Cibo & Cucina**: Nuovo macro-modulo **Cibo** (`FEAT-006` con Ricettario, Meal Prep settimanale, integrazione automatica lista della spesa e dashboard dispensa/scadenze).
- **v18.0.0 — Liste & Giardino Personale**: Nuovo macro-modulo **Liste** (`FEAT-005` con Posti da visitare, Link/Siti utili, Wishlist oggetti, Videogiochi, Liste libere e **Cura delle Piante / Giardino Personale**).
- **Versione Futura — Finanze**: Nuovo macro-modulo **Finanze** (`FIN-001` con gestione spese/entrate, budget e integrazione bancaria automatica dei movimenti).

---

## 📺 1. Media & Trackers (Libri, Serie TV & Funzionalità Evolutive)

> 🗄️ **Moduli Serie TV, Film, Libri & Ottimizzazioni Scalabilità Serie TV Completati**: I moduli completi delle **Serie TV**, dei **Film** e dei **Libri** (`FEAT-004 (Libri)`), tutte le standardizzazioni Trackers (`TRACKERS-062`, `TRACKERS-063` — [`docs/TRACKERS_STYLE_GUIDE.md`](file:///c:/Users/Fabrizio/Desktop/app/smart/v14/docs/TRACKERS_STYLE_GUIDE.md)) e l'intero ciclo di scalabilità fino a 100.000 episodi — **Split Catalogo & Diario Paginato** (`TRACKERS-064`, `v15.9.9`), **Query Core Scalari, Indici SQL & Calendario Visioni Raggruppato** (`PERF-002`, `v15.9.9.1`–`v15.9.10`), **Tabella Progressi Serie TV `O(1)` (`user_series_progress`) con Dirty Marking, Modalità Shadow & Diagnostica Admin** (`TRACKERS-067`, `v15.9.11`) e **Riscrittura SQL `O(1)` Statistiche Serie TV `full-stats`, Esclusione Serie Rimosse & Allineamento Fuso `Europe/Rome`** (`TRACKERS-066`, `v15.9.12`) — sono stati completati con successo e archiviati in dettaglio in [`docs/BACKLOG_ARCHIVE.md`](file:///c:/Users/Fabrizio/Desktop/app/smart/v14/docs/BACKLOG_ARCHIVE.md).

### [TRACKERS-068] Cache 24h Generi/Piattaforme TMDB, Resilienza Timeout & Log Esplicito Backfill Runtime *(Target: Futura Versione Film)*
- **Descrizione**: Durante una perdita temporanea di raggiungibilità verso `api.themoviedb.org`, `GET /trackers/movies/genres` e `GET /trackers/movies/providers` (così come gli equivalenti Serie TV) rispondono `500 Internal Server Error` (`httpx.ConnectTimeout`), e il job di backfill durate logga `Backfill runtime fallito per serie <id>:` con messaggio vuoto (poiché `str(ConnectTimeout)` è `""`):
  1. **Cache Lato Server ≥ 24h con Fallback Stale-on-Error**: memorizzare generi e provider TMDB (Film e Serie TV) per almeno 24 ore e, se TMDB non risponde al momento del rinnovo, servire l'ultima copia valida salvata (o lista vuota al primo avvio assoluto) anziché restituire errore `500`.
  2. **Timeout & Gestione Errori Uniformi**: uniformare timeout (`connect` / `read`) e cattura di `httpx.HTTPError` su tutte le chiamate TMDB del dominio `trackers`.
  3. **Log Diagnostici Espliciti nel Backfill**: registrare `f"{type(exc).__name__}: {exc!r}"` nei warning del backfill runtime e degli altri sync TMDB così che la causa del fallimento sia sempre leggibile nei log.
- **Stato**: 🔴 Da Implementare *(Backend — Target: futura versione Film)*.

### [TRACKERS-069] Statistiche Film (`movie_stats_service.py`): Fuso Orario `Europe/Rome` & Esclusione Mezzanotti Sintetiche *(Target: Futura Versione Film)*
- **Descrizione**: La verifica in sola lettura su [`backend/domains/trackers/movie_stats_service.py`](file:///c:/Users/Fabrizio/Desktop/app/smart/v14/backend/domains/trackers/movie_stats_service.py) ha confermato gli stessi problemi di fuso orario corretti in `v15.9.12` per le Serie TV:
  1. **Fuso Orario `Europe/Rome`**: `get_movie_dashboard_stats` e `get_movie_full_stats` (`normalize_period_bounds`, `by_hour`, `by_day` / `strftime("%A")`, `personal_records`, `time_trend` e `watchlist_forecast`) operano oggi in `UTC` anziché in `Europe/Rome` (ora legale compresa).
  2. **Visioni Senza Orario Reale (`00:00:00.000`)**: i film importati da Letterboxd o inseriti con sola data `YYYY-MM-DD` (salvati a `00:00:00.000 UTC` o `Europe/Rome`) vanno esclusi da `viewing_habits.by_hour` mantenendoli in giorni, mesi, totali e record.
  3. **Allineamento Libreria & Query SQL**: valutare contestualmente allineamento su `user_movie_tracking` e aggregazione leggera nello split Film (`MovieSummary`).
- **Stato**: 🔴 Da Implementare *(Backend — Target: futura versione Film)*.

### [TRACKERS-070] Valutazione Spostamento Visioni `S02` di *A tutto reality - L'isola* (`6618`) su *A tutto reality - Azione!* (`8616`) *(Solo su Richiesta Utente)*
- **Descrizione**: Nella bonifica `v15.9.12.1` degli episodi segnaposto Bingers, i `27` episodi `S02E01..27` presenti su `tmdb_id = 6618` (*A tutto reality - L'isola*, stato `dropped`) sono stati lasciati intatti da `UNSAFE_SKIP` per non perdere visioni, poiché su TVDB *Total Drama* raggruppa tutte le stagioni sotto un'unica serie mentre su TMDB la `Stagione 2` è catalogata come serie separata **`tmdb_id = 8616` (*A tutto reality - Azione!*, `27` episodi)**. Valutare in futuro lo spostamento di quelle `27` visioni da `6618` (`S02`) a `8616` (`S01`) **esclusivamente se richiesto dall'utente interessata**.
- **Stato**: 🔴 Opzionale / Solo su Richiesta *(Priorità: Bassa)*.

### [TRACKERS-065] Pulizia Post-Split Serie TV, Job Sync Server-Side & Riepilogo Film *(Target: v15.10.x)*
- **Descrizione**: Dopo il completamento dello split catalogo/Diario Serie TV (`TRACKERS-064` in `v15.9.9`, archiviato in [`docs/BACKLOG_ARCHIVE.md`](file:///c:/Users/Fabrizio/Desktop/app/smart/v14/docs/BACKLOG_ARCHIVE.md)), completare le evoluzioni successive:
  1. **Rimozione Endpoint Legacy**: eliminare `GET /trackers/series` monolitico una volta consolidata la `v15.9.9` su tutti i dispositivi.
  2. **Sync Crediti & Piattaforme Lato Server**: spostare il backfill periodico di `credits_summary` e `watch_providers` in un job schedulato del backend anziché guidarlo dal client mobile.
  3. **Valutazione Riepilogo Leggero Film**: misurare se i ~984 KB GZip del catalogo Film su librerie molto ampie beneficiano di un riepilogo leggero analogo a `/series/summary`.
- **Stato**: 🔴 Da Strutturare / Da Implementare *(Backend & Frontend — Target: `v15.10.x`)*.

### [TRACKERS-056] Homepage Trackers — Feed Attività & Update Amici *(Target: v15.x.x)*
- **Descrizione**: Pagina principale unificata dell'area Trackers pensata come vetrina e feed sociale in tempo reale delle attività degli amici (nel rispetto dei permessi di visibilità):
  - **Feed Aggiornamenti Amici**: cronologia visiva degli ultimi traguardi e movimenti degli amici su tutti i tracker attivi (es. **quale film hanno visto** e con quale voto/recensione, **che serie TV stanno guardando** o quali episodi/stagioni hanno visto, **che serie hanno completato**, **quale libro hanno letto** o iniziato, ecc.).
  - **Filtri Rapidi & Cross-Tracker**: possibilità di filtrare il feed per tipo di media (Film, Serie TV, Libri, ecc.) o per singolo amico, con accesso diretto alla scheda dettaglio del titolo o al profilo media dell'utente (`TRACKERS-053`).
  - **Integrazione Incrocio Liste**: eventuale box/scorciatoia per il confronto liste miste tra amici (evoluzione di `SeriesMatchModal`).
  - **Vincolo Architetturale**: implementare fin dal primo giorno un endpoint paginato a cursore keyset (`GET /trackers/feed?cursor=...`, mai `OFFSET`), con confini giorno `Europe/Rome` calcolati in Python e salvataggio offline della sola prima pagina.
- **Stato**: 🔴 Da Strutturare / Da Implementare *(Desktop & Mobile — Target: `v15.x.x`)*.

### [TRACKERS-051] Possesso, Provenienza & Collocazione Media (Film & Libri) + Organizer Librerie/Scaffali & Prestiti
- **Descrizione**: Tracciare **dove è stato ottenuto/posseduto** e **dove si trova fisicamente o digitalmente** ogni Film o Libro posseduto, con modale dedicato al click su *"Segna come posseduto"* dal menu `⋮`, organizzazione per librerie fisiche e tracciamento dei prestiti:
  1. **Modale "Posseduto" (Formato, Provenienza & Supporto — Film e Libri)**:
     - Al click su **"Segna come posseduto"** nel menu `⋮` del dettaglio (Desktop e Mobile), apertura di un modale centrato dedicato (sostituendo il toggle diretto attuale) per scegliere e modificare i dettagli del possesso o rimuoverlo.
     - **Film**: registrare se il film è stato acquistato digitalmente e su quale piattaforma (es. Prime Video, Apple TV, Google Play), se è stato scaricato e salvato in locale (es. PC, NAS, Hard Disk esterno) o se è in formato fisico (DVD / Blu-ray).
     - **Libri**: selezionare il **formato posseduto** (*Brossura*, *Copertina rigida*, *eBook*, *Audiolibro*) e il supporto/piattaforma (es. Kindle, Kobo, PC/tablet, cartaceo in casa), rimuovendo la scelta formato dalla personalizzazione edizione. *(Eventualmente valutare in futuro anche personalizzazione avanzata titolo/autore dell'edizione)*.
  2. **Organizer Librerie & Scaffali (Libri)**:
     - Definizione di **librerie / ambienti** (es. *Libreria Salotto*, *Studio*) e **scaffali / ripiani** interni per assegnare a ogni libro posseduto la sua posizione esatta e ritrovarlo rapidamente tramite filtri o vista per scaffale.
  3. **Gestione Prestiti**:
     - Segnalazione di un libro (o supporto fisico) come **prestato**, con indicazione della persona a cui è stato prestato, data del prestito, eventuali note e stato di restituzione (con vista/filtro rapido *"In prestito"*).
- **Stato**: 🔴 Da Strutturare / Da Implementare *(Desktop & Mobile — Priorità: Media-Alta)*.

### [TRACKERS-053] Pagina Profilo Media per Utente (Film, Serie TV, Tracker Futuri, Liste, Preferiti & Copertine Personalizzate)
- **Descrizione**: Pagina dedicata per ogni utente (propria e degli amici/altri utenti) che funge da vetrina e raccolta unificata dei contenuti tracciati:
  - **Contenuti Multi-Tracker**: visualizzazione di **Film**, **Serie TV** e di tutti gli altri **tracker futuri** (es. Libri, Videogiochi, ecc.) presenti nella libreria del proprietario.
  - **Liste & Preferiti**: esposizione delle **liste create dall'utente** e della selezione dei **preferiti** (nel rispetto dei permessi di visibilità).
  - **Locandine & Copertine Personalizzate**: griglie/caroselli visivi con locandine e copertine, mostrando anche eventuali **locandine o copertine personalizzate** impostate dall'utente proprietario di quella pagina.
- **Stato**: 🔴 Da Strutturare / Da Implementare *(Desktop & Mobile — Priorità: Media-Alta)*.

#### 3. Funzionalità Evolutive Media (Roadmap Futura)
- **Incrocio Liste Amici**: Comparare e incrociare serie TV e film salvati tra due o più amici per decidere cosa guardare insieme.
- **Incrocio Liste Miste**: Trasferire il componente `SeriesMatchModal` in una futura Homepage Trackers unificata per supportare contenuti eterogenei.
- **Voto Community**: Visualizzare il voto medio espresso dalla community dell'applicazione accanto o in alternativa al voto TMDB.
- **Suggerimenti Homepage**: Sezione con raccomandazioni dinamiche basate sugli ultimi titoli completati o guardati di frequente.

---

## 🛒 2. Spesa, Dispensa, Ricettario & Marchi

### [FEAT-001] Liste Spesa: Preferite & Pinnate (`pin_status`)
- **Descrizione**: Possibilità per l'utente di contrassegnare le liste della spesa come **Preferite** (stella/cuore), **Pinnate / Fissate in alto** (puntina) o entrambe.
- **Backend (🟢 Già Pronto)**:
  - Migrazione DB presente: `shopping_lists.pin_status` (`VARCHAR(2)`, valori `PN`, `FV`, `PF`, `None`).
  - DTO Pydantic: `ShoppingListCreate`, `ShoppingListUpdate`, `ShoppingListResponse`.
  - Endpoint operativo: `PATCH /api/v1/shopping/lists/{list_id}` con body `{ "pin_status": "..." }`.
- **Frontend da Implementare (🔴 Da Sviluppare)**:
  - **Desktop**: Icone stella/puntina nelle card delle liste, toggle rapido con chiamata API PATCH, ordinamento con liste pinnate in cima, filtro rapido "Solo Preferite".
  - **Mobile**: Badge visivo nel drawer liste, toggle preferita/pinnata nelle azioni della lista, riorganizzazione automatica dell'ordine di visualizzazione.

### [SHOPPING-004] Ricerca & Visualizzazione Prezzi nel Modale Dettaglio Prodotto (per Brand)
- **Descrizione**: Aggiunta della barra di ricerca e della griglia/lista di consultazione prezzi all'interno del modale di dettaglio di ciascun prodotto nell'archivio spesa, includendo il raggruppamento dei prezzi registrati suddivisi per Brand/Marca.
- **Vincolo Architetturale**: caricare i lotti/prezzi on-demand per singolo prodotto (`GET /shopping/products/{id}/batches`, eventuale cursore se numerosi), evitando di scaricare l'intero storico scontrini globale (`fetchAllInventoryBatches`) all'apertura su mobile.
- **Stato**: 🔴 Da Iniziare *(Desktop & Mobile — Priorità: Media-Alta)*.

> [!NOTE]
> **📝 Note per Sviluppatori — `note per papà` (Spunti & Decisioni Aperte da Affrontare):**
> 1. **Pulizia Nomi Prodotti vs Brand (`"ace candeggina"`)**: Nella lista dei prodotti compare ad esempio *"ace candeggina"*, ma il marchio (*"Ace"*) non dovrebbe stare esclusivamente tra i **Brand** lasciando solo *"candeggina"* tra i prodotti canonici? *(I pannelli laterali Marchi & Giudizi, la sola consultazione in creazione prodotto, lo snellimento del catalogo rapido, l'inserimento rapido prezzi multi-scontrino a cascata e le scrollbar a scomparsa nelle liste aperte `SHOPPING-005` + `SHOPPING-020` + `SHOPPING-022` sono stati completati e archiviati in [`docs/BACKLOG_ARCHIVE.md`](file:///c:/Users/Fabrizio/Desktop/app/smart/v14/docs/BACKLOG_ARCHIVE.md)).*

### [FEAT-006] Sezione Cibo: Hub Spesa, Ricettario, Meal Prep & Dispensa *(Target: v17.0.0)*
- **Descrizione**: Evoluzione della sezione Spesa in un macro-modulo dedicato al **Cibo & Cucina** per la pianificazione alimentare, ricette e dispensa domestica:
  1. **Ricettario Personale (Libro di Ricette / Cookbook)**: Ricette con foto, tempi di preparazione, porzioni, categoria, passaggi guidati e ingredienti strutturati; pulsante rapido per aggiungere gli ingredienti mancanti alla lista della spesa attiva.
  2. **Meal Prep & Pianificazione Pasti**: Griglia settimanale suddivisa per fasce (Colazione, Pranzo, Cena, Snack); generatore automatico di lista spesa sommando gli ingredienti dei pasti pianificati per i giorni scelti.
  3. **Dispensa & Alert Scadenze**: Tracciamento degli alimenti disponibili in casa/dispensa e avvisi sugli articoli in scadenza per ridurre gli sprechi e suggerire ricette compatibili.
  4. **Dashboard Spesa & Cibo Riassuntiva**: Box pasti del giorno, widget liste spesa attive con barre di avanzamento e alert prodotti in scadenza.
  *(Nota: la **Wishlist Oggetti & Desideri non alimentari** è collocata nella sezione Liste `FEAT-005` prevista per la v18.0.0).*
- **Stato**: 🔴 Da Strutturare / Da Implementare *(Passo Fondamentale — Target: `v17.0.0`)*.

### [FEAT-003] Dashboard Analytics & Storico Prezzi
- **Descrizione**: Grafici sull'andamento della spesa mensile, ripartizione per categorie merceologiche, confronto prezzi nel tempo per singolo prodotto e statistiche sui fornitori più convenienti.
- **Stato**: Backend 🟢 Pronto | Frontend 🔴 Da Implementare *(Priorità: Bassa)*.

---

## 📅 3. Calendario, Agenda, Studio & Lavoro *(Target Macro: v16.0.0)*

> 🗄️ **Task Collegate agli Eventi Completato (`CAL-004`)**: Integrata la creazione e gestione di alberi di task direttamente dal dettaglio evento su Desktop e Mobile (task principale specchio con titolo/scadenza sincronizzati, `CASCADE` all'eliminazione e apertura modale task in sovrapposizione) — dettagli completi in [`docs/BACKLOG_ARCHIVE.md`](file:///c:/Users/Fabrizio/Desktop/app/smart/v14/docs/BACKLOG_ARCHIVE.md).

### [CAL-002] Filtro Categorie Eventi nel Calendario Homepage (Menu Ingranaggio ⚙️)
- **Descrizione**: Integrazione di un menu di filtraggio rapido rappresentato da un'icona ingranaggio ⚙️ nella vista Calendario della Homepage (Desktop e Mobile), per scegliere dinamicamente quali categorie mostrare:
  - Eventi Agenda Standard.
  - Eventi & Turni di Lavoro (collegato a `FEAT-011`).
  - Esami / Scadenze Studio (collegato a `STUDY-001`).
  - Eventi importati da Google Calendar.
  - Altre categorie / Tag personalizzati.
- **Persistenza**: Preferenze salvate in memoria locale dell'utente per mantenere attiva la configurazione scelta tra le sessioni.
- **Stato**: 🔴 Da Iniziare *(Priorità: Media-Alta)*.

### [STUDY-001] Sezione Studio: Esami, Piani di Studio su Pagine/Ora, Spaced Repetitions & Studio Libero *(Target: v16.0.0)*
- **Descrizione**: Nuovo modulo completo dedicato allo studio universitario, certificazioni e apprendimento personale, suddiviso in due modalità operative:
  1. **Esami, Scadenze & Promemoria Dedicati**:
     - Gestione degli **esami da sostenere** *(da valutare in fase di design se modellarli come tipologia di Evento nel Calendario o entità collegata all'Agenda)* con data di scadenza/appello.
     - **Reminder dedicati agli esami**: promemoria specifici ad ampio anticipo rispetto agli eventi standard (es. **1 mese prima**, **2 settimane prima**, **1 settimana prima**, ecc.).
  2. **Materiale di Studio Collegato & Pianificazione Dinamica del Ritmo**:
     - Collegamento a ciascun esame di **libri, dispense o sbobine** con il rispettivo **numero totale di pagine** (e tracciamento progressivo delle pagine studiate).
     - **Suddivisione automatica nei giorni precedenti all'esame**: calcolo e distribuzione del carico di studio giornaliero valutando costantemente il **ritmo di studio reale dell'utente (pagine/ora)** e le ore disponibili.
     - **⚠️ Punti Aperti da Definire in Fase di Design**:
       - Come gestire la suddivisione dei capitoli/blocchi del libro o delle sbobine sotto l'esame.
       - **Politica di ritardo / sforamento**: se l'utente resta indietro e con il ritmo attuale non riesce a finire in tempo per la data dell'esame, decidere se limitarsi a mostrare un avviso chiaro di impossibilità nei tempi oppure **ricalcolare dinamicamente** consigliando di aumentare le pagine/ore giornaliere (o riallocando i giorni rimanenti).
  3. **Spaced Repetitions (Ripetizione Spaziata)**:
     - Ogni volta che si registra lo studio di un argomento, capitolo o blocco di pagine, il sistema genera e suggerisce automaticamente un calendario di **ripasso programmato** a intervalli crescenti: **+1 giorno**, **+3 giorni** e **+7 giorni** dopo la sessione di studio.
  4. **Studio Personale / Libero (Senza Esame)**:
     - Modalità slegata dagli esami per tracciare lo **studio libero di argomenti personali** (es. letture tecniche, lingue, hobby, corsi) e poter comunque usufruire del motore di **Spaced Repetitions** (+1, +3, +7 giorni) e del tracciamento del ritmo.
  5. **Vincolo Architetturale**: mantenere nel catalogo generale solo il riepilogo `1:1` di esami/materie e paginare a cursore lo storico delle sessioni giornaliere di studio e delle ripetizioni spaziate.
- **Stato**: 🔴 Da Strutturare / Da Implementare *(Passo Fondamentale — Target: `v16.0.0`)*.

### [FEAT-011] Sezione Lavoro: Turni di Lavoro Personalizzati & Task Lavorative *(Target: v16.0.0)*
- **Descrizione**: Modulo dedicato alla gestione delle attività lavorative, organizzazione turni su calendario e task professionali:
  1. **Turni di Lavoro Definibili dall'Utente**:
     - Creazione di modelli/preset di turno completamente personalizzabili in base alle esigenze personali (es. turno standard da **8h**, turno da **12h**, **turno di reperibilità da 24h**, riposi, notti, orari spezzati).
     - Inserimento rapido dei turni all'interno del **calendario dedicato / agenda** *(da valutare se modellarli come eventi calendario dedicati con categoria Lavoro)*.
     - Calcolo automatico delle ore lavorate, ore di reperibilità e statistiche mensili/periodiche.
  2. **Task Dedicate al Lavoro**:
     - Spazio/filtro o vista separata per **task e to-do esclusivamente lavorativi**, integrabili con progetti o giornate di turno senza mescolarli con la vita privata.
  3. **Vincolo Architetturale**: caricare turni e task lavorative su finestre temporali o paginazione a cursore per lo storico passato, evitando liste illimitate all'avvio.
- **Punti da Definire con Daniela**:
  - Regole pratiche per turni rotanti, straordinari, reperibilità e vista calendario preferita (badge giornalieri vs prospetto mensile).
- **Stato**: 🔴 Da Definire con Daniela & Strutturare *(Passo Fondamentale — Target: `v16.0.0`)*.

---

## 📋 4. Liste Tematiche, Personalizzate & Giardino *(Target: v18.0.0)*

### [FEAT-005] Creazione Sezione "Liste" (Liste Tematiche, Personalizzate & Cura Piante) *(Target: v18.0.0)*
- **Descrizione**: Modulo per creare e organizzare liste di idee, interessi, mete, desideri e cure periodiche, completamente slegate dalla spesa alimentare quotidiana:
  1. **Posti da Visitare / Luoghi & Viaggi**: Città, musei, ristoranti, mete vacanza, con link Google Maps, note, checklist attrazioni e stato (*Da visitare / Visitato*).
  2. **Siti da Vedere / Link Utili & Risorse**: Strumenti online, articoli da leggere (*Read it later*), documentazioni, video, con anteprima/favicon automatica e tag tematici.
  3. **Oggetti da Comprare / Wishlist**: Desideri non alimentari, link allo store, prezzo stimato, priorità e stato (*In lista desideri, In attesa offerta, Ordinato, Acquistato*).
  4. **Giochi & Videogiochi**: Titoli PC/Console/Boardgame da provare o finire, con piattaforma, genere, ore di gioco e stato (*Da giocare, In corso, Finito, Platinato, Abbandonato*).
  5. **Giardino Personale & Cura delle Piante**: Elenco delle proprie piante (interno/esterno/orto) con scheda botanica essenziale, esposizione luce e **calendario/promemoria ricorrenti di cura**: quando **innaffiare**, quando **fertilizzare**, **rinvasi**, potature, trattamenti e storico interventi.
  6. **Liste Generiche & Flessibili**: Liste libere create dall'utente con nome, icona/emoji a scelta, colore e formato (checklist, note o link).
- **Stato**: 🟡 Parziale *(Modulo generale da strutturare e collegare alla navigazione — Passo Fondamentale — Target: `v18.0.0`)*.

---

## 🔔 5. Notifiche, Social & Condivisione

> 🗄️ **Promemoria Multipli Task, Eventi & Sblocco Automatico Time Capsule Completato (`NOTIF-002`)**: Aggiunti promemoria multipli su Task ed Eventi (pulsante sveglia accanto a Scadenza/Data, modale centrale multi-selezione con sezione *Personalizzata* a rigo unico), scheduler 60s su Proxmox con deduplicazione `reminder_dispatches`, push Android (`vita_reminders`) con deep-link al giorno e sblocco automatico in background delle Capsule Temporali — dettagli completi in [`docs/BACKLOG_ARCHIVE.md`](file:///c:/Users/Fabrizio/Desktop/app/smart/v14/docs/BACKLOG_ARCHIVE.md).

> 🗄️ **Archivio Notifiche Permanente Completato (`FEAT-013`)**: La pagina dedicata allo storico permanente delle notifiche (`/notifications` su Desktop & Mobile, con filtri per tipologia, stato lettura, intervallo date e deep-link diretto a 0ms) è stata completata e archiviata in [`docs/BACKLOG_ARCHIVE.md`](file:///c:/Users/Fabrizio/Desktop/app/smart/v14/docs/BACKLOG_ARCHIVE.md).

---

## ⚙️ 6. Citazioni & Sistema

> 🗄️ **Modulo Meteo Open-Meteo Desktop & Mobile Completato**: L'intera revisione e integrazione del sistema meteo (`WEATHER-002`, inclusi Open-Meteo 16gg, storico mensile on-demand, finestra atmosferica Desktop con fasi lunari reali, striscia rotante Citazione ↔ Meteo in Home Mobile, widget in Giorno/Settimana/Mese, ricerca città in modale centrato e modale dettagli a tutta pagina su smartphone) è stata completata e archiviata in [`docs/BACKLOG_ARCHIVE.md`](file:///c:/Users/Fabrizio/Desktop/app/smart/v14/docs/BACKLOG_ARCHIVE.md).

> 🗄️ **Sincronizzazione Citazioni & Archivio Citazioni Personali Completato (`FEAT-010`)**: La sincronizzazione centralizzata della citazione del giorno (`user_quotes` + `daily_quote_selections`, mazzo unito `quotes.csv` + frasi personali per utente) e il modulo Archivio **Citazioni & Autori** (`/quotes` Desktop & Mobile con slider Citazioni/Autori, tabella conteggi per autore e ricerca filtrata) sono stati completati e archiviati in [`docs/BACKLOG_ARCHIVE.md`](file:///c:/Users/Fabrizio/Desktop/app/smart/v14/docs/BACKLOG_ARCHIVE.md).

---

## 🤖 7. Ricerca, Studio di Fattibilità & Integrazione AI (Intelligenza Artificiale)

### [AI-001] Assistente Intelligente, Voice-to-Action & Automazioni LLM
- **Descrizione**: Studio di fattibilità, analisi architetturale e prototipazione per integrare modelli LLM, Speech-to-Text e Structured Outputs all'interno di Vita per trasformare l'app in un assistente proattivo e contestuale.
- **Architettura Provider**: Supporto modulare per inferenza locale privata (Ollama / Whisper.cpp su NAS Docker) oppure API Cloud ad alte prestazioni (Gemini Flash, OpenAI) selezionabili dalle impostazioni.
- **Casi d'Uso Chiave**:
  1. **Voice-to-Action**: Registrazione vocale rapida da smartphone e creazione automatica strutturata di task con scadenza o inserimento articoli nella lista spesa corretta.
  2. **Assistente Personale & Daily Briefing**: Sintesi vocale/testuale del giorno all'apertura dell'app e query in linguaggio naturale sulla propria agenda (*"Quando scade l'assicurazione auto?"*, *"Cosa devo comprare da Leroy Merlin?"*).
  3. **AI Task Breakdown**: Scomposizione automatica di un macro-obiettivo in sotto-task sequenziali con scadenze suggerite.
  4. **Correlazioni Benessere (Mood & Habits)**: Analisi periodica che incrocia l'umore (*Mood Entries*) con le abitudini completate per individuare pattern positivi o fattori di stress.
- **Stato**: 🔴 Da Analizzare / Prototipare *(Priorità: Media-Alta)*.

---

## ✉️ 8. Capsule Temporali & Messaggi al Futuro

> 🗄️ **Lettere al Futuro Te (Time Capsule) Completato (`FEAT-016` & `CAPSULE-001` — Desktop & Mobile)**: Il dominio backend cifrato at-rest (`time_capsules`, Fernet + occultamento lato server fino a `unlock_at`), la notifica permanente allo sblocco (`TIME_CAPSULE_UNLOCKED`), il tracciamento stato lettura (`read_at` con badge/pallino sulle sole lettere non lette), il restyling della tab `Messaggi`, la pagina Desktop (`/time-capsule`) e il modale mobile a tutta pagina (`MobileTimeCapsuleView` + `MobileTimeCapsuleReadModal`) sono stati completati e archiviati in [`docs/BACKLOG_ARCHIVE.md`](file:///c:/Users/Fabrizio/Desktop/app/smart/v14/docs/BACKLOG_ARCHIVE.md).

---

## 💰 9. Finanze & Gestione Bancaria *(Versione Futura)*

### [FIN-001] Sezione Finanze: Gestione Finanziaria & Collegamento Bancario *(Target: Versione Futura)*
- **Descrizione**: Nuovo macro-modulo per la gestione delle finanze personali e familiari, con sincronizzazione bancaria automatica:
  1. **Collegamento Bancario & Import Automatico Movimenti**: Integrazione con conto/carte (es. tramite API Open Banking / PSD2 come GoCardless/Nordigen, aggregatori o import automatico estratti) per acquisire automaticamente i movimenti in entrata e uscita sul conto.
  2. **Categorizzazione & Budget**: Classificazione delle transazioni per categoria (utenze, spesa, abbonamenti, trasporti, svago), budget mensili, entrate/uscite ricorrenti e saldo complessivo.
  3. **Integrazione con Spesa & Analytics**: Possibile collegamento tra i movimenti bancari dei supermercati e i costi tracciati nel modulo Spesa (`FEAT-003`).
- **Stato**: 🔴 Da Analizzare & Strutturare *(Versione Futura — Priorità: Media-Alta)*.

---

## 🚀 10. Progetti Futuri & Idee di Roadmap

### 10.1 Mobile & Esperienza Utente
- [ ] **[ADMIN-MOBILE-001] Pannello Admin Mobile per Interventi Rapidi di Emergenza**: Mini-console SU ottimizzata per smartphone (attualmente coperta dal placeholder *In Sviluppo* su `/admin`) per eseguire interventi amministrativi urgenti senza PC (es. ripristino password/utenti, codici invito, stato sistema, avvisi broadcast o manutenzione rapida).
- [ ] **[HOME-001] Riattivazione Oroscopo & Modale "Oggi in pillole" (Già sviluppati e messi nel cassetto)**: La striscia rotante Citazione ↔ Meteo è già attiva in Home Mobile (`MobileRotatingBriefingStrip`). Il parser Python self-hosted per l'oroscopo italiano (`backend/domains/horoscope/`), gli hook 0ms (`useHoroscope`, `useHoroscopePreference`), la card impostazioni (`MobileHoroscopeSettingsCard`) e il modale a tutt'altezza con barra inferiore a icone (`MobileDailyBriefingModal`) sono già codificati e conservati nel codebase per un eventuale utilizzo futuro.
- [ ] **[SCAN-001] Scanner Fotocamera Universale (ISBN, Codici a Barre & QR Code)**: Utilizzo della fotocamera smartphone per leggere al volo **codici ISBN** (aggiunta rapida libri), **codici a barre EAN/UPC** (prodotti spesa e prezzi) e **QR Code** (apertura rapida link utili, condivisione liste/profili amici o importazione dati).
- [ ] **Widget Android**: Widget per la schermata home dello smartphone per spuntare i task rapidi del giorno, la lista spesa e visualizzare la puntata in corso.

### 10.2 Agenda, Task & Pianificazione
- [ ] **Visualizzazione Vista Gantt / Timeline**: Per progetti complessi con sotto-task gerarchici e scadenze concatenate.
- [ ] **Report Settimanale / Mensile PDF**: Esportazione automatica di un documento riassuntivo con impegni svolti, abitudini rispettate, statistiche media consumati e bilancio dell'umore (*Mood Entries*).

### 10.3 Spesa & Dispensa
- [ ] **Condivisione Liste in Tempo Reale**: Aggiornamento real-time tra dispositivi diversi appartenenti allo stesso gruppo spesa (es. WebSocket / SSE).
- [ ] **Stima Totale Spesa Intelligente**: Calcolo del costo stimato del carrello prima della spesa basato sullo storico prezzi dei fornitori abituali.

### 10.4 Manutenzione, Database & Infrastruttura

> 🗄️ **Deploy/Rollback Sicuro Proxmox & Ambiente `test-smart` su PostgreSQL 17 Completati (`INFRA-009` — `v15.9.10.1`)**: L'entrypoint backend sicuro (`container_entrypoint.py` con attesa DB 60s, `--migrate-only` pre-flight, `[BOOT][COMPAT]` e password mascherate), il salvataggio tag `:previous` con `rollback_proxmox.sh`, la disattivazione degli script/config di produzione che puntavano al vecchio QNAP e il nuovo database isolato `test-smart` su PostgreSQL 17 Proxmox (utente non-superuser `vita_test` + `REVOKE CONNECT FROM PUBLIC`) sono stati completati e archiviati in [`docs/BACKLOG_ARCHIVE.md`](file:///c:/Users/Fabrizio/Desktop/app/smart/v14/docs/BACKLOG_ARCHIVE.md).
- [ ] **[INFRA-003] Rotazione Password Database Produzione & Spostamento Segreti in `.env` Non Tracciato**: Cambiare la password del database PostgreSQL di produzione (`192.168.11.15/family-smart`) e spostare tutte le credenziali/segreti fuori da `docker-compose.proxmox.yml` (nonché dagli script/file `.bat`, `.ini` e `.sh` tracciati) in un file `.env` locale sul server Proxmox escluso da Git.
- [ ] **[INFRA-004] Variante Build Android di Test (`"Vita TEST"` con `applicationId` `.test`)**: Configurare una variante/flavor Gradle + Capacitor con `applicationId` distinto (es. `com.smartagenda.app.test`) e nome visibile `"Vita TEST"`, così da poter installare build di test su smartphone accanto all'app di produzione senza conflitti di firma debug/release e senza mai dover disinstallare l'app reale (preservando cache IndexedDB e outbox offline).
- [ ] **[INFRA-005] Utente PostgreSQL di Sola Lettura (`family-smart`) & Valutazione Rimozione Ruolo Inutilizzato `postgre` (minuscolo)**: (1) Creare su PostgreSQL 17 di produzione (`192.168.11.15/family-smart`) un ruolo dedicato di sola lettura (es. `vita_readonly` con `GRANT CONNECT ON DATABASE "family-smart"`, `pg_read_all_data` e `default_transaction_read_only = on`) per `pg_dump` e verifiche diagnostiche senza usare le credenziali di scrittura `"PostGre"`; (2) valutare in futuro, dopo verifica, la disattivazione/rimozione del ruolo inutilizzato `postgre` (tutto minuscolo, `0` oggetti posseduti e `0` grant, creato verosimilmente per errore senza virgolette durante il setup iniziale).
- [ ] **[INFRA-006] Rimozione File `.env*` dall'Immagine Docker `vxame14_backend` (`.dockerignore`)**: L'immagine `vxame14_backend` oggi include tutti i file `.env*` locali (`backend/.env.prod`, `.env.dev`, `.env.test`, `.env.prod.foggia`, `.env.prod.vieste` e `frontend/.env*`). Risolvere **insieme a `INFRA-003`**, aggiungendo `.env` / `.env.*` / `backend/.env*` / `frontend/.env*` a `.dockerignore` subito dopo aver attivato e verificato `/opt/vita/.env` su Proxmox.
- [ ] **[INFRA-007] Endpoint Dedicato `GET /health` & Valutazione Disattivazione `/docs` in Produzione**: Introdurre un endpoint pubblico leggero `GET /health` (es. `{"status": "ok"}`, whitelisted in `system_boot_guard`) dedicato ai controlli di salute di `deploy_proxmox.sh` e Docker healthcheck, e valutare la disattivazione di Swagger UI (`/docs`, `/redoc`, `/openapi.json`) quando `APP_ENV=prod`.
- [ ] **[INFRA-008] Backup Esterno Keystore Firma APK (`smartagenda.keystore`), Estrazione Credenziali & Valutazione Release Build**: `build_apk.ps1` e `build_all.ps1` compilano con `assembleDebug`, ma in `frontend/android/app/build.gradle` (`signingConfigs.appSign`) sia `debug` sia `release` usano la keystore fissa **`frontend/android/app/smartagenda.keystore`** tracciata nel repo (`CN=SmartAgenda`, valida `2026–2054`, `SHA256: 69:26:E6:68:...`), quindi la firma è **stabile tra build e ricostruzioni del container `apk-builder`**. Azioni richieste: (1) archiviare subito una copia di backup esterna e sicura di `smartagenda.keystore` + relative credenziali fuori dal PC/repo (se persa, gli utenti non potrebbero aggiornare l'app senza disinstallarla); (2) spostare le password fuori da `build.gradle` e passare a `assembleRelease` (non `debuggable`) mantenendo lo stesso certificato per non rompere gli aggiornamenti in-place, valutando una nuova keystore di release solo in caso di migrazione pianificata.
- [ ] **[INFRA-001] Valutazione Conversione Encoding `family-smart` da `SQL_ASCII` a `UTF8` (Produzione Proxmox)**: Il database `family-smart` in produzione (`192.168.11.15`, PostgreSQL 17) utilizza attualmente server encoding `SQL_ASCII` (ereditato dal dump storico). Valutare in futuro una migrazione pianificata a `UTF8`, preceduta obbligatoriamente da una scansione diagnostica **in sola lettura** su tutte le colonne testuali/JSON per individuare ed eventualmente bonificare eventuali sequenze di byte non valide in UTF-8.
- [ ] **[INFRA-002] Archiviazione Copie Dismesse `family-smart` e Vecchio `test-smart` sul NAS QNAP (`192.168.11.20`)**: Sia il database `family-smart` (copia dismessa al `5/11/2026`) sia il vecchio database `test-smart` presenti sul container PostgreSQL 11 del NAS QNAP (`192.168.11.20:5432`) sono **copie dismesse da archiviare**: non vanno toccate, usate né cancellate finché non ne verrà eseguito l'export d'archivio definitivo.
- [ ] **[TECH-010] Modularizzazione File Backend Storici (>400 righe)**: Suddivisione graduale in sotto-moduli snelli dei file backend più estesi (`shopping/service.py`, `shopping/repository.py`, `trackers/service.py`, `admin/router.py`) durante il ciclo `v15.10.x` o `v16.0.0`.
