# Vita (ex Smart Agenda) - Regole e Istruzioni per Assistenti AI

Fare sempre riferimento a:
1. `AGENTS.md` per le regole operative complete e la gestione multi-chat.
2. `docs/VERSIONING_GUIDE.md` per la procedura standard di rilascio.
3. `docs/TRACKERS_STYLE_GUIDE.md` per lo standard stilistico e architetturale obbligatorio di tutti i moduli Trackers (Desktop & Mobile).

### Regola Rapida di Versioning & Multi-Chat
1. Controlla lo stato in `frontend/src/data/changelogs/v<MAJOR>.ts` (e aggregato in `frontend/src/data/changelogData.ts`, rileggi SEMPRE su disco, mai fidarsi della memoria chat):
   - Se `published: false`: accumula le novità nella bozza in cima. Se le nuove modifiche cambiano la natura dell'aggiornamento (es. da soli bug fix a nuove funzionalità o sottosezioni), **promuovi la bozza corrente** al livello SemVer corretto (es. da PATCH `15.1.6` a MINOR `15.2.0`) aggiornando `package.json` e changelog.
   - Se `published: true`: incrementa `"version": "X.Y.Z"` in `frontend/package.json` seguendo le regole SemVer:
     - **PATCH**: fix bug, ritocchi UI.
     - **MINOR**: nuove funzioni in sezioni esistenti.
     - **MAJOR**: intere nuove MACRO-SEZIONI (es. Media, Shopping). Se cambia la Major, crea `v<NUOVA_MAJOR>.ts` e importalo in `changelogData.ts`.
     Aggiungi poi la nuova voce con `published: false` in cima al file `frontend/src/data/changelogs/v<MAJOR>.ts`.
2. Esegui sempre `npm run build` (che esegue in automatico `node scripts/checkSync.js`) per verificare integrità rotte Nginx, allineamento versioni e assenza di errori TypeScript.
3. Gli script `build_all.ps1`, `build_apk.ps1` e `deploy_build_pc.ps1` finalizzano e pubblicano automaticamente la versione (`published: true`).
4. **Trigger "fine"**: Quando l'utente scrive "fine", eseguire automaticamente il protocollo di chiusura:
   - Spostare i task completati in `docs/BACKLOG_ARCHIVE.md` e mantenere i futuri in `docs/BACKLOG.md`.
   - Aggiornare il Changelog con le novità della sessione.
   - **Check & Riassunto Changelog**: eseguire subito un check della voce bozza corrente (`published: false`), accorpando e sintetizzando le voci correlate per evitare elenchi troppo lunghi, dispersivi o prolissi.
   - Aggiornare `"notes"` in `frontend/public/version.json` con un brevissimo riassunto (1 frase compatta) delle novità della versione corrente per il popup di aggiornamento all'apertura dell'app; **solo nelle note di rilascio (`version.json`)** eventuali bug fix non vanno dettagliati: scrivere unicamente `"bug fix"` se la versione contiene solo correzioni, oppure riassumere le novità aggiungendo `"e bug fix"` se ci sono anche nuove funzionalità (lasciando invece le descrizioni dettagliate nel changelog).
   - Eseguire `npm run build` e fornire il report finale.

### Regole di Sviluppo (Sintesi)
- **NO Mock Data**: Evita dati mock (hardcoded nel frontend). Usa stati vuoti o procedi subito con l'integrazione backend.
- **DB, Alembic, Idempotenza & Compatibilità All'Indietro**:
  - **Compatibilità con la versione precedente (Expand / Contract)**: ogni migrazione deve essere compatibile con il backend della versione precedente (solo aggiunte retrocompatibili; eventuali rimozioni o rinomine di colonne/tabelle vanno divise obbligatoriamente in due passi separati su versioni diverse).
  - Tutte le migrazioni devono essere difensive e idempotenti (`if_exists=True` su drop index/table, `IF NOT EXISTS` su creazioni). Rimuovere `drop_table` accidentali generate da autogenerate.
  - Verifica sempre su test (`alembic-test.bat`); in produzione (Proxmox) le migrazioni le applica il container al deploy (non usare `alembic-prod.bat` sul vecchio QNAP dismesso).
