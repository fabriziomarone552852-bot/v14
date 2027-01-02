# 📌 Backlog Funzionalità & Roadmap Progetto

Questo documento traccia in modo strutturato, prioritizzato e costantemente aggiornato tutte le **funzionalità aperte, in corso e pianificate** per l'applicazione **Vita**.

> 🗄️ **Storico Task Completati**: Tutte le attività completate con successo sono state archiviate e documentate in dettaglio in [`docs/BACKLOG_ARCHIVE.md`](file:///c:/Users/Fabrizio/Desktop/app/smart/v14/docs/BACKLOG_ARCHIVE.md). Il presente file contiene unicamente le attività aperte o future per garantire massima leggibilità e chiarezza operativa.

---

## 📊 Matrice di Stato Rapida (Attività Aperte & Future)

| ID | Attività / Funzionalità | Target | Ambito | Stato Backend | Stato Frontend | Priorità |
| :--- | :--- | :---: | :--- | :---: | :---: | :--- |
| **FEAT-004B / LIBRI-PERF** | Modulo Libri Completo (`Opera + Edizioni`, 3 formati *Carta/eBook/Audiolibro* con progressi nativi e cambio edizione a tratti, obiettivi *Libri/Pagine/Entrambi*, riletture, *"Ce l'ho"* multi-formato, saghe da fonti/manuali `1.5`, consigliati Vita + *"Altri libri simili"* Big Book senza storage, `/books/summary` `1:1` + SQL `Europe/Rome` + privacy `private` e `private_notes`) | **`v15.10.0`** | `trackers` / books & infra | 🟡 Pianificato | 🟡 Pianificato | 🔴 **Alta (Prossima)** |
| **FEAT-004C / LIBRI-IMPORT** | Importazione Libri CSV da **Goodreads** e **The StoryGraph** in 2 Passi (Anteprima Dry-Run + Conferma, appoggiata allo schema `Opera + Edizioni` della `v15.10.0`; **da decidere** dove mettere le `Private Notes` di Goodreads dopo la rimozione di `private_notes`) | **`v15.10.1`** | `trackers` / books sync | 🔴 Da Strutturare | 🔴 Da Implementare | 🔴 **Alta** |
| **FEAT-004D / LIBRI-AUTORI** | Scheda Dedicata **Autore** (Backend & Web Desktop completati nei Blocchi `7B-2`/`7B-2-BIS`, Mobile nel Blocco `8A` `v15.10.0`; **lavoro futuro facoltativo**: gestione/fusione manuale autori omonimi in Admin con eventuale tabella `book_authors`) | **`v15.10.0` / Futura** | `trackers` / books & people | 🟢 Completato *(core)* | 🟡 Desktop 🟢 / Mobile `8A` | 🟢 **Bassa (Admin omonimi)** |
| **TRACKERS-074** | Post-pubblicazione Libri (solo a mano da pannello Admin, zero eccezioni nel codice): creare le saghe *Bastardi di Pizzofalcone*, *Rocco Schiavone* e *Ricciardi*; correggere i titoli imprecisi di *The Witcher* e *Mistborn* | **`Post v15.10.0`** | `trackers` / admin ops | — *(solo Admin)* | — *(solo Admin)* | 🟡 **Media-Alta** |
| **TRACKERS-075** | Progressi Serie TV: promozione `user_series_progress` da `shadow` a `table` (**non prima del 6–7 gennaio 2027** e solo dopo **10–14 giorni puliti** senza differenze/errori), prerequisito di `TRACKERS-065`, `PERF-HEALTH-001` e `TRACKERS-077` | **`v15.10.x`** *(≥ 6–7 gen 2027)* | `trackers` / performance | 🔴 In Attesa Finestra | — | 🔴 **Alta** |
| **TRACKERS-065** | Pulizia Post-Split Serie TV & Film (rimozione `GET /trackers/series` e `GET /trackers/movies` legacy, rimozione 3 vecchie rotte Amici solo quando nessun APK `< v15.10.0` è più in uso, fix ordine route `GET /trackers/series/match` `422`, **dopo** `TRACKERS-075`) & Job Sync Server-Side Crediti/Provider | **`v15.10.x`** | `trackers` / performance | 🔴 Da Strutturare | 🔴 Da Implementare | 🟡 **Media-Alta** |
| **PERF-HEALTH-001** | Rivalutare il test di carico `shadow100` (`test_pg17_100_concurrent_requests_in_shadow_mode_pool_safe`) e la reattività di `/health` **dopo** `TRACKERS-075` (passaggio `user_series_progress` da `shadow` a `table`; oggi `>= 500 ms` anche in `v15.9.20`, `7/10` giri) | **`v15.10.x`** | `infra` / performance | 🔴 Da Valutare | — | 🟡 **Media** |
| **TRACKERS-073** | Libri: inserire una nuova lettura o recensione indicando **solo l'anno** dall'interfaccia (Desktop & Mobile; backend già pronto con `finished_date_precision='year'`) | **`v15.10.x`** | `trackers` / books UI | 🟢 Completato | 🔴 Da Implementare | 🟡 **Media** |
| **TRACKERS-076** | Finestra di rimozione Film e Serie TV: allineare testo e aggiungere casella facoltativa *"Elimina anche tutto lo storico"* come nei Libri (Desktop & Mobile) | **`v15.10.x`** | `trackers` / UI & data | 🔴 Da Strutturare | 🔴 Da Implementare | 🟡 **Media** |
| **TRACKERS-077** | Estensione log Serie TV e Puntate emersa nel Blocco 4D (`tv_user_series_logs` legame ciclo rewatch/piattaforma; `tv_user_episode_logs` `created_at`/`updated_at` e tag recensione) — **solo dopo `TRACKERS-075`** | **`v15.10.x`** *(post `TRACKERS-075`)* | `trackers` / schema | 🔴 Da Strutturare | 🔴 Da Implementare | 🟢 **Bassa** |
| **TRACKERS-078** | Pulizia finale fase Contract Libri: rimozione tabella legacy `book_catalog` e colonne vecchie (`book_id`, `custom_title`, `custom_authors`) **solo quando `v15.10.0` è stabile e il ritorno a `v15.9.20` non serve più**, con backup verificato | **`v15.11+ / Post-stabilità`** | `trackers` / db cleanup | 🔴 In Attesa Stabilità | — | 🟢 **Bassa** |
| **TRACKERS-071** | Import Bingers in 2 Passi (Anteprima Dry-Run Prima di Confermare, Tabella Dettaglio Episodi/Film Non Abbinati in UI, Distinzione Timeout TMDB & Tolleranza Anno ±1 Film) | **`v15.10.x`** | `trackers` / sync & UI | 🔴 Da Strutturare | 🔴 Da Implementare | 🟡 **Media-Alta** |
| **TRACKERS-072** | Statistiche Film e Serie TV: scheda **Star** (Attori + Registi / Creatori), allineamento periodo (proiezioni/velocità dove mancante) e numeri grandi `10,2K` (`formatCompactCount`) — Desktop & Mobile | **`v15.10.x`** *(post `v15.10.0`)* | `trackers` / stats | 🔴 Da Strutturare | 🔴 Da Implementare | 🟡 **Media-Alta** |
| **UI-004** | Rimozione residui feedback di successo: toast/popup Google Calendar Sync (`CalendarHeader`, `MobileSyncFeedbackModal`) e valutazione banner verdi inline in Admin (definendo prima come l'Admin capisce che l'operazione è riuscita) | **`v15.10.x`** | `calendar` / `admin` / UI | — | 🔴 Da Correggere | 🟡 **Media** |
| **TECH-012** | Pulizia `DeprecationWarning` Starlette nel backend (`HTTP_422_UNPROCESSABLE_ENTITY` → `HTTP_422_UNPROCESSABLE_CONTENT`) | **`v15.10.x`** | `backend` / cleanup | 🔴 Da Pulire | — | 🟢 **Bassa** |
| **INFRA-012** | Controllo generale periodico dell'app ogni **3–4 mesi** (prestazioni, sicurezza/segreti, backup/ripristino, salute DB, dipendenze e coerenza regole) | `Ricorrente (ogni 3–4 mesi)` | `infra` / manutenzione | 🔴 Periodico | 🔴 Periodico | 🟡 **Media** |
| **ADMIN-PAG-001** | Eventuale paginazione server-side griglie Admin minori (`categories`, `habits`, `countdowns`, `media/lists`, `media/quotes`, `users`) solo se il volume cresce oltre le poche centinaia di righe | **`v15.10.x`** | `admin` / perf | 🔴 Opzionale | 🔴 Opzionale | 🟢 **Bassa** |
| **TRACKERS-070** | Valutazione Spostamento Visioni `S02` di *A tutto reality - L'isola* (`6618`) sulla Serie TMDB `8616` (*A tutto reality - Azione!*, solo su richiesta utente) | `Su Richiesta` | `trackers` / data | 🔴 Opzionale | — | 🟢 **Bassa** |
| **TRACKERS-056** | Homepage Trackers: Feed Update Amici (Film visti, Serie viste/completate, Libri letti, ecc.) | `v15.x` | `trackers` / social | 🔴 Da Strutturare | 🔴 Da Implementare | 🔴 **Alta** |
| **TRACKERS-051** | Possesso & Collocazione Media (*anticipato in `v15.10.0`*: *"Ce l'ho"* per formato sui Libri in `user_media_ownerships`; *restano*: Film con piattaforma/PC/supporto, Organizer Librerie & Scaffali, Prestiti) | `v15.x / Media` | `trackers` / media | 🟡 Parziale (in `v15.10.0`) | 🟡 Parziale (in `v15.10.0`) | 🟡 **Media-Alta** |
| **TRACKERS-053** | Pagina Profilo Media per Utente (Film, Serie TV, Tracker Futuri, Liste, Preferiti & Copertine Personalizzate) | `v15.x / Media` | `trackers` / social | 🔴 Da Strutturare | 🔴 Da Implementare | 🟡 **Media-Alta** |
| **FEAT-001** | Liste Spesa: Preferite & Pinnate (`pin_status` desktop & mobile) | `v15.x` | `shopping` / lists | 🟢 Completato | 🔴 Da Implementare | 🟡 **Media-Alta** |
| **QUOTE-NOTIF-001** | Notifica giornaliera con la Citazione del Giorno (al mattino o ad orario personalizzabile dall'utente) | `v15.x` | `quotes` / notifications | 🔴 Da Strutturare | 🔴 Da Implementare | 🟡 **Media** |
| **CAL-002** | Filtro Categorie Eventi nel Calendario Homepage (Menu Ingranaggio ⚙️) | `v15.x / v16` | `calendar` / UI | 🔴 Da Iniziare | 🔴 Da Iniziare | 🟡 **Media-Alta** |
| **STUDY-001** | Sezione Studio: Esami, Libri/Sbobine con Ritmo Pagine/Ora, Spaced Repetitions & Studio Libero | **`v16.0`** | `study` / planner | 🔴 Da Strutturare | 🔴 Da Implementare | 🔴 **Massima (Passo Fondamentale)** |
| **FEAT-011** | Sezione Lavoro: Turni di Lavoro (es. 8h, 12h, reperibilità 24h) su Calendario & Task Lavoro | **`v16.0`** | `work` / shifts | 🔴 Da Definire | 🔴 Da Definire | 🔴 **Massima (Passo Fondamentale)** |
| **FEAT-006** | Sezione Cibo: Hub Spesa, Ricettario, Meal Prep, Dispensa & Alert Scadenze | **`v17.0`** | `shopping` / food | 🔴 Da Strutturare | 🔴 Da Implementare | 🔴 **Massima (Passo Fondamentale)** |
| **FEAT-005** | Sezione Liste Tematiche & Personalizzate (Posti, Siti, Wishlist, Giochi, **Giardino/Piante**) | **`v18.0`** | `custom_lists` | 🟡 Parziale | 🟡 Parziale | 🔴 **Massima (Passo Fondamentale)** |
| **FIN-001** | Sezione Finanze: Gestione Finanziaria & Collegamento Bancario (Import Movimenti Conto) | `Futura` | `finance` / banking | 🔴 Da Analizzare | 🔴 Da Strutturare | 🟡 **Media-Alta** |
| **FEAT-003** | Dashboard Analytics & Storico Prezzi Spesa | `Futura` | `analytics` / shopping | 🟢 Completato | 🔴 Da Implementare | 🟢 **Bassa** |
| **AI-001** | Studio & Integrazione Intelligenza Artificiale (Voice, Breakdown, Briefing) | `Futura` | `ai` / assistant | 🔴 Da Analizzare | 🔴 Da Analizzare | 🟡 **Media-Alta (Ricerca)** |
| **AI-002** | Consigli Personalizzati Trackers (Film, Serie TV, Libri): Fase 1 senza AI da generi/persone/voti/statistiche + "Non mi interessa"; Fase 2 facoltativa con AI verificata su catalogo reale | `Futura (post Libri & Serie TV)` | `trackers` / ai | 🔴 Da Progettare | 🔴 Da Progettare | 🟡 **Media-Alta** |
| **AI-003** | Finanze con Assistente AI (prerequisito Spese/Entrate + Spesa senza doppi conteggi, calcoli dal codice, AI solo spiegazioni/suggerimenti, privacy anche in Admin) | `Futura (post Libri & Serie TV)` | `finance` / ai | 🔴 Da Progettare | 🔴 Da Progettare | 🟢 **Bassa (Idea)** |
| **GAME-001** | Compagno Virtuale (tipo Tamagotchi, senza AI): cresce con attività, routine e abitudini; non muore/non punisce, limite giornaliero anti-ripetizioni, disattivabile, grafica originale | `Futura (post Libri & Serie TV)` | `gamification` / habits | 🔴 Da Progettare | 🔴 Da Progettare | 🟢 **Bassa (Idea)** |
| **HOME-001** | Widget Homepage con Oroscopo & Modale "Oggi in pillole" (Backend & UI pronti nel cassetto) | `In Pausa` | `home` / UI | 🟢 Pronto (in pausa) | 🟡 In Pausa (nel cassetto) | 🟢 **Bassa** |

*Legenda Stati:*
- 🟢 **Completato / Supportato**: Già sviluppato, presente nel DB o API pronta.
- 🟡 **In Corso / Parziale**: In fase di sviluppo o parzialmente integrato.
- 🔴 **Da Implementare / Da Iniziare**: Attività da sviluppare ex-novo.

### 🗺️ Roadmap Pianificata per Versione
> 🗄️ **Cicli completati (`v15.9.16` `TECH-011`, `v15.9.17` `PERF-003` / `PERF-004` / `SHOPPING-004`, `v15.9.17.1` `INFRA-011`, `v15.9.18` `PRIV-001`, `v15.9.19` `PERF-005` / `PERF-006` / `PERF-007` + fix Android `v15.9.19.1`–`v15.9.19.2`, e `v15.9.20` `SEC-001` / `INFRA-010` / `UI-LEGACY-001`)**: tutti completati e archiviati in [`docs/BACKLOG_ARCHIVE.md`](file:///c:/Users/Fabrizio/Desktop/app/smart/v14/docs/BACKLOG_ARCHIVE.md).

- **`v15.10.0` — Modulo Libri Completo (`Opera + Edizioni`, Scalabilità Livello `1+2`, 3 Formati, Saghe, Possesso & Privacy — `FEAT-004B / LIBRI-PERF`)**: Rifacimento completo su Web e Mobile secondo [`docs/plans/v15_10_0_books_plan.md`](file:///c:/Users/Fabrizio/Desktop/app/smart/v14/docs/plans/v15_10_0_books_plan.md) e [`docs/PERFORMANCE_GUIDE.md`](file:///c:/Users/Fabrizio/Desktop/app/smart/v14/docs/PERFORMANCE_GUIDE.md): separazione immediata **`Opera` (`book_works`) + `Edizioni` (`book_editions`)** (unione automatica solo per ISBN/ID fonte identici, scelta assistita in aggiunta su `Titolo + Autore`, unione/separazione reversibile solo Admin), **3 formati** (*Carta*, *eBook*, *Audiolibro*; rilegatura facoltativa solo sull'Edizione) con valore originale del progresso conservato e cambio edizione a tratti, `"L'ho letto"` rapido con data completa (+ data inizio facoltativa), solo anno o sconosciuta, **riletture**, **obiettivi annuali** (*Libri*, *Pagine* o *Entrambi*, default *Libri*), **"Ce l'ho" con formato** (`user_media_ownerships`), **saghe** da fonti o manuali (`1.5`, più saghe per libro, prossimo volume e volumi mancanti; aggiunta per tutti, modifica/eliminazione solo Admin), **consigliati** predefiniti col motore di Vita + pulsante esplicito *"Altri libri simili"* su Big Book API senza alcun salvataggio dei risultati (solo `big_book_id`), statistiche e nuova media giornaliera pagine in SQL `Europe/Rome` senza doppi conteggi, `italy_release_date` comune solo Admin + override personale utente, recensioni `private` allineate a Film/Serie TV e `private_notes` invisibile a chiunque altro (inclusi Admin). Chiavi `GOOGLE_BOOKS_API_KEY` e `BIG_BOOK_API_KEY` opzionali solo in `/opt/vita/.env` (`chmod 600`, ricreando `backend` + `frontend`).
- **`v15.10.1` — Importazione Libri Goodreads & The StoryGraph (`FEAT-004C / LIBRI-IMPORT`)**: Importatore CSV unificato in 2 passi (anteprima dry-run + conferma esplicita) per **Goodreads** e **The StoryGraph** (formati, riletture con intervalli date, voti a mezze stelle con conservazione voto grezzo, recensioni, copie possedute e scaffali → Liste personali), appoggiato direttamente allo schema della `v15.10.0`. **Decisione aperta**: dove mettere le `Private Notes` di Goodreads dopo la rimozione di `private_notes` in `v15.10.0` (proposta nel piano: ignorarle di default segnalandolo in anteprima, con opzione facoltativa per importarle nella recensione forzando visibilità `"Solo io"`).
- **`v15.10.x` — Promozione Serie TV `shadow → table` (`TRACKERS-075`), Pulizia Post-`table` (`TRACKERS-065` & `PERF-HEALTH-001`), Rifiniture Libri (`TRACKERS-073`/`TRACKERS-074`), `SCAN-001` & Import Bingers in 2 Passi (`TRACKERS-071`)**:
  - **`TRACKERS-075`**: passaggio di `user_series_progress` da `shadow` a `table` **non prima del 6–7 gennaio 2027** e solo dopo **10–14 giorni puliti** senza differenze/errori;
  - **`TRACKERS-065` & `PERF-HEALTH-001`**: solo dopo `TRACKERS-075`, riallineamento non-bloccante dei flussi sync Serie TV rimasti in allowlist, rimozione degli endpoint monolitici legacy (`GET /trackers/series`, `GET /trackers/movies` e vecchi endpoint sostituiti in `v15.9.16`), job server-side crediti/provider e rivalutazione del test `shadow100` / reattività `/health`;
  - **`FEAT-004D`**, **`SCAN-001`**, **`TRACKERS-073`** & **`TRACKERS-074`**: dopo `v15.10.0` e `v15.10.1`, attività manuali Admin sulle saghe/titoli (`TRACKERS-074`), inserimento lettura/recensione con solo anno in UI (`TRACKERS-073`), scanner fotocamera unico **`SCAN-001`** condiviso tra **Libri (ISBN)** e **Spesa (EAN/UPC)**;
  - **`TRACKERS-071`** *(separata da `TRACKERS-065`)*: anteprima `?dry_run=true` prima di confermare l'importazione Bingers e tabella espandibile degli episodi/film ignorati.
- **`v15.x.x` (Trackers Social & Rifiniture)**: **Homepage Trackers** con feed aggiornamenti degli amici (`TRACKERS-056`), possesso/scaffali (`TRACKERS-051`), profili media (`TRACKERS-053`), liste spesa pinnate (`FEAT-001`) e filtro categorie calendario (`CAL-002`).
- **v16.0.0 — Studio & Lavoro**: Nuovo macro-modulo **Studio** (`STUDY-001` con esami, suddivisione libri/sbobine su ritmo pagine/ora, Spaced Repetitions +1/+3/+7 giorni e studio libero) e **Lavoro** (`FEAT-011` con turni personalizzabili 8h/12h/24h su calendario e task dedicate).
- **v17.0.0 — Cibo & Cucina**: Nuovo macro-modulo **Cibo** (`FEAT-006` con Ricettario, Meal Prep settimanale, integrazione automatica lista della spesa e dashboard dispensa/scadenze).
- **v18.0.0 — Liste & Giardino Personale**: Nuovo macro-modulo **Liste** (`FEAT-005` con Posti da visitare, Link/Siti utili, Wishlist oggetti, Videogiochi, Liste libere e **Cura delle Piante / Giardino Personale**).
- **Versione Futura — Finanze**: Nuovo macro-modulo **Finanze** (`FIN-001` con gestione spese/entrate, budget e integrazione bancaria automatica dei movimenti).

---

## 📺 1. Media & Trackers (Libri, Serie TV & Funzionalità Evolutive)

> 🗄️ **Moduli Serie TV, Film, Libri & Ottimizzazioni Scalabilità Completati**: I moduli completi delle **Serie TV**, dei **Film** e dei **Libri** (`FEAT-004 (Libri)`), tutte le standardizzazioni Trackers (`TRACKERS-062`, `TRACKERS-063` — [`docs/TRACKERS_STYLE_GUIDE.md`](file:///c:/Users/Fabrizio/Desktop/app/smart/v14/docs/TRACKERS_STYLE_GUIDE.md)), il ciclo di scalabilità Serie TV fino a 100.000 episodi (`TRACKERS-064`, `PERF-002`, `TRACKERS-067`, `TRACKERS-066`) e lo **Split Catalogo Film, Statistiche Film SQL `Europe/Rome`, Notifiche Paginate & Resilienza TMDB 24h** (`TRACKERS-068`, `TRACKERS-069`, `v15.9.13`) sono stati completati e archiviati in [`docs/BACKLOG_ARCHIVE.md`](file:///c:/Users/Fabrizio/Desktop/app/smart/v14/docs/BACKLOG_ARCHIVE.md).

### [TRACKERS-072] Statistiche Film e Serie TV: scheda Star e allineamento ai Libri *(Target: v15.10.x — dopo la pubblicazione della v15.10.0)*
- **Obiettivo**: Estendere a **Film** e **Serie TV** (Desktop e Mobile) i miglioramenti introdotti sui Libri nel Blocco 7C-TER, senza toccare `user_series_progress`, trigger o registro differenze:
  1. **Nuova scheda `"Star"` nelle statistiche (Desktop e Mobile)** — equivalente ad `"Autori e saghe"` dei Libri, caricata **solo all'apertura della scheda** con endpoint dedicati `O(1)` (`GET /trackers/movies/stats/stars` e `GET /trackers/series/stats/stars`, zero chiamate esterne):
     - **Film**: a sinistra `"Le tue star"` (attori più visti) e a destra `"I tuoi registi"`.
     - **Serie TV**: a sinistra `"Le tue star"` (attori più visti) e a destra `"I tuoi creatori"` (non i registi, che cambiano da una puntata all'altra).
     - **Dati per persona**: foto (da `profile_path` TMDB già salvato o iniziali), nome, numero di **titoli diversi visti** e percentuale sul totale dei titoli diversi visti; le ri-visioni (rewatch) non contano; segue il periodo scelto; clic = apre la scheda persona già esistente (`PersonDetailModal` via `tmdb_person_id`).
  2. **Allineamento periodo su proiezioni e velocità**: verificare e allineare ai Libri eventuali casi limite dove oggi non è già così (es. periodo interamente futuro o senza dati).
  3. **Numeri grandi da `10.000` in su**: applicare il formato compatto per difetto (`"10K"`, `"10,2K"`, `"125K"`, intero nel tooltip e nei campi di modifica) riusando la funzione comune già creata per i Libri (`frontend/src/utils/numberFormatUtils.ts` → `formatCompactCount`).
- **Risultati dello studio in sola lettura su `test-smart`**:
  - **Dati già salvati**:
    - `tmdb_movies.credits_summary` (JSON): **811 / 811** film presenti (807 tracciati distinti, **0 mancanti**), con `id` persona TMDB (`811/811`), `profile_path` (`811/811`), `department='Acting'` (`810/811`, media `18,8` attori/film) e `department='Directing'` (`809/811`).
    - `tmdb_series.credits_summary` (JSON) + `tmdb_series.creators` (VARCHAR): **1.750 / 1.750** serie presenti (1.745 tracciate distinte, **0 mancanti**), con `id` persona TMDB (`1.750/1.750`), `profile_path` (`1.750/1.750`), `department='Acting'` (`1.750/1.750`, media `20,8` attori/serie) e `department='Creator'` (`1.697/1.750`; le restanti 53 sono serie/documentari/anime senza creatore dichiarato su TMDB).
  - **Cosa manca e chiamate esterne**: **0 chiamate TMDB** per i titoli già in catalogo su `test-smart`. Eventuali nuovi titoli vengono già arricchiti dal sync TMDB ordinario all'aggiunta/apertura. I **Termini d'uso TMDB** consentono il salvataggio in cache dei metadati e dei percorsi relativi `profile_path` (immagini caricate dal CDN `image.tmdb.org` con attribuzione TMDB visibile nell'app; mai file immagine salvati nel DB).
  - **Migrazione e impatto velocità**: **nessuna migrazione DB necessaria**. Con endpoint separati caricati on-demand all'apertura della scheda `Star`, servono **1–2 query SQL Core `O(1)`** sui soli titoli visti dall'utente nel periodo (`~10–30 ms` stimati su 500 titoli, impatto zero su `full-stats` e zero modifiche a `user_series_progress`).
  - **Comportamento attuale sul periodo**: né Film né Serie TV hanno oggi card "Velocità" o "Giorni consecutivi"; le `Proiezioni future` (`watchlist_forecast`) con periodo scelto usano **già** il ritmo del periodo (`compute_effective_period_days`, che taglia `eff_end` a oggi escludendo i giorni futuri), mentre in `Generale` usano la media degli ultimi 365 giorni.
- **Rischi principali**:
  - `credits_summary` su TMDB conserva i primi ~20 attori del cast (non il cast completo di comparse), scelta coerente con "Le tue star" ma da tenere presente per attori secondari non in top 20.
  - Le 53 serie senza `Creator` in `credits_summary` (o con soli nomi testuali in `tmdb_series.creators`) vanno gestite con fallback pulito senza errori né falsi conteggi.
  - Su Film/Serie TV esistono più nomi/stati di periodo (es. `start_date > today`): aggiungere guardia esplicita di stato vuoto come nei Libri.
- **Stima blocchi necessari**: **2 blocchi** — *Blocco 1*: backend (`GET /trackers/movies/stats/stars`, `GET /trackers/series/stats/stars`, guardia periodo futuro, test `O(1)`); *Blocco 2*: UI scheda `Star` Desktop + Mobile (`PersonDetailModal`) + adozione `formatCompactCount` su statistiche/obiettivi Film e Serie TV.
- **Stato**: 🔴 Da Strutturare / Da Implementare *(Desktop & Mobile — Target: `v15.10.x`, post `v15.10.0`)*.

### [TRACKERS-071] Importazione Bingers Protetta in 2 Passi: Anteprima Dry-Run, Dettaglio Voci Non Abbinate & Matching Esteso *(Target: v15.10.x)*
- **Contesto & Verifica Attuale (`v15.9.13.2`)**: La prova reale di re-import dell'intero archivio Bingers su `test-smart` (`dana.darc` e `fap_distro`, inclusi *The Office US*, *Brooklyn Nine-Nine* e anime multi-stagione) conferma che **non si ricreano più né episodi fantasma né film segnaposto né doppie visioni** (bloccati sia nel codice dalla `v15.9.12.1`/`v15.9.13` sia dal vincolo `uq_tmdb_episodes_series_season_ep`). Restano però 4 miglioramenti di trasparenza e copertura da introdurre:
  1. **Anteprima Prima della Conferma (`?dry_run=true`)**: dividere l'importazione Bingers (Web e Mobile) in due passi — (a) analisi del file ZIP/CSV senza scrivere sul DB con riepilogo chiaro (*serie/film da aggiungere, visioni nuove vs già presenti, rimappature automatiche `episode_groups`/anime applicate, voci fuori numerazione ignorate*), e (b) conferma esplicita dell'utente per salvare.
  2. **Riepilogo Dettagliato in UI degli Episodi e Film Ignorati**: mostrare in `BingersSyncCard` e `MobileBingersSyncCard` un riquadro espandibile raggruppato per serie/film che elenca gli elementi già restituiti dal backend in `skipped_unmatched_episodes` e `skipped_unmatched_movies` (oggi la UI mostra solo il conteggio numerico nel banner).
  3. **Distinzione Errore Rete TMDB vs Inesistente su TMDB**: se TMDB va in timeout durante il pre-sync di una serie nuova non ancora in cache, segnalarla separatamente come *"TMDB temporaneamente non raggiungibile — riprova"* senza creare una scheda `TMDBSeries` priva di metadati/locandina.
  4. **Copertura Casi Limite di Matching**: valutare tolleranza `±1 anno` sul titolo originale nel fallback `404` dei film (es. *Arthur and the Great Adventure* `2010` CSV vs `2009` TMDB `42949`) e biiezione inversa `1 stagione lunga Bingers -> N stagioni TMDB` quando univoca.
- **Stato**: 🔴 Da Strutturare / Da Implementare *(Desktop & Mobile — Target: `v15.10.x`)*.

### [TRACKERS-070] Valutazione Spostamento Visioni `S02` di *A tutto reality - L'isola* (`6618`) su *A tutto reality - Azione!* (`8616`) *(Solo su Richiesta Utente)*
- **Descrizione**: Nella bonifica `v15.9.12.1` degli episodi segnaposto Bingers, i `27` episodi `S02E01..27` presenti su `tmdb_id = 6618` (*A tutto reality - L'isola*, stato `dropped`) sono stati lasciati intatti da `UNSAFE_SKIP` per non perdere visioni, poiché su TVDB *Total Drama* raggruppa tutte le stagioni sotto un'unica serie mentre su TMDB la `Stagione 2` è catalogata come serie separata **`tmdb_id = 8616` (*A tutto reality - Azione!*, `27` episodi)**. Valutare in futuro lo spostamento di quelle `27` visioni da `6618` (`S02`) a `8616` (`S01`) **esclusivamente se richiesto dall'utente interessata**.
- **Stato**: 🔴 Opzionale / Solo su Richiesta *(Priorità: Bassa)*.

### [TRACKERS-073] Libri: Inserimento Lettura o Recensione con Solo Anno dall'Interfaccia *(Target: v15.10.x)*
- **Descrizione**: Permettere all'utente di inserire una nuova lettura completata o recensione Libri indicando **solo l'anno** (senza giorno e mese precisi) direttamente dall'interfaccia Web Desktop e Mobile (`BookReviewForm` e modale recensione mobile).
- **Stato Tecnico**: Il backend supporta già integralmente `finished_date_precision: "year"` e `finished_year` (Blocco 4B) e le statistiche trattano già correttamente le letture con solo anno (incluse in anno/totale, escluse dal grafico mensile); la UI attuale mostra già `"Anno YYYY"` per letture salvate con solo anno ma non espone il selettore per inserirne di nuove.
- **Stato**: Backend 🟢 Completato | Frontend 🔴 Da Implementare *(Desktop & Mobile — Target: `v15.10.x`)*.

### [TRACKERS-074] Post-Pubblicazione Libri (Solo a Mano da Pannello Admin): Saghe & Titoli da Sistemare *(Target: Post v15.10.0)*
- **Descrizione**: Interventi manuali da eseguire **una tantum dal pannello Admin Libri** subito dopo la pubblicazione in produzione della `v15.10.0`, mantenendo **zero eccezioni nel codice** per singole saghe o libri:
  1. **Creare manualmente le saghe**: *I Bastardi di Pizzofalcone*, *Rocco Schiavone* e *Il commissario Ricciardi*.
  2. **Correggere manualmente i titoli imprecisi** nelle saghe: *The Witcher* e *Mistborn*.
- **Stato**: 🔴 Da Eseguire a Mano da Pannello Admin dopo il rilascio della `v15.10.0`.

### [TRACKERS-075] Progressi Serie TV: Passaggio `user_series_progress` da `shadow` a `table` *(Target: v15.10.x — non prima del 6–7 gennaio 2027)*
- **Descrizione**: Promozione operativa in produzione della tabella pre-calcolata `user_series_progress` dalla modalità di verifica `shadow` alla modalità attiva `table`.
- **Vincoli Obbligatori**:
  - **Finestra minima**: **non prima del 6–7 gennaio 2027**;
  - **Condizione di ingresso**: solo dopo **10–14 giorni consecutivi puliti** nel registro controlli (`series_progress_mismatch_log` e `series_progress_check_runs` senza differenze né errori).
- **Dipendenze sbloccate dopo il completamento**: avvio della pulizia post-split **`TRACKERS-065`** e rivalutazione del test di carico / reattività `/health` **`PERF-HEALTH-001`**.
- **Stato**: 🔴 In Attesa Finestra e Periodo Pulito *(≥ 6–7 gennaio 2027)*.

### [TRACKERS-065] Pulizia Endpoint Monolitici Legacy & Job Sync Server-Side Crediti/Provider *(Target: v15.10.x — dopo `TRACKERS-075`)*
- **Descrizione**: Dopo il completamento degli split Serie TV (`v15.9.9`), Film e Notifiche (`v15.9.13`), e **solo dopo `TRACKERS-075` (promozione `user_series_progress` da `shadow` a `table`)** (attività mantenuta separata da `TRACKERS-071`):
  1. **Rimozione Endpoint Legacy**: eliminare `GET /trackers/series` e `GET /trackers/movies` monolitici una volta aggiornati tutti i dispositivi all'APK `v15.9.15+`.
  2. **Rimozione delle 3 Vecchie Rotte Amici**: eliminare `GET /trackers/movies/{tmdb_id}/friends-reviews`, `GET /trackers/series/{tmdb_id}/friends-reviews` e `GET /trackers/episodes/{episode_id}/friends-reviews` (sostituite dal Blocco 4D `/trackers/friends/...`) **solo quando nessun dispositivo usa più APK precedenti alla `v15.10.0`**.
  3. **Sync Crediti & Piattaforme Lato Server**: spostare il backfill periodico di `credits_summary` e `watch_providers` in un job schedulato del backend anziché guidarlo dal client mobile.
  4. **Correzione Ordine Route `GET /trackers/series/match`**: in [`backend/domains/trackers/router.py`](file:///c:/Users/Fabrizio/Desktop/app/smart/v14/backend/domains/trackers/router.py) spostare `GET /trackers/series/match` prima di `GET /trackers/series/{tmdb_id}` (oggi intercettata come `tmdb_id="match"` con risposta `422`), da eseguire dopo il passaggio di `user_series_progress` alla modalità `"table"`.
- **Stato**: 🔴 Da Strutturare / Da Implementare *(Backend & Frontend — Target: `v15.10.x` dopo `TRACKERS-075`)*.

### [TRACKERS-076] Finestra di Rimozione Film e Serie TV: Testo & Opzione "Elimina anche tutto lo storico" *(Target: v15.10.x)*
- **Descrizione**: Allineare la finestra di conferma rimozione dalla libreria di **Film** e **Serie TV** (Desktop e Mobile) al comportamento reale e a quanto introdotto nei Libri:
  1. Chiarire nel testo che lo storico rimane salvato sul DB (e torna visibile se il titolo viene riaggiunto).
  2. Aggiungere, solo se esiste uno storico per quel titolo, la casella facoltativa **spenta di base** *"Elimina anche tutto lo storico"* con relativo avviso esplicito prima della cancellazione definitiva dei soli dati dell'utente (visioni, recensioni, commenti, tag, citazioni).
- **Stato**: 🔴 Da Strutturare / Da Implementare *(Desktop & Mobile — Target: `v15.10.x`)*.

### [TRACKERS-077] Estensione Log Serie TV & Puntate (Blocco 4D) *(Target: v15.10.x — solo dopo `TRACKERS-075`)*
- **Descrizione**: Colmare i piccoli limiti di schema emersi nel Blocco 4D (Sezione Amici unificata) su Serie TV e singole Puntate, **solo dopo** il completamento di **`TRACKERS-075`** (passaggio `user_series_progress` a `table`):
  1. Su `tv_user_series_logs`: eventuale collegamento esplicito tra una recensione della serie e il numero ciclo di rewatch (ed eventuale piattaforma se utile).
  2. Su `tv_user_episode_logs`: aggiunta colonne `created_at` / `updated_at` e supporto ai tag recensione (`tracker_review_tags`) anche sulle singole puntate.
- **Stato**: 🔴 Da Strutturare *(Solo dopo `TRACKERS-075` — Priorità: Bassa)*.

### [TRACKERS-078] Pulizia Finale Fase Contract Libri: `book_catalog` e Colonne Legacy *(Target: Post-stabilità `v15.10.0`)*
- **Descrizione**: Rimozione definitiva (fase *Contract* Expand/Contract) della vecchia tabella `book_catalog` e delle colonne legacy inutilizzate (`book_id`, `custom_title`, `custom_authors`) conservate per la compatibilità di rollback con `v15.9.20`.
- **Vincoli Obbligatori**: eseguire **solo quando la `v15.10.0` è stabile in produzione** e il ritorno alla `v15.9.20` non serve più, **dopo un backup verificato**.
- **Stato**: 🔴 In Attesa Stabilità `v15.10.0` *(Priorità: Bassa)*.

### [FEAT-004D / LIBRI-AUTORI] Scheda Autore Libri & Gestione Futura Omonimi in Admin *(Core in `v15.10.0` / Evoluzione Futura)*
- **Stato Attuale**:
  - **Backend & Web Desktop**: 🟢 **Completati** nella `v15.10.0` (Blocchi `7B-2` e `7B-2-BIS` su `PersonDetailModal` + cache Wikidata/Wikipedia + `book_author_identity`).
  - **Mobile**: 🟡 Pianificato nel Blocco **`8A`** della `v15.10.0`.
- **Possibile Lavoro Futuro (Facoltativo)**: introduzione di una tabella dedicata `book_authors` per consentire agli Admin fusioni, correzioni manuali di autori omonimi o impostazione manuale di foto/nomi canonici se le regole automatiche non bastassero in casi particolari.
- **Stato**: 🟢 Core Desktop completato | 🟡 Mobile in `8A` | 🔴 Gestione Admin omonimi opzionale futura.

### [PERF-HEALTH-001] Rivalutazione Test `shadow100` e Reattività `/health` dopo `TRACKERS-075` *(Target: v15.10.x)*
- **Contesto**: La misura comparativa 10+10 su `test-smart` (processi nuovi alternati) ha mostrato che `test_pg17_100_concurrent_requests_in_shadow_mode_pool_safe` supera i `500 ms` su `/health` **già sul tag `v15.9.20`** (`7/10` giri, mediana dei massimi `813,2 ms`, picco `1438,5 ms`), in modo analogo al codice attuale (`8/10`, `845,8 ms`, picco `1168,0 ms`).
- **Azione prevista**: una volta completata **`TRACKERS-075`** (promozione di `user_series_progress` da `shadow` a `table`, senza toccare nulla adesso), rivalutare il test `shadow100` e misurare la reattività reale di `/health` sotto carico in modalità `table`.
- **Stato**: 🔴 Da Valutare *(Solo dopo `TRACKERS-075`)*.

### [TRACKERS-056] Homepage Trackers — Feed Attività & Update Amici *(Target: v15.x.x)*
- **Descrizione**: Pagina principale unificata dell'area Trackers pensata come vetrina e feed sociale in tempo reale delle attività degli amici (nel rispetto dei permessi di visibilità):
  - **Feed Aggiornamenti Amici**: cronologia visiva degli ultimi traguardi e movimenti degli amici su tutti i tracker attivi (es. **quale film hanno visto** e con quale voto/recensione, **che serie TV stanno guardando** o quali episodi/stagioni hanno visto, **che serie hanno completato**, **quale libro hanno letto** o iniziato, ecc.).
  - **Filtri Rapidi & Cross-Tracker**: possibilità di filtrare il feed per tipo di media (Film, Serie TV, Libri, ecc.) o per singolo amico, con accesso diretto alla scheda dettaglio del titolo o al profilo media dell'utente (`TRACKERS-053`).
  - **Integrazione Incrocio Liste**: eventuale box/scorciatoia per il confronto liste miste tra amici (evoluzione di `SeriesMatchModal`).
  - **Vincolo Architetturale**: implementare fin dal primo giorno un endpoint paginato a cursore keyset (`GET /trackers/feed?cursor=...`, mai `OFFSET`), con confini giorno `Europe/Rome` calcolati in Python e salvataggio offline della sola prima pagina.
- **Stato**: 🔴 Da Strutturare / Da Implementare *(Desktop & Mobile — Target: `v15.x.x`)*.

### [TRACKERS-051] Possesso, Provenienza & Collocazione Media (Film & Libri) + Organizer Librerie/Scaffali & Prestiti
- **Cosa viene anticipato subito nella `v15.10.0` (Libri)**:
  - Creazione della tabella condivisa ed estendibile **`user_media_ownerships`** (già predisposta con `media_type`, `book_work_id`, `book_edition_id`, `movie_tmdb_id`, `owned_format`, `copies_count`, `location_label`, `loaned_to`, `loaned_at`, `loan_notes`) e del modale **"Ce l'ho" / "Segna come posseduto"** per i **Libri** (Desktop & Mobile) con selezione dei formati posseduti (*Carta*, *eBook*, *Audiolibro*) e numero copie.
- **Cosa resta da implementare in `TRACKERS-051` nelle versioni successive**:
  1. **Estensione ai Film & Supporti Dettagliati**:
     - **Film**: modale *"Segna come posseduto"* per registrare acquisto digitale e piattaforma (es. Prime Video, Apple TV, Google Play), copia locale (PC, NAS, Hard Disk esterno) o formato fisico (DVD / Blu-ray).
     - **Libri (dettaglio supporto)**: eventuale specifica del dispositivo/store digitale (es. Kindle, Kobo, PC/tablet).
  2. **Organizer Librerie & Scaffali (Libri)**:
     - Definizione di **librerie / ambienti** (es. *Libreria Salotto*, *Studio*) e **scaffali / ripiani** interni per assegnare a ogni libro posseduto la sua posizione fisica esatta e filtrarlo per scaffale.
  3. **Gestione Prestiti (Libri & Supporti Fisici)**:
     - Segnalazione di un libro o supporto fisico come **prestato** (persona, data del prestito, note riservate e stato di restituzione con filtro rapido *"In prestito"*).
- **Stato**: 🟡 Base *"Ce l'ho"* per formato Libri anticipata in `v15.10.0` | 🔴 Scaffali, Prestiti & Film da implementare in `v15.x` *(Desktop & Mobile — Priorità: Media-Alta)*.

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

> 🗄️ **Ricerca & Confronto Prezzi per Brand (`SHOPPING-004`, `v15.9.17`)**: Completato e archiviato in [`docs/BACKLOG_ARCHIVE.md`](file:///c:/Users/Fabrizio/Desktop/app/smart/v14/docs/BACKLOG_ARCHIVE.md).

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

## 🔔 5. Notifiche, Social, Privacy & Condivisione

> 🗄️ **Privacy & Permessi Cross-Utente Completato (`PRIV-001` — `v15.9.18`)**: Giudizi marche personali isolati in `shopping_user_brand_judgments` (con assegnazione dei 6 giudizi storici), modifica/eliminazione negozi e marche solo Admin, blindatura notifiche/push/commenti/inviti solo tra amici accettati e cestino eliminazione commenti sotto le recensioni — dettagli completi in [`docs/BACKLOG_ARCHIVE.md`](file:///c:/Users/Fabrizio/Desktop/app/smart/v14/docs/BACKLOG_ARCHIVE.md).

> 🗄️ **Promemoria Multipli Task, Eventi & Sblocco Automatico Time Capsule Completato (`NOTIF-002`)**: Aggiunti promemoria multipli su Task ed Eventi (pulsante sveglia accanto a Scadenza/Data, modale centrale multi-selezione con sezione *Personalizzata* a rigo unico), scheduler 60s su Proxmox con deduplicazione `reminder_dispatches`, push Android (`vita_reminders`) con deep-link al giorno e sblocco automatico in background delle Capsule Temporali — dettagli completi in [`docs/BACKLOG_ARCHIVE.md`](file:///c:/Users/Fabrizio/Desktop/app/smart/v14/docs/BACKLOG_ARCHIVE.md).

> 🗄️ **Archivio Notifiche Permanente Completato (`FEAT-013`)**: La pagina dedicata allo storico permanente delle notifiche (`/notifications` su Desktop & Mobile, con filtri per tipologia, stato lettura, intervallo date e deep-link diretto a 0ms) è stata completata e archiviata in [`docs/BACKLOG_ARCHIVE.md`](file:///c:/Users/Fabrizio/Desktop/app/smart/v14/docs/BACKLOG_ARCHIVE.md).

---

## ⚙️ 6. Citazioni & Sistema

> 🗄️ **Modulo Meteo Open-Meteo Desktop & Mobile Completato**: L'intera revisione e integrazione del sistema meteo (`WEATHER-002`, inclusi Open-Meteo 16gg, storico mensile on-demand, finestra atmosferica Desktop con fasi lunari reali, striscia rotante Citazione ↔ Meteo in Home Mobile, widget in Giorno/Settimana/Mese, ricerca città in modale centrato e modale dettagli a tutta pagina su smartphone) è stata completata e archiviata in [`docs/BACKLOG_ARCHIVE.md`](file:///c:/Users/Fabrizio/Desktop/app/smart/v14/docs/BACKLOG_ARCHIVE.md).

> 🗄️ **Sincronizzazione Citazioni & Archivio Citazioni Personali Completato (`FEAT-010`)**: La sincronizzazione centralizzata della citazione del giorno (`user_quotes` + `daily_quote_selections`, mazzo unito `quotes.csv` + frasi personali per utente) e il modulo Archivio **Citazioni & Autori** (`/quotes` Desktop & Mobile con slider Citazioni/Autori, tabella conteggi per autore e ricerca filtrata) sono stati completati e archiviati in [`docs/BACKLOG_ARCHIVE.md`](file:///c:/Users/Fabrizio/Desktop/app/smart/v14/docs/BACKLOG_ARCHIVE.md).

### [QUOTE-NOTIF-001] Notifica Giornaliera con la Citazione del Giorno *(Target: v15.x)*
- **Descrizione**: Invio automatico di una notifica giornaliera contenente la citazione del giorno dell'utente (la stessa mostrata in Home, rispettando l'eventuale mazzo personale + `quotes.csv`):
  1. **Orario Personalizzabile**: abilitazione opzionale dalle Impostazioni con scelta dell'orario preferito (es. al mattino o in qualsiasi altro momento della giornata, valutato nel fuso `Europe/Rome`).
  2. **Integrazione Scheduler & Push**: riutilizzo del loop scheduler su Proxmox (con deduplicazione giornaliera anti-doppioni) per recapitare la notifica push su Android e/o in-app.
- **Stato**: 🔴 Da Strutturare / Da Implementare *(Priorità: Media)*.

---

## 🤖 7. Ricerca, Studio di Fattibilità & Integrazione AI (Intelligenza Artificiale)

> 🛡️ **Regole Comuni Obbligatorie per Ogni Funzione AI (Valide per `AI-001`, `AI-002`, `AI-003` e future)**:
> - **Spenta di default** con **consenso esplicito per singolo utente**.
> - **Invio dei soli dati minimi** necessari alla richiesta; **mai inviare dati di altri utenti**.
> - **Limite di costo** configurabile e **chiave API solo in `.env`** (mai in Git né nelle immagini Docker).
> - **Degradazione completa**: l'app deve continuare a funzionare integralmente anche senza AI attiva.
> - **Valutazione preliminare obbligatoria**: prima di sviluppare qualsiasi funzione AI, eseguire un confronto documentato tra **servizio esterno** e **modello locale** su **costi, privacy e risorse del server**.

### [AI-001] Assistente Intelligente, Voice-to-Action & Automazioni LLM
- **Descrizione**: Studio di fattibilità, analisi architetturale e prototipazione per integrare modelli LLM, Speech-to-Text e Structured Outputs all'interno di Vita per trasformare l'app in un assistente proattivo e contestuale.
- **Architettura Provider**: Supporto modulare per inferenza locale privata (Ollama / Whisper.cpp su NAS Docker) oppure API Cloud ad alte prestazioni (Gemini Flash, OpenAI) selezionabili dalle impostazioni.
- **Casi d'Uso Chiave**:
  1. **Voice-to-Action**: Registrazione vocale rapida da smartphone e creazione automatica strutturata di task con scadenza o inserimento articoli nella lista spesa corretta.
  2. **Assistente Personale & Daily Briefing**: Sintesi vocale/testuale del giorno all'apertura dell'app e query in linguaggio naturale sulla propria agenda (*"Quando scade l'assicurazione auto?"*, *"Cosa devo comprare da Leroy Merlin?"*).
  3. **AI Task Breakdown**: Scomposizione automatica di un macro-obiettivo in sotto-task sequenziali con scadenze suggerite.
  4. **Correlazioni Benessere (Mood & Habits)**: Analisi periodica che incrocia l'umore (*Mood Entries*) con le abitudini completate per individuare pattern positivi o fattori di stress.
- **Stato**: 🔴 Da Analizzare / Prototipare *(Priorità: Media-Alta)*.

### [AI-002] Consigli Personalizzati (Film, Serie TV, Libri) *(Non pianificata prima di Libri `v15.10.0` e pulizia Serie TV `TRACKERS-065`)*
- **Descrizione**: Sistema di raccomandazioni personalizzate per Film, Serie TV e Libri strutturato in due fasi progressive:
  1. **Fase 1 (senza AI)**: calcolo di un punteggio deterministico basato su generi, persone (registi, attori, autori), voti e statistiche dell'utente; esclude automaticamente i titoli già visti/letti o scartati; mostra in chiaro il **motivo del consiglio** e include il pulsante **"Non mi interessa"**.
     - **Consigli Libri più precisi con dati liberi** *(da valutare dopo la `v15.10.1`, nessuno sviluppo ora)*: arricchire i consigli Libri usando dati liberi CC0 da Wikidata (argomenti, epoca, ambientazione, premi e movimento letterario), con risultati salvabili in cache/DB nel rispetto dei termini, e in seguito pesare i voti personali dell'utente.
  2. **Fase 2 (facoltativa, con AI)**: richieste libere in linguaggio naturale e spiegazioni discorsive (nel rispetto delle *Regole Comuni AI*). Tutti i titoli proposti dall'AI vanno **sempre verificati sul catalogo reale** (TMDB / catalogo libri) prima di essere mostrati all'utente.
- **Stato**: 🔴 Da Progettare *(Non pianificata prima di Libri `v15.10.0` e pulizia Serie TV `TRACKERS-065`)*.

### [AI-003] Finanze con Assistente AI *(Non pianificata prima di Libri `v15.10.0` e pulizia Serie TV `TRACKERS-065`)*
- **Descrizione**: Assistente AI dedicato alla comprensione e pianificazione delle finanze personali (nel rispetto delle *Regole Comuni AI*):
  1. **Prerequisito**: sezione **Spese/Entrate** (`FIN-001`) con categorie, spese ricorrenti e budget, collegata al modulo Spesa **senza doppi conteggi**.
  2. **Ruolo rigoroso dell'AI**: tutti i **calcoli e le previsioni** sono sempre eseguiti dal codice deterministico; l'AI si limita a spiegare e suggerire, **senza inventare numeri** e **senza mai fornire consigli di investimento**.
  3. **Privacy**: dati finanziari visibili **solo al proprietario** e **mascherati anche in Admin** (`***`).
- **Stato**: 🔴 Da Progettare *(Non pianificata prima di Libri `v15.10.0` e pulizia Serie TV `TRACKERS-065`)*.

---

## ✉️ 8. Capsule Temporali & Messaggi al Futuro

> 🗄️ **Lettere al Futuro Te (Time Capsule) Completato (`FEAT-016` & `CAPSULE-001` — Desktop & Mobile)**: Il dominio backend cifrato at-rest (`time_capsules`, Fernet + occultamento lato server fino a `unlock_at`), la notifica permanente allo sblocco (`TIME_CAPSULE_UNLOCKED`), il tracciamento stato lettura (`read_at` con badge/pallino sulle sole lettere non lette), il restyling della tab `Messaggi`, la pagina Desktop (`/time-capsule`) e il modale mobile a tutta pagina (`MobileTimeCapsuleView` + `MobileTimeCapsuleReadModal`) sono stati completati e archiviati in [`docs/BACKLOG_ARCHIVE.md`](file:///c:/Users/Fabrizio/Desktop/app/smart/v14/docs/BACKLOG_ARCHIVE.md).

---

## 💰 9. Finanze & Gestione Bancaria *(Versione Futura)*

### [FIN-001] Sezione Finanze: Gestione Finanziaria & Collegamento Bancario *(Target: Versione Futura)*
- **Descrizione**: Nuovo macro-modulo per la gestione delle finanze personali e familiari, con sincronizzazione bancaria automatica:
  1. **Collegamento Bancario & Import Automatico Movimenti**: Integrazione con conto/carte (es. tramite API Open Banking / PSD2 come GoCardless/Nordigen, aggregatori o import automatico estratti) per acquisire automaticamente i movimenti in entrata e uscita sul conto.
  2. **Categorizzazione & Budget**: Classificazione delle transazioni per categoria (utenze, spesa, abbonamenti, trasporti, svago), budget mensili, entrate/uscite ricorrenti e saldo complessivo.
  3. **Integrazione con Spesa & Analytics**: Collegamento tra i movimenti/spese dei supermercati e i costi tracciati nel modulo Spesa (`FEAT-003`) **senza doppi conteggi**.
  4. **Assistente AI Finanze (`AI-003`)**: Spiegazioni e suggerimenti sopra i calcoli/previsioni del codice (senza inventare numeri, nessun consiglio di investimento, dati visibili solo al proprietario e mascherati anche in Admin).
- **Stato**: 🔴 Da Analizzare & Strutturare *(Versione Futura — Priorità: Media-Alta)*.

---

## 🚀 10. Progetti Futuri & Idee di Roadmap

### 10.1 Mobile & Esperienza Utente
- [ ] **[UI-004] Rimozione Residui Feedback di Successo (Google Calendar Sync & Valutazione Banner Admin) *(Target: v15.10.x)***: Il sistema globale `TrackerToast` (`showTrackerToast`) non contiene più alcun toast di successo o informazione (solo `warning` e `push`, presidiato da `performanceRulesGuard.test.tsx`). Restano: (1) 2 feedback temporanei a comparsa (`3,5s`) mostrati anche in caso di successo dopo `POST /google-calendar/sync` in [`CalendarHeader.tsx`](file:///c:/Users/Fabrizio/Desktop/app/smart/v14/frontend/src/components/dashboard/calendar/CalendarHeader.tsx#L48-L52) (righe `102–106`) e [`useMobileHomeLogic.ts`](file:///c:/Users/Fabrizio/Desktop/app/smart/v14/frontend/src/mobile/hooks/useMobileHomeLogic.ts#L222-L227) + [`MobileSyncFeedbackModal.tsx`](file:///c:/Users/Fabrizio/Desktop/app/smart/v14/frontend/src/mobile/components/home/MobileSyncFeedbackModal.tsx), da mantenere solo su errore; (2) i **banner verdi inline nel pannello Admin** (es. `AdminMediaSection`, `AdminBroadcastSection`, `AdminUsersSection`, `AdminCodesSection`, `AdminConfigSection`, ecc.): **prima di rimuoverli va progettato un segnale discreto chiaro** con cui l'Admin capisca che l'operazione è andata a buon fine.
- [ ] **[ADMIN-MOBILE-001] Pannello Admin Mobile per Interventi Rapidi di Emergenza**: Mini-console SU ottimizzata per smartphone (attualmente coperta dal placeholder *In Sviluppo* su `/admin`) per eseguire interventi amministrativi urgenti senza PC (es. ripristino password/utenti, codici invito, stato sistema, avvisi broadcast o manutenzione rapida).
- [ ] **[HOME-001] Riattivazione Oroscopo & Modale "Oggi in pillole" (Già sviluppati e messi nel cassetto)**: La striscia rotante Citazione ↔ Meteo è già attiva in Home Mobile (`MobileRotatingBriefingStrip`). Il parser Python self-hosted per l'oroscopo italiano (`backend/domains/horoscope/`), gli hook 0ms (`useHoroscope`, `useHoroscopePreference`), la card impostazioni (`MobileHoroscopeSettingsCard`) e il modale a tutt'altezza con barra inferiore a icone (`MobileDailyBriefingModal`) sono già codificati e conservati nel codebase per un eventuale utilizzo futuro.
- [ ] **[SCAN-001] Scanner Fotocamera Universale (ISBN, Codici a Barre & QR Code) *(Target: post `v15.10.1` come componente unico Libri + Spesa)***: Componente fotocamera unico condiviso in tutta l'app per leggere al volo **codici ISBN-10/13** (ricerca e aggiunta rapida libri, affiancando la digitazione manuale dell'ISBN già inclusa nella `v15.10.0`), **codici a barre EAN/UPC** (prodotti spesa e prezzi) e **QR Code** (link utili, condivisione liste/profili amici o importazione dati).
- [ ] **[GAME-001] Compagno Virtuale (tipo Tamagotchi) *(Stato: Da Progettare — non pianificata prima di Libri `v15.10.0` e pulizia Serie TV `TRACKERS-065`)***: Compagno digitale con **grafica originale** che cresce con **attività, routine e abitudini completate**, **senza alcuna AI**. **Non muore e non punisce le pause**; prevede un **limite giornaliero** e protezioni anti-abuso contro completamenti ripetuti o finti, ed è completamente **disattivabile** dall'utente.
- [ ] **Widget Android**: Widget per la schermata home dello smartphone per spuntare i task rapidi del giorno, la lista spesa e visualizzare la puntata in corso.

### 10.2 Agenda, Task & Pianificazione
- [ ] **Visualizzazione Vista Gantt / Timeline**: Per progetti complessi con sotto-task gerarchici e scadenze concatenate.
- [ ] **Report Settimanale / Mensile PDF**: Esportazione automatica di un documento riassuntivo con impegni svolti, abitudini rispettate, statistiche media consumati e bilancio dell'umore (*Mood Entries*).

### 10.3 Spesa & Dispensa
- [ ] **Condivisione Liste in Tempo Reale**: Aggiornamento real-time tra dispositivi diversi appartenenti allo stesso gruppo spesa (es. WebSocket / SSE).
- [ ] **Stima Totale Spesa Intelligente**: Calcolo del costo stimato del carrello prima della spesa basato sullo storico prezzi dei fornitori abituali.

### 10.4 Manutenzione, Database & Infrastruttura

> 🗄️ **Sicurezza Server `/opt/vita`, Ruoli PostgreSQL a Minimo Privilegio & `/health` Completati (`INFRA-003`, `INFRA-005`, `INFRA-006`, `INFRA-007` — `v15.9.14`)**: Tutti i segreti sono stati spostati fuori da Git e fuori dalle immagini Docker in `/opt/vita/.env` (`chmod 600`) e `/opt/vita/firebase-service-account.json` (`:ro`), con ruoli dedicati non-superuser `vita_app` e `vita_readonly` su PostgreSQL 17, ruolo `postgre` minuscolo in `NOLOGIN`, endpoint `GET /health` e chiusura di `/docs` in produzione — dettagli in [`docs/BACKLOG_ARCHIVE.md`](file:///c:/Users/Fabrizio/Desktop/app/smart/v14/docs/BACKLOG_ARCHIVE.md).

> 🗄️ **Deploy/Rollback Sicuro Proxmox & Ambiente `test-smart` su PostgreSQL 17 Completati (`INFRA-009` — `v15.9.10.1`)**: L'entrypoint backend sicuro (`container_entrypoint.py` con attesa DB 60s, `--migrate-only` pre-flight, `[BOOT][COMPAT]` e password mascherate), il salvataggio tag `:previous` con `rollback_proxmox.sh`, la disattivazione degli script/config di produzione che puntavano al vecchio QNAP e il nuovo database isolato `test-smart` su PostgreSQL 17 Proxmox (utente non-superuser `vita_test` + `REVOKE CONNECT FROM PUBLIC`) sono stati completati e archiviati in [`docs/BACKLOG_ARCHIVE.md`](file:///c:/Users/Fabrizio/Desktop/app/smart/v14/docs/BACKLOG_ARCHIVE.md).
> 🗄️ **APK Android Release (`assembleRelease`), Keystore Montata `:ro` & `versionCode` Monotono Completati (`INFRA-008` — `v15.9.15`)**: Passaggio da `assembleDebug` ad `assembleRelease` con stesso `applicationId` e stesso certificato `smartagenda.keystore`, credenziali estratte da `build.gradle` in `keystore.properties` non tracciato e montate `:ro` fuori dai layer Docker, `LEGACY_TRACKED_ALLOWLIST` svuotata in `scan_secrets.py` e guardia `versionCode` strettamente crescente (`> 15`) in `build_apk.ps1` / `build_all.ps1` (`INFRA-004` archiviata come non prevista) — dettagli in [`docs/BACKLOG_ARCHIVE.md`](file:///c:/Users/Fabrizio/Desktop/app/smart/v14/docs/BACKLOG_ARCHIVE.md).
> 🗄️ **Backup Completo `pg_dump` + Copia Cifrata Off-Site `age`/`rclone` & Disaster Recovery Completati (`INFRA-011` — `v15.9.17.1` solo-server)**: `pg_dump -Fc` + `.json.gz` integrale (`62` tabelle in `REPEATABLE READ`), conservazione `14/8/12` (`600`/`700`, protezione `pre_v15_9_*`/`conserva_*`, guardia anomalia dimensione), replica indipendente NAS SMB + Google Drive cifrata `age` (chiave classica X25519 nel gestore password, `rclone` `drive.file` + Cestino), `uploads/` + bundle cifrato `.env`/Firebase, watchdog `> 48h`, controllo mensile `verify_backup_restore.sh` su PG17 isolato, nuovo `crontab` UTC verificato in produzione (parità 1:1 su `family-smart` e ripristino reale da file scaricato da Google Drive sul PC) e guida [`docs/DISASTER_RECOVERY_GUIDE.md`](file:///c:/Users/Fabrizio/Desktop/app/smart/v14/docs/DISASTER_RECOVERY_GUIDE.md) — dettagli in [`docs/BACKLOG_ARCHIVE.md`](file:///c:/Users/Fabrizio/Desktop/app/smart/v14/docs/BACKLOG_ARCHIVE.md).
> 🗄️ **Server Non-Bloccante (`TECH-011` — `v15.9.16`)**: Completato e archiviato in [`docs/BACKLOG_ARCHIVE.md`](file:///c:/Users/Fabrizio/Desktop/app/smart/v14/docs/BACKLOG_ARCHIVE.md). **⚠️ Nota Operativa Permanente**: **NON aumentare mai il numero di worker Uvicorn (`--workers N`)** senza aver prima estratto in un processo/worker separato i job avviati nel `lifespan` (`reminder_scheduler_loop` ogni 60s e controllo notturno `04:15` di `user_series_progress`).
- [ ] **[INFRA-001] Valutazione Conversione Encoding `family-smart` da `SQL_ASCII` a `UTF8` (Produzione Proxmox)**: Il database `family-smart` in produzione (`192.168.11.15`, PostgreSQL 17) utilizza attualmente server encoding `SQL_ASCII` (ereditato dal dump storico). Valutare in futuro una migrazione pianificata a `UTF8`, preceduta obbligatoriamente da una scansione diagnostica **in sola lettura** su tutte le colonne testuali/JSON per individuare ed eventualmente bonificare eventuali sequenze di byte non valide in UTF-8.
- [ ] **[INFRA-002] Archiviazione Copie Dismesse `family-smart` e Vecchio `test-smart` sul NAS QNAP (`192.168.11.20`)**: Sia il database `family-smart` (copia dismessa al `5/11/2026`) sia il vecchio database `test-smart` presenti sul container PostgreSQL 11 del NAS QNAP (`192.168.11.20:5432`) sono **copie dismesse da archiviare**: non vanno toccate, usate né cancellate finché non ne verrà eseguito l'export d'archivio definitivo.
- [ ] **[TECH-010] Modularizzazione File Backend Storici (>400 righe)**: Suddivisione graduale in sotto-moduli snelli dei file backend più estesi (`shopping/service.py`, `shopping/repository.py`, `trackers/service.py`, `admin/router.py`) durante il ciclo `v15.10.x` o `v16.0.0`.
- [ ] **[TECH-012] Pulizia `DeprecationWarning` Starlette (`HTTP_422_UNPROCESSABLE_ENTITY`) *(Priorità: Bassa)***: Sostituire `status.HTTP_422_UNPROCESSABLE_ENTITY` con `status.HTTP_422_UNPROCESSABLE_CONTENT` nei servizi backend (inclusi `book_progress_helpers.py`, `book_state_service.py`, `book_logs_write_service.py` ed eventuali altri file legacy) per azzerare i warning di deprecazione in `pytest`.
> 🗄️ **Hardening Finale Pre-Libri (`SEC-001`, `INFRA-010`, `UI-LEGACY-001` — `v15.9.20`)**: Autenticazione obbligatoria aggiunta su `GET /weather/forecast` e `GET /weather/history`, `GET /admin/maintenance/download-seeds-zip` convertito in puro stream in memoria senza scritture su disco, rimozione totale di tutti i dialoghi nativi del browser (`window.alert`/`window.confirm`/`alert`/`confirm`) e di tutti gli `<input type="number">` con svuotamento definitivo delle allowlist nei test automatici — dettagli archiviati in [`docs/BACKLOG_ARCHIVE.md`](file:///c:/Users/Fabrizio/Desktop/app/smart/v14/docs/BACKLOG_ARCHIVE.md).
- [ ] **[ADMIN-PAG-001] Paginazione Griglie Admin Minori (Solo se Necessaria)**: Valutare paginazione server-side sulle griglie Admin minori (`categories`, `habits`, `countdowns`, `media/lists`, `media/quotes`, `users`) solo se il volume cresce oltre le poche centinaia di righe (`v15.10.x`).
- [ ] **[INFRA-012] Controllo Generale Periodico dell'App (Ogni 3–4 Mesi)**: Revisione programmata trimestrale/quadrimestrale su tutta l'applicazione — verifica prestazioni/query e stato DB (`family-smart` / `test-smart`), esito backup automatici e prova ripristino, scansione segreti (`scan_secrets.py --all-tracked`), aggiornamento dipendenze critiche, pulizia file/codice morto e rispetto delle regole in [`docs/PERFORMANCE_GUIDE.md`](file:///c:/Users/Fabrizio/Desktop/app/smart/v14/docs/PERFORMANCE_GUIDE.md).

### 10.5 Adeguamento App-Wide a `docs/PERFORMANCE_GUIDE.md` — Voci Aperte Residue

*(Le voci `TECH-011`, `PERF-003`, `PERF-004`, `PRIV-001`, `PERF-005`, `PERF-006` e `PERF-007` sono state completate in `v15.9.16`–`v15.9.19` e archiviate in [`docs/BACKLOG_ARCHIVE.md`](file:///c:/Users/Fabrizio/Desktop/app/smart/v14/docs/BACKLOG_ARCHIVE.md). Restano aperte le sole 2 macro-voci `v15.10.0` Libri e `v15.10.x` `TRACKERS-065`:)*

1. 🟡 **[FEAT-004B / LIBRI-PERF] Gravità 1 (Alta — Target `v15.10.0`, Piano Rev. 2 in [`docs/plans/v15_10_0_books_plan.md`](file:///c:/Users/Fabrizio/Desktop/app/smart/v14/docs/plans/v15_10_0_books_plan.md)) — Modulo Tracker Libri**:
   - *Schema & Dati*: separazione `Opera` (`book_works`) + `Edizioni` (`book_editions`) con migrazione semplificata a guardia `0` righe (`0` righe verificate sia su `family-smart` sia su `test-smart`, entrambi `SQL_ASCII` con normalizzazione Unicode e taglio byte UTF-8 in Python); rimozione di `GET /trackers/books` monolitico sostituito da `GET /trackers/books/summary` `1:1` (`4` query `O(1)`), dettaglio `['trackers', 'book-detail', workId]` offline 7gg (LRU 25) e sessioni a cursore keyset (`0 OFFSET`). `custom_title` e `custom_authors` lasciati inutilizzati; `italy_release_date` comune modificabile solo da Admin + override personale utente.
   - *Progressi, Possesso & Saghe*: 3 formati (*Carta*, *eBook*, *Audiolibro*; rilegatura facoltativa solo sull'Edizione) con conservazione valore originale e cambio edizione a tratti (`segment_number`), `"L'ho letto"` rapido (`day` con data inizio facoltativa, `year`, `unknown`), riletture, obiettivi annuali (*Libri*, *Pagine*, *Entrambi*), possesso multi-formato in `user_media_ownerships` e saghe N:M con decimali `1.5`.
   - *Statistiche & Fuso Orario*: `/stats`, `/full-stats` e `/reading-calendar` mensile in SQL `O(1)` con `Europe/Rome`, senza doppi conteggi e con media giornaliera pagine calcolata sui giorni distinti coperti (residuo distribuito su `[inizio, fine]` solo con inizio esplicito e fine precisa).
   - *Fonti, Big Book & Privacy*: ricerca Apple Books IT + Google Books (anche senza chiave) + Open Library su `external_service_cache` con raggruppamento visivo e scelta assistita su Opere già in Vita; consigliati predefiniti col motore di Vita e Big Book API invocata **solo** su click `"Altri libri simili"` senza alcun salvataggio dei risultati (solo `big_book_id` sull'Opera); recensioni `private` con voto visibile agli amici e `private_notes` invisibile a tutti (inclusi Admin). Seguito da **`v15.10.1` Import Goodreads & StoryGraph (`FEAT-004C`)** e poi **Scheda Autore (`FEAT-004D`) + `SCAN-001`**.
2. 🟠 **[TRACKERS-065] Sync Client-Side & Pulizia Post-`table` (Target `v15.10.x` post `shadow → table`)**:
   - `useAutoSyncTrackerCredits.ts` e `useAutoSyncSeriesProviders.ts` innescano ancora backfill dal telefono seguiti da `invalidateQueries` dell'intero riepilogo; riallineamento delle `9` route Serie TV rimaste in allowlist async (`TECH-011`), fix ordine route `GET /trackers/series/match` e rimozione endpoint legacy.
