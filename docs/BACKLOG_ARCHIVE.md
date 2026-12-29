# 🗄️ Backlog Archivio (Task Completati)

Questo file contiene lo storico completo e strutturato di tutte le funzionalità e le attività tecniche che sono state **completate con successo** e archiviate, rimosse dal [`BACKLOG.md`](file:///c:/Users/Fabrizio/Desktop/app/smart/v14/docs/BACKLOG.md) principale per mantenerlo focalizzato, snello e immediatamente consultabile.

---

## 📑 Indice Rapido Task Completati

| ID | Attività / Funzionalità | Ambito | Stato Backend | Stato Frontend | Data Completamento |
| :--- | :--- | :---: | :---: | :---: | :---: |
| **SEC-001 / INFRA-010 / UI-LEGACY-001** | Rifinitura Sicurezza & Pulizia UI Legacy `v15.9.20`: Autenticazione obbligatoria `get_current_app_user` su `GET /weather/forecast` e `GET /weather/history` (retrocompatibile Web & APK), `GET /admin/maintenance/download-seeds-zip` puro in memoria (0 scritture disco, byte-per-byte identico a `dump-seeds`, riservato ID `1,2`), sostituzione completa di tutti i dialoghi nativi del browser (`window.alert`/`window.confirm`/`alert`/`confirm`, 16 file) con `ConfirmDialog` (priorità Back `100`, Escape, backdrop/Annulla sicuri) + `TrackerToast`, sostituzione completa dei 7 `<input type="number">` con `type="text" inputMode="numeric"` + `sanitizeIntegerString`, svuotamento totale delle relative allowlist in `performanceRulesGuard.test.tsx` e rimozione piano superato `v15_9_19_hardening_and_audit_plan.md` | `fullstack` / security, infra & UI | 🟢 Completato | 🟢 Completato (Desktop & Mobile) | Dicembre 2026 |
| **PERF-005 / PERF-006 / PERF-007** | Hardening & Privacy Admin `v15.9.19`: Spunte Serie TV anti-lampeggio + `REPEATABLE READ` shadow snapshot + Home Serie TV ancorata + gesti Android dinamici; `external_service_cache` per Meteo (`≤24h`), Cinema (giorno IT) e Google Calendar atomico; `GET /habit-log/page` + guardia `"Riprova"` + `refetchOnWindowFocus: false` + `useCrossDeviceResumeSync` (`≥60s`); Admin Eventi/Attività/Segnalazioni paginati keyset + mascheramento `***` esteso + blocco cambio proprietario `403` + `require_backup_admin` (ID `1,2`) + conteggio task collegate + anti-SSRF `/media/fetch-url` + suite test automatici regole & consolidamento `PERFORMANCE_GUIDE.md` | `fullstack` / perf, UI, privacy & qa | 🟢 Completato | 🟢 Completato (Desktop & Mobile) | Dicembre 2026 |
| **PRIV-001** | Privacy & Permessi Cross-Utente `v15.9.18`: Giudizi Marche Personali (`shopping_user_brand_judgments`, assegnazione 6 giudizi storici `2` admin / `4` marcello, retrocompatibilità client vecchi), Modifica/Eliminazione Negozi & Marche Solo Admin, Blindatura Notifiche/Push/Messaggi/Inviti solo tra Amici Accettati & Cestino Eliminazione Commenti Recensioni (Desktop & Mobile) | `shopping`, `notifications`, `trackers` / privacy | 🟢 Completato | 🟢 Completato (Desktop & Mobile) | Dicembre 2026 |
| **INFRA-011** | Sistema Backup Completo, Cifratura Off-Site & Disaster Recovery v15.9.17.1 (`pg_dump -Fc` + `.json.gz` integrale 62 tabelle `REPEATABLE READ`, conservazione `14/8/12` `600`/`700` con guardia dimensione e protezione `pre_v15_9_*`/`conserva_*`, NAS SMB + Google Drive `rclone` `drive.file` Cestino cifrato `age` X25519 con chiave privata mai sul server, `uploads/` + bundle segreti, watchdog `>48h`, `verify_backup_restore.sh` su PG17 isolato, `crontab` UTC & `DISASTER_RECOVERY_GUIDE.md`) | `infra` / backup & DR | 🟢 Completato | 🟢 Supportato (Admin) | Dicembre 2026 |
| **PERF-003 / PERF-004 / SHOPPING-004** | Spesa Scalabile a Cursore, Pool Prezzi Comune Anonimo (`YYYY-MM`, ID opachi, prezzi separati da eliminazioni articoli/liste/gruppi), Bulk per Differenza, Dettaglio Prodotto Personale/Community ("Per Brand" / "Cronologico") & Vista Agenda Anno Unificata `/sync/year` (`v15.9.17`) | `shopping` & `calendar` / fullstack | 🟢 Completato | 🟢 Completato (Desktop & Mobile) | Dicembre 2026 |
| **TECH-011** | Server Non-Bloccante, Autenticazione Effimera, Gate Sessioni / `QueuePool` (100 richieste concorrenti), Lock Ref-Counted Anti-Doppio Tocco PG17 & Test Statico Async DB (`v15.9.16` solo-server) | `backend` / perf & concurrency | 🟢 Completato | — | Dicembre 2026 |
| **INFRA-008** | Passaggio APK Android a `assembleRelease` v15.9.15 (Stesso `applicationId` e Certificato `smartagenda.keystore` per Update In-Place, `keystore.properties` fuori da Git/Docker montato `:ro`, Guardia `versionCode` Strettamente Crescente `> 15`, Verifica `aapt2`/`apksigner` & Rimozione `LEGACY_TRACKED_ALLOWLIST` da `scan_secrets.py`) | `mobile` / build & security | 🟢 Supportato | 🟢 Completato | Dicembre 2026 |
| **INFRA-004** | Variante Build Android di Test (`"Vita TEST"` con `applicationId` `.test`) — *Chiusa come Non Prevista (prove da telefono eseguite direttamente via browser su ambiente `test-smart`)* | `mobile` / build | ⚪ Non prevista | ⚪ Non prevista | Dicembre 2026 |
| **INFRA-003 / 005 / 006 / 007** | Sicurezza Server v15.9.14: Segreti fuori da Git/Docker in `/opt/vita/.env` e `/opt/vita/firebase-service-account.json` (`chmod 600`, `.dockerignore`), Rotazione Password DB & NAS Backup, Ruoli PostgreSQL 17 `vita_app` (non-superuser owner `public`) e `vita_readonly` (`default_transaction_read_only = on`), `postgre` minuscolo `NOLOGIN`, Endpoint `GET /health`, Chiusura `/docs` in `prod` & `apkVersion` invariata per Build Solo-Server | `infra` / security & backend | 🟢 Completato | 🟢 Supportato | Dicembre 2026 |
| **TRACKERS-068 / 069** | Split Catalogo Film v15.9.13 (`/movies/summary` `-68,5%` GZip, `movie-detail` Offline 7gg LRU 25, Risposte Canoniche `0 GET`, `/tags/{id}/reviews`), Statistiche & Calendario Film SQL `O(1)` in `Europe/Rome`, Notifiche Paginate (`before_id`, `limit=50`, `staleTime` 3m), Cache 24h TMDB Anti-500 & Bonifica Film Segnaposto Opzione 5A | `trackers` & `notifications` / fullstack | 🟢 Completato | 🟢 Completato (Desktop & Mobile) | Dicembre 2026 |
| **TRACKERS-066** | Riscrittura SQL `O(1)` Statistiche Serie TV v15.9.12 (`GET /trackers/series/full-stats` a 8 query aggregate costanti e zero ORM, Esclusione Visioni di Serie Rimosse da `/series/stats` e `/series/full-stats`, Allineamento Fuso `Europe/Rome` & Esclusione Mezzanotti Sintetiche `00:00:00.000` da `by_time`) | `trackers` / stats & perf | 🟢 Completato | 🟢 Supportato | Dicembre 2026 |
| **TRACKERS-067** | Tabella Progressi Serie TV `O(1)` v15.9.11 (`user_series_progress` con dati indipendenti dalla data, 10 Trigger Minimali di Dirty Marking con doppio interruttore d'emergenza, Modalità Shadow a `now_utc` condiviso, Fallback anti-500, Advisory Lock `3s`, Job `04:15` & Diagnostica Admin Desktop con Checklist Promozione) | `trackers` & `admin` / perf | 🟢 Completato | 🟢 Completato (Admin Desktop) | Dicembre 2026 |
| **INFRA-009** | Deploy & Avvio Sicuro Proxmox v15.9.10.1 (`container_entrypoint.py` con attesa DB 60s, `--migrate-only`, `[BOOT][COMPAT]`, tag `:previous` + `rollback_proxmox.sh`), Disattivazione Config QNAP Produzione & Nuovo DB di Test Isolato `test-smart` su PostgreSQL 17 Proxmox (`vita_test`) | `infra` / deploy & db | 🟢 Completato | 🟢 Supportato | Dicembre 2026 |
| **PERF-002** | Turbo Serie TV & Stress Test 100k Episodi v15.9.9.1–v15.9.10 (Indici SQL `9f10b2c4e6a8`, Query Core Scalari + `TypeAdapter.dump_json`, Prima Pagina Diario `O(1)`, Pagine `intra_day` veloci, Code Spunte `dirtyAfterError` & Calendario Visioni Raggruppato `> 25` ep Desktop/Mobile) | `trackers` / fullstack & perf | 🟢 Completato | 🟢 Completato (Desktop & Mobile) | Dicembre 2026 |
| **TRACKERS-064** | Split Catalogo Serie TV v15.9.9 (`/series/summary` 111 KB, `/diary/next` + `/diary/history` paginato con cursore ibrido anti-salto, Episodi On-Demand Offline 7gg, `/series/watch-calendar`, Mutazioni Canoniche Multi-Cache con Code per Serie & Persister Per-Query v15.9.8) | `trackers` / fullstack & perf | 🟢 Completato | 🟢 Completato (Desktop & Mobile) | Dicembre 2026 |
| **PERF-001** | Ottimizzazioni Batch Globali v15.9.6 (Zero N+1 su Catalogo Serie TV, Notifiche, Spesa, `/sync/day`, Social, Recensioni Amici & Admin) + Fix Stato Serie TV Import Bingers | `backend` / perf & `trackers` | 🟢 Completato | 🟢 Supportato | Dicembre 2026 |
| **TRACKERS-063** | Standardizzazione Linee Guida Trackers (`TRACKERS_STYLE_GUIDE.md`), Uniformazione Dettaglio Libri & Fix Cross-Tracker (Emoji `😢`, Dashboard Mobile Film Posseduto & Anti-Flash Statistiche/Calendario) | `trackers` / UI & docs | 🟢 Completato | 🟢 Completato (Desktop & Mobile) | Dicembre 2026 |
| **FEAT-004 (Libri)** | Sezione Media: Modulo Libri Completo (`/trackers/libri`, Ricerca Ibrida Apple Books IT + Google Books/Open Library, Pagine/%, 4 Formati, Consigliati, Diario Recensioni 6 Viste, Statistiche & Mobile 3 Slide) | `trackers` / fullstack | 🟢 Completato | 🟢 Completato (Desktop & Mobile) | Dicembre 2026 |
| **TRACKERS-062** | Fix & Ottimizzazioni v15.9.5: Import Bingers Parallelo/Batch (No Crash Outbox), Ricerca Genere da Catalogo Mobile, Diario Serie TV Senza Episodi Futuri/TBA, Cache Immutabile & Compressione Avatar (`UserAvatar`) & Sync Amicizie Mobile | `trackers` & `social` / fullstack | 🟢 Completato | 🟢 Completato (Desktop & Mobile) | Dicembre 2026 |
| **TRACKERS-061** | Filtro Liste Personali per Gruppo Media nei Filtri & Ricerca Trackers (Film, Serie TV & Libri, Web & Mobile) + Componente Condiviso `DesktopTrackerListsSidePanel` | `trackers` / UI | 🟢 Supportato | 🟢 Completato (Desktop & Mobile) | Dicembre 2026 |
| **TRACKERS-060** | Ordinamento Predefinito "Data ultima recensione" nei Cataloghi Serie TV, Film & Liste Personali (Web & Mobile, con fallback a data di aggiunta e divisione sezioni preservata) | `trackers` / UI | 🟢 Supportato | 🟢 Completato (Desktop & Mobile) | Dicembre 2026 |
| **TRACKERS-059** | Fix Date Recensioni (Mezzanotte & Rimozione Data), "Prossimamente in Uscita" `dal DD/MM/YYYY` & Fix Paginazione Griglie Archivio Mobile (Countdown, Routine, Note) | `trackers` & `archive` / fullstack | 🟢 Completato | 🟢 Completato (Desktop & Mobile) | Dicembre 2026 |
| **TRACKERS-058** | Ordinamento "Da riprendere" per Data Uscita Episodio, A Capo Badge Generi Banner Mobile, Fix "Inserimento Storico" Film & Drawer Rapido Visioni Film Mobile | `trackers` / fullstack & mobile | 🟢 Completato | 🟢 Completato (Desktop & Mobile) | Dicembre 2026 |
| **TRACKERS-057** | Statistiche Trackers Standardizzate (Voti 0.5–5★, Proiezioni Future con Durate Reali Episodi & Finestra 365gg, Slider Saghe/Generi `In lista`/`Completate`/`Guardati` & Filtro Periodo Desktop/Mobile) | `trackers` / analytics | 🟢 Completato | 🟢 Completato (Desktop & Mobile) | Dicembre 2026 |
| **CAL-004** | Task Collegate agli Eventi (Task Principale Specchio Unica, Sottotask, Sync Titolo/Data, `CASCADE` & UI `"Albero Task"` Desktop/Mobile in Sovrapposizione) | `calendar` / events & tasks | 🟢 Completato | 🟢 Completato (Desktop & Mobile) | Dicembre 2026 |
| **TRACKERS-055** | Sistema Tag Recensioni Film & Serie TV (Backend Privacy, Desktop & Mobile UI, Modale Unificato, Filtro Tag, Semplificazione Filtro Persone & Archivio `/media-tags`) + Fix Colore Categorie Comuni | `trackers` / fullstack & UI | 🟢 Completato | 🟢 Completato (Desktop, Mobile & Archivio) | Dicembre 2026 |
| **TRACKERS-054** | Finestra Rapida Episodi nelle Stagioni Mobile, Priorità Date Reali Card Serie TV & Serie Storiche in "Da riprendere" nel Diario Mobile | `trackers` / mobile & UI | 🟢 Supportato | 🟢 Completato | Dicembre 2026 |
| **TRACKERS-052** | Fix Prossime Uscite Senza Speciali (`Stagione 0`), Reset Stato Modale Episodio Residuo & Ordinamento Card Serie TV (`added_at` / Ultima Visione) | `trackers` / fullstack | 🟢 Completato | 🟢 Completato | Novembre 2026 |
| **TRACKERS-050** | Esclusione Episodi Speciali (Stagione 0) da Completamento Serie TV, Rewatch, Prossimo Episodio, "Segna Tutto Visto", Ottimistico 0ms & Riallineamento DB (`t9u0v1w2x3y4`) | `trackers` / fullstack | 🟢 Completato | 🟢 Completato | Novembre 2026 |
| **MOBILE-001** | Navigazione Tasto Indietro Mobile Unificata (LIFO) su Tutta l'App (Agenda, Calendari, Spesa, Trackers, Archivio, Selettori & Modali) + Modularizzazione Componenti Trackers | `mobile` / UI & arch | 🟢 Supportato | 🟢 Completato | Novembre 2026 |
| **TRACKERS-049** | Finestra Rapida Visione Episodio Mobile, Diario Pulito (Sezioni Vuote & Ordine Episodi), Cristallizzazione Date Recensioni & Prossime Uscite Senza Uscite Future (Opzione 1B) | `trackers` / mobile & fullstack | 🟢 Completato | 🟢 Completato | Novembre 2026 |
| **TRACKERS-048** | Sincronizzazione Bidirezionale Film con Bingers & Nuova Integrazione Letterboxd (Import/Export ZIP & CSV, Matching Parallelo TMDB) + Fix Touch/Slittamento `StarRating` Mobile | `trackers` / sync & mobile | 🟢 Completato | 🟢 Completato | Novembre 2026 |
| **TRACKERS-047** | Ottimizzazione 0ms Inserimento Storico Episodi/Stagioni Serie TV Mobile, Salvataggio Batch & Modularizzazione Hook Trackers (<270 righe) | `trackers` / mobile & arch | 🟢 Supportato | 🟢 Completato | Novembre 2026 |
| **CAPSULE-001** | Verifica Lettura Lettere dal Futuro Sbloccate, Stato Lettura (`read_at`) & Modali Lettura Desktop/Mobile | `capsules` / fullstack | 🟢 Completato | 🟢 Completato | Novembre 2026 |
| **NOTIF-002** | Promemoria Multipli Task & Eventi (Modale Centrale `Personalizzata`, Scheduler Proxmox, Push `vita_reminders` & Sblocco Automatico Time Capsule) | `notifications` / fullstack | 🟢 Completato | 🟢 Completato | Novembre 2026 |
| **FEAT-010** | Sincronizzazione Centralizzata Quotes, Citazioni Personali & Modulo Archivio `Citazioni & Autori` (`/quotes` Desktop & Mobile con slider Citazioni/Autori e tabella conteggi) | `core` / quotes | 🟢 Completato | 🟢 Completato | Novembre 2026 |
| **FEAT-016** | Lettere al Futuro Te — Time Capsule (Backend Cifrato `Fernet`, Notifica Sblocco, Webpage Desktop & Modale Mobile `/time-capsule`) | `capsules` / fullstack | 🟢 Completato | 🟢 Completato | Novembre 2026 |
| **FEAT-013** | Archivio Notifiche & Avvisi Permanente (`/notifications` Desktop & Mobile, Filtri, Deep-Link & Lettura 0ms) | `notifications` / fullstack | 🟢 Completato | 🟢 Completato | Novembre 2026 |
| **ARCHIVE-001** | Riallineamento Hub Archivio Desktop/Mobile, Scrollbar Reattive, Catalogo Prodotti in `Spesa & Liste` & Selettore Viste | `archive` / shopping | 🟢 Supportato | 🟢 Completato | Novembre 2026 |
| **SHOPPING-023** | Restyling Mobile Shopping: Area Marca Unificata, Modale "Altri Marchi", Dettaglio Prodotto a 2 Tab (`Storico & Analisi Prezzi` / `Marche`) & Pulizia Catalogo Rapido | `shopping` / mobile | 🟢 Supportato | 🟢 Completato | Novembre 2026 |
| **SHOPPING-022** | Inserimento Rapido Prezzi Multi-Scontrino a Cascata (Data & Negozio Desktop/Mobile) & Scrollbar a Scomparsa nelle Liste Spesa Aperte | `shopping` / UI | 🟢 Supportato | 🟢 Completato | Novembre 2026 |
| **SHOPPING-005 / 020** | Finestre Laterali Marchi & Giudizi (Sola Consultazione in Nuovo Prodotto, Editing Inline 👍/👎 + Commento in Dettaglio Prodotto), Spesa Ottimistica a 0ms & Snellimento Catalogo Rapido | `shopping` / fullstack | 🟢 Completato | 🟢 Completato | Novembre 2026 |
| **WEATHER-002** | Sistemazione & Integrazione Completa Meteo Open-Meteo (Desktop & Mobile: 16gg, Storico On-Demand, Striscia Rotante Home Mobile, Viste Agenda, Impostazioni & Modale Full-Page) | `weather` / fullstack | 🟢 Completato | 🟢 Completato | Novembre 2026 |
| **CAL-003** | Copia & Duplicazione Rapida Eventi e Task (Desktop & Mobile, con Scelta Albero Sottotask) | `calendar` / events & tasks | 🟢 Supportato | 🟢 Completato | Novembre 2026 |
| **INFRA-001** | Migrazione Definitiva Infrastruttura: QNAP → Proxmox (Cutover Completato & Proxmox Operativo in Produzione) | `infra` / deploy | 🟢 Completato | 🟢 Completato | Novembre 2026 |
| **TRACKERS-045** | Porting Mobile: Scheda Attori/Registi, Navigazione a Stack Cross-Media & Rating Compatti/Intestazioni Fisse (Stagioni, Episodi, Serie TV & Film) | `trackers` / mobile | 🟢 Supportato | 🟢 Completato | Novembre 2026 |
| **TRACKERS-046** | Barra Liste Adattiva Anti-Sovrapposizione Locandina & Animazione Scorrimento Laterale Sidebar Liste/Amici (Dettaglio Serie TV & Film) | `trackers` / UI | 🟢 Supportato | 🟢 Completato | Novembre 2026 |
| **TRACKERS-019** | Giudizio & Voto Multi-Log alle Singole Stagioni delle Serie TV (Scheda Stagione `i`, Stelle Giallo/Ambra, Range Date, Griglia Voti 2×2, Social & Commenti) | `media` / trackers | 🟢 Completato | 🟢 Completato | Novembre 2026 |
| **BROADCAST-001** | Servizio Messaggistica Broadcast & Avvisi di Sistema (Pop-up Istantaneo Globale, Scheda Admin Riservata `Avvisi & Broadcast`, Modelli Rapidi, Heartbeat Polling 15s & Notifiche Inbox Permanenti) | `admin` / notifications | 🟢 Completato | 🟢 Completato | Novembre 2026 |
| **ADMIN-001** | Centro di Comando Admin / Zero-pgAdmin Console (Sanatoria & Editing Dati Multi-Dominio: Shopping Anagrafiche, Categorie & Tag, Abitudini & Traguardi, Media & Trackers) | `admin` / fullstack | 🟢 Completato | 🟢 Completato | Novembre 2026 |
| **WEATHER-001** | Integrazione Previsioni Meteo MET Norway (Proxy Backend, Finestra Dinamica HomePage, Adesivi Desktop & Mobile con Long Press 600ms, Impostazioni GPS/Città) | `weather` / fullstack | 🟢 Completato | 🟢 Completato | Novembre 2026 |
| **TRACKERS-025** | Ricerca & Filtro Multi-Persona (`AND`/`OR`) per Attori / Registi / Creatori (Film & Serie TV, Web & Mobile), Scheda Persona Cliccabile & Modali Dettaglio Film | `trackers` / fullstack | 🟢 Completato | 🟢 Completato | Novembre 2026 |
| **SHOPPING-021** | Risoluzione Errore 500 Unione Prodotti Spesa (Admin Shopping) & Gestione `passive_deletes` Foreign Key | `shopping` / admin | 🟢 Completato | 🟢 Supportato | Novembre 2026 |
| **TRACKERS-044** | Standardizzazione Suite Liste Personali Mobile (`shared/lists/`) Filtrata per Tracker & Slider Header a Doppio Livello | `trackers` / mobile | 🟢 Supportato | 🟢 Completato | Novembre 2026 |
| **TRACKERS-043** | Rifinitura Scheda Dettaglio Film Mobile, Catalogo & Standardizzazione Recensioni (Film, Serie TV & Episodi) | `trackers` / mobile | 🟢 Supportato | 🟢 Completato | Novembre 2026 |
| **TRACKERS-042** | Riorganizzazione Architetturale Simmetrica Trackers (`shared/`, `series/`, `movies/`), Unificazione Nomenclatura `Tracker*`/`MobileTracker*` & Pulizia Wrapper/File Morti | `trackers` / arch | 🟢 Supportato | 🟢 Completato | Novembre 2026 |
| **TRACKERS-041** | Modale Analytics & Calendario Visioni Mobile Film, Standardizzazione Tracker, EmptyState Universali & Fix Calendario Desktop | `trackers` / stats | 🟢 Supportato | 🟢 Completato | Novembre 2026 |
| **TRACKERS-040** | Centratura Selettore Trackers Mobile (Header Slider) e Struttura Catalogo (Pills & Griglia 3 Colonne) | `trackers` / mobile | 🟢 Supportato | 🟢 Completato | Novembre 2026 |
| **TRACKERS-039** | Modale Piattaforma Universale (Serie TV & Film), Salvataggio DB a 0ms, Ordinamento Alfabetico A-Z & Layout Recensione Episodio Mobile | `trackers` / fullstack | 🟢 Completato | 🟢 Completato | Novembre 2026 |
| **TRACKERS-038** | Motore Ricerca Incrociata Avanzata, Generi a 3 Stati (+/-), Multi-Selezione Anni, Reset Rapido Desktop ("X") & Scrollbar a Scomparsa | `trackers` / fullstack | 🟢 Completato | 🟢 Completato | Novembre 2026 |
| **TRACKERS-037** | Piattaforme Streaming Utente, Fallback Home Film Mobile, Badge Contatore Cataloghi & Sync Provider Serie TV/Film | `trackers` / fullstack | 🟢 Completato | 🟢 Completato | Ottobre 2026 |
| **TRACKERS-036** | Estensione Pulsante & Modale Piattaforme Utente ("Le mie") nel Catalogo Desktop (Film & Serie TV) | `trackers` / UI | 🟢 Completato | 🟢 Completato | Novembre 2026 |
| **TRACKERS-035** | Estensione Sincronizzazione Orari Cinema & Sale su Webpage Desktop (`MoviePage` & `MovieDetailModal`) | `media` / cinema | 🟢 Supportato | 🟢 Completato | Novembre 2026 |
| **TRACKERS-034** | Modulo Cinema & Orari in Sala (ComingSoon), Vetrina "Ora al Cinema", Modale Dettaglio Cinema Full-Screen & Citazioni Centrate Mobile | `trackers` / cinema | 🟢 Supportato | 🟢 Completato | Ottobre 2026 |
| **TRACKERS-033** | Standardizzazione Mobile Film a 2 Pagine, Suite Condivisa Trackers (`shared/`), Ricerca Schermo Intero & Aggiunta Ottimistica a 0ms | `trackers` / mobile | 🟢 Supportato | 🟢 Completato | Ottobre 2026 |
| **TRACKERS-032** | Standardizzazione Catalogo Trackers (`TrackerLibraryShell` & `TMDBMediaCard`) per Serie TV, Film e Futuri Media | `trackers` / UI | 🟢 Supportato | 🟢 Completato | Ottobre 2026 |
| **TRACKERS-031** | Paginazione Progressiva TMDB (Superamento Limite 20 Risultati, `useInfiniteQuery` & Pulsante Centrale) | `trackers` / fullstack | 🟢 Supportato | 🟢 Completato | Ottobre 2026 |
| **TRACKERS-030** | Collegamento Amici & Social Film, Notifiche, Commenti Ottimistici a 0ms e Reset Bozze Recensioni | `trackers` / social | 🟢 Completato | 🟢 Completato | Ottobre 2026 |
| **TRACKERS-029** | Armonizzazione Modale Dettaglio Film & Serie TV (Recensioni, Citazioni al Click, Piattaforme Personali e Dimensioni Rating) | `trackers` / fullstack | 🟢 Completato | 🟢 Completato | Ottobre 2026 |
| **TRACKERS-028** | Standardizzazione Modale Dettaglio Film & Serie TV, Bordo Stato, Linguetta e Scheda Saga Catalogo | `trackers` / UI | 🟢 Supportato | 🟢 Completato | Ottobre 2026 |
| **TRACKERS-027** | Allineamento Catalogo Film alle Serie TV: Rimozione Etichette e Badge Sezioni | `trackers` / UI | 🟢 Supportato | 🟢 Completato | Ottobre 2026 |
| **TRACKERS-026** | Fix Salvataggio Voti Recensioni Episodi Mobile (Touch Coordinate StarRating & Cache 0ms) | `trackers` / mobile | 🟢 Supportato | 🟢 Completato | Ottobre 2026 |
| **TRACKERS-024** | Standardizzazione Finestra Statistiche Media Trackers (Film & Serie TV), Generale, Rewatch & Calendario Boxy | `trackers` / fullstack | 🟢 Completato | 🟢 Completato | Ottobre 2026 |
| **TRACKERS-023** | Standardizzazione Header & Top Cards (Serie TV & Film), Stato "Ottenuto" e Calendario Uscite | `trackers` / fullstack | 🟢 Completato | 🟢 Completato | Ottobre 2026 |
| **FEAT-004 (Film)** | Modulo Film Completo (Catalogo, TMDB ITA/Saghe, Liste Miste, Diario, Statistiche, Mobile) | `trackers` / fullstack | 🟢 Completato | 🟢 Completato | Ottobre 2026 |
| **FEAT-015** | Gestione Saghe di Film (TMDB Collections, Timeline Cronologica & Stato Visione) | `media` / movies | 🟢 Completato | 🟢 Completato | Ottobre 2026 |
| **MOVIES-001..006** | Suite Film Completa (DB, Tipi/Hooks 0ms, Desktop UI, Modale Dettaglio, Statistiche, Mobile UI) | `trackers` / fullstack | 🟢 Completato | 🟢 Completato | Ottobre 2026 |
| **TRACKERS-022** | Calendario Visioni Serie TV (Web & Mobile, Fino a 4 Serie) & Compensazione Scroll Storico Diario Mobile | `trackers` / UI | 🟢 Completato | 🟢 Completato | Ottobre 2026 |
| **TRACKERS-021** | Modalità Inserimento Storico Serie TV (Visioni pregresse senza alterare Binge & Statistiche) | `trackers` / fullstack | 🟢 Completato | 🟢 Completato | Ottobre 2026 |
| **TRACKERS-020** | Timeline Serie TV Senza Uscite Future: Avviso in Cima, Ordine Inverso Passato & Modularità | `trackers` / mobile | 🟢 Supportato | 🟢 Completato | Ottobre 2026 |
| **TECH-009** | Upload Automatico APK su Google Drive & Archiviazione Vecchie Versioni | `build` / deploy | 🟢 Completato | 🟢 Completato | Ottobre 2026 |
| **FEAT-014** | Notifiche per Nuove Liste nei Gruppi Condivisi | `notifications` / social | 🟢 Completato | 🟢 Completato | Ottobre 2026 |
| **AUTH-001** | Sistemazione Finestre e Messaggi di Errore al Login (Countdown 5s, Alert & Protezione Invii) | `auth` / UI | 🟢 Supportato | 🟢 Completato | Ottobre 2026 |
| **HABITS-001** | Recap Mensile: Ripetizioni Multiple (Frazione `Y/X`), Cadenze & Rimozione "gg" | `habits` / UI | 🟢 Completato | 🟢 Completato | Ottobre 2026 |
| **GENERAL-001** | Fix Selezione Orario e Minuti Eventi/Countdown & Unificazione Categorie a "Comune" | `calendar` / UI | 🟢 Completato | 🟢 Completato | Ottobre 2026 |
| **TRACKERS-018** | Controllo Esecuzione Ricerca TMDB Mobile (Bozza Locale `draftFilters`, Avvio Esplicito su Invio o Tasto) | `trackers` / mobile | 🟢 Supportato | 🟢 Completato | Ottobre 2026 |
| **TRACKERS-017** | Icone Freccia Ripristino nei Modali di Ricerca Mobile (Catalogo & Ricerca Approfondita, `RotateCcw`) | `trackers` / mobile | 🟢 Supportato | 🟢 Completato | Ottobre 2026 |
| **TRACKERS-016** | Fix Ancoraggio Diario Mobile Serie TV (`min-h-full` Sezioni Inferiori & Stabilizzazione Asincrona Scroll) | `trackers` / mobile | 🟢 Supportato | 🟢 Completato | Ottobre 2026 |
| **TECH-008** | Risoluzione Errore 500 Aggiunta Serie TV (Pulizia Colonne Legacy DB & Robustezza Migrazioni Alembic) | `trackers` / DB | 🟢 Completato | 🟢 Completato | Ottobre 2026 |
| **TRACKERS-015** | Visualizzazione Media Voto Personale per Singolo Episodio in Stelle (Web Desktop) | `trackers` / UI | 🟢 Completato | 🟢 Completato | Ottobre 2026 |
| **TRACKERS-014** | Sincronizzazione Bidirezionale Serie TV con Bingers (Import/Export CSV/ZIP, Multi-Recensioni, Scala Voti) | `trackers` / sync | 🟢 Completato | 🟢 Completato | Ottobre 2026 |
| **NOTIF-001** | Notifiche su Mobile: Entry Point, Bottom Sheet, Navigazione Diretta & Loading Overlay | `notifications` / mobile | 🟢 Supportato | 🟢 Completato | Ottobre 2026 |
| **TRACKERS-005** | Ottimizzazione Latenza: Aggiornamento Ottimistico Spunta/Rewatch & Citazioni, Audit Notifiche | `trackers` / UI | 🟢 Completato | 🟢 Completato | Ottobre 2026 |
| **TRACKERS-010** | Gestione Serie Abbandonate ("Drop"): Criteri, Azioni & Ripristino | `trackers` / UI | 🟢 Completato | 🟢 Completato | Ottobre 2026 |
| **TRACKERS-007** | Ordinamento & 4 Aree Tematiche Serie TV Web Desktop (Griglie Separate) | `trackers` / UI | 🟢 Completato | 🟢 Completato | Ottobre 2026 |
| **UI-003** | Sostituzione Pulsante "Reset Filtri" con Freccia (Serie TV Web Desktop) | `trackers` / UI | 🟢 Completato | 🟢 Completato | Ottobre 2026 |
| **TRACKERS-008** | Riorganizzazione 3 Pagine Serie TV Circolari, Diario Puntate Viste, Gestione Rewatch & Mobile | `trackers` / mobile | 🟢 Completato | 🟢 Completato | Ottobre 2026 |
| **TRACKERS-013** | Restyling Modale Liste Personali Mobile ("Le mie liste"), Ordinamento 2 Frecce & Tasto "+" | `trackers` / mobile | 🟢 Completato | 🟢 Completato | Ottobre 2026 |
| **SHOPPING-019** | Inserimento Nuovo Brand e Nuovo Fornitore dalla Data Grid Lotti | `shopping` / admin | 🟢 Completato | 🟢 Completato | Ottobre 2026 |
| **SHOPPING-018** | Tracciamento Brand nei Lotti Spesa & Risoluzione Ambiguità Multi-Marca | `shopping` / DB | 🟢 Completato | 🟢 Completato | Ottobre 2026 |
| **TRACKERS-012** | Restyling Catalogo Mobile ("Le tue serie"), 4 Aree Tematiche & Ricerca Dedicata | `trackers` / mobile | 🟢 Completato | 🟢 Completato | Ottobre 2026 |
| **TRACKERS-011** | Modale Statistiche Serie TV Mobile a Schermo Intero & Scorrimento Continuo | `trackers` / mobile | 🟢 Completato | 🟢 Completato | Ottobre 2026 |
| **TRACKERS-009** | Restyling Seconda Pagina / Dashboard Serie TV Mobile, Banner Orizzontali & Collage Liste | `trackers` / mobile | 🟢 Completato | 🟢 Completato | Ottobre 2026 |
| **TRACKERS-006** | Mobile TV Episode Fullscreen Detail, Quotes & Reviews Redesign, Action Buttons | `trackers` / mobile | 🟢 Completato | 🟢 Completato | Ottobre 2026 |
| **TRACKERS-004** | Analisi Date di Uscita Italiane vs TMDB (Chiuso: non supportato da API TMDB) | `trackers` / API | ❌ Chiuso | ❌ Chiuso | Ottobre 2026 |
| **TRACKERS-002** | Mobile TV Series Detail Modal, Bottom Drawers & Gestione Liste | `trackers` / mobile | 🟢 Completato | 🟢 Completato | Settembre 2026 |
| **TRACKERS-001** | Mobile TV Series Timeline & Restyling Card Episodi | `trackers` / mobile | 🟢 Completato | 🟢 Completato | Settembre 2026 |
| **FEAT-004 (Serie)**| Modulo Serie TV Completo (Catalogo, TMDB, Liste, Diario, Statistiche, Amici) | `media` / social | 🟢 Completato | 🟢 Completato | Ottobre 2026 |
| **FEAT-012** | Pagina di Avvio Pinnata / Selezione Landing Page Predefinita | `settings` / UI | 🟢 Completato | 🟢 Completato | Ottobre 2026 |
| **TECH-001** | Controllo & Ottimizzazione Bundle APK Android (Code-Splitting) | `build` / APK | 🟢 Completato | 🟢 Completato | Settembre 2026 |
| **SHOPPING-017** | Marche, Prezzi e Storico Acquisti nell'Inserimento Rapido Catalogo Spesa | `shopping` / catalog | 🟢 Completato | 🟢 Completato | Ottobre 2026 |
| **SHOPPING-016** | Micro Split-Pill Valutazione Brand, Pareggiamento Colonne Data Grid & Snellimento Scontrini | `shopping` / admin | 🟢 Completato | 🟢 Completato | Ottobre 2026 |
| **SHOPPING-015** | Calcolo Inverso da Prezzo Unitario nelle Pagine Amministrative | `admin` / shopping | 🟢 Completato | 🟢 Completato | Ottobre 2026 |
| **SHOPPING-014** | Supporto Universale Separatori Decimali (Virgola e Punto) & Regola d'Oro | `core` / UI | 🟢 Completato | 🟢 Completato | Ottobre 2026 |
| **SHOPPING-013** | Valutazione & Opinioni sui Marchi dei Prodotti (Opzione C - 👍/👎) | `shopping` / catalog | 🟢 Completato | 🟢 Completato | Ottobre 2026 |
| **SHOPPING-012** | Hub Amministrazione Desktop con Data Grid Spesa, Eventi e Attività | `admin` / shopping | 🟢 Completato | 🟢 Completato | Ottobre 2026 |
| **SHOPPING-011** | Gestione ed Editing Rapido Scontrini della Sessione in Corso | `shopping` / admin | 🟢 Completato | 🟢 Completato | Ottobre 2026 |
| **SHOPPING-010** | Precisione Quantità e Pesature Spesa a 3 Decimali (NUMERIC 12,3) | `shopping` / DB | 🟢 Completato | 🟢 Completato | Ottobre 2026 |
| **SHOPPING-009** | Allineamento "Mazzo di Carte" Cross-Dominio & Rimozione Limiti Catalogo | `core` / shopping | 🟢 Completato | 🟢 Completato | Ottobre 2026 |
| **SHOPPING-008** | Refactoring Catalogo Prodotti, Tabella Ponte N:N con Note & Compattazione DB | `shopping` / DB | 🟢 Completato | 🟢 Completato | Ottobre 2026 |
| **SHOPPING-007** | Inserimento Rapido Catalogo & Selezione Multipla Spesa (Sposta/Copia/Elimina) | `shopping` / UI | 🟢 Completato | 🟢 Completato | Ottobre 2026 |
| **SHOPPING-006** | Ordinamento Intuitivo Unità di Misura Spesa (Canoniche + Alfabetico Comune) | `shopping` / UI | 🟢 Completato | 🟢 Completato | Ottobre 2026 |
| **FEAT-002** | Gestione Inventario Spesa, Inserimento Prezzi & Lotti (`inventory_batches`) | `shopping` | 🟢 Completato | 🟢 Completato | Settembre 2026 |
| **SEED-001** | Pulizia Dati Seed Prodotti (Disaccoppiamento Brand e Catalogo Asettico) | `shopping` / seed | 🟢 Completato | 🟢 Completato | Ottobre 2026 |
| **SEED-002** | Snapshot & Dump Completo Seeds CSV (7 file, N:N Brand, Precisione Decimali) | `admin` / seeds | 🟢 Completato | 🟢 Completato | Ottobre 2026 |
| **BACKUP-001** | Backup & Restore Generale Database su NAS Storage (40 tabelle, JSON.GZ) | `admin` / backup | 🟢 Completato | 🟢 Completato | Ottobre 2026 |
| **BACKUP-002** | Strategia 3-2-1: Backup Automatico Proxmox, Retention FIFO (Max 2 copie) e Replica NAS QNAP | `admin` / backup | 🟢 Completato | 🟢 Completato | Novembre 2026 |
| **CORE-001** | Refactoring Globale & Pulizia Architetturale (0 any, 19 domini) | `core` / arch | 🟢 Completato | 🟢 Completato | Ottobre 2026 |
| **CORE-002** | Refactoring Continuo, Modularità & Cleanup Codice (File <300 righe) | `core` / arch | 🟢 Completato | 🟢 Completato | Ottobre 2026 |
| **REBRAND-001** | Rebranding App con Nome "Vita" e Nuova Icona Applicazione | `brand` / UI | 🟢 Completato | 🟢 Completato | Ottobre 2026 |
| **MEDIA-001** | Upload Foto Dispositivo, Caching URL, GIF As-Is & WebP | `media` / storage | 🟢 Completato | 🟢 Completato | Settembre 2026 |
| **CAL-001** | Sincronizzazione Timezone Google Calendar (+2h fix) & Preselezione Data | `calendar` / mobile | 🟢 Completato | 🟢 Completato | Settembre 2026 |
| **FEAT-007** | Sistema Amicizie & Condivisione Recensioni (Social/Sharing Network) | `social` / media | 🟢 Completato | 🟢 Completato | Ottobre 2026 |
| **FEAT-008** | Sistema Segnalazione Errori, Feedback & Bug Report (Telemetria & Admin) | `support` / feedback | 🟢 Completato | 🟢 Completato | Ottobre 2026 |
| **OFFLINE-001** | Modalità Offline-First & Sincronizzazione Differita (Outbox Sync) | `sync` / mobile | 🟢 Completato | 🟢 Completato | Ottobre 2026 |
| **UI-001** | Selezione Multipla nella Versione Mobile (Spesa e Agenda) | `mobile` / UI | 🟢 Completato | 🟢 Completato | Settembre 2026 |
| **TECH-002** | Spostamento Tasto Switch in Impostazioni / Danger Zone | `routing` / UI | 🟢 Completato | 🟢 Completato | Settembre 2026 |
| **TECH-003** | Persistenza Volume Uploads su Docker NAS | `build` / docker | 🟢 Completato | 🟢 Completato | Ottobre 2026 |
| **TECH-004** | Reverse Proxy Nginx, Routing API & Crash AppShellLayout (Docker) | `build` / docker | 🟢 Completato | 🟢 Completato | Ottobre 2026 |
| **TECH-005** | Risoluzione 502 Bad Gateway NAS & Automated Docker Smoke Test | `build` / docker | 🟢 Completato | 🟢 Completato | Ottobre 2026 |
| **TECH-006** | Allineamento Migrazioni Alembic DB Produzione (NAS) & Fix Login 500 | `build` / db | 🟢 Completato | 🟢 Completato | Ottobre 2026 |
| **TECH-007** | Configurazione TMDB Produzione NAS & Fix 500 Ricerca Serie | `build` / NAS | 🟢 Completato | 🟢 Completato | Ottobre 2026 |

---

## 🛡️ 0. Amministrazione, Infrastruttura, Sanatoria & Data Management

### [PERF-005 / PERF-006 / PERF-007] Stabilità Serie TV, Gesti Android, Resilienza Servizi Esterni, Guardie UI, Paginazione & Privacy Admin, Backup Riservati & Test Regole (🟢 Completato — v15.9.19)
- **Blocco 1 — Serie TV & Gesti Android**: coda `pendingByEpisode` + rollback chirurgico della sola spunta fallita e 1 solo riallineamento finale (anche offline/dopo chiusura forzata); confronto shadow `user_series_progress` su snapshot unico `REPEATABLE READ READ ONLY` (con rilascio immediato sessione pool, dirty anteriori registrate come errori reali e contatore salti concorrenti in Admin); Home Serie TV riancorata deterministicamente su *"I prossimi da guardare"* via `ResizeObserver` (preservando la posizione da dettaglio storico, assenza `< 60s` e durante scroll/inerzia); `MainActivity.java` con `WindowInsetsCompat.Type.systemGestures()` + `touchSwipeGuard.ts` e `onTouchCancel` su tutte e 11 le superfici swipe mobile (compatibile 3 pulsanti).
- **Blocco 2 — `PERF-005` Resilienza Servizi Esterni**: nuova tabella additiva `external_service_cache` (`i7d8e9f0a1b2`) + `external_cache.py` (RAM + PostgreSQL, single-flight, LRU); Meteo Open-Meteo filtrato da ore/giorni passati `Europe/Rome` con limite `24h`, Cinema ComingSoon con validità stretta giornaliera, Google Calendar migrato a `httpx.Client` con sincronizzazione atomica anti-duplicati e pulizia cache su scollegamento/eliminazione account.
- **Blocco 3 — `PERF-006` Caricamenti, Abitudini & Rete Multi-Dispositivo**: `GET /habit-log/page` a cursore keyset (`O(1)`) mantenendo streak/totali/calendari sull'intero storico (`GET /sync/year` esteso all'intero anno); `useQueryLoadGuard` + `QueryLoadIssueBanner` su tutti i modali e Archivio Spesa; `refetchOnWindowFocus: false` globale in `main.tsx` + `useCrossDeviceResumeSync` (`≥ 60s`, rimando su outbox/mutazioni, rollover a mezzanotte su *"oggi"* e aggiornamento immediato amici).
- **Blocco 4 & 4B — `PERF-007` Griglie Admin Paginate & Privacy Estesa**: `GET /admin/events/page`, `/admin/tasks/page`, `/feedback/reports/page` (rimosso `.offset()`, indici compositi `j8e9f0a1b2c3`, KPI SQL); mascheramento lato server `"***"` anti-deduzione su Eventi, Attività (nuovi e legacy), Abitudini/Routine, Countdown, Liste Media private, Citazioni TV/Film e note personali acquisti Spesa; blocco `403` su modifica testi altrui, cambio `user_id`/proprietario, categorie cross-utente, gruppi non orfani e visibilità liste private; eliminazione multipla allineata a quella singola con riepilogo proprietari senza titoli.
- **Blocco 5 — Backup Riservati, Eliminazione Eventi, Audit & Test Automatici**: dependency `require_backup_admin` (controllo per `id`, default `1,2` configurabile via `PRIVILEGED_BACKUP_ADMIN_IDS`) sui 7 endpoint backup/restore/seed + blocco `403` contro modifiche/reset/disattivazione/purge degli account protetti e UI nascosta; conteggio attività collegate nelle conferme di eliminazione Eventi (Admin via CTE ricorsiva `O(1)` e vista personale, senza titoli); fix anti-SSRF e streaming cap 25 MB su `POST /media/fetch-url`; suite guardie automatiche `test_performance_rules_guard_v15_9_19.py` e `performanceRulesGuard.test.tsx`; aggiornamento `docs/PERFORMANCE_GUIDE.md`, `AGENTS.md` e `GEMINI.md`.

### [PRIV-001] Privacy & Permessi Cross-Utente (🟢 Completato — v15.9.18)
- **Giudizi Marche Personali (`shopping_user_brand_judgments`)**: migrazione additiva `g5b6c7d8e9f0` + backfill verificato in produzione dei 6 giudizi storici (`2` ad `admin`, `4` a `marcello`), isolamento stretto per utente e retrocompatibilità per client `v15.9.17`.
- **Catalogo Spesa Protetto**: creazione negozi/marche consentita a tutti, modifica/unione/scollegamento/eliminazione riservati agli Admin (`403` server + UI nascosta + gestione `403` in coda offline) e fix bypass rinomina prodotto su `PATCH /shopping/inventory-batches/{id}`.
- **Notifiche, Push, Messaggi & Commenti**: migrazione additiva `h6c7d8e9f0a1` (`dismissed_by_recipient_at`, `parent_interaction_id`), titoli autorizzati su inbox e push, blocco tipi di sistema su `POST /interactions`, isolamento copia destinatario (mittente bloccato anche sugli effimeri), messaggi/commenti/inviti solo tra amici accettati e cestino eliminazione commenti sotto le recensioni (rimozione commento + notifiche/menzioni senza toccare i commenti eliminando dalla campanella).

### [INFRA-011] Sistema Backup Completo, Cifratura Off-Site `age`/`rclone` & Disaster Recovery (🟢 Completato — v15.9.17.1 solo-server)

#### 📋 Descrizione & Funzionalità Implementate
- **Doppio Formato Completo & Integrità (`auto_backup.sh`, `backend/core/backup_manager.py`, `backup_restore.py`, `scripts/backup_ops_helper.py`, `backup_remote_sync.py`)**:
  - `pg_dump --format=custom --compress=6` (`.dump`, `4,45 MB` reali in produzione) verificato subito con `pg_restore --list`, affiancato da `.json.gz` integrale (reflection di tutte le `62` tabelle e colonne fisiche inclusa `alembic_version`, in transazione coerente `REPEATABLE READ` senza salti silenziosi e con restore FK auto-referenziali in 2 passaggi) e `.sha256`.
  - Conservazione `14` daily / `8` weekly / `12` monthly in locale, NAS QNAP (`smbclient`) e Google Drive (`rclone` con client OAuth dedicato "In produzione", scope `drive.file`, eliminazioni **solo nel Cestino** `--drive-use-trash=true`), con permessi `700`/`600`, rotazione solo dopo verifica e guardia dimensione (`>= 50%`, quarantena `*.suspect`) e protezione categorica di `pre_v15_9_*` e `conserva_*`.
  - Cifratura lato server con **`age`** a sola chiave pubblica classica X25519 (`/opt/vita/backup.age.pub`, `63 B`, `chmod 600`; chiave privata salvata solo nel Gestore Password dell'utente, mai sul server) per DB, `uploads/` e bundle segreti cifrato in `/dev/shm` (`.env`, Firebase, `docker-compose.proxmox.yml`, `crontab`); NAS e Drive eseguiti in modo indipendente.
- **Avvisi, Controllo Mensile & Collaudo Reale in Produzione (`backend/core/backup_watchdog.py`, `verify_backup_restore.sh`, `verify_restore_parity.py`, `docs/DISASTER_RECOVERY_GUIDE.md`)**:
  - Notifica `SYSTEM_ALERT` + Push Android per fallimenti su ogni fase, watchdog giornaliero `09:00 Europe/Rome` (`> 48h` senza backup locale/NAS/Drive, deduplicato su `reminder_dispatches`, 0 migrazioni) e supporto opzionale `BACKUP_HEALTHCHECK_URL`.
  - `verify_backup_restore.sh` (cron mensile `0 4 2 * *` UTC) ripristina automaticamente l'ultimo `.dump` in un container `postgres:17-alpine` isolato (`--network none`) con `--clean --if-exists --no-owner --no-privileges`.
  - Collaudo end-to-end riuscito in produzione: backup `daily` + `weekly` verdi su locale/NAS/Drive, confronto 1:1 `verify_restore_parity` contro `family-smart` (parità esatta su `62` tabelle, `250` indici, `276` vincoli, `10` trigger, `10` funzioni, permessi ruoli), download reale da Google Drive + decifratura dal Gestore Password + ripristino da zero in PG17 sul PC (`62` tabelle, `f4a5b6c7d8e9`, `10` trigger), nuovo `crontab` UTC senza sovrapposizioni con il job Serie TV `04:15`, e guida [`docs/DISASTER_RECOVERY_GUIDE.md`](file:///c:/Users/Fabrizio/Desktop/app/smart/v14/docs/DISASTER_RECOVERY_GUIDE.md) valida anche su PC nuovo senza Proxmox né NAS.

---

### [TECH-011 / PERF-003 / PERF-004 / SHOPPING-004] Server Non-Bloccante (`v15.9.16`), Spesa Scalabile & Privacy Pool Prezzi, Ricerca per Brand & Vista Anno Unificata (`v15.9.17`) (🟢 Completato)

#### 📋 Descrizione & Funzionalità Implementate
- **Server Non-Bloccante & Concorrenza (`v15.9.16` solo-server, `TECH-011`)**: conversione/isolamento delle `45+` route `async def` con DB sincrono (`def` / `asyncio.to_thread`, mantenendo `9` route Serie TV in allowlist durante la prova `shadow`), autenticazione con sessione effimera immediata, gate asincrono sessioni DB + `QueuePool` verificato sotto `100` richieste concorrenti con `/health` sempre rapido, lock per chiave ref-counted, test di doppio tocco reale su PG17 e test statico `test_async_db_guard_v15_9_16.py`. *(Nota operativa permanente: mai aumentare `--workers` Uvicorn senza estrarre prima i job del `lifespan`.)*
- **Spesa Scalabile, Privacy Pool Prezzi & Bulk per Differenza (`v15.9.17`, `PERF-003` + Blocco B2)**: migrazione additiva `f4a5b6c7d8e9` (3 indici `inventory_batch`), storico scontrini a cursore cifrato `HKDF-SHA256` (`-91%` payload, totali e `"Scontrini di oggi"` in `Europe/Rome` lato server, esclusione IndexedDB con outbox offline preservata), pool prezzi comune anonimizzato server-side (`YYYY-MM`, ID negativi opachi biunivoci, blocco `403` scritture altrui, prezzi separati da eliminazioni di articoli/liste/gruppi), rimozione `lazy="selectin"` e `bulk-delete` / `bulk-move` / `bulk-copy` **per differenza** in una singola transazione.
- **Vista Agenda Anno Unificata (`v15.9.17`, `PERF-004`)**: endpoint unificato `GET /sync/year` (`1` sola GET all'apertura al posto di `18`, `AbortSignal`, prefetch differito, overlay con `"Riprova"` anti-race) e soglia 90gg task in `Europe/Rome`.
- **Ricerca Prezzi per Brand nel Dettaglio Prodotto (`v15.9.17`, `SHOPPING-004`)**: `GET /shopping/products/{id}/price-insights`, selettore "Personale / Community" (dropdown Desktop, tab a sottolineatura + pressione prolungata Mobile), ricerca su tutto lo storico, viste "Per Brand" / "Cronologico" con miglior prezzo su unità omogenee (esclusi `0 €`), giudizio marca tramite `getBrandJudgmentForDisplay` e fix freeze paginazione Archivio.

---

### [INFRA-008 & INFRA-004] Build APK Android `release`, Firma Montata `:ro` Fuori da Git/Docker & Guardia `versionCode` Monotona (🟢 Completato — v15.9.15)

#### 📋 Descrizione & Funzionalità Implementate
- **Passaggio da `assembleDebug` ad `assembleRelease` In-Place (`build.gradle`, `Dockerfile.apk-builder`, `android_release_helper.ps1`)**:
  - Compilazione APK Android in modalità `release` (`android:debuggable="false"`, `minifyEnabled false`) mantenendo invariati `applicationId` (`"com.smartagenda.app"`) e certificato `smartagenda.keystore` (`CN=SmartAgenda`, SHA-256 `6926e668d91bceb14096f1f9d92028d391cd366136e9d4626db9103bd68dee15`), così da aggiornare in-place l'app installata (`v15.9.13.2`) preservando login, cache IndexedDB e outbox offline.
- **Segreti di Firma Fuori da Git e Fuori dai Layer Docker**:
  - Rimosse `storePassword` e `keyPassword` da `frontend/android/app/build.gradle`; introdotto `frontend/android/keystore.properties.example` con soli placeholder e lettura da `frontend/android/keystore.properties` ignorato da `.gitignore` e `frontend/.dockerignore`.
  - `Dockerfile.apk-builder` snellito alla sola toolchain SDK/JDK senza `COPY . .`; a runtime `build_apk.ps1` e `build_all.ps1` montano `keystore.properties` e `smartagenda.keystore` in **sola lettura (`:ro`)**, verificando che `apk-builder` contenga `0` file keystore/segreti nei layer e che i mount `:ro` non siano scrivibili.
  - Svuotata completamente `LEGACY_TRACKED_ALLOWLIST` in `scripts/scan_secrets.py` (`0` eccezioni legacy anche con `--strict`).
- **Guardia `versionCode` Strettamente Crescente & Rollback d'Emergenza**:
  - Sostituito il calcolo statico basato sulla sola Major (`15`) con `apkVersionCode` monotono in `frontend/public/version.json` incrociato via `aapt2 dump badging` con tutti gli APK presenti in `apk/`: incremento automatico `+1` a ogni APK pubblicato (`15 → 16` per `v15.9.15`) e blocco immediato pre-build se `newVersionCode <= previousMax`, con parametro `-VersionCode` documentato per eventuali rollback d'emergenza.
- **Chiusura `INFRA-004` (*"Vita TEST"*)**: archiviata come **Non prevista**, poiché i collaudi di sviluppo su smartphone avvengono tramite browser mobile collegato all'ambiente isolato `test-smart`.

---

### [TRACKERS-068 / TRACKERS-069] Split Catalogo Film, Statistiche Film SQL `Europe/Rome`, Notifiche Paginate & Resilienza TMDB 24h (🟢 Completato — v15.9.13)

#### 📋 Descrizione & Funzionalità Implementate
- **Catalogo Film `1:1` Leggero & Dettaglio On-Demand (`movie_summary_loader.py`, `tag_reviews_service.py`, `movieCacheUpdates.ts`, `persisterDetailLru.ts`)**:
  - `GET /trackers/movies/summary` in 3 query SQLAlchemy Core scalari `O(1)` (`971,6 → 306,3 KB` GZip `-68,5%` su `dana.darc` `762` film; `86,5 → 29,1 KB` GZip `-66,4%` su `fap_distro` `73` film), con `my_rating` come media aritmetica dei log votati, `viewing_platforms`, `review_tags` conteggiati e `GET /trackers/tags/{id}/reviews` on-demand.
  - Scheda `movie-detail` su chiave isolata `['trackers', 'movie-detail', tmdbId]` con persistenza offline 7 giorni (LRU 25 schede in IndexedDB) e risposte canoniche `0 GET` sulle spunte visto/log senza coda FIFO.
- **Statistiche & Calendario Visioni Film SQL `O(1)` in `Europe/Rome` (`movie_stats_queries.py`, `movie_stats_service.py`, `movie_stats_aggregators.py`)**:
  - `GET /trackers/movies/stats`, `/full-stats` (2 query scalari costanti) e nuovo `GET /trackers/movies/watch-calendar` (1 query scalare) con `JOIN user_movie_tracking` (esclusione film rimossi), fuso `ZoneInfo("Europe/Rome")` senza `AT TIME ZONE` in SQL ed esclusione delle mezzanotti sintetiche (`00:00:00.000 UTC` / `Europe/Rome`) da `viewing_habits.by_hour`.
- **Notifiche Paginate, Cache 24h TMDB Anti-500 & Bonifica Import Film (`e3f4a5b6c7d8`, `tmdb_resilience.py`, `bingers_movie_resolver.py`, `movie_placeholder_cleanup.py`)**:
  - Campanella con `limit=50` e `staleTime` 3 min, hook `useCreateInteractionMutation` separato dai 5 tab recensioni e paginazione keyset `before_id` + pulsante `"Mostra precedenti"` in `/archivio/notifiche` (`ix_interactions_recipient_created_id`).
  - Cache duale RAM + tabella `config` (`24h` + fallback stale-on-error anti-500) per generi e provider TMDB (Film e Serie TV), `TMDB_TIMEOUT` uniforme, `format_tmdb_error` nei log di backfill, prevenzione film segnaposto/FK error in Bingers e Letterboxd e bonifica una tantum post-deploy Opzione 5A eseguita e verificata in produzione (script una tantum rimossi nella pulizia `v15.9.19`).

---

### [TRACKERS-066] Riscrittura SQL `O(1)` Statistiche Serie TV (`full-stats`), Esclusione Serie Rimosse & Allineamento `Europe/Rome` (🟢 Completato — v15.9.12)

#### 📋 Descrizione & Funzionalità Implementate
- **Riscrittura SQL `O(1)` Senza Idratazione ORM (`series_stats_queries.py`, `series_stats_rewatch_queries.py`, `series_stats_temporal.py`, `series_stats_service.py`)**:
  - `GET /trackers/series/full-stats` riscritto in **8 query SQL aggregate costanti (`O(1)`)** compatibili PostgreSQL 17 e SQLite 3, zero `AT TIME ZONE` in SQL e zero caricamento di oggetti ORM `TMDBEpisode` / `UserEpisodeLog`.
  - **Misure A/B a 3 giri alternati su PG17 `test-smart` (parità `21/21` campi bit-per-bit)**: su `dana.darc` (`216` serie / `10.489` visioni) `5.556,9 → 752,6 ms` (`-86,5%`, `7,38×`, RAM `44,8 → 0,5 MB`); su `stress_series` (`1.500` serie / `100.000` episodi / `80.500` visioni) `26.712,5 → 1.956,6 ms` (`-92,7%`, `13,65×`, `< 2.000 ms` anche in Wi-Fi, RAM `295,1 → 6,9 MB`).
- **Esclusione Serie Rimosse dalla Libreria (`repository.py` + `series_stats_queries.py`)**:
  - `INNER JOIN user_series_tracking` applicato sia a `GET /trackers/series/stats` sia a `GET /trackers/series/full-stats`, allineando tutti i contatori a Diario e Catalogo pur preservando i log grezzi nel database.
- **Fuso Orario `Europe/Rome` & Esclusione Mezzanotti Sintetiche**:
  - Raggruppamento per ora UTC in SQL + conversione Python `ZoneInfo("Europe/Rome")` (ora legale inclusa) su `viewing_habits`, `time_trend`, `personal_records`, `graveyard.abandoned_date`, `watchlist_forecast` e confini `start_date`/`end_date` (`rome_day_bounds_utc`), escludendo da `viewing_habits.by_time` le sole mezzanotti sintetiche (`00:00:00.000000` UTC o `Europe/Rome`).

---

### [TRACKERS-067] Tabella Progressi Serie TV `O(1)` (`user_series_progress`), Modalità Shadow & Diagnostica Admin (🟢 Completato — v15.9.11)

#### 📋 Descrizione & Funzionalità Implementate
- **Schema Additivo & 10 Trigger Minimali di Dirty Marking (`c1d2e3f4a5b6`, `progress_models.py`, `progress_triggers_ddl.py`)**:
  - Tabella `user_series_progress` con **soli fatti indipendenti dal calendario** (contatori episodi regolari, minuti visti, `last_watched_at`, primo episodio non visto + `air_date`, stato rewatch, sentinelle `regular_max_air_date` / `regular_undated_count`, `episode_platforms` in `JSON` compatibile `SQL_ASCII`), così il passaggio della mezzanotte `Europe/Rome` non invalida mai la tabella.
  - 10 trigger statement-level con transition tables (`IS DISTINCT FROM` sulle sole colonne rilevanti: `0` righe dirty su sync TMDB invariata, marcatura `OLD + NEW` sugli spostamenti, `ON DELETE SET NULL` delle piattaforme coperto da `AFTER UPDATE` sui log) e doppio interruttore d'emergenza (GUC in RAM `vita.progress_triggers_enabled` + CLI `series_progress_triggers_ctl.py --status|--disable|--enable`).
- **Lettura `O(1)`, Concorrenza, Modalità Shadow & Fallback Anti-500 (`series_progress_store.py`, `series_progress_reader.py`)**:
  - Coordinamento letture parallele `/series/summary` + `/diary/next` con `pg_try_advisory_xact_lock(20261511, user_id)` e `lock_timeout = 3s` non bloccante (in caso di scadenza calcola in RAM senza errori e senza cancellare i dirty).
  - Modalità `shadow` predefinita a `now_utc` condiviso con logging deduplicato per `(rome_day, user_id, series_tmdb_id)`, fallback automatico `table → legacy` anti-500 su qualsiasi errore, pulizia orfani immediata in lettura e job notturno di coerenza alle `04:15 Europe/Rome` (`series_progress_jobs.py`) + CLI `backfill_series_progress.py`.
  - **Misure A/B su PostgreSQL 17 `test-smart` (0 differenze bit-per-bit)**: su `dana.darc` (`216` serie) `summary` `463,8 → 228,1 ms` (`-50,8%`) e `diary/next` `229,2 → 82,1 ms` (`-64,2%`); su `stress_series` (`1.500` serie / `100.000` ep / `80.500` log) `summary` `2.360,8 → 1.210,8 ms` (`< 2 s`) e `diary/next` `1.207,7 → 392,3 ms` (`< 500 ms`, `3,08×`).
- **Pannello Diagnostico Admin Desktop (`AdminSeriesProgressCard.tsx`, `series_progress_router.py`)**:
  - Riquadro *"Progressi Serie TV"* in *Admin → Diagnostica & System Health* con stato dei 10 trigger, copertura tabella, differenze Shadow (7gg/30gg), contatore fallback, ultimo controllo `04:15`, checklist a 5 punti `Shadow → Table`, pulsante *"⚡ Popola / Verifica Ora"* e cambio modalità runtime con conferma inline.

---

### [INFRA-009] Deploy/Rollback Sicuro Proxmox, Disattivazione Config QNAP & Nuovo DB `test-smart` su PG17 (🟢 Completato — v15.9.10.1)

#### 📋 Descrizione & Funzionalità Implementate
- **Entrypoint Backend Sicuro & Deploy Zero-Downtime (`container_entrypoint.py`, `deploy_proxmox.sh`, `rollback_proxmox.sh`)**:
  - Attesa automatica del database fino a 60s ai riavvii del server Proxmox, mascheramento credenziali nei log `[BOOT]`, pre-flight `--migrate-only` prima dello switch dei container (il vecchio container resta attivo se una migrazione fallisce), tag `:previous` automatici e `rollback_proxmox.sh` istantaneo supportato dalla modalità `[BOOT][COMPAT]` (migrazioni Expand/Contract).
- **Messa in Sicurezza Configurazioni QNAP & Nuovo `test-smart` Isolato su Proxmox PG17 (`setup_test_smart_proxmox.py`)**:
  - Disattivati `prod.bat`, `alembic-prod.bat` e i vecchi file `.ini`/`.env.prod` che puntavano al QNAP dismesso, con blocco esplicito e messaggio chiaro; unificato il flusso di lavoro sulla sola cartella principale (`main`, senza `git worktree`).
  - Creato su PostgreSQL 17 (`192.168.11.15:5432`) il database `"test-smart"` (`SQL_ASCII`, copia 1:1 delle 58 tabelle di produzione) con proprietario dedicato non-superuser `vita_test`, `REVOKE CONNECT, TEMPORARY ON DATABASE "family-smart" FROM PUBLIC` verificato con prove reali di isolamento e doppia guardia `(current_database() == 'test-smart' AND current_user == 'vita_test')` + guardia oraria `22:00–08:00` su `alembic-test.bat` e script di stress.

---

### [PERF-002] Turbo Serie TV, Stress Test 100k Episodi & Calendario Visioni Raggruppato (🟢 Completato — v15.9.9.1 & v15.9.10)

#### 📋 Descrizione & Funzionalità Implementate
- **Robustezza Code Spunte, Sync Offline & Pagine Storico Import (`v15.9.9.1`)**:
  - Regola `dirtyAfterError` sulle code spunte episodio per serie (preservate le spunte successive in caso di errore singolo con refetch mirato a fine coda), rimozione da IndexedDB delle schede `series-detail` coinvolte nell'Outbox offline e query scalare leggera sulle pagine `intra_day` dello storico Diario (da ~2,8s a poche decine di millisecondi nei giorni con migliaia di visioni importate).
- **Stress Test 100k Episodi, Indici SQL, Query Core Scalari & Calendario Visioni (`v15.9.10`, migrazione `9f10b2c4e6a8`)**:
  - Suite riproducibile `stress_seed_series.py` / `stress_cleanup_series.py` (`stress_series`: `1.500` serie, `100.000` episodi, `80.500` visioni incluso giorno da `20.000` episodi) e formalizzazione in `AGENTS.md`, `GEMINI.md` e `TRACKERS_STYLE_GUIDE.md` dei principi di scalabilità per grandi volumi.
  - Indice `UNIQUE (user_id, series_tmdb_id)` con guardia anti-duplicati, indice covering `(user_id, episode_id, watched_at)`, query SQLAlchemy Core senza idratazione ORM + serializzazione Pydantic v2 `TypeAdapter.dump_json`, prima pagina Diario portata a query costanti `O(1)` (`24 → 6` query) e `/series/watch-calendar` scalare con raggruppamento espandibile per serie (`CALENDAR_DAY_GROUP_THRESHOLD = 25`) su Desktop e Mobile.

---

### [TRACKERS-064] Split Catalogo Serie TV, Diario Paginato & Persistenza Per-Query (🟢 Completato — v15.9.8 & v15.9.9)

#### 📋 Descrizione & Funzionalità Implementate
- **Split Backend Serie TV & Indici SQL (`series_progress.py`, `series_summary_loader.py`, `diary_cursor.py`, `diary_service.py`, migrazione `a9f8e7d6c5b4`)**:
  - `GET /trackers/series/summary`: riepilogo leggero senza episodi, trama o `season_logs`, con `credits_summary` compattato a `{id, name}` e contatori/prossimo episodio calcolati lato DB in query batch costanti (`725,7 KB GZip` / `6 MB raw` → **`111,4 KB GZip`** / `438 KB raw` su 216 serie e 14.719 episodi).
  - `GET /trackers/diary/next` + `GET /trackers/diary/history?cursor=...&limit=30|50`: apertura Diario Mobile in **`8,9 KB GZip`** totali (`0,044 ms` con `Index Scan` su `ix_tv_ep_logs_user_watched`) e cursore ibrido `before_day` + `intra_day` allineato 1:1 con `sortDiaryWatchedHistory` (tetto `MAX_PAGE_ITEMS = 120`, zero inserimenti a metà lista anche nei giorni di import Bingers da 2.200+ episodi, confini mezzanotte `Europe/Rome` calcolati in Python).
  - `GET /trackers/series/watch-calendar`: endpoint dedicato per il Calendario Visioni Serie TV.
  - Risposte canoniche sulle mutazioni episodio (`TVEpisodeMutationResponse`: `series_summary`, `diary_entry`, `history_entry`, `removed_log_id`) mantenendo intatto `GET /trackers/series` legacy fino alla `v15.10`.
- **Frontend Multi-Cache, Code FIFO per Serie & Offline (`seriesKeys.ts`, `seriesCacheUpdates.ts`, `seriesEpisodeQueue.ts`, `indexedDbPersister.ts`)**:
  - Migrati tutti i consumatori Mobile e Desktop a `useSeriesSummary`, `useSeriesDetail` on-demand (`['trackers', 'series-detail', tmdbId]`, `gcTime: 7 giorni`, `networkMode: 'offlineFirst'`, cap LRU di 25 serie in IndexedDB e avviso cortese offline con guardia `useIsRestoring()`), `useDiaryNext`, `useDiaryHistory` (con deduplica per `log_id`) e `useSeriesWatchCalendarQuery`.
  - Code HTTP FIFO separate per singola serie (`series-episode-${tmdbId}`) e contatore mutazioni per serie: spunte su Serie A e Serie B viaggiano in parallelo e riconciliano a 0 GET extra.
  - Suite di test `pytest` (`13/13`) e `Vitest` (`5/5` con `tsconfig.test.json` in `tsc -b`) condividendo un'unica fixture JSON di parità Python ↔ TypeScript.

---

### [PERF-001] Ottimizzazioni Batch Globali (Zero N+1) & Fix Stato Serie TV Bingers (🟢 Completato — v15.9.6)

#### 📋 Descrizione & Funzionalità Implementate
- **Fix Stato Serie TV (Import Bingers & Sync Episodi)**:
  - Aggiunto ricalcolo automatico dello stato reale delle serie TV (`recompute_imported_series_statuses` in `bingers_import_series.py` + sync stato post-background in `bingers_prefetch.py` + mappatura `"completed"` → `"watched"`), evitando che le serie importate restassero tutte su *"In visione"*.
  - Esclusi episodi futuri (`air_date > oggi`) e TBA su serie in corso dal calcolo di completamento in `_sync_series_status` (`trackers/service.py`), classificando correttamente le serie in pari come *"In attesa"*.
- **Caricamento Batch Catalogo Serie TV (`series_list_loader.py`)**:
  - Sostituite oltre 20.000 query N+1 in `GET /trackers/series` con **8 query batch costanti** (da timeout >16 min a ~2,8s su librerie da 216 serie e 10.500+ episodi visti).
- **Ottimizzazioni Batch Trasversali su Tutta l'App**:
  - **Notifiche & Broadcast (`notifications/hydration.py`)**: idratazione raggruppata per tipo di contesto (da `1 + 2–4×N` a 4–6 query costanti; da ~1,3s a ~103ms anche su storico crescente).
  - **Spesa & Sync Giornaliero Home (`shopping/models/catalog.py`, `shopping/repository.py`, `shopping/service.py`, `sync/repository.py`)**: rimosse cascate inverse `lazy="selectin"` su `ShoppingProduct` e `ShoppingSupplier`, aggiunto check leggero `has_default_list`, ruoli gruppi in 1 query, opzioni config in 1 query (`8 → 1`), dizionario O(1) in `_enrich_products_with_last_purchases` e `selectinload` completi su `/sync/day` (liste spesa passate da 42+ query / ~2,9s a ~220ms).
  - **Social (`social/service.py`)**: `joinedload` su `requester`/`addressee` (`1` sola query JOIN) e lookup amicizie in blocco in `search_users` (`2` query totali).
  - **Recensioni Amici Trackers (`trackers/comments_loader.py`)**: batch commenti in `get_friends_series_logs`, `get_friends_episode_logs`, `get_friends_movie_logs`, `_build_series_response` e `_build_episode_response`; corretto inoltre un bug di spacchettamento (`ValueError`) in `get_friends_episode_logs`.
  - **Admin (`admin/router.py`)**: conteggi utenti in `list_system_users` convertiti in 3 query `GROUP BY` (`4` query fisse invece di `1 + 3×N`; ~34× più veloce).
  - **Test & Feature Flag**: aggiunta suite `backend/tests/test_batch_loaders.py` (7/7 test passati) e mantenuto `ENABLE_BOOKS_TRACKER = false` con la bozza `v15.10.0` parcheggiata fino al rilascio della `v15.9.6`.

---

### [FEAT-004 (Libri)] & [TRACKERS-063] Modulo Libri Completo, Standardizzazione Trackers & Fix Grafici (🟢 Completato — v15.10.0)

#### 📋 Descrizione & Funzionalità Implementate
- **Modulo Libri Full-Stack (`/trackers/libri`, Desktop & Mobile)**:
  - Database & migrazioni Alembic allineate su Test e Produzione (`book_catalog`, `user_book_tracking`, `user_book_logs`, `user_book_reading_sessions`, `book_quotes`, cache raccomandazioni `y4z5a6b7c8d9`).
  - Ricerca esterna ibrida Apple Books IT (copertine HD e trame italiane) + Google Books API (con API key e ricerca ISBN prioritaria) + fallback Open Library, con protezione circuit-breaker, cache RAM per genere e arricchimento leggero in anteprima (`/enrich-preview`) con upgrade automatico dei generi generici inglesi (`"Fiction"`) verso generi italiani e separazione pulita delle edizioni per ISBN/ID esterno/copertina.
  - Avanzamento nativo in pagine o percentuale (`%`) per audiolibri/edizioni senza pagine, 4 formati (*Brossura*, *Copertina rigida*, *eBook*, *Audiolibro*), sessioni di lettura giornaliere, diario letture/riletture (incluso *Inserimento Storico*), citazioni con numero pagina, consigliati (cascata generi in anteprima + Big Book API con cache DB 30gg post-aggiunta), liste miste, selettore casuale e statistiche dedicate.
  - Interfaccia Desktop e Mobile uniformata a Serie TV e Film: sola anteprima al click nei risultati di ricerca (aggiunta tramite `+`/`✓`), modale dettaglio a tab (`Panoramica` con `Consigliati` e dettagli in sola lettura, `Lettura` separata, `Recensioni` a 6 viste, `Saga`), emoji `✍️` prima dell'autore, *"Personalizza edizione"* spostato nel menu `⋮` e terminologia unificata *"Segna come posseduto"*.
- **Standardizzazione & Fix Cross-Tracker (`TRACKERS-063`)**:
  - Creata la guida ufficiale [`docs/TRACKERS_STYLE_GUIDE.md`](file:///c:/Users/Fabrizio/Desktop/app/smart/v14/docs/TRACKERS_STYLE_GUIDE.md) (mappa componenti condivisi Desktop/Mobile e regole di design obbligatorie) collegata in `AGENTS.md` e `GEMINI.md`.
  - Rimosso il corsivo da `"😢"` e da tutte le icone/emoji in `EmptyState` e `RandomTrackerModal`.
  - Rimossa la logica di fallback errata (`lastObtained || nextToWatch`) in `MobileMovieDashboardSlide` per coerenza con Desktop.
  - Eliminato il flash sulla pagina principale in apertura/chiusura del Calendario Visioni dalle Statistiche Mobile (`MobileTrackerStatsModalShell` mantenuto montato con `suppressBackHandler={isCalendarOpen}`).

---

### [TRACKERS-062] Fix & Ottimizzazioni v15.9.5: Import Bingers, Diario Serie TV, Avatar & Amicizie Mobile (🟢 Completato — v15.9.5)

#### 📋 Descrizione & Funzionalità Implementate
- **Importazione Bingers & Letterboxd**:
  - Introdotto prefetch parallelo TMDB + lookup automatico `tvdb_id -> tmdb_id` (`backend/domains/trackers/bingers_prefetch.py`), pre-caricamento in batch su DB per azzerare le query N+1 su migliaia di visioni, supporto stato `"stopped"` -> `"dropped"` e sincronizzazione stagioni/episodi in `BackgroundTasks`.
  - Esclusi `FormData` e `/trackers/sync/` dall'intercettazione Outbox Offline (`frontend/src/api/client.ts`), aggiunte guardie difensive (`frontend/src/utils/syncImportErrorUtils.ts`) contro il crash `Cannot read properties of undefined (reading 'join')` e portati i timeout a `300s` (client e `nginx.conf`).
  - Aggiunto test unitario (`backend/tests/test_bingers_import.py`) e validazione su archivio reale da ~977 titoli e ~11.460 visioni.
- **Trackers Mobile (Catalogo & Diario Serie TV)**:
  - Chiusura automatica di Catalogo e Liste Personali al click su genere/piattaforma dal dettaglio Film e Serie TV Mobile, con sincronizzazione dei filtri anche a modale di ricerca già aperto.
  - Esclusi gli episodi non ancora usciti (`air_date > oggi`) e TBA su serie in corso/pianificate dalle sezioni Diario Mobile (*"I prossimi da guardare"*, *"Da riprendere"*, *"Nuove serie"*), mantenendoli nella slide Prossime Uscite (`diarySortUtils.ts`, `useMobileTVDiaryLogic.ts`).
- **Avatar, Messaggi Effimeri & Amicizie Mobile**:
  - Introdotto componente condiviso `UserAvatar` con `resolveImageUrl`, `decoding="async"` e fallback alle iniziali, risolvendo le immagini rotte su Mobile nei messaggi effimeri (`MessagesTab.tsx`) e nei componenti social/recensioni; idratata la risposta di `read_interaction` per messaggi autodistrutti.
  - Aggiunto `Cache-Control: public, max-age=31536000, immutable` su `/uploads/` (`backend/main.py` e `frontend/nginx.conf`) e compressione WebP dedicata a `320px` per `folder="profiles"` (`backend/domains/media/service.py`).
  - Corretta la chiave di invalidazione push Android in `useAndroidPushNotifications.ts` (`['friends']` -> `['social']`) e impostati `staleTime: 0` + `refetchOnMount: 'always'` in `useSocial.ts` e `useNotifications.ts` + refresh all'apertura Inbox.
- **Isolamento Release `v15.9.5`**:
  - Introdotto feature flag centralizzato `ENABLE_BOOKS_TRACKER = false` (`frontend/src/config/featureFlags.ts`) per nascondere/reindirizzare la sezione Libri su Desktop e Mobile fino alla `v15.10.0`.

---

### [TRACKERS-061] Filtro Liste Personali per Gruppo Media nei Filtri & Ricerca Trackers (🟢 Completato — v15.10.0)

#### 📋 Descrizione & Funzionalità Implementate
- **Pannello Condiviso Desktop (`DesktopTrackerListsSidePanel.tsx`, `MovieFilterModal.tsx`, `SeriesFilterModal.tsx`, `BookFilterModal.tsx`)**:
  - Estratto il pannello laterale *"Le Mie Liste"* in un unico componente condiviso tipizzato (`DesktopTrackerListsSidePanelProps`), eliminando la duplicazione fra Film, Serie TV e Libri.
  - Filtrate le liste tramite `filterListsByMediaType` e conteggiati gli elementi del gruppo con `filterListItemsByMediaType`, nascondendo le liste con `0` elementi del tracker corrente (mantenendo visibili tutte le liste quando si aggiunge un titolo a una lista dal dettaglio).
- **Selettore Liste Mobile (`MobilePersonalListsSelectCard.tsx`, `MobileMovieFilterOptions.tsx`, `MobileTVSeriesFilterOptions.tsx`)**:
  - Aggiunta la prop tipizzata `mediaType?: TrackerMediaType` per filtrare le liste per tipo di tracker sia nella ricerca globale che nei filtri di catalogo (Film e Serie TV) con conteggi unificati e messaggio di stato vuoto dedicato.

### [TRACKERS-060] Ordinamento Predefinito Catalogo & Liste Personali per Data Ultima Recensione (🟢 Completato — v15.10.0)

#### 📋 Descrizione & Funzionalità Implementate
- **Comparatore Condiviso Frontend-First (`trackerReviewSortUtils.ts`)**:
  - Introdotti gli helper tipizzati `getSeriesLatestReviewTimestamp`, `getMovieLatestReviewTimestamp`, `compareByLastReviewOrAddedDesc`, `compareSeriesByLastReviewDesc` e `compareMoviesByLastReviewDesc`.
  - I titoli con almeno una recensione datata vengono ordinati dalla recensione più recente alla meno recente; i titoli privi di recensione (*In lista*, *In visione*, *Abbandonate* o visioni storiche senza data) vengono ordinati in base alla data di aggiunta in lista (`added_at`), mantenendo invariata la suddivisione in sezioni del catalogo.
- **Default & Prima Voce su Desktop, Mobile e Liste Personali (`useMediaFilterOptions.ts`, `useMovieFilterOptions.ts`, `useFilteredTVSeries.ts`, `useFilteredMovies.ts`, `TrackerFilterCustomSelect.tsx`, `SeriesFilterModal.tsx`, `MovieFilterModal.tsx`, `MobileTVSeriesFilterOptions.tsx`, `MobileMovieFilterOptions.tsx`, `MobileTrackerSortFilterModal.tsx`, `useMobileTrackerPersonalListsLogic.ts`, `personalListsFilterUtils.ts`, `mobileSearchListUtils.ts`)**:
  - Aggiunta `"Data ultima recensione"` (`last_review_desc`) come prima opzione del menu *"Ordina per"* e impostata come ordinamento predefinito in Serie TV, Film, Liste Personali e ricerca locale.
  - Aggiunta prop `showAllOption={false}` in `CustomSelect` per eliminare voci duplicate in cima al selettore Desktop.

### [TRACKERS-059] Fix Date Recensioni (Mezzanotte & Rimozione), "Prossimamente in Uscita" Mobile & Fix Paginazione Griglie Archivio (🟢 Completato — v15.9.2 / v15.9.3)

#### 📋 Descrizione & Funzionalità Implementate
- **Date Recensioni intorno alla Mezzanotte & Rimozione Data (`movie_schemas.py`, `movie_service.py`, `reviewDateUtils.ts`, `useMovieReviewTabLogic.ts`, `useSeriesReviewTabLogic.ts`, `useSeasonDetailLogic.ts`)**:
  - Sostituito `.split('T')[0]` con `toLocalIsoDate(...)` nell'apertura in modifica delle recensioni (Film, Serie TV e Stagioni), evitando lo slittamento di un giorno intorno alla mezzanotte in fuso locale.
  - Introdotto `resolveReviewWatchedAtOnSave` con tracciamento di `initialReviewDate`: preserva data e orario originali quando si modificano solo voto, testo o tag, invia `watched_at: null` al clic sulla `X` (*"Visto nel passato"*), azzera `selectedReview`/`editingLogId` e rimuove tutti i toast di conferma Film (*"Film segnato nello storico"*, *"Recensione salvata nel diario"*, *"Recensione aggiornata con successo"*, *"Recensione eliminata"*) con aggiornamento a 0ms (`useMovieDetailModalLogic.tsx`, `useMovieReviewTabLogic.ts`).
  - Estesi `UserMovieLogCreate`/`UserMovieLogUpdate` ad accettare `Union[datetime, date]` tramite `resolve_episode_watched_at` (verificato con `test_movie_historic_and_unwatch.py`, 10 test OK + `TestClient` end-to-end) e ampliato il pulsante `X` su mobile (`MobileMovieReviewForm.tsx`).
- **Protezione ID Temporanei & Outbox Sync (`movie_repository.py`, `service.py`, `season_service.py`, `useMovieLogMutations.ts`, `syncEngine.ts`)**:
  - Restituito `404` su `log_id <= 0` o `> 2_147_483_647` evitando errori PostgreSQL `500 NumericValueOutOfRange`, bloccate le mutazioni `PATCH` su ID ottimistici non sincronizzati e aggiunta la rimozione automatica dalla coda Outbox di eventuali richieste residue con ID negativi.
- **Film Mobile "Prossimamente in Uscita" (`MobileMovieUpcomingSlide.tsx`, `useMobileMovieUpcomingLogic.ts`)**:
  - Rimossa la dicitura `"tra X giorni/settimane/mesi"` e il badge blu, mostrando unicamente `dal DD/MM/YYYY` con stile testo grigio compatto (`text-[10px] font-bold text-gray-500`).
- **Fix Paginazione & Flickering Griglie Archivio (`useDynamicPageSize.ts`, `archiveGridSizing.ts`, `useCountdownsPageLogic.ts`, `useHabitsPageLogic.ts`, `useNotesPageLogic.ts`)**:
  - Impostato `measureFirstChild: false` e calcolate dinamicamente altezze reali delle card (`128/176/192px` e `112/160/176px` + gap `16px`) e colonne per breakpoint su Countdown, Routine, Abitudini e Note, eliminando il taglio righe su mobile e il loop/flickering al cambio pagina.

### [TRACKERS-058] Rifinitura Diario Serie TV Mobile, Banner Generi, "Inserimento Storico" Film & Drawer Rapido Visioni (🟢 Completato — v15.9.1)

#### 📋 Descrizione & Funzionalità Implementate
- **Ordinamento "Da riprendere" nel Diario Serie TV Mobile (`diarySortUtils.ts`, `useMobileTVDiaryLogic.ts`)**:
  - Le serie nella sezione *"Da riprendere"* sono ora ordinate in modo decrescente per `episode.air_date` del prossimo episodio da guardare (es. 2027, 2026, 2025), lasciando in coda gli episodi senza data definita.
- **Fix Sovrapposizione Badge Generi nel Banner Mobile (`MobileTrackerDetailBanner.tsx`)**:
  - Aggiornata la larghezza massima del contenitore generi (`max-w-[calc(100%-6.75rem)]`) affinché i badge vadano a capo sulla riga sottostante senza sovrapporsi al pulsante opzioni in alto a destra.
- **Fix "Inserimento Storico" Film (`movie_router.py`, `movie_service.py`, `movie_repository.py`, `movie_stats_service.py`, `useMovieWatchMutations.ts`)**:
  - Supporto completo a `is_historic=true` su `POST /trackers/movies/{tmdb_id}/watched-all` e `UserMovieLogCreate` (salvataggio con `watched_at = None`, ordinamento SQL `NULLS LAST`, esclusione dalle statistiche recenti e dalle card *"Ultimo visto"* in `TopMovieCards.tsx` e `MobileMovieView.tsx`).
  - Rinominato il tasto nel menu opzioni Film (Mobile & Desktop) in **"Inserimento Storico"** con sottotitolo *"Segna come visto nel passato senza alterare le statistiche"*.
- **Drawer Rapido Visioni Film Mobile (`MobileWatchActionDrawer.tsx`, `DELETE /trackers/movies/{tmdb_id}/watched`)**:
  - Rimosso **"Aggiungi Rewatch"** dal menu opzioni mobile e collegata l'icona stato/occhio nel banner di `MobileMovieDetailModal` al drawer dal basso per aggiungere visioni (`+1`), togliere una visione (`-1`) o azzerare le visioni (`Azzera`), con mutazioni ottimistiche a 0ms (`useMovieWatchMutations.ts`) e test unitari dedicati (`test_movie_historic_and_unwatch.py`).
- **Scroll & Tag nell'Editor Recensioni Mobile (`MobileMovieReviewForm.tsx`, `MobileSeriesReviewForm.tsx`, `MobileMovieDetailModal.tsx`, `MobileTVSeriesDetailModal.tsx`)**:
  - Resa scorrevole la sezione superiore (`Intestazione`, `Stelline`, `Textarea`) mantenendo visibili banner superiore e barra inferiore, e impostato `overflow-visible` nell'area centrale durante la composizione affinché il menu suggerimenti tag non venga tagliato all'apertura della tastiera.

### [TRACKERS-057] Statistiche Trackers Standardizzate: Voti 0.5–5★, Proiezioni con Durate Reali & Filtro per Periodo Desktop/Mobile (🟢 Completato — v15.9.0)

#### 📋 Descrizione & Funzionalità Implementate
- **Voti Unificati 0.5–5.0★ Cross-Tracker (`rating_utils.py`, `ratingUtils.ts`, `TrackerRatingBadge.tsx`)**:
  - Centralizzata la normalizzazione da scala DB `1..10` a stelle `0.5..5.0` con distribuzione a passi di mezzo voto (`build_half_star_distribution`), eliminando il raddoppio e le barre `1–10` in statistiche Film (Desktop & Mobile), calendario visioni (`MobileTrackerStatsCalendarModal`, `CalendarDayDetailModal`), filtri e ordinamenti personali.
- **Durate Reali Episodi & Proiezioni Future Serie TV (`w2x3y4z5a6b7`, `series_stats_utils.py`, `test_series_forecast_stats.py`)**:
  - Aggiunta colonna `tmdb_episodes.runtime` (migrazione Alembic idempotente su test e produzione) con backfill automatico in background (`find_series_ids_needing_runtime_backfill`) per calcolare sia il tempo totale di visione reale sia il backlog residuo escludendo speciali (`season_number == 0`) ed episodi futuri/TBA.
  - Finestra mobile di ritmo estesa agli ultimi 365 giorni su base minuti reali, con stima `N/A` (`None`) se il ritmo nel periodo è zero.
- **Filtro per Periodo Standardizzato su Web Desktop & Mobile (`stats_period_utils.py`, `useStatsPeriodState.ts`, `TrackerStatsPeriodModal.tsx`, `MobileStatsActionSpeedDial.tsx`, `MediaStatsModalShell.tsx`, `MobileTrackerStatsModalShell.tsx`)**:
  - **Mobile**: il tasto calendario nelle statistiche apre uno Speed-Dial flottante (*Apri calendario visioni* / *Cambia periodo*) con modale centrato a preset rapidi o intervallo personalizzato `Dal/Al`.
  - **Web Desktop**: pulsante periodo nell'header condiviso con modale a preset rapidi e campi `Dal/Al` subito visibili con `DatePicker` posizionato sopra/sotto il campo.
  - **Adattamento Metriche (`start_date`/`end_date` su `/full-stats`)**: ricalcolo su tempo totale, binge, voti, piattaforme, cimitero serie (`dropped`), saghe attive nel range mantenendo il progresso complessivo, *Proiezioni Future* sul ritmo in min/giorno del periodo, medie per giorno della settimana (`Lun`–`Dom` con decimali discreti) e rewatch classificati contro la prima visione storica assoluta (nascondendo *Completamento*, *Ultimi 30/365gg* e *Andamento Annuale*).
- **Slider Dedicati Saghe & Generi Preferiti**:
  - Aggiunto slider **"Completate / Da finire"** in `FranchiseTrackerList.tsx` e slider **"In lista / Completate"** (Serie TV) + **"In lista / Guardati"** (Film) in *Generi Preferiti* su Web Desktop e Mobile (nascosti in modalità periodo), estraendo anche `MobileStatsMonthlyTrendCard.tsx` e `MobileStatsPlatformsCard.tsx` e verificando la copertura con `test_tracker_stats_period.py` (33 unit test totali OK).

### [CAL-004] Task Collegate agli Eventi del Calendario (🟢 Completato — v15.9.0)

#### 📋 Descrizione & Funzionalità Implementate
- **Modello Dati & Migrazione Alembic (`v1w2x3y4z5a6_add_event_id_to_tasks.py`)**:
  - Aggiunta colonna nullable `tasks.event_id` con `ForeignKey("events.id", ondelete="CASCADE")` e indice parziale univoco `uq_tasks_event_id` (`WHERE event_id IS NOT NULL`), garantendo al massimo una task principale collegata per evento (applicata su `test` e `prod`).
- **Backend (`events` & `tasks`)**:
  - Nuovo endpoint `POST /events/{event_id}/tasks`: genera in modo atomico (se assente) la task principale dell'evento con `titolo` e `data_scadenza` sincronizzati all'evento e crea la prima attività come sottotask (`parent_id = root_task.id`).
  - Sincronizzazione automatica in `update_event` (aggiorna titolo e scadenza della task principale collegata) ed eliminazione a cascata in `delete_event` con pulizia dei `reminder_dispatches`.
  - Eventi ricorrenti (`rrule`) condividono automaticamente lo stesso albero task attraverso l'ID univoco dell'evento (`originalId`).
- **Frontend Desktop & Mobile + Stack Modali (`0ms` Optimistic UI)**:
  - Creato `useEventTasksLogic.ts` e il componente condiviso `EventTasksPanelContent.tsx`: prima dell'inserimento mostra una riga vuota inline stile `TaskTreeNode` con placeholder `"Aggiungi task"`, poi renderizza il normale albero interattivo `<TaskTreeNode />` con spunta a 0ms e aggiunta sottotask.
  - **Desktop (`EventDetailModal`)**: pulsante dedicato con contatore nella barra header per aprire il `sidePanel` `"Albero Task"` (auto-aperto automaticamente se l'evento ha già almeno una task).
  - **Mobile (`MobileEventDetailModal`)**: riquadro `"Albero Sottotask"` identico per struttura e stile a `MobileTaskDetailModal`.
  - Estratto `EventModalsHost` e `TaskModalsHost` in `App.tsx` con z-index stratificato (`z-[9998]` / `z-[9999]`): aprendo una task dall'evento il modale task si apre in sovrapposizione sopra l'evento senza flash, tornando all'evento alla chiusura o eliminazione (incluso tasto Back Android LIFO).

### [TRACKERS-055] Tag Recensioni Film & Serie TV, Archivio `/media-tags`, Semplificazione Filtro Persone & Preservazione Colore Categorie Comuni (🟢 Completato — v15.9.0)

#### 📋 Descrizione & Funzionalità Implementate
- **Backend Tag Recensioni Film & Serie TV (`CategoryGenre.MEDIA_TAG = 6`, `tracker_review_tags`)**:
  - Creata categoria dedicata separata dai tag Mesi/Anni (`tracker_review_tags` con migrazione Alembic idempotente applicata su test e produzione), associabile alle recensioni di Film e Serie TV (esclusi i singoli episodi) ed ereditando la privacy della recensione (`public`, `friends_only`, `private`).
- **Frontend Mobile & Desktop Recensioni + Modale Unificato Tag**:
  - Aggiunta barra orizzontale su riga singola con `+ Tag` fisso a sinistra su Mobile (`MobileTrackerReviewTagBar`) e Desktop (`DesktopTrackerReviewTagBar` con `HorizontalTagStrip` dotata di indicatore di scorrimento a scomparsa `3px` visibile in hover e applicata anche a `ReviewTagBar` delle review Mesi/Anni); su Desktop aumentata l'altezza della finestra modale durante la scrittura recensioni (`h-[88vh]`). Tag nascosti nelle liste e mostrati come chip `#tag` cliccabili nel dettaglio recensione (`MobileReviewDetailView` e `ReviewDetailCard`).
  - Introdotti `MobileMediaTagModal` / `MobileMediaTagSection` e `MediaTagModal` / `MediaTagSection` (struttura ispirata a `PersonDetailModal` con tab `Tutti / Film / Serie TV`, ricerca interna e titoli raggruppati sotto una sola locandina) gestiti sullo stack `TrackerModalStackHost` (`media_tag`).
- **Filtri Ricerca & Catalogo Desktop & Mobile + Filtro Persone**:
  - Aggiunto filtro Tag tri-stato (`+` / `-`, `OR` / `AND` con *Includi tutti*) sotto *Voto Personale* sia su Mobile (`MobileTVSeriesSearchModal`, `MobileMovieSearchModal`, `MobileTVSeriesFilterOptions`, `MobileMovieFilterOptions`) sia su Desktop (`MovieFilterModal`, `SeriesFilterModal`, con `hasPersonalOnlyFilter` aggiornato per ricerca locale con tag attivi).
  - Sostituito in `PeopleAutocompleteInput` il selettore `Tutti (AND) / Almeno uno (OR)` con il singolo tasto compatto `Includi tutti` (`IncludeAllToggleButton`, default `OR`, blu in `AND` con 2+ nomi).
- **Nuova Sezione & Pagina Archivio (`Media & Trackers` → `Tag Film & Serie` `/media-tags`)**:
  - Pagina condivisa `MediaTagsPage` con `TagCloudBoard` e `TagsTableContainer` parametrizzata su `Totale`, `Recensioni Film`, `Recensioni Serie TV`, modifica inline e doppio clic per aprire `MediaTagModal` (Desktop) o `MobileMediaTagModal` (Mobile).
- **Categorie Comuni & Dashboard Mobile**:
  - Preservato il colore originale delle categorie quando vengono estese automaticamente da *Eventi* a *Comune* (Eventi + Task) creando una categoria con lo stesso nome; inclusi gli affinamenti grafici alle card dashboard mobile e il fix dello stato ricerca creazione/modifica liste.

### [TRACKERS-054] Finestra Rapida Episodi nelle Stagioni Mobile, Priorità Date Reali Card Serie TV & Serie Storiche in "Da riprendere" (🟢 Completato)

#### 📋 Descrizione & Funzionalità Implementate
Rifiniti tre comportamenti legati a visione episodi e Modalità Storico nelle Serie TV (Mobile & Desktop):
- **Finestra Rapida Episodio nelle Stagioni Mobile (`MobileQuickWatchEpisodeModal.tsx`, `useMobileTVDiaryLogic.ts`, `useMobileSeriesSeasonsLogic.ts`, `MobileSeriesSeasonsTab.tsx`)**:
  - Estratti `SeriesQuickWatchTarget` e `buildSeriesQuickWatchTarget` condivisi tra Diario e Stagioni; al tap sul pallino di spunta nella vista *Stagioni ed Episodi* (e sulle nuove visioni/rewatch dal `MobileWatchActionDrawer`) si apre ora la finestra rapida con voto, commento, data, piattaforma e privacy (`0ms` via `addEpisodeLog`), lasciando immediata la sola *Modalità Storico* e invariata l'apertura dettaglio episodio al tap sulla riga.
- **Priorità Date Reali nelle Card in Evidenza (`seriesStatusUtils.ts`)**:
  - Introdotto `getSeriesLatestWatchTimestamp` in `getTopSeriesHighlights`: *"Continua a guardare"* e *"Completata!"* (Desktop e Mobile) danno ora priorità assoluta alle serie con almeno un `watched_at` reale, usando le serie storiche/senza data solo come fallback quando non esistono serie datate.
- **Serie Storiche Incomplete nel Diario Mobile (`useMobileTVDiaryLogic.ts`)**:
  - Nel ciclo di prima visione, le serie con episodi visti esclusivamente in *Modalità Storico* (`watched_at = null`) ed episodi ancora da vedere vengono ora inserite in coda alla sezione **"Da riprendere"** (`lastActivityDate = new Date(0)` con spareggio deterministico su `updated_at || added_at || created_at` e `tmdb_id`), senza entrare in *"Nuove serie"* né in *"I prossimi da guardare"*.

### [TRACKERS-052] Fix Prossime Uscite Senza Speciali, Reset Modale Episodio Residuo & Card Serie TV (🟢 Completato)

#### 📋 Descrizione & Funzionalità Implementate
Risolte tre anomalie tra Prossime Uscite, navigazione dettaglio episodio/serie e ordinamento delle card in evidenza:
- **Esclusione Episodi Speciali dalle Prossime Uscite**: filtrato `TMDBEpisode.season_number > 0` in `get_upcoming_episodes` ([repository.py](file:///c:/Users/Fabrizio/Desktop/app/smart/v14/backend/domains/trackers/repository.py)) con salvaguardia lato frontend su Timeline Mobile e widget Desktop (`UpcomingEpisodesWidget`, `UpcomingSeriesCalendarWidget`), verificato da `test_upcoming_episodes_excludes_season_zero_specials`.
- **Reset Stato Modale Dettaglio Serie TV**: aggiunto `closeSeriesDetail()` e gestione centralizzata di `isStandaloneEpisode` in `useSeriesDetailNavigationState.ts`, smontando il modale alla chiusura (`detailModalOpen && detailModalSeries`) e rimuovendo i bypass diretti dalla Ricerca in `MobileTVSeriesView.tsx`, `TVSeriesPage.tsx` e `TVSeriesLibrary.tsx`.
- **Fix `added_at` & Card Serie TV**: allineato `UserSeriesTracking` a `added_at` (con aggiunta ottimistica a `0ms`), introdotto `getTopSeriesHighlights` in `seriesStatusUtils.ts` per ordinare *Ultima aggiunta* (`added_at`), *Continua a guardare* e *Completata!* (inclusa *In attesa*, ordinate per ultimo `watched_at` / `updated_at` / `added_at`), ed esteso `added_at` a Ricerca, Dashboard e Diario Mobile.

### [TRACKERS-050] Esclusione Episodi Speciali (Stagione 0) da Completamento Serie TV, Rewatch & Riallineamento DB (🟢 Completato)

#### 📋 Descrizione & Funzionalità Implementate
Uniformata la logica di completamento delle Serie TV su backend, frontend Desktop/Mobile e database affinché gli **Episodi Speciali (`season_number == 0`)** non blocchino mai lo stato di completamento, restando comunque visibili, consultabili, spuntabili e votabili singolarmente:
- **Backend (`service.py`, `repository.py`, `bingers_import_series.py`, `test_series_completion_specials.py`)**:
  - Filtrato `TMDBEpisode.season_number > 0` in `_sync_series_status` (calcolo `to_watch`/`watching`/`watched` e chiusura automatica `is_rewatching`), `watch_next_episode`, `_build_series_response_with_next`, `mark_all_episodes_watched`, `get_trackers_stats` (previsione episodi rimanenti e media rewatch serie) e nell'importazione `watches.csv` di Bingers.
  - Copertura verificata con 6 nuovi unit test dedicati in `backend/tests/test_series_completion_specials.py`.
- **Frontend & Optimistic UI 0ms (`seriesStatusUtils.ts`, `episodeWatchCacheUtils.ts`, `useEpisodeLogMutations.ts`, `useEpisodeWatchMutations.ts`, `SeriesDetailModal.tsx`, `MobileSeriesDetailDrawers.tsx`)**:
  - Introdotto l'helper condiviso `seriesStatusUtils.ts` (`getRegularEpisodes`, `computeSeriesStatusFromEpisodes`) per calcolare lo stato della serie sulle sole stagioni regolari in modo coerente su Desktop e Mobile: aggiornamento ottimistico istantaneo a `0ms` dello stato serie al toggle/log episodio, salto della Stagione 0 in `markAllEpisodesWatched` e ripristino esatto dello stato alla ripresa di una serie abbandonata.
- **Migrazione Idempotente & Riallineamento DB (`t9u0v1w2x3y4_recalculate_series_status_excluding_specials.py`)**:
  - Applicata con successo sia su `test-smart` (`alembic-test.bat upgrade head`) sia su Proxmox produzione `family-smart` (`alembic-proxmox.bat upgrade head`), riallineando automaticamente le serie rimaste in `watching` solo per via di speciali non visti (inclusa *The Office (US)* in produzione).

### [MOBILE-001] Navigazione Tasto Indietro Mobile Unificata (LIFO) su Tutta l'App & Modularizzazione Trackers (🟢 Completato)

#### 📋 Descrizione & Funzionalità Implementate
Riprogettato e unificato il comportamento del tasto Indietro Android/Mobile su tutta l'applicazione affinché chiuda sempre esattamente l'ultimo livello aperto (ordine LIFO deterministico), risolvendo i conflitti tra modali annidati (es. Ricerca Serie TV/Film vs Dettaglio) ed estendendo la copertura a tutti gli overlay e modali condivisi:
- **Motore Back & Shell Mobile (`backButtonManager.ts`, `MobileAppShell.tsx`, `useMobileHeaderLogic.ts`)**:
  - Stabilizzata la callback di `useBackHandler` tramite `useRef` (i re-render in background non spostano più un modale sottostante in cima alla pila), sostituito il tie-breaker `createdAt` con `id` monotono deterministico e gestita la race condition asincrona del listener Capacitor `backButton` con flag `disposed`.
  - Unificate le priorità a `10` su tutta l'app per affidarsi al vero ordine di apertura LIFO; montato il listener nativo una sola volta in `MobileAppShell` tramite `ref`, esteso il rientro Archivio (`/notifications` e sotto-pagine tramite `isArchivePath` / `archiveConfig.hasBack`) e aggiunto il fallback `/categories/:id/edit` → `/categories`.
- **Modali Condivisi, Selettori & Dialoghi**:
  - Agganciato `useBackHandler` (priorità `10`) a `SelectModalDialog`, `ConfirmDialog`, `DatePicker`, `CategorySelect`, `PrioritySelect`, `ArchiveFilterCategorySelect`, `TaskFilterModal` (selettore priorità), `ShoppingListSelect`, `ShoppingRoleSelect`, `LookbackUnitSelect`, `UserProfileModal`, `BaseReviewModal`; normalizzati a `10` anche `ReminderUnitPickerModal`, `TaskCopySubtasksModal`, `TimeCapsuleReadModal`, `WeatherDetailModal` e `RandomTrackerModal` (con blocco durante l'animazione e rientro `RESULT` → `SELECTION`).
- **Agenda, Calendari, Spesa, Impostazioni & Capsule Temporali**:
  - Estesa la gestione Back a viste espanse Home/Giorno (`useMobileHomeLogic`, `MobileDayExpandedViews`), popup `MobileWeekEventPopup` e `MobileMonthDayPopup`, `MobileMonthMoodPickerModal`, `MobileExpandedDayTasksModal`, `useMobileMoodEventColumnLogic`, `MobileBingoModal` (collasso card espansa prima di chiudere), `MobileMonthReviewModal`, `MonthReviewEventsExpandedModal`, `MobileYearReviewModal`, `MobileCountdownDetailModal`, `MobileEventDetailModal` (opzioni eliminazione ricorrenti), `MobileEventFrequencyPickerModal`, `MobileTaskParentSelectorOverlay`, navigazione sottotask Mobile (`TaskModalContext`), `MobileSyncFeedbackModal`, Catalogo Rapido Spesa (`MobileShoppingView`), `MobileShoppingListPickerModal` e `MobileWeatherCityModal`.
  - Normalizzati a priorità `10` i restanti drawer/modali di Spesa, Impostazioni, Notifiche e Capsule Temporali e rimossi handler duplicati in `MobileTimeCapsuleExpiryModal`.
- **Trackers (Serie TV, Film, Liste, Statistiche, Stack) & Modularizzazione (`<300-400` righe)**:
  - Allineate a `10` tutte le priorità dei modali Ricerca, Dettaglio, Catalogo, Azioni Episodio, Rewatch, Persone, Liste, Amici, Statistiche e `TrackerModalStackHost`; aggiunto `useBackHandler` a `MobileTrackerSortFilterModal` e alle sotto-viste interne recensioni/commenti/citazioni/selezione multipla (Episodi, Stagioni, Serie TV e Film).
  - Spezzati 7 componenti Tracker Mobile oltre soglia estraendo `useRandomTrackerModalLogic.ts`, `useMobileTVSeriesSearchModalLogic.ts`, `useMobileMovieSearchModalLogic.ts`, `useMobileTVSeriesDetailViewState.ts`, `MobileMovieQuoteModal.tsx`, `MobileTrackerPersonalListsHeaderActions.tsx` e `useMobileTrackerListManagerLogic.ts`, convertendo inoltre il selettore privacy liste in `SelectModalDialog` touch-friendly.

### [TRACKERS-049] Finestra Rapida Visione Episodio Mobile, Diario Pulito, Cristallizzazione Date Recensioni & Prossime Uscite Senza Uscite Future (🟢 Completato)

#### 📋 Descrizione & Funzionalità Implementate
Migliorata l'esperienza quotidiana delle Serie TV su smartphone (Diario e Prossime Uscite) e introdotta la cristallizzazione rigorosa delle date/orari di visione sul backend:
- **Finestra Rapida Visione & Recensione Episodio (`MobileQuickWatchEpisodeModal.tsx`)**:
  - Al tap sul pallino vuoto di un episodio nel Diario o nelle Prossime Uscite Mobile si apre una finestra centrale proporzionata (`74dvh`, `max-h-[600px]`, angoli arrotondati, `z-[10040]`) con banner backdrop 16:9 + titolo episodio sovrapposto, stelle centrate con drag fluido, area commento espandibile, barra **Data / Dove / Privacy** (modali centrali sovrapposti a `z-[10050]`/`z-[10060]`) e tasti **Annulla / Salva**.
  - Al salvataggio crea un'unica voce di log (`POST /trackers/episodes/{id}/logs`) con aggiornamento ottimistico a `0ms` in `useEpisodeLogMutations.ts` (Diario, Dettaglio, Prossime Uscite + rollback su errore) e sincronizzazione automatica dello stato serie (`_sync_series_status`) anche su `add_episode_log` e `delete_episode_log` in `backend/domains/trackers/service.py`.
- **Pulizia Sezioni Vuote & Ordinamento Storico Diario Mobile (`MobileTVSeriesDiarySlide.tsx`, `diarySortUtils.ts`, `useMobileTVDiaryLogic.ts`)**:
  - *"I prossimi da guardare"*, *"Da riprendere"* e *"Nuove serie"* vengono nascoste automaticamente quando vuote (eliminando il vecchio riquadro segnaposto); se tutte e tre sono vuote compare un `EmptyState` centrato (*"Al momento non hai serie da guardare."*) mantenendo lo storico accessibile tirando verso il basso.
  - Ordinamento deterministico dello storico (`sortDiaryWatchedHistory`): a parità di giorno locale, episodi della stessa serie vengono sempre mostrati in ordine crescente di stagione ed episodio (es. `E1050` sopra e `E1051` subito sotto).
- **Cristallizzazione Data/Ora Recensioni Episodi (`reviewDateUtils.ts`, `useEpisodeDetailLogic.ts`, `router.py`, `service.py`, `test_episode_log_dates.py`)**:
  - Modificare voto, recensione, piattaforma o privacy senza cambiare giorno omette `watched_at` dal `PATCH` (con ulteriore verifica `Europe/Rome` lato server), lasciando cristallizzati data e orario originali; solo il cambio data esplicito imposta `00:00 UTC` (e una nuova recensione del giorno corrente cristallizza l'ora attuale). Corretto anche il calcolo della data locale nel form (`toLocalIsoDate`).
- **Prossime Uscite Mobile Senza Uscite Future — Opzione 1B (`MobileTVEpisodesTimeline.tsx`, `useMobileTVEpisodesTimeline.ts`, `useMobileTVTimelineData.ts`, `tvEpisodesTimelineUtils.ts`)**:
  - In assenza di episodi oggi o futuri, la vista parte ancorata in fondo sull'`EmptyState` a schermo intero con tutte le ultime uscite nascoste sopra in ordine cronologico crescente (tirando verso il basso come nel Diario, con recupero illimitato oltre i 2-3 mesi, compensazione scorrimento pre-paint a `0ms` e refactoring modulare dell'hook da 506 a 232 righe).

### [TRACKERS-048] Sincronizzazione Bidirezionale Film con Bingers & Letterboxd + Fix Touch/Slittamento `StarRating` Mobile (🟢 Completato)

#### 📋 Descrizione & Funzionalità Implementate
Estesa la portabilità dei Trackers al catalogo Film su Desktop e Mobile (sia per **Bingers** sia con una nuova integrazione dedicata per **Letterboxd**) e risolto il bug di selezione/slittamento touch sulle valutazioni a stelle su smartphone:
- **Estensione Bingers Sync ai Film (`bingers_sync.py`, `bingers_utils.py`, `bingers_import_series.py`, `bingers_import_movies.py`, `bingers_export.py`)**:
  - Rimosso il salto temporaneo dei film (`movies_skipped`); importazione ed esportazione completa dei 4 CSV (`library.csv`, `watches.csv`, `ratings.csv`, `lists.csv`) e `.zip` per sia Serie TV sia Film.
  - Promozione automatica a `watched` per film presenti in `watches.csv` o `ratings.csv`, creazione log di visione automatica se marcati visti da `library.csv`, gestione idempotente dei rewatch incrementali (`plays` da 1 → 2) sia per film che per episodi, creazione tracking serie per episodi standalone e gestione completa delle liste miste (`media_type='movie'` / `'tv'`) inclusa la lista `Preferiti`.
  - Modularizzazione del vecchio monolite `bingers_sync.py` (785 righe) in 5 moduli coesi e snelli (<340 righe), più fix anteprima liste miste in `TrackerListManagerModal.tsx` e report UI a 6 contatori in `BingersSyncCard.tsx` / `MobileBingersSyncCard.tsx`.
- **Nuova Integrazione Bidirezionale Letterboxd (`letterboxd_resolver.py`, `letterboxd_sync.py`, `letterboxd_export.py`)**:
  - Endpoint `POST /trackers/sync/letterboxd/import` e `GET /trackers/sync/letterboxd/export` (con `proxy_read_timeout 180s` in `nginx.conf`), hook `useLetterboxdSync.ts` e card dedicate `LetterboxdSyncCard.tsx` / `MobileLetterboxdSyncCard.tsx` in **Impostazioni → Sincronizzazione**.
  - Supporto diretto allo `.zip` ufficiale di Letterboxd o a singoli CSV (`watched.csv`, `watchlist.csv`, `diary.csv`, `ratings.csv`, `reviews.csv`, `likes/films.csv`, `lists/*.csv`), escludendo automaticamente `deleted/` e `orphaned/`.
  - Risoluzione parallela ad alta precisione `(Name, Year) → tmdb_id` (`en-US` + fallback ±1 anno + scoring su titolo/anno/popolarità) con fetch metadati localizzati in italiano (`populate_tmdb_movie_from_raw` estratto in `movie_service.py`), fusione anti-duplicato `diary.csv` + `reviews.csv` + `watched.csv` con priorità a `Watched Date`, preferiti da `likes/films.csv` ed export ZIP compatibile con l'importer ufficiale Letterboxd.
- **Fix Valutazione a Stelle Touch & Slittamento (`StarRating.tsx`)**:
  - Sostituito il doppio gestore `onTouchEnd` + `onClick` (causa di azzeramenti/sfalsamenti su WebView mobile) con Pointer Events unificati (`onPointerDown`/`Move`/`Up`/`Cancel` + `setPointerCapture` + `touch-none`), calcolo geometrico preciso sui 5 slot stella e sui gap intermedi per tap a mezze stelle e slittamento fluido da `0.0` a `5.0`, e ingrandimento touch-friendly (`w-8 h-8 gap-2`) nei form recensione mobile (`MobileMovieReviewForm`, `MobileEpisodeReviewForm`, `MobileSeriesReviewForm`).

### [TRACKERS-047] Ottimizzazione 0ms Inserimento Storico Episodi/Stagioni Serie TV Mobile & Modularizzazione Hook Trackers (🟢 Completato)

#### 📋 Descrizione & Funzionalità Implementate
Eliminata la latenza su smartphone durante la spunta storica (e normale) di episodi e stagioni Serie TV, con contestuale scomposizione modulare degli hook oltre soglia dimensionale:
- **Optimistic UI Sincrona a 0ms & Batch Stagioni (`useEpisodeWatchMutations.ts` + `episodeWatchCacheUtils.ts`)**: aggiornamento sincrono in RAM delle cache `detail` e `series` prima di `cancelQueries`, snapshot isolato per singolo `episode_id` (rollback sicuro anche con tocchi concorrenti), mutazione `batchToggleEpisodesWatched` (concorrenza controllata a blocchi di 6) per intere stagioni/reset multipli senza cicli `forEach`, ottimizzazione `markAllEpisodesWatched` e invalidazione finale unica (`isMutating <= 1`).
- **Propagazione `isHistoricMode` & Rimozione `JSON.stringify`**: passato `isHistoricMode` anche a `MobileEpisodeDetailView` / `useEpisodeDetailLogic` e sostituito il confronto profondo `JSON.stringify` in `useTVSeriesPageLogic` con controllo diretto per riferimento.
- **Scomposizione Modulare (<270 righe per file, Zero `any`)**: suddivisi `useTrackersMutations.ts` (in `useEpisodeWatchMutations`, `episodeWatchCacheUtils`, `useEpisodeLogMutations`, `useSeriesQuoteMutations`, `useMediaListAndPlatformMutations`), `useTVSeriesPageLogic.ts` (in `useSeriesDetailNavigationState`, `useSeriesTMDBSearchAndDiscover`) e `useEpisodeDetailLogic.ts` (in `useEpisodeReviewComments`, `episodeDetailUtils`).

### [CAPSULE-001] Verifica Lettura Lettere dal Futuro Sbloccate, Stato Lettura (`read_at`) & Modali Desktop/Mobile (🟢 Completato)

#### 📋 Descrizione & Funzionalità Implementate
Verificato e rifinito end-to-end il flusso di apertura, visualizzazione e stato di lettura delle capsule temporali sbloccate:
- **Stato Lettura Persistente (`read_at`)**: aggiunta colonna `read_at` su `time_capsules` (migrazione Alembic idempotente `s8t9u0v1w2x3` + compatibilità avvio in `backend/core/models.py`), endpoint `PATCH /api/v1/time-capsules/{capsule_id}/read` e mutation ottimistica a `0ms` in `useTimeCapsules.ts` (aggiornata sia al tap in lista/cassetto sia via deep-link da notifica). Il pallino sull'icona busta su mobile e gli indicatori sulle card segnalano esclusivamente le lettere sbloccate non ancora lette.
- **Modale Lettura Mobile Full-Screen (`MobileTimeCapsuleReadModal.tsx`)**: modale dedicato a tutta pagina su `MobileBaseModal` (`z-[10070]`, `backPriority={30}` superiore al cassetto, intercettazione `Escape`), intestazione essenziale `"dal DD MMMM YYYY HH:mm"`, cestino rapido a sinistra della `X`, corpo pulito con oggetto, `"Consegnata il DD MMMM YYYY alle HH:mm"` e testo lettera senza footer inferiore.
- **Modale Lettura Desktop (`TimeCapsuleReadModal.tsx`)**: spostato in `createPortal(..., document.body)` (`z-[9999]`) per oscurare correttamente l'intera viewport compreso il menu laterale; header neutro `bg-slate-50` con `"dal DD MMMM YYYY HH:mm"`, cestino + `X` nello stile Task/Eventi, corpo diretto senza riquadri ridondanti né footer e helper condiviso `timeCapsuleUtils.ts`.

### [NOTIF-002] Promemoria Multipli Task & Eventi, Scheduler Proxmox & Sblocco Automatico Time Capsule (🟢 Completato)

#### 📋 Descrizione & Funzionalità Implementate
Implementato il sistema completo di promemoria multipli automatici su Task ed Eventi (Desktop & Mobile) con esecuzione periodica su `vita_backend` (Proxmox):
- **Modello Dati & Migrazione Idempotente (`r7s8t9u0v1w2`)**: aggiunta colonna `reminders` (`JSON` array di regole `{ value, unit }`) su `tasks` ed `events` + tabella tecnica `reminder_dispatches` (`UNIQUE(entity_type, entity_id, occurrence_key)`) per garantire zero doppioni al riavvio e supportare pienamente gli eventi ricorrenti (`rrule` + `esclusioni`).
- **Scheduler Proxmox (`backend/domains/notifications/reminder_scheduler.py`)**: loop asincrono ogni 60s in `lifespan` con finestra catch-up di 10 minuti, calcolo calendario reale (`dateutil.relativedelta` in `Europe/Rome`, invio alle `09:00` per Task ed Eventi *Tutto il giorno*), esclusione task completati (`fatto = True`), pulizia automatica dispatch su modifica/cancellazione e sblocco automatico in background delle Capsule Temporali scadute tramite `deliver_due_capsules_for_user`.
- **Notifiche Push & Deep-Link**: nuovo canale Android `vita_reminders`, tipi permanenti `TASK_REMINDER` / `EVENT_REMINDER` con `target_date` e apertura diretta di `/giorno?date=YYYY-MM-DD` tramite `DayContext`.
- **UI Desktop & Mobile (`ReminderTriggerButton`, `ReminderPickerModal`, `ReminderUnitPickerModal`, `ReminderSummaryBadges`)**: pulsante sveglia all'estremo destro di `Scadenza` / `Ora Inizio` (grigio disabilitato senza data, blu attivo con data e promemoria impostati), modale centrale stile `Nuova Categoria` con multi-selezione preimpostati + sezione *Personalizzata* su rigo unico (numero + selettore frequenza + `+ Aggiungi`) e badge riepilogo nei modali di dettaglio.

### [FEAT-010] Database, Sincronizzazione Citazioni Giornaliere & Modulo Archivio `Citazioni & Autori` (🟢 Completato)

#### 📋 Descrizione & Funzionalità Implementate
Centralizzata nel backend la gestione della citazione del giorno e introdotto l'archivio personale su Desktop e Mobile:
- **Backend & Migrazione (`backend/domains/quotes/`, `q6r7s8t9u0v1`)**:
  - Tabella `user_quotes` per le citazioni personali private per utente (`text`, `author` opzionale con fallback visuale `"Personale"`).
  - Tabella `daily_quote_selections` con vincolo univoco `(scope_key, quote_date)`: usa `scope_key = "global"` per utenti senza citazioni personali (stessa citazione per tutti) e `"user:<id>"` per utenti con almeno una citazione personale (mazzo unito `quotes.csv` + frasi personali visibili solo al proprietario, sincronizzate tra tutti i dispositivi e con svuotamento automatico dello storico al completamento del mazzo).
  - Lettura dinamica di [`quotes.csv`](file:///c:/Users/Fabrizio/Desktop/app/smart/v14/frontend/public/quotes.csv) (`csv_loader.py` con cache `mtime`) così da includere automaticamente future integrazioni al file senza migrazioni DB.
  - Endpoint `/api/v1/quotes/daily` e CRUD `/api/v1/quotes/personal`.
- **Frontend & Archivio (`/quotes` Desktop & Mobile)**:
  - Aggiornato [`useDailyQuote.ts`](file:///c:/Users/Fabrizio/Desktop/app/smart/v14/frontend/src/hooks/useDailyQuote.ts) su TanStack Query con cache locale anti-sfarfallio e refresh a mezzanotte, mantenendo invariata la UI dei widget Home.
  - Nuovo modulo [`QuotesPage.tsx`](file:///c:/Users/Fabrizio/Desktop/app/smart/v14/frontend/src/views/Archive/QuotesPage.tsx) integrato in [`archiveModules.ts`](file:///c:/Users/Fabrizio/Desktop/app/smart/v14/frontend/src/data/archiveModules.ts) con mutazioni ottimistiche a 0ms (`usePersonalQuotes.ts`), slider `Citazioni` / `Autori`, tabella autori ordinabile con conteggio citazioni e filtro rapido per autore, origine (`Tutte` / `Personali` / `Base`) e parola chiave.
  - Fix `useDynamicPageSize` (`measureFirstChild: false`) per stabilizzare la paginazione nelle griglie multi-riga.

### [FEAT-016] Lettere al Futuro Te (Time Capsule) — Backend, Webpage Desktop & Mobile (🟢 Completato)

#### 📋 Descrizione & Funzionalità Implementate
Realizzata l'infrastruttura completa delle capsule temporali e le interfacce dedicate Desktop e Mobile:
- **Backend & Cifratura At-Rest (`backend/domains/time_capsules/`)**: tabella `time_capsules` (migrazioni Alembic `n4o5p6q7r8s9` e `p5q6r7s8t9u0`), cifratura simmetrica `Fernet` (`enc:v1:`) su `title` e `content` con chiave `TIME_CAPSULE_ENCRYPTION_KEY` (o derivata HKDF da `SECRET_KEY`), occultamento reale lato API prima di `unlock_at`, contatore anonimo delle capsule sigillate in viaggio ed eliminazione consentita solo dopo lo sblocco.
- **Notifica Permanente & Push (`TIME_CAPSULE_UNLOCKED`)**: rilascio atomico tramite `unlock_notified_at` in fase di fetch interazioni con messaggio `"La tua capsula temporale sigillata il DD/MM/YYYY si è sbloccata!"`, supporto push Android e deep-link diretto `/time-capsule?capsuleId=<id>`.
- **Restyling Tab Messaggi (`MessagesTab.tsx`, `NotificationsSidebar.tsx`, `MobileNotificationsSheet.tsx`)**: tab rinominata in `"Messaggi"`, rimozione box blu informativo, aggiunta pulsante `"Scrivi al futuro te!"` sopra la lista amici e spostamento dell'avviso di autodistruzione nel placeholder del campo testo.
- **Webpage Desktop (`/time-capsule`, `TimeCapsulePage.tsx`, `TimeCapsuleComposerCard.tsx`)**: intestazione `"Scrivi al futuro Te"`, layout a 4 colonne senza scrollbar di pagina (3 colonne compositore con titolo, textarea a espansione, preset rapidi + `DatePicker` popover su `"Personalizzato"`, conferma tramite `ConfirmDialog`; 1 colonna destra con contatore anonimo centrato, elenco lettere sbloccate, modale di lettura `TimeCapsuleReadModal` ed eliminazione ottimistica 0ms).
- **Vista Mobile a Modale a Tutta Pagina (`MobileTimeCapsuleView.tsx`, `MobileTimeCapsuleDrawer.tsx`, `MobileTimeCapsuleExpiryModal.tsx`)**: modale full-page (`MobileBaseModal`) con titolo essenziale `"Scrivi al futuro te"`, pulsante lettera in header accanto alla `X` che apre un cassetto dal basso (`z-[10050]`) con il contatore delle capsule in viaggio in cima e le lettere consegnate sotto (`TimeCapsuleReadModal` a `z-[10070]` con `useBackHandler`), corpo dedicato a oggetto e testo e footer 50/50 con pulsante unico Scadenza (`SelectModalDialog` con preset e `"Personalizzato"` su `DatePicker` overlay) e pulsante `Sigilla`.

### [FEAT-013] Archivio Notifiche & Avvisi Permanente — Desktop & Mobile (🟢 Completato)

#### 📋 Descrizione & Funzionalità Implementate
Creata la sezione dedicata allo storico permanente delle notifiche (`/notifications`), integrata nell'Hub Archivio sotto la nuova sezione **Sistema & Notifiche**:
- **Helper Condiviso (`notificationUtils.ts`) & Cache 0ms (`useNotifications.ts`)**: centralizzate classificazione (`shopping`, `media`, `system`), formattazione messaggi (inclusi commenti/menzioni alle stagioni `SEASON_REVIEW_*`), badge colorati e deep-link di navigazione; aggiunti aggiornamenti ottimistici a 0ms su lettura.
- **Tabella Unificata (`NotificationsPage.tsx`, `useNotificationArchiveData.ts`)**: elenco unificato in RAM (escludendo `EPHEMERAL_MSG`) con statistiche nell'header (*Totali*, *Non lette*, *Spesa*, *Media*, *Sistema*), colonna tipologia con badge colorati, colonna data nel formato `DD/MM/YYYY HH:mm`, ordinamento per colonne e apertura diretta al tap.
- **Ricerca & Filtri (`NotificationFilterModal.tsx`)**: ricerca testuale su messaggio/autore/contesto, filtro per tipologia, stato di lettura (`Tutte`, `Non lette`, `Lette`) e intervallo date (`ArchiveFilterDateRange`) allineato a `EventFilterModal`.

### [ARCHIVE-001] Riallineamento Hub Archivio, Scrollbar Reattive & Catalogo Prodotti in `Spesa & Liste` (🟢 Completato)

#### 📋 Descrizione & Funzionalità Implementate
- **Unica Sorgente di Verità (`archiveModules.ts`)**: unificati ordine, titoli, descrizioni, icone e accent color tra Hub Desktop (`ArchivePage.tsx`), Hub Mobile (`MobileArchiveHubSection.tsx`), header mobile (`useMobileHeaderLogic.ts`) e sidebar Desktop (`AppShellLayout.tsx`, risolvendo l'evidenziazione su `/shopping-archive`), con raggruppamento in 4 sezioni (*Agenda & Attività*, *Organizzazione & Bilanci*, *Spesa & Acquisti*, *Sistema & Notifiche*) e griglia Desktop dinamica senza limite fisso a 10 slot.
- **Scrollbar a Scomparsa Reattiva**: aggiornati Hub, `ArchiveTableContainer` e griglie di Countdown, Abitudini e Note con `modal-scrollbar` + `useFadeScrollbar` (visibile solo al passaggio del mouse o durante lo scorrimento).
- **Vista Catalogo `Prodotti` in `Spesa & Liste` (`/shopping-archive`)**: aggiunta la vista `Prodotti` con selettore dedicato `ShoppingArchiveViewSelect` (modale centrato `SelectModalDialog` su Mobile e `PortalDropdownMenu` su Desktop), creazione nuovo prodotto (`POST /products`), filtri per marche/acquisti e scheda dettaglio (`ShoppingCatalogProductDetailModal`) con storico prezzi, gestione marchi/giudizi e rinomina Admin.
- **Fix Mobile Header Anno**: stabilizzata l'altezza minima (`min-h-9`) di `MobileAgendaPeriodHeader.tsx` nella vista Anno per evitare sbalzi verticali cambiando anno.

### [WEATHER-002] Sistemazione & Integrazione Completa Meteo Open-Meteo — Desktop & Mobile (🟢 Completato)

#### 📋 Descrizione & Funzionalità Implementate
Revisione completa del motore meteo e integrazione simmetrica su tutta l'interfaccia **Desktop** e **Mobile**:
- **Backend & Layer Dati Open-Meteo**: Previsioni fino a **16 giorni** (`timezone=auto`), ultimi 7 giorni in RAM, archivio storico mensile on-demand (`/weather/history`, cache 12h), geocoding città e reverse geocoding GPS (`/weather/reverse`), con vento/raffiche/direzione (`km/h`), temperatura percepita, probabilità e accumulo pioggia, alba/tramonto, UV e medie giornaliere di pressione (`hPa`), nuvolosità e umidità.
- **HomePage Desktop & Home Mobile**:
  - Su Desktop, finestra atmosferica interattiva (`WeatherAtmosphereCard`) scomposta in moduli snelli con paesaggi vettoriali 100% opachi, precipitazioni naturali e calcolo astronomico reale della fase lunare (`moonPhaseUtils.ts`).
  - Su Mobile, nuova **striscia superiore rotante Citazione ↔ Meteo** (`MobileRotatingBriefingStrip` + `useMobileRotatingBriefing`) con ciclo automatico a 8s, swipe orizzontale col dito, espansione inline delle citazioni lunghe con pausa intelligente della rotazione e apertura diretta del modale meteo al tocco.
- **Viste Agenda Desktop & Mobile (`/giorno`, `/settimana`, `/mese`)**: Badge meteo dedicati nella testata *Eventi* di `/giorno` (compatta ed espansa), nelle intestazioni giornaliere di `/settimana` e nelle celle + popup di anteprima giorno di `/mese`, con deduplicazione mensile TanStack Query per lo storico.
- **Modale Dettagli Meteo (`WeatherDetailModal`) & Impostazioni Mobile**:
  - Intestazione pulita con il solo nome della località; apertura **a tutta pagina (`100dvh`)** su smartphone con supporto al tasto Indietro Android; i 6 riquadri illustrati (`WeatherMetricsSidebar`) scorrono fluidamente nel corpo mobile posizionandosi dopo la striscia oraria su *Oggi* e **sopra la griglia oraria compatta `6×4`** nei giorni passati o futuri.
  - Nuova scheda `MobileWeatherSettingsCard` in *Impostazioni → Sincronizzazione & Servizi* con toggle rapido, rilevamento GPS automatico e ricerca località in modale centrato (`MobileWeatherCityModal`).

### [CAL-003] Copia & Duplicazione Rapida Eventi e Task — Desktop & Mobile (🟢 Completato)

#### 📋 Descrizione & Funzionalità Implementate
Introduzione del pulsante **Copia** (`CopyIcon` a due rettangoli sovrapposti) nell'intestazione dei modali di dettaglio di Eventi e Task sia su **Mobile** sia su **Desktop** (`MobileEventDetailModal`, `EventDetailModal`, `MobileTaskDetailModal`, `TaskDetailModal`):
- **Copia Eventi**: apre il modale di creazione *Nuovo Evento* (`MobileEventNewModal` / `EventNewModal`) copiando titolo, descrizione, categoria e luogo, e lasciando vuoti **Data Inizio** (obbligatoria prima del salvataggio), Data Fine, orari e ricorrenza.
- **Copia Task & Albero Sottotask**:
  - La copia nasce sempre come **task principale indipendente** (livello 1, senza scadenza e senza copiare eventuali livelli superiori) tramite `taskDuplicateUtils.ts` (`SubtaskTemplateNode`, `extractDescendantSubtree`, `countSubtreeNodes`, `getSubtreeMaxDepth`).
  - Se la task possiede sottotask figlie sotto di sé, si apre il modale centrato condiviso `TaskCopySubtasksModal` per scegliere tra *"Sì, copia con sottotask"* e *"No, copia solo questa task"*.
  - Nel modale di creazione (`MobileTaskNewModal` / `TaskNewModal`), il banner condiviso `TaskPendingSubtasksBanner` indica quante sottotask verranno clonate al salvataggio (con opzione *"Escludi"*), il selettore del padre rispetta automaticamente il limite `maxDepth` considerando i livelli figli inclusi, e al salvataggio `cloneSubtasksTree` ricrea ricorsivamente l'intero albero sottostante (tutte le figlie come *da fare* e senza scadenza).

### [INFRA-001] Migrazione Definitiva da NAS QNAP a Proxmox (🟢 Completato)

#### 📋 Descrizione & Stato Operativo
Migrazione definitiva dell'infrastruttura di produzione di **Vita** dal NAS QNAP al server **Proxmox**, ora pienamente operativo in produzione:
- **Architettura Proxmox Operativa**:
  - Host Proxmox: `192.168.11.19`
  - LXC App Python / Docker: `192.168.11.14:8181`
  - LXC PostgreSQL: `192.168.11.15:5432`
  - LXC Tailscale Gateway: `192.168.11.16` (subnet routing `192.168.11.0/24` + port-forwarding porte `8181`/`8000` verso `192.168.11.14` per il micro-tunnel `tsnet` dell'APK Android).
- **Cutover & Continuità**:
  - Switch hostname Tailscale completato (`smartagenda` puntato al nodo Proxmox), sincronizzazione finale database e `uploads/` eseguita, vecchi container QNAP dismessi dal servizio attivo.
  - Sistema di Backup Automatico 3-2-1 (`auto_backup.sh` su cron Proxmox + replica sul NAS QNAP con retention max 2 copie) attivo.
  - Riferimento operativo permanente in [`docs/MIGRAZIONE_PROXMOX.md`](file:///c:/Users/Fabrizio/Desktop/app/smart/v14/docs/MIGRAZIONE_PROXMOX.md).

### [BROADCAST-001] Servizio Messaggistica Broadcast & Avvisi di Sistema (🟢 Completato)

#### 📋 Descrizione & Obiettivo
Integrazione di un sistema completo di messaggistica di emergenza e avvisi di servizio gestibile direttamente dalla pagina riservata dell'amministratore/SuperUser (`/admin`), pensato specificamente per annunciare interruzioni temporanee per manutenzione del database, riavvio dei container o migrazione verso un nuovo server Proxmox:
- **Pannello Admin Dedicato (`AdminBroadcastSection.tsx` & `useAdminBroadcastLogic.ts`)**:
  - Nuova scheda orizzontale `📢 Avvisi & Broadcast` nella pagina `/admin`.
  - Box di stato live con indicatore animato `🟢 IN TRASMISSIONE`, anteprima reale del messaggio e pulsante con un solo click **«🛑 Termina / Rimuovi Avviso»** per revocare all'istante l'avviso una volta terminati i lavori di manutenzione.
  - Modelli rapidi preconfigurati (One-Click Presets): *"🔄 Cambio Server"*, *"🛠️ Manutenzione (20m)"*, *"⚡ Riavvio Rapido (5m)"*.
  - Scelta del livello di gravità (*Info* ℹ️, *Allerta* ⚠️, *Critico* 🛑) e selezione dei canali di diffusione (*Pop-up immediato* e *Notifica Inbox permanente*).
  - Storico consultabile degli avvisi trasmessi con data, autore e possibilità di eliminazione definitiva.
- **Finestra Pop-up Globale Intelligente (`SystemBroadcastModal.tsx` & `useSystemBroadcast.ts`)**:
  - Finestra modale centrata responsive in primo piano con sfondo oscurato e sfocato (`backdrop-blur-xs`), visibile sia da desktop che da smartphone.
  - Ricezione sia all'avvio dell'app che istantanea durante la normale navigazione tramite heartbeat polling ultraleggero a 15s via TanStack Query.
  - Pulsante *"✓ Ho capito, chiudi"* che memorizza la presa visione in locale (evitando che il pop-up ricompaia ai successivi cambi pagina per lo stesso avviso).
  - Pieno supporto tastiera (tasto `Escape`) e integrazione nativa con il tasto Indietro su Android (`useBackHandler`).
- **Canale Inbox & Allineamento Notifiche (`SYSTEM_ALERT`)**:
  - Recapito massivo opzionale di un record permanente di interazione (`SYSTEM_ALERT`) nell'Inbox di tutti gli utenti registrati.
  - Badge dedicato ambrato *"📢 Avviso di Sistema"* nel cassetto notifiche con marcatura automatica come letto al click.
- **Database, Idempotenza & Multi-Ambiente**:
  - Nuova tabella `system_broadcasts` con migrazione Alembic difensiva `g3b4c5d6e7f8` applicata e allineata con successo sia sull'ambiente di test che su produzione NAS (`family-smart` su `192.168.11.20`) e nuovo server Proxmox (`192.168.11.15`).
  - Fallback idempotente `CREATE TABLE IF NOT EXISTS system_broadcasts` integrato in `ensure_database_schema_compat()`.

### [ADMIN-001] Centro di Comando Admin / Zero-pgAdmin Console (Sanatoria & Editing Dati Multi-Dominio) (🟢 Completato)

#### 📋 Descrizione & Obiettivo
Creazione di una plancia di comando integrata riservata all'Admin/SuperUser (SU) che consente di correggere qualsiasi errore, refuso o incongruenza immesso o segnalato dagli utenti su tutte le tabelle ed entità chiave dell'applicazione, senza dover mai aprire strumenti client SQL esterni (DBeaver, pgAdmin) sul database reale ("Zero-pgAdmin Policy"):
- **Step 0 — Anagrafiche & Cataloghi Shopping (`AdminShoppingHubSection.tsx` & `components/admin/shopping/entities/`)**:
  - Nuova tab "Anagrafiche & Cataloghi" con 4 viste tabellari specializzate: Articoli/Prodotti, Marche/Brand, Negozi/Fornitori e Liste/Gruppi Spesa.
  - Endpoint `PATCH /api/v1/shopping/products/{id}` per correggere il nome o descrizione dell'articolo a catalogo con aggiornamento automatico e sincronizzazione immediata di tutti i riferimenti negli item delle liste attive.
  - Editing in linea e cancellazione protetta per marche e fornitori con ricalcolo utilizzi in tempo reale.
- **Step 1 — Categorie & Tag Utente (`AdminCategoriesSection.tsx` & `components/admin/categories/`)**:
  - Nuova 5ª scheda in AdminPage per la revisione centralizzata di categorie agenda, tag ed etichette (`user_categories`).
  - Endpoint `PATCH /api/v1/admin/categories/{id}` e `DELETE /api/v1/admin/categories/{id}` protetti per SuperUser.
  - Disaccoppiamento sicuro con `SET NULL` di task ed eventi associati alla categoria prima dell'eliminazione per preservare l'integrità referenziale.
  - Color picker integrato, filtro per utente e selezione rapida per ambito (Comune, Attività, Eventi, Tag, Umore).
- **Step 2 — Abitudini, Routine & Traguardi (`AdminHabitsGoalsSection.tsx` & `components/admin/habits_goals/`)**:
  - Nuova 6ª scheda in AdminPage per la gestione tabellare di Abitudini (`tipo = 'A'`), Routine (`tipo = 'R'`) e Conti alla Rovescia (`countdowns`).
  - Endpoint `GET`, `PATCH` e `DELETE` dedicati in `/api/v1/admin/habits` e `/api/v1/admin/countdowns`.
  - Calcolo relazionale dei log eseguiti (`logs_count` da `habit_log`) e periodi associati (`habit_period`).
  - Modifica rapida in linea di titoli, tipologie, target, regole di ricorrenza (`rrule`), date obiettivo e stati (`active`/`closed`).
- **Step 3 — Trackers Media & Piattaforme Streaming (`AdminMediaSection.tsx` & `components/admin/media/`)**:
  - Nuova 7ª scheda in AdminPage per i trackers multimediali: Piattaforme di Visione Custom (`tv_user_platforms`), Liste Multimediali (`media_lists`) e Citazioni TV/Film (`tracker_tv_quotes` & `tracker_movie_quotes`).
  - Endpoint `GET`, `PATCH` e `DELETE` dedicati in `/api/v1/admin/media/platforms`, `/api/v1/admin/media/lists` e `/api/v1/admin/media/quotes`.
  - Conteggio visioni collegate su episodi e film con disaccoppiamento sicuro `SET NULL`, gestione visibilità liste e rettifica testi citazioni.
- **Principi Architetturali Rispettati**:
  - Calcoli e filtri incrociati in RAM client a 0ms ("Regola del Mazzo di Carte").
  - Evidenziazione cromatiche delle bozze sporche (ambra), salvataggio ottimistico e rollback automatico in caso di errore.
  - Piena aderenza a TypeScript Strict (zero `any`) e file modulari sotto i 300-350 righe.

---

## 🌤️ 0.1 Meteo & Servizi Ambientali

### [WEATHER-001] Integrazione Previsioni Meteo MET Norway (Proxy Backend, Finestra Dinamica HomePage, Adesivi Desktop & Mobile con Long Press 600ms, Impostazioni GPS/Città) (🟢 Completato)

#### 📋 Descrizione & Obiettivo
Integrazione completa del servizio di previsioni meteorologiche aperto e gratuito di MET Norway (`api.met.no`) e geocoding OpenStreetMap Nominatim per la ricerca geografica, con visualizzazione multipiattaforma (Desktop e Mobile):
- **Micro-Servizio Backend Proxy (`backend/domains/weather/`)**:
  - Piena aderenza ai Terms of Service di MET Norway: User-Agent identificativo obbligatorio (`VitaAgenda/15.2`), arrotondamento coordinate a 3 decimali per massimizzare il riuso della cache e meccanismo in-memory a 0ms con TTL di 30 minuti.
  - Endpoint pubblico `GET /weather/forecast` accessibile senza token (utilizzabile anche nella schermata di login) e `GET /weather/search` per la ricerca località via OpenStreetMap.
  - Persistenza della posizione scelta per utente nella colonna JSON `users.module_preferences.weather` con merge conservativo per non sovrascrivere altre preferenze, e default automatico a `Foggia, Puglia, Italia` (`lat: 41.4620, lon: 15.5433`) per utenti non configurati o offline.
- **Finestra Meteo Atmosferica in HomePage (`WeatherAtmosphereCard.tsx`)**:
  - Sostituita l'illustrazione statica in basso a destra con una finestra scenica dinamica a 60fps perfettamente incorniciata nel layout originale (`xl:col-span-7`, altezza bloccata `155px`, zero layout shift).
  - 8 scenari meteorologici realistici animati in CSS/SVG:
    1. *Sereno Giorno*: sole luminoso pulsante con raggi rotanti morbidi e riflessi caldi.
    2. *Sereno Notte*: cielo blu notte profondo, mezza luna argentata e stelle scintillanti (`twinkle`).
    3. *Parzialmente Nuvoloso*: nubi soffici a doppio strato che scivolano in parallasse.
    4. *Coperto*: cielo grigio perla/ardesia con nuvole dense stratificate.
    5. *Nebbia / Foschia*: atmosfera ovattata con banchi di nebbia densi e sfumati a strati orizzontali fluttuanti con `backdrop-blur`.
    6. *Pioggia / Rovesci*: cielo piovoso con gocce animate a cascata diagonale.
    7. *Temporale*: pioggia battente veloce con lampi intermittenti e fulmine stilizzato a bagliori.
    8. *Neve*: fiocchi bianchi candidi che cadono lenti con oscillazione a zigzag.
  - Badge sovraimposto con località, temperatura e meteo attuale, e fallback automatico all'Oasi Naturale originaria in caso di disattivazione.
- **Adesivi Fluttuanti Multipiattaforma (`WeatherBadge.tsx`)**:
  - **Desktop (`AppShellLayout.tsx`, `agendaRoutes.ts`)**: Adesivo in alto a sinistra (`top-3 left-4 z-30`) in stile vetro satinato, mostrato **esclusivamente nelle pagine dell'Agenda** (`Home`, `Giorno`, `Settimana`, `Mese`, `Anno`) ed escluso da Shopping, Trackers, Impostazioni, Archivio e Admin; apertura al click di modale dettagli orario/giornaliero ad alto livello (`createPortal` su `document.body` a `z-[10000]`), senza toccare il layout di nessuna pagina.
  - **Mobile (`MobileAppShell.tsx`)**: Adesivo ergonomico in basso a destra (`bottom-4 right-4 z-40`), compatto a riga singola, con apertura esclusiva a **Tocco Prolungato (Long Press 600ms)**: totalmente immune allo scorrimento degli elenchi (cancellazione immediata per movimenti >8px), con animazione di compressione a pressione (`scale-90` con ring blu) e micro-vibrazione aptica (`navigator.vibrate(35)`). Aggiunto `pb-20` al contenitore scroll per garantire visibilità completa agli ultimi elementi.
  - **Login (`LoginPage.tsx`)**: Ripristinata l'interfaccia di accesso minimale e focalizzata originale senza il widget meteo.
- **Impostazioni & Rilevamento GPS (`WeatherSettingsCard.tsx`)**:
  - Sezione dedicata in Impostazioni > Integrazioni con toggle attivazione, rilevamento posizione tramite geolocalizzazione del browser e campo di ricerca città con autocompletamento.

---

## 📺 1. Media & Trackers (Serie TV & Film)

### [TRACKERS-045] Porting Mobile: Scheda Attori/Registi, Navigazione a Stack Cross-Media & Rating Compatti (Stagioni, Episodi, Serie TV & Film) (🟢 Completato)

#### 📋 Descrizione & Obiettivo
Completato e rifinito il porting su vista Mobile delle funzionalità di esplorazione **attori/registi** e della gestione **voti/recensioni** su Episodi, Stagioni, Serie TV e Film (mantenendo intatto il layout Desktop):
- **Scheda Attore/Regista Mobile (`MobilePersonDetailModal.tsx`, `MobilePersonCreditsSection.tsx`, `usePersonDetailData.ts`)**:
  - Header condiviso con Desktop (`PersonDetailHeader.tsx`) e tendina biografia (`PersonBioCurtainOverlay.tsx`) richiudibile tramite la sola freccia verso l'alto (`iconOnlyReduce`) con rispetto safe-area top.
  - Barra di ricerca a tutta ampiezza (rimosse le pillole superiori di filtro) e sezioni **"Film"** e **"Serie TV"** in stile catalogo mobile: pillola centrale grigia cliccabile per comprimere/espandere con animazione stile riduzione finestra e griglia locandine a 3 colonne con bordi colorati per stato di tracciamento.
  - Cast cliccabile esteso anche alla vista cinema mobile (`MobileCinemaOverviewView.tsx`).
- **Navigazione Cross-Media a Stack (`TrackerModalStackContext.tsx` & `TrackerModalStackHost.tsx`)**:
  - Cronologia a pila per i modali Trackers (Serie TV ↔ Attore/Regista ↔ Film ↔ Correlati/Saghe): cliccando `X` o premendo il tasto Indietro Android si risale passo dopo passo al modale precedente (preservando ricerca, sezioni chiuse e posizione di scroll della scheda persona) invece di chiudere tutto e tornare alla home.
  - Host unico a `z-[10038]` con `React.lazy` protetto da `!IS_MOBILE_BUILD` per tree-shaking pulito dell'APK Android.
- **Barra Voti Mobile su Riga Singola & Dettaglio Stagioni (`MobileTrackerRatingsBar.tsx`, `MobileEpisodeMainOverview.tsx`, `MobileSeasonMainOverview.tsx`)**:
  - Barra voti compatta e bilanciata su riga singola posizionata in alto nel dettaglio Episodio/Stagione e nelle schede **Recensioni & Citazioni** di Serie TV (rimossa la finestrella *"Voti per Stagione"* su Mobile) e Film: `TMDB` numerico arrotondato al 1° decimale (`1..9`) + stella a sinistra, voto personale a 5 stelle al centro, `Amici` numerico arrotondato a `0.5` + stella a destra (`formatRatingOneDecimal`, `formatRatingHalfStep`).
  - **Dettaglio Stagione Mobile**: 4 colonne bilanciate su riga singola (`TMDB | Media Ep. | Stagione | Amici`) con 5 stelle gialle per media episodi e 5 stelle ambra per voto stagione (o `Aggiungilo!` in nero bold), titolo stagione lasciato esclusivamente sul banner superiore (rimosso il duplicato blu nella barra metadati), locandina della stagione (`w780`, fallback backdrop serie) ingrandita e inquadrata nel banner superiore (`object-cover object-[50%_30%]`) e **Sinossi Stagione** a tutta larghezza.
- **Intestazioni Fisse Liste Recensioni & Voti Amici su Mobile**:
  - Bloccata in cima la barra di intestazione (titolo + *"Nuova recensione"* / titolo amici) con scorrimento indipendente delle sole card sottostanti in `MobileEpisodeMyReviewsList.tsx`, `MobileSeriesMyReviewsList.tsx`, `MobileMovieMyReviewsList.tsx`, `FriendsReviewsListView.tsx` e `FriendDetailReviewsView.tsx` (tramite prop `mobileFixedHeader`, lasciando Desktop invariato).

### [TRACKERS-046] Barra Liste Adattiva Anti-Sovrapposizione Locandina & Sidebar Laterali Scorrevoli (Serie TV & Film) (🟢 Completato)

#### 📋 Descrizione & Obiettivo
Risolta la collisione delle pillole liste con la locandina nei modali dettaglio desktop di Serie TV e Film e migliorata la transizione visiva delle sidebar interne Liste e Amici:
- **Misurazione Reale Rispetto alla Locandina (`useListsBarOverflow.ts` & `TrackerDetailListsBar.tsx`)**:
  - Nuovo custom hook dedicato (`useListsBarOverflow`) che misura in `useLayoutEffect` (zero sfarfallii) la distanza esatta in pixel tra il margine destro della barra liste e il bordo destro reale della locandina (`posterRef`), lasciando `20px` di margine di sicurezza.
  - Aggiornamento live automatico tramite `ResizeObserver`, `window.resize`, cambio liste (`listsSignature`) e caricamento font; quando le pillole superano lo spazio disponibile vengono raccolte automaticamente nel pulsante circolare compatto a tre lineette (`≡`) che apre la sidebar delle liste.
  - Collegamento `posterRef` e `headerRef` esteso in modo simmetrico a `SeriesDetailModal`/`SeriesDetailHeader`/`SeriesDetailSidebar` e `MovieDetailModal`/`MovieDetailHeader`/`MovieDetailSidebar`, con chiusura mutuamente esclusiva tra pannello Liste e pannello Amici.
- **Animazione Scorrimento Laterale Sidebar Liste & Amici (`TrackerDetailSideDrawer.tsx`)**:
  - Estratto contenitore DRY condiviso `TrackerDetailSideDrawer` utilizzato sia da `TrackerDetailListsDrawer` sia da `TrackerDetailFriendsDrawer`.
  - Transizione fluida da destra verso sinistra in apertura (`translate-x-[102%]` → `translate-x-0` in `300ms`, curva `cubic-bezier(0.16, 1, 0.3, 1)`), rientro laterale in chiusura e backdrop leggero cliccabile per chiudere rapidamente il pannello.

### [TRACKERS-019] Giudizio & Voto alle singole Stagioni delle Serie TV (Valutazione per Stagione) (🟢 Completato)

#### 📋 Descrizione & Obiettivo
Implementato il sistema completo multi-log di valutazione (5 stelle con mezze stelle, archiviate in DB 1–10) e recensioni dedicate per le singole stagioni delle Serie TV su Desktop e Mobile, mantenendole escluse dalle statistiche globali `TVFullStats`:
- **Database & Migrazioni Alembic (`tv_user_season_logs`)**:
  - Nuovo modello `UserSeasonLog` in `backend/domains/trackers/models.py` con `rating`, `notes`, `review_visibility`, `watched_at` e indice composto `(user_id, series_tmdb_id, season_number)`.
  - Migrazioni Alembic idempotenti `k7e8f9a0b1c2` (creazione tabella e indici) e `l8f9a0b1c2d3` (rimozione definitiva della colonna `viewing_platform_id`), applicate e verificate sia su database di test (`test-smart`) che su produzione NAS (`family-smart`).
- **Backend API, Metadati Stagione & Notifiche Social**:
  - Nuovo servizio `season_service.py` ed endpoint `POST /series/{tmdb_id}/seasons/{season_number}/logs`, `PATCH /series/season-logs/{log_id}`, `DELETE /series/season-logs/{log_id}` e `GET /series/{tmdb_id}/seasons/{season_number}/friends-reviews`.
  - Arricchimento di `/trackers/series/{tmdb_id}/extras` con `overview` (con fallback IT → EN), `air_date`, `episode_count` e `vote_average` per ciascuna stagione, e caricamento bulk `season_logs` in `TVSeriesResponse`.
  - Supporto completo a commenti e menzioni `@username` (`SEASON_REVIEW_COMMENT`, `SEASON_REVIEW_COMMENT_THREAD`, `SEASON_REVIEW_MENTION`) con deep-link diretto `?open_season=` dall'Inbox notifiche.
- **Interfaccia Desktop & Mobile, UX & Qualità Codice**:
  - **Header Stagione Intelligente**: solo stelle (senza etichetta `"EP."`) differenziate per colore (**giallo** per media episodi in fallback, **ambra** per voto diretto alla stagione) + pulsantino **`i`** per aprire il dettaglio stagione.
  - **Scheda Dettaglio Stagione (`SeasonMainOverview` / `MobileSeasonMainOverview`)**: intestazione a riga singola con nome stagione, episodi visti (`watched/total`), range date prima–ultima puntata (data singola se coincidono) e pallino vista a destra; locandina a sinistra, sola sinossi scorrevole a destra e griglia voti **2×2** ancorata in basso (**TMDB | Amici** sopra, **Media Episodi | Il Tuo Voto** sotto).
  - **Form Snello & Optimistic UI 0ms**: riutilizzo di `SeriesReviewForm` / `MobileSeriesReviewForm` senza piattaforma (voto, testo, data, visibilità), aggiornamenti istantanei a 0ms (`useSeasonLogMutations.ts`) e sezione riepilogativa **"Voti per Stagione"** (`SeasonRatingsSummarySection.tsx`) nella scheda Recensioni della serie.
  - Refactor modulare con estrazione di `seasonDetailUtils.ts` per mantenere `useSeasonDetailLogic.ts` snello e conforme allo standard TypeScript strict (zero `any`).

### [TRACKERS-025] Ricerca & Filtro Multi-Persona (`AND`/`OR`) per Attori / Registi / Creatori (Film & Serie TV, Web & Mobile), Scheda Persona Cliccabile & Modali Dettaglio Film (🟢 Completato)

#### 📋 Descrizione & Obiettivo
Implementato il motore completo di ricerca e filtro per persone su Film e Serie TV (Web Desktop & Mobile), unito alla navigazione interattiva della filmografia dai modali di dettaglio e al perfezionamento dei modali Film:
- **Backend & Database (`credits_summary`, `people_service.py`)**:
  - Aggiunta la colonna JSON `credits_summary` su Film e Serie TV con migrazione Alembic idempotente (`j6d7e8f9a0b1`), allineata sia su ambiente di test sia sul DB di produzione (`alembic-prod.bat upgrade head`).
  - Nuovi endpoint `GET /trackers/people/search`, `GET /trackers/people/{person_id}` (con fallback biografia IT → EN e crediti Movie/TV deduplicati), estensione `with_people` / `people_mode` (`AND`/`OR`) su ricerca e discover Film/Serie TV, ed endpoint batch `POST /trackers/movies/sync-credits` / `POST /trackers/series/sync-credits`.
- **Autocompletamento Live Multi-Persona (`PeopleAutocompleteInput.tsx`)**:
  - Campo dedicato `Attori / Registi` (e creatori nelle Serie TV) nei filtri Desktop e Mobile con suggerimenti live da TMDB mentre si digita, gestione multi-nome separata da virgole, chip rimovibili e selettore **`Tutti (AND)`** / **`Almeno uno (OR)`**, integrato sia con il filtro locale in RAM sia con la ricerca globale TMDB e il backfill silenzioso in background.
- **Scheda Persona Cliccabile (`PersonDetailModal.tsx`, `PersonBioCurtainOverlay.tsx`, `PersonCreditCardGrid.tsx`)**:
  - Cast, registi e creatori cliccabili nelle schede dettaglio Desktop & Mobile (`MovieOverviewTab`, `SeriesOverviewTab`, `MobileMovieOverviewTab`, `MobileSeriesOverviewTab`) con apertura della scheda persona dotata di espansione biografia a tendina direttamente dalla testata (singolo pulsante `Riduci` in basso a destra), filtro rapido per `Tutti`/`Film`/`Serie TV` + ricerca interna, scrollbar a scomparsa automatica (`useFadeScrollbar`), badge sui titoli già in libreria e idratazione automatica completa (`useMovieDetail`) quando si apre un film non tracciato o cross-media.
- **Rifiniture Modali Dettaglio Film & Tooltip**:
  - Tab **`Orari`** su Desktop e Mobile (`MovieDetailSidebar`, `MobileMovieDetailModal`) mostrata solo quando il film ha spettacoli effettivi nella provincia selezionata (`useMovieCinemaAvailability`), menu laterale Desktop centrato verticalmente con proporzioni compatte per 4 tasti, tooltip piattaforme streaming in Portal (`DetailHeaderPlatforms.tsx`) e cerchio blu hover cast senza tagli anche sul primo attore a sinistra.

### [TRACKERS-035] Estensione Sincronizzazione Orari Cinema & Sale su Webpage Desktop (`MoviePage` & `MovieDetailModal`) (🟢 Completato)

#### 📋 Descrizione & Obiettivo
Estesa alla versione Webpage Desktop dei Film (`MoviePage` e `MovieDetailModal`) l'intera integrazione della programmazione cinematografica e degli orari in sala in tempo reale tramite ComingSoon:
- **Hook Condiviso Provincia (`useCinemaProvinceSelection.ts`)**: Persistenza su `localStorage` (`vita_cinema_province`) condivisa e sincronizzata istantaneamente via custom event tra la home desktop dei film, il modale di dettaglio e la vista mobile.
- **Carosello Continuo "In sala" nella Colonna Destra (`UpcomingMoviesWidget.tsx`, `useUpcomingMoviesCarousel.ts`, `MoviePage.tsx`)**:
  - Visibile nella modalità con citazioni allungate (mantenendo inalterato il widget calendario nella modalità compatta) senza finestra/sfondo esterno, utilizzando esclusivamente i film non visti presenti nella libreria dell'utente (zero dati mock).
  - **Layout Asimmetrico & Allineato**: Prima locandina ingrandita (`w-[130px]`) e successive ridotte (`w-[90px]`), tutte allineate al margine inferiore (`items-end`) e senza taglio verticale; pillola `📍 Provincia` posizionata in alto a destra nello spazio libero sopra le locandine secondarie; `EmptyState` pulito (*"Non ci sono film in sala al momento"*) quando la provincia non ha proiezioni di titoli in watchlist.
  - **Scorrimento Continuo a Scatto & Protezione Swipe-Back**: Cambio discreto un film alla volta con ciclo continuo circolare (al clic sulla seconda locandina o su rotellina/trackpad con intercettazione dell'asse dominante) e listener `wheel` non passivo (`passive: false`) con `overscroll-x-none` per impedire il gesto "indietro" del browser durante lo scorrimento orizzontale.
- **Scheda "Orari" nel Modale Dettaglio Film Desktop (`MovieDetailSidebar.tsx`, `MovieDetailModal.tsx`, `MovieCinemaShowtimesTab.tsx`, `useMovieUrlParams.ts`)**:
  - Posizionata come seconda voce fissa nel menu laterale (`Panoramica`, `Orari`, `Saga`, `Recensioni & Citazioni`) e sincronizzata tramite parametri URL.
  - Intestazione essenziale con il totale ingrandito (`X salX disponibilX`) sulla sinistra e la pillola `📍 Provincia` interattiva all'estremità destra (`ml-auto`).
  - Elenco sale cliccabile con nome, indirizzo, badge orari ordinati cronologicamente e apertura diretta su Google Maps al clic sulla card.

---

### [TRACKERS-036] Estensione Pulsante & Modale Piattaforme Utente ("Le mie") nel Catalogo Desktop (Film & Serie TV) (🟢 Completato)

#### 📋 Descrizione & Obiettivo
Esteso al guscio condiviso del catalogo Web Desktop (`TrackerLibraryShell`) il supporto completo per la configurazione e consultazione istantanea delle proprie piattaforme streaming attive (`users.streaming_providers`), comune sia alla pagina **Film** (`MoviePage`) che alla pagina **Serie TV** (`TVSeriesPage`):
- **Tasto "Piattaforme" Centrato nel Catalogo Desktop (`TrackerLibraryShell.tsx` & `UserPlatformsButton.tsx`)**:
  - Posizionato nella barra superiore della finestra del catalogo esattamente al centro tra la barra di ricerca (a sinistra) e l'occhio di stato (a destra), dotato di logo TV, etichetta testuale e badge contatore blu con il totale delle piattaforme attive.
  - Ancoraggio fisso del controllo di stato (`w-10`) per garantire stabilità visiva senza alcuno spostamento al passaggio del mouse sull'occhio espandibile.
- **Modale Piattaforme Desktop a 4 Colonne (`UserStreamingProvidersModal.tsx`)**:
  - **Barra di Ricerca Istantanea**: Campo di ricerca reattivo in alto con pulsante di pulizia rapida per trovare al volo qualsiasi piattaforma streaming italiana.
  - **Griglia a 4 Colonne**: Layout simmetrico con logo ufficiale TMDB centrato e nome piattaforma sotto ogni icona.
  - **Priorità & Bordo Blu per Piattaforme Attive**: Al tocco/click, salvataggio a 0ms nel profilo utente e riposizionamento automatico in cima alla griglia con bordo blu, spunta di conferma e sfondo azzurro.
  - **Azione "Azzera" nell'Header**: Pulsante con freccia curva (`RotateCcw`, rosso con hover dedicato) posizionato in alto a destra nell'header del modale a fianco del pulsante "X" di chiusura, visibile dinamicamente solo quando ci sono piattaforme attive.
  - **Altezza Fissa & Scrollbar Invisibile**: Altezza costante `h-[55vh]` con `content-start` (nessun rimpicciolimento durante la digitazione) e scrollbar nascosta (`no-scrollbar`).
  - **Sfumatura Morbida Calibrata**: Velo sfumato sottile (14px) con `maskImage` e padding superiore calibrato (`pt-3.5`), che lascia le piattaforme al 100% scoperte e nitide all'apertura intervenendo solo durante lo scorrimento verso l'alto.

---

### [TRACKERS-044] Standardizzazione Suite Liste Personali Mobile (`shared/lists/`) Filtrata per Tracker & Slider Header a Doppio Livello (🟢 Completato)

#### 📋 Descrizione & Obiettivo
Unificata e generalizzata l'intera sezione delle Liste Personali su Mobile per funzionare in modo isolato e coerente su Serie TV, Film e futuri tracker (`TrackerMediaType`), e perfezionata la fluidità dello slider nell'header mobile:
- **Suite Condivisa Liste Personali Mobile (`shared/lists/` & `trackerListUtils.ts`)**:
  - Creati i mattoncini condivisi `MobileTrackerPersonalListsModal`, `MobileTrackerListOverviewCard`, `MobileTrackerSortFilterModal`, `MobileTrackerCreateListModal` e gli hook `useMobileTrackerPersonalListsLogic` e `useMobileTrackerCreateListLogic` (eliminando i 5 vecchi file esclusivi serie).
  - Isolamento per singolo tracker (`mediaType: 'tv' | 'movie' | ...`): nella home di `trackers/film` e nel relativo modale *"Le mie liste"* vengono mostrate solo le liste che contengono film e nelle anteprime a collage compaiono solo le locandine dei film (e viceversa per le Serie TV).
  - Sincronizzazione intelligente in modifica: salvando una lista dall'interno di un tracker vengono aggiornati gli elementi di quel tracker preservando intatti gli elementi di altri tracker eventualmente presenti nella stessa lista mista.
  - Navigazione uniforme sul banner Dashboard *"Le tue liste"*: il tocco su qualsiasi punto del banner o sulle miniature delle liste apre sempre la panoramica *"Le mie liste"*.
- **Slider Header Mobile a Doppio Livello & Transizione Istantanea (`MobileHeaderTrackerSwitcher`, `MobileHeaderPeriodSwitcher`, `MobileRoutes`)**:
  - Sostituito il cambio colore singolo dei tasti con una pillola blu scorrevole GPU-accelerated (`translate3d`) dotata di maschera interna `overflow-hidden` e striscia di icone bianche contro-traslata in sincrono, lasciando le icone base sempre scure (`text-gray-600`) sulla traccia grigia ed eliminando qualsiasi ritardo di contrasto durante lo scorrimento.
  - Importate direttamente le viste principali Trackers in `MobileRoutes.tsx` con `<Suspense>` locale in `MobileAppShell.tsx`, evitando lo smontaggio dell'header al cambio scheda.

---

### [TRACKERS-043] Rifinitura Scheda Dettaglio Film Mobile, Catalogo & Standardizzazione Recensioni (Film, Serie TV & Episodi) (🟢 Completato)

#### 📋 Descrizione & Obiettivo
Rifiniti tutti i componenti di interazione rapida e visualizzazione dei Film e standardizzata l'intera suite delle recensioni mobile (Film, Serie TV ed Episodi) per garantire coerenza grafica, simmetria e densità informativa:
- **Catalogo & Dashboard Mobile Film**:
  - Tocco sul banner Dashboard *"I tuoi film"* e sulle relative locandine esteso all'intero catalogo per una navigazione intuitiva.
  - Uniformato in blu il badge *"Ultimo film ottenuto"* nella Dashboard (in precedenza arancione).
  - Rimosso il pallino ridondante sull'icona di stato (occhio) nel catalogo sia per Film che per Serie TV.
  - Risolto lo z-index del modale dettaglio film da catalogo (`z-[10030]` vs `z-[10025]`).
- **Rifinitura Scheda Dettaglio Film Mobile**:
  - Toggle rapido *"Visto"* sul banner accanto al titolo: pallino touch con spunta bianca su sfondo blu se visto, occhio grigio se non visto.
  - Pulsante lista/libreria: icona liste con spunta dinamica quando il titolo è presente in una lista personale.
  - Snellimento modale opzioni: rimossa opzione *"Rimuovi dalla libreria"* e tasto annulla inferiore superfluo.
  - Panoramica tecnica pulita: eliminato titolo *"Trama"*, mostrato il titolo originale in corsivo solo se diverso dal titolo italiano e senza prefissi, armonizzate le informazioni tecniche (anno, durata e regia in stile desktop).
  - Scheda Saghe ottimizzata: griglia a 3 colonne identica al catalogo, badge anno di uscita posizionato in alto a sinistra sulla locandina, eliminato titolo duplicato ed etichettatura unificata a *"Saga"*.
  - Selettore Piattaforme Recensione (`MobileTrackerPlatformSelectModal`): opzione *"Altra piattaforma..."* in prima posizione, seguita da *"Nessuna piattaforma specificata"* (default se vuoto) e ordinamento alfabetico A-Z.
- **Standardizzazione Recensioni Mobile (Film, Serie TV & Episodi)**:
  - Tasto *"Nuova Recensione"* con stile `AddButton`: pulsante compatto con bordo tratteggiato e icona più posizionato nella riga del titolo *"Le mie Recensioni"* in alto a destra, eliminando il vecchio pulsante sticky a tutta larghezza in basso in `MobileMovieMyReviewsList`, `MobileSeriesMyReviewsList` e `MobileEpisodeMyReviewsList`.
  - Layout Card Standardizzato su Due Righe:
    - *Primo rigo*: valutazione con stelline (`StarRating`) o *"Nessun voto"*, pallino separatore (`•`), data della visione, eventuale badge riquadro della piattaforma (se specificata) e al margine destro icona della privacy affiancata dal contatore commenti.
    - *Secondo rigo*: testo della recensione con limite massimo di due righe (`line-clamp-2`), non renderizzato quando il testo della recensione è assente.

---

### [TRACKERS-042] Riorganizzazione Architetturale Simmetrica Trackers (`shared/`, `series/`, `movies/`), Unificazione Nomenclatura `Tracker*`/`MobileTracker*` & Pulizia Wrapper/File Morti (🟢 Completato)

#### 📋 Descrizione & Obiettivo
Standardizzata l'organizzazione delle cartelle e la nomenclatura di tutti i componenti Trackers (sia Desktop in `src/components/trackers/` sia Mobile in `src/mobile/components/trackers/`) per garantire simmetria strutturale e immediata scalabilità verso futuri tracker (Libri, Giochi, Anime):
- **Architettura a 3 Cartelle Simmetriche (`shared/`, `series/`, `movies/`)**:
  - Eliminati i file sparsi nella radice di `trackers/` e suddivisi rigorosamente in tre domini speculari su Web e Mobile: `shared/` (con sottocartelle `catalog/`, `detail/`, `stats/` per i mattoncini comuni a tutti i media), `series/` (componenti esclusivi per stagioni, episodi, timeline e diario serie) e `movies/` (componenti esclusivi per saghe, cinema, orari in sala e film).
- **Unificazione della Nomenclatura (`Tracker*` / `MobileTracker*`)**:
  - Rinominati con prefisso neutro tutti i componenti condivisi che portavano ancora il nome storico `Series*` o `Media*`:
    - *Mobile*: `MobileTrackerCatalogHeader`, `MobileTrackerCatalogEyeMenu`, `MobileTrackerHorizontalCard`, `MobileTrackerDetailBanner`, `MobileTrackerDetailBottomBar`, `MobileTrackerFriendsDrawer`, `MobileTrackerListsDrawer`, `MobileTrackerListManagerModal` e le 4 sezioni statistiche serie (`MobileSeriesStats*Section`).
    - *Desktop*: `TrackerCard`, `RandomTrackerModal`, `TrackerFilterCustomSelect`, `TrackerDetailListsBar`, `TrackerDetailListsDrawer`, `TrackerDetailFriendsDrawer`, `TrackerImageModal`, `TrackerListManagerModal`, `TrackerListDetailModal`, `SeriesQuoteWidget`, `SeriesFilterModal`, `UpcomingSeriesCalendarWidget`, `SeriesOverviewTab` e le viste statistiche (`Series*StatsView`).
- **Rimozione di 19 File tra Codice Morto e Wrapper "Passacarte"**:
  - Eliminati 10 file non più referenziati nel progetto (`TMDBSeriesCard`, `TMDBMovieCard`, `MovieDetailFriendsDrawer`, `MovieDetailListsDrawer`, `MediaMatchModal`, `MediaSearchModal`, `SeriesStatsViews/DayCellPostersGrid`, `useMovieDetailModalLogic.ts`, `MobileEpisodeDetailModal`, `MobileMovieWatchlistSlide`).
  - Eliminati 9 wrapper passacarte ridondanti (`TVSeriesHeader`, `MovieHeader`, `MobileTVPaginationDots`, `HighlightCardItem`, `MobileSeriesDashboardBanners`, `MobileSeriesDetailBanner`, `MobileSeriesDetailBottomBar`, `MobileSeriesFriendsDrawer`, `MobileSeriesListsDrawer`), collegando direttamente le viste e i modali ai rispettivi componenti generici in `shared/`.

---

### [TRACKERS-041] Modale Analytics & Calendario Visioni Mobile Film, Standardizzazione Tracker, EmptyState Universali & Fix Calendario Desktop (🟢 Completato)

#### 📋 Descrizione & Obiettivo
Completata l'esperienza di analisi dati e tracciamento visioni cinematografico su smartphone, estendendo la standardizzazione dell'architettura condivisa e perfezionando la visualizzazione sia desktop che mobile:
- **Architettura Standardizzata & Riutilizzabile (`MobileTrackerStatsModalShell`, `MobileTrackerStatsCalendarModal`)**:
  - Creata la shell a schermo intero condivisa per tutti i tracker (Serie TV, Film e futuri media come Libri, Anime, Giochi) con Portal, header fisso touch-friendly, titolo/badge tracker, pulsante calendario dedicato, stati unificati di caricamento ed errore e gestione gerarchica del tasto indietro Android via `useBackHandler`.
  - Calendario visioni mensile generico con supporto completo al touch swipe verticale (scorrimento rapido dei mesi con dito in alto/basso), pulsante Undo per ripristinare il mese corrente, anno in nero scuro ad alta leggibilità, locandine a spicchi dinamici (`DayCellPostersGrid`) e dialog modale centrato touch-friendly con dettagli e voti a stella delle opere viste nel giorno selezionato.
- **Modale Analytics Mobile Film (`MobileMovieStatsModal`)**:
  - Esperienza a scorrimento verticale continuo suddivisa in 4 sezioni snelle e modulari:
    1. *Panoramica* (`MobileMovieStatsOverviewSection`): 4 highlight card (Tempo Totale in giorni e ore con durata reale, Tasso di completamento, Data stimata completamento watchlist, Binge record film), riepilogo ultimi 30gg e 365gg con stile tipografico uniforme tra film e durata (entrambi in blu con unità grigia maiuscola), e monitoraggio Saghe & Collezioni (`FranchiseTrackerList`).
    2. *Valutazioni & Voti* (`MobileMovieStatsRatingsSection`): Profilo del critico con istogramma di distribuzione voti da 1 a 10 con altezze proporzionali, Hall of Fame Top 10 con podio dorato/argento/bronzo e voti a stella, e Top Generi per voto medio.
    3. *Abitudini di Visione* (`MobileMovieStatsHabitsSection`): Giorni della settimana completi (Lun-Dom sempre presenti anche vuoti a 0, come per i mesi), Andamento mensile interattivo con navigatore d'anno (‹ 2026 ›), obiettivo annuale film modificabile in loco con matita e salvataggio automatico via API, Top 5 Generi preferiti con barre di avanzamento e ripartizione piattaforme streaming & cinema.
    4. *Rewatch & Fedeltà* (`MobileMovieStatsRewatchSection`): Comfort Zone film più rivisti con podio 🥇🥈🥉🛋️ e badge `xN`, Il Test del Tempo con guilty pleasures 🙈, ed Esplorazione vs Nostalgia con grafico a ciambella e confronto ore.
- **EmptyState Universali nei Grafici & Aree Vuote (Desktop & Mobile)**:
  - Adottato il componente standard `<EmptyState>` con messaggi chiari e icone contestuali in tutti i grafici di distribuzione voti, generi, piattaforme, classifiche, rewatch e tempo di visione, eliminando placeholder grezzi o contenitori vuoti.
- **Risoluzione Sovrapposizione Caselle Calendario Desktop (`MediaStatsCalendarGrid`)**:
  - Sostituite le altezze minime fisse con `gridTemplateRows: repeat(${weeks.length}, minmax(0, 1fr))` esplicito e `min-h-0 h-full` sulle celle, garantendo una suddivisione fluida e matematica dello spazio verticale del modale a 5 o 6 settimane, eliminando qualsiasi sovrapposizione o collisione tra righe e disattivando l'hover scale 2D che invadeva le caselle adiacenti.

---

### [TRACKERS-040] Centratura Selettore Trackers Mobile (Header Slider) e Struttura Catalogo (Pills & Griglia 3 Colonne) (🟢 Completato)

#### 📋 Descrizione & Obiettivo
Risolti i problemi di disallineamento e asimmetria orizzontale rilevati nella sezione Trackers / Serie TV su smartphone:
- **Centratura Assoluta dello Slider Header Mobile (`MobileHeader.tsx`)**:
  - Risolto lo sbilanciamento asimmetrico del selettore *"Serie/Film/Libri"* (`MobileHeaderTrackerSwitcher`), provocato dalla presenza di 1 solo pulsante a sinistra (hamburger) e 2 pulsanti a destra (lente e random).
  - Il selettore centrale è ora ancorato in mezzeria assoluta (`inset-0 flex items-center justify-center pointer-events-none`), garantendo perfetto allineamento geometrico rispetto ai margini dello schermo su qualsiasi risoluzione.
- **Centratura Pills di Sezione e Struttura Catalogo Mobile (`MobileSeriesCatalogGrid.tsx`, `MobileMovieCatalogGrid.tsx`)**:
  - Rimossa l'asimmetria visiva laterale provocata dallo spazio riservato alla scrollbar nel contenitore del catalogo.
  - Centrate al millimetro le pillole delle sezioni (*In visione*, *In lista*, *In attesa*, *Completate*, *Abbandonate*) con layout `w-full max-w-lg mx-auto px-3`.
  - Struttura della griglia a 3 colonne centrata orizzontalmente nella pagina preservando il riempimento canonico dei posti da sinistra a destra (posto 1, 2, 3), mantenendo vuoti i posti 2 e 3 nel caso in cui una sezione contenga una sola serie o film.

---

### [TRACKERS-039] Modale Piattaforma Universale (Serie TV & Film), Salvataggio DB a 0ms, Ordinamento Alfabetico A-Z & Layout Recensione Episodio Mobile (🟢 Completato)

#### 📋 Descrizione & Obiettivo
Uniformazione, generalizzazione e riprogettazione dell'esperienza di selezione e inserimento delle piattaforme di visione tra Serie TV, Film e futuri media:
- **Modale Universale Condiviso (`TrackerPlatformSelectModal`)**:
  - Estrazione del componente atomico riutilizzabile su smartphone e desktop per la selezione della piattaforma di visione.
  - Opzione *"Nessuna piattaforma specificata"*, elenco con spunta dell'opzione attiva e box *"Altra piattaforma..."*.
  - Scrollbar resa invisibile (`hideScrollbar={true}` e utility CSS `no-scrollbar`) preservando lo scorrimento touch e rotellina mouse.
- **Salvataggio Istantaneo nel Database (0ms Optimistic UI)**:
  - Nuovo endpoint backend `POST /trackers/platforms` collegato a `_get_or_create_tv_platform` per memorizzare la nuova piattaforma direttamente per l'utente loggato.
  - Mutazione React Query `createPlatform` in `useTrackersMutations.ts` con aggiornamento istantaneo a 0ms della cache in RAM (`['trackers', 'platforms']`) e rollback sicuro in caso di errore.
- **Piattaforme 100% Comuni & Ordinamento Alfabetico (A-Z)**:
  - Creata l'utility centrale `platformUtils.ts` (`DEFAULT_TRACKER_PLATFORMS` e `buildUnifiedPlatforms`) per gestire l'elenco unificato delle piattaforme tra Serie TV e Film senza duplicati.
  - Ordinamento rigorosamente alfabetico A-Z integrato sia negli hook applicativi (`useEpisodeDetailLogic.ts`, `useMovieReviewTabLogic.ts`) sia all'interno del modale `TrackerPlatformSelectModal.tsx`.
- **Riorganizzazione Layout Form Recensione Episodi (`MobileEpisodeReviewForm`)**:
  - Barra inferiore ristrutturata a 3 colonne ordinate: Colonna 1 (Data), Colonna 2 (Piattaforma, rinominata con icona TV), Colonna 3 (Privacy).
  - Pulsante *"Salva"* a tutta larghezza posizionato subito sotto i 3 selettori, armonizzato col modale film.
  - Uniformato il pulsante di cancellazione data a badge circolare scuro con "X" (`w-5 h-5`) in sovrapposizione in alto a destra, identico a serie TV e film.

---

### [TRACKERS-038] Motore Ricerca Incrociata Avanzata, Generi a 3 Stati (+/-), Multi-Selezione Anni, Reset Rapido Desktop ("X") & Scrollbar a Scomparsa (🟢 Completato)

#### 📋 Descrizione & Obiettivo
Riprogettazione completa dell'esperienza di ricerca e filtraggio per Serie TV e Film (Web & Mobile), risolvendo il disaccoppiamento tra ricerca testuale e filtri, estendendo la multi-selezione a tutti i criteri e standardizzando la UI:
- **Intersezione Reale Ricerca Testo + Filtri (TMDB & Catalogo Locale)**:
  - Risolto il bug critico in `TVSeriesLibrary`, `MovieLibrary`, `MobileTVSeriesSearchModal` e `MobileMovieSearchModal` per cui la digitazione di una query testuale bypassava forzatamente tutti i filtri attivi. Ora parole chiave e filtri vengono sempre incrociati sia nella libreria personale sia nelle ricerche globali TMDB Discover/Search.
  - Autofocus automatico all'apertura del modale di ricerca su smartphone posizionando all'istante il cursore nel campo testo.
- **Generi a 3 Stati (+ / -) con Pulsante "Includi tutti" (O -> E)**:
  - Selettore generi universale (`MobileGenreTriStateModalSelect` e `DesktopGenreTriStateSelect`) basato su 3 stati: `+` (Includi in blu), `-` (Escludi in azzurro chiaro) e stato neutro.
  - Sostituzione dei caratteri testuali con icone SVG vettoriali Lucide `Plus` e `Minus` (`stroke-[3]`) perfettamente centrate al millimetro nei cerchi badge.
  - Pulsante compatto *"Includi tutti"* posizionato sulla riga *"Genere"*: abilitato automaticamente se ci sono almeno 2 generi inclusi (grigio se disattivo = logica "O", blu se attivo = logica "E").
- **Selezione Multipla Estesa agli Anni di Uscita (Stile DatePicker)**:
  - Nuovo componente condiviso `TrackerMultiYearSelect` per Web e Mobile con navigazione per blocchi a 9 anni e griglia 3x3 circolare (`w-12 h-12 rounded-full`) identica al DatePicker dell'Agenda.
  - Evidenziazione dell'anno selezionato in blu scuro e dell'anno corrente in ambra brillante.
  - Eliminazione delle didascalie ridondanti e riassunto pulito *"X selezionati"*.
- **Pulsanti di Reset Rapido ("X") Affiancati su Desktop**:
  - Aggiunto il pulsante circolare rosso con la "X" (`CancelIcon`) affianco a tutti i campi di selezione desktop (Anno, Genere, Piattaforme, Stato Produzione, Saghe), consentendo di azzerare la selezione istantaneamente con un solo clic senza dover aprire il rispettivo dropdown.
  - Rimossi i tasti superflui *"Azzera"* e *"Chiudi"* in basso dal popup dell'anno desktop.
- **Scrollbar a Scomparsa Reattiva (`useFadeScrollbar`)**:
  - Integrata in `SelectModalDialog` e nei dropdown desktop: la barra di scorrimento è al 100% invisibile a riposo e compare con transizione sfumata unicamente durante lo scorrimento attivo dell'utente.

---

### [TRACKERS-037] Piattaforme Streaming Utente, Fallback Home Film Mobile, Badge Contatore Cataloghi & Sync Provider Serie TV/Film (🟢 Completato)

#### 📋 Descrizione & Obiettivo
Gestione completa delle piattaforme streaming disponibili all'utente su Mobile, con fallback automatico nella homepage Film, sincronizzazione in background dei provider italiani per Film e Serie TV e filtri rapidi dedicati:
- **Backend & Migrazioni Idempotenti Multi-Ambiente (`g3b4c5d6e7f8` & `h4c5d6e7f8a9`)**:
  - Aggiunto `users.streaming_providers` (JSON) per salvare le piattaforme streaming attive di ciascun utente con aggiornamento ottimistico a 0ms via `PATCH /users/me`.
  - Aggiunti `watch_providers` (JSON, provider italiani `flatrate`/`free`/`ads`) e `providers_synced_at` sia su `tmdb_movies` sia su `tmdb_series`, allineati su DB di test (`test-smart`) e produzione NAS (`family-smart`).
  - Endpoint batch asincroni `POST /trackers/movies/sync-providers` e `POST /trackers/series/sync-providers` (con semaforo di concorrenza) più popolamento immediato su aggiunta/aggiornamento (`append_to_response=watch/providers`) e apertura dettaglio.
- **Fallback Automatico Home Film Mobile (`MobileMovieStreamingFallbackView`)**:
  - Quando nel catalogo personale non ci sono film in *"Ora al Cinema"* né in *"Prossimamente in Uscita"*, la Slide 0 mobile mostra automaticamente la vetrina rotante e la lista dei film da vedere disponibili sulle piattaforme dell'utente, con selettore piattaforme in alto a destra; se anche questa lista è vuota, ritorna in modo trasparente alla vista Cinema standard con i relativi empty state.
- **Catalogo Film Mobile & Pulsante Piattaforme Centrato con Badge Contatore (`MobileUserPlatformsButton`)**:
  - Integrato il modale *"I tuoi film"* (`MobileMovieCatalogModal`) e posizionato al centro esatto dell'header di entrambi i cataloghi (*"I tuoi film"* e *"Le tue serie"*) il selettore piattaforme: mostra `"Piattaforme"` quando vuoto, oppure il logo di una piattaforma casuale dell'utente accompagnato dal badge numerico con il totale delle piattaforme selezionate.
- **Filtro "Piattaforme", Chip Rapido "Le mie" & Deduplicazione Alias (`platformFilterUtils.ts`)**:
  - Rinominato `"Network"` in `"Piattaforme"` nei modali di ricerca/filtro mobile e introdotto il chip rapido `"Le mie"` (`MobileMyPlatformsQuickChip`) accanto all'intestazione del selettore.
  - Risolto il filtraggio delle Serie TV trasmesse in origine su reti estere (es. *Abbott Elementary* su ABC ma distribuita su Disney+ in Italia) interrogando i `watch_providers` italiani sincronizzati automaticamente (`useAutoSyncSeriesProviders`) e unificando eventuali varianti di nome (`Disney Plus` / `Disney+`).

---

### [TRACKERS-034] Modulo Cinema & Orari in Sala (ComingSoon), Vetrina "Ora al Cinema", Modale Dettaglio Cinema Full-Screen & Citazioni Centrate Mobile (🟢 Completato)

#### 📋 Descrizione & Obiettivo
Integrazione completa del monitoraggio delle proiezioni cinematografiche in Italia e raffinamento dell'esperienza utente mobile per i film al cinema:
- **Scraping Real-Time ComingSoon & Caching Backend**:
  - Servizio backend dedicato (`backend/domains/trackers/cinema_service.py`) per 110 province italiane con estrazione di sale, orari degli spettacoli e film in programmazione odierna.
  - Caching intelligente in memoria RAM a 0ms per azzerare la latenza e prevenire rate-limiting.
- **Vetrina Mobile "ORA AL CINEMA" (`MobileMovieUpcomingSlide`)**:
  - Vetrina rotante dinamica (rotazione ogni 10 secondi o swipe orizzontale) con backdrop nitido, titolo, locandina ingrandita e data di uscita pulita (`dal DD/MM`).
  - **Filtro Istantaneo Film Visti**: esclusione immediata ed automatica di qualsiasi film contrassegnato come visto (`status === 'watched'` o `watch_count > 0`) sia dalla vetrina rotante sia dalle prossime uscite.
  - Selettore di provincia touch-friendly con modale oscurato e persistenza locale in `localStorage`.
- **Modale Dettaglio Cinema a Tutto Schermo (`MobileMovieCinemaDetailModal`)**:
  - Modale full-screen dedicato conforme al design system mobile (`MobileMediaDetailBanner`):
    - Banner superiore con immagine backdrop originale TMDB, generi in alto a sinistra, pulsante `X` per chiudere in alto a destra e titolo in basso.
    - Scheda tecnica pulita: data di uscita in testo nero (`dal DD/MM/YYYY`) senza box o sfondi azzurri, durata, regista (`🎬 Nome Cognome` senza dicitura "Regia:") ed eliminazione dei consigliati.
    - Cast con nomi degli attori disposti su due righe (`line-clamp-2 min-h-[26px]`) esteso a tutti i modali di dettaglio mobile (Film e Serie TV).
    - Schede dedicate: Informazioni, Orari Cinema, Saga (condizionale su saghe TMDB), Recensioni & Citazioni.
- **Scheda Orari Cinema & Indicazioni Dirette (`MobileCinemaShowtimesView`)**:
  - Header compatto con contatore dinamico (`X SALE DISPONIBILI` / `1 SALA DISPONIBILE`) e pulsante provincia in stile homepage.
  - Card dei cinema snelle: rimossi indirizzo, sale, posti e tasto biglietto; al tap in qualsiasi punto della card si apre direttamente la ricerca della sala su Google Maps.
  - Tutti gli orari del cinema unificati e ordinati in sequenza crescente come pillole blu.
  - Empty state pulito con icona pellicola ambra e messaggio essenziale *"Nessuno spettacolo programmato per oggi"*.
- **Citazioni nel Modale Mobile (`MobileMovieReviewTab`)**:
  - Tasto di aggiunta citazione standardizzato con il componente tratteggiato `<AddButton compact label="Aggiungi"/>`.
  - Nuova citazione / Modifica aperta in una finestra modale centrata a tutto schermo con backdrop oscurato (`createPortal`), textarea dedicata, pulsante Annulla con sfondo rosso e testo bianco conforme allo stile del modale webpage desktop, e supporto tasto fisico Indietro Android (`useBackHandler`).

---

### [TRACKERS-033] Standardizzazione Mobile Film a 2 Pagine, Suite Condivisa Trackers (`shared/`), Ricerca Schermo Intero & Aggiunta Ottimistica a 0ms (🟢 Completato)

#### 📋 Descrizione & Obiettivo
Riorganizzazione, semplificazione e standardizzazione dell'esperienza mobile del modulo Film (`MobileMovieView`), mutuando l'architettura collaudata delle Serie TV ed estraendo componenti condivisi universali per tutti i tracker attuali e futuri:
- **Architettura Mobile a 2 Pagine (Slide Fluide)**:
  - **Pagina 0 ("Al Cinema & Uscite")**: Focus sulle uscite cinematografiche sul territorio italiano (ComingSoon per 110 province, programmazione sale e orari) e sulle prossime uscite in streaming/catalogo.
  - **Pagina 1 ("Dashboard")**: Obiettivo annuale interattivo, citazione del giorno compatta a 2 righe, le 3 Highlight Cards ("Aggiunto", "Ottenuto", "Guardato") e i due banner orizzontali ("I Tuoi Film" con 4 locandine e "Le Tue Liste" con collage).
- **Suite di Componenti Condivisi Trackers Mobile (`frontend/src/mobile/components/trackers/shared/`)**:
  - `MobileTrackerPaginationDots`: Slider touch compatto a pillola con supporto per configurazioni dinamiche a 2 o 3 slide.
  - `MobileTrackerGoalBar`: Barra obiettivo annuale con badge sovrapposto centrato `current/goal` e tap rapido per statistiche.
  - `MobileTrackerDailyQuote`: Citazione stile agenda a 2 righe con espansione/collasso al tap.
  - `MobileTrackerHighlightCard`: Poster 2:3 con badge identificativo colorato in basso a destra.
  - `MobileTrackerDashboardBanners`: Banner inferiori con layout 4 locandine orizzontali e collage copertine liste.
  - `MobileMediaHorizontalCard`: Card orizzontale universale per risultati ricerca TMDB con bordo dinamico di stato spesso, backdrop sfumato e pulsante rapido "+" / spunta blu.
  - `ListCollagePoster`: Collage universale per liste miste, film e serie tv.
- **Ricerca Mobile a Schermo Intero & Selettori Centrali**:
  - Creato `MobileMovieSearchModal` a tutto schermo conforme a `AGENTS.md` (niente popover inline o clipping da overflow, solo modali centrali a finestra oscurata `SelectModalDialog` e `MobileModalSelect` per generi, piattaforme, saghe, liste e datepicker).
- **Estrazione Casuale Uniformata (`RandomMediaModal`)**:
  - Modalità a schermo intero `fullScreen={true}` e supporto stati non iniziati (`to_watch`, `planned`, `unstarted`, `to_read`, `to_play`).
- **Aggiornamento Ottimistico Istantaneo a 0ms (Optimistic UI)**:
  - In `useMovieMutations.ts` e `useMoviePageLogic.ts`, al click su "+" nei risultati di ricerca TMDB, il film viene inserito all'istante in RAM a 0ms con record fittizio provvisorio: il pulsante diventa subito spunta blu e il bordo locandina si colora senza attendere il roundtrip del server.

---

### [TRACKERS-032] Standardizzazione Catalogo Trackers (`TrackerLibraryShell` & `TMDBMediaCard`) per Serie TV, Film e Futuri Media (🟢 Completato)

#### 📋 Descrizione & Obiettivo
Creazione di un'architettura modulare e unificata per la visualizzazione dei cataloghi e della ricerca nei tracker:
- **`TrackerLibraryShell.tsx`**: Componente shell condiviso che racchiude:
  - Barra di ricerca fluttuante in alto con pulsante per modale filtri e badge rosso attivo.
  - Tab pills/segmented control per gli stati di visione/collezione (configurabili per ciascun dominio).
  - Maschera a sfumatura superiore (`WebkitMaskImage`) per lo scorrimento continuo delle locandine.
  - Gestione DRY degli stati di caricamento, stati vuoti e integrazione del pulsante di paginazione.
- **`TMDBMediaCard.tsx`**: Card universale per la presentazione dei risultati di ricerca TMDB (Film, Serie TV e futuri media) con bordo dinamico basato sullo stato del media, poster TMDB e pulsante rapido di inserimento in lista ("+" / spunta "V").
- **Snellimento di `TVSeriesLibrary.tsx` e `MovieLibrary.tsx`**: Ridotti a componenti dichiarativi snelli (<140 righe) completamente coerenti tra loro e pronti all'estensione per nuovi tracker (Libri, Giochi, Anime).

---

### [TRACKERS-031] Paginazione Progressiva TMDB (Superamento Limite 20 Risultati, `useInfiniteQuery` & Pulsante Centrale) (🟢 Completato)

#### 📋 Descrizione & Obiettivo
Superamento del limite nativo di 20 risultati per pagina dell'API di The Movie Database (TMDb) e introduzione di un'esperienza di navigazione continua a blocchi:
- **Query Paginata con `useInfiniteQuery`**:
  - Creati gli hook `useInfiniteSearchTMDBSeries`, `useInfiniteDiscoverTMDBSeries`, `useInfiniteSearchTMDBMovies` e `useInfiniteDiscoverTMDBMovies`.
  - Appiattimento e concatenazione automatica degli array `results` di tutte le pagine scaricate senza ricaricare la schermata.
- **Pulsante Centrale Touch-Friendly (`LoadMoreButton.tsx`)**:
  - Collocato al centro sotto la griglia/elenco dei risultati sia su Desktop che su Mobile.
  - Mostra testo chiaro ("Carica altri risultati") e icona freccia in giù; durante il fetch della pagina successiva visualizza lo spinner animato e disabilita il pulsante.
  - **Ripetibile ad ogni click**: finché l'API TMDB segnala ulteriori pagine disponibili (`page < total_pages`), il pulsante rimane visibile per consentire all'utente di caricare progressivamente tutti i risultati ("a ripetizione"). Quando i risultati sono esauriti, il pulsante scompare automaticamente.
- **Supporto Mobile**:
  - Integrato `LoadMoreButton` anche al termine della lista di card orizzontali in `MobileTVSeriesSearchResults.tsx` all'interno di `MobileTVSeriesSearchModal.tsx`.

---

### [TRACKERS-030] Collegamento Amici & Social Film, Notifiche, Commenti Ottimistici a 0ms e Reset Bozze Recensioni (🟢 Completato)

#### 📋 Descrizione & Obiettivo
Risoluzione e completamento dell'integrazione social e delle recensioni per il Tracker Film, estensione del sistema ottimistico (0ms) per l'invio dei commenti su Film, Serie TV ed Episodi, e gestione intelligente del reset delle bozze:
- **Risoluzione Crash Backend 500 (`movie_repository.py`)**:
  - Corretto l'errore provocato da attributi errati del modello `User` (`avatar_url` sostituito con `profile_picture_url`) e del modello `Interaction` (`text` sostituito con `content`).
  - Assegnato un ID univoco negativo (`-tracking.id`) per gli amici che hanno salvato il film in libreria senza aver ancora scritto una recensione, evitando conflitti di key React.
  - Risolto il rispetto della privacy: note e commenti privati dell'amico vengono filtrati se `review_visibility == 'private'`.
- **Commenti su Recensioni Personali (`movie_service.py`)**:
  - Aggiunto caricamento batch dei commenti ricevuti dagli amici anche per le recensioni personali dell'utente nei film (`_get_comments_for_log_ids` e aggiornamento `_build_movie_response`).
- **Deep Links & Notifiche Recensioni Film**:
  - Esteso lo schema notifiche (`InteractionResponse`) con `movie_tmdb_id` e idratato `context_title` per commenti e menzioni `@username` nei film.
  - Al tocco di una notifica su un film, navigazione immediata e apertura diretta del modale film anche se non ancora salvato in libreria (`useMovieUrlParams.ts`).
- **Allineamento Drawer Amici (`SeriesDetailFriendsDrawer.tsx`, `MovieDetailModal.tsx`)**:
  - Aggiunta prop `mediaType` per mostrare correttamente le etichette cinematografiche ("Visto" con bordo verde / "In lista" con bordo grigio) senza residui dello stato "In corso" tipico delle serie.
- **Supporto Recensioni Senza Voto Stelle (`ratingUtils.ts`)**:
  - Ammessa la visualizzazione nel pannello recensioni amici anche per quegli amici che hanno inserito una recensione testuale senza assegnare un voto numerico.
- **Sistema Ottimistico a 0ms per i Commenti (`useMovieReviewTabLogic`, `useSeriesReviewTabLogic`, `useEpisodeDetailLogic`)**:
  - Al tocco del pulsante Invia, il commento viene inserito all'istante (0ms) nello stato visivo locale e nella cache TanStack Query sia per le recensioni personali che per quelle degli amici.
  - Il campo di testo e il query delle menzioni si azzerano immediatamente; in caso di errore di rete interviene il rollback sicuro e un toast di avviso, con invalidazione silenziosa a sincronizzazione ultimata.
- **Reset Automatico delle Bozze non Pubblicate**:
  - Tramite listener reattivo su cambio ID recensione o chiusura dettaglio, qualsiasi bozza di commento non inviata viene ripulita all'istante, evitando che il testo digitato sotto la recensione X persista accidentalmente aprendo la recensione Y.

---

### [TRACKERS-029] Armonizzazione Modale Dettaglio Film & Serie TV (Recensioni, Citazioni al Click, Piattaforme Personali e Dimensioni Rating) (🟢 Completato)

#### 📋 Descrizione & Obiettivo
Completamento dell'armonizzazione stilistica e funzionale tra il modale di dettaglio dei Film (`MovieReviewTab`, `MovieMainOverview`, `MovieMyReviewsList`, `MovieReviewForm`) e quello delle Serie TV / Episodi (`EpisodeDetailView`, `EpisodeMyReviewsList`, `EpisodeQuotesSection`, `EpisodeReviewForm`):
- **Voti di Testata & Pulizia Numerica**: Rimossi i numeri ridondanti in scala 10/5 accanto alle stelle nei tre blocchi di voto globale (TMDB, Amici, Tuo Voto) in `MovieMainOverview.tsx`, preservando il rating visuale a stelle pulito.
- **Pulsanti e Nomenclatura Standardizzati**:
  - Sostituito il titolo "Il mio diario e le mie recensioni" con "Le mie recensioni" arricchito da badge contatore blu.
  - Sostituita la dicitura "Aggiungi recensione" / "Nuova visione" con il componente standard `AddButton` e l'etichetta universale "Nuova Recensione" in Film, Episodi e Serie TV.
  - Sostituito "Salva citazione" con la sola dicitura "Salva", tasto "Annulla" evidenziato in rosso vivo con testo bianco (`bg-red-600 text-white`).
- **Standardizzazione Dimensioni Stelle (`StarRating.tsx`)**:
  - Introdotta la prop semantica `size?: 'sm' | 'md' | 'lg' | 'xl'` per una scalabilità uniforme in tutta l'applicazione (`sm` = `w-4 h-4`, `md` = `w-5 h-5`, `lg` = `w-6 h-6`, `xl` = `w-7 h-7`).
  - Allineati i componenti di visualizzazione riassuntiva dei voti in Film ed Episodi su `size="lg"`, le card recensione su `size="md"` e i moduli interattivi su `size="xl"`.
- **Piattaforme di Visione Personali per i Film**:
  - Rimosso l'elenco statico di provider TMDB e introdotto il medesimo selettore e motore di memorizzazione delle piattaforme personali utente (`tv_user_platforms`).
  - Campo di input con pulsante `+ Aggiungi`, rilevamento duplicati, autocompletamento touch-friendly e cancellazione rapida.
  - Supporto backend tramite `viewing_platform_name` in `UserMovieLogCreate`/`UserMovieLogUpdate` e risoluzione con `_get_or_create_tv_platform`.
- **Modifica Rapida Citazioni al Click & 0ms Optimistic UI**:
  - Cliccando su qualsiasi card citazione salvata (o sul pulsante matita in hover), viene attivata istantaneamente la modalità di modifica.
  - Il testo viene precaricato, il campo di input riceve il focus posizionando il cursore alla fine, e la card attiva si illumina con un bordo blu e ombra ad anello.
  - Chiudibile e annullabile con Escape, pulsante Annulla o click esterno se il testo è vuoto.
  - Nuove API backend dedicate: `PATCH` e `PUT /trackers/movies/quotes/{quote_id}` con schema `MovieQuoteUpdate`, gestione ottimistica a 0ms in RAM e TanStack Query cache.

---

### [TRACKERS-028] Standardizzazione Modale Dettaglio Film & Serie TV, Bordo Stato e Linguetta Portadocumenti Locandina (🟢 Completato)

#### 📋 Descrizione & Obiettivo
Allineamento del modale di dettaglio Film (`MovieDetailModal`) agli standard consolidati nelle Serie TV (`SeriesDetailModal`), eliminazione di elementi disordinati e introduzione di un'identità visiva universale dello stato di tracciamento sulla locandina:
- **Bordo Dinamico Locandina Coordinato (`mediaStatusTheme.ts`)**: Sostituito il bordo bianco fisso con un bordo spesso `border-4` collegato centralmente allo stato del media (`border-green-500` per Visto/Completata, `border-yellow-400` per In visione, `border-purple-500` per In attesa, `border-gray-400` per In lista, `border-white` per Non in libreria, `border-red-500` per Abbandonata).
- **Linguetta Stile Portadocumenti / Schedario (`MediaPosterFolderTab.tsx`)**: Componente atomico riutilizzabile ancorato a filo del bordo inferiore della locandina (`bottom-[-2px] left-4` con base piatta e sommità arrotondata `rounded-t-lg`). A riposo è nascosto e in hover scivola verso l'alto (`translate-y-full` -> `translate-y-0`) con ombra a proiezione esclusivamente superiore (`shadow-[0_-8px_14px_-6px_rgba(0,0,0,0.3)]`) che elimina qualsiasi alone o linetta scura di giunzione. Sfondo e bordo usano la stessa tinta del bordo della locandina con etichetta ad alto contrasto (`text-white` o `text-neutral-900`) e senza pallino superfluo.
- **Consigliati con Backdrop 16:9 (`MovieOverviewTab.tsx`)**: Sostituite le locandine verticali 2:3 con backdrop orizzontali `aspect-video` compatti (fino a 15 raccomandazioni) e rimosso il voto/stelle per un layout pulito.
- **Scheda "Saga" Condizionale & Restyling Stile Catalogo (`MovieSagaTab.tsx`)**:
  - Il pulsante Saga appare ora esclusivamente se il film appartiene a una collezione TMDB (`hasCollection`), con fallback automatico a Panoramica.
  - Sostituite le vecchie card orizzontali con una griglia a locandine verticali 2:3 (`aspect-[2/3]`) perfettamente allineata al catalogo.
  - Testo compatto in sovrimpressione con anno di uscita in piccolo e nome del film subito sotto, voto rimosso per massima pulizia.
  - Tasto rapido lista/no lista con quadrato blu e spunta in alto a destra (oppure quadrato tratteggiato con `+` per aggiunta immediata).
  - Bordo colorato della locandina in base allo stato (`getMediaBorderClass`, verde per visto, grigio per in lista) e alone ad anello/bolla blu (`ring-4 ring-blue-500`) sul film correntemente attivo.
  - Intestazioni ripulite: cambiato "Saga / Franchise" in "Saga", rimosso "nella collezione" dal contatore e rimossa l'etichetta "Ordine di Uscita Cronologico".
- **Pulizia Header & Menu 3 Puntini (`MovieDetailHeader.tsx`)**: Rimossa l'etichetta "Regia:" (lasciando l'icona ciak e il nome) ed eliminate dal menu a comparsa le voci ridondanti ("Cambia locandina" e "Segna come visto"), mantenendo solo "Segna come ottenuto", "+ Aggiungi Rewatch" e "Modalità Inserimento Storico".

---

### [TRACKERS-027] Allineamento Catalogo Film alle Serie TV: Rimozione Etichette e Badge Sezioni (🟢 Completato)

#### 📋 Descrizione & Obiettivo
Allineamento del layout del catalogo Film (`MovieCatalogSections.tsx`) all'interfaccia pulita e minimale consolidata nelle Serie TV (`TVSeriesCatalogSections.tsx`):
- **Rimozione Titoli & Badge Sezioni**: Eliminate le intestazioni testuali `<h3>` ("IN LISTA", "GUARDATI") e i badge con il conteggio degli elementi.
- **Flusso Continuo Locandine**: Le locandine dei film fluiscono ora in modo armonioso e continuo attraverso la griglia condivisa a colonne con spaziatura standardizzata (`gap-6`).

---

### [TRACKERS-026] Fix Salvataggio Voti Recensioni Episodi su Mobile (Touch Coordinate StarRating & Cache 0ms) (🟢 Completato)

#### 📋 Descrizione & Obiettivo
Risoluzione del bug che impediva il salvataggio del voto in stelle nelle recensioni per singoli episodi e serie TV su smartphone e browser touch:
- **Calcolo Diretto Coordinate su Touch & Click (`StarRating.tsx`)**: Eliminata la dipendenza da `hoverValue` (che su touch risultava `null` nel frame del click bloccando `onChange`), introducendo il calcolo geometrico immediato della coordinata X (`touch.clientX - rect.left`) distinguendo mezze stelle e stelle intere con `onTouchEnd` e `touch-manipulation`.
- **Toggle Deselezione / Azzeramento**: Cliccando/toccando nuovamente lo stesso voto attivo la valutazione torna a zero in modo naturale senza elementi UI di disturbo.
- **Sincronizzazione Cache Istantanea (`useTrackersMutations.ts`)**: Aggiornamento a 0ms della cache TanStack Query con l'oggetto episodio restituito dal backend sia nel dettaglio (`trackers`, `series`, `detail`) che nella lista catalogo (`trackers`, `series`).

---

### [TRACKERS-024] Standardizzazione Finestra Statistiche Media Trackers (Film & Serie TV), Sezione Generale, Rewatch & Calendario a Celle (🟢 Completato)

#### 📋 Descrizione & Obiettivo
Standardizzazione visiva, funzionale e architetturale della finestra modale delle statistiche tra Serie TV e Film, estrazione di componenti riutilizzabili condivisi, rinnovamento della sezione "Generale" Film, arricchimento della sezione "Rewatch" e ottimizzazione del calendario mensile a celle spaziose:
- **Suite Componenti Condivisi Statistiche (`components/trackers/shared/stats/`)**:
  - `MediaStatsModalShell.tsx`: Struttura modale universale con loading spin, gestione errori e tab di navigazione.
  - `MediaCalendarHeader.tsx`: Header mensile unificato con navigazione temporale `<` `>`, datepicker mese e badge informativi.
  - `MediaStatsCalendarGrid.tsx`: Griglia a 7 colonne uniforme per giorni della settimana con celle boxy ad altezza minima garantita (`min-h-[64px] sm:min-h-[80px]`).
  - `CalendarDayDetailModal.tsx`: Modale riassuntivo dettagliato per i titoli visti nel giorno selezionato (locandina, titolo, rating in decimi, note, piattaforma).
  - `DayCellPostersGrid.tsx`: Griglia multi-locandina per cella (1, 2, 3 o 4 poster con overlay sfumato scuro e badge `+N`).
  - `ComfortZoneCard.tsx`: Classifica titoli più rivisti ("La tua Comfort Zone") con podio 🥇 🥈 🥉, rating a stelle, badge conteggio visioni e tab opzionali.
  - `GuiltyPleasuresCard.tsx`: Card "Il Test del Tempo" (titoli visti più volte con voto medio basso).
  - `ExplorationVsNostalgiaCard.tsx`: Grafico a ciambella bicolore (blu per novità, viola per rewatch) con confronto ore e percentuali.
  - `FranchiseTrackerList.tsx`: Elenco delle saghe TMDB seguite con locandina, barra di avanzamento e conteggio `XX/YY` film visti su totali.
- **Rinnovamento Sezione "Generale" Film**:
  - Due card temporali allineate verticalmente con il Franchise Tracker: "Negli ultimi 30 giorni" e "Negli ultimi 365 giorni", con riepilogo su singola riga ("XX film" a sinistra e durata esatta in "XX ore XX minuti" a destra tramite helper `formatWatchDuration`).
  - Franchise Tracker al posto del box generico piattaforme, con calcolo in RAM e fallback istantaneo.
- **Sezioni Voti, Abitudini & Rewatch Film Allineate**:
  - Aggiunta della "Top 5 Generi" con stelle nella sezione Voti.
  - Sostituzione delle fasce orarie con la distribuzione per Mesi nella sezione Abitudini, affiancata da giorni della settimana e top generi/piattaforme.
  - Sezione Rewatch completa di Comfort Zone, Test del Tempo ed Esplorazione vs Nostalgia con fallback sicuro su `useMyMovies()`.
- **Risoluzione Bug Calendario Film ("tante righe")**:
  - Corretta la chiamata a `generateWeeksGrid` in `useMovieWatchCalendar.ts` che passava erroneamente l'anno generando oltre 290 righe vuote.
  - Aggiunta protezione difensiva in `dateUtils.ts` e applicata altezza minima uniforme per un aspetto a celle pulito e classico.

---

### [TRACKERS-023] Standardizzazione Header & Top Cards (Serie TV & Film), Stato "Ottenuto" e Calendario Uscite (🟢 Completato)

#### 📋 Descrizione & Obiettivo
Standardizzazione visiva e architetturale tra le sezioni Serie TV e Film, con introduzione del tracciamento film ottenuti e calendario uscite persistente:
- **Header Standardizzato a 3 Zone (`TrackerHeader.tsx`)**:
  - Risolto il disallineamento visivo (pixel-shift) tra "Serie TV" e "Film" mediante layout a tre zone rigide con colonne laterali a larghezza fissa (`w-56 xl:w-64 shrink-0`) e barra obiettivo progressiva al centro.
- **Top Cards Standardizzate Condivise (`TrackerTopCards.tsx`)**:
  - Architettura a card frosted glass riutilizzabile su desktop e mobile per tutti i media trackers (Serie TV, Film e futuri Libri/Giochi).
  - Rimossi i dettagli secondari non necessari (generi e date superflue) mantenendo una visualizzazione centrata, pulita ed essenziale incentrata sul titolo.
  - **Film**: "Ultimo aggiunto", "Ultimo ottenuto" (con data ottenimento) e "Ultimo guardato".
  - **Serie TV**: "Ultima aggiunta", "Continua a guardare" (con badge dinamico `next_episode_to_watch`, es. `S01E03`) e "Completata!".
- **Stato Film "Ottenuto" (`obtained_at`)**:
  - Colonna timestamp su `user_movie_tracking` nel DB gestita in modo idempotente su test locale e produzione NAS via migrazione Alembic `f2a3b4c5d6e7`.
  - Salvataggio dello stato ottenuto senza generare record di diario o recensioni vuote indesiderate.
  - Filtro e ordinamento rapido per disponibilità/ottenimento nel catalogo e modale filtri.
- **Calendario Prossime Uscite Persistente (`UpcomingMovieCalendarWidget.tsx`)**:
  - Griglia mensile con navigazione temporale `<` `>` sempre attiva e consultabile anche a calendario vuoto.

---

### [TRACKERS-020] Timeline Serie TV Senza Uscite Future: Avviso in Cima, Ordine Inverso Passato & Modularità (🟢 Completato)

#### 📋 Descrizione & Obiettivo
Risolto il comportamento dello scorrimento e della visualizzazione nella pagina Prossime Uscite su smartphone quando per le serie seguite non sono presenti episodi futuri:
- **Banner Informativo in Cima**:
  - Quando non ci sono puntate annunciate in programma, in cima alla lista compare un riquadro dedicato (*"Nessun'altra uscita futura annunciata per ora."* con sottotitolo esplicativo), eliminando qualsiasi scorrimento automatico verso il fondo.
- **Ordinamento Cronologico Decrescente per lo Storico**:
  - Subito sotto il banner viene mostrato l'ultimo episodio uscito (es. S2E8 di *Daredevil: Rinascita*); scorrendo verso il basso l'utente esplora comodamente a ritroso le puntate precedenti (S2E7, S2E6...), con caricamento progressivo degli episodi più remoti e azzeramento dello spazio bianco inferiore artificiale.
- **Tasto Torna in Cima**:
  - Quando l'utente scorre in basso nel passato, il tasto flottante permette con un tocco di risalire in cima.
- **Refactoring Architetturale Strict**:
  - Estratta tutta la gestione dello stato e dello scroll in un custom hook dedicato [`useMobileTVEpisodesTimeline.ts`](file:///c:/Users/Fabrizio/Desktop/app/smart/v14/frontend/src/mobile/hooks/useMobileTVEpisodesTimeline.ts), riducendo il componente JSX [`MobileTVEpisodesTimeline.tsx`](file:///c:/Users/Fabrizio/Desktop/app/smart/v14/frontend/src/mobile/components/trackers/MobileTVEpisodesTimeline.tsx) da oltre 500 a sole ~150 righe snelle e leggibili.

---

### [TRACKERS-018] Controllo Esecuzione Ricerca TMDB Mobile (Bozza Locale `draftFilters`, Avvio Esplicito su Invio o Tasto) (🟢 Completato)

#### 📋 Descrizione & Obiettivo
Nella schermata di ricerca approfondita mobile (`MobileTVSeriesSearchModal.tsx`), la modifica delle opzioni di filtro (come piattaforma/network, genere, stato o anno) innescava prematuramente la query di ricerca TMDB e la commutazione istantanea alla vista risultati (`viewMode = 'results'`), impedendo all'utente di selezionare più criteri contemporaneamente in serenità:
- **Bozza Locale Filtri (`draftFilters`)**:
  - Tutte le selezioni di piattaforma, categoria, anno e ordinamento nel modale rimangono isolate in uno stato locale senza ricaricare la pagina né sollecitare inutilmente le API remote prima dell'invio.
- **Avvio Esplicito della Ricerca**:
  - La ricerca globale su TMDB (o all'interno di una lista) si avvia esclusivamente alla pressione del tasto **Invio** sulla tastiera o al tap sul pulsante fisso inferiore **"Cerca su TMDB"**.
- **Navigazione & Modifica Veloce**:
  - Dalla schermata risultati, il tap sulla barra di ricerca o la pressione del tasto Indietro/gesture hardware consente di tornare istantaneamente alla vista filtri mantenendo memorizzate le selezioni precedenti.

---

### [TRACKERS-017] Icone Freccia Ripristino nei Modali di Ricerca Mobile (Catalogo & Ricerca Approfondita, `RotateCcw`) (🟢 Completato)

#### 📋 Descrizione & Obiettivo
Unificazione visiva ed ergonomica dei controlli di azzeramento filtri e ricerca nella versione mobile:
- **Sostituzione Testo "Azzera" e Crocette**:
  - Nel modale di ricerca catalogo personale (`MobileSeriesCatalogSearchModal.tsx`) e nel modale di ricerca approfondita (`MobileTVSeriesSearchModal.tsx`), il tasto testuale "Azzera" e la "X" generica sono stati sostituiti con l'icona della freccia tonda `RotateCcw` di `lucide-react`.
  - Stile e dimensioni allineati al componente del modale desktop ([`MediaFilterModal.tsx`](file:///c:/Users/Fabrizio/Desktop/app/smart/v14/frontend/src/components/trackers/MediaFilterModal.tsx)), con evidenziazione attiva rossa/accento al tocco.
- **Pulizia Rapida Testo**:
  - Aggiunto un pulsante compatto e discreto interno al campo di testo della barra di ricerca per cancellare velocemente la parola chiave digitata senza cancellare gli altri filtri impostati.

---

### [TRACKERS-016] Fix Ancoraggio Diario Mobile Serie TV (`min-h-full` Sezioni Inferiori & Stabilizzazione Asincrona Scroll) (🟢 Completato)

#### 📋 Descrizione & Obiettivo
Risoluzione del bug di posizionamento verticale della vista centrale "Diario" su smartphone Android reali:
- **Causa Tecnica Identificata**:
  - Su dispositivi con viewport verticale lungo (850–950px), in presenza di pochi elementi sotto l'ancora (es. solo 1-2 puntate da continuare), l'altezza complessiva scrollabile era inferiore all'offset dell'ancora (`scrollHeight - clientHeight < offsetTop`). Il container si bloccava a fondo corsa, lasciando l'ancora in basso sul footer e mostrando a schermo per l'80% lo storico del diario sopra.
- **Risoluzione Strutturale**:
  - Assegnata l'altezza minima `min-h-full` all'intero wrapper che include *"I prossimi da guardare"*, *"Da riprendere"* e *"Nuove serie"*, assicurando che da questo punto in giù l'altezza sia pari ad almeno il 100% del viewport visibile. L'ancora può così raggiungere in ogni circostanza la coordinata iniziale (`scrollTop = offsetTop`), collocandosi **perfettamente a filo dell'header**.
  - Stabilizzazione con `requestAnimationFrame` e timeout asincroni per garantire l'ancoraggio anche in presenza di ritardi di rendering dei font, immagini o WebView di Android.
  - Intercettazione del tocco utente (`onTouchStart`/`onWheel`) per cedere istantaneamente il controllo manuale dello scorrimento.

---

### [TRACKERS-015] Visualizzazione Media Voto Personale per Singolo Episodio in Stelle (Serie TV Web Desktop) (🟢 Completato)

#### 📋 Descrizione & Obiettivo
Nella vista di dettaglio della serie (`SeriesDetailModal`) su Web/Desktop, all'interno della scheda "Stagioni ed Episodi" (`SeasonsTab.tsx`), è stata introdotta la visualizzazione grafica in stelle (`StarRating`) della media dei voti personali dell'utente per ciascun singolo episodio valutato:
- **Posizionamento & Layout Coordinato**:
  - Le stelle sono mostrate sulla destra di ciascun episodio prima dell'icona a freccia `(>)`, esattamente nella stessa posizione orizzontale in cui viene mostrata la media dei voti della stagione nella testata.
  - La freccia di destra è racchiusa in un contenitore a larghezza fissa (`w-5 flex items-center justify-center`), pareggiando con precisione al pixel i 20px della freccia della stagione e garantendo un allineamento visivo perfetto.
- **Calcolo della Media Personale & Arrotondamento**:
  - Calcolato tramite l'helper centralizzato `getEpisodePersonalRating` in `ratingUtils.ts` partendo dai log personali dell'episodio (`ep.logs` con `rating > 0`), convertendo la scala 1-10 in 0.5-5.0 stelle e arrotondando a mezze stelle.
  - In presenza di visioni multiple (rewatch) con voti diversi, viene calcolata la media complessiva delle valutazioni personali.
- **Tooltip Informativo**: Hover con tooltip contestuale che indica chiaramente il voto (es. `"Voto personale: 4.5"` per un voto singolo, oppure `"Media voto personale: 4.5 (2 valutazioni)"` per episodi rivisti e valutati più volte).
- **Refactoring & DRY**:
  - Centralizzazione della logica di calcolo dei rating degli episodi in `frontend/src/utils/ratingUtils.ts`, condivisa sia dal modulo desktop che da quello mobile (`useMobileSeriesSeasonsLogic.ts`).
  - Estrazione del componente `RewatchControls` all'esterno del corpo del componente per prevenire allocazioni inutili a ogni render.

---

### [TRACKERS-014] Sincronizzazione Bidirezionale Serie TV con Bingers (Import/Export CSV/ZIP, Multi-Recensioni & Calibrazione Scala Voti) (🟢 Completato)

#### 📋 Descrizione & Obiettivo
Implementazione del sistema di sincronizzazione bidirezionale completa tra **Vita** e **Bingers** (applicazione di tracking serie TV), integrato nella sezione **Impostazioni ➔ Sincronizzazione** (`IntegrationsSection.tsx` su Desktop e `MobileSyncSettingsSection.tsx` su Mobile) con il medesimo design system e feedback visivo di Google Calendar:
- **Importazione Flessibile (File Multipli & ZIP)**:
  - Supporta l'upload drag & drop o tramite selettore di singoli file CSV (`library.csv`, `watches.csv`, `ratings.csv`, `lists.csv`) o direttamente dell'archivio `.zip` esportato da Bingers.
  - Sincronizzazione automatica da TMDB: per le serie presenti nel file ma non ancora censite nel catalogo locale di Vita, il backend effettua il fetch asincrono automatico da TMDB popolando serie, stagioni ed episodi.
  - Mappatura completa dello stato serie (`watching`, `to_watch`, `dropped`, `completed`), conservazione di preferiti (`favorite: yes/no`), e preservazione accurata della data originale di aggiunta (`added_at`) e completamento.
  - Creazione e popolamento automatico delle liste tematiche personalizzate presenti in `lists.csv`.
- **Supporto Multi-Recensione & Rewatch**:
  - Se un episodio o una serie ha già una recensione o visione registrata in Vita, l'importazione crea una seconda recensione/visione separata nel diario dell'episodio e nelle statistiche rewatch senza sovrascrivere o scartare dati preesistenti.
  - Piena idempotenza: successivi re-import dello stesso file riconoscono la recensione già acquisita ed evitano duplicati.
- **Calibrazione Trasparente Scala Voti (1-5 vs 1-10)**:
  - Vita archivia le valutazioni nel DB su scala 1-10 (ogni punto = mezza stella, per cui `10 = 5.0 stelle`), mentre Bingers utilizza la scala 1-5.
  - In fase di import, i voti vengono moltiplicati per 2 (`rating_val * 2`), garantendo che 5 stelle piene su Bingers vengano mostrate come 5 stelle piene anche nel frontend di Vita.
  - In fase di export, il valore viene diviso per 2 (`rating / 2`), generando CSV conformi allo standard di Bingers.
- **Esportazione a 1-Click**: Generazione immediata di un archivio compresso `.zip` contenente i 4 file standard CSV con download diretto.
- **Frontend & Mobile UI**:
  - Hook unificato `useBingersSync.ts` con gestione file, stato di caricamento e toast di reportistica con conteggio serie, episodi, voti e liste importate.
  - Componenti `BingersSyncCard.tsx` (Desktop) e `MobileBingersSyncCard.tsx` (Mobile) integrati perfettamente nelle impostazioni.

---

### [NOTIF-001] Notifiche su Mobile: Entry Point, Bottom Sheet, Navigazione Diretta & Loading Overlay (🟢 Completato)

#### 📋 Descrizione & Obiettivo
Integrazione completa e nativa dell'inbox notifiche, richieste di amicizia e messaggi effimeri nell'applicazione mobile smartphone:
- **Entry Point & Indicatori Visivi**:
  - Pallino rosso con animazione pulsante (`animate-ping`) sull'icona a menu hamburger dell'header mobile (`MobileHeader.tsx`) in presenza di notifiche o messaggi non letti.
  - Nel menu laterale (`MobileDrawerFooter.tsx`), ripartizione dello spazio inferiore a 5 colonne: 4 colonne dedicate alle Impostazioni e 1 colonna per la Campanella Notifiche (`BellIcon`). In presenza di elementi non letti, il pulsante della campanella diventa rosso pulsante (`bg-red-600 animate-pulse text-white`).
- **Pannello Bottom Sheet Touch-Friendly (`MobileNotificationsSheet.tsx`)**:
  - Apertura fluida dal basso verso l'alto (`animate-slideUp`) con chiusura contestuale del menu laterale e visualizzazione sopra la pagina corrente.
  - Pull bar superiore touch, backdrop oscurato con sfocatura (`backdrop-blur-xs`), chiusura rapida al tap o con tasto "Indietro" nativo di Android (`useBackHandler`, priorità 9).
  - Schede segmentate per "Notifiche" (inviti ai gruppi spesa, richieste di amicizia con azioni rapide di accettazione/rifiuto, notifiche social) e "Messaggi Effimeri" (lista amici con messaggi con logica burn-after-reading).
- **Navigazione Diretta & Loading Feedback Contestuale**:
  - Al tap su notifiche di recensioni o commenti alle serie TV, eliminati tutti i salti visivi intermedi; sincronizzazione sincrona dello stato modale e apertura diretta della recensione specifica.
  - Overlay di caricamento immediato nel foglio notifiche con messaggi contestuali (*"Apertura recensione..."*, *"Apertura gruppo spesa..."*).
- **Centralizzazione Architettura (`useNotificationsInbox.ts`)**: Hook condiviso riutilizzato sia da `NotificationsSidebar.tsx` (Desktop) che da `MobileNotificationsSheet.tsx` (Mobile), snellendo il codice e garantendo coerenza di stato e conteggi.

---

### [TRACKERS-005] Ottimizzazione Latenza: Aggiornamento Ottimistico Spunta/Rewatch & Citazioni, Audit Notifiche (🟢 Completato)

#### 📋 Descrizione & Obiettivo
Rifinitura profonda della reattività, fluidità e comunicazione visiva nei moduli Serie TV e Trackers:
- **Aggiornamento Ottimistico Spunta & Rewatch (0ms di latenza visiva)**:
  - Introdotto `onMutate`, `onError` e `onSettled` in `toggleEpisodeWatchedMutation` all'interno di `useTrackersMutations.ts`.
  - Al tocco della spunta dell'episodio o al cambio di visualizzazioni rewatch, lo stato visivo in RAM e nella cache TanStack Query si aggiorna istantaneamente prima dell'esito della chiamata asincrona al server, eliminando qualsiasi latenza percepita.
  - Sincronizzazione simultanea dello stato ottimistico sia nel catalogo Desktop/Mobile sia nelle schede a tutto schermo e nel Diario/Timeline.
- **Aggiornamento Ottimistico Citazioni dell'Episodio**: Mutazioni ottimistiche per inserimento, modifica ed eliminazione citazioni con aggiornamento istantaneo del badge numerico sul fumetto dell'episodio a 0ms.
- **Audit Notifiche Mobile & Componente `TrackerToast`**:
  - Rimossi tutti i vecchi `alert()` bloccanti di sistema (`window.alert`) dai moduli serie TV e trackers.
  - Introdotto il componente in-app `TrackerToast.tsx` con helper globale `showTrackerToast(message, type)` montato sia in `AppShellLayout.tsx` (Desktop) che in `MobileAppShell.tsx` (Mobile).
  - Posizionamento calibrato in alto (`top-16`, centrato) con `z-[10070]` e auto-scomparsa a 2.5s per non coprire mai la barra di navigazione o i pulsanti di azione touch.

---

### [TRACKERS-010] Gestione Serie Abbandonate ("Drop"): Criteri, Azioni & Ripristino (🟢 Completato)

#### 📋 Descrizione
Implementata la gestione completa dell'abbandono e ripristino delle serie TV ("Drop" / Cimitero Serie) sia su smartphone che su desktop:
- **Mobile (Menu 3 Puntini)**: Nel modale di dettaglio serie (`MobileSeriesOptionsModal`), aggiunta l'opzione touch *"Abbandona Serie"* (con icona `Ban` e stile rosso) che imposta lo stato a `dropped` ed esclude immediatamente la serie da *"I prossimi da guardare"*, *"Da riprendere"* e *"Nuove serie"*. Se la serie è già abbandonata, compare l'opzione *"Riprendi Serie"* (con icona `RotateCcw` e stile verde smeraldo) che ripristina la serie in stato `watching` (se ha episodi già visti) o `to_watch`.
- **Web / Desktop (Header Modale Dettaglio)**: Pulsante con effetto glass posizionato a sinistra della "X" di chiusura (`SeriesDetailHeader`). All'hover assume colore rosso (*"Abbandona"*); se la serie è abbandonata, si trasforma nel pulsante *"Riprendi"*.
- **Catalogo Mobile & Web**:
  - Bordo spesso rosso (`border-[2.5px] border-red-500` su mobile, `border-[3px] border-red-500` su desktop).
  - Posizionate in coda al catalogo subito dopo le serie completate: su mobile accompagnate da pillola grigia `"ABBANDONATE"`, su desktop disposte su riga separata.
- **Aggiornamento Istantaneo in RAM**: Allineamento immediato della cache TanStack Query alla mutazione dello stato.

---

### [TRACKERS-007] Ordinamento & 4 Aree Tematiche Serie TV Web Desktop (Griglie Separate) (🟢 Completato)

#### 📋 Descrizione
Riorganizzazione completa della libreria principale Serie TV Web Desktop (`TVSeriesLibrary.tsx`), adottando il criterio di suddivisione del catalogo mobile:
- **Componente Dedicato `TVSeriesCatalogSections.tsx`**: Raggruppamento e ordinamento rigoroso delle serie personali nelle 4 macro-aree canoniche:
  1. *In Visione* (`watching` / bordi gialli)
  2. *In Lista* (`to_watch`, `dropped`, `on_hold`, `untracked` / bordi grigi)
  3. *In Attesa* (`waiting` / bordi viola)
  4. *Completate* (`completed` / bordi verdi)
- **A Capo a Fine Categoria**: Ciascun gruppo popola una propria griglia a 5 colonne responsive desktop; quando terminano le serie di uno stato, la riga non si mescola e va a capo lasciando vuoto lo spazio residuo a destra.
- **Estetica Pulita & Allineamento Filtri RAM**: Nessuna pillola testuale invasiva, sincronizzazione perfetta con i filtri rapidi in alto (occhietti) tramite `normalizeMediaStatus` in `useFilteredTVSeries.ts`.

---

### [UI-003] Sostituzione Pulsante "Reset Filtri" con Freccia (Serie TV Web Desktop) (🟢 Completato)

#### 📋 Descrizione
Nel modale di ricerca approfondita Serie TV desktop (`MediaFilterModal.tsx`), sostituito il pulsante testuale "Reset Filtri" con l'icona circolare di ripristino (`RotateCcw` da `lucide-react`):
- Visibile solo in presenza di filtri attivi nell'header del modale (`hasActiveFilters`).
- Dotato di tooltip `title="Ripristina tutti i filtri"` e animazione `active:scale-90`.
- Allineato e proporzionato con il pulsante di chiusura `X` del `BaseModal`.

---

### [TRACKERS-008] Riorganizzazione 3 Pagine Serie TV Circolari, Diario Puntate Viste, Gestione Rewatch & Mobile (🟢 Completato)

#### 📋 Descrizione
Riorganizzazione completa della sezione mobile Serie TV in 3 schermate a scorrimento circolare continuo e introduzione del Diario Puntate come pagina principale:
- **Navigazione a 3 Pagine Circolari (Loop Continuo)**:
  - **Pagina 1 (Centrale / Home all'apertura)**: **Diario Episodi** (`MobileTVSeriesDiarySlide`).
  - **Pagina 0 (A sinistra del Diario)**: **Prossime Uscite** (`MobileTVEpisodesTimeline` con calendario e uscite).
  - **Pagina 2 (A destra del Diario)**: **Dashboard, Obiettivo Annuale & Catalogo** (`MobileTVSeriesDashboardSlide`).
  - Transizioni swipe circolari senza fine corsa e barra indicatore inferiore con 3 pallini dinamici (`MobileTVPaginationDots`).
- **Nuovo Diario Episodi & Pillole Uniformate**:
  - Vista verticale suddivisa da pillole grigie sobrie (`MobileTVDiarySectionPill`): *"Storico puntate viste"*, *"I prossimi da guardare"*, *"Da riprendere"* (serie ferme da >30 giorni) e *"Nuove serie"*.
  - **Ordinamento Storico Naturale**: Puntate viste più di recente posizionate subito sopra l'ancora centrale; risalendo con lo scroll verso l'alto si accede alle visioni più remote.
  - **Tasto Torna a Oggi Circolare**: Tasto flottante circolare blu con freccia dinamica (`TimelineBackToTodayButton`).
  - **Esclusione Episodi Speciali (S00)**: Gli episodi speciali (`season_number <= 0`) vengono rigorosamente esclusi dal calcolo dei prossimi episodi da guardare e dai contatori residui.
- **Card Episodio Diario Ridisegnata (`MobileTVEpisodeDiaryCard`)**: Nuova gerarchia con data in alto, codice & titolo episodio con badge `+ N` senza sfondo, pillola cliccabile della serie TV al di sotto e supporto alle locandine personalizzate (`custom_poster_path`).
- **Apertura a "Solo Episodio" da Diario e Prossime Uscite**: Visualizzazione a schermo intero senza bottom bar delle serie e ritorno diretto alla schermata di partenza alla chiusura.
- **Gestione Completa del Rewatch**: Dialog touch di conferma al tap su un episodio già visto con scelta tra visione singola o riavvio sequenziale dell'intera serie (`is_rewatching: true`); opzione *"Interrompi Rewatch"* nel menu a tre puntini della serie.

---

### [TRACKERS-013] Restyling Modale Liste Personali Mobile ("Le mie liste"), Ordinamento 2 Frecce & Tasto "+" (🟢 Completato)

#### 📋 Descrizione
Riprogettazione completa, modulare e responsive del sistema di gestione delle liste personali per le Serie TV su smartphone:
- **Header Multifunzione Dinamico**: Titolo contestuale ("Le mie liste" nella vista panoramica, nome della lista selezionata con freccia indietro quando aperta); tasto ordinamento a due frecce (`ArrowsUpDownIcon`) e tasto creazione `+` (`PlusIcon` stile Agenda) per filtrare per stato di visione (*In visione*, *In lista*, *In attesa*, *Completate*).
- **Card Orizzontale a Tutta Lunghezza & Collage**: Ogni lista nella panoramica è una card orizzontale a tutta larghezza con titolo e carosello orizzontale delle locandine ordinate cronologicamente.
- **Selezione Multipla con Long-Press (450ms)**: Selezione massiva di liste per eliminazione o modifica singola, e selezione multipla delle serie all'interno di una lista per rimozione in blocco.
- **Modale Creazione & Modifica Lista Touch-Friendly (`MobileSeriesCreateListModal`)**: Ricerca integrata con TMDB e catalogo personale, griglia locandine con selezione touch e selettore privacy compatto (Privata / Condivisa / Pubblica).
- **Architettura Modulare**: Estrazione dello stato in `useMobileSeriesPersonalListsLogic.ts` e scomposizione in componenti snelli (<300 righe).

---

### [TRACKERS-012] Restyling Catalogo Mobile ("Le tue serie"), 4 Aree Tematiche & Ricerca Dedicata (🟢 Completato)

#### 📋 Descrizione
Riprogettazione completa del catalogo Serie TV su smartphone (`MobileSeriesCatalogModal`):
- **Header Pulito**: Titolo sobrio "Le tue serie" senza contatori numerici ridondanti; freccia indietro (`BackIcon`), lente di ricerca (`SearchIcon`) con pallino blu filtri attivi e icona occhio (`EyeIcon`) riflettente lo stato selezionato.
- **Menu Speed-Dial Stato Visione**: Tendina fluttuante con 4 opzioni essenziali (*Tutte le serie*, *In corso*, *Serie viste*, *Non viste*) con icone specifiche.
- **Ricerca nel Catalogo Dedicata & Completa**: Modale `MobileSeriesCatalogSearchModal` circoscritto al catalogo personale in RAM con filtri su titolo, liste personali, generi, piattaforme, anno di uscita con DatePicker, stato produzione TMDB e voto personale.
- **4 Aree Tematiche con Pillole Grigie**: Suddivisione in 4 griglie autonome a 3 colonne (*In visione*, *In lista*, *In attesa*, *Completate*) precedute da pillola sobria centrale in grigio e bordi colorati di stato sulle locandine.

---

### [TRACKERS-011] Modale Statistiche Serie TV Mobile a Schermo Intero & Scorrimento Continuo (🟢 Completato)

#### 📋 Descrizione
Nuovo modale a tutto schermo dedicato alle Statistiche Serie TV per smartphone (`MobileSeriesStatsModal`):
- **Esperienza Mobile Nativa Full-Screen**: Visualizzazione a schermo intero montata tramite `createPortal` su `document.body`, animazione fade-in e gestione tasto back Android via `useBackHandler`.
- **Scorrimento Verticale Continuo**: Superata la suddivisione a schede orizzontali in favore di una singola pagina a flusso verticale continuo con sezioni delimitate da intestazioni coerenti (`MobileStatsSectionHeader`).
- **Sezioni Integrate**:
  - *Panoramica*: Griglia 2x2 compatta con Tempo Totale, Completamento %, Proiezioni Future e Binge Record; box temporale ultimi 30 e 365 giorni; Cimitero delle Serie con EmptyState.
  - *Valutazioni & Voti*: Top generi (griglia 2x2), Profilo del Critico (istogramma di distribuzione voti) e Hall of Fame (Top 10 serie con stelle e media voto).
  - *Abitudini di Visione*: Ultimi 7 giorni (toggle Ore/Episodi), andamento mensile interattivo con selettore anno pulito (`‹ 2026 ›`) e top network/piattaforme.
  - *Rewatch & Fedeltà*: Comfort zone (medaglie rewatch), Guilty pleasures e ciambella Esplorazione vs Nostalgia.

---

### [TRACKERS-009] Restyling Seconda Pagina / Dashboard Serie TV Mobile, Banner & Collage Liste (🟢 Completato)

#### 📋 Descrizione
Riprogettazione completa della seconda slide dell'esperienza mobile Serie TV (`MobileTVSeriesDashboardSlide`) come hub a zero scrollbar:
- **Obiettivo Annuale Episodi**: Barra sottile ispirata all'agenda homepage con badge centrale sovrapposto `XXX/YYY` ed apertura diretta del modale statistiche al tocco.
- **Citazione del Giorno**: Visualizzazione compatta su 2 righe con espansione fluida al click.
- **3 Card Highlight Affiancate**: "Ultimo aggiunto", "Ultimo guardato", "Ultimo completato" disposte con spaziatura omogenea (`justify-evenly`) e titolo serie in overlay sfumato.
- **Due Banner Orizzontali Sovrapposti**:
  - Banner "LE TUE SERIE": 4 locandine delle ultime serie guardate con apertura del catalogo completo al tap.
  - Banner "LE TUE LISTE": fino a 4 liste personali con collage dinamico (0-4 serie) implementato nel componente dedicato `ListCollagePoster`.

---

### [TRACKERS-006] Mobile TV Episode Fullscreen Detail, Quotes & Reviews Redesign (🟢 Completato)

#### 📋 Descrizione
Riprogettazione dell'esperienza mobile per il singolo episodio della serie TV (`MobileEpisodeDetailView`) e per la scheda recensioni dell'intera serie:
- **Dettaglio Episodio a Tutto Schermo**: Banner superiore con still backdrop HD, gradiente di contrasto, sotto-intestazione codice/data con pallino visto interattivo, cassetto rewatch e trama a tutta larghezza.
- **Rinnovamento Citazioni Episodio & Serie**: Badge a pallino con conteggio numerico delle citazioni salvate per l'episodio ed empty state pulito.
- **Box Voti Unificato**: Contenitore armonioso che racchiude TMDB, Amici e "Il Tuo Voto" con stelle centrate.
- **Schermata Dedicata "Nuova/Modifica Recensione"**: Ancorata a pieno schermo con textarea ad altezza dinamica adattiva e barra inferiore fissa a 4 colonne (Calendario, Privacy e Salva).
- **Selettore Piattaforma di Visione Semplificato**: Modale centrale `SelectModalDialog` con selezione rapida a un tocco e pulsante touch per aggiungere nuove piattaforme al volo.

---

### [TRACKERS-004] Date di Uscita Italiane vs TMDB (Air Dates) (❌ Chiuso / Archiviato)

#### 📋 Descrizione
Studio sull'allineamento delle date di uscita italiane per gli episodi delle serie TV rispetto alle date fornite da TMDB.
- **Esito**: Chiuso e archiviato senza implementazione in quanto l'API TMDB non supporta in modo nativo e affidabile le date di trasmissione italiane per gli episodi televisivi (fornisce unicamente la data di prima trasmissione nel paese di origine).

---

### [TRACKERS-002] Mobile TV Series Detail Modal, Bottom Drawers & Gestione Liste (🟢 Completato)

#### 📋 Descrizione
Implementazione del modale di dettaglio per le serie TV su smartphone con drawer a comparsa dal basso, selettore stagioni touch-friendly, gestione privacy e collegamenti rapidi alle liste multimediali.

---

### [TRACKERS-001] Mobile TV Series Timeline & Restyling Card Episodi (🟢 Completato)

#### 📋 Descrizione
Prima versione della schermata Timeline Uscite Serie TV su smartphone con layout verticale a giorni, card compatte per gli episodi in uscita, badge numerici e tasto flottante "Torna a Oggi".

---

### [FEAT-004 (Serie TV)] Modulo Serie TV Completo (Catalogo, TMDB, Liste, Diario, Statistiche & Social) (🟢 Completato)

#### 📋 Descrizione
Rilascio dell'intera infrastruttura del modulo Serie TV all'interno del macro-dominio Media:
- **Integrazione TMDB & Ricerca**: Ricerca globale, arricchimento metadati (cast, locandine, stagioni, episodi, generi, piattaforme JustWatch) e sincronizzazione asincrona.
- **Liste Multimediali & Filtri Avanzati**: Tabelle ponte per liste personali, incrocio liste, estrazione casuale titoli e filtri in memoria RAM.
- **Social & Condivisione Recensioni**: Valutazioni in stelle, commenti ai thread con menzioni `@amico`, notifiche con deep-linking diretto e messaggi effimeri.
- **Refactoring Architetturale Strict**: Separazione rigorosa tra UI e hook di logica, eliminazione completa di qualsiasi tipo `any` e file snelli (<300 righe).

---

## 🛒 2. Spesa, Prodotti, Marchi & Amministrazione

### [SHOPPING-023] Restyling Mobile Shopping: Area Marca Unificata, Dettaglio a 2 Tab & Pulizia Catalogo Rapido (🟢 Completato)

#### 📋 Descrizione & Implementazione
Ottimizzazione dell'esperienza d'uso su smartphone per la gestione dei marchi, dei dettagli prodotto e dell'aggiunta rapida da catalogo:
- **Area Marca Unificata & Modale "Altri Marchi"** (`MobileShoppingBrandSection.tsx`, `MobileOtherTriedBrandsModal.tsx`, `MobileShoppingItemForm.tsx`, `BrandPreferenceRatingControl.tsx`):
  - Raggruppati in un unico riquadro il campo **Marca** e il controllo **Marchio scelto** subito sotto, nascondendo il prezzo su mobile (`showPrice={false}`) per lasciare più spazio a nome e voto (`👍`/`👎` + nota).
  - Inserito sulla stessa riga di *Marchio scelto* (o accanto a *Marca* se non ancora scelto) il pulsante **Altri marchi**, che apre un modale centrato (`createPortal` + `useBackHandler`) con gli altri marchi già provati, voti e commenti.
- **Dettaglio Prodotto Mobile a 2 Tab & Rimozione Ombra** (`MobileShoppingItemInsightsTabs.tsx`, `MobileShoppingItemDetailModal.tsx`, `MobilePurchasedItemDetailModal.tsx`, `ShoppingItemPriceHistoryPanel.tsx`):
  - Rimossa l'ombra superflua (`embedded={true}`) e raccolti in un unico pannello a due tab **Storico & Analisi Prezzi** e **Marche**, con modifica inline al tocco di voto (`👍`/`👎`) e commento a 0ms.
  - Estratti l'hook condiviso `useItemRelatedBrands.ts` e il componente `ShoppingItemBrandsList.tsx`, riducendo `ShoppingItemDetailBrandsPanel.tsx` sotto le 80 righe.
- **Catalogo Rapido & Righe Spesa Mobile** (`MobileShoppingQuickCatalog.tsx`, `MobileQuickCatalogBrandModal.tsx`, `MobileShoppingItemRows.tsx`):
  - Portato il modale di scelta marca multi-brand in `createPortal(..., document.body)` con backdrop a tutto schermo e supporto al tasto Indietro Android.
  - Rimossa l'unità di misura ripetitiva (`pz`) dal catalogo rapido mobile e reso dinamico il separatore `•` (sia nel catalogo rapido sia nelle righe lista) affinché nessuna riga inizi mai con `•` in assenza del primo elemento.

---

### [SHOPPING-022] Inserimento Rapido Prezzi Multi-Scontrino a Cascata & Scrollbar a Scomparsa nelle Liste Aperte (🟢 Completato)

#### 📋 Descrizione & Implementazione
Ottimizzazione del flusso di caricamento multi-scontrino nell'inserimento rapido prezzi e uniformazione estetica delle barre di scorrimento nelle liste della spesa su Desktop, Mobile e Archivio:
- **Propagazione a Cascata di Data e Negozio ("da lì in giù")**:
  - All'apertura di `ShoppingQuickPriceModal` (Desktop) e `MobileShoppingQuickPriceModal` (Mobile), tutte le righe/schede partono con la data odierna e nessun negozio selezionato.
  - Modificando **Data** (`purchaseDate`) o **Negozio** (`supplierId`) su una riga/scheda, il nuovo valore viene applicato automaticamente a cascata da quella voce inclusa fino a fine elenco, lasciando intatte le voci precedenti (ideale per caricare più scontrini arretrati in un'unica sessione).
  - Il pulsante **"Aggiungi riga"** / **"Aggiungi un altro prodotto al lotto"** (e il tasto `Tab` sull'ultimo campo Desktop) eredita automaticamente Data e Negozio dell'ultima voce presente; eliminando l'unica riga rimasta vengono preservati Data e Negozio correnti.
- **Unificazione Architetturale DRY (`quickPriceUtils.ts`)**:
  - Estratte in `frontend/src/utils/quickPriceUtils.ts` le interfacce condivise (`QuickPriceEntry`, `CreateQuickPriceEntryOptions`) e le logiche di ricalcolo prezzi/quantità, propagazione a cascata e gestione righe tra `useQuickPriceModalLogic.ts` e `useMobileQuickPriceLogic.ts`, con validazione universale di virgola e punto (`decimalUtils.ts`).
- **Scrollbar a Scomparsa nelle Liste Spesa Aperte (`modal-scrollbar` + `useFadeScrollbar`)**:
  - Sostituita la vecchia scrollbar scura sempre visibile (`custom-scrollbar`) con la scrollbar sottile a scomparsa nello stile dell'app (invisibile a riposo, visibile solo durante lo scorrimento o al passaggio del mouse) in tutte le viste lista aperta, catalogo rapido mobile, selettori lista e tabella prezzi rapidi (`ShoppingItemsList.tsx`, `MobileShoppingActiveListCard.tsx`, `ArchiveListDetailItemsSection.tsx`, `MobileShoppingQuickCatalog.tsx`, `MobileShoppingListPickerModal.tsx`, `MobileShoppingGroupListsSection.tsx`, `ShoppingMoveOrCopyModal.tsx`, `ShoppingListSelect.tsx`, `QuickPriceTable.tsx`).

---

### [SHOPPING-005 / SHOPPING-020] Finestre Marchi & Giudizi, Voti Prodotti ("Lista fatta da papà"), Spesa Ottimistica a 0ms & Snellimento UI (🟢 Completato)

#### 📋 Descrizione & Implementazione
Unificazione e completamento dei flussi di consultazione e valutazione dei marchi spesa su Desktop e Mobile (`SHOPPING-005` + `SHOPPING-020`):
- **Finestra Laterale `Note e Marchi Provati` all'Aggiunta/Modifica Prodotto** (`ShoppingItemBrandSidePanel.tsx`, `ShoppingItemModal.tsx`, `MobileShoppingBrandSection.tsx`):
  - Separata dal form principale come seconda finestra affiancata su Desktop (stile albero task) per mantenere il modale compatto; rimossi i giudizi ridondanti dal menu a tendina del campo `Marchio / Brand`.
  - In modalità *Nuovo Prodotto* (`readOnly={true}`), mostra unicamente i marchi e i giudizi già dati in passato senza chiedere un voto preventivo; selezionando un brand, questo viene portato in cima in sola lettura.
- **Finestra `Marchi & Giudizi` nel Modale Dettaglio Prodotto** (`ShoppingItemDetailBrandsPanel.tsx`, `useBrandRatingMutation.ts`):
  - Compattata la finestra `Storico & Analisi Prezzi` per affiancare la finestra dedicata a tutti i brand correlati al prodotto selezionato (da catalogo e storico lotti), con evidenziazione a bordo blu per il marchio scelto.
  - Cliccando su qualsiasi brand si apre l'editor inline per impostare/modificare i pollici (`👍`/`👎`) e il commento con aggiornamento ottimistico a 0ms in RAM.
- **Spesa Ottimistica a 0ms (Aggiunta & Spunta Comprato)**:
  - Chiusura istantanea dei modali e aggiornamento immediato a 0ms in cache TanStack Query sia per l'aggiunta articoli (`shoppingOptimisticUtils.ts`, `useShoppingItemMutations.ts`) sia per la spunta "comprato" (`useShoppingSupplierMutations.ts`, `useShoppingItemsPurchase.ts`), unificata in una singola chiamata server con rollback automatico e `TrackerToast`.
- **Snellimento Catalogo Rapido & Pulizia Modali**:
  - Rimossa la barra di aggiunta rapida interna alla lista aperta su Webpage (`ShoppingItemsColumn.tsx`).
  - Nel Catalogo Rapido A-Z (`ShoppingQuickCatalogTable.tsx`, `ShoppingQuickCatalogBrandSubRow.tsx`), rimossa la colonna `"Unità"`, semplificate intestazioni/pulsanti (`MARCA`, badge lista sul secondo rigo, unico tasto `Fatto`) e adottata ovunque la scrollbar a scomparsa automatica `modal-scrollbar` con `useFadeScrollbar`.
  - Rimossi divisori orfani vicino alla `"X"` nei modali gruppo/dettaglio in sola lettura e ripulite le diciture `"Opzionale"` nei modali di registrazione prezzo.

---

### [SHOPPING-021] Risoluzione Errore 500 Unione Prodotti Spesa (Admin Shopping) & Gestione `passive_deletes` Foreign Key (🟢 Completato)

#### 📋 Descrizione & Risoluzione
Nella pagina riservata di amministrazione spesa (SuperUser), la funzione di unione prodotti (`POST /shopping/products/merge`) falliva con errore HTTP 500 (`psycopg.errors.NotNullViolation: null value in column "product_id" violates not-null constraint`) durante il tentativo di eliminazione del prodotto duplicato:
- **Causa Radice**: Il caricamento iniziale con `lazy="selectin"` popolava le collezioni in memoria (`source_product.inventory_batches` e `list_items`). Al momento di invocare `db.delete(source_product)`, l'ORM di SQLAlchemy – non trovando una cancellazione a cascata – cercava di disassociare i figli impostando `product_id = NULL`, violando il vincolo `NOT NULL` del database PostgreSQL.
- **Risoluzione a Livello ORM & DB**:
  - Re-linking esplicito e immediato delle istanze dei lotti e delle righe lista al prodotto target in memoria (`batch.product = target_product`), svuotando in modo pulito e nativo la collezione del sorgente prima del `delete`.
  - Mantenuto l'aggiornamento SQL difensivo a livello database (`synchronize_session=False`) per eventuali record non caricati in memoria.
  - Gestione corretta dei marchi associati (`ShoppingProductBrand`) con creazione dei soli brand mancanti sul target e pulizia preventiva.
  - Configurazione di `passive_deletes="all"` sulle relazioni `inventory_batches` e `list_items` in `ShoppingProduct` ([`models/catalog.py`](file:///c:/Users/user/Documents/PYTHON/VxAme14/backend/domains/shopping/models/catalog.py)) per inibire a monte qualsiasi tentativo ORM di azzeramento delle FK non-nullable durante l'eliminazione di un prodotto.

---

### [SHOPPING-019] Inserimento Nuovo Brand e Nuovo Fornitore dalla Data Grid Lotti (🟢 Completato)

#### 📋 Descrizione
Nella Data Grid Revisione Lotti Spesa (sezione Admin), i campi **Brand** e **Fornitore** supportano la digitazione libera con completamento automatico tramite `<input type="text" list=datalist>`:
- Se il nome digitato non corrisponde ad alcun elemento in archivio, una mini-etichetta verde avvisa che il nuovo elemento verrà creato al salvataggio.
- Al click su Salva Row (o Salva Tutte), il sistema crea prima il nuovo brand o il nuovo fornitore via API `POST /api/shopping/brands` con deduplicazione/promozione automatica nel backend e aggiorna istantaneamente il mazzo di carte in RAM, poi aggiorna il lotto con l'ID appena ottenuto.

---

### [SHOPPING-018] Tracciamento Brand nei Lotti Spesa & Risoluzione Ambiguità Multi-Marca (🟢 Completato)

#### 📋 Descrizione
Risolta l'anomalia per cui gli articoli con molteplici marchi censiti (es. *'pizza'* associata a *'bufalina'* ed *'emozione'* presso il fornitore *'gustus'*) appiattivano tutte le righe sul primo brand censito:
- **Database & Alembic**: Aggiunta la colonna `brand_id BIGINT REFERENCES shopping_suppliers(id)` con relativo indice nella tabella `inventory_batch`.
- **Backend & Schemi**: DTO e query aggiornate per associare univocamente il marchio a ciascun acquisto e storico prezzi, consentendo a ciascuna sottomarca di mostrare il proprio prezzo e negozio indipendente.

---

### [SHOPPING-017] Marche, Prezzi e Storico Acquisti nell'Inserimento Rapido Catalogo Spesa (🟢 Completato)

#### 📋 Descrizione
Nell'inserimento rapido dal catalogo tabellare della spesa, aggiunta la visualizzazione delle sottomarche collegate a ciascun prodotto, con indicazione dell'ultimo prezzo e negozio registrato, e possibilità di selezionare direttamente la marca desiderata con un tocco.

---

### [SHOPPING-016] Micro Split-Pill Valutazione Brand, Pareggiamento Colonne Data Grid & Snellimento Scontrini (🟢 Completato)

#### 📋 Descrizione
Rifiniture visive e funzionali nelle interfacce amministrative e catalogo spesa:
- Micro split-pill `[ 👍 | 👎 ]` per esprimere pareri qualitativi rapidi sui singoli marchi con visualizzazione compatta e tooltip.
- Pareggiamento delle larghezze delle colonne nella Data Grid Lotti per evitare disallineamenti durante lo scroll orizzontale.
- Snellimento della vista scontrini per visualizzare i totali di spesa della sessione in corso in modo più compatto e pulito.

---

### [SHOPPING-015] Calcolo Inverso da Prezzo Unitario nelle Pagine Amministrative (🟢 Completato)

#### 📋 Descrizione
Nelle tabelle e form di inserimento spesa, implementata la funzionalità di calcolo inverso: inserendo il prezzo unitario e il prezzo totale viene calcolata automaticamente la quantità, oppure inserendo quantità e totale viene calcolato il prezzo unitario, con protezione anti-sovrascrittura quando entrambi i campi sono già valorizzati.

---

### [SHOPPING-014] Supporto Universale Separatori Decimali (Virgola e Punto) & Regola d'Oro (🟢 Completato)

#### 📋 Descrizione
Risolto il problema del blocco del tasto punto (`.`) sui browser in lingua italiana:
- Rimozione sistematica di `<input type="number">` da tutti i campi numerici decimali dell'applicazione in favore di `<input type="text" inputMode="decimal">`.
- Creazione e impiego centralizzato degli helper `sanitizeDecimalString` e `parseDecimalValue` in `decimalUtils.ts` per accettare indistintamente virgola e punto sia da tastiera fisica che da tastierino virtuale mobile.

---

### [SHOPPING-013] Valutazione & Opinioni sui Marchi dei Prodotti (Opzione C - 👍/👎) (🟢 Completato)

#### 📋 Descrizione
Sistema per esprimere e consultare opinioni qualitative sui marchi dei prodotti del catalogo spesa:
- Selettore a due stati (pollice in su / pollice in giù) con possibilità di inserire note di testo permanenti su pregi, difetti o resa del prodotto.
- Memorizzazione nella tabella ponte `shopping_product_brands` ed evidenziazione visiva con badge di avvertimento nei modali di selezione prodotto per evitare l'acquisto di marchi sconsigliati.

---

### [SHOPPING-012] Hub Amministrazione Desktop con Data Grid Spesa, Eventi e Attività (🟢 Completato)

#### 📋 Descrizione
Console unificata per SuperUser (`/admin`) con tabelle ad alta densità informativa per la modifica massiva in linea di scontrini, lotti di magazzino spesa, eventi di calendario e task dell'agenda, completa di filtri rapidi e salvataggio batch.

---

### [SHOPPING-011] Gestione ed Editing Rapido Scontrini della Sessione in Corso (🟢 Completato)

#### 📋 Descrizione
Interfaccia di consultazione e modifica rapida per gli scontrini e le sessioni di acquisto appena registrate, consentendo di correggere prezzi, negozi o quantità senza dover riaprire singolarmente ciascun lotto nell'archivio storico.

---

### [SHOPPING-010] Precisione Quantità e Pesature Spesa a 3 Decimali (NUMERIC 12,3) (🟢 Completato)

#### 📋 Descrizione
Aggiornamento dello schema database e dei DTO per supportare quantità e pesature a tre cifre decimali (`NUMERIC(12, 3)`), garantendo la corretta registrazione di acquisti al banco o pesature di precisione (es. 0,250 kg di affettato o 1,125 kg di frutta) senza arrotondamenti arbitrari.

---

### [SHOPPING-009] Allineamento "Mazzo di Carte" Cross-Dominio & Rimozione Limiti Catalogo (🟢 Completato)

#### 📋 Descrizione
Rimossi i limiti forzati di default (es. `limit=50`) dagli endpoint di lettura catalogo shopping, fornitori, marchi, eventi e feedback, consentendo al frontend di caricare l'intero archivio in memoria RAM all'avvio e svolgere ricerche, filtri e ordinamenti istantanei a latenza zero.

---

### [SHOPPING-008] Refactoring Catalogo Prodotti, Tabella Ponte N:N con Note & Compattazione DB (🟢 Completato)

#### 📋 Descrizione
Disaccoppiamento strutturale tra prodotti generici e marchi/produttori tramite l'introduzione della tabella ponte `shopping_product_brands`, dotata di note personalizzate e recensioni, consentendo la corretta associazione di molteplici brand a un singolo articolo del catalogo.

---

### [SHOPPING-007] Inserimento Rapido Catalogo & Selezione Multipla Spesa (Sposta/Copia/Elimina) (🟢 Completato)

#### 📋 Descrizione
- **Catalogo A-Z Rapido**: Accesso discreto (doppio click su desktop o long-press su icona borsa su mobile) alla vista tabellare A-Z per aggiungere o rimuovere al volo articoli dalla lista della spesa con semplici checkbox.
- **Selezione Multipla**: Modalità di selezione batch attiva sia su desktop che su smartphone per spostare, copiare o eliminare in blocco articoli tra liste diverse, con protezione automatica dello storico delle liste già completate.

---

### [SHOPPING-006] Ordinamento Intuitivo Unità di Misura Spesa (Canoniche + Alfabetico Comune) (🟢 Completato)

#### 📋 Descrizione
Riorganizzazione dei menu di selezione dell'unità di misura nella spesa: posizionamento in cima delle unità canoniche più utilizzate (`pz`, `kg`, `g`, `l`, `confezione`) separate da un divisore visivo, seguite dall'elenco completo in ordine alfabetico.

---

### [FEAT-002] Gestione Inventario Spesa, Inserimento Prezzi & Lotti (`inventory_batches`) (🟢 Completato)

#### 📋 Descrizione
Introduzione del tracciamento dei lotti di acquisto nella spesa (`inventory_batch`) con supporto a data di acquisto, data di scadenza, prezzo unitario, prezzo totale, sconti/offerte, negozio e quantità residua.

---

### [SEED-001] Pulizia Dati Seed Prodotti (Disaccoppiamento Brand e Catalogo Asettico) (🟢 Completato)

#### 📋 Descrizione
Bonifica del database iniziale di seed: rimozione delle denominazioni di marca inserite impropriamente nel nome del prodotto (es. *"Pasta Barilla"* trasformata in prodotto *"Pasta"* con fornitore/marca associata *"Barilla"*), ripristinando un catalogo neutro e modulare.

---

### [SEED-002] Snapshot & Dump Completo Seeds CSV (🟢 Completato)

#### 📋 Descrizione
Strumento di esportazione integrale dal database dello stato reale di 7 file CSV (inclusa la tabella ponte `shopping_product_brands`), con archiviazione automatica snapshot sul NAS e generazione di archivio ZIP scaricabile.

---

### [BACKUP-001] Backup & Restore Generale Database su NAS Storage (40 tabelle, JSON.GZ) (🟢 Completato)

#### 📋 Descrizione
Modulo completo di sicurezza per il backup compresso (`.json.gz`) dell'intero patrimonio dati dell'applicazione (40 tabelle) memorizzato sul filesystem del NAS, con interfaccia amministrativa protetta (`AdminDatabaseBackupsCard.tsx`), ripristino atomico transazionale e riallineamento delle sequenze PostgreSQL.

---

### [BACKUP-002] Strategia 3-2-1: Backup Automatico Proxmox, Retention FIFO (Max 2 copie) e Replica NAS QNAP (🟢 Completato)

#### 📋 Descrizione
Evoluzione dell'infrastruttura di backup in seguito alla migrazione dell'applicazione su Proxmox:
1. Mappatura volume persistente `./backups:/app/backups` in `docker-compose.proxmox.yml` e creazione preventiva all'avvio.
2. Motore Python esteso con supporto alle sottocartelle (`database`, `daily`, `weekly`), ricerca sicura dei file e retention automatica FIFO limitata rigorosamente alle ultime 2 copie (corrente e precedente).
3. Script di automazione `auto_backup.sh` per esecuzione notturna via cron, con autenticazione remota robusta tramite `sshpass`, superando i limiti del firmware QTS del NAS QNAP e sincronizzazione incrementale speculare per la cartella `uploads/` nella frequenza domenicale.
4. Plancia di ripristino Admin aggiornata con badge visivi dedicati (🗓️ Giornaliero, 📅 Settimanale, 🛡️ Manuale).

---

## 🛠️ 3. Core, Infrastruttura, Brand & Mobile UI

### [CORE-001] Refactoring Globale & Pulizia Architetturale (0 any, 19 domini) (🟢 Completato)

#### 📋 Descrizione
Intervento strutturale di refactoring trasversale su Backend e Frontend: azzeramento completo del debito tecnico, tipizzazione strict a zero `any` in tutto il frontend, collaudo dei 19 domini FastAPI/SQLAlchemy e conformità alle regole architetturali ("Mazzo di Carte", gestione piuma e modularità).

---

### [CORE-002] Refactoring Continuo, Modularità & Cleanup Codice (File <300 righe) (🟢 Completato)

#### 📋 Descrizione
Attività continuativa di scomposizione dei macro-file React (`SeriesDetailModal`, `EpisodeDetailView`, `SeriesReviewTab`, `AdminFeedbackSection`, `useMobileDayLogic`) in componenti visivi snelli (<300 righe) e custom hook dedicati per la separazione tra logica e rendering.

---

### [REBRAND-001] Rebranding App con Nome "Vita" e Nuova Icona Applicazione (🟢 Completato)

#### 📋 Descrizione
Rebranding ufficiale dell'applicazione: cambio del nome in "Vita", aggiornamento del logo con l'identità visiva V-Leaf, aggiornamento di tutte le favicon SVG, manifest PWA, configurazioni Capacitor Android e testi di interfaccia.

---

### [MEDIA-001] Upload Foto Dispositivo, Caching URL, GIF As-Is & WebP (🟢 Completato)

#### 📋 Descrizione
Sistema centralizzato per la gestione dei media visivi dell'applicazione: caricamento da dispositivo o fotocamera, download e caching automatico da link URL web, supporto intatto a GIF animate e conversione automatica WebP a 960px per foto statiche con serving statico montato su `/uploads`.

---

### [CAL-001] Sincronizzazione Timezone Google Calendar (+2h fix) & Preselezione Data (🟢 Completato)

#### 📋 Descrizione
- Risolto lo sfasamento orario di 2 ore nella sincronizzazione con Google Calendar causato dall'errata combinazione di offset UTC con il parametro `timeZone`.
- Pre-selezione automatica del giorno visualizzato corrente durante la creazione di eventi nella DayPage Mobile.

---

### [FEAT-007] Sistema Amicizie & Condivisione Recensioni (Social/Sharing Network) (🟢 Completato)

#### 📋 Descrizione
Sistema di connessione tra utenti con gestione richieste di amicizia, livelli di privacy granulari (Privato, Amici, Pubblico), condivisione di recensioni con medie voti ricalcolate, thread di discussione e menzioni `@username` con autocompletamento in tempo reale.

---

### [FEAT-008] Sistema Segnalazione Errori, Feedback & Bug Report (Telemetria & Admin) (🟢 Completato)

#### 📋 Descrizione
Sistema integrato end-to-end per la segnalazione di anomalie da parte degli utenti con raccolta automatica del contesto tecnico e telemetria (errori API recenti, versione app, route, user agent), upload screenshot e pannello di gestione dedicato per SuperUser in `/admin`.

---

### [FEAT-012] Pagina di Avvio Pinnata / Selezione Landing Page Predefinita (🟢 Completato)

#### 📋 Descrizione
Possibilità per ciascun utente di scegliere nelle Impostazioni quale schermata dell'applicazione visualizzare automaticamente all'avvio (es. Homepage, Agenda Giorno, Spesa, Serie TV).

---

### [OFFLINE-001] Modalità Offline-First & Sincronizzazione Differita (Outbox Sync) (🟢 Completato)

#### 📋 Descrizione
Persistenza locale su IndexedDB (`@tanstack/react-query-persist-client` e `idb-keyval`) e coda Outbox per registrare mutazioni (task, note, spesa) in assenza di rete, con sincronizzazione trasparente al ripristino della connettività.

---

### [UI-001] Selezione Multipla nella Versione Mobile (Spesa e Agenda) (🟢 Completato)

#### 📋 Descrizione
Modalità di selezione multipla con long-press e barra azioni contestuale su smartphone per eseguire operazioni massive su articoli della spesa, impegni di calendario e task.

---

### [TECH-001] Controllo & Ottimizzazione Bundle APK Android (Code-Splitting) (🟢 Completato)

#### 📋 Descrizione
Isolamento dei moduli e componenti desktop dalla build mobile Capacitor (`npm run build:mobile`), con riduzione drastica del bundle iniziale dell'APK e ottimizzazione dei tempi di avvio su smartphone.

---

### [TECH-002] Spostamento Tasto Switch in Impostazioni / Danger Zone (🟢 Completato)

#### 📋 Descrizione
Spostamento dei comandi di commutazione manuale tra modalità Desktop e Mobile dalle aree operative di lavoro alla sezione Danger Zone delle impostazioni, per evitare cambi di vista accidentali.

---

### [TECH-003] Persistenza Volume Uploads su Docker NAS (🟢 Completato)

#### 📋 Descrizione
Mappatura permanente della cartella `/app/uploads` del backend sul volume fisico del server NAS (`/share/CACHEDEV1_DATA/Container/uploads`) per preservare le immagini caricate dagli utenti attraverso gli aggiornamenti dei container Docker.

---

### [TECH-004] Reverse Proxy Nginx, Routing API & Crash AppShellLayout (Docker) (🟢 Completato)

#### 📋 Descrizione
Allineamento delle route del reverse proxy in `nginx.conf` (aggiunte interazioni, social, trackers, feedback) e introduzione di controlli difensivi anti-fallback HTML per prevenire crash nei container Docker di produzione.

---

### [TECH-005] Risoluzione 502 Bad Gateway NAS & Automated Docker Smoke Test (🟢 Completato)

#### 📋 Descrizione
Risolto il crash in avvio del backend FastAPI dovuto a import mancanti nel modulo trackers e integrato uno smoke test automatico in `deploy_build_pc.ps1` per bloccare il rilascio in caso di anomalie di avvio.

---

### [TECH-006] Allineamento Migrazioni Alembic DB Produzione (NAS) & Fix Login 500 (🟢 Completato)

#### 📋 Descrizione
Bonifica delle migrazioni Alembic storiche con clausole difensive `IF NOT EXISTS` e allineamento dello schema PostgreSQL del NAS alla versione HEAD, risolvendo errori 500 in fase di autenticazione.

---

### [TECH-007] Configurazione TMDB Produzione NAS & Fix 500 Ricerca Serie (🟢 Completato)

#### 📋 Descrizione
Configurazione delle variabili d'ambiente per le chiavi API TMDB sul server NAS di produzione, risolvendo l'errore HTTP 500 nella ricerca e consultazione delle serie TV.

---

### [TECH-008] Risoluzione Errore 500 Aggiunta Serie TV & Idempotenza Migrazioni (🟢 Completato)

#### 📋 Descrizione
1. **Risoluzione Errore 500 (`NotNullViolation`)**: Rimozione delle colonne obsolete (`review_visibility`, `rating`, `notes`) dalla tabella `user_series_tracking` tramite la nuova migrazione Alembic `c4d5e6f7a8b9_drop_legacy_columns_from_user_series_tracking.py`, applicata con successo sia su `test-smart` sia su `family-smart` (NAS produzione). La presenza del vincolo `NOT NULL` senza valore di default sulla colonna orfana `review_visibility` bloccava l'inserimento delle nuove serie da parte del frontend (`POST /trackers/series`).
2. **Idempotenza Migrazioni**: Refactoring difensivo della migrazione `b3c4d5e6f7a8_move_viewing_platform_to_episode_logs.py` con ispezione runtime preventiva delle colonne, foreign key e indici per evitare crash `DuplicateColumn` su ambienti parzialmente applicati.

---

### [GENERAL-001] Fix Selezione Orario e Minuti Eventi/Countdown & Unificazione Categorie (🟢 Completato)

#### 📋 Descrizione
1. **Digitazione Minuti Flessibile**: Risolto il blocco nella digitazione dei minuti nei modali Evento e Countdown (Desktop e Mobile): consentito lo spazio vuoto senza ripristino forzato a `:00` e normalizzazione automatica al salvataggio (es. `10:` interpretato come `10:00`).
2. **Promozione Intelligente Categorie**: Implementata la promozione trasparente delle categorie a tipo "Comune" (genre 3) quando una categoria già esistente per i Task viene ricreata/assegnata agli Eventi (o viceversa), azzerando gli errori 400 di duplicato.

---

### [HABITS-001] Recap Mensile: Ripetizioni Multiple & Cadenze Non Giornaliere (🟢 Completato)

#### 📋 Descrizione
1. **Progresso Frazionario Y/X**: Per routine e abitudini con ripetizioni multiple giornaliere (`target > 1`), i completamenti parziali ($0 < Y < X$) vengono mostrati nei quadratini in colore ambra con la frazione visibile (es. `2/3`), mentre i completati ($Y \ge X$) risaltano in verde.
2. **Cadenze Non Giornaliere & Resa Visiva**: Visualizzazione di tutti i giorni del mese, distinguendo con grigio chiaro/tenue i giorni non programmati e con grigio più marcato i giorni attivi ma non completati.
3. **Pulizia Badge**: Rimozione del suffisso `"gg"` dai badge di conteggio completati/attivi (es. `13/18`).

---

### [AUTH-001] Sistemazione Finestre e Messaggi di Errore al Login (🟢 Completato)

#### 📋 Descrizione & Risoluzione
1. **Finestra di Avviso con Countdown di 5 Secondi Garantiti (`AuthErrorAlert.tsx`)**:
   - Risolto il problema per cui i messaggi di errore al login (credenziali errate, password sbagliata, errore di rete) scomparivano prematuramente o istantaneamente.
   - L'avviso rimane visibile a schermo per almeno **5 secondi completi** con una sottile barra di avanzamento temporale animata (countdown da 100% a 0%).
   - **Pausa al Mouseover**: passando sopra con il puntatore del mouse, il timer si interrompe per consentire la lettura con calma e riprende all'uscita.
   - **Pulsante di Chiusura Rapida ("X")**: possibilità di chiudere subito la finestra senza attendere la scadenza dei 5 secondi.
2. **Messaggi Parlanti & Riconoscimento Errori (`authErrorUtils.ts`)**:
   - Traduzione e mappatura in linguaggio amichevole per tutti gli stati HTTP: credenziali errate (401), account bloccato o disattivato (400), errori di connessione al server / Tailscale offline e validazione dati (422).
3. **Protezione Invii Doppi (Double-Submit Guard)**:
   - Blocco di pressioni multiple consecutive di Invio o doppi tap da smartphone per prevenire azzeramenti prematuri dello stato di errore.
   - Sostituzione degli SVG inline con le icone standardizzate `Eye` ed `EyeOff` di Lucide.

---

### [FEAT-014] Notifiche per Nuove Liste nei Gruppi Condivisi (🟢 Completato)

#### 📋 Descrizione & Risoluzione
1. **Generazione Automatica Notifiche nel Backend (`shopping/service.py`)**:
   - Quando un utente crea una nuova lista della spesa all'interno di un gruppo condiviso (`group_id` valorizzato), il backend genera in automatico una notifica permanente di tipo `SHOPPING_GROUP_NEW_LIST` per ciascuno dei membri attivi del gruppo e per l'owner, escludendo l'autore che l'ha creata.
   - Testo notifica: `"{username} ha creato una nuova lista '{nome_lista}' nel gruppo '{nome_gruppo}'."` con salvataggio del riferimento `reference_id = list.id`.
2. **Idratazione & Dati di Contesto (`notifications/service.py`)**:
   - Popolamento del titolo contestuale `context_title` con il nome della lista creata.
3. **UI Desktop & Mobile (`NotificationsTab.tsx`)**:
   - Visualizzazione nell'Inbox con badge dedicato in maiuscolo: `NUOVA LISTA SPESA`.
4. **Navigazione Diretta al Tap (`useNotificationsInbox.ts`)**:
   - Al tocco o click della notifica, la notifica viene marcata come letta e l'applicazione naviga direttamente a `/shopping?listId=<ID>`, aprendo e selezionando all'istante la nuova lista creata nel gruppo.

---

### [TECH-009] Upload Automatico APK su Google Drive & Archiviazione Vecchie Versioni (🟢 Completato)

#### 📋 Descrizione & Risoluzione
1. **Script di Upload Dedicato (`scripts/upload_to_drive.py`)**:
   - Integrazione completa con le Google Drive API v3 ufficiali tramite client Python (`google-api-python-client`, `google-auth-oauthlib`).
   - Autenticazione OAuth 2.0 Desktop con memorizzazione permanente del `token.json` e rinnovo trasparente in background.
   - Feedback in tempo reale nel terminale con percentuale di caricamento e chunking ottimizzato a 2MB.
2. **Archiviazione Automatica Versioni Precedenti (`old versions/`)**:
   - Rilevamento o creazione automatica della sottocartella `old versions` all'interno della cartella condivisa di Google Drive.
   - Prima del caricamento, tutti i file APK o versioni precedenti presenti nella radice vengono spostati istantaneamente nella cartella `old versions/` tramite chiamata API `files().update` (spostamento atomico di genitori senza re-upload).
3. **Upload Esclusivo Versione Numerata**:
   - Caricamento esclusivo del file APK con versione semantica nel nome (es. `vita-v15.1.5.apk`), mantenendo la cartella di Drive pulita ed eliminando file generici ridondanti (`vita.apk`).
4. **Integrazione nei File di Build & Sicurezza**:
   - Invocazione automatica alla fine di `build_all.ps1` e `build_apk.ps1`.
   - Aggiornamento di `.gitignore` per escludere `credentials.json` e `token.json`.
   - Redazione guida operativa in `docs/GOOGLE_DRIVE_SETUP.md`.

---

### [TRACKERS-021] Modalità Inserimento Storico Serie TV (🟢 Completato)

#### 📋 Descrizione & Risoluzione
1. **Problema Risolto & Casi d'Uso**:
   - In precedenza, segnare episodi o stagioni di serie TV già viste in passato (es. anni o mesi prima) applicava il timestamp della data odierna (`watched_at = now()`), alterando e gonfiando falsamente i record di Binge Watching (episodi massimi visti in un giorno), i trend temporali e le abitudini di visione settimanali/mensili.
   - Con la nuova **Modalità Inserimento Storico**, l'utente può attivare un'apposita modalità che permette di spuntare singoli episodi, intere stagioni o la serie completa registrandoli come visti nel passato senza timestamp (`watched_at = null`).
   - Gli episodi contano comunque al 100% per il progresso di completamento serie, per le ore totali viste e per lo stato visto, ma vengono ignorati nei calcoli di Binge Watching, trend orari e timeline del Diario.
2. **Architettura Database & Backend**:
   - Migrazione Alembic difensiva ed idempotente `d5e6f7a8b9c0_make_watched_at_nullable_in_tv_user_episode_logs.py`: colonna `watched_at` resa `nullable=True` nella tabella `tv_user_episode_logs`. Applicata sia su database di test che di produzione NAS.
   - Aggiornamento repository, service e router con parametro query `is_historic: bool = False` su `POST /episodes/{episode_id}/watched` e `POST /series/{tmdb_id}/watched-all`.
   - Ordinamento SQL dei log integrato con `.nullslast()` per preservare la priorità cronologica dei log datati.
3. **UI/UX Desktop (Web)**:
   - Vicino alla chiusura 'X' dell'intestazione modale (`SeriesDetailHeader.tsx`), introdotto un pulsante rotondo con effetto glass a 3 puntini verticali (`MoreVertical`, `backdrop-blur-md bg-black/30 border border-white/10`).
   - Il menu a comparsa racchiude l'opzione "Modalità Inserimento Storico" e l'azione "Abbandona / Riprendi Serie", con corretto z-index sopra banner e liste.
   - Corretta la profondità dello stacking context (`z-20` sul contenitore contenuti) garantendo che la locandina con margine negativo `-mt-32` non venga tagliata dallo sfondo scuro della testata.
   - Quando la modalità è attiva, in cima al tab Stagioni compare un banner persistente color ambra con spiegazione chiara e pulsante "Fine" per disattivarla rapidamente.
4. **UI/UX Mobile**:
   - Aggiunta dell'azione "Modalità Inserimento Storico" con icona `History` all'interno del modale opzioni serie (`MobileSeriesOptionsModal.tsx`), con stile unificato grigio neutro coerente con gli altri pulsanti.
   - Quando attiva, in cima a `MobileSeriesSeasonsTab.tsx` compare il banner ambra informativo con tasto "Fine".
   - **Integrazione Tasto Indietro Hardware (`useBackHandler`)**: la pressione del tasto Indietro dello smartphone chiude prima lo stato di modalità storico senza chiudere il modale di dettaglio serie.
   - Aggiornamento liste recensioni e diario per gestire con eleganza le date storiche non definite (`Visto nel passato`).
5. **Form Recensioni & Aggiornamento Ottimistico (0ms)**:
   - In tutti i form recensione episodi e serie (web e mobile), aggiunto pulsante "X" per cancellare la data e salvare visioni senza datazione, con etichetta "Senza data".
   - Aggiornamento ottimistico immediato a 0ms (`toggleEpisodeWatchedMutation`) con creazione istantanea del log recensione in memoria senza attendere la latenza di rete del server.

---

### [TRACKERS-022] Calendario Visioni Serie TV (Web & Mobile) & Compensazione Scroll Storico Diario Mobile (🟢 Completato)

#### 📋 Descrizione & Risoluzione
1. **Compensazione Scroll Storico Diario Mobile (0ms Shift)**:
   - Risolto il difetto visivo in cui, segnando un episodio come visto nella homepage mobile delle Serie TV, la card compariva in alto nello storico spingendo verso il basso la sezione *"I prossimi da guardare"*.
   - Ripristinato lo storico in posizione superiore prima dell'ancora.
   - Implementato un algoritmo di compensazione pre-paint in `useLayoutEffect` con `overflowAnchor: 'none'`: calcolando la variazione esatta di altezza (`diff = anchorRef.offsetTop - previousOffsetTop`), il contenitore compensa istantaneamente la coordinata di scroll (`scrollContainer.scrollTop += diff`), ancorando visivamente *"I prossimi da guardare"* al pixel senza scatti né spostamenti visibili.
2. **Calendario Visioni nelle Statistiche Serie TV (Web & Mobile)**:
   - Sviluppato l'hook centralizzato `useSeriesWatchCalendar.ts` che raggruppa in memoria (RAM) tutte le puntate viste per data (`YYYY-MM-DD`), gestisce il mese visualizzato, la navigazione e calcola le metriche mensili.
   - Componente riutilizzabile `DayCellPostersGrid.tsx` che supporta la suddivisione dinamica della cella fino a 4 serie:
     - 1 serie: locandina a schermo intero.
     - 2 serie: suddivisione a metà (2 colonne 50%/50%).
     - 3 serie: 3 spicchi (colonna sinistra intera + 2 card sovrapposte a destra).
     - 4+ serie: 4 quadranti 2x2 (con badge `+N` se superiori a 4).
3. **Esperienza Web Desktop (`SeriesCalendarStatsView.tsx`)**:
   - Nuova scheda tab "CALENDARIO" integrata in `SeriesStatsModal.tsx`.
   - Header laterale in stile `CalendarHeader` / `CalendarColumn` dell'Agenda (`[ < ] Mese Anno [ > ]`) con supporto `DatePicker`.
   - Griglia mensile compatta (`auto-rows-fr h-full flex-1 min-h-0`), priva di scrollbar verticali e con perfetto adattamento al contenitore senza sovrapposizione tra giorni.
   - Modale pop-up di dettaglio giorno con elenco serie, stagioni, episodi e orari di visione.
4. **Esperienza Mobile (`MobileSeriesStatsCalendarModal.tsx`)**:
   - Accesso rapido tramite icona Calendario nell'header delle statistiche Serie TV (`MobileSeriesStatsModal.tsx`).
   - Modale a schermo intero sovrapposto alle statistiche con pulsante di chiusura rapida "X" e gestione tasto fisico Indietro (`useBackHandler`).
   - Header compatto in stile Agenda (`MobileAgendaPeriodHeader`) con indicatore mese/anno e icona di ripristino `UndoIcon` ("Oggi") attiva solo se si naviga fuori dal mese corrente.
   - Navigazione mensile fluida tramite gesture di swipe verticale touch (swipe verso l'alto per il mese successivo, verso il basso per il mese precedente).
   - Bottom Sheet touch-friendly al tap su qualsiasi giorno con visioni registrate.

---

## 🎬 4. Media & Trackers (Film & Saghe)

### [FEAT-004 (Film) / MOVIES-001..006] Modulo Film Completo (Web & Mobile) (🟢 Completato)

#### 📋 Descrizione & Obiettivo
Estensione completa del dominio Trackers ai **Film** (`/trackers/film`), duplicando e adattando l'architettura delle Serie TV sia per la versione Web Desktop che Mobile, rispettando i principi di *Frontend-First ("Mazzo di Carte")*, *Aggiornamento Ottimistico a 0ms*, *Nessun dato mock* e *Modali Centrali Mobile*.

1. **Modulo 1: Database & Backend TMDB Movies (`MOVIES-001`)**:
   - Modelli SQLAlchemy dedicati:
     - `TMDBMovie`: catalogazione con `runtime` (minuti effettivi), `release_date`, `italy_release_date` (data di uscita ufficiale italiana theatrical/digital da TMDB release dates), `collection_id` e `collection_name` (saghe), `genres`, `vote_average`.
     - `UserMovieTracking`: tracciamento utente a due soli stati (`to_watch` / `watched`), custom poster/backdrop, flag rewatch.
     - `UserMovieLog`: storico visioni e diario (`rating`, `notes`, `viewing_platform_id`, `watched_at`, `review_visibility`).
     - `MovieQuote`: citazioni dei film collegate a `tmdb_movies`.
     - `MediaListItem`: estensione a liste miste universali con supporto `movie_tmdb_id` (FK `tmdb_movies.tmdb_id`) e `media_type` (`tv` | `movie`).
   - Migrazione Alembic difensiva `e1f2a3b4c5d6_add_movie_tracker_domain_and_extend_media_lists.py` applicata con successo sia su DB test che sul NAS di produzione (`family-smart` su `192.168.11.20`).
   - Servizio, repository e router con 21 endpoint REST sotto `/trackers/movies`: ricerca TMDB, discover, anteprima, extras con saghe, CRUD libreria, recensioni, statistiche e prossime uscite con finestra di 14 giorni.

2. **Modulo 2: Tipi TypeScript & Custom Hooks (`MOVIES-002`)**:
   - Definizione rigorosa di tutte le interfacce in `frontend/src/types/movies.ts` con **zero `any`**.
   - Custom hooks di query (`useMovieQueries.ts`) e mutazioni ottimistiche (`useMovieMutations.ts`) con aggiornamento istantaneo a 0ms della cache in RAM (`onMutate`), rollback sicuro (`onError`) e invalidazione silenziosa (`onSettled`).
   - Hook architetturali dedicati: `useMoviePageLogic.ts` (orchestratore stato), `useFilteredMovies.ts` (filtri e ordinamenti in RAM), `useMovieFilterOptions.ts` (estrazione dinamica saghe, generi e piattaforme presenti in libreria), `useMovieUrlParams.ts` (deep-linking) e `useMovieWatchCalendar.ts` (calendario mensile visioni).

3. **Modulo 3: Schermata Desktop Film (`MoviePage.tsx`) (`MOVIES-003`)**:
   - Header con progress bar e cerchio per l'obiettivo annuale film (`tracker_type = 'movies'`) e tasto per la scelta casuale del film.
   - 3 Glass Cards superiori: *Ultima aggiunta in lista*, *Ultimo visto/completato*, *Prossimo da vedere / In evidenza*.
   - Catalogo libreria a 2 stati (*"In lista"* / *"Guardati"*) con griglia locandine, badge voto e azioni rapide.
   - Filtri avanzati desktop (`MovieFilterModal.tsx`) con saghe, genere, anno, voto minimo, piattaforma streaming e pannello laterale liste miste.
   - Sidebar laterale con widget citazioni film espandibile e widget uscite (con badge permanente 14 giorni per i film al cinema/recenti).

4. **Modulo 4: Modale Dettaglio Film (`MovieDetailModal.tsx`) (`MOVIES-004`)**:
   - Header con backdrop, runtime effettivo, data di uscita italiana, regista e pulsanti drawer.
   - Sidebar con locandina, toggle visto rapido, contatore rewatch e generi.
   - **Tab "Saga / Collezione" (`MovieSagaTab.tsx`)**: visualizzazione cronologica di tutti i capitoli della saga con stato di visione e pulsante rapido di aggiunta alla libreria.
   - Tab Recensione & Diario: stelle voto, selezione piattaforma di visione associata alla recensione, data, note, citazioni e commenti.
   - Drawers laterali per le recensioni degli amici e per le liste miste condivise (`MediaListManagerModal.tsx` reso universale).

5. **Modulo 5: Modale Statistiche Film (`MovieStatsModal.tsx`) (`MOVIES-005`)**:
   - Metriche calcolate sul `runtime` effettivo in minuti convertito in giorni, ore e minuti.
   - Forecast completamento watchlist, Binge record (record film visti in un singolo giorno), percentuale di completamento.
   - Statistiche 30 e 365 giorni, grafici distribuzione voti (senza slider stagioni), abitudini per giorno della settimana e fascia oraria, top rewatch. Rimozione categorica del cimitero.
   - Scheda Calendario mensile con locandine dei film visti (suddivisione fino a 4 per giorno) e dettaglio giorno.

6. **Modulo 6: Schermata Mobile Film (`MobileMovieView.tsx`) & Routing (`MOVIES-006`)**:
   - Vista a 3 slide swipe touch (`0`: Uscite & Al Cinema, `1`: Watchlist & Diario, `2`: Dashboard & Statistiche) con indicatori a pallini (`MobileTVPaginationDots`).
   - Modali centrali a finestra touch-friendly con backdrop scuro (`MobileModalSelect`), conformi alla Regola d'Oro Mobile UI.
   - Rotte attive `/trackers/film` su Desktop e Mobile con switcher header unificato (`MobileHeaderTrackerSwitcher`).

---

### [FEAT-015] Gestione Saghe di Film (TMDB Collections) (🟢 Completato)
- Catalogazione automatica della saga (`belongs_to_collection`) all'importazione o ricerca di qualsiasi film su TMDB.
- Scheda interattiva dedicata all'interno del modale dettaglio con timeline cronologica di tutti i capitoli, visualizzazione dello stato di possesso e visione, e aggiunta istantanea in un click dei capitoli mancanti.
- Filtro rapido nella libreria film desktop e mobile per visualizzare all'istante tutti i titoli appartenenti a una specifica saga posseduta.