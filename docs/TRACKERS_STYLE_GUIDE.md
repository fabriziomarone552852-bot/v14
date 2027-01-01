# 🎨 Linee Guida Stilistiche & Architetturali Standard — Trackers (Vita)

Questo documento definisce lo **standard visivo, strutturale e comportamentale obbligatorio** per tutti i moduli **Trackers** di **Vita** (Serie TV, Film, Libri e qualsiasi tracker futuro: Videogiochi, Fumetti/Manga, Musica, ecc.).

Ogni nuovo tracker DEVE rispettare integralmente queste convenzioni fin dal primo giorno, su **Web Desktop** e **Mobile Android**, assemblando i componenti condivisi esistenti anziché riscrivere layout o stili ad-hoc.

---

## 1. Mappa Obbligatoria dei Componenti Condivisi (Riutilizzo Prima di Tutto)

Prima di scrivere qualsiasi UI per un nuovo tracker, riutilizzare sempre i mattoni condivisi esistenti:

| Area | Web Desktop (`frontend/src/components/trackers/shared/`) | Mobile Android (`frontend/src/mobile/components/trackers/shared/`) |
| :--- | :--- | :--- |
| **Header & Pagina** | `TrackerHeader`, `TrackerTopCards`, `GlassCardWidget`, `DesktopTrackerListsSidePanel` | `useTrackerHeader`, `useMobileHorizontalSlidePages`, `MobileTrackerPaginationDots` |
| **Dashboard Mobile** | — | `MobileTrackerGoalBar`, `MobileTrackerDailyQuote`, `MobileTrackerHighlightCard`, `MobileTrackerDashboardBanners` |
| **Catalogo & Card** | `TrackerLibraryShell`, `TrackerCard`, `LoadMoreButton`, `EmptyState` | `MobileTrackerCatalogHeader`, `MobileTrackerCatalogEmptyState`, `MobileTrackerHorizontalCard` |
| **Ricerca & Filtri** | `DesktopGenreTriStateSelect`, `DesktopMultiSelect`, `TrackerFilterCustomSelect`, `TrackerMultiYearSelect`, `GenreIncludeAllButton` | `MobileTrackerSearchHeader`, `SelectModalDialog` / `MobileModalSelect` |
| **Liste Personali** | `TrackerListManagerModal`, `TrackerListDetailModal`, `TrackerDetailListsBar`, `TrackerDetailListsDrawer` | `MobileTrackerPersonalListsModal`, `MobileTrackerListManagerModal`, `MobileTrackerListsDrawer`, `MobileTrackerCreateListModal` |
| **Dettaglio & Social** | `TrackerDetailFriendsDrawer`, `TrackerImageModal`, `ClickableCreditsLine`, `TrackerRatingBadge`, `StarRating` | `MobileTrackerDetailBanner`, `MobileTrackerRatingsBar` (`sourceLabel`), `MobileTrackerDetailBottomBar`, `MobileTrackerFriendsDrawer` |
| **Recensioni & Tag** | `FriendsReviewsListView`, `FriendDetailReviewsView`, `ReviewDetailCard`, `ReviewCommentInput`, `DesktopTrackerReviewTagBar`, `MediaTagModal` | `MobileReviewDetailView`, `MobileTrackerReviewTagBar`, `MobileMediaTagModal`, `MobileMediaTagSection` |
| **Statistiche & Cal.** | `MediaStatsModalShell`, `StatHighlightCard`, `GenreDistributionList`, `MonthlyTrendChart`, `CriticRatingDistributionChart`, `DayOfWeekHabitsChart`, `HourlyHabitsChart`, `ExplorationVsNostalgiaCard`, `MostRewatchedList`, `TopMediaRankingList`, `MediaStatsCalendarGrid`, `CalendarDayDetailModal` | `MobileTrackerStatsModalShell`, `MobileStatsActionSpeedDial`, `MobileTrackerStatsPeriodModal`, `MobileTrackerStatsCalendarModal`, `MobileStatsSectionHeader`, `MobileStatsMonthlyTrendCard`, `MobileStatsPlatformsCard`, `MobileTrackerRatingsSection` |
| **Estrazione & Toast** | `RandomTrackerModal`, `TrackerToast` (`showTrackerToast`) | `RandomTrackerModal` (`fullScreen={true}`), `TrackerToast` |

