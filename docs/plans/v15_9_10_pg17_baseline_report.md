# Baseline Performance `v15.9.10` su Nuovo `test-smart` (PostgreSQL 17.12 Proxmox)

> [!NOTE]
> **Punto di partenza ufficiale per la `v15.9.11` (`user_series_progress`)**
> - **Database**: `192.168.11.15:5432/test-smart` (`PostgreSQL 17.12 Debian x86_64`, utente isolato `vita_test`, `alembic_version = 9f10b2c4e6a8`, `VACUUM ANALYZE` eseguito).
> - **Client di misura**: Backend Python `3.14.5` su PC Windows 10 (`Intel64 Family 6 Model 142`, 4 core logici) collegato via rete locale Wi-Fi a `192.168.11.15:5432` (`RTT SELECT 1`: `p50 = 3,41–5,28 ms`, `p95 = 9,95–15,51 ms`; in produzione `192.168.11.14 → 192.168.11.15` gira sullo stesso bridge LXC Proxmox con RTT `< 0,2 ms`).
> - **Metodo**: `1` chiamata cold + `10` chiamate warm per endpoint. `stress_series` (`1.500` serie, `100.000` episodi, `80.500` visioni con `tmdb_id` riservati `900.000.000..900.001.499`) è attivo su `test-smart` per i test di parità della `v15.9.11`.

---

## 1. Profilo Reale `dana.darc` (`216` serie, `15.804` episodi, `10.489` log datati, `0` log orfani)

| Endpoint | GZip KB | Cold (`ms`) | **p50 PG17 (`ms`)** | p95 (`ms`) | SQL p50 (`ms`) | Query SQL | RAM Picco (`tracemalloc`) | Rif. QNAP PG11 `signora` (`p50`) | Esito Soglia |
| :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: |
| `GET /trackers/series/summary` | `115,3 KB` | `544,8` | **`583,7 ms`** *(min `302,4`)* | `969,4` | `159,1` | `7` | `11,64 MB` | `361,2 ms` | ✅ `< 2.000 ms` e `< 1 MB` |
| `GET /trackers/diary/next` | `6,86 KB` | `357,0` | **`351,1 ms`** *(min `290,3`)* | `606,2` | `119,8` | `5` | `9,41 MB` | `193,0 ms` | ✅ `< 500 ms` |
| `GET /trackers/diary/history?limit=30` (p. 1) | `2,50 KB` | `64,4` | **`49,2 ms`** *(min `39,8`)* | `91,3` | `21,8` | **`6`** | `0,46 MB` | `80,0 ms` | ✅ `< 100 ms` e `≤ 8` query |
| `GET /trackers/diary/history?limit=50` (`07/08/26`, `2.207` log) | `3,51 KB` | `169,7` | **`145,2 ms`** *(min `84,8`)* | `304,7` | `55,3` | `5` | `1,48 MB` | `79,3 ms` | ⚠️ `~145 ms` Wi-Fi (`85 ms` min) |
| `GET /trackers/series/stats` | `0,15 KB` | `386,6` | **`149,7 ms`** *(min `43,2`)* | `747,9` | `72,0` | `10` | `0,40 MB` | `58,2 ms` | ✅ (`10` RTT × Wi-Fi) |
| `GET /trackers/series/watch-calendar` (`2026-08`, mese import) | `193,1 KB` | `741,3` | **`595,7 ms`** *(min `461,3`)* | `974,2` | `92,5` | `4` | `18,50 MB` | `348,0 ms` | ✅ |
| `GET /trackers/series/watch-calendar` (`2026-11`, mese normale) | `0,86 KB` | `34,7` | **`31,6 ms`** *(min `29,5`)* | `37,1` | `15,1` | `4` | `0,41 MB` | `33,1 ms` | ✅ |

---

## 2. Profilo Sintetico `stress_series` (`1.500` serie, `100.000` episodi, `80.500` log)

