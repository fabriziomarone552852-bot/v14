# Piano v15.9.13.2 — Fix Blocco "Caricamento..." Calendario Film su APK Android

**Data**: 23 Dicembre 2026  
**Versione target**: `15.9.13.2` (nessuna migrazione Alembic)  
**Commit di partenza**: `ebb4f852` (`v15.9.13.1`)

---

## 1. Causa Esatta del Bug (Riprodotto e Misurato su `fap_distro`)

### Perché succedeva esattamente nella sequenza osservata (Passi 1 → 4)
1. **All'apertura di *Tracker Film → Statistiche*** (`MobileMovieStatsModal`), la sezione iniziale *Panoramica* monta subito [`FranchiseTrackerList.tsx`](file:///c:/Users/Fabrizio/Desktop/app/smart/v14/frontend/src/components/trackers/shared/stats/FranchiseTrackerList.tsx), che chiamava `useMultipleMovieExtras` lanciando **1 richiesta `GET /trackers/movies/{id}/extras` per ogni saga presente in libreria** (**24 richieste simultanee** per `fap_distro`; **187 richieste simultanee** per `dana.darc`).
2. **Cosa faceva ciascuna chiamata `/extras` sul backend** ([`movie_service.py`](file:///c:/Users/Fabrizio/Desktop/app/smart/v14/backend/domains/trackers/movie_service.py)):
   - **Zero cache lato server** e **2 chiamate HTTPS esterne in serie verso TMDB** con client `httpx` nuovi a ogni richiesta (`/movie/{id}?append_to_response=credits,recommendations` + `/collection/{coll_id}` = **48 handshake TLS verso TMDB** per `fap_distro`), più 3 query SQL sincrone dentro un endpoint `async def` sull'unico worker Uvicorn.
   - Tempo misurato per svuotare le 24 chiamate su 6 connessioni concorrenti: **~38,3 secondi**.
3. **Perché bloccava il Calendario Film SOLO sull'APK Android e ricapitava a ogni riavvio**:
   - Sull'APK Android tutte le chiamate API passano in HTTP/1.1 verso la stessa origine locale `http://127.0.0.1:8088` ([`tsnetproxy.go`](file:///c:/Users/Fabrizio/Desktop/app/smart/v14/android-tsnet/tsnetproxy.go) → tunnel WireGuard `tsnet`), su cui Android System WebView impone il limite massimo di **6 connessioni TCP concorrenti per origine** (e il `Transport` Go aveva `MaxIdleConnsPerHost` predefinito a `2`).
   - Le **24 chiamate `/extras`** occupavano tutti i 6 slot attivi più 18 posizioni in coda. Toccando *Calendario*, `GET /trackers/movies/watch-calendar` (mese corrente + prefetch mese precedente) finiva in coda agli **slot #25 e #26**, restando in `"Caricamento..."` per ~40–50 secondi.
   - Prima della `v15.9.13.1`, durante quell'attesa il calendario mostrava silenziosamente `"0 film"`; nella `v15.9.13.1` il contatore falso a zero è stato sostituito da `"Caricamento..."`, rendendo visibile l'attesa in coda.
   - Poiché `'extras'` è escluso da IndexedDB (`VOLATILE_TRACKER_SEGMENTS`), **chiudendo e riaprendo l'APK** la cache RAM si svuotava e tutte le 24 chiamate ripartivano da capo (mentre sul browser PC la scheda restava aperta con cache RAM valida 12 ore e il cambio tab *Generale → Calendario* smontava *Panoramica*).
4. **Perché uscire/rientrare non lo sbloccava (Passo 2), Serie TV partiva in `"Caricamento..."` e poi sbloccava entrambi (Passi 3 e 4)**:
   - Né `/extras` né `/watch-calendar` passavano `AbortSignal` (`signal`) ad Axios: chiudere il modale o cambiare sezione **non annullava** le 24 richieste già accodate nella WebView.
   - Aprendo *Serie TV → Statistiche → Calendario* (che **non ha** `FranchiseTrackerList`, quindi 0 chiamate `/extras`), la richiesta `GET /trackers/series/watch-calendar` si accodava allo **slot #27** della stessa origine `127.0.0.1:8088`, subito dietro `movies/watch-calendar` (#25–#26) e alle ultime `/extras` rimaste (#19–#24).
   - Appena le ultime `/extras` terminavano dopo pochi secondi, la WebView eseguiva in ~150 ms sia lo slot **#25 (`movies/watch-calendar`, salvato in cache con `staleTime: Infinity`)** sia lo slot **#27 (`series/watch-calendar`)**: il calendario Serie TV si sbloccava a schermo e, tornando ai Film, i dati del mese erano già pronti in cache.

---

## 2. Interventi della `v15.9.13.2`

1. **Eliminazione della raffica `N x /extras` in `FranchiseTrackerList` (`O(1)`, 1 sola richiesta + cache 7 giorni in `config`, zero migrazioni)**:
   - Nuovo endpoint leggero `GET /trackers/movies/collections-summary` ([`movie_collections_service.py`](file:///c:/Users/Fabrizio/Desktop/app/smart/v14/backend/domains/trackers/movie_collections_service.py)) che restituisce per tutte le saghe seguite dall'utente la mappa `{ [collection_id]: { collection_id, part_ids, poster_path } }`.
   - Cache condivisa a doppio livello (RAM + riga JSON `tmdb_cache:movie_collections_parts_v1` nella tabella `config`, TTL 7 giorni), query DB eseguite su worker thread (`asyncio.to_thread`) per non bloccare Uvicorn, singolo `httpx.AsyncClient` condiviso con keep-alive TLS e budget massimo di 5 s sulle eventuali saghe mai viste prima.
   - `FranchiseTrackerList` passa da **24 / 187 richieste HTTP** a **1 sola richiesta leggera** cancellabile via `AbortSignal`, lasciando 5 connessioni su 6 sempre libere.
2. **Priorità al mese visibile, `AbortSignal`, timeout HTTP e guardia anti-`"Caricamento..."` infinito**:
   - `watch-calendar` (Film e Serie TV) inoltra `signal` e `timeout: 12000` ad Axios; il prefetch dei mesi adiacenti parte **solo dopo** che il mese visibile ha completato il caricamento.
   - Nuovo hook condiviso [`useWatchCalendarLoadGuard.ts`](file:///c:/Users/Fabrizio/Desktop/app/smart/v14/frontend/src/hooks/trackers/useWatchCalendarLoadGuard.ts): se la query va in errore (`isError`), entra in pausa (`fetchStatus === 'paused'`), non parte (`fetchStatus === 'idle'` > 1,5 s) o impiega più di 7 s (`slowTimeoutMs`), interrompe `"Caricamento..."` e mostra un avviso chiaro con pulsante **`"Riprova"`** (sia su Mobile sia su Desktop) che annulla la richiesta bloccata e rilancia il caricamento del mese.
3. **Ottimizzazione pool connessioni `tsnetproxy.go` su Android**:
   - Configurati `MaxIdleConns: 32`, `MaxIdleConnsPerHost: 16`, `IdleConnTimeout: 90s` e `ResponseHeaderTimeout: 60s` sul reverse proxy locale `127.0.0.1:8088`.