- **Segreti, Piani & Flusso Git su `main` (Senza Worktree)**: mai scrivere password/segreti in chiaro nelle risposte o in `docs/` (usare `***`); salvare sempre tutti i piani e documenti nel progetto sotto `docs/plans/` (non solo nella cartella interna dell'agente); lavorare **sempre e solo nella cartella principale su `main`** (niente `git worktree`): prima di iniziare una nuova versione chiedere all'utente di fare un commit di partenza, durante il lavoro l'utente non lancia build, e a fine lavori con test verdi scrivere **`"PRONTO PER LA BUILD"`** con l'elenco dei file da committare e il messaggio suggerito (i commit li fa sempre l'utente da VS Code).
- **Architettura "Mazzo di Carte Leggero" & Frontend-First**:
  - I cataloghi e le liste generali in RAM contengono **solo dati `1:1` di riepilogo per entità** (mai array `1:N` che crescono nel tempo come episodi, sessioni o lotti; mai testi lunghi `overview`; `credits_summary` ridotto ai soli campi usati dai filtri). Filtri, ordinamenti e ricerche sul riepilogo avvengono tutti in React/RAM a 0ms.
  - Allegati e file: **esclusivamente URL testuali**, mai blob o binari nel database.
  - Memoria: dati caldi in RAM, dati storici/freddi caricati su richiesta (Lazy Loading).
  - **Mobile UI & Selettori Centrali**: Su mobile vietati i dropdown/popover inline; usare sempre un piccolo modale centrato a finestra (`SelectModalDialog` / `MobileModalSelect`) con backdrop scuro, righe touch-friendly e chiusura automatica al tap.
  - **Aggiornamento Ottimistico (0ms Latency & Optimistic UI)**: Tasti e toggle frequenti (spunte visto/completato, contatori, citazioni, rating, preferiti) devono aggiornare la UI e la cache TanStack Query istantaneamente in RAM (`onMutate`) a 0ms, con rollback automatico in `onError` e invalidazione silenziosa in `onSettled` (**eccezione**: l'invalidazione in `onSettled` **NON si applica** alle mutazioni con risposte canoniche `0 GET` — es. spunte episodi Serie TV — dove il server restituisce già i dati aggiornati applicati in `onSuccess`). Mai attendere la risposta di rete per mostrare il feedback visivo e mai usare `alert()` nativi.
  - **Caricamento Batch (Zero N+1 & Scalabilità su Librerie Grandi)**: Ogni endpoint di elenco, idratazione, aggregazione o import/export deve eseguire un numero costante di query SQL (`O(1)`). Vietate query o lazy-load ORM dentro cicli `for` e cascate inverse `lazy="selectin"` sui modelli: raccogliere gli ID, caricare in blocco (`IN (...)`, `joinedload`/`selectinload` mirati, `GROUP BY`) e assemblare via `dict` in RAM.
  - **Principi di Scalabilità per Grandi Volumi & Storici**:
    - *Obbligatori per tutti*: catalogo `1:1` snello (le soglie in KB sono segnali da misurare, non requisiti rigidi) + **paginazione a cursore lato server** su tutto ciò che cresce nel tempo (diari, storici, timeline, feed, archivi: mai `OFFSET`, confini giorno `Europe/Rome` calcolati in Python, sola 1ª pagina in IndexedDB, `resetQueries` sulle azioni di massa), GZip attivo, `staleTime` ≥15 min con `refetchOnWindowFocus: false` ed esclusione query volatili da `shouldPersistQuery`.
    - *Quando serve*: dettaglio on-demand con chiave separata `['<dominio>', '<entità>-detail', id]` (quando la scheda ha dati pesanti); persistenza offline 7gg con limite LRU e avviso `!data && (isError || fetchStatus === 'paused')` (quando la scheda deve essere consultabile offline); risposte canoniche `0 GET` (quando le mutazioni sono frequenti); coda FIFO per singola entità (solo quando sono probabili azioni rapide ripetute sulla stessa entità).
  - **Campi Decimali Universali (Virgola & Punto)**: In qualsiasi input con decimali (prezzi, quantità, pesi) su Web e Mobile, vietato l'uso di `<input type="number">` (che blocca il tasto punto nei browser in italiano). Usare sempre `type="text" inputMode="decimal"` con `@/utils/decimalUtils` (`sanitizeDecimalString` e `parseDecimalValue`), accettando sempre sia `,` che `.`.
- **Standard Qualità Codice (TypeScript Strict & Clean)**:
  - **Zero any**: vietato l'uso di `any`; tipizzare sempre con `interface`/`type` espliciti.
  - **DRY & Modularità**: estrarre logiche ripetute in utils o custom hooks; spezzare i file lunghi separando UI (JSX) e logica/stato.
  - **File Snelli & Monitoraggio Dimensioni**: se un file creato/modificato diventa troppo grande (> 300-400 righe o troppe responsabilità), segnalare subito il problema nel messaggio successivo all'utente e intervenire per spezzarlo/ridurlo estraendo sotto-componenti, custom hooks o helper.
- **Comunicazione**: spiegazioni chiare, semplici e passo-passo senza tecnicismi superflui; codice sempre completo e rifinito.