- **Verifica integrità scansione completa `/diary/history`**: **`1.420` pagine**, **`80.000 / 80.000` voci datate**, **`0` duplicati**, **`0` mancanti**, **`0` leak `watched_at IS NULL`**, **`0` violazioni monotone** (`p50 = 110,0 ms` su tutte le 1.420 pagine).

| Endpoint | GZip KB | Cold (`ms`) | **p50 PG17 (`ms`)** | p95 (`ms`) | SQL p50 (`ms`) | Query SQL | RAM Picco (`tracemalloc`) | Rif. QNAP PG11 (`p50`) | Esito Soglia & Target |
| :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :--- |
| **Apertura App Parallela** (`summary + next + history p.1`) | `402,2 KB` | `6.178,6` | **`5.310,5 ms`** | `6.185,5` | — | `20` | — | `4.423,5 ms` | Target `v15.9.11` |
| `GET /trackers/series/summary` | `330,0 KB` | `4.292,4` | **`4.134,5 ms`** *(min `3.162,7`)* | `5.801,3` | `1.697,3` | `8` | `74,68 MB` | `2.842,0 ms` | ❌ `> 2.000 ms` → **Target `v15.9.11`** |
| `GET /trackers/diary/next` | `68,7 KB` | `1.763,8` | **`1.852,4 ms`** *(min `1.551,0`)* | `2.409,5` | `592,1` | `5` | `58,08 MB` | `1.803,6 ms` | ❌ `> 500 ms` → **Target `v15.9.11`** |
| `GET /trackers/diary/history?limit=30` (p. 1) | `3,49 KB` | `89,8` | **`116,3 ms`** *(min `65,8`)* | `268,7` | `45,1` | `7` | `0,74 MB` | `67,2 ms` | ✅ (`66 ms` min; `7` RTT Wi-Fi) |
| `GET /trackers/diary/history?limit=50` (giorno 20k, `v15.9.9.1+`) | `2,05 KB` | `631,7` | **`715,7 ms`** *(vs `14.302 ms` pre-fix!)* | `1.114,4` | `242,1` | `5` | `11,74 MB` | `917,0 ms` | Priorità bassa (`20×` più veloce di `v15.9.9`) |
| `GET /trackers/series/900000001/preview` (`1.115` ep) | `47,2 KB` | `632,6` | **`413,5 ms`** *(min `336,9`)* | `678,6` | `93,4` | `8` | `7,44 MB` | `475,6 ms` | ✅ |
| `GET /trackers/series/900000001` (detail `1.115` ep + `850` log) | `47,2 KB` | `432,8` | **`474,3 ms`** *(min `369,4`)* | `628,3` | `126,2` | `9` | `7,44 MB` | `505,5 ms` | ✅ |
| `POST /episodes/{id}/watched` (serie ~45 ep) | `1,27 KB` | `373,1` | **`234,3 ms`** *(min `179,3`)* | `308,4` | `132,8` | `23` | `0,50 MB` | `164,9 ms` | ✅ `< 300 ms` (`23` RTT Wi-Fi) |
| `DELETE /episodes/{id}/watched` (serie ~45 ep) | `1,15 KB` | `273,5` | **`234,0 ms`** *(min `217,0`)* | `293,1` | `147,5` | `22` | `0,49 MB` | `157,6 ms` | ✅ `< 300 ms` |
| `POST /episodes/{id}/watched` (serie `1.115` ep) | `1,30 KB` | `375,9` | **`378,5 ms`** *(min `323,3`)* | `472,4` | `251,9` | `23` | `0,89 MB` | `236,1 ms` | ⚠️ Wi-Fi RTT (`23 × 5,3 ms ≈ 122 ms` rete) |
| `DELETE /episodes/{id}/watched` (serie `1.115` ep) | `1,17 KB` | `360,2` | **`356,1 ms`** *(min `318,4`)* | `428,1` | `252,5` | `22` | `0,88 MB` | `263,9 ms` | ⚠️ Wi-Fi RTT (`22 × 5,3 ms ≈ 116 ms` rete) |
| `GET /trackers/series/stats` | `0,16 KB` | `70,3` | **`57,9 ms`** *(min `45,3`)* | `78,2` | `35,2` | `10` | `0,40 MB` | `54,0 ms` | ✅ |
| `GET /trackers/series/full-stats` | `6,60 KB` | `15.709,1` | **`15.778,5 ms`** | `17.815,6` | `1.879,5` | `6` | `297,81 MB` | `16.087,0 ms` | ❌ `> 2.000 ms` → **Target `v15.9.12`** |
| `GET /trackers/series/watch-calendar` (`2026-11`, ~840 log) | `25,6 KB` | `86,8` | **`71,8 ms`** *(min `65,3`)* | `83,1` | `32,5` | `4` | `2,00 MB` | `77,9 ms` | ✅ |
| `GET /trackers/series/watch-calendar` (`2025-08`, giorno 20k) | `510,6 KB` | `618,3` | **`746,0 ms`** *(min `644,3`)* | `986,7` | `116,8` | `4` | `36,71 MB` | `854,3 ms` | ✅ (`116,8 ms` SQL!) |