---

## 2. Struttura Pagina, Catalogo & Dashboard

### A. Web Desktop
- **Shell Uniforme**: usare sempre `TrackerHeader` + `TrackerTopCards` + `TrackerLibraryShell` + `TrackerCard`, in modo che spaziature, griglie, pulsanti di filtro/ricerca/statistiche/casuale e barra laterale liste (`DesktopTrackerListsSidePanel`) siano identici tra Serie TV, Film e Libri.
- **Top Cards (`TrackerTopCards`) — Regola di Onestà Visiva**: 3 card in evidenza coerenti con il dominio (es. *Ultimo aggiunto*, *Ultimo posseduto* o *In corso*, *Ultimo completato/visto/letto*). Se una categoria è vuota, mostrare **sempre** il suo placeholder vuoto: **mai** riempirla con fallback da altri stati (es. non mostrare un elemento `to_watch` nello slot `posseduto`).
- **Stati Vuoti (`EmptyState`)**: usare sempre `EmptyState` condiviso con frasi brevi, pulite e uniformi tra i tracker (es. *"Nessun elemento trovato nel catalogo."*), evitando testi lunghi o istruzioni informali diverse dagli altri moduli.
- **Ordinamento Predefinito**: per **`last_review_date`** (*Data ultima recensione*, o più recente) sia nei cataloghi che nelle Liste Personali.

### B. Mobile (Android / Smartphone)
- **Navigazione a Slide Orizzontali Circolari**: `useMobileHorizontalSlidePages` + `MobileTrackerPaginationDots` (slide operative come Prossime Uscite / In Corso + slide **Dashboard**).
- **Dashboard Mobile** (sequenza verticale fissa):
  1. `MobileTrackerGoalBar` (obiettivo annuale; tap → apre Statistiche).
  2. `MobileTrackerDailyQuote` (citazione deterministica del giorno dalle citazioni salvate).
  3. **3 `MobileTrackerHighlightCard` sulla stessa riga** (`w-[26%] max-w-[96px]`): stessa regola di onestà visiva del Desktop (nessun fallback falso se il dato reale manca).
  4. `MobileTrackerDashboardBanners`: i 2 banner inferiori **Catalogo personale** e **Le tue Liste**.

---

## 3. Ricerca Online, Filtri & Anteprima Pre-Aggiunta (Regole Critiche)

1. **Modale Ricerca & Filtri Unificato**:
   - **Desktop**: filtri strutturati sempre con `DesktopGenreTriStateSelect` (generi a 3 stati Includi/Escludi + AND/OR), `DesktopMultiSelect` (creatori/autori/formati), `TrackerMultiYearSelect`, `TrackerFilterCustomSelect` per stato/ordinamento e **Liste Personali filtrate per gruppo media** (`listId`). Nella barra superiore dei Libri il pulsante centrale è il tasto **`+`** per l'inserimento manuale (stesso stile dei pulsanti vicini con tooltip al passaggio del mouse), mentre il filtro per formato resta dentro la finestra Ricerca & Filtri senza bloccare la ricerca online. Nessuna riga fissa di attribuzione fonti o inserimento manuale a fine risultati: il pulsante manuale compare centrato solo quando la ricerca è completata, online e con zero risultati.
   - **Mobile**: `MobileTrackerSearchHeader` + selettori esclusivamente in modale centrato (`SelectModalDialog` / `MobileModalSelect`), mai dropdown inline.
2. **Click su Risultato di Ricerca = SOLO Anteprima (Mai Auto-Aggiunta)**:
   - Cliccare una card nei risultati di ricerca online (Desktop o Mobile) **NON deve MAI salvare automaticamente** l'elemento nel catalogo.
   - Deve aprire il **Modale di Dettaglio in modalità anteprima** (`isTracked = false`) con trama, dettagli, generi e consigliati.
