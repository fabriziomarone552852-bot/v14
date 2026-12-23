# Architettura Applicativa: Vita (ex Smart Agenda)

## 📌 Panoramica del Sistema

**Vita** è una piattaforma full-stack Web & Mobile (Android Capacitor) progettata secondo l'architettura **Monolite Modulare (Domain-Driven Design)** per garantire manutenibilità, isolamento delle responsabilità, reattività a `0ms` sul client e scalabilità su librerie grandi.

```text
 ┌─────────────────────────────────────────────────────────────────┐
 │              Frontend Web & Mobile (React 19 + TS)              │
 │   Vite + TailwindCSS 4 + TanStack Query v5 + IndexedDB + Cap 8  │
 └────────────────────────────────┬────────────────────────────────┘
                                  │ HTTP / REST API (JSON + GZip)
                                  ▼
 ┌─────────────────────────────────────────────────────────────────┐
 │                    Backend FastAPI (Python)                     │
 │        system_boot_guard + CORS + GZipMiddleware + JWT          │
 ├─────────────────────────────────────────────────────────────────┤
 │                 29 Domini Modulari Indipendenti                 │
 │  [admin, analytics, audit, auth, bingo, catalogs, categories,   │
 │   config, countdowns, events, feedback, google_calendar,        │
 │   habits, horoscope, media, monthly_entries, notifications,     │
 │   planning, quotes, shopping, social, sync, system_boot, tasks, │
 │   time_capsules, trackers, users, weather, yearly_entries]      │
 └────────────────────────────────┬────────────────────────────────┘
                                  │ SQLAlchemy 2.x (ORM & Core) + psycopg3
                                  ▼
 ┌─────────────────────────────────────────────────────────────────┐
 │                       PostgreSQL Server                         │
 │  (Dev locale, Test Proxmox PG 17 test-smart, Prod Proxmox PG17) │
 └─────────────────────────────────────────────────────────────────┘
```

---

## 🏛️ Layer Architetturali per ciascun Dominio

I domini in [`backend/domains/`](file:///c:/Users/Fabrizio/Desktop/app/smart/v14/backend/domains) separano le responsabilità nei seguenti layer:

1. **`models.py` (Persistence Layer)**:
   - Definisce le entità ORM mappate sulle tabelle PostgreSQL.
   - Tutti i modelli ereditano dalla classe dichiarativa condivisa `Base` ([backend/core/database.py](file:///c:/Users/Fabrizio/Desktop/app/smart/v14/backend/core/database.py)) e vengono registrati centralmente in [backend/core/models.py](file:///c:/Users/Fabrizio/Desktop/app/smart/v14/backend/core/models.py).

2. **`schemas.py` (Validation & Serialization Layer)**:
   - Definisce i Data Transfer Objects (DTO) tramite **Pydantic v2** (con serializzazione diretta `TypeAdapter.dump_json` sugli endpoint ad alto volume).

3. **`repository.py` / Loader Core (Data Access Layer)**:
   - Incapsula le query SQL tramite SQLAlchemy 2.x (ORM per CRUD puntuali, SQLAlchemy Core scalare e query batch `O(1)` per riepiloghi, diari paginati a cursore keyset e statistiche).

4. **`service.py` (Business Logic Layer)**:
   - Contiene la logica di business, i calcoli sui confini temporali (`Europe/Rome` convertiti in UTC in Python), le validazioni di dominio e gli eventuali seeder (`@register_seeder`).

5. **`router.py` (Presentation / HTTP Layer)**:
   - Espone gli endpoint HTTP FastAPI, applica i controlli di autenticazione/permessi e delega a `service.py`.

Per l'elenco descrittivo di tutti i 29 domini, consulta [`docs/DOMAINS.md`](file:///c:/Users/Fabrizio/Desktop/app/smart/v14/docs/DOMAINS.md).

---

## 🔒 Sicurezza ed Autenticazione

- **Password Hashing**: Utilizza **Argon2** (`argon2-cffi`, configurato tramite `PasswordHasher` in [backend/core/deps.py](file:///c:/Users/Fabrizio/Desktop/app/smart/v14/backend/core/deps.py)) per l'hashing sicuro delle password utente.
- **Cifratura Capsule Temporali**: Contenuto delle lettere al futuro cifrato at-rest tramite **Fernet** ([backend/domains/time_capsules/crypto.py](file:///c:/Users/Fabrizio/Desktop/app/smart/v14/backend/domains/time_capsules/crypto.py)) e mai esposto dalle API prima di `unlock_at`.
- **JWT Token & Password Policy**:
  - Access Token a scadenza breve + Refresh Token rotativo con coda anti-race nel client ([frontend/src/api/client.ts](file:///c:/Users/Fabrizio/Desktop/app/smart/v14/frontend/src/api/client.ts)).
  - Gestione del cambio password obbligatorio (`must_change_password=True`) al primo accesso.
