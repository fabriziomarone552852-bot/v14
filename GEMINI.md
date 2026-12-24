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
  - **Zero Superuser in Alembic**: il backend e le migrazioni girano con ruoli PostgreSQL non-superuser (`vita_test` su `test-smart`, `vita_app` su `family-smart`); vietate in Alembic istruzioni che richiedono superuser (es. `CREATE EXTENSION`, `ALTER SYSTEM`).
  - Verifica sempre su test (`alembic-test.bat`); in produzione (Proxmox) le migrazioni le applica il container al deploy (non usare `alembic-prod.bat` sul vecchio QNAP dismesso).
- **Segreti, Piani & Flusso Git su `main` (Senza Worktree)**:
  - **Zero segreti nei file tracciati da Git**: mai scrivere password, token o chiavi in file tracciati da Git (solo in `.env` ignorati da `.gitignore` o in `/opt/vita/.env` sul server; nei file tracciati usare solo `${NOME_VARIABILE}` e valori finti in `.env.example`); mai scrivere password/segreti in chiaro nelle risposte o in `docs/` (usare `***`). Dopo la rotazione eseguita con `0` Time Capsules (`scripts/rotate_secret_key_proxmox.py`), **`SECRET_KEY` non si cambia più** senza ricifrare prima le Time Capsules; quando si ricrea il backend per modifiche a `/opt/vita/.env`, ricreare sempre **`backend` E `frontend`** (`up -d --force-recreate backend frontend`) per evitare IP obsoleti in Nginx.
  - **Scansione segreti pre-build obbligatoria**: eseguire sempre la scansione dei segreti (`python scripts/scan_secrets.py --all-tracked`, oltre al controllo pre-commit `.githooks/pre-commit` / `.gitleaks.toml`) **prima** di ogni `"PRONTO PER LA BUILD"`.
  - Salvare sempre tutti i piani e documenti nel progetto sotto `docs/plans/` (non solo nella cartella interna dell'agente); lavorare **sempre e solo nella cartella principale su `main`** (niente `git worktree`): prima di iniziare una nuova versione chiedere all'utente di fare un commit di partenza, durante il lavoro l'utente non lancia build, e a fine lavori con test verdi e scansione segreti pulita scrivere **`"PRONTO PER LA BUILD"`** con l'elenco dei file da committare e il messaggio suggerito (i commit li fa sempre l'utente da VS Code).
  - **Script sui dati post-deploy (`"DOPO IL DEPLOY — PASSI OBBLIGATORI"`)**: il deploy installa il codice e applica Alembic ma **non esegue da solo gli script sui dati** (pulizie, backfill, ricalcoli). Quando una versione ne richiede, `"PRONTO PER LA BUILD"` deve includere una sezione ben visibile **`"DOPO IL DEPLOY — PASSI OBBLIGATORI"`** con i comandi esatti da PuTTY (percorsi reali nel container `/app/...`, zero password in CLI), cosa devono stampare e, in chiusura, uno script di verifica in sola lettura che confermi con `"TUTTO OK"` che tutto è stato eseguito.
- **Architettura "Mazzo di Carte Leggero" & Frontend-First**:
  - I cataloghi e le liste generali in RAM contengono **solo dati `1:1` di riepilogo per entità** (mai array `1:N` che crescono nel tempo come episodi, sessioni o lotti; mai testi lunghi `overview`; `credits_summary` ridotto ai soli campi usati dai filtri). Filtri, ordinamenti e ricerche sul riepilogo avvengono tutti in React/RAM a 0ms.
  - Allegati e file: **esclusivamente URL testuali**, mai blob o binari nel database.
  - Memoria: dati caldi in RAM, dati storici/freddi caricati su richiesta (Lazy Loading).
  - **Mobile UI & Selettori Centrali**: Su mobile vietati i dropdown/popover inline; usare sempre un piccolo modale centrato a finestra (`SelectModalDialog` / `MobileModalSelect`) con backdrop scuro, righe touch-friendly e chiusura automatica al tap.
  - **Aggiornamento Ottimistico (0ms Latency & Optimistic UI)**: Tasti e toggle frequenti (spunte visto/completato, contatori, citazioni, rating, preferiti) devono aggiornare la UI e la cache TanStack Query istantaneamente in RAM (`onMutate`) a 0ms, con rollback automatico in `onError` e invalidazione silenziosa in `onSettled` (**eccezione**: l'invalidazione in `onSettled` **NON si applica** alle mutazioni con risposte canoniche `0 GET` — es. spunte episodi Serie TV — dove il server restituisce già i dati aggiornati applicati in `onSuccess`). Mai attendere la risposta di rete per mostrare il feedback visivo e mai usare `alert()` nativi.
  - **Caricamento Batch (Zero N+1 & Scalabilità su Librerie Grandi)**: Ogni endpoint di elenco, idratazione, aggregazione o import/export deve eseguire un numero costante di query SQL (`O(1)`). Vietate query o lazy-load ORM dentro cicli `for` e cascate inverse `lazy="selectin"` sui modelli: raccogliere gli ID, caricare in blocco (`IN (...)`, `joinedload`/`selectinload` mirati, `GROUP BY`) e assemblare via `dict` in RAM.
  - **Principi di Scalabilità a 3 Livelli per Grandi Volumi & Trackers** (sempre con GZip attivo, `staleTime` ≥15 min, `refetchOnWindowFocus: false` ed esclusione query volatili da `shouldPersistQuery`):
    - *Livello 1 — Base (obbligatorio per tutti i tracker)*: catalogo `1:1` leggero + dettaglio on-demand su chiave separata `['<dominio>', '<entità>-detail', id]` (con `gcTime` 7gg + LRU e avviso `!data && (isError || fetchStatus === 'paused')` se serve offline) + **storici/diari/feed paginati a cursore lato server** (mai `OFFSET`, confini giorno `Europe/Rome` calcolati in Python, sola 1ª pagina in IndexedDB, `resetQueries` sulle azioni di massa).
    - *Livello 2 — Azioni rapide (quando ci sono azioni frequenti e ripetute sullo stesso titolo)*: aggiornamento ottimistico `0ms`, risposte canoniche `0 GET` e coda FIFO per singola entità.
    - *Livello 3 — Conti pre-calcolati (`SOLO` quando lo stato di un titolo richiede di contare migliaia di elementi figli che cambiano anche da fonti esterne, es. episodi Serie TV da TMDB; **MAI introdurre senza misure reali che lo giustifichino**)*: tabella di progresso con soli dati indipendenti dalla data, trigger di dirty marking minimali con interruttore d'emergenza, modalità `shadow`/`table` (con fallback anti-500)/`legacy`, controllo notturno e riquadro Admin (rif. `v15.9.11`, `docs/plans/v15_9_11_user_series_progress_plan.md`).
    - *Esempi*: Serie TV = `1+2+3`; Film = `1 (+2 per la spunta)`; Libri = `1+2`; Videogiochi = `1 (+2)`; Manga/Fumetti = `1+2` (da valutare `3` solo con misure reali se i capitoli arrivano da API esterne).
  - **Campi Decimali Universali (Virgola & Punto)**: In qualsiasi input con decimali (prezzi, quantità, pesi) su Web e Mobile, vietato l'uso di `<input type="number">` (che blocca il tasto punto nei browser in italiano). Usare sempre `type="text" inputMode="decimal"` con `@/utils/decimalUtils` (`sanitizeDecimalString` e `parseDecimalValue`), accettando sempre sia `,` che `.`.
- **Standard Qualità Codice (TypeScript Strict & Clean)**:
  - **Zero any**: vietato l'uso di `any`; tipizzare sempre con `interface`/`type` espliciti.
  - **DRY & Modularità**: estrarre logiche ripetute in utils o custom hooks; spezzare i file lunghi separando UI (JSX) e logica/stato.
  - **File Snelli & Monitoraggio Dimensioni**: se un file creato/modificato diventa troppo grande (> 300-400 righe o troppe responsabilità), segnalare subito il problema nel messaggio successivo all'utente e intervenire per spezzarlo/ridurlo estraendo sotto-componenti, custom hooks o helper.
- **Comunicazione**: spiegazioni chiare, semplici e passo-passo senza tecnicismi superflui; codice sempre completo e rifinito.

