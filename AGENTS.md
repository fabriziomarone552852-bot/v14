# Vita (ex Smart Agenda) - Regole per Agenti AI e Sviluppatori

Questo file definisce le istruzioni e le convenzioni operative obbligatorie per qualsiasi assistente AI o sviluppatore che lavora su questa codebase.

---

## 📌 1. Regola di Versioning, Changelog & Multi-Chat Workflow

Ogni volta che vengono apportate modifiche, nuove funzionalità o bug fix rilevanti:

### A. Controllo dello Stato di Pubblicazione (`published`)
Il changelog è suddiviso per Major version all'interno della cartella `frontend/src/data/changelogs/v<MAJOR>.ts` (es. `v15.ts`, `v14.ts`), aggregate centralmente da `frontend/src/data/changelogData.ts`.
L'assistente deve controllare la prima voce in cima alla major corrente in `frontend/src/data/changelogs/v<MAJOR>.ts`.
> ⚠️ **Controllo Live su Disco Obbligatorio**: Prima di modificare `package.json` o il file del changelog, l'assistente deve **rileggere TASSATIVAMENTE il file reale su disco** (`view_file`). Non fidarsi MAI della memoria pregressa della conversazione, poiché l'utente potrebbe aver eseguito uno script di build o deploy (`deploy_build_pc.ps1` o `build_apk.ps1`) che ha marcato la versione come pubblicata (`published: true`).

1. **Se `published: false` (Versione ancora in sviluppo / non ancora rilasciata)**:
   - **Di norma NON creare un nuovo blocco di versione**: unisci/aggiungi semplicemente i nuovi punti salienti (`highlights`, `features`, `improvements`, `fixes`) all'interno della voce draft esistente in cima a `frontend/src/data/changelogs/v<MAJOR>.ts`. Questo permette a più chat o sessioni contemporanee di accumulare modifiche nella stessa versione senza frammentare i numeri.
   - 🌟 **Regola di Promozione della Bozza (Upgrade di Livello)**:
     L'assistente deve valutare attentamente se le novità introdotte nella sessione corrente richiedono un livello SemVer superiore rispetto a quello attuale della bozza:
     - **Da PATCH a MINOR**: se la bozza corrente era nata come Patch (es. `15.1.6`) ma vengono aggiunte nuove funzionalità, nuove viste secondarie o sottosezioni rilevanti (es. il modulo Film nei Tracker), l'assistente **DEVE PROMUOVERE** la bozza a MINOR (es. `15.2.0`), aggiornando `"version"` in `package.json` e `id`/`version` nella bozza del changelog.
     - **Da PATCH/MINOR a MAJOR**: se vengono introdotte intere macro-sezioni portanti o grandi riscritture architetturali, l'assistente promuove la bozza a MAJOR (es. `16.0.0`).
     - **Stabilità una volta promossa**: una volta che la bozza ha raggiunto il livello corretto (es. `15.2.0`), successive chat o interventi che aggiungono altre funzionalità manterranno quel numero (rimane `15.2.0`) senza ulteriori incrementi fino alla pubblicazione effettiva (`published: true`).


