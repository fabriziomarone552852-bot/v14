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
  - Gli script rilevano automaticamente se la versione corrente ha `published: false` e la contrassegnano come **`published: true`** (con snapshot e ripristino automatico in caso di errore durante la build o l'upload).
  - `build_all.ps1` compila i container Docker per **Proxmox** (`vxame14_backend.tar`, `vxame14_frontend.tar`) e l'APK Android `release` (`keystore.properties` + `smartagenda.keystore` montati `:ro`), incrementando `apkVersionCode` in modo strettamente monotono (`> precedente`); `deploy_build_pc.ps1` esegue invece build solo-server lasciando invariati `apkVersion` e `apkVersionCode`.
  - Da quel momento, le successive modifiche in qualsiasi chat apriranno un nuovo ciclo di versione (`published: false`).

Per la guida completa (inclusi creazione `keystore.properties` e rollback APK d'emergenza), fare riferimento a [`docs/VERSIONING_GUIDE.md`](file:///c:/Users/Fabrizio/Desktop/app/smart/v14/docs/VERSIONING_GUIDE.md).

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
2. **Migrazioni Alembic & Database (Test vs Produzione Proxmox)**:
   - Seguire obbligatoriamente la Sezione 5 di [`docs/PERFORMANCE_GUIDE.md`](file:///c:/Users/Fabrizio/Desktop/app/smart/v14/docs/PERFORMANCE_GUIDE.md): **solo migrazioni additive compatibili con il rollback (Expand/Contract)**, idempotenti (`IF NOT EXISTS`, `if_exists=True`, guardia duplicati prima di nuovi `UNIQUE`, rimozione di `drop_*` accidentali da autogenerate) e **zero istruzioni da superuser** (`vita_test` su `test-smart` e `vita_app` su `family-smart` non sono superuser).
   - Collaudare sempre con `alembic-test.bat` su `test-smart` (benchmark pesanti su `stress_series` solo dopo le 22:00); in produzione (Proxmox) le migrazioni le applica solo il container in `deploy_proxmox.sh` (mai usare `alembic-prod.bat` sul QNAP dismesso).
3. **Sicurezza Segreti, Piani & Flusso Git su `main` (Senza Worktree)**:
   - **Zero Segreti nei File Tracciati o nei Layer Docker**: mai scrivere password, token, chiavi API, `.keystore` o `keystore.properties` in file tracciati da Git o nelle immagini Docker (solo in `.env` / `keystore.properties` locali ignorati o in `/opt/vita/.env` `chmod 600` sul server; nei file tracciati usare solo `${NOME_VARIABILE}` e valori finti `CHANGE_ME_...` nei `.example`; nelle risposte e in `docs/` usare sempre `***`).
   - **Immutabilità di `SECRET_KEY` & Derivazioni Separate `HKDF-SHA256`**: dopo la rotazione eseguita con `0` Time Capsules (`scripts/rotate_secret_key_proxmox.py`), **`SECRET_KEY` non va più modificata** senza uno script transazionale di ricifratura `MultiFernet` di `public.time_capsules`. Non usare mai `SECRET_KEY` grezza per cifrature o pseudonimizzazioni di dominio: derivare sempre sotto-chiavi dedicate tramite `HKDF-SHA256` con `salt`/`info` distinti (es. `vita-time-capsule-salt-v1` per Time Capsules, `vita-shopping-anon-id-salt-v1` e `vita-shopping-cursor-salt-v1` o `SHOPPING_ANON_ENCRYPTION_KEY` per ID anonimi Feistel e cursori Fernet Spesa). Ogni modifica a `/opt/vita/.env` richiede `docker compose -f docker-compose.proxmox.yml up -d --force-recreate backend frontend` (entrambi, per aggiornare l'IP backend in Nginx).
   - **Flusso su `main`, Piani in `docs/plans/` & Checklist Pre-Build**:
     - Lavorare **sempre e solo nella cartella principale su `main`** (niente `git worktree`). Prima di iniziare una nuova versione chiedere all'utente il **commit di partenza**; i commit li esegue sempre l'utente da VS Code.
     - Salvare sempre i piani in `docs/plans/` includendo la **Checklist Prestazioni, Robustezza & Privacy** di [`docs/PERFORMANCE_GUIDE.md`](file:///c:/Users/Fabrizio/Desktop/app/smart/v14/docs/PERFORMANCE_GUIDE.md).
     - **Regola sui Test (sviluppo, fine blocco, pre-pubblicazione)**:
       - *Durante il lavoro e per piccole correzioni*: eseguire solo i test dei file toccati, più il controllo TypeScript se cambia il frontend; una schermata browser a `1440` se cambia la grafica.
       - *A fine blocco (prima di proporre il commit)*: suite frontend, `npm run build`, suite backend (solo se il backend è cambiato) e `python scripts/scan_secrets.py --all-tracked` — **una sola volta** dopo l'ultima modifica (mai in parallelo tra loro). Browser a `1280`, `1440` e `1920` solo per le schermate cambiate.
       - *Prima della pubblicazione (`"PRONTO PER LA BUILD"`)*: carico e velocità (`RUN_PG17_LOAD_TESTS=1`), backup e ripristino, rollback, confronto con la versione precedente, Checklist compilata con misure reali e `scan_secrets.py --all-tracked` = `0`.
       - *Eccezioni con controllo completo subito*: se si toccano migrazioni, privacy/permessi, accesso/autenticazione, coda offline, cache del dispositivo o componenti usati da tutta l'app; test di velocità subito se si cambiano query o endpoint pesanti.
       - *Gestione errori & report*: se un test completo fallisce per un dettaglio circoscritto, rieseguire solo i test interessati (salvo effetti altrove). Nel report indicare sempre cosa è stato eseguito e cosa no; report breve, senza ripetere l'elenco file se c'è già `git status --short`.
     - **Script sui Dati Post-Deploy (`"DOPO IL DEPLOY — PASSI OBBLIGATORI"`)**: `deploy_proxmox.sh` applica Alembic ma **non** lancia script sui dati (pulizie, backfill, ricalcoli). Quando servono, `"PRONTO PER LA BUILD"` deve includere una sezione ben visibile **`"DOPO IL DEPLOY — PASSI OBBLIGATORI"`** con: (1) comandi esatti per PuTTY (`/app/...` verificato nell'immagine, zero password in CLI), (2) output atteso e quando fermarsi, (3) script finale di verifica in sola lettura che stampi **`"TUTTO OK"`**.
4. **Allineamento Rotte Nginx & Reverse Proxy**: Ogni nuova rotta API creata nel backend (o in `vite.config.ts`) deve essere TASSATIVAMENTE registrata anche nel reverse proxy di `frontend/nginx.conf` (verificato automaticamente da `frontend/scripts/checkSync.js` durante `npm run build`).

---

## 🏛️ 6. Regole Architetturali, Prestazioni & UI Essenziali

> 📖 **Fonte Unica Obbligatoria**: Per tutte le regole di **Dati, Rete, Server, Interfaccia, Database** con esempi reali e per la **Checklist Obbligatoria** (da compilare in ogni piano e prima di ogni `"PRONTO PER LA BUILD"`), fare riferimento a **[`docs/PERFORMANCE_GUIDE.md`](file:///c:/Users/Fabrizio/Desktop/app/smart/v14/docs/PERFORMANCE_GUIDE.md)** (e a **[`docs/TRACKERS_STYLE_GUIDE.md`](file:///c:/Users/Fabrizio/Desktop/app/smart/v14/docs/TRACKERS_STYLE_GUIDE.md)** per componenti condivisi e livelli `1/2/3` dei Trackers).

Sintesi dei vincoli non negoziabili su tutta l'app:
1. **Dati & Query `O(1)`**:
   - **Riepiloghi `1:1` leggeri in RAM** (zero array `1:N` e zero testi lunghi nei cataloghi; filtri/ricerche locali a `0ms`), **dettaglio on-demand** su chiave separata (`['<dominio>', '<entità>-detail', id]`) e **storici/feed sempre paginati a cursore** (mai `OFFSET`, sola 1ª pagina in IndexedDB).
   - **Zero query N+1** (né in SQL né dal frontend: mai 1 richiesta per elemento), **statistiche sempre in SQL** (`GROUP BY` senza idratare ORM; tabelle pre-calcolate di Livello 3 **solo** se giustificate da misure reali) e **date/ore sempre in `Europe/Rome`** (`ZoneInfo("Europe/Rome")` in Python, mai `AT TIME ZONE` in SQL).
   - **Azioni rapide & Regola Toast Globale**: aggiornamento ottimistico a `0ms` + **risposta canonica `0 GET`** (coda FIFO per entità **solo** dove sono probabili tocchi rapidi ripetuti sullo stesso elemento; mai `alert()`/`confirm()` nativi). **Vietati i toast di successo o informazione su tutta l'app (Web e Mobile)**: se un'azione riesce si vede direttamente sullo schermo (o con un segnale discreto inline sul punto dell'azione, es. `"✓ Salvato"` / `"Copiato"`). I toast restano ammessi **solo** per errori, avvertimenti, azioni offline rifiutate/conflitti (`warning`) e banner foreground di notifiche push (`push`). Restano invariati campanella, push, promemoria, conferme e banner `"Riprova"`.
   - **Allegati "Peso Piuma"**: salvare nel DB esclusivamente URL/link testuali, mai blob o base64.
2. **Rete & Server**:
   - **Limite 6 connessioni APK Android**: priorità assoluta alle 1–3 chiamate visibili a schermo; `prefetchQuery` solo dopo o in idle; `enabled: isOpen` su modali/tab chiusi; `AbortSignal` (`signal`) passato ad `api.get`; `main.tsx` ha `refetchOnWindowFocus: false` globale (riallineamento multi-dispositivo dopo `≥ 60s` tramite `useCrossDeviceResumeSync`), `staleTime` esplicito ed esclusione query volatili da `shouldPersistQuery`.
   - **Unico worker Uvicorn**: mai eseguire query SQLAlchemy sincrone o I/O bloccante dentro `async def` (usare `def` sincrono o `asyncio.to_thread`, zero sessioni DB trattenute durante HTTP esterno); mai aumentare `--workers` con gli scheduler nel `lifespan`. Servizi esterni sempre con timeout `httpx` (mai `urlopen`), cache persistente (`external_service_cache`) con validità temporale/anti-SSRF e fallback sull'ultima copia valida (mai `500`).
3. **Interfaccia, Mobile & Campi Decimali**:
   - **Riuso prima di tutto**: cercare e riutilizzare sempre componenti, icone, animazioni e hook esistenti prima di crearne di nuovi.
   - **Zero falsi `"0"`, zero caricamenti infiniti, `0px` layout shift**: cerchio in sovraimpressione + `useQueryLoadGuard` / `QueryLoadIssueBanner` (`"Riprova"` anche su `paused` offline) + `ResizeObserver` / `touchSwipeGuard` (inset dinamici Android + `onTouchCancel`) + montaggio differito delle sezioni pesanti.
   - **Mobile UI & Edge-to-Edge**: vietati dropdown/popover inline → usare solo modali centrati (`SelectModalDialog` / `MobileModalSelect` con `.safe-dialog-viewport`); usare `useFadeScrollbar` (`.fade-scrollbar`) senza doppie barre annidate; tutti i modali mobile a tutto schermo devono usare `MobileFullscreenModalShell` e le variabili `--vita-safe-*` (mai `setOnApplyWindowInsetsListener` su `decorView` in `MainActivity.java`, dettagli in `PERFORMANCE_GUIDE.md` §4.4).
   - **Campi Decimali Universali (`,` e `.`)**: vietato `<input type="number">` su Web e Mobile; usare sempre `type="text" inputMode="decimal"` con `sanitizeDecimalString` e `parseDecimalValue` da [`frontend/src/utils/decimalUtils.ts`](file:///c:/Users/Fabrizio/Desktop/app/smart/v14/frontend/src/utils/decimalUtils.ts).
4. **Privacy Admin, Permessi & Test Regole** (dettagli in [`docs/PERFORMANCE_GUIDE.md`](file:///c:/Users/Fabrizio/Desktop/app/smart/v14/docs/PERFORMANCE_GUIDE.md) §6–§7):
   - **Privacy lato server (`***`)**: nelle viste Admin i testi personali di altri utenti vanno sempre mascherati lato server (`"***"` su endpoint nuovi e legacy, anti-deduzione su ricerca/ordinamento, `403` su modifica testi o cambio `user_id`/proprietario/visibilità, mai `"***"` nel DB); conferme di eliminazione senza titoli altrui e con conteggio attività collegate.
   - **Backup/Export riservati per `id` & Guardie Automatiche**: tutti gli endpoint Admin richiedono `require_superuser`; backup/restore/seed richiedono `require_backup_admin` (controllo per `id`, default `1,2` configurabile da `PRIVILEGED_BACKUP_ADMIN_IDS`, con blocco `403` su modifiche/reset/disattivazione/purge degli account protetti). Mantenere sempre verdi i test automatici delle regole (`test_performance_rules_guard_v15_9_19.py`, `performanceRulesGuard.test.tsx` e `mobileSafeAreaGuard.test.tsx`).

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

