# Catalogo dei Domini Applicativi Backend

Il backend di **Vita** è composto da **29 domini modulari** sotto [`backend/domains/`](file:///c:/Users/Fabrizio/Desktop/app/smart/v14/backend/domains), ciascuno responsabile di uno specifico ambito funzionale.

---

## 📋 Elenco Completo dei Domini (29)

| Dominio | Directory | Descrizione e Responsabilità |
| :--- | :--- | :--- |
| **`admin`** | `backend/domains/admin` | Pannello e API riservate ai SuperUser (utenti, diagnostica, broadcast, cataloghi media, piattaforme). |
| **`analytics`** | `backend/domains/analytics` | Metriche, storici prezzi fornitori e statistiche di acquisto. |
| **`audit`** | `backend/domains/audit` | Tracciamento e logging delle attività condivise di sistema (`SharedActivityLog`). |
| **`auth`** | `backend/domains/auth` | Login, refresh token JWT, registrazione, logout e cambio password (hashing **Argon2**). |
| **`bingo`** | `backend/domains/bingo` | Griglia obiettivi annuali 5×5 (25 celle per anno) con rotazione e timbri personalizzati. |
| **`catalogs`** | `backend/domains/catalogs` | Lettura e amministrazione dei cataloghi di configurazione e codici tipizzati. |
| **`categories`** | `backend/domains/categories` | Categorie personalizzabili per utente (Task, Eventi, Abitudini, Mood). |
| **`config`** | `backend/domains/config` | Parametri applicativi chiave-valore (`Config`) e codici di registro (`ConfigCode`). |
| **`countdowns`** | `backend/domains/countdowns` | Timer, scadenze future, immagini personalizzate e calcolo giorni rimanenti. |
| **`events`** | `backend/domains/events` | Eventi di calendario singoli o ricorrenti (motore RRULE) e promemoria. |
| **`feedback`** | `backend/domains/feedback` | Segnalazione bug, suggerimenti e feedback in-app con screenshot e gestione stato admin. |
| **`google_calendar`** | `backend/domains/google_calendar` | Integrazione OAuth 2.0 e sincronizzazione bidirezionale/import eventi con Google Calendar. |
| **`habits`** | `backend/domains/habits` | Monitoraggio abitudini, periodi di validità, target e log giornalieri. |
| **`horoscope`** | `backend/domains/horoscope` | Parser self-hosted dell'oroscopo in italiano (modulo pronto e attualmente in pausa). |
| **`media`** | `backend/domains/media` | Upload centralizzato, conversione/ottimizzazione WebP e archiviazione allegati in `/uploads`. |
| **`monthly_entries`** | `backend/domains/monthly_entries` | Pianificazione mensile, bilancio emotivo e retrospettive di fine mese. |
| **`notifications`** | `backend/domains/notifications` | Notifiche permanenti unificate (`Interaction`), messaggi effimeri, broadcast e token push FCM. |
| **`planning`** | `backend/domains/planning` | Pianificazione giornaliera strutturata (*Daily Entries*: obiettivo del giorno, priorità, note). |
| **`quotes`** | `backend/domains/quotes` | Archivio citazioni personali/globali, autori e selezione sincronizzata della citazione del giorno. |
| **`shopping`** | `backend/domains/shopping` | Liste spesa collaborative, gruppi, articoli, catalogo prodotti, marchi/fornitori e lotti prezzi. |
| **`social`** | `backend/domains/social` | Amicizie, inviti ricevuti/inviati, ricerca utenti e permessi social tra profili. |
| **`sync`** | `backend/domains/sync` | Payload aggregati per viste Giorno, Settimana, Mese e recap mensile. |
| **`system_boot`** | `backend/domains/system_boot` | Guard di avvio (`system_boot_guard`), verifica schema, migrazioni iniziali e creazione SuperUser. |
| **`tasks`** | `backend/domains/tasks` | Attività, priorità, scadenze, promemoria, legame eventi e sotto-task gerarchici anti-ciclo. |
| **`time_capsules`** | `backend/domains/time_capsules` | Lettere al futuro cifrate at-rest (Fernet) e occultate lato server fino a `unlock_at`. |
| **`trackers`** | `backend/domains/trackers` | Tracker Serie TV, Film e Libri (riepiloghi 1:1, diario paginato a cursore, statistiche, liste, match e import Bingers/Letterboxd). |
| **`users`** | `backend/domains/users` | Profilo utente, avatar, preferenze personali e obiettivi numerici annuali. |
| **`weather`** | `backend/domains/weather` | Previsioni meteo a 16 giorni, geocoding città e dati astronomici/storici via Open-Meteo. |
| **`yearly_entries`** | `backend/domains/yearly_entries` | Visione annuale, obiettivi macro e retrospettive di fine anno (*Year Review*). |

---

## 🧱 Convenzione di Struttura File di Dominio

```text
backend/domains/<nome_dominio>/
├── __init__.py        # Export puliti del dominio
├── models.py          # Modelli SQLAlchemy
├── schemas.py         # DTO Pydantic v2
├── repository.py      # Query e accesso al database (batch O(1), zero N+1)
├── service.py         # Logica di business e regole applicative (+ eventuale seeder)
└── router.py          # Endpoint HTTP FastAPI
```