---

## 3. `EXPLAIN (ANALYZE, BUFFERS)` Lato Server PostgreSQL 17.12 (`stress_series`)

| Query Principale | Piano PostgreSQL 17.12 | Tempo Puro DB PG 17 | Rif. QNAP PG 11 |
| :--- | :--- | :---: | :---: |
| **#1 Join catalogo `user_series_tracking ⋈ tmdb_series` (`1.500` serie)** | `Hash Join` in RAM (`369` shared buffers) | **`1,07 ms`** | `~1,8 ms` |
| **#2 Episodi per `summary` / `diary/next` (`100.000` righe)** | **`Index Scan`** su `ix_tmdb_episodes_series_tmdb_id` (`0` sort SQL) | **`20,30 ms`** | `29,60 ms` |
| **#3 Aggregazione log visti (`GROUP BY episode_id`, `80.500` righe)** | `HashAggregate` in RAM (`870` shared buffers; `user_id=8` è l'`86%` della tabella) | **`36,52 ms`** | `31,62 ms` |
| **#4 Probe top-31 `diary/history` (p. 1)** | **`Index Scan`** su `ix_tv_ep_logs_user_watched` + `Memoize` + **`Index Only Scan`** su `uq_user_series_tracking_user_series` (`Heap Fetches: 0`) | **`1,43 ms`** | `0,36 ms` |
| **#5 `diary/history` giorno da `20.028` log** | **`Bitmap Index Scan`** su `ix_tv_ep_logs_user_watched` (`1,07 ms`) + `Hash Join` scalare | **`28,92 ms`** | `~35 ms` |
| **#6 `preview` / `detail` serie da `1.115` episodi** | **`Index Scan`** su `ix_tmdb_episodes_series_tmdb_id` + quicksort `205 kB` | **`0,34 ms`** | `~0,6 ms` |
| **#7 Ricalcolo singola serie su spunta (`1.115` ep)** | **`Index Scan`** su `ix_tmdb_episodes_series_tmdb_id` (`0,19 ms`) + `Hash Join` + `HashAggregate` | **`12,96 ms`** | `3,34 ms` |
| **#8 `/series/stats` conteggio episodi anno corrente** | **`Index Only Scan`** su `ix_tv_ep_logs_user_watched` (`78` buffer) | **`1,36 ms`** | `2,06 ms` |
| **#9 `/series/stats` ultimo episodio visto (`last_ep`)** | **`Limit` + `Index Scan`** top-1 su `ix_tv_ep_logs_user_watched` (`4` buffer) | **`0,029 ms`** | `0,025 ms` |
| **#10 `watch-calendar` mese da `20.843` log (`2025-08`)** | **`Bitmap Index Scan`** (`1,01 ms`) + **`Index Only Scan`** su `tmdb_series_pkey` (`Heap Fetches: 0`) | **`38,82 ms`** | `~55 ms` |