3. **Aggiunta / Rimozione Esplicita**:
   - Avviene esclusivamente tramite il **tasto quadrato `+` / `✓`**:
     - Sulla card del risultato di ricerca.
     - Sopra la copertina/locandina nella sidebar del Dettaglio Desktop (o nella card azione rapida su Mobile).
4. **Opera Unica & Edizioni Multiple (Libri)**:
   - Nel dominio Libri un libro è rappresentato da **una sola Opera condivisa** (`BookWork`) collegata a **più Edizioni concrete** (`BookEdition`: formato Carta/eBook/Audiolibro, lingua, editore, pagine/durata, ISBN).
   - Nel match tra risultati esterni e catalogo locale, l'abbinamento automatico avviene **solo** tramite **ID univoci** (ISBN-13/10, Google Books ID, Apple Track ID, Open Library Edition/Work Key). Stesso titolo e autore senza ID in comune si raggruppano solo visivamente e chiedono conferma esplicita all'aggiunta (*Opera esistente* vs *È un libro diverso*).

---

## 4. Modale di Dettaglio (Desktop & Mobile)

### A. Contenitore & Header
- **Desktop**: `BaseModal` con `maxWidthClass="max-w-5xl"`, `hideHeader={true}`, contenitore interno `min-h-[70vh] max-h-[85vh]` che si estende a **`h-[88vh] max-h-[88vh]`** durante la scrittura di una recensione.
- **Banner Desktop (`h-48 bg-gray-900`)**: backdrop sfocato, **generi in pill glass cliccabili** in alto a sinistra, **avatar amici + `TrackerDetailListsBar`** in basso a destra, pulsanti **menu `⋮` glass** (visibile solo se tracciato) e **Chiudi `X`** in alto a destra.
- **Banner Mobile**: `MobileTrackerDetailBanner` condiviso (con `onOpenOptions` e `onOpenListsDrawer` opzionali e nascosti in anteprima non tracciata) + `MobileTrackerRatingsBar` (con `sourceLabel` personalizzabile per la fonte voto) + barra inferiore `MobileTrackerDetailBottomBar`.

### B. Menu dei Tre Puntini (`⋮`) — Voci e Terminologia Standard
- **Terminologia Unificata Possesso**: usare sempre **"Segna come posseduto"** / **"Rimuovi da posseduti"** (mai *"ottenuto"*).
- **Voci Standard nel Menu `⋮`** (solo per elementi già in libreria):
  - `Segna come posseduto` / `Rimuovi da posseduti` *(per i Libri apre la scelta multi-formato: Carta, eBook, Audiolibro, anche combinati insieme)*
  - `Inserimento Storico` (segna come completato nel passato senza data)
  - `Personalizza edizione e saga` *(per i Libri — unica schermata compatta con un solo `Salva`: scelta/aggiunta edizione, pagina proposta se in lettura, totale personale pagine/minuti, uscita italiana personale e gestione saghe; modifica/scollegamento/eliminazione saghe riservati agli Admin — mai pulsanti "Personalizza" sparsi dentro la scheda Panoramica)*
  - `Metti in pausa` / `Riprendi` e `Abbandona` / `Riprendi`
  - `Cambia copertina` (su Mobile; su Desktop si apre cliccando la copertina in sidebar)
- **Divieti Espliciti**:
  - **Mai** inserire `"Rimuovi dalla libreria"` dentro il menu `⋮` (si rimuove dal pulsante quadrato `✓` sulla copertina/catalogo).
  - **Mai** inserire pill cliccabili di stato (*Da leggere/Abbandonato...*) o formato inline dentro la scheda `Panoramica`.

### C. Sidebar & Schede (Tabs)
- **Sidebar Desktop**: copertina `aspect-[2/3]` sovrapposta al banner con tasto quadrato `+`/`✓` e azione rapida completamento, seguita dai tab verticali:
  1. `Panoramica`
  2. Tab di progresso dedicata *(solo per media progressivi: es. `Stagioni ed Episodi` per Serie TV, `Lettura` per Libri — visibile solo se in libreria e sempre separata da Panoramica: azioni per stato, sessioni a pagine, letture passate e tentativi abbandonati)*
  3. `Saga` *(solo se esistono più elementi nella stessa saga/collezione; nei Libri mostra subito tutti i volumi conosciuti della saga, anche con un solo libro in libreria e in anteprima, senza salvare in DB gli altri volumi)*
  4. `Recensioni & Citazioni` *(con badge conteggio = solo letture/visioni registrate, per le serie le recensioni della serie, anche senza voto; mai le citazioni; nascosto se 0)*

