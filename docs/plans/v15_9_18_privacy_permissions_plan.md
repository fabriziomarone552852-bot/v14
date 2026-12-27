# Piano di Implementazione — v15.9.18 "Privacy e Permessi" (`PRIV-001`)

> **Versione target**: `v15.9.18` (**con nuovo APK Android**, `apkVersionCode` incrementato al momento della build finale)
> **Commit di partenza**: `ed68856e` (`v15.9.17.1` chiusa e taggata su `main`)
> **Stato**: ✅ **Commit A completato e committato** — in esecuzione **Commit B** (proposta commenti Commit C aggiornata in attesa di conferma)
> **Consegna prevista**: **3 commit separati** su `main` (**Commit A**, **Commit B**, **Commit C**), ciascuno verificato con i propri test prima di passare al successivo

---

## 🎯 Obiettivi e Perimetro

Rafforzare l'isolamento dei dati personali e i permessi tra utenti su **Spesa**, **Notifiche/Messaggi** e **Interazioni Social**, mantenendo **piena compatibilità retroattiva** con i dispositivi ancora su `v15.9.17` (e precedenti) e seguendo il principio **Expand / Contract** su PostgreSQL 17.

### 🔒 Cosa resta ASSOLUTAMENTE INVARIATO
- **Recensioni `private` di Film e Serie TV**: il comportamento attuale è confermato come voluto (gli amici vedono il voto, mai commento, note o tag) → **nessuna modifica**.
- **Serie TV (`user_series_progress`, modalità `shadow`, trigger PostgreSQL, sync TMDB/Bingers)**: **non toccati** (periodo di prova in corso).
- **Modulo Libri** (`BookCatalog.italy_release_date`, allineamento recensioni `private`): pianificati per la **`v15.10.0`**, **non toccati** in questa versione.

---

## 🔍 Esito dell'Audit Preliminare (Codice + `test-smart`)

### 1. Giudizi sulle Marche (`shopping_product_brands.notes`)
Su `test-smart` risultano `7` righe con `notes` valorizzate (`6` storiche di produzione + `1` riga di test `pasta` + `de cecco` creata durante le prove screenshot `v15.9.17` il `2026-12-26`):

| ID link | Prodotto | Marca | Nota attuale | `updated_at` (UTC) | Utenti con acquisti (ultimo acquisto) | Autore certo |
|---:|---|---|---|---|---|---|
| `77` | `uova medie 6 pz` | `avicola del sole` | `👍 Consigliato` | `2026-11-12` | solo `admin` (`2026-11-12`) | **`admin`** |
| `80` | `passata pomodoro` | `rosso gargano` | `👍 Consigliato` | `2026-10-19` | solo `admin` (`2026-10-19`) | **`admin`** |
| `46` | `panini integrali` | `panificio caruso` | `👍 Consigliato` | `2026-12-22 17:09:23` *(prod)* | `admin`, `marcello` (ultimo `marcello`) | **`marcello`** |
| `78` | `mozzarella` | `agerola` | `👍 Consigliato` | `2026-12-17` | `admin`, `marcello` (ultimo `marcello` `2026-12-17`) | **`marcello`** |
| `94` | `pesto radicchio speck` | `eurospin` | `👍 Consigliato` | `2026-12-03` | `admin`, `marcello` (ultimo `marcello` `2026-12-03`) | **`marcello`** |
| `299` | `panini` | `panificio carella` | `👍 Consigliato` | `2026-12-09` | solo `marcello` (`2026-12-17`) | **`marcello`** |
| `134` *(solo test)* | `pasta` | `de cecco` | `👍 molto buono` | `2026-12-26 16:20` | solo `test-smart` (assente in prod) | *(non in prod)* |

