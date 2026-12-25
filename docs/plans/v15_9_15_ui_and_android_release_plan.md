# Piano `v15.9.15` — Miglioramenti Grafici Trackers & Passaggio APK Android a `release` (`INFRA-008`)

> **Commit di partenza verificato su `main`**: `22f0472d` (*dopo il tag `v15.9.14`*, `git status` pulito).  
> **Consegna prevista**: **2 commit separati** su `main` (**Commit 1 = Blocco A Grafica**, **Commit 2 = Blocco B Android `INFRA-008` + Backlog**). Nessuna build di pubblicazione senza esplicito ok dell'utente.

---

## BLOCCO A — Grafica (Commit 1)

### A.1 Episodi precedenti a scorrimento verso l'alto (senza salti e senza pulsante `"Mostra altri 50..."`)
- **Dove compare oggi**: verificata l'intera codebase — il pulsante `"Mostra altri 50 episodi precedenti"` esiste **esclusivamente** nel Diario Serie TV Mobile ([`MobileTVSeriesDiarySlide.tsx`](file:///c:/Users/Fabrizio/Desktop/app/smart/v14/frontend/src/mobile/components/trackers/series/MobileTVSeriesDiarySlide.tsx#L182-L204) + [`useMobileTVDiaryLogic.ts`](file:///c:/Users/Fabrizio/Desktop/app/smart/v14/frontend/src/mobile/components/trackers/series/diary/hooks/useMobileTVDiaryLogic.ts#L194-L198); su Desktop non esiste). Nel Diario Mobile lo storico è in alto (dal più vecchio al più recente) sopra l'ancora `"I prossimi da guardare"`, quindi l'utente risale nel passato scorrendo **verso l'alto (`scrollTop → 0`)**.
- **Componenti e pattern esistenti riutilizzati** (da *"Prossime uscite"*, [`MobileTVEpisodesTimeline.tsx`](file:///c:/Users/Fabrizio/Desktop/app/smart/v14/frontend/src/mobile/components/trackers/series/MobileTVEpisodesTimeline.tsx#L96-L108) e [`useMobileTVEpisodesTimeline.ts`](file:///c:/Users/Fabrizio/Desktop/app/smart/v14/frontend/src/mobile/hooks/useMobileTVEpisodesTimeline.ts#L45-L180)):
  1. **Indicatore di caricamento in cima**: riuso diretto di [`TimelineLoadingCard`](file:///c:/Users/Fabrizio/Desktop/app/smart/v14/frontend/src/mobile/components/trackers/series/TimelineLoadingCard.tsx) (`LoadingIcon` + *"Caricamento in corso..."*).
  2. **Avviso fine elenco in cima**: stessa fascia discreta di `MobileTVEpisodesTimeline.tsx:100-104` (*"Hai raggiunto l'inizio delle puntate viste"*) quando `!hasOlderHistory && watchedHistory.length > 0`.
  3. **Guardie anti-catena, auto-riempimento schermo e richiesta singola**: stessi ref sincroni di `useMobileTVEpisodesTimeline.ts` (`isInitialAlignDone`, `isProgrammaticScrollRef`, `userHasScrolledManuallyRef` + lock sincrono `isFetchingOlderRef`):
     - **Zero caricamenti a catena all'apertura** quando la lista è già scorrevole: il trigger su `onScroll` (`scrollTop <= 60`) è attivo solo dopo `isInitialAlignDone` e uno scroll manuale reale dell'utente;
     - **Eccezione esplicita lista più corta dello schermo**: se, una volta allineata la vista, il contenuto caricato **non riempie l'altezza dello schermo** (`scrollHeight <= clientHeight + 2`) e quindi `onScroll` non potrebbe mai scattare, e solo in quel caso, carica autonomamente **una pagina alla volta** finché la lista diventa scorrevole oppure `hasOlderHistory` diventa `false` (o si verifica un errore);
     - **Una sola richiesta alla volta** (`!isFetchingOlderHistory && !isFetchingOlderRef.current`);
     - **Stop automatico a fine elenco** (`hasOlderHistory === false`);
     - **Errore con `"Riprova"`**: se `isFetchOlderHistoryError` è `true`, lo scroll automatico e l'auto-riempimento si fermano e in cima compare il box ambra compatto con pulsante **`"Riprova"`** che richiama `handleLoadOlderHistory()`.
  4. **Zero salti di scroll (`0px`) anche su scorrimento veloce per inerzia (momentum scroll)**: estensione del `useLayoutEffect` pre-paint già presente in `MobileTVSeriesDiarySlide.tsx:93-105` (`overflowAnchor: 'none'` + compensazione sincrona `scrollTop += newScrollHeight - prevScrollHeight` prima del paint del browser, protetta da `isProgrammaticScrollRef`) anche sul mount/unmount di `TimelineLoadingCard` e del banner fine/errore, testata sia in scorrimento lento che veloce per inerzia (e inserita nella checklist di prova reale sul telefono).

---

### A.2 Calendario Serie TV — Freccetta apertura episodi raggruppati
- **Dove compare oggi**: [`CalendarDayWatchList.tsx`](file:///c:/Users/Fabrizio/Desktop/app/smart/v14/frontend/src/components/trackers/shared/stats/CalendarDayWatchList.tsx#L171-L178) (unico componente condiviso tra Desktop `CalendarDayDetailModal` e Mobile `MobileTrackerStatsCalendarModal`), che oggi usa il carattere testuale `▾`.
- **Componente e animazione esistenti riutilizzati**:
  - Icona **`ChevronDown` di `lucide-react`** con rotazione fluida `w-4 h-4 transition-transform duration-200 shrink-0 ${isExpanded ? 'rotate-180 text-blue-600' : 'text-slate-400'}` (standard già usato negli accordion stagioni Serie TV in [`MobileSeriesSeasonsTab.tsx`](file:///c:/Users/Fabrizio/Desktop/app/smart/v14/frontend/src/mobile/components/trackers/series/MobileSeriesSeasonsTab.tsx#L176-L179), [`MonthReviewHabitsRecap.tsx`](file:///c:/Users/Fabrizio/Desktop/app/smart/v14/frontend/src/components/reviews/month/MonthReviewHabitsRecap.tsx#L105-L109) e [`MobileMediaTagSection.tsx`](file:///c:/Users/Fabrizio/Desktop/app/smart/v14/frontend/src/mobile/components/trackers/shared/reviews/MobileMediaTagSection.tsx#L66-L70)).
  - Animazione morbida **`animate-fadeIn`** ([`index.css`](file:///c:/Users/Fabrizio/Desktop/app/smart/v14/frontend/src/index.css#L67-L80)) sull'elenco episodi espanso `{isExpanded && <div data-testid="calendar-day-group-episodes" ...>}`, mantenendo il rendering condizionale verificato da `calendarDayGrouping.test.tsx`.

---

### A.3 Home Film su Mobile — Scrollbar grigia visibile solo durante lo scorrimento + Audit altre pagine
- **Causa su Home Film mobile**: [`MobileMovieUpcomingSlide.tsx`](file:///c:/Users/Fabrizio/Desktop/app/smart/v14/frontend/src/mobile/components/trackers/movies/MobileMovieUpcomingSlide.tsx#L137) e [`MobileMovieStreamingFallbackView.tsx`](file:///c:/Users/Fabrizio/Desktop/app/smart/v14/frontend/src/mobile/components/trackers/movies/MobileMovieStreamingFallbackView.tsx#L95) usano `.custom-scrollbar` ([`index.css`](file:///c:/Users/Fabrizio/Desktop/app/smart/v14/frontend/src/index.css#L5-L23)), nata per la sidebar scura Desktop (`#374151` fisso sempre visibile).
- **Soluzione esistente riutilizzata**: hook **`useFadeScrollbar`** ([`useFadeScrollbar.ts`](file:///c:/Users/Fabrizio/Desktop/app/smart/v14/frontend/src/hooks/ui/useFadeScrollbar.ts)) + classe CSS **`.fade-scrollbar`** ([`index.css`](file:///c:/Users/Fabrizio/Desktop/app/smart/v14/frontend/src/index.css#L35-L64): `4px`, trasparente a riposo, grigia morbida `rgba(156, 163, 175, 0.6)` solo durante lo scorrimento con dissolvenza morbida), già usata nella Home Serie TV Mobile ([`MobileTVEpisodesTimeline.tsx`](file:///c:/Users/Fabrizio/Desktop/app/smart/v14/frontend/src/mobile/components/trackers/series/MobileTVEpisodesTimeline.tsx#L93-L95)) e nei modali di ricerca/filtri mobile.
- **Segnalazione audit altre pagine Mobile con lo stesso problema (`custom-scrollbar` sempre visibile)**:
  - *Contenitori globali mobile*: `MobileAppShell.tsx:82`, `MobileBaseModal.tsx:111`, `MobileDrawerNavLinks.tsx:59`;
  - *Modali Film / Recensioni mobile*: `MobileCinemaProvinceModal`, `MobileCinemaScheduleModal`, `MobileMovieShowtimesModal`, `MobileUserStreamingProvidersModal`, `MobileMovieReviewForm/Tab`, `MobileSeriesReviewForm/Tab`, `MobileEpisodeReviewForm`, `MobileBookReviewForm/Tab`, `MobileReviewDetailView`;
  - *Agenda, Note, Notifiche, Shopping & Time Capsule mobile*: `MobileHomeEventsCompact/Expanded`, `MobileHomeTasksExpanded`, `MobileDailyBriefingModal`, `MobileDayTrackerSection`, `MobileDayEvents/TasksExpanded`, `MobileYearResolutionsColumn`, popup Mese/Bingo/Review, `MobileNotesBottomSheet`, `MobileNotificationsSheet`, `MobileTimeCapsuleView/Drawer`, `MobileWeatherCityModal` e 6 sotto-modali Shopping (`MobileShoppingOmniSearch`, `MobileQuickCatalogBrandModal`, ecc.).
  - **Decisione approvata**: applicare `useFadeScrollbar` / `.fade-scrollbar` a **TUTTI i contenitori mobile emersi dall'audit** (partendo dai componenti condivisi `MobileAppShell` e `MobileBaseModal`, evitando doppie scrollbar nelle aree annidate, mantenendo intatti Desktop, caricamento automatico liste, drag/chiusura bottom-sheet/modali e ripristino posizione di scroll, con elenco completo delle pagine mobile toccate nella consegna del Blocco A).

---

### A.4 Calendario delle Statistiche (Film e Serie TV, Mobile e Desktop) — Loader e `"Riprova"` in sovraimpressione senza spostare il layout
- **File coinvolti**: [`MediaStatsCalendarGrid.tsx`](file:///c:/Users/Fabrizio/Desktop/app/smart/v14/frontend/src/components/trackers/shared/stats/MediaStatsCalendarGrid.tsx), [`SeriesCalendarStatsView.tsx`](file:///c:/Users/Fabrizio/Desktop/app/smart/v14/frontend/src/components/trackers/series/stats/SeriesCalendarStatsView.tsx), [`MovieCalendarStatsView.tsx`](file:///c:/Users/Fabrizio/Desktop/app/smart/v14/frontend/src/components/trackers/movies/stats/MovieCalendarStatsView.tsx) e [`MobileTrackerStatsCalendarModal.tsx`](file:///c:/Users/Fabrizio/Desktop/app/smart/v14/frontend/src/mobile/components/trackers/shared/stats/MobileTrackerStatsCalendarModal.tsx).
- **Componenti esistenti riutilizzati**:
  - **Overlay centrato su contenitore `relative`** già usato in [`UpcomingMovieCalendarWidget.tsx`](file:///c:/Users/Fabrizio/Desktop/app/smart/v14/frontend/src/components/trackers/movies/UpcomingMovieCalendarWidget.tsx#L201-L207) (`absolute inset-0 bg-white/45 backdrop-blur-[1px] flex items-center justify-center rounded-2xl z-20`);
  - **Solo cerchio rotante senza testo** già usato in [`BaseModal.tsx`](file:///c:/Users/Fabrizio/Desktop/app/smart/v14/frontend/src/components/modals/BaseModal.tsx#L117-L120) / [`MobileBaseModal.tsx`](file:///c:/Users/Fabrizio/Desktop/app/smart/v14/frontend/src/mobile/components/modals/MobileBaseModal.tsx#L124-L127) (`<div className="bg-white/95 p-3 rounded-full shadow-md border border-slate-100"><LoadingIcon className="w-7 h-7 text-blue-600 animate-spin" /></div>`).
  - **Overlay confinato alla sola griglia dei giorni**: l'overlay copre **esclusivamente la griglia dei giorni**; le frecce di cambio mese e il pulsante di chiusura della finestra restano sempre cliccabili sia durante il caricamento sia con `"Riprova"` visibile, e cambiando mese rapidamente resta sempre a schermo il mese selezionato (grazie alla query key per `(year, month)` + cancellazione `AbortSignal`).
  - Anche l'eventuale stato `hasLoadIssue` con pulsante **`"Riprova"`** (`useWatchCalendarLoadGuard`) viene mostrato **nello stesso overlay centrato sopra la griglia** (rimuovendo i blocchi `mb-2` / `shrink-0` sopra il calendario), e nell'header i badge numerici vengono mostrati solo a caricamento completato (`!isLoading && !hasLoadIssue`): **zero spostamenti di layout (`0px`)**, **mai falsi `"0"`** e `"Riprova"` sempre funzionante.

---

### A.5 Ricerca Desktop Serie TV e Film — Chip Attori/Registi dentro il campo + rimozione riquadro giallo
- **File coinvolti**: [`PeopleAutocompleteInput.tsx`](file:///c:/Users/Fabrizio/Desktop/app/smart/v14/frontend/src/components/trackers/shared/PeopleAutocompleteInput.tsx), [`SeriesFilterModal.tsx`](file:///c:/Users/Fabrizio/Desktop/app/smart/v14/frontend/src/components/trackers/series/SeriesFilterModal.tsx) e [`MovieFilterModal.tsx`](file:///c:/Users/Fabrizio/Desktop/app/smart/v14/frontend/src/components/trackers/movies/MovieFilterModal.tsx).
- **Componenti e stili esistenti riutilizzati**:
  - **Altezza fissa a riga singola (`h-[38px]`)** identica a [`ArchiveFilterSearchInput.tsx`](file:///c:/Users/Fabrizio/Desktop/app/smart/v14/frontend/src/components/archive/ArchiveFilterSearchInput.tsx#L32);
  - **Striscia interna scorrevole in orizzontale** riutilizzando il pattern di [`HorizontalTagStrip.tsx`](file:///c:/Users/Fabrizio/Desktop/app/smart/v14/frontend/src/components/shared/form/HorizontalTagStrip.tsx#L61-L78) (`overflow-x-auto no-scrollbar whitespace-nowrap` + traduzione rotellina mouse `onWheel` + auto-scroll a destra all'aggiunta);
  - **Etichette pill blu con `X`** già presenti in `PeopleAutocompleteInput.tsx:272-286` (e [`DesktopTrackerReviewTagBar.tsx`](file:///c:/Users/Fabrizio/Desktop/app/smart/v14/frontend/src/components/trackers/shared/reviews/DesktopTrackerReviewTagBar.tsx#L177-L190)) spostate **dentro** il campo una dopo l'altra, seguite dall'`<input>` inline per continuare a scrivere;
  - **`Backspace` a testo vuoto** rimuove l'ultima etichetta confermata;
  - **Menu suggerimenti esterno a `overflow-x-auto`**: il dropdown dei suggerimenti TMDB/locali resta figlio del wrapper `relative` esterno (fuori dalla striscia con `overflow-x-auto`), così non viene mai tagliato; verificati navigazione da tastiera (`ArrowUp`, `ArrowDown`, `Enter`, `Escape`) e nominativi molto lunghi;
  - **Eliminazione completa** del riquadro giallo *"Filtra la tua libreria locale. Attiva Cerca in tutto TMDB..."* (`PeopleAutocompleteInput.tsx:290-295` e prop `showLocalHint`).

---

## BLOCCO B — App Android `release` & `INFRA-008` (Commit 2)

### B.1 Passaggio da `assembleDebug` a `assembleRelease` (aggiornamento in-place sopra `v15.9.13.2`)
- In [`build_apk.ps1`](file:///c:/Users/Fabrizio/Desktop/app/smart/v14/build_apk.ps1), [`build_all.ps1`](file:///c:/Users/Fabrizio/Desktop/app/smart/v14/build_all.ps1) e [`frontend/Dockerfile.apk-builder`](file:///c:/Users/Fabrizio/Desktop/app/smart/v14/frontend/Dockerfile.apk-builder): sostituzione di `./gradlew assembleDebug` (`apk/debug/app-debug.apk`) con **`./gradlew assembleRelease`** (`apk/release/app-release.apk`), mantenendo invariati `applicationId` (`"com.smartagenda.app"`), `smartagenda.keystore` e `minifyEnabled false`.
- **`versionCode` strettamente crescente (`> versionCode` di `v15.9.13.2` = `15`)**: lettura e report dei `versionCode` reali da entrambi gli APK (`vita-v15.9.13.2.apk` = `15` vs nuovo APK `v15.9.15` = `16` tramite `aapt2 dump badging`), sostituendo nel calcolo PowerShell il solo numero Major (`15`) con il contatore monotono `apkVersionCode` in `frontend/public/version.json` incrociato via `aapt2` con tutti gli APK in `apk/`: incremento automatico `+1` a ogni APK pubblicato e blocco immediato (`exit 1`) se il nuovo `versionCode` non è strettamente maggiore del precedente.
- **Rollback d'emergenza APK (`versionCode` monotono)**: documentazione in [`docs/VERSIONING_GUIDE.md`](file:///c:/Users/Fabrizio/Desktop/app/smart/v14/docs/VERSIONING_GUIDE.md) della procedura di rollback APK senza disinstallare (`.\build_apk.ps1 -VersionCode <attuale+1>`).
- **Verifica certificato identico con `apksigner` & prova emulatore/telefono**: `apksigner verify --print-certs` su `apk\vita-v15.9.13.2.apk` vs nuovo APK `release`; verifica disponibilità emulatore Android locale (se presente: installazione `v15.9.13.2` → update `release` in-place con verifica persistenza dati locali; se assente su PC: dichiarazione esplicita e checklist per la prova su telefono).

### B.2 `keystore.properties` montato `:ro` fuori dall'immagine Docker, errore chiaro se mancante e pulizia `scan_secrets.py`
- Creazione del modello [`frontend/android/keystore.properties.example`](file:///c:/Users/Fabrizio/Desktop/app/smart/v14/frontend/android/keystore.properties.example) (valori finti) e istruzioni per creare sul PC `frontend/android/keystore.properties` senza mai stampare password.
- **Come li legge Gradle se sono in `.dockerignore` (`COPY . .` non li copia nell'immagine)**: `*.keystore` e `keystore.properties` vengono esclusi da `frontend/.dockerignore` (con verifica `docker history` / ispezione layer che **non restino in nessun layer** di `apk-builder`) e vengono **montati in sola lettura a runtime** dentro `docker run` (`-v ".../keystore.properties:/app/android/keystore.properties:ro"` e `-v ".../smartagenda.keystore:/app/android/app/smartagenda.keystore:ro"`).
- In [`frontend/android/app/build.gradle`](file:///c:/Users/Fabrizio/Desktop/app/smart/v14/frontend/android/app/build.gradle) e negli script PowerShell: se `keystore.properties` o `smartagenda.keystore` mancano, la build si ferma subito con un messaggio chiaro in italiano.
- Rimozione completa di `LEGACY_TRACKED_ALLOWLIST` (`build.gradle` e `smartagenda.keystore`) e dell'eccezione `backups/` da [`scripts/scan_secrets.py`](file:///c:/Users/Fabrizio/Desktop/app/smart/v14/scripts/scan_secrets.py) + aggiornamento di [`backend/tests/test_secret_scanner.py`](file:///c:/Users/Fabrizio/Desktop/app/smart/v14/backend/tests/test_secret_scanner.py).

### B.3 Verifica differenze reali tra `debug` e `release` (tutto già compatibile)
Dall'ispezione di `AndroidManifest.xml`, `capacitor.config.ts`, `@capacitor/android` v8.5.0 e dei plugin nativi Java/Go:
1. **Traffico HTTP verso `http://127.0.0.1:8088` e `tsnetproxy`**: non esistono `src/debug/` o `src/release/` separati; `src/main/AndroidManifest.xml:10` ha `android:usesCleartextTraffic="true"` e `capacitor.config.ts` ha `server.androidScheme: 'http'`, `cleartext: true` e `android.allowMixedContent: true` → **funziona identico in `release`**, nessun blocco cleartext o mixed-content; `TailscalePlugin.java` e `tsnetproxy.go` non hanno alcun ramo `BuildConfig.DEBUG`.
2. **Notifiche Push (FCM)**: `google-services.json` è applicato a tutti i `buildTypes` in `app/build.gradle:59-66` → invariato in `release`.
3. **Google Calendar OAuth nativo**: Play Services valida `(applicationId, SHA-1 certificato)`. Poiché `smartagenda.keystore` è lo stesso identico usato finora in `debug`, l'**SHA-1 non cambia** → Google Sign-In funziona subito senza modifiche su Google Cloud Console.
4. **Download aggiornamenti (`AppUpdateModal`)**: apre `driveUrl` tramite `@capacitor/browser` e scarica `vita-v15.9.15.apk` → invariato.
5. **Uniche differenze effettive in `release`**: `android:debuggable="false"` (chiude l'ispezione remota `chrome://inspect` della WebView e silenzia i log interni di debug di Capacitor) + esecuzione automatica del task Gradle `lintVitalRelease` in fase di compilazione (che verificheremo con build reale di test). `minifyEnabled` resta `false`.

### B.4 Chiusura `INFRA-004` e aggiornamento `docs/BACKLOG.md`
- **`INFRA-004`** (*"Vita TEST"*): segnata come **Non prevista** e spostata in `BACKLOG_ARCHIVE.md` (con **`INFRA-008`** completata).
- **Ordine Roadmap in `docs/BACKLOG.md`**: subito dopo `v15.9.15` → **`v15.10.0` Libri** (con nota di ricreazione/ripristino delle nuove `GOOGLE_BOOKS_API_KEY` e `BIG_BOOK_API_KEY` in `/opt/vita/.env`), mantenendo **separate** `TRACKERS-071` (*anteprima dry-run import Bingers*) e `TRACKERS-065` (*pulizia endpoint legacy Serie TV/Film*, programmata in una `v15.10.x` **dopo** il passaggio di `user_series_progress` da `shadow` a `table`).

---

## Verifiche Finali Prima della Consegna
- `pytest` backend completo, `vitest` frontend completo (inclusi nuovi test sui 5 punti UI), `npm run build` (`checkSync.js` + `tsc -b`) e `python scripts/scan_secrets.py --all-tracked` (`0` segreti e `0` eccezioni legacy).
- **Screenshot prima/dopo** reali dei 5 interventi grafici del Blocco A + verifica `apksigner` sul pacchetto `release` di prova (senza pubblicare su Drive e mantenendo `published: false`) + checklist delle prove da fare sul telefono.