### D. Tab `Panoramica`
- **Desktop a 2 colonne**:
  - **Colonna sinistra**:
    1. **Riga metadati rapidi** (`text-xs text-gray-500 font-medium`): `Anno • Durata/Pagine • Emoji + Creatore cliccabile` (`🎬` Registi, `✍️` Autori, `🎮` Sviluppatori, `🎤` Artisti, sempre `not-italic`). Per i Libri l'anno è quello di **prima pubblicazione dell'Opera** se noto (altrimenti dell'edizione), le pagine compaiono subito anche in anteprima, gli autori mostrano sempre un solo nome canonico (`J. R. R. Tolkien`) e ogni autore apre la **Scheda Autore** sovrapposta (`PersonDetailModal` esteso in modalità Autore, stessa grafica di attori/registi, con sole 2 tab `Tutti` e `Nella tua libreria`). Solo in modalità anteprima e solo se il gruppo ha `> 1` edizione, sulla destra di questa stessa prima riga (prima della colonna Consigliati) compare il selettore compatto di edizione.
    2. **Titolo (`text-2xl font-extrabold`)**: nei Libri titolo e sottotitolo stanno sulla stessa riga (`Titolo - Sottotitolo`, senza ripetere il sottotitolo se già presente nel titolo); sotto, in piccolo corsivo, compare **solo** `Titolo originale: ...` quando esiste e differisce dal titolo italiano.
    3. **Trama / Sinossi scrollabile** (`modal-scrollbar`): in caricamento usa lo stesso skeleton a 3 righe grigie dei Film (`animate-pulse`), senza mostrare `"Nessuna trama disponibile."` finché il caricamento non è finito; l'aggiunta o rimozione dalla scheda non deve mai smontare o ricaricare copertina, trama o consigliati già visibili.
    4. **Riga dettagli edizione in sola lettura** in basso (separata da bordo sottile, senza pulsanti di modifica inline): per i Libri una sola riga con al massimo tre voci (formato + lingua a 3 lettere es. `eBook - ITA` con tooltip nome completo — etichetta **`FORMATO`** quando è presente solo quella voce, **`EDIZIONE`** con 2+ voci — editore abbreviato con tooltip, ISBN; voci mancanti omesse senza trattini) affiancata da una piccola icona **`ⓘ`** che elenca tutte le fonti usate con link diretti (niente scritte *"Vedi su..."* o *"Powered by..."* fisse in Panoramica; il credito Big Book compare solo dove vengono mostrati i suoi risultati).
    5. **Copertine & Segnaposto Unico (Libri)**: scartare i segnaposto di tutte le fonti (incluso Google `"image not available"` quando `imageLinks` manca); se l'edizione scelta è senza copertina usare quella di un'altra edizione italiana della stessa Opera, altrimenti l'unico segnaposto di Vita (`/no-poster.png`) coerente in tutta la sezione.
  - **Colonna destra**: **Consigliati / Correlati** — componente condiviso unico per **Film, Serie TV e Libri** (`TrackerRecommendationCard`): caricamento in corsivo `"Caricamento..."` come nei Film, titolo sovrapposto in basso sopra l'immagine con sfumatura scura ad alto contrasto (massimo 2 righe, leggibile anche su copertine chiare o con testo in basso), spunta verde se già in libreria, nessuna riga motivo sotto le copertine dei Libri. Rimozione libro tramite `ConfirmDialog` standard con testo breve *"Sei sicuro di voler rimuovere questo libro dalla tua libreria?"* (più casella *"Elimina anche tutto lo storico"* solo se esiste uno storico).
- **Mobile**: stessa sequenza verticale pulita, con **Consigliati / Correlati** come carosello orizzontale scrollabile in fondo alla tab `Panoramica`.

### E. Tab `Recensioni & Citazioni`, `"Le mie edizioni"` & Sezione Amici Unificata (`4D` / `7B-4`)
- **Possesso multi-edizione (`"Le mie edizioni"` sui Libri)**: dal menu `⋮` `"Segna come posseduto"` / `"Le mie edizioni"` si possono registrare più edizioni distinte dello stesso libro (es. 2 di carta diverse + 1 eBook), ciascuna con il proprio numero di copie, scegliendo tra le edizioni conosciute o `"La mia edizione non c'è"`. Il libro resta uno solo in libreria e l'edizione in lettura decide pagine e copertina.
- **Macchina a 6 viste unificata** (Desktop già su rotte `4D` per Film, Serie TV, Puntate e Libri; Mobile allineato nel Blocco `8A`):
  1. **Panoramica**: riquadro voti in alto (`Fonte` solo se presente e consentita dai termini — mai Google Books —, `AMICI` calcolato come media delle medie dei singoli amici così ciascuno pesa una volta, `IL TUO VOTO`) + sezione **Citazioni** (salvataggio/modifica/eliminazione ottimistici a 0ms con chiusura immediata, anti-doppio clic e ripristino su errore; pagina facoltativa sui Libri).
  2. **Le mie recensioni**: 1 voce per lettura/visione finita; nei Libri eliminare una recensione elimina anche la lettura con la stessa conferma standard dei Film (se esistono sessioni nel ciclo corrente il libro torna `"In lettura"`).
  3. **Form recensione inline (identico ai Film)**: scritto e modificato sempre **dentro la scheda** (anche per `"L'ho letto"` e `"Inserimento Storico"` sui Libri, nessuna finestra separata), con **unica riga di testata identica ai Film**: a destra selettore Piattaforma (Film/Puntate) o **Menu Edizione** (Libri: possedute → in lettura → altre → `"Altra edizione"`, es. `"Carta · Salani · 1998"`, preselezionata quella in lettura o l'unica posseduta), **`DatePicker` singolo** con oggi e `"✕"` per togliere il giorno (senza data = sconosciuta; letture salvate con solo anno mostrano `"Anno YYYY"` e lo conservano se non toccato) e **Privacy** (`Solo io` / `Amici` / `Pubblico`). Data di inizio dei Libri gestita automaticamente da `"Inizia a leggere"` / prima sessione e modificabile solo nella tab `Lettura`. Voti a **mezze stelle 0.5–5★** (`1..10` su DB), tag (`DesktopTrackerReviewTagBar`), nessuna nota privata.
  4. **Lista amici — Livello 1 (`FriendsReviewsListView` + `useUnifiedFriendsSection`)**: 1 riga per amico con avatar, nome, attività reale (`"Visto N volte"` / `"Letto N volte"` / stato in corso; per le Serie TV etichette distinte `"Vista N volte"` e `"N recensioni"`), **solo stelle** (arrotondate alla mezza stella, mai numeri come `"4,2"`) oppure `"Nessun voto"`.
  5. **Dettaglio amico — Livello 2 (`FriendDetailReviewsView`)**: paginato a cursore keyset (`"Carica precedenti"`), **solo stelle** (nessun voto numerico), recensioni private sempre in fondo senza data/testo/tag/commenti con sola etichetta `"Recensione privata"` e eventuale voto.
  6. **Dettaglio recensione & commenti (`ReviewDetailCard`, `ReviewCommentInput`)**: commenti ottimistici a `0ms`, zero toast di successo/info (solo errori/avvisi), apertura diretta da notifica (`locate-log/{log_id}` / `focus_log_id`) con messaggio chiaro se non più accessibile.
- **Avatar amici nell'header**: su Film e Serie TV mantengono l'apertura di `TrackerDetailFriendsDrawer`; sui Libri il click su un avatar apre direttamente il Livello 2 di quell'amico nella tab `Recensioni & Citazioni`.

---

## 5. Statistiche, Calendario & Selettore Casuale

### A. Statistiche & Calendario
- **Desktop**: `MediaStatsModalShell` con `useStatsPeriodState` e 5 tab (`Generale`, `Voti`, `Abitudini`, `Rewatch/Rilettura`, `Calendario`), riutilizzando tutti i grafici condivisi (`StatHighlightCard`, `CriticRatingDistributionChart`, `MonthlyTrendChart`, `GenreDistributionList`, `MediaStatsCalendarGrid`, ecc.).
- **Mobile**: `MobileTrackerStatsModalShell` (scorrimento verticale continuo) + `MobileStatsActionSpeedDial` (Calendario & Cambio Periodo) + `MobileTrackerStatsCalendarModal`.
- **Regola Anti-Flash Mobile**: aprendo il Calendario (`z-[10030]`) dalle Statistiche (`z-[10020]`), **non smontare** `MobileTrackerStatsModalShell`: mantenere `isOpen={isOpen}` e passare `suppressBackHandler={isCalendarOpen}` (con priorità `useBackHandler` più alta sul calendario) per evitare qualsiasi flash della pagina principale sottostante.

### B. Selettore Casuale (`RandomTrackerModal`) & `EmptyState`
- Riutilizzare sempre `RandomTrackerModal` (con `fullScreen={true}` su Mobile).
- **Regola Emoji/Icone**: in `EmptyState` e in tutti i modali, le emoji/icone (`😢`, `🎬`, `✍️`, `🎲`, ecc.) devono avere sempre **`not-italic`**; l'eventuale corsivo va applicato solo al testo `<p className="italic">`.

---

## 6. Architettura Dati, Cache & Scalabilità a Tre Livelli per i Trackers

> ⚡ **Regole Generali & Checklist Obbligatoria**: Ogni tracker deve rispettare tutte le regole trasversali su Dati (`Europe/Rome`, statistiche in SQL), Rete (limite 6 connessioni APK, `AbortSignal`, `enabled: isOpen`, 1 endpoint batch), Server (zero DB sincrono in `async def`, cache/fallback servizi esterni) e UI (overlay `0px` shift, zero falsi `"0"`, `"Riprova"`) più la **Checklist Pre-Build** definite in **[`docs/PERFORMANCE_GUIDE.md`](file:///c:/Users/Fabrizio/Desktop/app/smart/v14/docs/PERFORMANCE_GUIDE.md)**.

Gli strumenti di scalabilità specifici dei Trackers sono organizzati in **tre livelli progressivi**, così ogni modulo adotta solo la complessità realmente necessaria al proprio dominio:

### Livello 1 — Base (Obbligatorio per Tutti i Trackers)
1. **Catalogo `1:1` Leggero**: l'endpoint di catalogo (`/trackers/<modulo>/summary`) restituisce una sola riga snella per titolo. Vietato includere sotto-elementi `1:N` (episodi, sessioni giornaliere, capitoli), trame lunghe (`overview`), citazioni o testi/commenti completi delle recensioni; `credits_summary` mantiene i soli campi letti dai filtri locali.
2. **Scheda Dettaglio On-Demand (`['trackers', '<modulo>-detail', id]`)**: trame, recensioni complete, citazioni ed eventuali sotto-elementi `1:N` si caricano solo all'apertura della scheda su chiave separata dal catalogo (header e copertina compaiono subito a 0ms dal riepilogo in cache). Se le schede aperte di recente devono essere consultabili offline, usare `gcTime: 7 giorni` + limite LRU in IndexedDB e mostrare l'avviso offline con `!detailData && (isDetailError || detailFetchStatus === 'paused')`.
3. **Storici / Diari / Timeline / Feed a Cursore**: ogni vista cronologica che cresce nel tempo usa paginazione keyset lato server (`useInfiniteQuery`, **mai `OFFSET`**), confini del giorno `Europe/Rome` calcolati in Python, deduplicazione per ID lato client, salvataggio offline della sola prima pagina e `resetQueries` sulle azioni di massa.

### Livello 2 — Azioni Rapide (Quando ci sono azioni frequenti sullo stesso titolo)
- **Aggiornamento Ottimistico a `0ms`**: aggiornamento istantaneo delle cache coinvolte in `onMutate` con rollback (o riallineamento a fine coda `dirtyAfterError`) in `onError`.
- **Risposte Canoniche `0 GET`**: l'endpoint di mutazione restituisce `{ <modulo>_summary, ... }` (ed eventuale voce di storico/diario) applicati direttamente in cache in `onSuccess`, senza `invalidateQueries` in `onSettled`.
- **Coda HTTP FIFO per Singola Entità *(solo se servono tocchi rapidi ripetuti sullo stesso titolo)***: serializza le richieste ravvicinate sullo stesso titolo (es. spunte di più episodi Serie TV o avanzamento pagine Libri) lasciando viaggiare in parallelo quelle su titoli diversi; **non** va aggiunta dove l'azione sul singolo titolo è isolata (es. spunta `"Visto"` di un Film).

### Livello 3 — Conti Pre-Calcolati (`SOLO` per migliaia di elementi figli aggiornati anche da fonti esterne)
> [!IMPORTANT]
> **Il Livello 3 non va MAI introdotto senza misure reali (benchmark / stress test) che lo giustifichino.** Serve esclusivamente quando lo stato di un titolo dipende dal conteggio di migliaia di elementi figli che mutano anche da sincronizzazioni esterne (come gli episodi Serie TV da TMDB).

Quando giustificato dai numeri, il Livello 3 adotta lo schema di riferimento della **`v15.9.11` Serie TV** ([`docs/plans/v15_9_11_user_series_progress_plan.md`](file:///c:/Users/Fabrizio/Desktop/app/smart/v14/docs/plans/v15_9_11_user_series_progress_plan.md)):
- **Tabella di progresso con soli dati indipendenti dalla data** (gli stati/sezioni che dipendono dalla data odierna si derivano in lettura a 0 scritture al cambio giorno).
- **Trigger di dirty marking minimali** (`INSERT ... ON CONFLICT` nella sola tabella `dirty` con confronto `IS DISTINCT FROM` sulle colonne rilevanti) dotati di **interruttore d'emergenza** (`DISABLE/ENABLE TRIGGER` + GUC).
- **Tre modalità runtime senza deploy (`shadow` / `table` / `legacy`)**, con `now_utc` condiviso in `shadow` e **fallback automatico anti-500** da `table` a `legacy` in caso di errore o timeout.
- **Controllo notturno periodico** di coerenza/pulizia orfani + **riquadro diagnostico nel pannello Admin** con checklist di promozione `shadow → table`.

### Mappa di Applicazione per Tracker (Esempi)

| Tracker | Livello | Note Applicative |
| :--- | :--- | :--- |
| **Serie TV** | **1 + 2 + 3** | Migliaia di episodi figli aggiornati anche da TMDB (validato con stress test da 100.000 episodi in `v15.9.11`). |
| **Film** | **1 (+ 2 per la spunta)** | Nessun elemento figlio; livello 2 limitato all'aggiornamento ottimistico e risposta canonica `0 GET` sulla spunta visto. |
| **Libri** | **1 + 2** | Avanzamento frequente di pagine/% e sessioni di lettura ripetute sullo stesso libro. |
| **Videogiochi** | **1 (+ 2)** | Aggiornamenti rapidi di stato/sessioni utente senza migliaia di sotto-elementi esterni. |
| **Manga / Fumetti** | **1 + 2 *(da valutare se 3)*** | Valutare il Livello 3 **solo dopo misure reali**, qualora migliaia di capitoli arrivino e si aggiornino da API esterne. |

---

## 7. Rimandi alle Regole Trasversali
Per selettori mobile centrati (`SelectModalDialog`), scrollbar mobile a scomparsa (`useFadeScrollbar`), campi decimali universali (`decimalUtils.ts`), TypeScript `0 any` / file `< 300–400` righe e Checklist Pre-Build, seguire [`AGENTS.md`](file:///c:/Users/Fabrizio/Desktop/app/smart/v14/AGENTS.md) e [`docs/PERFORMANCE_GUIDE.md`](file:///c:/Users/Fabrizio/Desktop/app/smart/v14/docs/PERFORMANCE_GUIDE.md).
