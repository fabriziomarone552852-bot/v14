// src/data/changelogs/v15.ts
import type { ChangelogItem } from './types';

export const CHANGELOG_V15: ChangelogItem[] = [
  {
    id: 'v15.9.0',
    version: '15.9.0',
    date: 'Dicembre 2026',
    title: 'Tag Recensioni, Task su Eventi e Statistiche per Periodo',
    isLatest: true,
    published: false,
    highlights: [
      'Nuovo sistema completo di Tag per le recensioni di Film e Serie TV (Web Desktop & Mobile), con filtro dedicato in ricerca e pagina Archivio /media-tags.',
      'Task collegate agli Eventi del calendario (Desktop & Mobile): albero interattivo sincronizzato per titolo, scadenza ed eliminazione in cascata.',
      'Statistiche Trackers potenziate su Web Desktop e Mobile: filtro per periodo personalizzabile, Proiezioni Future con durate reali degli episodi, voti a mezze stelle e slider Saghe/Generi.',
    ],
    features: [
      'Barra tag su riga singola nelle recensioni (e nelle review Mesi/Anni), chip #tag cliccabili nel dettaglio e modale unificato del Tag con titoli raggruppati per locandina.',
      'Filtro Tag (+ / - con logica AND / OR) nei cataloghi di Film e Serie TV e filtro Persone semplificato con tasto compatto "Includi tutti".',
      'Selettore Periodo nelle Statistiche (preset rapidi o intervallo Dal / Al, con menu Speed-Dial su Mobile): adatta tempo totale, proiezioni future sul ritmo del periodo, media per giorno della settimana, saghe, cimitero serie, voti, generi, piattaforme e rewatch.',
      'Nuovi slider nelle statistiche: "Completate / Da finire" sulle Saghe e "In lista / Completate" (Serie TV) o "In lista / Guardati" (Film) su Generi Preferiti in modalità Generale.',
    ],
    improvements: [
      'Ridisegnati i riquadri inferiori della dashboard mobile ("Le tue serie", "I tuoi film" e "Le tue liste") con locandine a tutto sfondo e badge ovale blu.',
      'Proiezioni Future e tempo totale delle Serie TV ora basati sulle durate effettive degli episodi, ritmo mobile su 365 giorni (con "N/A" a ritmo zero) ed esclusione di speciali e uscite future.',
    ],
    fixes: [
      'Corretti i voti nelle statistiche Film (Desktop & Mobile), nel calendario visioni e nei filtri/ordinamenti personali: usano ora ovunque la scala 0.5–5 stelle con mezzi voti.',
      'Risolto nella ricerca liste mobile il messaggio vuoto residuo sotto "Ricerca in corso..." e preservato il colore originale delle categorie estese automaticamente a "Comune".',
    ],
  },
  {
    id: 'v15.8.4',
    version: '15.8.4',
    date: 'Dicembre 2026',
    title: 'Finestra Rapida Episodi Mobile & Fix Card Serie Storiche',
    isLatest: false,
    published: true,
    highlights: [
      'Spunta episodio uniformata su Mobile: anche nella scheda Stagioni ed Episodi il pallino apre ora la finestra rapida per inserire subito voto, commento, data, piattaforma e privacy come nel Diario.',
      'Gestione coerente della Modalità Storico nelle Serie TV: le serie storiche non scavalcano più l\'ultima serie vista davvero nelle card in evidenza e compaiono in coda a "Da riprendere" nel Diario Mobile se incomplete.',
    ],
    features: [],
    improvements: [
      'Collegata la finestra rapida anche alle nuove visioni e ai rewatch avviati dal menu azioni episodio nelle Stagioni (mantenendo immediata la spunta in Modalità Storico).',
    ],
    fixes: [
      'Corretto l\'ordinamento di "Continua a guardare" e "Completata!" (Desktop e Mobile) dando priorità assoluta alle serie con visioni datate reali rispetto a quelle senza data.',
      'Mostrate in coda alla sezione "Da riprendere" del Diario Mobile le serie incomplete segnate solo in Modalità Storico, che prima non comparivano in nessuna sezione del Diario.',
    ],
  },
  {
    id: 'v15.8.3',
    version: '15.8.3',
    date: 'Novembre 2026',
    title: 'Fix Prossime Uscite, Modale Episodi & Card Serie TV',
    isLatest: false,
    published: true,
    highlights: [
      'Episodi Speciali (Stagione 0) rimossi anche dalle Prossime Uscite (Timeline Mobile, Calendario e carosello Desktop).',
      'Corrette le 3 card Serie TV in evidenza (Ultima aggiunta, Continua a guardare e Completata!, incluse le serie giunte In attesa), ora ordinate sempre per data reale di aggiunta o ultima visione.',
    ],
    features: [],
    improvements: [
      'Allineato anche su Ricerca, Diario Mobile e Dashboard l\'ordinamento cronologico per data reale di aggiunta.',
    ],
    fixes: [
      'Risolto su Mobile e Desktop il bug per cui aprire un episodio dal Diario o dalle Prossime Uscite lasciava in memoria l\'episodio alla chiusura, facendolo riapparire sopra le altre serie aperte dalla Ricerca.',
      'Risolto il blocco di "Ultima aggiunta" (che ordinava su un campo mancante) e l\'assenza di ordinamento temporale per "Continua a guardare" e "Completata!".',
    ],
  },
  {
    id: 'v15.8.2',
    version: '15.8.2',
    date: 'Novembre 2026',
    title: 'Completamento Serie TV Senza Episodi Speciali',
    isLatest: false,
    published: true,
    highlights: [
      'Gli Episodi Speciali (Stagione 0) non bloccano più il completamento delle Serie TV: completate tutte le stagioni regolari, la serie passa automaticamente a Completata/In attesa (e chiude regolarmente i Rewatch).',
      'Anche "Segna tutta la serie come vista", il prossimo episodio da guardare e la ripresa di una serie abbandonata ora considerano solo le stagioni regolari, lasciando gli speciali opzionali e spuntabili singolarmente.',
    ],
    features: [],
    improvements: [
      'Aggiornamento istantaneo a 0ms dello stato della serie (Da iniziare / In corso / Completata) al tocco sugli episodi regolari e riallineamento automatico delle serie già presenti in database.',
      'Allineate le statistiche di previsione episodi rimanenti e media rewatch al conteggio delle sole stagioni regolari.',
    ],
    fixes: [
      'Risolto il bug per cui le serie con Episodi Speciali non visti rimanevano bloccate su "In corso" anche dopo aver terminato tutti gli episodi regolari.',
      'Evitato che la visione di un solo episodio speciale (o il suo import da Bingers) sposti una serie mai iniziata in "In corso" o compaia prima della Stagione 1 come prossimo episodio.',
    ],
  },
  {
    id: 'v15.8.1',
    version: '15.8.1',
    date: 'Novembre 2026',
    title: 'Tasto Indietro Mobile Unificato su Tutta l\'App',
    isLatest: false,
    published: true,
    highlights: [
      'Tasto Indietro su Mobile ripensato in ordine reale di apertura: ogni finestra, cassetto, selettore o sotto-schermata si chiude sempre nell\'ordine esatto in cui è stato aperto.',
      'Risolto in Serie TV e Film il conflitto per cui premere Indietro nella scheda dettaglio faceva arretrare di nascosto la ricerca sottostante invece di chiudere la scheda.',
      'Supporto esteso in modo uniforme a tutta l\'app mobile: Agenda, Calendari, Spesa, Trackers, Archivio, Impostazioni, selettori centrali e finestre di conferma.',
    ],
    features: [],
    improvements: [
      'Chiusura graduale passo-passo nei percorsi annidati: sotto-schermate di recensioni, commenti, citazioni e selezioni multiple in Serie TV/Film, navigazione tra sottotask, ruota scelta casuale, schede espanse del Bingo e sotto-viste dell\'Archivio.',
      'Selettore visibilità delle liste personali Mobile convertito in modale centrale touch-friendly e stabilizzata la coda di chiusura anche durante aggiornamenti in background.',
    ],
    fixes: [
      'Corrette le priorità conflittuali tra ricerca, schede dettaglio e cassetti azioni in Serie TV e Film, oltre al rientro corretto dall\'editing categorie e dalle pagine Archivio.',
      'Aggiunta la chiusura col tasto Indietro a tutti i selettori centrali, calendari/date picker, finestre di conferma, liste espanse in Home e Giorno, popup Settimana/Mese, Review mensili/annuali, Countdown e Catalogo Rapido Spesa.',
    ],
  },
  {
    id: 'v15.8.0',
    version: '15.8.0',
    date: 'Novembre 2026',
    title: 'Finestra Rapida Episodi Mobile, Diario Pulito & Prossime Uscite',
    isLatest: false,
    published: true,
    highlights: [
      'Nuova finestra rapida su Mobile (Diario e Prossime Uscite): spuntando un episodio puoi subito inserire voto, commento, data, piattaforma e privacy in un\'unica voce.',
      'Diario Serie TV Mobile più pulito: le sezioni vuote scompaiono automaticamente e lo storico ordina per numero di episodio a parità di giorno.',
      'Prossime Uscite Serie TV Mobile senza uscite future: stato vuoto centrato con ultime puntate già uscite accessibili tirando verso il basso come nel Diario.',
    ],
    features: [
      'Finestra centrale dedicata al tap sul pallino episodio (Diario e Prossime Uscite Mobile) con backdrop, titolo sul banner, stelle centrate, commento, Data/Dove/Privacy e salvataggio istantaneo senza recensioni duplicate.',
    ],
    improvements: [
      'Data e orario delle visioni episodio cristallizzati: modificare voto, recensione o piattaforma giorni dopo conserva intatto l\'orario originale.',
      'Timeline Serie TV Mobile senza uscite future: recupero automatico delle puntate passate oltre i 2-3 mesi, scorrimento senza scatti e hook modularizzati.',
    ],
    fixes: [
      'Nascoste le sezioni vuote del Diario Mobile ("I prossimi da guardare", "Da riprendere", "Nuove serie") con stato vuoto centrato se non ci sono serie da guardare.',
      'Corretti l\'ordinamento dello storico Diario per episodi della stessa serie visti nello stesso giorno, la data locale nel form recensioni e l\'aggiornamento dello stato serie al salvataggio/eliminazione di un log.',
    ],
  },
  {
    id: 'v15.7.0',
    version: '15.7.0',
    date: 'Novembre 2026',
    title: 'Sincronizzazione Film Bingers & Letterboxd + Stelle Touch Fluide',
    isLatest: false,
    published: true,
    highlights: [
      'Sincronizzazione bidirezionale Bingers estesa ai Film: importa ed esporta catalogo film, visioni/rewatch nel Diario, voti calibrati su 5 stelle e liste personali miste su Desktop e Mobile.',
      'Nuova integrazione Letterboxd (Desktop & Mobile): importa lo ZIP ufficiale o i singoli CSV (visti, watchlist, diario, voti, recensioni, preferiti e liste) con abbinamento automatico su TMDB, oppure esporta i tuoi film nel formato Letterboxd.',
      'Valutazioni a stelle fluide su smartphone: risolto il tocco sfalsato e introdotto lo slittamento continuo col dito a mezze stelle nei form recensione.',
    ],
    features: [
      'Bingers Sync completo Serie TV + Film (`library`, `watches`, `ratings`, `lists` e `.zip`), con promozione automatica dei film visti, gestione rewatch incrementali, liste miste e riepilogo a 6 contatori.',
      'Letterboxd Sync in Impostazioni → Sincronizzazione (Desktop & Mobile): abbinamento automatico parallelo su TMDB in italiano, esclusione delle cartelle `deleted/` e `orphaned/`, unione intelligente di Diario/Recensioni/Visti con data reale di visione, import preferiti ed export ZIP compatibile con Letterboxd.',
    ],
    improvements: [
      'Stelle più grandi e comode al tocco nei form recensione Mobile (Film, Serie TV, Stagioni ed Episodi) e timeout esteso lato server per import di archivi numerosi.',
      'Modularizzazione dei motori di sincronizzazione backend per mantenere i file snelli e manutenibili.',
    ],
    fixes: [
      'Risolto il doppio evento touch/click in `StarRating` che azzerava o sfalsava il voto su cellulare, introducendo il trascinamento fluido da 0 a 5 stelle con pointer capture.',
      'Corretta nel pannello gestione liste Desktop (`TrackerListManagerModal`) l\'anteprima dei film presenti nelle liste miste.',
    ],
  },
  {
    id: 'v15.6.0',
    version: '15.6.0',
    date: 'Novembre 2026',
    title: 'Time Capsule, Promemoria Task/Eventi & Citazioni Sincronizzate',
    isLatest: false,
    published: true,
    highlights: [
      'Promemoria multipli e notifiche push automatiche per Task ed Eventi (anche ricorrenti), con sblocco in background all\'ora esatta anche per le Capsule Temporali.',
      'Nuova sezione Lettere al Futuro Te (Time Capsule): scrivi lettere o promemoria cifrati che restano nascosti fino alla data di sblocco scelta, su Web e Mobile.',
      'Citazione del Giorno sincronizzata tra tutti i dispositivi con il nuovo archivio `Citazioni & Autori` (`/quotes`) per gestire le proprie frasi personali e consultarle per autore.',
    ],
    features: [
      'Promemoria multipli su Task ed Eventi (Desktop & Mobile): icona sveglia accanto a Scadenza/Data con modale centrale multi-selezione tra preimpostati e personalizzati (minuti, ore, giorni, settimane, mesi), notifiche push Android dedicate e apertura diretta del giorno.',
      'Sezione dedicata `/time-capsule` su Desktop e modale a tutta pagina su Mobile (`Scrivi al futuro te`) con preset scadenza, contatore anonimo capsule in viaggio, cifratura `Fernet` at-rest e notifica permanente allo sblocco.',
      'Sincronizzazione centralizzata della Citazione del Giorno (`quotes.csv` + citazioni personali private per utente) con rotazione senza ripetizioni su PC e smartphone.',
      'Nuovo modulo Archivio `Citazioni & Autori` (`/quotes` Desktop & Mobile) con slider Citazioni/Autori, tabella autori con conteggio e filtri rapidi, e CRUD ottimistico delle proprie citazioni (autore opzionale con fallback `Personale`).',
    ],
    improvements: [
      'Capsule Temporali: sblocco automatico in background all\'orario previsto, modali di lettura dedicati su Desktop e Mobile e indicatore visivo limitato alle sole lettere non ancora lette.',
      'Rinominata la tab "Messaggi Effimeri" in "Messaggi", aggiunto il pulsante "Scrivi al futuro te!" sopra gli amici e spostato l\'avviso di autodistruzione nel placeholder del campo testo.',
    ],
    fixes: [
      'Spunta istantanea (0ms) per episodi e stagioni Serie TV anche in Modalità Inserimento Storico su Mobile, con salvataggio in blocco delle stagioni senza rallentamenti ed estensione della modalità storica al dettaglio episodio.',
    ],
  },
  {
    id: 'v15.5.2',
    version: '15.5.2',
    date: 'Novembre 2026',
    title: 'Fix Schermata Bianca e Blocco Post-Login (useTaskFormLogic)',
    isLatest: false,
    published: true,
    highlights: [
      'Risolto il loop infinito di rendering dopo il login che causava schermata bianca o blocco sul caricamento.',
    ],
    features: [],
    improvements: [],
    fixes: [
      'Stabilizzati i riferimenti di fallback vuoti (`EMPTY_TASKS`, `EMPTY_CATEGORIES`) e l\'aggiornamento di `pendingSubtasksToClone` in `useTaskFormLogic` per evitare cicli infiniti in `useEffect` a modale chiuso.',
    ],
  },
  {
    id: 'v15.5.1',
    version: '15.5.1',
    date: 'Novembre 2026',
    title: 'Fix Loop 401 al Login e Blocco Schermata di Accesso',
    isLatest: false,
    published: true,
    highlights: [
      'Risolto il blocco sulla pagina di login dovuto a un loop infinito di chiamate `/categories` con errore 401.',
    ],
    features: [],
    improvements: [],
    fixes: [
      'Bloccate le query delle categorie e i modali globali di Eventi, Task e Routine quando l\'utente non è ancora autenticato.',
      'Protetti `AuthContext` e l\'interceptor 401 di `apiClient` per evitare loop di `force-logout` e `queryClient.clear()` in assenza di sessione attiva.',
    ],
  },
  {
    id: 'v15.5.0',
    version: '15.5.0',
    date: 'Novembre 2026',
    title: 'Notifiche Push Android, Stagioni Serie TV, Meteo Open-Meteo, Copia Eventi/Task, Marchi Spesa & Proxmox',
    isLatest: false,
    published: true,
    highlights: [
      'Notifiche Push Native Android nella Barra di Stato (FCM): Avvisi in tempo reale anche ad app chiusa per liste e inviti spesa, richieste amicizia, commenti/menzioni Serie TV & Film, messaggi effimeri e broadcast admin, con icona monocromatica Vita e apertura diretta della schermata.',
      'Valutazioni & Recensioni Stagioni Serie TV (TRACKERS-019): Sistema multi-log a mezze stelle per votare e recensire ogni singola stagione su Desktop e Mobile, con scheda dettaglio "i" e notifiche/commenti social.',
      'Porting Mobile Trackers & Navigazione a Stack (TRACKERS-045): Nuova scheda attori/registi mobile, navigazione cross-media a ritroso (Serie ↔ Persone ↔ Film) e barre voti compatte su riga singola.',
      'Motore Meteo Open-Meteo Completo su Desktop & Mobile (WEATHER-002): Previsioni a 16 giorni, storico mensile on-demand, striscia rotante Citazione ↔ Meteo nella Home smartphone, widget in Giorno/Settimana/Mese, impostazioni meteo mobile con ricerca città in modale centrato e modale dettagli a tutta pagina su mobile.',
      'Copia Rapida Eventi & Task su Desktop e Mobile (CAL-003): Nuovo tasto "Copia" nei modali di dettaglio per duplicare rapidamente eventi (senza data/orari/ricorrenza) e task indipendenti con scelta di clonazione dell\'albero sottotask figlie.',
      'Migrazione Proxmox Operativa & Backup 3-2-1 (INFRA-001): Infrastruttura Proxmox attiva in produzione con backup notturni automatici replicati su NAS QNAP (retention a 2 copie) e accesso mobile via Tailscale.',
    ],
    features: [
      'Notifiche Push Android (FCM + Capacitor): Registrazione multi-dispositivo in database (`device_push_tokens`), 4 canali Android ad alta priorità, privacy automatica per i messaggi effimeri, deep-link diretto al tap, icona monocromatica `ic_stat_vita` e pannello di attivazione/test in Impostazioni → App.',
      'Scheda Stagione ("i") & Recensioni Multi-Log: Nuova vista con locandina, sinossi, range date di uscita e riepilogo voti; recensioni multi-log a mezze stelle con aggiornamenti a 0ms, commenti/menzioni social con apertura diretta da Inbox e riepilogo voti per stagione su Desktop.',
      'Meteo Open-Meteo Desktop & Mobile (WEATHER-002): Previsioni a 16 giorni, storico mensile lazy-loaded (`/weather/history`), reverse geocoding GPS (`/weather/reverse`), scheda impostazioni mobile con ricerca città in modale centrato e striscia rotante Citazione ↔ Meteo in Home smartphone (con swipe manuale ed espansione inline della citazione lunga).',
      'Copia Eventi & Task Desktop & Mobile (CAL-003): Pulsante copia nei dettagli che precompila Nuovo Evento (azzerando date, orari e ricorrenza) o Nuova Task (task indipendente senza scadenza né livelli padre superiori, con scelta guidata per duplicare le sottotask figlie nel rispetto di maxDepth).',
      'Backup Automatici 3-2-1 & Plancia Admin: Dump giornalieri/settimanali con replica incrementale su NAS QNAP, creazione difensiva delle cartelle e badge di categoria (🗓️ Giornaliero, 📅 Settimanale, 🛡️ Manuale) nella plancia di ripristino.',
      'Archivio Notifiche & Avvisi Permanente (FEAT-013): Nuova sezione dedicata in Archivio su Desktop e Mobile (`/notifications`) con lista unificata distinta per badge tipologia, statistiche rapide, modale filtri/ricerca (tipologia, stato lettura, intervallo date, testo) e apertura/lettura a 0ms.',
      'Catalogo Prodotti in Archivio Spesa (`Spesa & Liste`): Aggiunta la nuova vista `Prodotti` in `/shopping-archive` tramite selettore dedicato (modale centrato su Mobile, menu a discesa su Desktop) con elenco prodotti, marche/giudizi associati, ultimo acquisto, creazione nuovo prodotto e scheda dettaglio con storico prezzi e gestione marche (e rinomina Admin).',
    ],
    improvements: [
      'Scheda Attore/Regista, Barra Voti & Sidebar Trackers: Biografia richiudibile con cronologia di ritorno a stack su Mobile, barra voti compatta su riga singola con intestazioni fisse e sidebar scorrevoli Liste/Amici su Serie TV e Film.',
      'Modale & Widget Meteo su Agenda Desktop e Mobile: Intestazione pulita con la sola città, vista a tutta pagina su smartphone (metriche in cima e griglia oraria a 6 colonne), pill meteo in Giorno/Settimana/Mese e finestra atmosferica Desktop con fasi lunari reali.',
      'Marchi & Giudizi, Spesa a 0ms & Pulizia Mobile Shopping (SHOPPING-005 / 023): Area Marca unificata su Mobile (giudizio immediato senza prezzo e modale "Altri marchi"), dettaglio prodotto a 2 tab ("Storico & Analisi Prezzi" e "Marche" con modifica rapida voto/commento al tocco e senza ombre), modale marche catalogo rapido a tutto schermo, rimozione unità "pz" e separatori dinamici; aggiunta/spunta istantanee a 0ms e scrollbar a scomparsa.',
      'Inserimento Rapido Prezzi Multi-Scontrino (SHOPPING-022): Modificando Data o Negozio su Desktop o Mobile il valore si propaga automaticamente dalla riga scelta in giù, e ogni nuova riga aggiunta eredita le impostazioni dell\'ultima voce.',
      'Riallineamento Hub Archivio Desktop & Mobile: Unificati ordine, titoli, icone, colori e raggruppamento per sezioni (Agenda & Attività, Organizzazione & Bilanci, Spesa & Acquisti) in un\'unica sorgente condivisa (`archiveModules.ts`), con scrollbar a scomparsa reattiva al passaggio del mouse e allo scorrimento su Hub, tabelle e griglie Archivio, rispettando le preferenze moduli e fissando lo stato attivo della sidebar Desktop anche per `Spesa & Liste`.',
    ],
    fixes: [
      'Correzioni Meteo (Fuso Orario & Precipitazioni): Eliminato lo sfasamento orario UTC nelle previsioni orarie e corretto l\'accumulo pioggia giornaliero futuro grazie al passaggio a Open-Meteo.',
      'Backup Remoto & Rete Mobile Proxmox: Risolti l\'autenticazione SSH verso NAS QNAP per la replica automatica dei backup e il ponte di rete Tailscale per il caricamento dati dell\'app Android su Proxmox.',
      'Barra Liste Anti-Sovrapposizione (Serie TV & Film): Calcolo dinamico dello spazio rispetto alla locandina con raccolta automatica delle pillole nel pulsante compatto a tre linee quando lo spazio non basta.',
      'Header Anno Mobile (Agenda): Stabilizzata l\'altezza minima dell\'intestazione nella vista Anno per evitare sbalzi verticali quando compaiono o scompaiono i tasti di ritorno e review cambiando anno.',
      'Selettori Ricercabili Spesa (Desktop & Mobile): Sostituiti i <select> nativi con `SearchableSelect` in Data Grid Revisione Lotti (Negozio/Brand), Fusione Prodotti (Admin) e Acquisto in Blocco (Fornitore), risolvendo la chiusura con rotella del mouse e aggiungendo ricerca testuale integrata.',
      'Rotta Admin Mobile (`/admin`): Sostituito il redirect silenzioso verso le Impostazioni con una vista dedicata "Sezione Riservata · In Sviluppo" protetta per soli SuperUser.',
    ],
  },
  {
    id: 'v15.4.0',
    version: '15.4.0',
    date: 'Novembre 2026',
    title: 'Centro di Comando Admin: Sanatoria Media, Abitudini, Traguardi, Categorie, Tag & Shopping',
    isLatest: false,
    published: true,
    highlights: [
      'Sanatoria Media, Piattaforme & Liste Multimediali: Nuova sezione riservata SuperUser "🎬 Media & Streaming" in AdminPage per correggere refusi nelle piattaforme di visione custom, titoli/visibilità di liste personali e citazioni salvate per Serie TV e Film.',
      'Sanatoria Abitudini, Routine & Traguardi (Countdowns): Nuova sezione riservata SuperUser "🎯 Abitudini & Traguardi" in AdminPage per correggere refusi nei titoli, ricalibrare target o modificare date e stati di abitudini, routine e conti alla rovescia di qualsiasi utente.',
      'Centro di Comando Admin & Sanatoria Categorie e Tag: Nuova sezione riservata SuperUser "🏷️ Categorie & Tag" in AdminPage per correggere refusi, modificare colori ed editare ambiti di tutte le categorie e tag utente con scollegamento sicuro.',
      'Console Anagrafiche, Cataloghi & Denominazioni Shopping: Introdotta la nuova sezione riservata SuperUser "🏷️ Anagrafiche & Cataloghi" nell\'Admin Shopping Hub per correggere refusi ed errori nelle descrizioni di articoli, marche, negozi e liste.',
      'Risoluzione a Monte & Zero-pgAdmin Policy: La correzione diretta da console web aggiorna istantaneamente tutti i record collegati ed elimina per sempre la necessità di accedere a client SQL esterni (DBeaver, pgAdmin).',
    ],
    features: [
      'Console "🎬 Media & Streaming" in AdminPage: 3 viste tabellari specializzate per Piattaforme Visione (📺), Liste Multimediali (📑) e Citazioni TV & Film (💬) con contatore visioni collegate, filtri per utente/ricerca ed editing in linea con anteprima immediata.',
      'API Admin per Media & Trackers: Endpoint protetti per SuperUser in `/api/v1/admin/media/platforms`, `/api/v1/admin/media/lists` e `/api/v1/admin/media/quotes` per la bonifica sicura con disaccoppiamento `SET NULL` e cascate controllate.',
      'Console "🎯 Abitudini & Traguardi" in AdminPage: Gestione tabellare per Abitudini (⚡), Routine (🔁) e Traguardi/Countdown (⏳) con editing in linea di titoli, target, date e stati, contatore log eseguiti e filtri per utente/ricerca rapida.',
      'API Admin per Habits & Countdowns: Endpoint `GET`, `PATCH` e `DELETE` dedicati in `/api/v1/admin/habits` e `/api/v1/admin/countdowns` protetti per SuperUser con verifica di coerenza e cascade controllato.',
      'Console "🏷️ Categorie & Tag" in AdminPage: Tabella interattiva per la revisione e bonifica di categorie agenda, tag ed etichette con filtri per utente/ambito (Comune, Attività, Eventi, Tag, Umore), conteggio utilizzi, color picker in linea e rimozione sicura.',
      'API Admin Categorie con Tracciamento & Sicurezza: Nuovi endpoint `PATCH` e `DELETE` `/api/v1/admin/categories/{id}` protetti per SuperUser con normalizzazione stringhe, controllo anti-duplicati e disaccoppiamento automatico di task ed eventi.',
      'Plancia "🏷️ Anagrafiche & Cataloghi" nell\'Admin Shopping Hub: 4 viste tabellari specializzate (Articoli & Prodotti, Marche & Brand, Negozi & Punti Vendita, Liste & Gruppi Spesa) con filtri di ricerca in tempo reale ed editing in linea.',
    ],
    improvements: [
      'Architettura Modulare & Mazzo di Carte in RAM: Calcolo istantaneo delle relazioni (lotti registrati per brand, prodotti collegati, negozi, utilizzi categorie, visioni collegate e log abitudini) sfruttando la memoria client con azzeramento dei tempi di caricamento.',
      'Feedback Visivo & Gestione Bozze (Drafts): Evidenziazione cromatica ambra per le righe modificate, pulsanti rapidi Salva/Annulla per ogni entità e invalidazione silenziosa delle query TanStack Query.',
    ],
    fixes: [
      'Risolta l\'impossibilità di correggere da interfaccia refusi nei nomi delle piattaforme streaming custom create dagli utenti, titoli di liste multimediali o errori di battitura nelle citazioni.',
      'Corretta l\'impossibilità di modificare le denominazioni e descrizioni degli articoli a catalogo senza dover ricorrere a operazioni di unione forzata o interventi manuali su database.',
      'Risolta l\'impossibilità per l\'amministratore di correggere errori o refusi nelle categorie, tag, abitudini, routine o traguardi creati dagli utenti.',
    ],
  },
  {
    id: 'v15.4.0',
    version: '15.4.0',
    date: 'Novembre 2026',
    title: 'Ricerca & Filtro Multi-Persona (Attori, Registi, Creatori) & Scheda Filmografia Persona',
    isLatest: true,
    published: true,
    highlights: [
      'Ricerca & Filtro per Attori, Registi e Creatori (Film & Serie TV, Web & Mobile): Nuovo campo dedicato con suggerimenti live da TMDB mentre si digita, ricerca multipla separata da virgole e selettore Tutti (AND) / Almeno uno (OR).',
      'Scheda Filmografia Persona Cliccabile: Toccando qualsiasi attore, regista o creatore nel dettaglio Film/Serie TV si apre la scheda dedicata con biografia e filmografia completa navigabile con badge dei titoli già in libreria.',
    ],
    features: [
      'Autocompletamento Live Persone & Multi-Ricerca AND/OR: Inserimento fluido di più nomi separati da virgola su Web Desktop e Mobile (Discover globale e filtro libreria locale), con rimozione rapida dei chip e risultati diretti per titolo.',
      'Cast, Registi & Creatori Cliccabili con Filmografia Completa: Navigazione tra Film e Serie TV di qualsiasi interprete, regista o creatore con filtro interno per titolo/ruolo e idratazione automatica di tutti i dettagli dei film non ancora in libreria.',
    ],
    improvements: [
      'Sincronizzazione Silenziosa Crediti & Tasto Indietro Android: Allineamento progressivo in background di cast e registi per il catalogo esistente e chiusura fluida tramite pulsante Indietro.',
      'Scheda Persona & Modali Dettaglio Film: Biografia espandibile direttamente dalla testata in tendina overlay (senza comprimere i titoli sotto) con scrollbar a scomparsa automatica, scheda "Orari" su Desktop e Mobile visibile solo se il film è effettivamente al cinema e menu laterale centrato con proporzioni adattive.',
    ],
    fixes: [
      'Hover Cast & Tooltip Piattaforme nei Modali Dettaglio: Risolto il taglio del bordo blu sul cast (incluso il primo elemento a sinistra) e la copertura/taglio dei tooltip delle piattaforme streaming.',
      'Build & Upload Automatico APK su Google Drive: Ripristinata la sincronizzazione automatica in build_all.ps1 e build_apk.ps1 con selezione corretta dell\'ambiente Python, archiviazione affidabile delle vecchie build in "old versions/" e verifica reale dell\'esito.',
    ],
  },
  {
    id: 'v15.3.0',
    version: '15.3.0',
    date: 'Novembre 2026',
    title: 'Orari Cinema Desktop, Analytics Mobile Film, Avvisi Broadcast, Piattaforme & Architettura Trackers',
    isLatest: false,
    published: true,
    highlights: [
      'Cinema & Orari Desktop: Introdotti in Film Desktop il carosello continuo a scatto delle uscite in sala per provincia e la nuova scheda "Orari" nel dettaglio film.',
      'Analytics Mobile Film & Calendario Condiviso: Nuovo modale touch dedicato ai film (MobileMovieStatsModal) con calendario visioni unificato a swipe verticale e supporto al tasto indietro Android.',
      'Messaggistica di Sistema Broadcast & Avvisi in Tempo Reale: Centro notifiche broadcast in Admin ("📢 Avvisi & Broadcast") con pop-up globale istantaneo, modelli predefiniti e notifica permanente SYSTEM_ALERT in Inbox.',
      'Piattaforme Streaming & Filtri Desktop: Nuovo selettore "Piattaforme" centrato nel catalogo desktop a 4 colonne, modale piattaforme universale in ordine alfabetico per le recensioni e reset rapido con "X" su tutti i filtri.',
      'Architettura Simmetrica & Liste Mobile Filtrate: Riorganizzati i moduli Trackers in shared/, series/ e movies/ con liste personali mobile filtrate per singolo media e slider header a doppio livello.',
    ],
    features: [
      'Carosello "In sala" & Orari Cinema su Webpage Desktop: Locandine allineate sul fondo con focus asimmetrico, scorrimento continuo senza blocco browser Swipe-Back, pillola provincia sincronizzata e scheda "Orari" al 2° posto nel dettaglio film con apertura sale su Google Maps.',
      'Analytics Film & Calendario Visioni Mobile: Statistiche verticali in 4 sezioni (Panoramica con saghe, Valutazioni, Abitudini con obiettivo annuale, Rewatch) e calendario mensile condiviso con dialog giornaliero.',
      'Scheda Admin "Avvisi & Broadcast" & Pop-up Globale (SystemBroadcastModal): Gestione stato live con interruzione immediata, modelli rapidi (Cambio Server, Manutenzione 20m, Riavvio 5m), pop-up responsive per tutti gli utenti e badge dedicato SYSTEM_ALERT in Inbox.',
      'Selettore Piattaforme Catalogo Desktop & Recensioni: Modale a 4 colonne centrato nel catalogo (ricerca, priorità in cima con bordo blu, azzeramento nell\'header) e modale unico A-Z per le recensioni con salvataggio istantaneo.',
      'Reset Rapido Filtri Desktop ("X") & Selettore Anno 3x3: Azzeramento immediato per ogni filtro attivo e griglia circolare 3x3 per selezionare gli anni di uscita.',
    ],
    improvements: [
      'Standardizzazione Trackers & Recensioni Mobile: Pulita l\'architettura condivisa (eliminati 24 file obsoleti/wrapper), uniformato il tasto compatto "Nuova Recensione", card a due righe, form episodio a 3 colonne ed EmptyState coerenti.',
      'Rifinitura Dettaglio Film, Saghe & Catalogo Mobile: Toggle rapido "Visto" sul banner, spunta sulle liste, layout Saghe a 3 colonne, badge blu "Ultimo film ottenuto" e griglia catalogo centrata con simboli "+/-" nei generi.',
      'Adesivo Meteo Desktop Mirato: La nuvoletta meteo fluttuante su desktop compare esclusivamente nelle pagine dell\'Agenda (Home, Giorno, Settimana, Mese, Anno).',
      'Heartbeat Polling Broadcast & Idempotenza Multi-Ambiente: Polling GET leggero a 15s via TanStack Query per gli avvisi di sistema e migrazione Alembic `system_broadcasts` (g3b4c5d6e7f8) allineata su test, QNAP e Proxmox.',
    ],
    fixes: [
      'Slider Header Mobile & Isolamento Liste Personali: Pillola blu GPU-accelerated con maschera a doppio livello (nessuno smontaggio dell\'header), fix apertura "Le mie liste" dal banner e isolamento dati per singolo tracker.',
      'Calendario Desktop, z-index & Stabilità Sistema: Altezza dinamica in MediaStatsCalendarGrid senza sovrapposizioni, z-index corretto per il dettaglio film mobile, fix MovieFullStats 500, rinnovo JWT e heartbeat leggero su /system/version.',
      'Pulizia Post-Merge & Stabilità Configurazione: Rimosso endpoint duplicato per le citazioni nei Trackers, completata la tipizzazione rigorosa del modulo Meteo e della paginazione mobile, allineate configurazioni Proxmox/NAS e corretto il disallineamento dello stamp Alembic.',
    ],
  },
  {
    id: 'v15.2.0',
    version: '15.2.0',
    date: 'Novembre 2026',
    title: 'Modulo Tracker Film Completo (Web & Mobile), Cinema & Orari in Sala (ComingSoon), Previsioni Meteo MET Norway (Finestra Dinamica & Adesivi), Saghe TMDB & Statistiche',
    isLatest: false,
    published: true,
    highlights: [
      'Nuovo Tracker Film Completo (Web & Mobile): Integrazione del tracciamento cinematografico coerente con le Serie TV, con catalogo a due stati ("In lista" e "Guardati"), statistiche basate sulla durata reale dei film, Binge record, stato disponibilità "Ottenuto" e gestione Saghe TMDB.',
      'Finestra Meteo Dinamica in HomePage & Previsioni MET Norway: Sostituita la precedente card con una "finestra sul meteo" viva e animata a 60fps (WeatherAtmosphereCard) che riflette in tempo reale le condizioni correnti, integrata con micro-servizio proxy MET Norway, adesivo desktop e mobile anti-scroll.',
      'Cinema & Orari in Sala in Tempo Reale (ComingSoon Mobile): Nuova sezione interattiva nella home mobile con selezione tra 110 province, vetrina rotante "Ora al Cinema" con esclusione istantanea dei film già visti, programmazione completa dei cinema con orari degli spettacoli, indicazioni Maps e link acquisto a 0ms.',
      'Ricerca Incrociata Avanzata, Generi a 3 Stati & Multi-Selezione (Anni Inclusi): Motore di ricerca e filtri rinnovato per Serie TV e Film (Web & Mobile) con generi a 3 stati (+ Includi, - Escludi, Neutro), selezione multipla automatica estesa agli Anni di uscita, autofocus automatico e intersezione reale tra testo e filtri.',
      'Piattaforme Streaming Personali & Filtro "Le mie": Scelta delle proprie piattaforme con logo centrato e badge contatore nell\'header dei cataloghi, sincronizzazione automatica dei provider italiani, tasto rapido "Le mie" nei filtri e vetrina automatica in streaming nella home mobile Film.',
      'Mobile Film a 2 Pagine, Architettura Unificata & Sfoglia Continua: Riorganizzata la vista mobile su 2 sole pagine fluide, Header a 3 zone zero-shift, top cards glass, caricamento progressivo oltre il limite di 20 risultati TMDB ("Carica altri risultati") unificato in TrackerLibraryShell.',
      'Modale Dettaglio Standardizzato & Linguetta Portadocumenti: Allineamento completo tra Film e Serie TV con bordo spesso dinamico della locandina in base allo stato, nuova linguetta schedario a comparsa su hover, consigliati compatti in 16:9 e scheda Saga condizionale.',
    ],
    features: [
      'Finestra Atmosferica Meteo in HomePage (WeatherAtmosphereCard): Finestra paesaggistica dinamica viva che muta in base al meteo corrente (8 scenari animati a 60fps tra cui foschia a strati ondulati, pioggia a cascata, temporali con lampi e sereno), con fallback all\'Oasi Naturale.',
      'Adesivi Meteo Desktop & Mobile (WeatherBadge): Adesivo fluttuante per desktop e adesivo ergonomico per smartphone con apertura a tocco prolungato (Long Press 600ms) protetto da attivazioni accidentali, micro-vibrazione aptica e modale dettagli giornaliero.',
      'Integrazione Cinema & Orari Film in Sala (ComingSoon Mobile): Modale di cambio provincia conforme agli standard touch, dettaglio sale/orari per singolo film e programmazione completa per cinema con tasti rapidi per chiamate e Google Maps.',
      'Filtri Generi (+ / -), Switch "Includi tutti" & Multi-Selezione Anni: Selettore Generi a 3 stati (+ Includi, - Escludi in azzurro chiaro, Neutro) con pulsante compatto "Includi tutti", selezione multipla a blocchi di 9 anni, affiancata dalla multi-selezione su Piattaforme, Stato, Saghe e Liste Personali.',
      'Piattaforme Disponibili Utente & Fallback Streaming: Salvataggio piattaforme personali sul profilo utente e sincronizzazione silenziosa dei provider italiani; fallback automatico della home mobile Film sui titoli disponibili in abbonamento.',
      'Esperienza Desktop & Mobile Film (MobileMovieView & MoviePage): Header condiviso, modale di ricerca nativo a tutto schermo, estrazione casuale "Cosa guardare oggi?", 3 top cards glass ("Ultimo aggiunto", "Ultimo ottenuto", "Ultimo guardato") e liste miste.',
      'Caricamento Progressivo TMDB ("Carica altri risultati"): Nuovo pulsante centrale touch-friendly che permette di sfogliare a blocchi successivi tutti i risultati per la ricerca testuale e per il Discover globale su Web e Mobile.',
      'Modale Dettaglio Film Completo, Stato "Ottenuto" & Scheda Saga: Scheda tecnica con durata reale e regia, toggle rapido "Ottenuto" (comprato/scaricato), consigliati in 16:9 e scheda Saga interattiva con avanzamento collezione.',
      'Linguetta Stato Portadocumenti (MediaPosterFolderTab): Componente atomico per locandine Film e Serie TV: compare in hover scivolando verso l\'alto dal bordo inferiore con etichetta ad alto contrasto.',
      'Recensioni, Citazioni & Social Amici: Scheda Recensioni & Citazioni a 6 viste con modale centrato per le citazioni su smartphone, selettore universale piattaforme, commenti degli amici con menzioni @username e notifiche cliccabili.',
      'Statistiche Film Rinnovate & Franchise Tracker: Card temporali con calcolo esatto delle ore/minuti, monitoraggio saghe con barra di progresso, top 5 generi con voti a stelle, abitudini e calendario visioni mensile a celle.',
    ],
    improvements: [
      'Micro-Proxy Meteo con Cache in RAM & Zero API Key: Gestione delle quote e delle condizioni d\'uso di MET Norway nel backend con chiavi coordinate arrotondate a 3 decimali per massimizzare il riuso della cache e fallback sicuro su Nominatim.',
      'Aggiornamenti Ottimistici a 0ms (Optimistic UI) & Reattività Istantanea: Aggiornamento immediato in memoria per aggiunta titoli da TMDB, spunte visto/ottenuto, contatori rewatch, voti a stelle, citazioni, piattaforme ed esclusione istantanea film visti dalla vetrina cinema.',
      'Suite Condivisa Trackers (`shared/`) & Architettura Catalogo: Centralizzazione di paginatore dinamico, barra obiettivo, citazione compatta, banner catalogo, barra di ricerca fluttuante e griglie coordinate tra Serie TV e Film.',
      'Identità Visiva Stato Locandina Centralizzata: Bordo dinamico spesso `border-4` collegato centralmente a `mediaStatusTheme.ts` per Film e Serie TV, in armonia con le card snellite del catalogo (rimossi generi e date secondarie).',
      'Focus Immediato su Mobile (Home & Catalogo): Toccando il pulsante o la barra di ricerca su mobile il cursore si posiziona all\'istante nel campo di testo per digitare senza passaggi intermedi.',
      'Armonizzazione Recensioni & Citazioni: AddButton uniformato a "Nuova Recensione", gestione unificata delle piattaforme personali con autocompletamento, standardizzazione StarRating e modifica rapida delle citazioni al click.',
      'Scheda Saga Dettaglio Film Rinnovata: Layout a locandine verticali compatto, anno e titolo puliti senza voti, bordo dinamico, quadrato blu rapido e bolla ad anello per il film attualmente visualizzato.',
      'Suite Statistiche DRY (`shared/stats`): Estrazione e centralizzazione di modale shell, header mensile, classifiche rewatch e card abitudini condivisi tra Serie TV e Film.',
      'Allineamento Idempotente Database: Migrazione difensiva Alembic per `obtained_at` allineata con successo sul database NAS in produzione (`family-smart`).',
    ],
    fixes: [
      'Ricerca Testuale + Filtri Attivi (TMDB & Catalogo): Risolto il bug per cui digitare un titolo ignorava i filtri impostati (generi, piattaforme, stato, anno); testo e filtri ora vengono sempre incrociati.',
      'Allineamento Serie TV Mobile & Film Mobile: Unificato il catalogo mobile Serie TV sul motore di filtraggio condiviso, risolvendo il mancato funzionamento di "Le mie" piattaforme e il disallineamento delle tab "In Attesa" / "Visti".',
      'Filtro Piattaforme Serie TV in Italia: Risolta la mancata corrispondenza per le serie distribuite in streaming in Italia ma trasmesse in patria su reti estere (es. Disney+), sincronizzando i provider italiani su database.',
      'Social & Recensioni Amici Film: Corretto l\'errore HTTP 500 provocato da attributi errati (`avatar_url` e `content`), ripristinando gli avatar nell\'header, gli stati visione ("Visto" / "In lista") nel drawer e i commenti.',
      'Voti & Date nelle Recensioni Mobile: Risolto il calcolo immediato delle coordinate al tocco touch/click nel componente StarRating e uniformato il pulsante di rimozione data.',
      'UI Catalogo Film & Locandine: Eliminata la linetta nera di giunzione sotto la linguetta in hover e rimossi i titoli/badge delle sezioni per allinearli alle Serie TV.',
      'Allineamento Header & Calendario Statistiche: Eliminato il lieve scarto orizzontale nell\'header passando tra moduli, e corretto il rendering del calendario statistiche film estendendo una protezione difensiva in generateWeeksGrid.',
      'Avvio Backend & Fusioni Prodotti: Risolto errore 500 nella fusione prodotti (Admin Spesa) correggendo il re-linking ORM; eliminati i colli di bottiglia all\'avvio di FastAPI tramite caching a 0ms in system_boot_guard.',
    ],
  },
  {
    id: 'v15.1.5',
    version: '15.1.5',
    date: 'Ottobre 2026',
    title: 'Upload Automatico APK su Google Drive & Archiviazione Versioni (TECH-009)',
    isLatest: false,
    published: true,
    highlights: [
      'Upload Automatico APK su Google Drive (TECH-009): Integrato caricamento automatico della nuova release APK al termine dei comandi di build (`build_all.ps1` e `build_apk.ps1`), eliminando qualsiasi passaggio manuale.',
      'Archiviazione Storica Versioni: Spostamento istantaneo di tutte le versioni APK precedenti nella sottocartella "old versions/" di Google Drive, lasciando visibile nella radice solo l\'ultima versione numerata.',
    ],
    features: [
      'Script di Distribuzione Google Drive: Tooling Python dedicato (`scripts/upload_to_drive.py`) basato su Google Drive API v3 (OAuth2 Desktop Client) con barra di avanzamento real-time e memorizzazione sicura del token locale.',
    ],
    improvements: [
      'Rilascio Pulito: Caricamento esclusivo del file APK con versione numerata (es. `vita-v15.1.5.apk`) per mantenere trasparenza e tracciabilità immediata.',
    ],
  },
  {
    id: 'v15.1.4',
    version: '15.1.4',
    date: 'Ottobre 2026',
    title: 'Errori Login (AUTH-001), Notifiche Liste (FEAT-014) & Timeline Serie TV',
    isLatest: false,
    published: true,
    highlights: [
      'Notifiche Nuove Liste nei Gruppi Condivisi (FEAT-014): Quando un membro crea una nuova lista in un gruppo spesa condiviso, viene inviata in automatico una notifica a tutti gli altri membri del gruppo con link diretto.',
      'Finestra Avviso Errore con Countdown (AUTH-001): Risolto il problema della scomparsa istantanea del messaggio di errore al login. L\'avviso rimane ora visibile per almeno 5 secondi completi, con barra di avanzamento temporale e pulsante di chiusura rapida.',
      'Timeline Uscite Serie TV Continua: Lo scorrimento verso il passato e il futuro carica in automatico gli episodi precedenti e successivi colmando pause temporali pluriennali tra stagioni.',
    ],
    features: [
      'Navigazione Diretta Lista Spesa: Al tap sulla notifica di una nuova lista creata nel gruppo, l\'inbox reindirizza direttamente alla pagina Shopping aprendo e impostando come attiva la lista interessata (desktop e mobile).',
    ],
    improvements: [
      'Protezione Doppi Invii & Icone Password: Bloccati i click o pressioni rapide multiple del tasto Invio che cancellavano lo stato di errore e modernizzate le icone di visibilità password.',
      'Recap Mensile Routine Mobile: Ottimizzati i quadratini a riga singola mostrando il semplice numero del giorno sui parziali in giallo; al tocco della card la routine si espande su due righe ingrandite permettendo di leggere comodamente la frazione "Y/X".',
    ],
    fixes: [
      'Risolto il bug per cui le notifiche e i messaggi di errore nella schermata di login scomparivano subito dopo essere comparsi.',
      'Anteprima Catalogo Serie TV Mobile: Risolto il filtro nel banner "Le tue serie" sulla dashboard mobile che escludeva le serie non ancora iniziate.',
      'Timeline Uscite Serie TV Mobile: Risolto il blocco dello scorrimento verso il passato in presenza di intervalli vuoti superiori a due mesi tra le stagioni.',
    ],
  },
  {
    id: 'v15.1.3',
    version: '15.1.3',
    date: 'Ottobre 2026',
    title: 'Aggiornamenti APK, Flessibilità Orario & Recap Mensile Abitudini',
    isLatest: false,
    published: true,
    highlights: [
      'Controllo Aggiornamenti APK (CORS Nginx): Abilitati gli header CORS nativi su /version.json nel proxy Nginx per consentire al WebView di Android di leggere la versione online senza blocchi di sicurezza del browser.',
      'Retry Progressivo Avvio Mobile: Introdotto un ciclo di tentativi intelligenti (3s, 8s, 18s) per consentire a Tailscale di completare l\'handshake della VPN e rilevare gli aggiornamenti fin dall\'apertura dell\'app.',
      'Recap Mensile Abitudini & Cadenze: Visualizzazione completa del mese solare con distinzione cromatica a 4 stati (completato verde, parziale Y/X ambra, attivo non completato grigio marcato, non programmato grigio tenue) e rimozione del suffisso "gg".',
      'Input Minuti & Promozione Categorie: Campo minuti flessibile con digitazione libera e normalizzazione a :00, con promozione automatica a categoria "Comune" in caso di omonimia tra Task ed Eventi.',
    ],
    improvements: [
      'Fallback Endpoint /system/version: Aggiunto endpoint di riserva gestito da FastAPI con CORS integrato per garantire il rilevamento della versione anche in caso di anomalie sul file statico.',
      'Resilienza Connessione APK: Riconciliazione automatica dello stato di rete all\'avvio per evitare che il controllo fallisca silenziosamente all\'avvio a freddo.',
      'Input Orario Flessibile (TimeInput): Consentita la cancellazione completa dei minuti (mostrando il segnaposto MM) senza forzare il ripristino prematuro a :00, con normalizzazione automatica a :00 in fase di salvataggio per Eventi e Countdown (desktop e mobile).',
      'Unificazione Intelligente Categorie: Se una categoria creata in Task viene assegnata o ricreata negli Eventi (o viceversa), il backend la promuove automaticamente a tipologia "Comune" (genre 3) assegnando il colore scelto.',
      'Recap Mensile Routine (Progresso Frazionario Y/X): Nel riepilogo mensile delle abitudini e routine (desktop e mobile), per le routine con target multiplo (es. 3 volte/giorno) i quadratini mostrano la frazione Y/X in ambra per i completamenti parziali, verde pieno per il target raggiunto e grigio per i giorni vuoti.',
      'Cadenze Non Giornaliere nel Recap Abitudini: Nel recap mensile tutti i giorni del mese rimangono visibili, distinguendo con grigio tenue i giorni non programmati e con grigio più evidente i giorni attivi non completati, oltre al verde per i completati e all\'ambra per i parziali.',
      'Pulizia Badge Recap (Rimozione "gg"): Rimosso il suffisso "gg" dal contatore di completamento nei riepiloghi mensili e annuali (es. "13/18" invece di "13/18 gg"), per una visualizzazione più compatta ed elegante.',
    ],
    fixes: [
      'Risolto il mancato rilevamento degli aggiornamenti su mobile APK dovuto al blocco delle richieste cross-origin da http://localhost verso il proxy Tailscale.',
      'Risolto il blocco nei modali Eventi e Countdown che impediva di cancellare lo zero dei minuti ripristinando forzatamente 00 durante la digitazione.',
      'Risolto l\'errore "Hai già questa categoria salvata" durante la creazione di una categoria con lo stesso nome tra Task ed Eventi.',
      'Corretto il conteggio dei giorni completati nel recap mensile routine, che considerava completati giorni in cui era stata registrata anche una sola ripetizione parziale su più richieste.',
      'Corretto il conteggio dei giorni attivi e la visualizzazione del recap mensile per le abitudini non giornaliere, che mostravano erroneamente tutti i giorni del mese come attivi.',
    ],
  },
  {
    id: 'v15.1.2',
    version: '15.1.2',
    date: 'Ottobre 2026',
    title: 'Ancoraggio Diario Mobile, Icone Ripristino & Ricerca Esplicita TMDB',
    isLatest: false,
    published: true,
    highlights: [
      'Ancoraggio Diario Serie TV Mobile: Garantito il posizionamento immediato a filo dell\'header della sezione "I prossimi da guardare" su smartphone reale tramite altezza minima viewport ed esecuzione asincrona calibrata.',
      'Controllo Esecuzione Ricerca Mobile: Nella ricerca approfondita la query non parte più in anticipo al tocco dei selettori (network, generi, stato); si avvia esclusivamente premendo Invio oppure toccando il tasto "Cerca su TMDB".',
      'Icona Freccia Ripristino Ricerca Mobile: Sostituiti i pulsanti testuali "Azzera" e le "X" nei modali di ricerca del catalogo e ricerca approfondita con l\'icona circolare RotateCcw coerente con la versione desktop.',
    ],
    improvements: [
      'Stato Locale Filtri Ricerca (draftFilters): Tutte le selezioni di piattaforma, categoria e ordinamento nel modale mobile rimangono in bozza locale senza ricaricare la pagina o forzare la vista risultati prima dell\'invio.',
      'Layout Diario Mobile: Assegnata altezza minima full-viewport (min-h-full) all\'area dal diario in giù per garantire il corretto offset di scorrimento su schermi lunghi (senza bloccarsi al footer).',
      'Ancoraggio Asincrono Blindato: Schedulazione tramite requestAnimationFrame e fallback timer per assicurare l\'ancoraggio anche con rendering ritardato di font o WebView Android.',
      'Cancellazione Rapida Testo: Inserito pulsante discreto interno alla barra di ricerca per svuotare il campo testo senza resettare gli altri filtri.',
    ],
    fixes: [
      'Risolto il passaggio anticipato alla schermata risultati durante la configurazione dei filtri di ricerca su mobile.',
      'Corretto l\'ancoraggio iniziale della vista Serie TV su mobile che mostrava lo storico delle puntate viste anziché "I prossimi da guardare".',
      'Allineati i tasti di reset dei filtri nei modali di ricerca mobile con la freccia tonda RotateCcw del modale desktop.',
    ],
  },
  {
    id: 'v15.1.1',
    version: '15.1.1',
    date: 'Ottobre 2026',
    title: 'Fix Database Tracking Serie TV & Robustezza Migrazioni',
    isLatest: false,
    published: true,
    highlights: [
      'Risolto errore 500 nell\'aggiunta di nuove serie TV: rimossa la colonna legacy NOT NULL orfana dalla tabella del database e allineato lo schema PostgreSQL di produzione sul NAS (TECH-006).',
    ],
    fixes: [
      'Risolto errore 500 (Internal Server Error) durante l\'aggiunta di serie alla propria libreria, causato da un vincolo di non-nullabilità su un campo dismesso della tabella user_series_tracking.',
      'Migliorata l\'idempotenza delle migrazioni Alembic per prevenire fallimenti su colonne o vincoli già presenti (b3c4d5e6f7a8) e creata migrazione c4d5e6f7a8b9.',
    ],
  },
  {
    id: 'v15.1.0',
    version: '15.1.0',
    date: 'Ottobre 2026',
    title: 'Sincronizzazione Bingers, Esperienza Mobile Serie TV Evoluta & Hub Amministrazione Spesa',
    isLatest: false,
    published: true,
    highlights: [
      'Sincronizzazione Bidirezionale Serie TV con Bingers (TRACKERS-014): Importazione ed esportazione completa di libreria, puntate viste, voti, recensioni e liste tematiche tra Vita e file CSV/ZIP di Bingers, con fetch automatico asincrono da TMDB e calibrazione trasparente della scala voti (1-5 vs 1-10).',
      'Esperienza Mobile Serie TV Evoluta: Nuova schermata centrale "Diario Puntate" con storico visioni naturale, navigazione swipe a 3 pagine circolari continue, modale statistiche nativo full-screen, catalogo a 4 aree tematiche con bordi di stato e supporto avanzato al rewatch.',
      'Aggiornamento Ottimistico & TrackerToast (TRACKERS-005): Latenza azzerata (0ms) in RAM e nella cache TanStack Query per spunta puntate, visualizzazioni rewatch e citazioni; eliminati gli alert bloccanti di sistema in favore del nuovo componente in-app TrackerToast.',
      'Notifiche & Bottom Sheet Mobile (NOTIF-001): Indicatore rosso pulsante sull\'header mobile e campanella nel footer del drawer per accedere al foglio notifiche touch-friendly con navigazione diretta alle recensioni senza salti visivi intermedi.',
      'Spesa, Marchi & Console SuperUser: Valutazione qualitativa dei brand [👍|👎] con note permanenti, tracciamento fisico brand_id nei lotti, campi numerici decimali universali (virgola e punto), Data Grid amministrativa e backup database compresso sul NAS.'
    ],
    features: [
      'Sincronizzazione Bingers: Upload drag & drop di singoli file CSV o archivi ZIP esportati da Bingers, fetch automatico TMDB per titoli non in catalogo ed esportazione a 1-click in archivio ZIP conforme allo standard.',
      'Notifiche Mobile & Navigazione Diretta: Bottom sheet touch-friendly con schede per notifiche e messaggi effimeri; apertura istantanea della specifica recensione o gruppo spesa con overlay di caricamento contestuale.',
      'Gestione Serie Abbandonate ("Drop") & Ripristino: Opzione touch su smartphone e pulsante ad effetto glass su desktop per escludere o ripristinare le serie, con bordo rosso di stato e collocazione in coda al catalogo.',
      'Diario Episodi & Navigazione Circolare: Slide centrale Diario con storico dal basso verso l\'alto, sezioni "I prossimi da guardare", "Da riprendere" e "Nuove serie" (escludendo gli speciali S00), e swipe continuo a 3 schermate.',
      'Statistiche Serie TV Full-Screen: Modale mobile a schermo intero con sezioni Panoramica (tempo totale, binge record, cimitero serie), Voti (istogramma e Hall of Fame), Abitudini di visione e riepilogo Rewatch.',
      'Catalogo Mobile & Ricerca Dedicata: 4 aree tematiche (In visione, In lista, In attesa, Completate) con pillole grigie sobrie, bordi di stato coordinati e ricerca avanzata filtrata in RAM.',
      'Liste Personali Serie TV Mobile: Card orizzontali con collage dinamico delle locandine, selezione multipla con long-press, ordinamento a due frecce e modale di creazione touch-friendly.',
      'Dettaglio Episodio & Recensioni: Vista episodio a tutto schermo con still backdrop HD, cassetto visioni multiple e schermata form ancorata a pieno schermo con altezza dinamica.',
      'Valutazione Brand & Sottomarche: Gradimento marchi a 1 tap [👍|👎], inserimento rapido catalogo con storico prezzi e creazione al volo di nuovi marchi/fornitori dalla Data Grid lotti.',
      'Backup & Restore Database su NAS: Salvataggio compresso (.json.gz) delle 40 tabelle dell\'applicazione con ripristino atomico protetto ed esportazione completa degli snapshot seed CSV.'
    ],
    improvements: [
      'Centralizzazione Architettura Notifiche (useNotificationsInbox): Hook unificato condiviso tra desktop e mobile per la gestione dello stato notifiche e il conteggio non letti, eliminando duplicazioni di codice.',
      'Aggiornamento Ottimistico Reattivo: Sincronizzazione immediata della cache TanStack Query per toggle puntata, conteggi rewatch e citazioni memorabili a 0ms prima della risposta server.',
      'Audit Notifiche & Feedback Leggero: Eliminazione sistematica di window.alert in favore del componente in-app TrackerToast discreto e auto-scomparente a 2.5s.',
      'RatingUtils & Media Voti Episodi: Centralizzazione del calcolo del voto medio personale e arrotondamento a mezze stelle, visualizzato con StarRating anche nella scheda stagioni desktop.',
      'Campi Decimali Universali (decimalUtils): Rimozione di input type="number" in favore di type="text inputMode="decimal" con parsing trasparente di virgola e punto su qualsiasi browser.',
      'Separazione Logica-UI & File Snelli: Scomposizione dei macro-componenti Trackers e Spesa in componenti visivi snelli (<300 righe) e custom hook dedicati nel rispetto del principio DRY.',
      'Z-Index & Back Handler Mobile: Calibrazione degli z-index e gestione prioritizzata del tasto fisico/gesture "Indietro" di Android per prevenire chiusure accidentali delle schermate.'
    ],
    fixes: [
      'Calibrazione Scala Voti Bingers: Moltiplicazione per 2 in import (1-5 stelle convertite in 1-10 su DB) e divisione per 2 in export, con aggiornamento retrocompatibile automatico.',
      'Tracciamento Brand nei Lotti Spesa: Aggiunta della colonna brand_id in inventory_batch per distinguere correttamente gli acquisti di articoli multi-marca.',
      'Stagioni Collassate di Default su Mobile: Corretto il comportamento del modale serie, mantenendo le stagioni chiuse all\'ingresso.',
      'Anti-Clipping Locandine Desktop: Ottimizzato il padding del catalogo desktop e l\'ordine z-index per evitare che l\'ingrandimento hover sulle locandine venga tagliato dal bordo.',
      'Precisione Quantità Spesa: Migrazione NUMERIC(12,3) applicata su database per preservare pesature al banco senza troncamenti.',
      'Stabilità Associazione Prodotti-Brand: Corretta la chiamata di aggiornamento del legame prodotto-brand nel backend, eliminando errori 500.',
      'Inizializzazione Sicura Sequenze DB: Risolti conflitti di chiave primaria e allineate le sequenze PostgreSQL all\'avvio del server backend.'
    ]
  },
  {
    id: 'v15.0.3',
    version: '15.0.3',
    date: 'Ottobre 2026',
    title: 'Allineamento Migrazioni Database Produzione (NAS) & Fix Login HTTP 500',
    isLatest: false,
    published: true,
    highlights: [
      'Risolto l\'errore HTTP 500 in fase di login sul NAS dovuto a colonne utente mancanti nel database PostgreSQL di produzione.',
      'Rese completamente idempotenti le migrazioni Alembic storiche e allineato il database di produzione alla versione HEAD.'
    ],
    fixes: [
      'Login & Auth (/auth/login): Ripristinata la corretta autenticazione degli utenti eliminando il fallimento della query users causato dal disallineamento dello schema PostgreSQL.',
      'Alembic Migrations Idempotency: Bonificate le migrazioni storiche con clausole IF NOT EXISTS e if_exists=True per prevenire fallimenti su database parzialmente migrati.',
      'Script alembic-prod.bat: Aggiornata la configurazione per puntare direttamente all\'IP del server NAS (192.168.11.20) dall\'ambiente di sviluppo host.'
    ]
  },
  {
    id: 'v15.0.2',
    version: '15.0.2',
    date: 'Ottobre 2026',
    title: 'Risoluzione 502 Bad Gateway NAS & Automated Docker Smoke Test',
    isLatest: false,
    published: true,
    highlights: [
      'Risolto il crash in avvio del Backend FastAPI (NameError date non definita nel modulo trackers) che impediva l\'avvio del container e causava l\'errore 502 Bad Gateway tramite Nginx.',
      'Aggiunto Smoke Test automatico in deploy_build_pc.ps1 per verificare tempestivamente l\'avvio corretto dei container backend.'
    ],
    fixes: [
      'Backend Crash Loop (Porta 8000 / 502 Bad Gateway): Corretto import mancante di date e abilitato __future__.annotations in backend/domains/trackers/service.py.',
      'Deploy Pipeline PC & NAS: Integrato test di avvio automatico del container backend in deploy_build_pc.ps1 e diagnostica immediata dello stato dei container in deploy_nas.sh.'
    ]
  },
  {
    id: 'v15.0.1',
    version: '15.0.1',
    date: 'Ottobre 2026',
    title: 'Fix Reverse Proxy Nginx & Crash AppShellLayout in Docker',
    isLatest: false,
    published: true,
    highlights: [
      'Risolto il crash TypeError al caricamento dell\'applicazione nei container Docker.',
      'Allineamento completo delle route nel reverse proxy Nginx per interazioni, social, trackers e feedback.'
    ],
    fixes: [
      'Reverse Proxy Nginx & Crash AppShellLayout (Docker): Aggiunte le route mancanti in nginx.conf e introdotta una guardia anti-fallback in apiService per prevenire risposte HTML su endpoint JSON.'
    ]
  },
  {
    id: 'v15.0.0',
    version: '15.0.0',
    date: 'Ottobre 2026',
    title: 'Modulo Serie TV (Trackers), Nuova Inbox Notifiche & Refactoring Architetturale',
    isLatest: false,
    published: true,
    highlights: [
      'Nuova Sezione Serie TV (Modulo Media): Gestione completa con sincronizzazione TMDB, liste personalizzate, statistiche e tracking episodi avanzato.',
      'Architettura Liste Multimediali: Creato database e backend per raggruppare film, serie e libri trasversalmente.',
      'Nuova Inbox Notifiche: Hub unificato per messaggi effimeri, richieste amicizia, notifiche di sistema e inviti ai gruppi spesa.',
      'Menzioni (@username) & Interazioni Social: Autocompletamento, commenti a thread e notifiche con deep-linking diretto alle recensioni degli amici.',
      'Zero "any" & Architettura Piuma: Bonifica rigorosa TypeScript Strict al 100% nel frontend e scomposizione modulare dei controller complessi.'
    ],
    features: [
      'Incrocio Liste Amici: Calcolo intersezione serie TV e film condivisi tra utenti per decidere cosa guardare insieme.',
      'Ricerca & Filtri Avanzati TMDB: Motore di ricerca globale con filtri dinamici (genere, piattaforme JustWatch, anno) e badge interattivi.',
      'Statistiche & Abitudini di Visione: Modale analitico con grafici su andamento temporale, ore/episodi visti, distribuzioni genere/piattaforma e rating profilato.',
      'Estrazione Casuale Serie TV: Strumento per estrarre casualmente una serie TV dalla propria lista o tra quelle da iniziare.',
      'Pattern Diario (Rewatch) & Tracking Stagioni: Supporto per visioni multiple degli episodi, calcolo automatico dello stato e date di trasmissione.',
      'Interazioni Social & Commenti Recensioni: Commenti a thread con privacy granulare, menzioni (@username) e invio di messaggi effimeri.',
      'Pannello Amministrazione Avanzato (SuperUser): Gestione utenti, reset password con generatore sicuro e diagnostica risorse collegate.',
      'Manutenzione DB, Configurazione & Telemetria: Monitoraggio latenza e storage upload, sincronizzazione sequenze PostgreSQL ed eliminazione account disattivati.',
      'Inserimento Rapido Scontrini (Admin): Interfaccia tabellare rapida per imputare scontrini multi-riga con autocompletamento predittivo.',
      'Catalogo A-Z & Gestione Multipla Spesa: Vista tabellare per inserimento rapido articoli con checkbox e selezione multipla per spostamento o cancellazione massiva.',
      'Refactoring Catalogo Prodotti: Introduzione della tabella ponte N:N shopping_product_brands per associare molteplici brand a un prodotto con note e gradimento.',
      'Controllo Aggiornamenti In-App (Mobile): Verifica automatica della versione sul server con avviso di aggiornamento e link per il download dell\'ultimo APK.'
    ],
    improvements: [
      'Bonifica Integrale TypeScript Strict: Eliminazione totale di ogni tipo any e cast espliciti in tutto il frontend.',
      'Scomposizione Architetturale Modulo Serie TV: Suddivisione dei macro-file (SeriesDetailModal, EpisodeDetailView, SeriesReviewTab) in componenti snelli e hook dedicati.',
      'Controller & Componenti Recensioni Modulari: Incapsulamento dello stato form con gestione isolata di commenti e menzioni.',
      'Standardizzazione Strutturale Cartelle: Riorganizzazione pulita in components/trackers, hooks/trackers, utils/ratingUtils e views/TVSeriesPage.',
      'Architettura DRY & Logica Mazzo di Carte: Centralizzazione della gestione liste, calcoli in RAM e catalogo veloce condiviso tra Desktop e Mobile.',
      'Componenti Riutilizzabili UI Spesa: Introdotti PortalDropdownMenu, SelectModalDialog e CustomSelect per unificare overlay e portali.',
      'Separazione Logica-Vista Admin: Isolati gli hook useAdminConfigLogic, useAdminMaintenanceLogic e useAdminReceiptQuickEntryLogic.',
      'Deep-Linking Notifiche & Design System: Le notifiche aprono direttamente il contesto corretto (commenti, gruppi spesa).',
      'Hall of Fame & Calcolo Medie Voti: Classifica basata sulla reale media ponderata delle visioni con arrotondamento automatico alle mezze stelle.'
    ],
    fixes: [
      'Calcolo e Scala Voti Serie TV & Episodi: Risolta la discrepanza tra base 10 e base 5 nelle medie voti e corretto il calcolo medie amici.',
      'Risoluzione Dati Episodi & Media: Risolto il fallback immagini e preservate citazioni e rating al ricaricamento.',
      'Gestione Amici & Avatar Catalogo: Corretta la query Outer Join per includere amici con serie in catalogo senza recensioni.',
      'Filtri di Stato & Piattaforme: Corretto il filtro "Visti" e aggiunto il tab "In Corso" con icona dedicata.',
      'UI Dettaglio Serie: Inserita scrollbar dedicata per la trama principale evitando overflow del cast.',
      'Interazioni & Commenti Recensioni: Risolto salvataggio commenti con ID utente corretto anche per note personali.',
      'Integrità Database & Relazioni: Corretto caricamento della relazione ShoppingProduct.product_brands e risolti vincoli su task.',
      'Sincronizzazione Offline & Gestione Errori: Risolto il loop di sincronizzazione offline su errori 4xx ed eliminati dati mock residui.'
    ]
  }
];