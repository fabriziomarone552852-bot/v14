# Manuale Operativo del Progetto Vita — Guida Dettagliata per Dominio

Il presente documento costituisce il **Manuale Operativo Ufficiale** per la manutenzione, l'estensione e l'esercizio della piattaforma **Vita** (workspace [`c:/Users/Fabrizio/Desktop/app/smart/v14`](file:///c:/Users/Fabrizio/Desktop/app/smart/v14)).  
L'architettura backend è strutturata in **29 domini modulari** sotto [`backend/domains/`](file:///c:/Users/Fabrizio/Desktop/app/smart/v14/backend/domains), ciascuno autonomo nella gestione di modelli, schemi di validazione, repository, servizi di business logic e router HTTP.

---

## 📑 Indice dei Domini

1. [Dominio 1: `auth` (Autenticazione & Sicurezza)](#1-dominio-auth-autenticazione--sicurezza)
2. [Dominio 2: `users` (Gestione Utenti & Profilo)](#2-dominio-users-gestione-utenti--profilo)
3. [Dominio 3: `config` & `catalogs` (Configurazioni & Codici Catalogo)](#3-dominio-config--catalogs-configurazioni--codici-catalogo)
4. [Dominio 4: `categories` (Categorie Personalizzate)](#4-dominio-categories-categorie-personalizzate)
5. [Dominio 5: `tasks` (Attività & Sotto-task)](#5-dominio-tasks-attivit%C3%A0--sotto-task)
6. [Dominio 6: `events` (Calendario & Ricorrenze)](#6-dominio-events-calendario--ricorrenze)
7. [Dominio 7: `habits` (Abitudini, Periodi & Log)](#7-dominio-habits-abitudini-periodi--log)
8. [Dominio 8: `planning` (Daily Entries & Diari)](#8-dominio-planning-daily-entries--diari)
9. [Dominio 9: `monthly_entries` (Pianificazione & Note Mensili)](#9-dominio-monthly_entries-pianificazione--note-mensili)
10. [Dominio 10: `yearly_entries` (Visione & Obiettivi Annuali)](#10-dominio-yearly_entries-visione--obiettivi-annuali)
11. [Dominio 11: `countdowns` (Timer & Scadenze)](#11-dominio-countdowns-timer--scadenze)
12. [Dominio 12: `bingo` (Griglia Obiettivi Annuale 5x5)](#12-dominio-bingo-griglia-obiettivi-annuale-5x5)
13. [Dominio 13: `notifications` (Notifiche In-App)](#13-dominio-notifications-notifiche-in-app)
14. [Dominio 14: `analytics` (Aggregazioni & Storico Prezzi)](#14-dominio-analytics-aggregazioni--storico-prezzi)
15. [Dominio 15: `admin` (Pannello Amministrazione & SuperUser)](#15-dominio-admin-pannello-amministrazione--superuser)
16. [Dominio 16: `audit` (Logging Attività Condivise)](#16-dominio-audit-logging-attivit%C3%A0-condivise)
17. [Dominio 17: `sync` (Sincronizzazione Dashboard Aggregata)](#17-dominio-sync-sincronizzazione-dashboard-aggregata)
18. [Dominio 18: `shopping` (Liste Spesa, Prodotti, Fornitori, Lotti)](#18-dominio-shopping-liste-spesa-prodotti-fornitori-lotti)
19. [Dominio 19: `system_boot` (Diagnostica Avvio & Bootstrap)](#19-dominio-system_boot-diagnostica-avvio--bootstrap)
20. [Dominio 20: `media` (Gestione Immagini & Upload)](#20-dominio-media-gestione-immagini--upload)
21. [Domini 21–28: Moduli Evolutivi (`trackers`, `social`, `quotes`, `time_capsules`, `weather`, `google_calendar`, `feedback`, `horoscope`)](#21-domini-evolutivi-2128)

---

## 🏛️ Standard Architetturali Trasversali

- **Convenzione Nomi Normalizzati**: Tutti i campi descrittivi o nominativi su entità catalogate hanno il suffisso `_normalized` (es. `category_name_normalized`, `name_normalized`, `unit_name_normalized`). Il campo generico `name` non è ammesso.
- **DTO Pydantic**: 
  - Richieste in ingresso: ereditano da `StrictBaseModel` (`extra = "forbid"`).
  - Risposte in uscita: ereditano da `ORMBaseModel` (`from_attributes = True`).
- **Autenticazione**: Bearer Token JWT con Access Token (scadenza breve) e Refresh Token (scadenza lunga) con supporto al cambio password obbligatorio (`must_change_password`).
- **Isolamento Dati**: Ogni entità utente contiene `user_id` o `owner_id` indicizzato e non nullo. I repository forzano sempre il filtro `user_id == current_user.id`.

---

## 1. Dominio `auth` (Autenticazione & Sicurezza)

### Responsabilità
Gestisce il ciclo di vita delle sessioni, la registrazione, l'emissione dei token JWT (Access/Refresh), la validazione delle password tramite **Argon2** (`argon2-cffi` / `PasswordHasher` in [`backend/core/deps.py`](file:///c:/Users/Fabrizio/Desktop/app/smart/v14/backend/core/deps.py)) e la gestione della sicurezza (revoca e blocco token).

### Modelli e Struttura Dati
- Tabella `users` (chiavi di accesso: `username`, `email`, `password_hash`, `is_superuser`, `is_active`, `must_change_password`, `deleted_at`).
- Token JWT stateless (Access Token a breve scadenza + Refresh Token per rinnovo sessione con verifica live su `users`).

### Endpoint Principali
| Metodo | Rotta | Descrizione | Autenticazione |
|---|---|---|:---:|
| `POST` | `/auth/register` | Registrazione nuovo utente | No |
| `POST` | `/auth/login` | Login con credenziali (OAuth2 Password Request Form) | No |
| `POST` | `/auth/refresh` | Rinnovo dell'Access Token tramite Refresh Token valido | No |
| `POST` | `/auth/logout` | Revoca della sessione corrente | Bearer Token |
| `POST` | `/auth/change-password` | Cambio password utente (anche obbligatorio) | Bearer Token |

### Regole Operative
- Le password devono rispettare i criteri di robustezza minimi (almeno 8 caratteri, caratteri alfanumerici e speciali).
- Un utente con `deleted_at IS NOT NULL` non può effettuare il login.

---

## 2. Dominio `users` (Gestione Utenti & Profilo)

### Responsabilità
Visualizzazione e aggiornamento dei dettagli anagrafici, preferenze di notifica, visualizzazione del profilo corrente.

### Modelli
- `User` (`id`, `username`, `email`, `is_superuser`, `status_id`, `created_at`, `updated_at`, `deleted_at`).

### Endpoint Principali
| Metodo | Rotta | Descrizione |
|---|---|---|
| `GET` | `/users/me` | Recupera profilo e metadati dell'utente autenticato |
| `PATCH` | `/users/me` | Aggiorna email, username o impostazioni |
| `GET` | `/users/{id}` | Recupera dettagli utente (con controllo di permessi) |

---

## 3. Dominio `config` & `catalogs` (Configurazioni & Codici Catalogo)

### Responsabilità
Manutenzione delle costanti di sistema (`config`), chiavi applicative e codici tipizzati (`config_codes`) usati come enumeratori arricchiti su DB.

### Modelli
- `Config` (`key`, `value`, `descrizione`, `created_at`, `updated_at`).
- `ConfigCode` (`id`, `code_type`, `code_value`, `code_name`, `display_name`, `sort_order`, `active`, `description`).

### Endpoint Principali
| Metodo | Rotta | Descrizione |
|---|---|---|
| `GET` | `/catalogs/config` | Lettura di tutte le configurazioni attive |
| `GET` | `/catalogs/codes` | Lettura codici catalogo (filtrabili per `code_type`) |
| `PATCH` | `/admin/catalogs/config/{key}` | Modifica valore chiave (Superuser) |
| `POST` | `/admin/catalogs/codes` | Creazione nuovo codice catalogo (Superuser) |

---

## 4. Dominio `categories` (Categorie Personalizzate)

### Responsabilità
Gestione delle categorie utente per la classificazione trasversale di attività, eventi di calendario e abitudini.

### Modelli
- `UserCategory` (`id`, `user_id`, `category_name`, `colore`, `genre` con `CategoryGenre`: `TASKS=1`, `EVENTS=2`, `COMMON=3`, `MOOD=4`, `TAG=5`, `MEDIA_TAG=6`).

### Regole Operative
- Il nome viene normalizzato in minuscolo senza spazi multipli prima del salvataggio.
- Le categorie standard di default vengono generate automaticamente al bootstrap o al primo login dell'utente tramite `seed_default_user_categories_for_user`.

---

## 5. Dominio `tasks` (Attività & Sotto-task)

### Responsabilità
Organizzazione di todo, task pianificati, date di scadenza, priorità (`bassa`, `media`, `alta`), stati di completamento e gerarchie ricorsive con subtask.

### Modelli
- `Task` (`id`, `user_id`, `category_id`, `titolo`, `descrizione`, `fatto`, `priorita`, `data_start`, `data_scadenza`, `data_fatto`, `parent_id`).

### Regole di Business
- **Rilevamento Cicli**: L'assegnazione di `parent_id` controlla l'albero gerarchico per evitare riferimenti circolari infiniti.
- **Transizioni di Stato**: Quando un task passa a `fatto=True`, `data_fatto` viene impostato automaticamente con timestamp UTC corrente.

---

## 6. Dominio `events` (Calendario & Ricorrenze)

### Responsabilità
Gestione degli eventi di calendario a data singola o ricorrenti con motore RRULE (`expand_events_for_range`).

### Modelli
- `Event` (`id`, `user_id`, `category_id`, `titolo`, `descrizione`, `data_inizio`, `data_fine`, `tutto_il_giorno`, `rrule`, `luogo`).

### Regole Operative
- Gli endpoint di lettura range espandono le ricorrenze calcolando le istanze virtuali comprese nell'intervallo `[start_date, end_date]`.

---

## 7. Dominio `habits` (Abitudini, Periodi & Log)

### Responsabilità
Tracking delle abitudini quotidiane, obiettivi di frequenza/target e storico delle esecuzioni.

### Modelli
- `Habit` (`id`, `user_id`, `titolo`, `tipo`, `categoria_id`, `note`, `colore`, `icona`).
- `HabitPeriod` (`id`, `habit_id`, `data_inizio`, `data_fine`, `target`).
- `HabitLog` (`id`, `habit_id`, `data_riferimento`, `valore`, `completato`, `note`).

### Regole Operative
- È garantito il vincolo di unicità `(habit_id, data_riferimento)` per ogni log giornaliero.

---

## 8. Dominio `planning` (Daily Entries & Diari)

### Responsabilità
Pianificazione giornaliera strutturata: Obiettivo del Giorno (`OD`), Priorità (`P1`, `P2`, `P3`), Eventi Positivi (`EP`), Eventi Negativi (`EN`), Note Libere.

### Modelli
- `DailyEntry` (`id`, `user_id`, `data_riferimento`, `tipo`, `testo`, `fatto`, `ordine`).

---

## 9. Dominio `monthly_entries` (Pianificazione & Note Mensili)

### Responsabilità
Gestione degli obiettivi e delle retrospettive a livello di mese (`year`, `month`), inclusi propositi e riflessioni emotive.

### Modelli
- `MonthlyEntry` (`id`, `user_id`, `anno`, `mese`, `tipo`, `testo`, `ordine`).

---

## 10. Dominio `yearly_entries` (Visione & Obiettivi Annuali)

### Responsabilità
Raccoglie la visione a lungo termine e gli obiettivi macro suddivisi per annualità (`anno`).

### Modelli
- `YearlyEntry` (`id`, `user_id`, `anno`, `tipo`, `testo`, `ordine`).

---

## 11. Dominio `countdowns` (Timer & Scadenze)

### Responsabilità
Monitoraggio di eventi con scadenza futura e calcolo automatico dei giorni rimanenti.

### Modelli
- `Countdown` (`id`, `user_id`, `title`, `target_date`, `category_id`, `status`, `notes`).

---

## 12. Dominio `bingo` (Griglia Obiettivi Annuale 5x5)

### Responsabilità
Lavagna 5x5 (esattamente 25 celle) associata a un anno solare, per il tracciamento ludico e visivo dei traguardi personali.

### Modelli
- `BingoCard` (`id`, `user_id`, `year`, `position`, `text`, `is_completed`, `completed_at`).

### Vincoli
- `position` deve essere un intero compreso tra `0` e `24`. Max 25 elementi per combinazione `(user_id, year)`.

---

## 13. Dominio `notifications` (Notifiche, Commenti & Messaggi Unificati — `/interactions`)

### Responsabilità
Sistema unificato per notifiche permanenti di sistema/social, commenti e menzioni `@username` sulle recensioni, messaggi effimeri (*Burn After Reading*), avvisi broadcast globali e token push FCM Android, con paginazione keyset (`before_id`) sullo storico.

### Modelli
- `Interaction` (`id`, `interaction_type`, `author_id`, `recipient_id`, `reference_id`, `content`, `created_at`, `read_at`).
- `SystemBroadcast` (`id`, `title`, `message`, `level`, `show_popup`, `is_active`, `created_at`, `expires_at`, `created_by_id`).
- `DevicePushToken` (`id`, `user_id`, `token`, `platform`, `device_name`, `is_active`, `created_at`, `updated_at`, `last_used_at`).
- `ReminderDispatch` (`id`, `entity_type`, `entity_id`, `occurrence_key`, `target_at`, `sent_at`).

### Endpoint
| Metodo | Rotta | Descrizione |
|---|---|---|
| `GET` | `/interactions` | Lista notifiche/interazioni (`unread_only`, `limit`, cursore `before_id`) |
| `POST` | `/interactions` | Crea commento, menzione o messaggio effimero |
| `GET` | `/interactions/{id}` | Segna l'interazione come letta (e autodistrugge se `EPHEMERAL_MSG`) |
| `DELETE` | `/interactions/{id}` | Elimina manualmente una interazione |
| `GET` | `/interactions/broadcast/active` | Recupera l'eventuale avviso di sistema attivo |
| `GET/POST/DELETE` | `/interactions/push-tokens` | Gestione token push FCM per i dispositivi Android |

---

## 14. Dominio `analytics` (Aggregazioni & Storico Prezzi)

### Responsabilità
Motore analitico per il monitoraggio della spesa, calcolo dei prezzi medi/migliori per fornitore e storico prezzi acquisto dei prodotti.

### Funzioni Core del Service
- `get_supplier_price_summaries(product_id)`: Calcola per ogni fornitore `last_price`, `best_price` e `avg_normal_price` (escludendo le promozioni dal prezzo medio).
- `get_price_history(product_id)`: Ritorna la cronologia ordinata dei lotti acquistati con data, fornitore, prezzo, quantità e flag offerta.

---

## 15. Dominio `admin` (Pannello Amministrazione & SuperUser)

### Responsabilità
Funzionalità ad accesso controllato per i superuser: gestione utenti, reset password centralizzato, disabilitazione e ripristino account.

### Guard di Sicurezza
Tutti gli endpoint di `/admin` sono protetti dalla dependency `deps.require_superuser`.

---

## 16. Dominio `audit` (Logging Attività Condivise)

### Responsabilità
Event sink per la registrazione delle attività critiche di sistema tra i diversi moduli.

### Modelli
- `SharedActivityLog` (`id`, `module_code_id`, `entity_type_id`, `action_type_id`, `entity_id`, `performed_by_user_id`, `created_at`, `payload_before`, `payload_after`).

---

## 17. Dominio `sync` (Sincronizzazione Dashboard Aggregata)

### Responsabilità
Fornisce payload ottimizzati per il bootstrap e il rendering veloce del client frontend, aggregando in una singola chiamata i dati giornalieri, settimanali o mensili.

### Endpoint
- `GET /sync/day?data_riferimento=YYYY-MM-DD`
- `GET /sync/week?start_date=YYYY-MM-DD&end_date=YYYY-MM-DD`
- `GET /sync/month?start_date=YYYY-MM-DD&end_date=YYYY-MM-DD`
- `GET /sync/month-review?year=YYYY&month=MM`

---

## 18. Dominio `shopping` (Liste Spesa, Prodotti, Fornitori, Lotti)

### Responsabilità
Gestione avanzata della spesa collaborativa o privata:
- Liste della spesa con visibilità e stati.
- Catalogo prodotti e fornitori normalizzati.
- Unità di misura standard (`kg`, `pz`, `l`, `g`).
- Lotti di inventario (`InventoryBatch`) per il tracciamento dei prezzi e delle scorte.

---

## 19. Dominio `system_boot` (Diagnostica Avvio & Bootstrap)

### Responsabilità
Gestione degli stati di avvio dell'applicazione, verifica integrità delle tabelle core, migrazioni Alembic e procedura guidata per la creazione del primo SuperUser.

### Stati Possibili (`boot_status`)
- `EMPTY`: Database vuoto, richiede `POST /api/system-boot/run`.
- `LEGACY_SCHEMA_DETECTED`: Tabelle presenti ma metadati assenti, richiede `POST /api/system-boot/metadata/init`.
- `SUPERUSER_REQUIRED`: Schema pronto, richiede `POST /api/system-boot/superuser`.
- `READY`: Sistema completamente operativo, accesso autorizzato all'applicazione.

---

## 20. Dominio `media` (Gestione Immagini & Upload)

### Responsabilità
Gestione centralizzata dell'upload, ottimizzazione (WebP) e archiviazione delle immagini per l'intera applicazione.
Fornisce strumenti lato client per la risoluzione dinamica degli URL sia in ambiente Web che in app Mobile (Capacitor/Tailscale).

### Regole Operative e Standard (Frontend)

Per garantire uniformità in tutte le sezioni dell'app che richiedono il caricamento di immagini (foto profilo, copertine routine, countdown, ecc.), seguire rigorosamente questo pattern:

1. **Service API Standard (mediaService)**:
   - Utilizzare **esclusivamente** `mediaService.uploadImage(file, folder)` importato da `@/api/mediaService`.
   - Il parametro `folder` serve a categorizzare il salvataggio sul server (es. `'profiles'`, `'routines'`, `'countdowns'`).
   - Il metodo si occupa dell'invio come `FormData` all'endpoint `/media/upload`.
   - Il server risponde con l'oggetto contenente l'URL pubblico (es. `{ url: '/uploads/profiles/...webp' }`).

2. **Risoluzione URL Immagini (`resolveImageUrl`)**:
   - Utilizzare **sempre** l'helper `resolveImageUrl(url, fallback)` da `@/utils/imageUtils` prima di passare l'URL a un tag `<img>`.
   - Questo assicura che i percorsi relativi restituiti dal server (`/uploads/...`) vengano correttamente concatenati all'API URL base (fondamentale per far funzionare le immagini su mobile).
   - In caso l'URL sia `null` o assente, passa un fallback (es. `'/default_avatar.png'` che si aspetta di trovarsi in `frontend/public/`).

3. **Pattern UI (Hidden File Input)**:
   - Non usare i classici `<input type="file">` visibili. 
   - L'elemento visibile (es. un `<div>` circolare o la cover) deve reagire all'`onClick` invocando il metodo `.click()` su una `ref` nascosta.
   - Mostrare un'icona di overlay `onHover` (es. icona della macchina fotografica) per far capire all'utente che l'elemento è cliccabile.
   - Prevedere uno stato `isUploadingImage` locale che mostri un `LoadingIcon` mentre la Promise di caricamento è in corso (bloccando ulteriori click).

---

## 21. Domini Evolutivi (21–28)

Oltre ai 20 domini sopra dettagliati (dove il punto 3 accorpa `config` e `catalogs`), completano i **29 domini backend** i seguenti moduli in [`backend/domains/`](file:///c:/Users/Fabrizio/Desktop/app/smart/v14/backend/domains):

- **`trackers`** (`backend/domains/trackers`): Tracker Serie TV, Film e Libri con riepiloghi `1:1` leggeri (`/series/summary`, `/movies/summary`), diario paginato a cursore (`/diary/history`, `/diary/next`), dettagli on-demand con supporto offline 7gg, statistiche SQL `O(1)` in `Europe/Rome`, liste personali, match tra amici e import/export Bingers e Letterboxd.
- **`social`** (`backend/domains/social`): Gestione amicizie, richieste ricevute/inviate, ricerca utenti e permessi social tra profili.
- **`quotes`** (`backend/domains/quotes`): Archivio citazioni personali e globali, autori e selezione sincronizzata della citazione del giorno (`/api/v1/quotes/daily`).
- **`time_capsules`** (`backend/domains/time_capsules`): Capsule del tempo e lettere al futuro cifrate at-rest tramite `Fernet` (`TIME_CAPSULE_SECRET_KEY`) e sigillate lato server fino alla data `unlock_at`.
- **`weather`** (`backend/domains/weather`): Previsioni meteo fino a 16 giorni, geocoding località e dati astronomici/storici tramite Open-Meteo (`/weather/forecast`).
- **`google_calendar`** (`backend/domains/google_calendar`): Integrazione OAuth 2.0 e sincronizzazione eventi con Google Calendar.
- **`feedback`** (`backend/domains/feedback`): Segnalazione bug, idee e suggerimenti in-app con allegati screenshot e gestione stato lato SuperUser.
- **`horoscope`** (`backend/domains/horoscope`): Modulo self-hosted per il recupero dell'oroscopo giornaliero in italiano (predisposto e attualmente disattivato lato UI).

