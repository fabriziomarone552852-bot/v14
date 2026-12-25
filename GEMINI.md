# Vita (ex Smart Agenda) - Regole e Istruzioni per Assistenti AI

Fare sempre riferimento a:
1. [`AGENTS.md`](file:///c:/Users/Fabrizio/Desktop/app/smart/v14/AGENTS.md) per le regole operative complete, il flusso Git su `main` e il protocollo `"fine"`.
2. [`docs/PERFORMANCE_GUIDE.md`](file:///c:/Users/Fabrizio/Desktop/app/smart/v14/docs/PERFORMANCE_GUIDE.md) per le regole obbligatorie su **Dati, Rete, Server, Interfaccia, Database** e la **Checklist Pre-Build** valida per tutta l'app.
3. [`docs/VERSIONING_GUIDE.md`](file:///c:/Users/Fabrizio/Desktop/app/smart/v14/docs/VERSIONING_GUIDE.md) per la procedura standard di rilascio, firma APK `:ro` e rollback.
4. [`docs/TRACKERS_STYLE_GUIDE.md`](file:///c:/Users/Fabrizio/Desktop/app/smart/v14/docs/TRACKERS_STYLE_GUIDE.md) per componenti condivisi, UI e livelli `1/2/3` dei moduli Trackers (Desktop & Mobile).

### Regola Rapida di Versioning & Multi-Chat
1. Rileggi **sempre su disco** `frontend/src/data/changelogs/v<MAJOR>.ts` e `frontend/package.json` (mai fidarsi della memoria chat):
   - Se `published: false`: accumula nella bozza in cima (promuovendola a MINOR/MAJOR se cambia la natura delle modifiche).
   - Se `published: true`: incrementa `"version"` in `package.json` (PATCH / MINOR / MAJOR) e aggiungi la nuova voce con `published: false`.
2. Esegui sempre `npm run build` (`checkSync.js` verifica versioni e rotte Nginx). Gli script `build_all.ps1`, `build_apk.ps1` e `deploy_build_pc.ps1` pubblicano la versione (`published: true`, `apkVersionCode` strettamente crescente sugli APK).
3. **Trigger `"fine"`**: archivia i task completati in `docs/BACKLOG_ARCHIVE.md` tenendo gli aperti in `docs/BACKLOG.md`, aggiorna e sintetizza la bozza del Changelog (anti-prolissità), aggiorna `"notes"` in `frontend/public/version.json` (1 frase; per i fix solo `"bug fix"` o `"... e bug fix"`), esegui `npm run build` e invia il report finale.

### Regole Essenziali di Sviluppo (Dettagli ed Esempi in `docs/PERFORMANCE_GUIDE.md`)
- **Flusso su `main`, Piani & Checklist**: nessun dato mock; lavoro solo nella cartella principale su `main` (niente `git worktree`, commit di partenza richiesto all'utente, commit sempre fatti dall'utente da VS Code); piani salvati in `docs/plans/` compilando la **Checklist di `docs/PERFORMANCE_GUIDE.md`** sia nel piano sia prima di scrivere **`"PRONTO PER LA BUILD"`** (benchmark pesanti dopo le 22:00). Se servono script sui dati post-deploy, includere la sezione **`"DOPO IL DEPLOY — PASSI OBBLIGATORI"`** con verifica finale `"TUTTO OK"`.
- **Segreti**: zero password/chiavi/keystore in file tracciati o layer Docker (solo `.env` / `keystore.properties` ignorati o `/opt/vita/.env` `chmod 600`; mascherare sempre con `***`; `SECRET_KEY` immutabile; ricreare `backend` + `frontend` se cambia `/opt/vita/.env`); eseguire **`python scripts/scan_secrets.py --all-tracked`** (`0` segreti) prima di ogni `"PRONTO PER LA BUILD"`.
- **Dati, Rete, Server, UI & DB** (vedi [`docs/PERFORMANCE_GUIDE.md`](file:///c:/Users/Fabrizio/Desktop/app/smart/v14/docs/PERFORMANCE_GUIDE.md)):
  - *Dati*: elenchi `1:1` leggeri, dettaglio on-demand su chiave separata, storici a cursore (mai `OFFSET`), azioni rapide ottimistiche `0ms` con risposte canoniche `0 GET`, statistiche in SQL `O(1)` (Livello 3 solo con misure reali), date/ore in `Europe/Rome`, allegati solo URL.
  - *Rete*: un solo endpoint batch (mai 1 richiesta per elemento), priorità alle viste a schermo entro le **6 connessioni dell'APK** (prefetch dopo/idle), `enabled: isOpen`, `AbortSignal` (`signal`), `staleTime` adeguato (`refetchOnWindowFocus: false` sui cataloghi).
  - *Server & DB*: mai DB sincrono o lavoro bloccante in `async def` sull'unico worker Uvicorn (`def` o `asyncio.to_thread`), servizi esterni con timeout + cache + fallback anti-500, migrazioni Alembic **solo additive** compatibili con rollback e senza privilegi superuser (`alembic-test.bat`).
  - *UI & Qualità*: riusare sempre i componenti esistenti; mai falsi `"0"` né caricamenti infiniti (spinner in overlay `0px` shift + `"Riprova"`); su mobile solo modali centrati (`SelectModalDialog`) e `.fade-scrollbar`; input decimali solo `type="text" inputMode="decimal"` con `decimalUtils.ts`; TypeScript **zero `any`** e file snelli **< 300–400 righe**.