> ✅ **Esito verifica reale in produzione (`family-smart`, sola lettura)**:
> - **Giudizi marche**: presenti **esattamente i `6` attesi** (`id 46, 77, 78, 80, 94, 299`), nessun altro. Mappa confermata: `77, 80` → `admin`; `46, 78, 94, 299` → `marcello`.
> - **Nota su `id 46`**: in produzione ha `updated_at = 2026-12-22 17:09:23 UTC` (su `test-smart` era `2026-12-17`). Verificato in [`backfill_v15_9_18_brand_judgments.py`](file:///c:/Users/Fabrizio/Desktop/app/smart/v14/backend/scripts/backfill_v15_9_18_brand_judgments.py): lo script abbina esclusivamente per `(product_name, brand_name)` senza alcun confronto di date, e legge/conserva `notes`, `created_at` e `updated_at` reali dal DB al momento dell'esecuzione.
> - **Amicizie & Interazioni**: unica amicizia `fap_distro ↔ dana.darc` (`accepted`); **`0`** interazioni tra utenti diversi; **`0`** inviti incrocio serie → le regole del Commit C **non bloccano alcun uso attuale**.

### 2. Audit Completo dei Dati Comuni nell'App (Parte B)
Verifica sistematica di tutti i router di mutazione (`POST`/`PATCH`/`PUT`/`DELETE`) in `backend/domains/`:

| Entità comune / condivisa | Stato attuale | Intervento `v15.9.18` |
|---|---|---|
| **Negozi e Marche** (`shopping_suppliers`: `PATCH/DELETE /shopping/suppliers/{id}`) | ❌ Nessun controllo `is_superuser`; pulsanti Modifica/Elimina visibili a tutti in `SupplierDetailModal`, `MobileSupplierDetailModal`, `BrandDetailModal`, `MobileBrandDetailModal` | **Commit B**: `403` lato server ai non-Admin + pulsanti nascosti in UI Desktop/Mobile. Creazione (`POST /suppliers`, `POST /brands`, implicita) resta aperta a tutti |
| **Prodotti catalogo** (`PATCH /shopping/products/{id}`, `POST /shopping/products/merge`) | ✅ Già protetti `is_superuser` sul backend e tasto modifica nascosto in `ShoppingCatalogProductSummaryCard.tsx` | Nessuna modifica (coperto da test) |
| **⚠️ BYPASS NASCOSTO: `PATCH /shopping/inventory-batches/{id}`** (`service.py:1557`) | ❌ Quando un utente non-Admin cambia `product_name` su un proprio acquisto, oggi esegue `db_batch.product.name_normalized = norm_name`, **rinominando il prodotto globale per tutti gli utenti!** | **Commit B**: riagganciare `db_batch.product_id` tramite `get_or_create_product_by_name(...)` senza mai mutare in-place il prodotto condiviso |
| **⚠️ Legame globale Prodotto-Marca** (`DELETE /shopping/products/{id}/brands/{brand_id}`, `service.py:1881`) | ❌ Nessun controllo `is_superuser` (chiunque può scollegare una marca dal catalogo comune; non chiamato dalla UI attuale) | **Commit B**: solo Admin (`403` agli altri). Per rimuovere il proprio giudizio personale resta `POST .../brands` con `notes: null` + nuovo `DELETE .../brands/{brand_id}/judgment` |
| **Config / Config Codes** (`backend/domains/config/router_admin.py`) | ✅ Tutti protetti da `require_superuser` | Nessuna modifica |
| **Admin Hub** (`backend/domains/admin/router.py`) | ✅ Tutti protetti da `require_superuser` (`INFRA-010` `export-seeds` già a backlog) | Nessuna modifica |
| **Feedback** (`backend/domains/feedback/router.py`) | ✅ `GET/PATCH/DELETE /reports` solo `require_superuser`; utenti vedono solo i propri | Nessuna modifica |
| **Categorie, Citazioni personali, Piattaforme TV, Liste Media** | ✅ 100% filtrate per `user_id` (trovato solo mancato controllo ownership di `media_list_id` in `series_match`, sistemato in Commit C) | Fix ownership `media_list_id` in **Commit C** |
| **Catalogo TMDB (`tmdb_series`, `tmdb_episodes`, `tmdb_movies`)** | ✅ Solo sync automatico TMDB, nessuna modifica manuale utente | Invariato |
| **Catalogo Libri (`book_catalog.italy_release_date` in `book_service.py:429`)** | ⚠️ Modificabile da chiunque abbia il libro in libreria | **Rimandato a `v15.10.0`** come già deciso |

### 3. Audit Coppie Non-Amiche e Falle Notifiche (Parte C)
Su `test-smart`:
- **Amicizie accettate**: `1` sola (`fap_distro ↔ dana.darc`).
- **Gruppi Spesa attivi**: `1` solo (`Famiglia`: owner `fap_distro`, membro `marcello` — **non amici tra loro**, conferma concreta dell'importanza dell'eccezione Gruppi Spesa!).
- **Coppie che si scrivono/commentano/invitano senza essere amici su `test-smart`**:
  - `EPHEMERAL_MSG`: **`0`**
  - `*_REVIEW_COMMENT` tra utenti diversi: **`0`** (presenti solo `300` auto-commenti sintetici `stress_series → stress_series`)
  - `*_MENTION`: **`0`**
  - `series_match_participants`: **`0`**
  - `SHOPPING_GROUP_NEW_LIST`: `dana.darc → gaia/lia` (dati di test `v15.9.17`) e `fap_distro → dana.darc` → coperte dall'eccezione Gruppi Spesa.
  - `TASK_REMINDER` / `TIME_CAPSULE_UNLOCKED`: `author_id = None` (server) → coperte dall'eccezione notifiche di sistema.
- **Verifica live in produzione (`family-smart`)**: inclusa nel comando PuTTY in sola lettura fornito insieme al piano.

**Falle confermate nel codice attuale**:
1. [`hydration.py`](file:///c:/Users/Fabrizio/Desktop/app/smart/v14/backend/domains/notifications/hydration.py): carica `Task.titolo`, `Event.titolo`, `ShoppingList.name` e titoli recensioni per `reference_id` senza verificare che il destinatario ne abbia diritto.
2. [`notifications/service.py:52`](file:///c:/Users/Fabrizio/Desktop/app/smart/v14/backend/domains/notifications/service.py#L52): `POST /interactions` accetta qualunque `interaction_type` (anche `SYSTEM_ALERT`, `TASK_REMINDER`, `SHOPPING_GROUP_INVITE`, ecc.) e notifica qualsiasi `@username` esistente nel DB.
3. [`notifications/repository.py:60`](file:///c:/Users/Fabrizio/Desktop/app/smart/v14/backend/domains/notifications/repository.py#L60): `get_owned` usa `or_(recipient_id == user_id, author_id == user_id)`, permettendo al mittente di aprire/bruciare (`TTL=0`) o eliminare la copia del destinatario!
4. [`trackers/service.py:1987`](file:///c:/Users/Fabrizio/Desktop/app/smart/v14/backend/domains/trackers/service.py#L1987): `create_series_match_session` non verifica che `friend_ids` siano amici accettati, non valida che `media_list_id` appartenga all'utente (né in `create` né in `join`), e stampa `user_id` numerico nel testo notifica.

---

## 📦 Suddivisione Operativa in 3 Commit Separati

### 🔵 Commit A — Giudizi Personali sulle Marche

#### A.1 Database, Migrazione Additiva & Backup (`62 → 63` tabelle)
- **Nuova tabella `shopping_user_brand_judgments`** (modello in [`backend/domains/shopping/models/catalog.py`](file:///c:/Users/Fabrizio/Desktop/app/smart/v14/backend/domains/shopping/models/catalog.py)):
  - `id`: `Integer`, PK, autoincrement
  - `user_id`: `Integer`, `FK users.id ON DELETE CASCADE`, `NOT NULL`, `index=True`
  - `product_id`: `Integer`, `FK shopping_products.id ON DELETE CASCADE`, `NOT NULL`, `index=True`
  - `brand_id`: `Integer`, `FK shopping_suppliers.id ON DELETE CASCADE`, `NOT NULL`, `index=True`
  - `sentiment`: `String(20)`, `NOT NULL`, `server_default="neutral"`, `CheckConstraint("sentiment IN ('positive', 'negative', 'neutral')")`
  - `notes`: `Text`, `nullable=True` *(solo pollice e testo personale, nome colonna allineato a `tv_user_series_logs.notes`, `movie_user_logs.notes`, `book_user_logs.notes`; **niente** commenti altrui, risposte, menzioni o notifiche su prodotti/marche)*
  - `created_at`: `DateTime(timezone=True)`, `NOT NULL`, `server_default=func.now()`
  - `updated_at`: `DateTime(timezone=True)`, `NOT NULL`, `server_default=func.now()`
  - `UniqueConstraint("user_id", "product_id", "brand_id", name="uq_shopping_user_brand_judgment")`
  - Indice composto `ix_shopping_user_brand_judgments_user_product (user_id, product_id)` per query `O(1)`.
- **Migrazione Alembic**: `alembic/versions/g5b6c7d8e9f0_v15_9_18_user_brand_judgments.py` (`down_revision = 'f4a5b6c7d8e9'`), **100% additiva** (`IF NOT EXISTS`), zero privilegi superuser, compatibile con rollback a `v15.9.17.1`. La vecchia colonna `shopping_product_brands.notes` resta intatta nel DB (non più letta né scritta).
- **Backup & Permessi `vita_readonly` (Precisazione #5)**:
  - Verificato su tutto il codice: **nessun numero fisso `62`** in `auto_backup.sh`, `backup_manager.py`, `verify_backup_restore.sh`, `verify_restore_parity.py` o nei test — tutti rilevano dinamicamente le tabelle via PostgreSQL reflection (quindi passeranno in automatico da `62` a `63` tabelle).
  - In produzione (`family-smart`), `setup_prod_db_roles_v15_9_14.py` ha impostato `ALTER DEFAULT PRIVILEGES FOR ROLE vita_app IN SCHEMA public GRANT SELECT ON TABLES TO vita_readonly` e `GRANT SELECT ON SEQUENCES TO vita_readonly`: la nuova tabella creata da `vita_app` eredita automaticamente i permessi di lettura per `vita_readonly` (verificato esplicitamente in `verify_v15_9_18_privacy_prod.py` con `has_table_privilege` e `has_sequence_privilege`).
- **Protezione Unione / Eliminazione di una Marca o di un Prodotto (Precisazione #6)**:
  - **Eliminazione / downgrade marca** (`supplier_has_branded_products` / `delete_supplier`): impedita anche se esistono giudizi personali in `shopping_user_brand_judgments` (o lotti `inventory_batch.brand_id`) legati a quel `brand_id`, evitando perdite silenziose a cascata.
  - **Unione prodotti (`merge_products`)**: migra automaticamente i giudizi personali di ogni utente da `source_product_id` a `target_product_id` (a parità di `(user_id, brand_id)` mantiene il giudizio più recente).
  - **Unione marche (helper pronto)**: `merge_user_brand_judgments_for_brands(db, source_brand_id, target_brand_id)` predisposto in `brand_judgment_service.py` (oggi non esiste un endpoint di unione marche; se verrà aggiunto in futuro userà questo helper così nessun giudizio personale andrà perso).

#### A.2 Backend — Servizio Dedicato & Retrocompatibilità Client Vecchi (Fail-Closed)
- **Nuovo modulo snello** `backend/domains/shopping/brand_judgment_service.py` (< 240 righe):
  - `parse_legacy_brand_notes(raw_notes) -> tuple[str, Optional[str]]` e `format_legacy_brand_notes(sentiment, notes) -> Optional[str]` (allineati 1:1 con `parseBrandPreference` / `formatBrandPreference` del frontend).
  - `upsert_user_brand_judgment(...)`, `delete_user_brand_judgment(...)`, `load_user_brand_judgments_by_products(db, user_id, product_ids)` (`1` sola query batch `O(1)`), `attach_user_brand_judgments_to_products/items/lists(...)`, `merge_user_brand_judgments_for_products(...)` e `merge_user_brand_judgments_for_brands(...)`.
- **Protezione strutturale *fail-closed* (zero rischio di scrittura o lettura accidentale su `shopping_product_brands.notes`)**:
  - I giudizi personali vengono attaccati in RAM come attributi transitori non mappati (`user_brand_notes`, `user_brand_sentiment`, `user_brand_comment`) e **mai** scrivendo sul campo ORM `pb.notes`.
  - Gli schemi Pydantic `ShoppingProductBrandResponse` e `_ShoppingProductBrandLiteResponse` leggono `notes` **esclusivamente** da `user_brand_notes` (mai dalla colonna globale `shopping_product_brands.notes`): anche in caso di dimenticanza, un endpoint restituirebbe `None` invece di esporre giudizi altrui.
- **Punti di lettura aggiornati (isolamento totale per `current_user.id`)**:
  - `GET /shopping/products`, `GET /shopping/products/{id}`, `POST /shopping/products`, `PATCH /shopping/products/{id}` (`enrich_products_fast`): `1` sola query batch su `shopping_user_brand_judgments` per `current_user.id`.
  - `GET /shopping/products/{id}/price-insights`: legge solo i giudizi di `current_user.id`; in `scope="personal"` include le marche giudicate dall'utente anche se mai comprate; in `scope="community"` mostra comunque solo il giudizio personale dell'utente corrente.
  - `GET /shopping/lists`, `POST/PATCH /shopping/lists`, `GET /shopping/items`, `POST/PATCH /shopping/items` (`ShoppingListItemResponse.brand_notes`): arricchiti in `1` query batch con i giudizi personali di `current_user.id`.
- **Punti di scrittura aggiornati (retrocompatibili con `v15.9.17` e precedenti)**:
  - `POST /shopping/products/{product_id}/brands` (`link_product_brand`): assicura il link globale `(product_id, brand_id)` **senza toccare `ShoppingProductBrand.notes`** e salva/aggiorna/rimuove (se vuoto) il giudizio personale di `current_user.id` in `shopping_user_brand_judgments`.
  - Nuovo `DELETE /shopping/products/{product_id}/brands/{brand_id}/judgment`: elimina solo il giudizio personale di `current_user.id` (senza toccare il link globale).
  - `POST /shopping/items` e `PATCH /shopping/items/{item_id}` con `brand_notes`: scrivono solo il giudizio personale di `current_user.id` (e correggono il bug latente `db_item.product.brand_id` in `update_item`).

#### A.3 Frontend — UI Identica & Collegamento alla Funzione Unica (Precisazione #2)
- **Zero modifiche grafiche o comportamentali in UI**: l'interfaccia resta identica a oggi (solo pollice + testo personale; nessuna notifica, risposta o commento altrui su prodotti/marche).
- [`frontend/src/types/shopping.ts`](file:///c:/Users/Fabrizio/Desktop/app/smart/v14/frontend/src/types/shopping.ts), [`shoppingConfigApi.ts`](file:///c:/Users/Fabrizio/Desktop/app/smart/v14/frontend/src/api/shopping/shoppingConfigApi.ts), [`shoppingProductInsightsApi.ts`](file:///c:/Users/Fabrizio/Desktop/app/smart/v14/frontend/src/api/shopping/shoppingProductInsightsApi.ts): aggiungere i campi opzionali tipizzati `sentiment?: BrandSentiment | null` e `comment?: string | null` (zero `any`).
- [`frontend/src/utils/shoppingBrandPreference.ts`](file:///c:/Users/Fabrizio/Desktop/app/smart/v14/frontend/src/utils/shoppingBrandPreference.ts): collegare `getBrandJudgmentForDisplay` perché legga prioritariamente `sentiment`/`comment` personali restituiti dal backend con fallback automatico a `notes`.
- [`frontend/src/hooks/shopping/useBrandRatingMutation.ts`](file:///c:/Users/Fabrizio/Desktop/app/smart/v14/frontend/src/hooks/shopping/useBrandRatingMutation.ts): aggiornare il patching ottimistico in RAM su `notes`, `sentiment` e `comment` in coerenza con la risposta server.

#### A.4 Script Dati Post-Deploy & Verifica
- **`backend/scripts/backfill_v15_9_18_brand_judgments.py`**:
  - Mappa esplicita e verificata per i `6` giudizi storici certi (`2` → `admin`, `4` → `marcello`).
  - Ispeziona tutte le righe di `shopping_product_brands` con `notes` non vuote:
    - se appartiene alla mappa certa → la migra in `shopping_user_brand_judgments` (`sentiment` + `notes` parsati, `created_at`/`updated_at` preservati), idempotente (`skip` se già presente);
    - se **non** è nella mappa certa (autore incerto) → stampa un avviso chiaro `UNASSIGNED` con ID, prodotto, marca, nota e date, **senza assegnarla a nessuno**.
  - Default = **dry-run** (solo lettura); scrittura solo con `--apply` + conferma interattiva esplicita `"SI"`.
- **`backend/scripts/verify_v15_9_18_privacy_prod.py`** (sola lettura):
  - Verifica versione Alembic, presenza tabella/vincolo/indice, esatta presenza dei `6` giudizi migrati (`2` `admin`, `4` `marcello`), `0` violazioni e stampa **`"TUTTO OK"`** (o il motivo esatto del blocco).
- **Nota Nginx**: i nuovi endpoint rientrano sotto `/shopping/` già mappato in `frontend/nginx.conf` (verificato da `checkSync.js`).

---

### 🟠 Commit B — Negozi, Marche, Altri Dati Comuni & Coda Offline `403`

#### B.1 Backend — Controlli Admin e Chiusura Bypass
- [`backend/domains/shopping/service.py`](file:///c:/Users/Fabrizio/Desktop/app/smart/v14/backend/domains/shopping/service.py):
  - `update_supplier` (`PATCH /shopping/suppliers/{supplier_id}`): se `not current_user.is_superuser` → `403 Forbidden`: `"Solo gli amministratori possono modificare negozi o marche."`.
  - `delete_supplier` (`DELETE /shopping/suppliers/{supplier_id}`, incluso downgrade `as_type=1/2`): se `not current_user.is_superuser` → `403 Forbidden`: `"Solo gli amministratori possono eliminare negozi o marche."`.
  - `unlink_product_brand` (`DELETE /shopping/products/{product_id}/brands/{brand_id}`): se `not current_user.is_superuser` → `403 Forbidden`: `"Solo gli amministratori possono scollegare un marchio dal catalogo comune."`.
  - `update_inventory_batch` (`PATCH /shopping/inventory-batches/{batch_id}`, riga `1557`): **rimuovere** il branch `db_batch.product.name_normalized = norm_name` → riagganciare sempre `db_batch.product_id` tramite `repo.get_or_create_product_by_name(db, norm_name, current_user.id)`.
  - Creazione negozi/marche/prodotti (`POST /suppliers`, `POST /brands`, `POST /products`, creazione implicita): resta aperta a **tutti** gli utenti.

#### B.2 Frontend — UI Pulita per Non-Admin (Desktop & Mobile)
- Passare e rispettare `isSuperuser` su tutti i modali di dettaglio Negozi e Marche:
  - [`SupplierDetailModal.tsx`](file:///c:/Users/Fabrizio/Desktop/app/smart/v14/frontend/src/components/archive/suppliers/SupplierDetailModal.tsx): `HeaderActions` (Modifica / Elimina) visibili **solo se `isSuperuser`**.
  - [`MobileSupplierDetailModal.tsx`](file:///c:/Users/Fabrizio/Desktop/app/smart/v14/frontend/src/mobile/components/modals/shopping/MobileSupplierDetailModal.tsx): `HeaderActions` visibili **solo se `isSuperuser`**.
  - [`BrandDetailModal.tsx`](file:///c:/Users/Fabrizio/Desktop/app/smart/v14/frontend/src/components/archive/suppliers/BrandDetailModal.tsx) + [`MobileBrandDetailModal.tsx`](file:///c:/Users/Fabrizio/Desktop/app/smart/v14/frontend/src/mobile/components/modals/shopping/MobileBrandDetailModal.tsx): aggiungere `isSuperuser?: boolean` (passata da [`SuppliersPageModals.tsx`](file:///c:/Users/Fabrizio/Desktop/app/smart/v14/frontend/src/components/archive/suppliers/SuppliersPageModals.tsx)) e mostrare `HeaderActions` **solo se `isSuperuser`**.
  - [`useSuppliersPageLogic.ts`](file:///c:/Users/Fabrizio/Desktop/app/smart/v14/frontend/src/components/archive/suppliers/useSuppliersPageLogic.ts) e [`useShoppingSupplierMutations.ts`](file:///c:/Users/Fabrizio/Desktop/app/smart/v14/frontend/src/hooks/shopping/useShoppingSupplierMutations.ts): guardia difensiva + gestione `onError` che mostra con `showTrackerToast(...)` il messaggio esatto del server (es. il `403` in italiano).
  - I pulsanti **"+ Nuovo Negozio"** e l'aggiunta di nuove marche/negozi da lista spesa restano sempre attivi per tutti.

#### B.3 Coda Offline (`syncEngine.ts`) — Operazioni Diventate Vietate (`403`)
- [`frontend/src/offline/syncEngine.ts`](file:///c:/Users/Fabrizio/Desktop/app/smart/v14/frontend/src/offline/syncEngine.ts):
  - Quando una richiesta in coda riceve `4xx` (in particolare `403 Forbidden` da un client che ha accodato offline un'azione non più permessa):
    1. La rimuove subito dalla coda (`dequeue` o `restoreSupersededByBulkId`) così **non blocca mai** le azioni successive.
    2. Mostra immediatamente all'utente un toast chiaro tramite `showTrackerToast(errMsg, 'warning', 4500)` (già attivo su Desktop in `AppShellLayout.tsx` e su Mobile in `MobileAppShell.tsx`) ed emette un evento dedicato `offline-sync-rejected` (per eventuali listener/test).
    3. Al termine del ciclo, invalida le query anche quando `failed > 0 && succeeded === 0`, così l'eventuale stato ottimistico locale si riallinea immediatamente ai dati reali del server.

---

### 🟢 Commit C — Notifiche, Messaggi, Commenti, Menzioni e Inviti

#### C.1 Helper Condiviso di Relazioni Social
- **Nuovo modulo snello** `backend/domains/social/permissions.py` (< 100 righe):
  - `are_accepted_friends(db, user_a_id, user_b_id) -> bool`
  - `get_accepted_friend_ids(db, user_id, candidate_ids=None) -> set[int]` (query singola `O(1)`)
  - `is_blocked_between(db, user_a_id, user_b_id) -> bool`
  - `assert_accepted_friends(db, user_a_id, user_b_id, detail=...)` → `403` se non amici, richiesta `pending`, o relazione `blocked`.

#### C.2 Idratazione Notifiche Autorizzata (`hydration.py`) & Elementi Già Ricevuti (Precisazione #7)
- Aggiornare [`backend/domains/notifications/hydration.py`](file:///c:/Users/Fabrizio/Desktop/app/smart/v14/backend/domains/notifications/hydration.py) introducendo `viewer_user_id: Optional[int]` in `hydrate_interactions_batch` e `hydrate_interaction`:
  - **`TASK_REMINDER`**: legge `Task.titolo` e `target_date` **solo** se `Task.user_id == viewer_user_id`.
  - **`EVENT_REMINDER`**: legge `Event.titolo` e `target_date` **solo** se `Event.user_id == viewer_user_id`.
  - **`SHOPPING_GROUP_NEW_LIST`**: legge `ShoppingList.name` **solo** se `ShoppingList.user_id == viewer_user_id` **oppure** `viewer_user_id` è owner o membro attivo (`removed_at IS NULL`) di `ShoppingList.group_id` (controllato in 1 sola query batch).
  - **Elementi già ricevuti in inbox (Precisazione #7)**: tutti i messaggi e le notifiche **già ricevuti** (inclusi commenti e menzioni su recensioni non-private) **restano leggibili** dal destinatario anche se i due utenti non sono (o non sono più) amici. L'unico limite di idratazione sui commenti recensione riguarda le recensioni `private` altrui (`log.review_visibility == "private" and log.user_id != viewer_user_id`), di cui non vengono mai esposti dettagli.

#### C.3 Blindatura `POST /interactions`, `GET /interactions/{id}`, `DELETE /interactions/{id}` (Precisazioni #3 e #4)
- **Nuovo modulo di validazione** `backend/domains/notifications/policy.py` (< 220 righe) per mantenere `notifications/service.py` sotto le 300 righe:
  - **Allowlist stretta su `POST /interactions` (verificata su `v15.9.15`, `v15.9.17` e `HEAD` — Precisazione #4)**:
    - I client inviano **esclusivamente** questi `6` tipi: `EPHEMERAL_MSG`, `SERIES_REVIEW_COMMENT`, `EPISODE_REVIEW_COMMENT`, `SEASON_REVIEW_COMMENT`, `MOVIE_REVIEW_COMMENT`, `BOOK_REVIEW_COMMENT` (nessun altro tipo presente in `v15.9.15`–`v15.9.17`).
    - Qualunque altro tipo (`SYSTEM_ALERT`, `TASK_REMINDER`, `EVENT_REMINDER`, `TIME_CAPSULE_UNLOCKED`, `SHOPPING_GROUP_INVITE`, `SHOPPING_GROUP_NEW_LIST`, `FRIEND_REQUEST`, `FRIEND_ACCEPTED`, `*_MENTION`, ecc.) → **`403 Forbidden`**: `"Questo tipo di notifica è riservato al sistema."`.
  - **Helper interno `create_system_interaction(...)`** (non esposto su HTTP): usato da `trackers/service.py` (inviti/completamento incrocio serie), reminder, time capsule, backup alert, broadcast Admin e notifiche di gruppo Spesa.
  - **Separazione additiva tra rimozione dalla campanella ed eliminazione del commento sotto la recensione (Proposta per Commit C — in attesa di approvazione)**:
    - *Problema attuale*: i commenti (`*_REVIEW_COMMENT`) sono memorizzati come righe della tabella `interactions` e oggi `DELETE /interactions/{id}` cancella fisicamente la riga, facendo sparire anche il commento sotto la recensione quando il destinatario pulisce la campanella.
    - *Soluzione puramente additiva e compatibile con rollback e client vecchi*:
      1. **Migrazione Alembic additiva** `h6c7d8e9f0a1_v15_9_18_interactions_dismissed_at.py`: aggiunge solo una colonna nullable `dismissed_by_recipient_at TIMESTAMPTZ NULL` su `interactions` + indice parziale `ix_interactions_recipient_active_id (recipient_id, id DESC) WHERE dismissed_by_recipient_at IS NULL` (zero privilegi superuser, `vita_readonly` eredita automaticamente `SELECT` sulla tabella esistente, 100% compatibile con rollback a `v15.9.17.1`).
      2. **Campanella & Archivio Notifiche (`DELETE /interactions/{id}` — invariato per client vecchi e nuovi)**:
         - Consentito **solo** a `recipient_id == current_user.id` (`403` al mittente su notifiche altrui; `404` a estranei).
         - Se `interaction_type` è un commento recensione (`*_REVIEW_COMMENT`): **non** elimina la riga dal DB, ma imposta `dismissed_by_recipient_at = now_utc` (e `read_at = read_at or now_utc`). Poiché `GET /interactions` filtra `dismissed_by_recipient_at IS NULL`, la notifica sparisce subito dalla campanella/archivio dell'utente, mentre **il commento sotto la recensione resta visibile** (anche quando chiamato da un client vecchio `v15.9.17`!).
         - Se `interaction_type` NON è un commento (`EPHEMERAL_MSG`, `SYSTEM_ALERT`, `TASK_REMINDER`, `EVENT_REMINDER`, `SHOPPING_GROUP_*`, `*_MENTION`, `TIME_CAPSULE_UNLOCKED`): elimina fisicamente la riga come oggi.
      3. **Eliminazione definitiva del commento dalla recensione (nuovo endpoint additivo `DELETE /interactions/comments/{interaction_id}`)**:
         - Già coperto dal prefisso `/interactions` in `vite.config.ts` e `nginx.conf` (zero nuove route proxy).
         - Verifica che la riga esista e sia uno dei `5` tipi `*_REVIEW_COMMENT`, carica il log recensione (`reference_id`) per trovare `review_owner_id`.
         - Consentito **solo** a: **autore del commento** (`current_user.id == interaction.author_id`) **oppure proprietario della recensione** (`current_user.id == review_owner_id`); altrimenti `403` (se visibile) / `404` (se estraneo).
         - Esegue la cancellazione fisica della riga (`db.delete`), rimuovendo il commento da sotto la recensione per tutti.
         - Lato UI (`v15.9.18`, Desktop e Mobile): icona cestino su `ReviewCommentItem.tsx` visibile solo ad autore del commento o proprietario della recensione, collegata a `DELETE /interactions/comments/{id}`.
      4. **`GET /interactions/{id}` (`read_interaction`)**: consentito **solo** a `recipient_id == current_user.id` (mai al mittente: evita lettura/autodistruzione `TTL=0` di `EPHEMERAL_MSG` altrui → `403` al mittente, `404` a estranei).
    - *Effetto sui client vecchi (`v15.9.17`)*: i client vecchi non hanno il pulsante elimina sotto le recensioni e chiamano `DELETE /interactions/{id}` solo dalla campanella/archivio → continuano a funzionare identici (`204 No Content`, notifica tolta dalla loro lista) col beneficio aggiunto di non cancellare più per sbaglio i commenti sotto le recensioni!
  - **Regole su `EPHEMERAL_MSG`**:
    - `recipient_id` obbligatorio, attivo, diverso da `current_user.id`, e **`are_accepted_friends(current_user.id, recipient_id)`** → altrimenti `403`: `"Puoi inviare messaggi solo ai tuoi amici."`.
  - **Regole su `*_REVIEW_COMMENT` e `@menzioni`**:
    - Carica il log recensione reale (`UserSeriesLog`, `UserEpisodeLog`, `UserSeasonLog`, `UserMovieLog`, `UserBookLog`) da `reference_id` → `404` se inesistente.
    - Se `current_user.id != log.user_id`: richiede `are_accepted_friends(current_user.id, log.user_id)` **e** `log.review_visibility != "private"` → altrimenti `403`.
    - `recipient_id`: se `log.review_visibility == "private"`, può essere solo `log.user_id` (e solo da parte di `log.user_id` stesso); altrimenti deve essere `log.user_id` oppure un amico accettato sia del mittente sia del proprietario della recensione.
    - **`@username` menzioni**: invia `*_MENTION` **solo** agli utenti menzionati che siano amici accettati del mittente **e** autorizzati a vedere la recensione (`log.review_visibility != "private"` e proprietario o amico accettato del proprietario).
  - **Frontend errore chiaro su commenti/messaggi**: in `useNotificationsInbox.ts` (messaggi effimeri) e nei 5 hook commenti recensioni, mostrare nel `showTrackerToast` il `detail` restituito dal server (quando presente) anziché solo un generico errore.

#### C.4 Inviti Incrocio Liste Serie TV (`series_match`)
- [`backend/domains/trackers/service.py`](file:///c:/Users/Fabrizio/Desktop/app/smart/v14/backend/domains/trackers/service.py):
  - `create_series_match_session`:
    - Deduplica `friend_ids` e rifiuta auto-invito (`400`).
    - Verifica in 1 query batch che **tutti** gli invitati siano **amici accettati** di `user_id` (`403`: `"Puoi invitare all'incrocio liste solo i tuoi amici."`).
    - Se `media_list_id` è valorizzato, verifica `MediaList.user_id == user_id` (`404`/`403`).
    - Invia la notifica con `create_system_interaction(...)` mostrando `initiator.username` (non `user_id` numerico).
  - `join_series_match_session`:
    - Se `media_list_id` è valorizzato, verifica `MediaList.user_id == user_id`.
    - Se tra iniziatore e partecipante esiste un blocco (`blocked`), rifiuta con `403`.
    - Invia la notifica di completamento tramite `create_system_interaction(...)`.

#### C.5 Eccezioni Garantite
- **Gruppi Spesa**: `SHOPPING_GROUP_INVITE` e `SHOPPING_GROUP_NEW_LIST` (creati lato server in `shopping/service.py` e `shopping/services/lists.py`) continuano a funzionare tra tutti i membri attivi dello stesso gruppo **anche se non sono amici**.
- **Notifiche di sistema, promemoria e avvisi Admin**: `TASK_REMINDER`, `EVENT_REMINDER`, `TIME_CAPSULE_UNLOCKED`, `SYSTEM_ALERT`, `SystemBroadcast` continuano a essere consegnati senza alcun requisito di amicizia.

---

## 🧪 Strategia di Verifica & Matrice Test Completa

### 1. Test Backend su PostgreSQL 17 (`test-smart`, rollback/dati isolati)
- **Commit A** (`backend/tests/test_v15_9_18_brand_judgments.py`):
  - Isolamento totale tra 2 utenti diversi sullo stesso `(product_id, brand_id)` (`GET /products`, `GET /products/{id}`, `GET /products/{id}/price-insights` in `personal` e `community`).
  - Retrocompatibilità client `v15.9.17`: scrittura via `POST /shopping/products/{id}/brands` e `POST/PATCH /shopping/items` (`brand_notes`) → scrive solo il giudizio personale, **non** modifica `shopping_product_brands.notes`, **non** sovrascrive giudizi altrui.
  - Rimozione giudizio (`notes: null` e `DELETE .../judgment`) + `merge_products` con giudizi di più utenti (anche con conflitto sullo stesso brand).
  - Prova migrazione Alembic `upgrade` + `downgrade` + `upgrade` con `alembic-test.bat` (ruolo non-superuser `vita_test`).
  - Prova reale di `backfill_v15_9_18_brand_judgments.py` (dry-run, `--apply`, gestione riga con autore incerto non assegnata) + `verify_v15_9_18_privacy_prod.py` → `"TUTTO OK"`.
- **Commit B** (`backend/tests/test_v15_9_18_catalog_permissions.py`):
  - Matrice `Utente normale` vs `Admin` su: `POST /suppliers`, `POST /brands`, `PATCH /suppliers/{id}`, `DELETE /suppliers/{id}` (con e senza `as_type=1/2`), `PATCH /products/{id}`, `POST /products/merge`, `DELETE /products/{id}/brands/{brand_id}`, `PATCH /inventory-batches/{id}` con cambio `product_name` (verifica che il prodotto globale NON venga rinominato!).
- **Commit C** (`backend/tests/test_v15_9_18_notifications_privacy.py`):
  - **Matrice completa a 6 profili** (**Proprietario**, **Amico accettato**, **Non-amico / pending**, **Membro gruppo Spesa non-amico**, **Utente bloccato (`status="blocked"`)**, **Admin**) su tutte le azioni:
    1. Idratazione `TASK_REMINDER`, `EVENT_REMINDER`, `SHOPPING_GROUP_NEW_LIST`, commenti recensioni (titolo visibile solo agli aventi diritto; membro gruppo Spesa non-amico vede il titolo lista gruppo!).
    2. `POST /interactions` con tipi di sistema (`SYSTEM_ALERT`, `TASK_REMINDER`, `SHOPPING_GROUP_INVITE`, `*_MENTION`, ecc.) → `403` per utenti normali (e anche per Admin su `POST /interactions`: gli avvisi Admin passano dagli endpoint `/admin/broadcasts`!).
    3. `GET /interactions/{id}` e `DELETE /interactions/{id}` da parte del mittente su `EPHEMERAL_MSG` (`TTL=0`) e su notifica normale → `403`, la copia del destinatario resta intatta e leggibile!
    4. `EPHEMERAL_MSG`: consentito solo tra amici accettati; `403` verso non-amico, `pending`, `blocked`, e anche se il mittente è Admin non amico.
    5. Commenti e `@menzioni` su recensioni `friends_only` vs `private` (Film, Serie, Episodio, Stagione, Libro): consentiti solo ad amici su non-private (e al proprietario sulla propria); `403` su `private` e per non-amici/bloccati; `@menzione` a non-amico o su `private` ignorata silenziosamente senza notifica.
    6. `POST /trackers/series/match/create` & `join`: `403` se anche un solo invitato non è amico o è bloccato; `403`/`404` su `media_list_id` altrui.
    7. **Eccezioni**: creazione nuova lista in gruppo Spesa con membro non-amico genera notifica + titolo idratato; promemoria task/eventi, time capsule e broadcast Admin funzionano senza amicizia.
    8. **Verifica `INVARIATO`**: recensioni `private` di Film e Serie TV continuano a restituire agli amici il voto senza note/commenti/tag; `user_series_progress` e trigger intatti.

### 2. Test Frontend (Vitest + `npm run build` + `checkSync.js`)
- `getBrandJudgmentForDisplay` con nuovi campi strutturati + fallback legacy `notes`.
- Visibilità pulsanti Modifica/Elimina in `SupplierDetailModal`, `MobileSupplierDetailModal`, `BrandDetailModal`, `MobileBrandDetailModal` per `isSuperuser=false` (nascosti) vs `isSuperuser=true` (visibili).
- **Coda offline (`syncEngine`)**: coda `[PATCH /shopping/suppliers/10 (403), POST /shopping/lists/1/items (200)]` → prima rimossa senza loop, toast chiaro con il `detail` del server, seconda eseguita regolarmente, query re-invalidate, coda finale vuota.

---

## 📋 Anteprima "DOPO IL DEPLOY — PASSI OBBLIGATORI"

Dopo `deploy_proxmox.sh` (che applicherà automaticamente le due migrazioni additive `g5b6c7d8e9f0` e `h6c7d8e9f0a1`), saranno previsti 3 passi brevi in PuTTY:
1. **Anteprima (dry-run, sola lettura)**:
   `docker exec vita_backend python -m backend.scripts.backfill_v15_9_18_brand_judgments`
2. **Applicazione con conferma interattiva `SI`**:
   `docker exec -it vita_backend python -m backend.scripts.backfill_v15_9_18_brand_judgments --apply`
3. **Verifica finale in sola lettura** (deve stampare **`TUTTO OK`**):
   `docker exec vita_backend python -m backend.scripts.verify_v15_9_18_privacy_prod`

---

## ✅ Checklist Prestazioni & Robustezza (`docs/PERFORMANCE_GUIDE.md` — Misure Reali su `test-smart`)

- [x] **1. Richieste HTTP all'apertura**: **`0` richieste aggiuntive** su tutte le schermate (Catalogo Prodotti, Dettaglio Prezzi, Negozi/Marche, Notifiche/Campanella, Schede Recensioni). Zero chiamate 1-per-elemento, zero query per modali chiusi (`enabled: isOpen`), `AbortSignal` invariato.
- [x] **2. Query SQL per endpoint**: numero di query **costante `O(1)`** verificato su `test-smart` e test `test_notifications_batch_hydration_constant_queries`:
  - `GET /shopping/products?limit=500`: **`6` SQL fisse** su `285` prodotti (`dana.darc` e `fap_distro`), `+1` sola query batch indicizzata su `shopping_user_brand_judgments`.
  - `GET /shopping/products/{id}/price-insights?scope=personal`: **`6` SQL fisse** con indice `(user_id, product_id)`.
  - `GET /interactions?limit=50`: **`5` SQL** (`dana.darc`, `13` notifiche) / **`4` SQL** (`fap_distro`, `4` notifiche); su `35` notifiche miste di tutte le 7 famiglie `<= 9` SQL fisse (`8` SQL effettive con controllo permessi gruppi Spesa, task, eventi e recensioni).
  - Tutti i nuovi controlli di amicizia usano `IN (...)` batch in 1 query.
- [x] **3. Misure reali con dati `test-smart` (PG17 su LAN Proxmox)**:
  - `dana.darc`: `/interactions?limit=50` = **`43.0 ms`** (`0.65 KB` gzip) | `/shopping/products?limit=500` = **`156.7 ms`** (`21.09 KB` gzip) | `/price-insights` = **`54.3 ms`** (`0.28 KB` gzip).
  - `fap_distro`: `/interactions?limit=50` = **`37.5 ms`** (`0.48 KB` gzip) | `/shopping/products?limit=500` = **`130.9 ms`** (`21.17 KB` gzip) | `/price-insights` = **`52.2 ms`** (`0.28 KB` gzip).
- [x] **4. Prova limite 6 connessioni (APK Android)**: invariate le priorità di rete (`0` nuovi prefetch o chiamate parallele all'avvio); confermato dal test `v15_9_13_2_apk_calendar_fix.test.tsx`.
- [x] **5. Prova server / API esterna lenta o assente**: su offline → accodamento e, al rientro online, gestione esplicita `403` in `syncEngine.ts` (verificata sia su `PATCH/DELETE /shopping/suppliers` sia su `POST /interactions` dopo rimozione amicizia offline) con rimozione dalla coda, toast chiaro in italiano, riallineamento UI e zero blocchi della coda. Zero falsi `"0"`, zero caricamenti infiniti, `0px` layout shift.
- [x] **6. Database, Segreti & Post-Deploy**:
  - Entrambe le migrazioni `g5b6c7d8e9f0` e `h6c7d8e9f0a1` **solo additive**, compatibili con rollback e testate con ciclo completo `downgrade f4a5b6c7d8e9 -> upgrade head` con ruolo non privilegiato `vita_test` via `alembic-test.bat`.
  - `python scripts/scan_secrets.py --all-tracked` = **`0` segreti**.
  - Sezione **`"DOPO IL DEPLOY — PASSI OBBLIGATORI"`** con dry-run, `--apply` (conferma `"SI"`) e verifica sola lettura **`"TUTTO OK"`** (`63` tabelle, `alembic_version = h6c7d8e9f0a1`).

---

## 🔎 Appendice — Comando PuTTY di Verifica in Sola Lettura su Produzione (`family-smart`)

Comando di sola lettura (`SELECT` puro, nessuna password in CLI, nessuna modifica al DB) per verificare in produzione sia i giudizi sulle marche (punto A.3) sia amicizie, coppie di interazioni e inviti Serie TV (punto C.6):

```bash
docker exec -i vita_backend python - <<'PY'
from sqlalchemy import text
from backend.core.database import SessionLocal

with SessionLocal() as db:
    print("=== 1) GIUDIZI MARCHE IN PRODUZIONE ===")
    for r in db.execute(text("""
        SELECT pb.id, p.name_normalized AS product, s.name_normalized AS brand,
               pb.notes, pb.created_at, pb.updated_at,
               (SELECT string_agg(DISTINCT u.username, ',' ORDER BY u.username)
                FROM inventory_batch b JOIN users u ON u.id = COALESCE(b.purchased_by_user_id, b.created_by_user_id)
                WHERE b.product_id = pb.product_id AND b.brand_id = pb.brand_id AND b.deleted_at IS NULL) AS batch_users,
               (SELECT u.username
                FROM inventory_batch b JOIN users u ON u.id = COALESCE(b.purchased_by_user_id, b.created_by_user_id)
                WHERE b.product_id = pb.product_id AND b.brand_id = pb.brand_id AND b.deleted_at IS NULL
                ORDER BY b.created_at DESC, b.id DESC LIMIT 1) AS last_batch_user
        FROM shopping_product_brands pb
        JOIN shopping_products p ON p.id = pb.product_id
        JOIN shopping_suppliers s ON s.id = pb.brand_id
        WHERE pb.notes IS NOT NULL AND btrim(pb.notes) <> ''
        ORDER BY pb.id
    """)).fetchall():
        print(dict(r._mapping))

    print("\n=== 2) AMICIZIE ===")
    for r in db.execute(text("""
        SELECT u1.username AS req, u2.username AS addr, f.status
        FROM friendships f
        JOIN users u1 ON u1.id = f.requester_id
        JOIN users u2 ON u2.id = f.addressee_id
        ORDER BY f.id
    """)).fetchall():
        print(dict(r._mapping))

    print("\n=== 3) COPPIE INTERAZIONI (CON STATO AMICIZIA) ===")
    for r in db.execute(text("""
        SELECT ua.username AS author, ur.username AS recipient, i.interaction_type, count(*) AS cnt,
               min(i.created_at) AS first_at, max(i.created_at) AS last_at,
               EXISTS (
                   SELECT 1 FROM friendships f
                   WHERE f.status = 'accepted'
                     AND ((f.requester_id = i.author_id AND f.addressee_id = i.recipient_id)
                       OR (f.requester_id = i.recipient_id AND f.addressee_id = i.author_id))
               ) AS are_friends
        FROM interactions i
        LEFT JOIN users ua ON ua.id = i.author_id
        LEFT JOIN users ur ON ur.id = i.recipient_id
        WHERE i.author_id IS NOT NULL AND i.author_id <> i.recipient_id
        GROUP BY ua.username, ur.username, i.interaction_type, i.author_id, i.recipient_id
        ORDER BY are_friends ASC, i.interaction_type, cnt DESC
    """)).fetchall():
        print(dict(r._mapping))

    print("\n=== 4) INVITI INCROCIO SERIE TV ===")
    for r in db.execute(text("""
        SELECT s.id AS sid, ui.username AS initiator, up.username AS participant, p.status,
               EXISTS (
                   SELECT 1 FROM friendships f
                   WHERE f.status = 'accepted'
                     AND ((f.requester_id = s.initiator_id AND f.addressee_id = p.user_id)
                       OR (f.requester_id = p.user_id AND f.addressee_id = s.initiator_id))
               ) AS are_friends
        FROM series_match_sessions s
        JOIN series_match_participants p ON p.session_id = s.id
        LEFT JOIN users ui ON ui.id = s.initiator_id
        LEFT JOIN users up ON up.id = p.user_id
        WHERE s.initiator_id <> p.user_id
        ORDER BY s.id
    """)).fetchall():
        print(dict(r._mapping))
PY
```
