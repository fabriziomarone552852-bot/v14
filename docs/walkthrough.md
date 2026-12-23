# Report Storico Collaudo Operativo Iniziale (19 Domini Core → Oggi 29 Domini)

> [!NOTE]
> Documento storico del collaudo iniziale sui primi **19 domini core** del progetto **Vita**. L'architettura attuale comprende **29 domini modulari** completi e documentati in [`docs/DOMAINS.md`](file:///c:/Users/Fabrizio/Desktop/app/smart/v14/docs/DOMAINS.md) e [`docs/ARCHITECTURE.md`](file:///c:/Users/Fabrizio/Desktop/app/smart/v14/docs/ARCHITECTURE.md).

---

## Tabella di Riepilogo e Stato di Certificazione (Nucleo Originario)

| # | Dominio | Tipo / Ambito | Stato Collaudo | Note / Correzioni Effettuate |
|---|---|---|:---:|---|
| **1** | [`auth`](file:///c:/Users/Fabrizio/Desktop/app/smart/v14/backend/domains/auth) | Autenticazione JWT / Refresh / Password | **100% ✅** | Flusso token JWT, hashing Argon2 (`argon2-cffi`), refresh |
| **2** | [`users`](file:///c:/Users/Fabrizio/Desktop/app/smart/v14/backend/domains/users) | Gestione Utenti & Profilo | **100% ✅** | Normalizzazione campi, profilo, cambio password |
| **3** | [`catalogs` / `config`](file:///c:/Users/Fabrizio/Desktop/app/smart/v14/backend/domains/config) | Configurazione Sistema & Codici | **100% ✅** | `config`, `config_codes`, validazione chiavi, caching |
| **4** | [`categories`](file:///c:/Users/Fabrizio/Desktop/app/smart/v14/backend/domains/categories) | Categorie Personalizzate Utente | **100% ✅** | Normalizzazione nomi, isolamento per `user_id` e `genre` |
| **5** | [`tasks`](file:///c:/Users/Fabrizio/Desktop/app/smart/v14/backend/domains/tasks) | Task & Subtask | **100% ✅** | Transizioni di stato, scadenze, popolamento categorie |
| **6** | [`events`](file:///c:/Users/Fabrizio/Desktop/app/smart/v14/backend/domains/events) | Calendario & Eventi Ricorrenti | **100% ✅** | Espansione serie temporali, calcolo range ricorrenze |
| **7** | [`habits`](file:///c:/Users/Fabrizio/Desktop/app/smart/v14/backend/domains/habits) | Abitudini, Periodi & Log Giornalieri | **100% ✅** | Log unici giornalieri, periodi di validità |
| **8** | [`planning`](file:///c:/Users/Fabrizio/Desktop/app/smart/v14/backend/domains/planning) | Daily Entries (OD, Priorità, Note) | **100% ✅** | Tipologie giornaliere, note, vincoli univocità |
| **9** | [`monthly_entries`](file:///c:/Users/Fabrizio/Desktop/app/smart/v14/backend/domains/monthly_entries) | Obiettivi & Note Mensili | **100% ✅** | Range mese/anno, note e retrospettive |
| **10** | [`yearly_entries`](file:///c:/Users/Fabrizio/Desktop/app/smart/v14/backend/domains/yearly_entries) | Visione Annuale | **100% ✅** | Raggruppamento per anno e tipologia |
| **11** | [`countdowns`](file:///c:/Users/Fabrizio/Desktop/app/smart/v14/backend/domains/countdowns) | Eventi a Scadenza & Giorni Mancanti | **100% ✅** | Corrette route radice router (`""` vs `"/"`), calcolo giorni |
| **12** | [`bingo`](file:///c:/Users/Fabrizio/Desktop/app/smart/v14/backend/domains/bingo) | Griglia Obiettivi Annuali (5x5) | **100% ✅** | Vincolo 25 celle, transizioni completamento |
| **13** | [`notifications`](file:///c:/Users/Fabrizio/Desktop/app/smart/v14/backend/domains/notifications) | Notifiche & Interazioni In-App (`/interactions`) | **100% ✅** | Repository, service, router, push FCM e cursore `before_id` |
| **14** | [`analytics`](file:///c:/Users/Fabrizio/Desktop/app/smart/v14/backend/domains/analytics) | Aggregazione Storico Prezzi Shopping | **100% ✅** | Allineato `get_price_history` per compatibilità frontend |
| **15** | [`admin`](file:///c:/Users/Fabrizio/Desktop/app/smart/v14/backend/domains/admin) | Pannello Amministrazione & SuperUser | **100% ✅** | Guard `require_superuser`, gestione utenti, diagnostica |
| **16** | [`audit`](file:///c:/Users/Fabrizio/Desktop/app/smart/v14/backend/domains/audit) | Logging Attività Inter-Modulo | **100% ✅** | Event sink passivo, schema DB e modello SQLAlchemy verificati |
| **17** | [`sync`](file:///c:/Users/Fabrizio/Desktop/app/smart/v14/backend/domains/sync) | Sincronizzazione Aggregata (Day/Week/Month) | **100% ✅** | Corretto cast tipi timestamp in query SQL recap mensile |
| **18** | [`shopping`](file:///c:/Users/Fabrizio/Desktop/app/smart/v14/backend/domains/shopping) | Liste Spesa, Prodotti, Fornitori, Lotti | **100% ✅** | Normalizzazione, isolamento liste, storico acquisti |
| **19** | [`system_boot`](file:///c:/Users/Fabrizio/Desktop/app/smart/v14/backend/domains/system_boot) | Bootstrap Sistema, Migrazioni, Superuser | **100% ✅** | Diagnosi `READY`/`SUPERUSER_REQUIRED`, blocco duplicazione |
