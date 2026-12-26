# 📌 Backlog Funzionalità & Roadmap Progetto

Questo documento traccia in modo strutturato, prioritizzato e costantemente aggiornato tutte le **funzionalità aperte, in corso e pianificate** per l'applicazione **Vita**.

> 🗄️ **Storico Task Completati**: Tutte le attività completate con successo sono state archiviate e documentate in dettaglio in [`docs/BACKLOG_ARCHIVE.md`](file:///c:/Users/Fabrizio/Desktop/app/smart/v14/docs/BACKLOG_ARCHIVE.md). Il presente file contiene unicamente le attività aperte o future per garantire massima leggibilità e chiarezza operativa.

---

## 📊 Matrice di Stato Rapida (Attività Aperte & Future)

| ID | Attività / Funzionalità | Target | Ambito | Stato Backend | Stato Frontend | Priorità |
| :--- | :--- | :---: | :--- | :---: | :---: | :--- |
| **TECH-011** | **[Audit #3]** Audit Endpoint `async def` con Operazioni DB Sincrone o Chiamate Bloccanti su Worker Unico Uvicorn (`def` / `to_thread`, protezioni concorrenza/doppio tocco su PG17, gate sessioni/QueuePool & test statico; `9` route Serie TV invariate durante prova `shadow`) | **`v15.9.16`** *(solo server)* | `backend` / perf | 🟢 Completato | — | 🟢 **Completato (`v15.9.16`)** |
| **PERF-003** | **[Audit #2]** Spesa & Storico Prezzi — Paginazione a cursore cifrato + totali personali SQL su `/inventory-batches/paged`, Pool Prezzi Comune Anonimizzato (`YYYY-MM` + anti-deduzione + blocco scritture altrui), Prezzi Separati dalle Eliminazioni di Articoli/Liste/Gruppi, `"Scontrini di oggi"` in `Europe/Rome`, Esclusione IndexedDB, `bulk-delete` + `bulk-move`/`bulk-copy` **per differenza** & Rimozione `lazy="selectin"` | **`v15.9.17`** *(Commit 1 + 2)* | `shopping` / perf, net & privacy | 🟢 Completato | 🟢 Completato | 🟢 **Completato (`v15.9.17` Blocchi B & B2)** |
| **PERF-004** | **[Audit #4]** Vista Agenda Anno & Task — Endpoint Unificato `/sync/year` (`1` GET invece di `18` GET simultanee `useAgendaYear`), Prefetch Differito, Overlay Caricamento/`"Riprova"` & Limite 90gg `/tasks` in `Europe/Rome` | **`v15.9.17`** *(Commit 3)* | `calendar` / perf & net | 🟢 Completato | 🟢 Completato | 🟢 **Completato (`v15.9.17` Blocco C)** |
| **SHOPPING-004** | Ricerca & Consultazione Prezzi nel Modale Dettaglio Prodotto (viste `"Per Brand"` / `"Cronologico"`, ricerca e statistiche per marca su tutto lo storico, confronto omogeneo quantità/unità ed esclusione `0 €`, giudizio marca letto da funzione unica — commit finale della `v15.9.17`) | **`v15.9.17`** *(Commit 4, con APK)* | `shopping` / UI & perf | 🟢 Completato | 🟢 Completato | 🟢 **Completato (`v15.9.17` Commit 4)** |
| **INFRA-011** | **Sistema Backup Completo, Cifratura Off-Site & Disaster Recovery (`v15.9.17.1` solo-server)** — `pg_dump` + `.json.gz` integrale (`62` tabelle), conservazione `14/8/12` (`600/700`, protezione `pre_v15_9_*`/`conserva_*`), cifratura `age` (chiave privata mai sul server) + `rclone` (`drive.file`, Cestino), `uploads/` + bundle segreti, avvisi `>48h`, test mensile PG17 isolato & `DISASTER_RECOVERY_GUIDE.md` | **`v15.9.17.1`** *(solo server)* | `infra` / backup | 🟡 In Corso (Parte 1 pronta) | — | 🔴 **Alta (Attiva)** |
| **PRIV-001** | **Privacy & Permessi Cross-Utente (`v15.9.18`)** — Giudizi Marche Personali per Utente (migrazione additiva + assegnazione dei `6` giudizi esistenti agli autori trovati: `2` ad `admin`, `4` a `marcello` + retrocompatibilità client vecchi), Modifica/Eliminazione Negozi e Marche Solo Admin, Blindatura Notifiche (idratazione titoli, divieto tipi di sistema, isolamento copia destinatario) & Commenti/Messaggi/Inviti Solo tra Amici su Recensioni Visibili | **`v15.9.18`** | `shopping`, `notifications`, `trackers` / privacy | 🔴 Pianificato | 🔴 Pianificato | 🔴 **Alta** |
| **PERF-005** | **[Audit #5]** Servizi Esterni Non-TMDB — Cache Persistente & Fallback Ultima Copia Valida su Meteo Open-Meteo e Cinema ComingSoon (+ rimozione query DB in ciclo async e `urlopen` sincrono) | **`v15.9.19`** | `backend` / resilience | 🔴 Da Strutturare | — | 🟡 **Media-Alta** |
| **PERF-006** | **[Audit #6]** Interfaccia & Rete Globale — Guardia `"Riprova"` / Offline `paused` sui Loader Senza Timeout, Paginazione `/habit-log`, `AbortSignal` Uniforme & Revisione `refetchOnWindowFocus` / `staleTime: 0` | **`v15.9.19`** | `frontend` / UI & net | — | 🔴 Da Strutturare | 🟡 **Media-Alta** |
| **PERF-007** | **[Audit #7]** Pannelli Admin Desktop & Feedback — Paginazione Lato Server a Cursore su `/admin/events`, `/admin/tasks`, Rimozione `OFFSET` in `/feedback`, Test Automatici Regole, Consolidamento Guida & Audit Finale | **`v15.9.19`** | `admin` / perf & qa | 🔴 Da Strutturare | 🔴 Da Strutturare | 🟡 **Media** |
| **FEAT-004B / LIBRI-PERF** | **[Audit #1]** Modulo Libri — Adeguamento `PERFORMANCE_GUIDE.md` (`/books/summary` `1:1`, `book-detail` offline 7gg, `0 GET`, statistiche/calendario SQL in `Europe/Rome`, cache/fallback API esterne), Allineamento Recensioni `private` (voto visibile agli amici senza note/commenti/tag, come Film/Serie), Valutazione `italy_release_date` Catalogo Comune & Ripristino `GOOGLE_BOOKS_API_KEY` / `BIG_BOOK_API_KEY` in `/opt/vita/.env` | **`v15.10.0`** | `trackers` / books & infra | 🔴 Da Strutturare | 🔴 Da Implementare | 🔴 **Alta** |
| **TRACKERS-065** | Pulizia Post-Split Serie TV & Film (rimozione `GET /trackers/series` e `GET /trackers/movies` legacy, fix ordine route `GET /trackers/series/match` oggi coperta da `/series/{tmdb_id}` `422`, **dopo** passaggio `user_series_progress` da `shadow` a `table`) & Job Sync Server-Side Crediti/Provider | **`v15.10.x`** | `trackers` / performance | 🔴 Da Strutturare | 🔴 Da Implementare | 🟡 **Media-Alta** |
| **INFRA-010** | Sicurezza Endpoint Export Seed (`GET /admin/export-seeds` scrive file CSV su disco): valutare conversione in `POST` riservata agli Admin | **`v15.10.x`** | `admin` / backend | 🔴 Da Valutare | 🔴 Da Valutare | 🟡 **Media** |
| **TRACKERS-071** | Import Bingers in 2 Passi (Anteprima Dry-Run Prima di Confermare, Tabella Dettaglio Episodi/Film Non Abbinati in UI, Distinzione Timeout TMDB & Tolleranza Anno ±1 Film) | **`v15.10.x`** | `trackers` / sync & UI | 🔴 Da Strutturare | 🔴 Da Implementare | 🟡 **Media-Alta** |
| **TRACKERS-070** | Valutazione Spostamento Visioni `S02` di *A tutto reality - L'isola* (`6618`) sulla Serie TMDB `8616` (*A tutto reality - Azione!*, solo su richiesta utente) | `Su Richiesta` | `trackers` / data | 🔴 Opzionale | — | 🟢 **Bassa** |
| **TRACKERS-056** | Homepage Trackers: Feed Update Amici (Film visti, Serie viste/completate, Libri letti, ecc.) | `v15.x` | `trackers` / social | 🔴 Da Strutturare | 🔴 Da Implementare | 🔴 **Alta** |
| **TRACKERS-051** | Possesso & Collocazione Media (Film & Libri: Piattaforma/PC/Supporto, Organizer Librerie & Scaffali, Prestiti) | `v15.x / Media` | `trackers` / media | 🔴 Da Strutturare | 🔴 Da Implementare | 🟡 **Media-Alta** |
| **TRACKERS-053** | Pagina Profilo Media per Utente (Film, Serie TV, Tracker Futuri, Liste, Preferiti & Copertine Personalizzate) | `v15.x / Media` | `trackers` / social | 🔴 Da Strutturare | 🔴 Da Implementare | 🟡 **Media-Alta** |
| **FEAT-001** | Liste Spesa: Preferite & Pinnate (`pin_status` desktop & mobile) | `v15.x` | `shopping` / lists | 🟢 Completato | 🔴 Da Implementare | 🟡 **Media-Alta** |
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
- **`v15.9.16` — Server Non-Bloccante, Concorrenza & Pool DB (`TECH-011` — 🟢 Completato e Pubblicato, Build Solo Server con `apkVersion` Invariata)**: Conversione/isolamento degli endpoint e handler `async def` con DB/CPU sincrono, autenticazione con sessione effimera immediata, gate asincrono sulle sessioni DB + allineamento `QueuePool` verificato sotto carico di `100` richieste concorrenti miste (con `/health` dedicato sempre rapido e `9` route Serie TV invariate durante il periodo di prova `shadow`), lock per chiave ref-counted sicuri, test di doppio tocco reale su PostgreSQL 17, test statico e contatore query SQL (piano in [`docs/plans/v15_9_16_server_shopping_year_plan.md`](file:///c:/Users/Fabrizio/Desktop/app/smart/v14/docs/plans/v15_9_16_server_shopping_year_plan.md)).
- **`v15.9.17` — Spesa Scalabile, Pool Prezzi Anonimo, Vista Agenda Anno & Ricerca Prezzi per Brand (`PERF-003`, `PERF-004`, `SHOPPING-004` — Blocchi B, B2 e C, con Nuovo APK)**:
  1. *Commit 1 (`PERF-003` — Blocco B)*: migrazione dei 3 indici `inventory_batch`, storico scontrini a pagine con cursore e totali/filtri lato server, `"Scontrini di oggi"` in `Europe/Rome`, esclusione IndexedDB (preservando intatta la coda offline al cambio di `QUERY_CACHE_BUSTER`), rimozione `lazy="selectin"`, risposta `quick-add` retrocompatibile con `v15.9.15`, `bulk-delete` atomico/idempotente (con ripristino spunte offline in caso di rifiuto server) e `bulk-move` / `bulk-copy` **per differenza**;
  2. *Commit 2 (Blocco B2 — Privacy & Storico Prezzi Indipendente)*: pool comune dei prezzi anonimizzato sul server (su tutti gli endpoint Spesa e Analytics, inclusi i legacy `v15.9.15`: solo prodotto, marca, negozio, prezzo, quantità, unità, offerta, data **`YYYY-MM`** mese/anno e ID negativo opaco per gli acquisti altrui; completi i propri e quelli delle liste condivise attive; `admin_view=true` riservato agli Admin per le sezioni Admin; ricerca su note/lista e filtri data anti-deduzione; totali di spesa solo personali; divieto `403` di modifica/eliminazione acquisti altrui) e **prezzo separato dall'articolo in lista** (eliminare un articolo singolo/multiplo, una lista o un gruppo non cancella più il prezzo dallo storico, senza sparizioni né doppi conteggi; togliere la spunta `"acquistato"` o eliminare un prezzo errato dallo storico continua a rimuoverlo);
  3. *Commit 3 (`PERF-004` — Blocco C — 🟢 Completato)*: endpoint unificato `GET /sync/year` (`1` sola GET all'apertura con `AbortSignal`, prefetch differito degli anni adiacenti solo dopo `isSuccess`, overlay di caricamento e `"Riprova"` anti-race al cambio rapido d'anno, rimozione di `useYearAgendaData.ts` inutilizzato) e soglia 90 giorni di `/tasks` e `/sync/*` portata alla mezzanotte `Europe/Rome`;
  4. *Commit 4 finale (`SHOPPING-004` — 🟢 Completato)*: endpoint unificato `GET /shopping/products/{id}/price-insights` (`1` sola GET all'apertura), barra di ricerca lato server su tutto lo storico del prodotto (marca e negozio su tutti i prezzi; lista e note solo sui propri acquisti), viste **"Per Brand"** / **"Cronologico"** su Desktop e Mobile con miglior prezzo su quantità/unità omogenee (esclusi prezzi a `0 €`), ultimo prezzo e numero rilevazioni calcolati dal server su tutto lo storico, acquisti altrui con solo mese/anno `MM/AAAA` senza pulsanti di modifica, caricamento in sovraimpressione con `"Riprova"` e lettura del giudizio sulla marca tramite la singola funzione `getBrandJudgmentForDisplay`.
- **Prima della `v15.9.18` — Lavoro sui Backup (`INFRA-011`, patch solo-server `v15.9.17.1`)**: `pg_dump -Fc` + `.json.gz` integrale (`62` tabelle/colonne in `REPEATABLE READ`), rotazione sicura `14/8/12` con guardia anomalia dimensione e protezione `pre_v15_9_*`/`conserva_*`, permessi `600`/`700`, replica NAS + Google Drive cifrata `age` via `rclone` (`drive.file`, Cestino), `uploads/` + bundle cifrato `.env`/Firebase, watchdog `>48h`, controllo mensile `verify_backup_restore.sh` su PG17 isolato e guida [`docs/DISASTER_RECOVERY_GUIDE.md`](file:///c:/Users/Fabrizio/Desktop/app/smart/v14/docs/DISASTER_RECOVERY_GUIDE.md) (piano in [`docs/plans/infra_011_backup_and_dr_plan.md`](file:///c:/Users/Fabrizio/Desktop/app/smart/v14/docs/plans/infra_011_backup_and_dr_plan.md)).
- **`v15.9.18` — Privacy & Permessi Cross-Utente (`PRIV-001`)**:
  - *Recensioni `private` Film e Serie TV*: **comportamento attuale confermato come VOLUTO** (gli amici vedono il voto, mai commento, note e tag — **nessuna modifica**; i Libri verranno allineati nella `v15.10.0`);
  - *Giudizi sulle marche personali*: tabella dedicata per utente e marca con vincolo di unicità (sul modello delle recensioni), migrazione solo additiva, **assegnazione dei `6` giudizi esistenti agli autori individuati (`2` ad `admin` e `4` a `marcello`)** e salvataggio sul giudizio personale anche per i client vecchi (collegando sul frontend l'unica funzione `getBrandJudgmentForDisplay` predisposta in `SHOPPING-004`);
  - *Negozi e marche*: tutti possono aggiungerli, **solo gli Admin** possono modificarli o eliminarli (controllo sul server + pulsanti nascosti agli altri);
  - *Notifiche*: titolo di impegni e liste visibile solo a chi ne ha diritto; tipi di sistema non inviabili dagli utenti; il mittente non può aprire né eliminare la copia del destinatario;
  - *Commenti, messaggi e inviti*: consentiti solo tra amici confermati, e i commenti solo su recensioni visibili al mittente.
- **`v15.9.19` — Resilienza Servizi Esterni, Guardie UI `"Riprova"`, Paginazione Admin, Test Automatici, Guida & Audit Finale (`PERF-005`, `PERF-006`, `PERF-007`)**:
  - Cache persistente con fallback sull'ultima copia valida per Meteo Open-Meteo e Cinema ComingSoon (`PERF-005`);
  - Estensione della guardia anti-blocco `"Riprova"` / offline `paused`, paginazione `/habit-log`, `AbortSignal` uniforme e revisione `refetchOnWindowFocus` / `staleTime` (`PERF-006`);
  - Paginazione a cursore su `/admin/events`, `/admin/tasks` e rimozione `OFFSET` in `/feedback` (`PERF-007`);
  - Introduzione dei **test automatici di rispetto delle regole** (budget richieste/query SQL, guardie statiche), consolidamento della guida [`docs/PERFORMANCE_GUIDE.md`](file:///c:/Users/Fabrizio/Desktop/app/smart/v14/docs/PERFORMANCE_GUIDE.md) e **audit finale app-wide**.
- **`v15.10.0` — Modulo Libri (Scalabilità Livello `1+2`, Allineamento Privacy & Chiavi API — `FEAT-004B / LIBRI-PERF`)**: Adeguamento del tracker **Libri** agli standard di [`docs/PERFORMANCE_GUIDE.md`](file:///c:/Users/Fabrizio/Desktop/app/smart/v14/docs/PERFORMANCE_GUIDE.md) (riepilogo leggero `1:1`, dettaglio on-demand con cache offline 7gg, risposte canoniche `0 GET`, statistiche e calendario in SQL con `Europe/Rome`, cache/fallback API esterne), **allineamento delle recensioni Libri `private` a Film/Serie TV** (mostrare agli amici il voto nascondendo note, commenti e tag, invece di nascondere l'intera recensione), **valutazione della modifica di `italy_release_date` sul catalogo comune `BookCatalog`** e **allineamento/valutazione delle 2 colonne già presenti nel DB `user_book_tracking.custom_title` / `custom_authors`** (`0` righe oggi, da migrazione `z5a6b7c8d9e0`, assenti dal modello ORM). **Prerequisito operativo all'avvio della `v15.10.0`**: generare nuove chiavi `GOOGLE_BOOKS_API_KEY` e `BIG_BOOK_API_KEY`, inserirle in `/opt/vita/.env` su Proxmox e ricreare `backend` + `frontend` (`docker compose -f docker-compose.proxmox.yml up -d --force-recreate backend frontend`).
- **`v15.10.x` — Pulizia Serie TV post-`table` (`TRACKERS-065`) & Import Bingers in 2 Passi (`TRACKERS-071`)**:
  - **`TRACKERS-065`**: dopo il completamento del periodo di prova e il passaggio di `user_series_progress` dalla modalità `shadow` a `table`, riallineamento non-bloccante dei flussi sync Serie TV rimasti in allowlist, rimozione degli endpoint monolitici legacy (`GET /trackers/series`, `GET /trackers/movies` e vecchi endpoint sostituiti in `v15.9.16`) e job server-side crediti/provider;
  - **`TRACKERS-071`** *(separata da `TRACKERS-065`)*: anteprima `?dry_run=true` prima di confermare l'importazione Bingers e tabella espandibile degli episodi/film ignorati.
- **`v15.x.x` (Trackers Social & Rifiniture)**: **Homepage Trackers** con feed aggiornamenti degli amici (`TRACKERS-056`), possesso/scaffali (`TRACKERS-051`), profili media (`TRACKERS-053`), liste spesa pinnate (`FEAT-001`) e filtro categorie calendario (`CAL-002`).
- **v16.0.0 — Studio & Lavoro**: Nuovo macro-modulo **Studio** (`STUDY-001` con esami, suddivisione libri/sbobine su ritmo pagine/ora, Spaced Repetitions +1/+3/+7 giorni e studio libero) e **Lavoro** (`FEAT-011` con turni personalizzabili 8h/12h/24h su calendario e task dedicate).
- **v17.0.0 — Cibo & Cucina**: Nuovo macro-modulo **Cibo** (`FEAT-006` con Ricettario, Meal Prep settimanale, integrazione automatica lista della spesa e dashboard dispensa/scadenze).
- **v18.0.0 — Liste & Giardino Personale**: Nuovo macro-modulo **Liste** (`FEAT-005` con Posti da visitare, Link/Siti utili, Wishlist oggetti, Videogiochi, Liste libere e **Cura delle Piante / Giardino Personale**).
- **Versione Futura — Finanze**: Nuovo macro-modulo **Finanze** (`FIN-001` con gestione spese/entrate, budget e integrazione bancaria automatica dei movimenti).

---

## 📺 1. Media & Trackers (Libri, Serie TV & Funzionalità Evolutive)

> 🗄️ **Moduli Serie TV, Film, Libri & Ottimizzazioni Scalabilità Completati**: I moduli completi delle **Serie TV**, dei **Film** e dei **Libri** (`FEAT-004 (Libri)`), tutte le standardizzazioni Trackers (`TRACKERS-062`, `TRACKERS-063` — [`docs/TRACKERS_STYLE_GUIDE.md`](file:///c:/Users/Fabrizio/Desktop/app/smart/v14/docs/TRACKERS_STYLE_GUIDE.md)), il ciclo di scalabilità Serie TV fino a 100.000 episodi (`TRACKERS-064`, `PERF-002`, `TRACKERS-067`, `TRACKERS-066`) e lo **Split Catalogo Film, Statistiche Film SQL `Europe/Rome`, Notifiche Paginate & Resilienza TMDB 24h** (`TRACKERS-068`, `TRACKERS-069`, `v15.9.13`) sono stati completati e archiviati in [`docs/BACKLOG_ARCHIVE.md`](file:///c:/Users/Fabrizio/Desktop/app/smart/v14/docs/BACKLOG_ARCHIVE.md).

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

### [TRACKERS-065] Pulizia Endpoint Monolitici Legacy & Job Sync Server-Side Crediti/Provider *(Target: v15.10.x — dopo passaggio `shadow` → `table`)*
- **Descrizione**: Dopo il completamento degli split Serie TV (`v15.9.9`), Film e Notifiche (`v15.9.13`), e **una volta promossa la tabella `user_series_progress` dalla modalità `shadow` alla modalità `table`** (attività mantenuta separata da `TRACKERS-071`):
  1. **Rimozione Endpoint Legacy**: eliminare `GET /trackers/series` e `GET /trackers/movies` monolitici una volta aggiornati tutti i dispositivi all'APK `v15.9.15+`.
  2. **Sync Crediti & Piattaforme Lato Server**: spostare il backfill periodico di `credits_summary` e `watch_providers` in un job schedulato del backend anziché guidarlo dal client mobile.
  3. **Correzione Ordine Route `GET /trackers/series/match`**: in [`backend/domains/trackers/router.py`](file:///c:/Users/Fabrizio/Desktop/app/smart/v14/backend/domains/trackers/router.py) spostare `GET /trackers/series/match` prima di `GET /trackers/series/{tmdb_id}` (oggi intercettata come `tmdb_id="match"` con risposta `422`), da eseguire dopo il passaggio di `user_series_progress` alla modalità `"table"`.
- **Stato**: 🔴 Da Strutturare / Da Implementare *(Backend & Frontend — Target: `v15.10.x` post `shadow → table`)*.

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

### [SHOPPING-004] Ricerca & Visualizzazione Prezzi nel Modale Dettaglio Prodotto (per Brand) *(🟢 Completato in `v15.9.17` — Commit 4 Finale)*
- **Risolto in `v15.9.17` (Commit 4)**: introdotto `GET /shopping/products/{product_id}/price-insights` (`def` sincrono `O(1)`, `4` query SQL costanti) e il pannello condiviso `ProductPriceInsightsPanel` + `useProductPriceInsights` su Desktop e Mobile (`ShoppingCatalogProductDetailModal`, `ShoppingProductPriceModal`, `MobileShoppingProductPriceModal`) con viste **"Per Brand"** / **"Cronologico"**, ricerca server-side su tutto lo storico (marca/negozio su tutti i prezzi, lista/note solo sui propri/condivisi), miglior prezzo omogeneo per quantità/unità con esclusione prezzi `0 €`, acquisti altrui `MM/AAAA` senza pulsanti modifica, overlay `0px` + `"Riprova"` e lettura centralizzata del giudizio marca via `getBrandJudgmentForDisplay`.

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

### [PRIV-001] Privacy & Permessi Cross-Utente — `v15.9.18` *(Decisioni Approvate)*
- **Decisioni vincolanti da implementare nella `v15.9.18`** *(dopo il lavoro sui backup pre-`v15.9.18`)*:
  1. **a. Recensioni `private` di Film e Serie TV (NESSUNA MODIFICA)**: il comportamento attuale di Film, Serie TV, Stagioni ed Episodi è **VOLUTO** — gli amici vedono il voto (`rating`), ma mai commenti, note e tag. I **Libri** (che oggi nascondono l'intera recensione quando è `private`) andranno allineati a questo stesso comportamento nella **`v15.10.0`**.
  2. **b. Giudizi sulle Marche (Pollice e Commento) PERSONALI**: introduzione di una tabella dedicata per **utente e marca** (es. `(user_id, product_id, brand_id)` / `(user_id, brand_id)` con vincolo `UNIQUE`, sul modello delle recensioni), tramite **migrazione solo additiva**. **I `6` giudizi esistenti vanno assegnati agli autori individuati: `2` ad `admin` e `4` a `marcello`**. I client vecchi (`v15.9.15` / `v15.9.17`) che leggono o scrivono il giudizio devono salvare e leggere **quello personale dell'utente autenticato**, senza mai sovrascrivere né modificare i giudizi degli altri utenti (collegando sul frontend l'unica funzione `getBrandJudgmentForDisplay` introdotta in `SHOPPING-004`).
  3. **c. Negozi e Marche — Aggiunta per Tutti, Modifica/Eliminazione Solo Admin**: tutti gli utenti autenticati possono continuare ad aggiungere nuovi negozi e marche, ma **solo gli Admin (`SuperUser`) possono modificarli o eliminarli** (`403` lato server su `PATCH`/`DELETE` per i non-Admin + pulsanti di modifica/eliminazione nascosti nell'interfaccia agli utenti normali).
  4. **d. Blindatura Notifiche (`/interactions`)**:
     - l'idratazione di `context_title` per impegni (`Event`), task (`Task`) e liste spesa (`ShoppingList`) deve risolvere il titolo **solo se il destinatario ha diritto di accedere a quell'elemento**;
     - i tipi di interazione riservati al sistema (`SYSTEM_ALERT`, `TASK_REMINDER`, `EVENT_REMINDER`, `TIME_CAPSULE_UNLOCKED`, ecc.) non possono essere inviati dagli utenti tramite `POST /interactions`;
     - il mittente (`author_id`) non può né aprire (`GET /interactions/{id}`, evitando anche la distruzione anticipata `TTL=0` dei messaggi effimeri) né eliminare (`DELETE /interactions/{id}`) la copia nella casella del destinatario.
  5. **e. Commenti, Messaggi & Inviti Solo tra Amici**: commenti alle recensioni (incluse menzioni `@username`), messaggi effimeri e inviti (`SeriesMatchSession`, ecc.) consentiti **esclusivamente tra amici confermati** (`Friendship.status == "accepted"`), e per i commenti **solo su recensioni effettivamente visibili al mittente**.
  6. **f. Data di Uscita Italiana dei Libri (`italy_release_date`) nel Catalogo Comune**: gestione delle modifiche a `BookCatalog.italy_release_date` rimandata e da valutare nella **`v15.10.0`**.
- **Stato**: 🔴 Pianificato per la **`v15.9.18`** *(Priorità: Alta — preceduto dal lavoro sui backup `INFRA-011`)*.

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

> 🗄️ **Sicurezza Server `/opt/vita`, Ruoli PostgreSQL a Minimo Privilegio & `/health` Completati (`INFRA-003`, `INFRA-005`, `INFRA-006`, `INFRA-007` — `v15.9.14`)**: Tutti i segreti sono stati spostati fuori da Git e fuori dalle immagini Docker in `/opt/vita/.env` (`chmod 600`) e `/opt/vita/firebase-service-account.json` (`:ro`), con ruoli dedicati non-superuser `vita_app` e `vita_readonly` su PostgreSQL 17, ruolo `postgre` minuscolo in `NOLOGIN`, endpoint `GET /health` e chiusura di `/docs` in produzione — dettagli in [`docs/BACKLOG_ARCHIVE.md`](file:///c:/Users/Fabrizio/Desktop/app/smart/v14/docs/BACKLOG_ARCHIVE.md).

> 🗄️ **Deploy/Rollback Sicuro Proxmox & Ambiente `test-smart` su PostgreSQL 17 Completati (`INFRA-009` — `v15.9.10.1`)**: L'entrypoint backend sicuro (`container_entrypoint.py` con attesa DB 60s, `--migrate-only` pre-flight, `[BOOT][COMPAT]` e password mascherate), il salvataggio tag `:previous` con `rollback_proxmox.sh`, la disattivazione degli script/config di produzione che puntavano al vecchio QNAP e il nuovo database isolato `test-smart` su PostgreSQL 17 Proxmox (utente non-superuser `vita_test` + `REVOKE CONNECT FROM PUBLIC`) sono stati completati e archiviati in [`docs/BACKLOG_ARCHIVE.md`](file:///c:/Users/Fabrizio/Desktop/app/smart/v14/docs/BACKLOG_ARCHIVE.md).
> 🗄️ **APK Android Release (`assembleRelease`), Keystore Montata `:ro` & `versionCode` Monotono Completati (`INFRA-008` — `v15.9.15`)**: Passaggio da `assembleDebug` ad `assembleRelease` con stesso `applicationId` e stesso certificato `smartagenda.keystore`, credenziali estratte da `build.gradle` in `keystore.properties` non tracciato e montate `:ro` fuori dai layer Docker, `LEGACY_TRACKED_ALLOWLIST` svuotata in `scan_secrets.py` e guardia `versionCode` strettamente crescente (`> 15`) in `build_apk.ps1` / `build_all.ps1` (`INFRA-004` archiviata come non prevista) — dettagli in [`docs/BACKLOG_ARCHIVE.md`](file:///c:/Users/Fabrizio/Desktop/app/smart/v14/docs/BACKLOG_ARCHIVE.md).
- [ ] **[INFRA-001] Valutazione Conversione Encoding `family-smart` da `SQL_ASCII` a `UTF8` (Produzione Proxmox)**: Il database `family-smart` in produzione (`192.168.11.15`, PostgreSQL 17) utilizza attualmente server encoding `SQL_ASCII` (ereditato dal dump storico). Valutare in futuro una migrazione pianificata a `UTF8`, preceduta obbligatoriamente da una scansione diagnostica **in sola lettura** su tutte le colonne testuali/JSON per individuare ed eventualmente bonificare eventuali sequenze di byte non valide in UTF-8.
- [ ] **[INFRA-002] Archiviazione Copie Dismesse `family-smart` e Vecchio `test-smart` sul NAS QNAP (`192.168.11.20`)**: Sia il database `family-smart` (copia dismessa al `5/11/2026`) sia il vecchio database `test-smart` presenti sul container PostgreSQL 11 del NAS QNAP (`192.168.11.20:5432`) sono **copie dismesse da archiviare**: non vanno toccate, usate né cancellate finché non ne verrà eseguito l'export d'archivio definitivo.
- [ ] **[TECH-010] Modularizzazione File Backend Storici (>400 righe)**: Suddivisione graduale in sotto-moduli snelli dei file backend più estesi (`shopping/service.py`, `shopping/repository.py`, `trackers/service.py`, `admin/router.py`) durante il ciclo `v15.10.x` o `v16.0.0`.
- [x] **[TECH-011] [Audit #3 — Completato in `v15.9.16`] Audit Endpoint & Task `async def` con Operazioni DB Sincrone o Chiamate Bloccanti su Worker Unico Uvicorn**: Completato e pubblicato in `v15.9.16` (isolamento non-bloccante DB/CPU, autenticazione effimera, gate sessioni `QueuePool`, `/health` dedicato, lock ref-counted e test PG17; le `9` route Serie TV in allowlist verranno riallineate in `TRACKERS-065` dopo il passaggio a `"table"`). **⚠️ Nota Operativa Esplicita**: **NON aumentare mai il numero di worker Uvicorn (`--workers N`)** senza aver prima estratto in un processo/worker separato i job avviati nel `lifespan` (`reminder_scheduler_loop` ogni 60s e controllo notturno `04:15` di `user_series_progress`).
- [ ] **[INFRA-010] Conversione `GET /admin/export-seeds` in `POST` Riservata agli Admin**: La route `GET /admin/export-seeds` scrive/sovrascrive file CSV su disco in `backend/seeds/`, violando la semantica idempotente e in sola lettura delle richieste `GET` (emerso durante il test a tappeto delle route `GET` in `v15.9.16`). Valutare la trasformazione in un endpoint `POST /admin/export-seeds` riservato ai SuperUser/Admin.
- [ ] **[INFRA-011] Lavoro sui Backup (Prima della `v15.9.18`)**: Revisione completa, verifica di integrità/ripristino e consolidamento del flusso di backup automatico (locale su Proxmox e replica remota su NAS) da eseguire **prima** dell'avvio della `v15.9.18`.

### 10.5 Adeguamento App-Wide a `docs/PERFORMANCE_GUIDE.md` (Ordinato per Gravità — Censimento post-`v15.9.15`)

Elenco completo delle sezioni dell'app che oggi non rispettano ancora tutte le regole di [`docs/PERFORMANCE_GUIDE.md`](file:///c:/Users/Fabrizio/Desktop/app/smart/v14/docs/PERFORMANCE_GUIDE.md), in ordine decrescente di gravità (con la sequenza di rilascio aggiornata `v15.9.16` → `v15.9.17` → backup pre-`v15.9.18` → `v15.9.18` `PRIV-001` → `v15.9.19` `PERF-005..007` + test/guida/audit → `v15.10.0` Libri → `v15.10.x`):

1. 🔴 **[FEAT-004B / LIBRI-PERF] Gravità 1 (Alta — Target `v15.10.0`, dopo `v15.9.16`–`v15.9.18`) — Modulo Tracker Libri**:
   - *Dati*: `GET /trackers/books` (`book_service.py:66-104`) restituisce in un solo payload monolitico tutti i libri con `description`, tutte le recensioni e commenti, tutte le citazioni e **tutte le sessioni di lettura storiche** (`1:N`), persistendole per intero in IndexedDB (`['trackers', 'books']` non esclusa e chiave dettaglio `['trackers', 'books', 'detail', id]` annidata sotto il prefisso del catalogo).
   - *Azioni rapide*: ogni sessione/avanzamento pagina in `useBookMutations.ts` invalida e riscarica l'intero catalogo + statistiche invece di usare risposte canoniche `0 GET` (+ coda FIFO per libro sulle pagine).
   - *Statistiche & Fuso Orario*: `/books/stats` e `/books/full-stats` (`book_stats_service.py:77-370`) caricano in RAM tutti gli oggetti ORM e raggruppano giorni/mesi/streak/anno in **UTC** anziché `Europe/Rome`, includendo l'intero calendario storico in `full-stats` anziché su un endpoint mensile `/watch-calendar` con overlay `0px` e `"Riprova"`.
   - *Rete & Server*: 4 richieste parallele all'apertura, 6 route `async def` con DB sincrono in `book_router.py` (isolate sul lato server già in `v15.9.16`), client esterni Google/Apple/OpenLibrary/BigBook senza cache `config` con fallback stale-on-error né `AbortSignal`, allineamento recensioni `private` a Film/Serie TV (voto visibile agli amici senza note/commenti/tag), valutazione delle modifiche a `italy_release_date` sul catalogo comune `BookCatalog`, ripristino di `GOOGLE_BOOKS_API_KEY` + `BIG_BOOK_API_KEY` in `/opt/vita/.env`, e verifica delle colonne già presenti nel DB `user_book_tracking.custom_title` (`VARCHAR(300)`) e `user_book_tracking.custom_authors` (`JSON`, migrazione `z5a6b7c8d9e0`, oggi `0` righe e omesse dal modello ORM `UserBookTracking`).
2. 🟢 **[PERF-003] Gravità 2 (Completato in `v15.9.17` — Commit 1 / Blocco B) — Spesa, Storico Scontrini & Azioni Multi-Selezione**:
   - *Risolto in `v15.9.17` (Blocco B)*: introdotta migrazione additiva `f4a5b6c7d8e9` (3 indici parziali su `inventory_batch`), storico scontrini a cursore keyset `GET /shopping/inventory-batches/paged` (`21,37 KB` vs `238,64 KB`, `-91%`, totali/filtri in SQL su tutto lo storico e `?today_rome=true` in `Europe/Rome`), riepiloghi prezzi `1:1` `GET /shopping/products/price-summaries`, rimozione di tutti i `6` `lazy="selectin"` nei modelli Spesa (`GET /shopping/lists` da `20` a `10` query SQL, `-50%`), esclusione di `['shopping', 'batches', ...]` da IndexedDB preservando intatta `IDB_OUTBOX_KEY` al cambio `QUERY_CACHE_BUSTER = 'v15.9.17'`, priorità alle `3` chiamate primarie in `useShoppingData` entro le `6` connessioni APK + `refetchOnWindowFocus: false`, e azioni multiple in `1` sola richiesta (`POST /shopping/items/bulk-delete` con ripristino spunte offline su `403`, `POST /shopping/items/bulk-move` e `bulk-copy` **per differenza** senza `409`).
3. 🟠 **[TECH-011 + TRACKERS-065] Gravità 3 (Media-Alta — Target `v15.9.16` per `TECH-011`, `v15.10.x` post-`table` per `TRACKERS-065`) — Endpoint `async def` con DB Sincrono & Sync Client-Side**:
   - *Server (`v15.9.16`)*: `45` route `async def` + `3` middleware/handler (vedi `TECH-011` sopra e piano [`docs/plans/v15_9_16_server_shopping_year_plan.md`](file:///c:/Users/Fabrizio/Desktop/app/smart/v14/docs/plans/v15_9_16_server_shopping_year_plan.md); le `9` route di sync Serie TV restano intatte fino al passaggio `shadow → table`).
   - *Rete (`v15.10.x`)*: `useAutoSyncTrackerCredits.ts` e `useAutoSyncSeriesProviders.ts` innescano ancora backfill dal telefono seguiti da `invalidateQueries` dell'intero riepilogo (`TRACKERS-065`).
4. 🟢 **[PERF-004] Gravità 4 (Completato in `v15.9.17` — Commit 3 / Blocco C) — Vista Agenda Anno (`useAgendaYear`) & Task Globali (`/tasks`)**:
   - *Risolto in `v15.9.17` (Blocco C)*: introdotto `GET /sync/year?year=YYYY` (`def` sincrono, `daily_entries` filtrati su `tipo='PX'` in SQL, `1` sola GET all'apertura con `AbortSignal` al posto di `18` GET simultanee, prefetch differito di `year ± 1` solo dopo `isSuccess`, rimozione di `useYearAgendaData.ts` inutilizzato, overlay di caricamento e `"Riprova"` senza spostamenti né contaminazione tra anni durante cambi rapidi) e portata la soglia dei 90 giorni completati in `/tasks` e `/sync/*` alla mezzanotte `Europe/Rome`.
5. 🟡 **[PERF-005] Gravità 5 (Media — Target `v15.9.19`) — Resilienza Servizi Esterni (Meteo, Cinema, Google Calendar)**:
   - *Server*: `weather/service.py` (Open-Meteo) e `trackers/cinema_service.py` (ComingSoon) hanno solo cache volatile in RAM e sollevano `502`/`503`/`429` se il provider non risponde invece di servire l'ultima copia valida salvata; `google_calendar/service.py:72` usa `urllib.request.urlopen` bloccante.
6. 🟡 **[PERF-006] Gravità 6 (Media — Target `v15.9.19`) — Guardia `"Riprova"` / Offline `paused`, `/habit-log` & `refetchOnWindowFocus`**:
   - *Interfaccia & Rete*: estendere il pattern anti-blocco con `"Riprova"` (oggi presente nei calendari visioni, nella Vista Anno e nel dettaglio prezzi prodotto con `useWatchCalendarLoadGuard`) ai modali/pagine che restano in loading se una query va in errore o in `fetchStatus === 'paused'` su Capacitor (`MobileHabitLogsHistory` — che carica anche tutto lo storico `/habit-log?habit_id=...` senza cursore —, `PersonDetailModal`, `MediaTagModal`, `MobileCinemaScheduleModal`, `ShoppingArchive*Tab`); disattivare `refetchOnWindowFocus: true` globale in `main.tsx:27` (o sugli hook pesanti), alzare `staleTime: 0` in `useSocial.ts` e propagare `AbortSignal` (`signal`) agli hook `useQuery` mancanti.
7. 🟢 **[PERF-007] Gravità 7 (Medio-Bassa — Target `v15.9.19`, insieme a Test Automatici, Guida & Audit Finale) — Paginazione Data Grid Admin & Feedback**:
   - *Dati*: `GET /admin/events` (`admin/router.py:816`) e `GET /admin/tasks` (`admin/router.py:947`) caricano l'intera tabella con `.all()` senza cursore, e `feedback/repository.py:50` usa `.offset(offset)` (impatto confinato al solo account Admin da PC), più suite di test automatici sulle regole di `PERFORMANCE_GUIDE.md`, consolidamento guida e audit finale.