2. **Se `published: true` (L'ultima versione è già stata rilasciata/pubblicata)**:
   - Determina l'incremento di versione (`MAJOR.MINOR.PATCH`):
     - **PATCH** (`15.1.X`): Correzioni di bug, fix di layout (UI/UX), piccoli aggiustamenti e refactoring minori invisibili all'utente.
     - **MINOR** (`15.X.0`): Nuove funzionalità aggiunte a *sezioni già esistenti*, nuovi componenti, nuove viste secondarie o aggiunte importanti ma retrocompatibili all'interno di moduli attuali.
     - **MAJOR** (`X.0.0`): **Intere nuove MACRO-SEZIONI o moduli portanti** (es. l'aggiunta del modulo Shopping, della sezione Media/Serie TV, ecc. definiti come "Passo Fondamentale" nel Backlog), grandi riscritture architetturali o breaking changes. Se si introduce un intero nuovo dominio nell'app, è SEMPRE Major.
   - Aggiorna `"version": "X.Y.Z"` in `frontend/package.json`.
   - Se l'incremento è PATCH o MINOR, inserisci la nuova voce con `published: false` in cima a `frontend/src/data/changelogs/v<MAJOR>.ts`.
   - Se l'incremento è MAJOR (es. v16.0.0), crea il nuovo file `frontend/src/data/changelogs/v<NUOVA_MAJOR>.ts`, esporta `CHANGELOG_V<NUOVA_MAJOR>` e importalo in cima a `frontend/src/data/changelogData.ts`.
   - Struttura della nuova voce:
   ```typescript
   {
     id: 'vX.Y.Z',
     version: 'X.Y.Z',
     date: 'Mese Anno', // es. 'Settembre 2026'
     title: 'Titolo sintetico dell\'aggiornamento',
     isLatest: true,
     published: false, // Diventerà true in automatico al momento di build APK / deploy
     highlights: [
       'Punto saliente 1...',
     ],
     features: [
       'Nuova funzionalità...',
     ],
     improvements: [
       'Miglioramento...',
     ],
     fixes: [
       'Correzione bug...',
     ],
   }
   ```

### B. Verifica Compilazione
- Eseguire sempre `npm run build` dentro `frontend/` per verificare che non ci siano errori TypeScript prima di concludere.

---

## 🚀 2. Finalizzazione e Pubblicazione Automatica
- **Quando si esegue `.\build_all.ps1`, `.\build_apk.ps1` o `.\deploy_build_pc.ps1`**:
  - Gli script rilevano automaticamente se la versione corrente ha `published: false` e la contrassegnano automaticamente come **`published: true`**.
  - `build_all.ps1` unifica in un solo comando la build dei container per il NAS e dell'APK Android, allineando sia `version` sia `apkVersion` in `version.json`.
  - Da quel momento, le successive modifiche in qualsiasi chat apriranno un nuovo ciclo di versione (`published: false`).

Per la guida completa e dettagliata, fare riferimento a [`docs/VERSIONING_GUIDE.md`](file:///c:/Users/Fabrizio/Desktop/app/smart/v14/docs/VERSIONING_GUIDE.md).

---

## 🏁 3. Protocollo di Chiusura Sessione (Trigger Parola Chiave "fine")

Quando l'utente scrive **"fine"** (o frasi equivalenti come *"abbiamo finito"*, *"concludi sessione"*, *"chiudi"*), l'assistente AI deve eseguire **automaticamente e senza eccezioni** le seguenti azioni preimpostate:

1. **📋 Sincronizzazione & Aggiornamento Backlog ([`docs/BACKLOG.md`](file:///c:/Users/Fabrizio/Desktop/app/smart/v14/docs/BACKLOG.md) e [`docs/BACKLOG_ARCHIVE.md`](file:///c:/Users/Fabrizio/Desktop/app/smart/v14/docs/BACKLOG_ARCHIVE.md))**:
   - Controllare le modifiche e le decisioni prese durante la sessione.
   - Segnare come 🟢 **Completato** tutte le voci e gli ID completati nella tabella riassuntiva.
   - **IMPORTANTE**: Spostare le descrizioni estese di tutti i task completati in `docs/BACKLOG_ARCHIVE.md`, mantenendo nel `BACKLOG.md` principale solo i progetti in corso o futuri per preservarne la leggibilità.
   - Inserire o aggiornare eventuali nuove funzionalità, idee o note emerse nella discussione nel `BACKLOG.md`.

2. **📝 Aggiornamento, Check & Sintesi del Changelog ([`frontend/src/data/changelogs/v<MAJOR>.ts`](file:///c:/Users/Fabrizio/Desktop/app/smart/v14/frontend/src/data/changelogs/v<MAJOR>.ts))**:
   - Se ci sono state modifiche al codice o alle funzionalità, applicare la regola di versioning (Sezione 1):
     - Se `published: false`: integrare i nuovi elementi all'interno della voce bozza in cima.
     - Se `published: true`: incrementare la versione in `package.json` e creare la nuova voce bozza con `published: false`.
   - **🔍 Check di Sintesi e Accorpamento Obbligatorio (Anti-Prolissità)**:
     - Subito dopo l'inserimento, l'assistente deve **rileggere l'intera voce bozza corrente**.
     - Se il numero di punti in `highlights`, `improvements` o `fixes` sta crescendo eccessivamente o include micro-interventi correlati/ripetitivi, l'assistente deve **accorparli e riassumerli in punti chiari, compatti e significativi**.
     - Eliminare dettagli tecnici ridondanti, unire modifiche affini (es. più ritocchi alla stessa schermata raggruppati in una sola voce) e mantenere il changelog pulito, leggibile e orientato al valore reale per l'utente, evitando categoricamente elenchi dispersivi o troppo prolissi.

3. **📲 Aggiornamento Note Popup Avvio ([`frontend/public/version.json`](file:///c:/Users/Fabrizio/Desktop/app/smart/v14/frontend/public/version.json))**:
   - Aggiornare il campo `"notes"` di `frontend/public/version.json` con un **brevissimo riassunto discorsivo** (1 frase compatta, orientata all'utente) delle novità della versione corrente in cima al changelog, così che compaia nel riquadro *"Note di rilascio"* del popup di aggiornamento all'apertura dell'app Android (`AppUpdateModal`).
   - **Regola Bug Fix nelle Note di Rilascio**: **Solo nel campo `"notes"` di `version.json`** (mantenendo invece la descrizione dettagliata nel changelog `frontend/src/data/changelogs/v<MAJOR>.ts`), eventuali bug fix vanno segnalati semplicemente senza elencare i dettagli delle singole correzioni: se la versione contiene **solo** bug fix scrivere unicamente **`"bug fix"`**; se include **anche** nuove funzionalità o miglioramenti, riassumere le novità e aggiungere semplicemente **`"e bug fix"`** in coda.

4. **🧪 Verifica Compilazione & Type-Check**:
   - Eseguire `npm run build` all'interno di `frontend/` per verificare che non vi siano errori di compilazione TypeScript o problemi di bundling.

5. **📊 Report Finale di Chiusura per l'Utente**:
   - Fornire un riassunto finale conciso che elenca:
     - Le modifiche registrate nel Backlog.
     - Le voci aggiunte al Changelog e la sintesi salvata in `version.json`.
     - L'esito del controllo di compilazione.

---

## 🔔 4. Regola Generale sulle Notifiche
- **Tutte le notifiche generate dal sistema** (es. inviti ai gruppi spesa, alert di sistema, richieste di amicizia) devono essere **sempre considerate permanenti e storicizzate** di default. Non devono autodistruggersi (logica "Burn After Reading" / `EPHEMERAL_MSG`) una volta aperte o lette, a meno che l'utente non lo richieda esplicitamente per uno specifico tipo.
- Fanno eccezione solo i "Messaggi Effimeri" veri e propri, che hanno una logica di autodistruzione immediata (`TTL=0`) predefinita.
- Le notifiche nella sidebar (Notifiche regolari) devono essere sempre mostrate in **ordine cronologico decrescente** (dalla più recente in alto alla più remota in basso).

---

## 🛠️ 5. Regole di Sviluppo: Mock Data & Migrazioni Database
1. **Nessun Dato Mock**: Evitare categoricamente l'utilizzo di dati mock (dati finti codificati nel frontend), in quanto complicano l'integrazione e il mantenimento. Utilizzare piuttosto dati/stati vuoti (es. liste vuote, stati di caricamento temporanei) o procedere il prima possibile con il collegamento reale alle API del backend.
2. **Migrazioni Alembic, Idempotenza, Compatibilità All'Indietro & Doppio Ambiente (Test vs Produzione Proxmox)**:
   - **Compatibilità Obbligatoria con la Versione Precedente (Expand / Contract)**: Ogni migrazione Alembic deve essere **sempre compatibile con il backend della versione precedente** (così un eventuale rollback all'immagine backend precedente continua a funzionare senza blocchi sul database già migrato):
     - Sono consentite **solo modifiche additive e retrocompatibili** (`CREATE TABLE`, `CREATE INDEX`, `ADD COLUMN` nullable o con `SERVER DEFAULT`).
     - Eventuali **rimozioni o rinomine** di colonne/tabelle (`DROP COLUMN`, `RENAME`, cambio tipo incompatibile) devono avvenire **obbligatoriamente in due passi separati su versioni diverse** (Versione N: aggiunta nuova colonna/tabella + codice che smette di dipendere dalla vecchia; Versione N+1 successiva: rimozione fisica).
   - **Idempotenza Assoluta e Sicurezza DDL**: Le migrazioni Alembic non devono MAI fallire su database che contengono già strutture parziali o indici preesistenti:
     - Su ogni `op.drop_index(...)` o `op.drop_table(...)`, specificare TASSATIVAMENTE `if_exists=True`.
     - Nelle istruzioni SQL o create dirette, utilizzare sempre clausole difensive (`CREATE TABLE IF NOT EXISTS`, `CREATE INDEX IF NOT EXISTS`).
     - Ispezionare SEMPRE il file generato da `--autogenerate` prima di confermarlo: rimuovere categoricamente qualsiasi `drop_table` o `drop_column` accidentale generato da modelli non ancora registrati in memoria nei metadati.
   - **Divieto di Istruzioni Superuser nelle Migrazioni Alembic (Minimo Privilegio `vita_app` / `vita_test`)**:
     - Sia in test (`vita_test` su `test-smart`) sia in produzione (`vita_app` su `family-smart`), il backend e Alembic girano con ruoli PostgreSQL **NON superuser** (`NOSUPERUSER NOCREATEDB NOCREATEROLE NOINHERIT`), proprietari dei soli oggetti nello schema `public` del rispettivo database.
     - Nessuna migrazione Alembic può quindi contenere istruzioni riservate ai superuser (es. `CREATE EXTENSION`, `ALTER SYSTEM`, `COPY ... PROGRAM`, creazione di ruoli o linguaggi untrusted). Se in futuro servisse una nuova estensione PostgreSQL, andrà installata una tantum dall'amministratore `"PostGre"` fuori da Alembic e documentata nei passi pre-deploy.
   - **Verifica Ambiente Test & Produzione Proxmox**:
     - Usare `alembic-test.bat` per generare e testare le migrazioni sull'ambiente di test (`test-smart`).
     - In produzione (Proxmox), le migrazioni vengono applicate esclusivamente dal container backend in fase di deploy (`deploy_proxmox.sh` / entrypoint container): non lanciare mai migrazioni verso il vecchio NAS QNAP dismesso (`alembic-prod.bat`).
   - **Sicurezza Segreti, Piani & Flusso Git su `main` (Senza Worktree)**:
     - **Zero Segreti nei File Tracciati da Git**: **mai scrivere password, token, chiavi API o chiavi private in file tracciati da Git** (né in `docker-compose*.yml`, script `.sh`/`.ps1`/`.bat`, `alembic*.ini`, codice o `docs/`). I segreti reali vanno **esclusivamente** in file `.env` locali ignorati da `.gitignore` oppure in `/opt/vita/.env` (`chmod 600`) sul server; nei file tracciati usare **solo `${NOME_VARIABILE}`** e valori finti (`CHANGE_ME_...`) in `.env.example`.
     - **Immutabilità di `SECRET_KEY` Post-Rotazione (Time Capsules)**: dopo la rotazione una-tantum eseguita con `0` Time Capsules nel database (`scripts/rotate_secret_key_proxmox.py`), **`SECRET_KEY` non va più modificata** senza uno script transazionale dedicato di ricifratura (`MultiFernet` vecchia → nuova chiave) di tutte le righe `enc:v1:` in `public.time_capsules`. Ogni volta che si ricrea `vita_backend` sul server per aggiornare `/opt/vita/.env`, ricreare sempre **sia `backend` sia `frontend`** (`docker compose -f docker-compose.proxmox.yml up -d --force-recreate backend frontend`) così Nginx aggiorna l'IP interno del backend.
     - **Mai scrivere password o segreti in chiaro** nelle risposte in chat, nei report/artefatti o nei file in `docs/` (usare sempre `***`).
     - **Scansione Obbligatoria dei Segreti prima di ogni `"PRONTO PER LA BUILD"`**: prima di scrivere `"PRONTO PER LA BUILD"`, l'assistente deve eseguire obbligatoriamente la scansione dei segreti sui file del repository (`python scripts/scan_secrets.py --all-tracked`, affiancata dal controllo pre-commit `.githooks/pre-commit` / `.gitleaks.toml`) e verificare che restituisca `0` segreti.
     - **Piani e documenti sempre nel progetto**: salvare sempre tutti i piani progettuali e i documenti di analisi all'interno della cartella del progetto in `docs/plans/` (mai lasciarli solo nella cartella interna dell'assistente).
     - **Lavoro sempre nella cartella principale su `main` (niente `git worktree`)**:
       - Si lavora sempre e solo nella cartella principale (`c:\Users\Fabrizio\Desktop\app\smart\v14`), sul branch `main`.
       - Prima di iniziare una nuova versione, l'assistente chiede all'utente di fare un **commit di partenza** (così da poter sempre tornare indietro in sicurezza).
       - Mentre l'assistente lavora a una versione, l'utente non lancia build; quando l'assistente ha finito e tutti i test sono verdi, scrive esplicitamente **`"PRONTO PER LA BUILD"`** con l'elenco completo dei file da committare e il messaggio di commit suggerito.
       - **Regola Obbligatoria Script sui Dati Post-Deploy (`"DOPO IL DEPLOY — PASSI OBBLIGATORI"`)**: il deploy (`deploy_proxmox.sh`) installa il nuovo codice ed esegue le migrazioni schema di Alembic, ma **non esegue da solo gli script sui dati** (pulizie, backfill, ricalcoli, bonifiche). Quando una versione richiede script sui dati dopo il deploy, il messaggio **`"PRONTO PER LA BUILD"`** deve contenere una sezione ben visibile intitolata **`"DOPO IL DEPLOY — PASSI OBBLIGATORI"`** con:
         1. I **comandi esatti pronti da incollare in PuTTY** (verificando che eventuali file richiesti siano presenti nell'immagine Docker con il percorso esatto `/app/...` e senza mai esporre password negli argomenti CLI);
         2. **Cosa deve stampare** ciascun comando se va tutto bene (e quando fermarsi in caso di discrepanze);
         3. Alla fine, uno **script di verifica in sola lettura** che confermi esplicitamente (es. stampando **`"TUTTO OK"`** oppure cosa non va) che tutti i passi sui dati sono stati eseguiti correttamente.
       - I commit e i merge li esegue sempre l'utente da VS Code (l'assistente non committa autonomamente senza esplicita autorizzazione).
3. **Allineamento Rotte Nginx & Reverse Proxy**: Ogni nuova rotta API creata nel backend (o in `vite.config.ts`) deve essere TASSATIVAMENTE registrata anche nel reverse proxy di `frontend/nginx.conf`. Lo script `frontend/scripts/checkSync.js` (eseguito automaticamente da `npm run build` e `deploy_build_pc.ps1`) bloccherà il processo segnalando immediatamente qualsiasi rotta mancante.

---

## 🏛️ 6. Regole Architetturali d'Oro (Frontend-First & Gestione Dati)

1. **La Regola del "Mazzo di Carte Leggero" (Riepilogo 1:1 in Frontend)**:
   - I cataloghi e le liste generali caricati in RAM all'apertura di una sezione contengono **esclusivamente dati `1:1` di riepilogo per entità** (contatori, stato, date chiave, metadati usati da card e filtri):
     - **Obbligatorio per tutti i moduli**: non includere MAI nel catalogo generale array `1:N` che crescono nel tempo (episodi, sessioni di lettura/studio, lotti d'acquisto, movimenti), testi lunghi (`overview`, `description`, corpo recensioni/note estese) o `credits_summary` non compattati (mantenere i soli campi letti dai filtri, es. `{ id, name }`).
   - **Il Backend è un archivio CRUD e aggregatore leggero**: FastAPI/Python gestisce CRUD, permessi, sicurezza e pre-calcola contatori/riepiloghi `1:1` o pagine di storico a cursore.
   - **Tutta l'interattività sul riepilogo vive in React**: filtri, ordinamenti, visibilità categorie, ricerche sul catalogo già in RAM e gerarchie di sottotask avvengono nel frontend a 0ms senza interrogare il server.

2. **Gestione "Peso Piuma" per gli Allegati**:
   - Per file, immagini o documenti si utilizzano **esclusivamente URL/link testuali**.
   - Non salvare MAI file fisici, base64 o blob all'interno del database relazionale e non caricarli massivamente nella memoria del dispositivo.

3. **Memoria Strategica ("Caldo" vs "Freddo")**:
   - I dati "caldi" (di uso quotidiano e immediato) sono sempre pronti in RAM.
   - Per i dati "freddi" (storico, mesi/anni passati, archivi), utilizzare il caricamento su richiesta (**Lazy Loading**), scaricandoli dal server solo se e quando l'utente li richiede esplicitamente.

4. **Regola d'Oro Mobile UI: Modali Centrali per Selettori e Menu a Discesa**:
   - Su smartphone / viste mobile, **NON utilizzare MAI menu a tendina aperti inline o popover a discesa libera** (che provocano tagli, clipping da overflow, problemi di z-index o difficoltà di tocco).
   - Utilizzare **esclusivamente un piccolo modale centrato a finestra con backdrop oscurato** (`SelectModalDialog` o `MobileModalSelect`):
     - Finestra centrata e contenuta (`max-w-sm`), con titolo esplicito della selezione e pulsante `X` per chiudere.
     - Elenco opzioni verticale touch-friendly (`py-3`), con evidenziazione dell'opzione attiva in blu e spunta (`CheckCircleIcon`).
     - Al tocco di un'opzione, la selezione si aggiorna istantaneamente e il modale si chiude in automatico.
     - Applicare questo standard a tutti i selettori di liste personali, categorie, generi, network, stati di produzione o criteri di ordinamento nelle pagine mobile.

5. **Regola d'Oro Campi Decimali: Accettazione Universale di Virgola (`,`) e Punto (`.`) sia Web che Mobile**:
   - In tutti i campi di input dell'applicazione che accettano o elaborano numeri con decimali (prezzi, importi, quantità, pesature, misure, percentuali, ecc.), **NON utilizzare mai `<input type="number">` standard**.
   - **Motivo**: L'elemento HTML nativo `<input type="number">` delega il parsing alla lingua del browser. Nei browser impostati con locale italiano (`it-IT`), l'evento di battitura del punto (`.`) — presente tipicamente sul tastierino numerico/numpad o sulla tastiera fisica — viene intercettato e scartato a monte dal browser prima ancora di poter raggiungere React, bloccando l'utente.
   - **Standard Obbligatorio di Implementazione**:
     - Utilizzare **sempre** `type="text"` combinato con l'attributo `inputMode="decimal"` (che su smartphone apre in automatico il tastierino numerico con separatore decimale).
     - Gestire la digitazione e il parsing importando gli helper centralizzati da [`frontend/src/utils/decimalUtils.ts`](file:///c:/Users/Fabrizio/Desktop/app/smart/v14/frontend/src/utils/decimalUtils.ts):
       - `sanitizeDecimalString(val)`: consente solo cifre, virgola e punto, ripulendo caratteri non validi e prevenendo doppi separatori consecutivi (es. `12..5` o `12,,5`) durante la digitazione.
       - `parseDecimalValue(val, defaultValue)`: converte in modo sicuro e trasparente qualsiasi stringa contenente sia `,` che `.` in un float JavaScript standard (`number`) per i calcoli in RAM o per l'invio via API al database.
     - Nei componenti con editing in linea (es. Data Grid), mantenere uno stato locale di stringa per consentire all'utente di digitare senza interruzioni anche cifre intermedie (es. `1,` o `1.`) senza che l'input venga cancellato o riformattato prematuramente prima che la digitazione sia conclusa.

6. **Regola d'Oro dell'Aggiornamento Ottimistico (0ms Latency & Optimistic UI)**:
   - Per tutte le interazioni dell'utente ad alta frequenza o risposta immediata (es. spunte completato/visto di episodi o task, contatori rewatch, cambio ordinamento, citazioni, note rapide, rating, pin/unpin):
     - **Aggiornamento Istantaneo in RAM (0ms)**: Al tocco/click, lo stato locale visivo e la cache di React Query (`onMutate`) DEVONO aggiornarsi istantaneamente prima ancora che la richiesta di rete al server venga completata. L'interfaccia non deve MAI attendere il ciclo HTTP per mostrare il cambio di stato.
     - **Rollback Sicuro in caso di Errore**: Nel callback `onError`, ripristinare sempre lo snapshot precedente salvato prima della mutazione (`context.previousData`) e mostrare un toast discreto e non invasivo all'utente.
     - **Riconciliazione Silenziosa**: Nel callback `onSettled`, invalidare le query interessate (`invalidateQueries`) per allineare silenziosamente i dati con la verità del server. **Eccezione (Risposte Canoniche `0 GET`)**: l'invalidazione in `onSettled` **NON si applica** alle mutazioni che adottano risposte canoniche (Regola 6.8, es. spunte episodi Serie TV), in cui il server restituisce già i dati aggiornati applicati direttamente in cache in `onSuccess` senza rifare `GET`.
     - **Nessun Blocco Modale Nativo**: Vietato l'uso di `alert()` o `confirm()` nativi del browser durante le azioni rapide: utilizzare sempre toast leggeri auto-scomparenti o feedback visivo integrato.

7. **Regola d'Oro del Caricamento Batch (Zero N+1 & Scalabilità su Librerie Grandi)**:
   - Ogni endpoint di elenco, idratazione, aggregazione, importazione o export del backend deve mantenere un **numero costante di query SQL (`O(1)`)**, indipendentemente dal fatto che l'utente abbia 10 o 10.000 elementi (serie, episodi, film, libri, notifiche, prodotti, amici).
   - **Vietate Query Dentro Cicli (`for` / list comprehension)**: Non eseguire MAI query al database, `db.flush()` per riga o lazy-load impliciti di relazioni ORM all'interno di un ciclo su liste di record.
   - **Pre-Caricamento in Blocco & Indicizzazione in Memoria**:
     - Raccogliere prima tutti gli ID necessari, caricare in blocco le tabelle collegate tramite `IN (...)`, `joinedload` / `selectinload` mirati o `GROUP BY`, e assemblare le risposte in RAM usando dizionari (`dict` / `defaultdict`) a lookup `O(1)`.
     - Evitare `lazy="selectin"` su relazioni inverse sui modelli SQLAlchemy (es. `prodotto -> tutti gli acquisti storici`) che scatenano cascate incontrollate sul database: dichiarare gli eager-load in modo esplicito solo dove servono.

8. **Principi di Scalabilità a Tre Livelli per Grandi Volumi, Storici & Trackers**:
   - Gli strumenti di scalabilità sono organizzati in **tre livelli progressivi** (accompagnati sempre da GZip attivo su backend/Nginx, `Cache-Control: immutable` su `/uploads`, `staleTime` ≥ 15 min per cataloghi e 24h per anagrafiche con `refetchOnWindowFocus: false`, ed esclusione delle query volatili da `shouldPersistQuery` in [`indexedDbPersister.ts`](file:///c:/Users/Fabrizio/Desktop/app/smart/v14/frontend/src/offline/indexedDbPersister.ts)):
   - **Livello 1 — Base (obbligatorio per tutti i tracker e moduli con cataloghi/storici)**:
     1. *Catalogo `1:1` leggero*: vedi Regola 6.1 (nessun array `1:N`, nessun testo lungo `overview`/recensioni estese, `credits_summary` ridotto ai soli campi dei filtri; le soglie in KB sono segnali da verificare con misure reali).
     2. *Dettaglio on-demand su chiave separata `['<dominio>', '<entità>-detail', id]`*: fuori dal prefisso del catalogo per evitare invalidazioni a cascata (se le schede recenti servono offline: `gcTime` 7 giorni + limite LRU in IndexedDB e condizione standard avviso offline `!data && (isError || fetchStatus === 'paused')`).
     3. *Storici a cursore*: diari, timeline, storici, feed social e archivi usano sempre keyset pagination lato server (`useInfiniteQuery`, **mai `OFFSET`**), confini del giorno `Europe/Rome` calcolati in Python (convertiti in UTC prima della query SQL, mai `DATE(... AT TIME ZONE ...)` in SQL), sola 1ª pagina in IndexedDB, deduplica per ID e `resetQueries` sulle azioni di massa.
   - **Livello 2 — Azioni rapide (quando ci sono azioni frequenti o ripetute sullo stesso titolo)**:
     - *Aggiornamento ottimistico a `0ms`* (`onMutate`, Regola 6.6) + *Risposte canoniche `0 GET`* (il server restituisce la riga di riepilogo aggiornata e l'eventuale voce di storico applicate direttamente in cache in `onSuccess`, senza `invalidateQueries` in `onSettled`) + *Coda FIFO per singola entità* (quando sono probabili tap rapidi consecutivi sullo stesso titolo, lasciando in parallelo entità diverse).
   - **Livello 3 — Conti pre-calcolati (`SOLO` quando lo stato di un titolo richiede di contare migliaia di elementi figli che cambiano anche da fonti esterne, come gli episodi Serie TV da TMDB)**:
     - ⚠️ **Il Livello 3 non va MAI introdotto senza misure reali (benchmark / stress test) che lo giustifichino.**
     - Include: tabella di progresso con **soli dati indipendenti dalla data**, trigger di dirty marking minimali (`INSERT ... ON CONFLICT` + `IS DISTINCT FROM`) con interruttore d'emergenza, modalità `shadow` / `table` (con fallback automatico anti-500 a `legacy`) / `legacy`, controllo notturno di coerenza e riquadro diagnostico nel pannello Admin. Riferimento: implementazione `v15.9.11` delle Serie TV ([`docs/plans/v15_9_11_user_series_progress_plan.md`](file:///c:/Users/Fabrizio/Desktop/app/smart/v14/docs/plans/v15_9_11_user_series_progress_plan.md)).
   - **Tabella di riferimento per i Tracker**:
     | Modulo Tracker | Livello Applicato | Motivazione |
     | :--- | :--- | :--- |
     | **Serie TV** | **1 + 2 + 3** | Migliaia di episodi figli aggiornati anche da sync TMDB esterna (giustificato da misure su 100k episodi, rif. `v15.9.11`). |
     | **Film** | **1 (+ 2 per la spunta)** | Nessun elemento figlio da contare; risposta canonica `0 GET` / ottimistico sulla spunta visto. |
     | **Libri** | **1 + 2** | Avanzamento pagine/% e sessioni di lettura frequenti sullo stesso titolo. |
     | **Videogiochi** | **1 (+ 2)** | Aggiornamenti rapidi di stato/progressi utente senza migliaia di figli esterni. |
     | **Manga / Fumetti** | **1 + 2 (valutare 3)** | Da valutare il Livello 3 **solo con misure reali** se i capitoli arrivano e mutano da API esterne. |

---

## 📐 7. Standard di Qualità del Codice & TypeScript Rigido

1. **Eliminazione Assoluta di `any` (TypeScript Strict)**:
   - È severamente vietato l'uso del tipo `any`. Nessuna scorciatoia di comodo.
   - Se si incontra un dato non tipizzato, analizzarne la struttura e ricostruire la sua identità esatta creando `interface` o `type` dedicati, anche se annidati o complessi.
   - Spiegare sempre sinteticamente quali tipi sono stati definiti e perché.

2. **Principio DRY (Don't Repeat Yourself) & Estrazione**:
   - Individuare duplicazioni logiche, funzionali o visive.
   - Estrarre logiche condivise in funzioni helper (`utils/`), **Custom Hooks** di React o componenti UI atomici riutilizzabili.
   - Mantenere un'unica fonte di verità per ogni meccanismo.

3. **Separazione Logica / UI, File Snelli & Monitoraggio Dimensioni**:
   - Evitare file monolitici o con troppe responsabilità. Se un componente o file supera la dimensione ottimale o fa troppe cose, spezzarlo.
   - Separare nettamente la **logica applicativa e stato** (in custom hook dedicati) dalla **logica di visualizzazione** (componente visivo/JSX puro).
   - **Avviso e Riduzione Automatica File Troppo Grandi**: Se durante la programmazione viene creato o modificato un file che risulta eccessivamente grande (indicativamente oltre 300-400 righe o con troppe logiche accorpate):
     - L'assistente deve **segnalare immediatamente e in modo esplicito il problema all'utente nel messaggio successivo**.
     - L'assistente deve **intervenire per ridurne la dimensione**, spezzando il file ed estraendo sotto-componenti visivi, custom hooks per lo stato, helper in `utils/` o definizioni di tipi dedicati.

4. **Armonia, Coerenza e Nomenclatura**:
   - Mantenere nomenclature coerenti in tutto il progetto (italiano o convenzioni già consolidate).
   - Rispettare la struttura logica e modulare delle cartelle del progetto.
   - **Standard Visivo & Architetturale Trackers**: per qualsiasi modifica ai tracker esistenti (Serie TV, Film, Libri) o creazione di nuovi tracker futuri, attenersi obbligatoriamente alle linee guida unificate in [`docs/TRACKERS_STYLE_GUIDE.md`](file:///c:/Users/Fabrizio/Desktop/app/smart/v14/docs/TRACKERS_STYLE_GUIDE.md) (layout Desktop/Mobile, modale dettaglio, menu `⋮`, anteprima ricerca senza auto-aggiunta, terminologia *"posseduto"*, emoji creatori `not-italic`, anti-flash statistiche/calendario e onestà visiva delle card dashboard).

---

## 💬 8. Stile di Comunicazione & Spiegazioni con l'Utente

1. **Spiegazioni Chiare, Semplici e Passo-Passo**:
   - Spiegare le modifiche e le scelte architetturali in modo chiaro, amichevole e comprensibile anche a chi non è un programmatore professionista.
   - Evitare tecnicismi astratti o gergo informatico superfluo quando si illustrano le novità o i passaggi svolti.
2. **Codice Sempre Completo e Pronto**:
   - Fornire soluzioni complete, concrete e rifinite, evitando mezze implementazioni o frammenti con segnaposto non funzionanti.

