# Gestione Ambienti di Esecuzione (Multi-Environment)

Il sistema supporta tre ambienti isolati e distinti (`dev`, `test`, `prod`), ciascuno con il proprio database PostgreSQL target e parametri runtime dedicati.

---

## 🌍 Panoramica degli Ambienti

| Ambiente | `APP_ENV` | Configurazione | Target Server Database | Database | Porta DB | Persistenza | Avvio & Migrazioni |
| :--- | :--- | :--- | :--- | :--- | :---: | :--- | :--- |
| **Sviluppo (`dev`)** | `dev` | `backend/.env.dev` | PostgreSQL locale (Docker) | `family-smart` | `5433` | Locale / Sviluppo | `dev.bat`, `alembic-dev.bat` |
| **Test (`test`)** | `test` | `backend/.env.test` | PostgreSQL 17 su LXC Proxmox (`192.168.11.15`, utente isolato `vita_test`) | `test-smart` | `5432` | Persistente (Test isolato) | `test.bat`, `alembic-test.bat` |
| **Produzione (`prod`)** | `prod` | Variabili container Proxmox ([docker-compose.proxmox.yml](file:///c:/Users/Fabrizio/Desktop/app/smart/v14/docker-compose.proxmox.yml) / `/opt/vita/.env`) | PostgreSQL 17 su LXC Proxmox (`192.168.11.15`) | `family-smart` | `5432` | Persistente (Produzione) | [deploy_proxmox.sh](file:///c:/Users/Fabrizio/Desktop/app/smart/v14/deploy_proxmox.sh) *(migrazioni applicate dal container al deploy)* |

> [!WARNING]
> **Script QNAP Legacy Disattivati**: `prod.bat`, `alembic-prod.bat` e `deploy_nas.sh` puntavano al vecchio ambiente di produzione sul NAS QNAP (`192.168.11.20:5432/family-smart`, dismesso al cutover Proxmox) e sono stati **disattivati intenzionalmente** (escono subito con errore esplicito) per impedire scritture o migrazioni accidentali sul server sbagliato.

> [!IMPORTANT]
> **Isolamento `vita_test` e `REVOKE CONNECT` da `PUBLIC` su PostgreSQL 17 (`192.168.11.15`)**:
> - Sul server `192.168.11.15:5432` coesistono `"family-smart"` (produzione, proprietario `"PostGre"`) e `"test-smart"` (test/benchmark, proprietario `vita_test` con `NOSUPERUSER NOCREATEDB NOCREATEROLE NOINHERIT`).
> - Su **entrambi** i database è stato eseguito **`REVOKE CONNECT, TEMPORARY ON DATABASE ... FROM PUBLIC;`** (`vita_test` non può connettersi né leggere/scrivere alcuna tabella di `"family-smart"`).
> - **Regola per nuovi ruoli PostgreSQL**: poiché `PUBLIC` non concede più `CONNECT`, **qualsiasi futuro ruolo** creato su `192.168.11.15` (es. l'utente di sola lettura `vita_readonly` previsto da `INFRA-005`) dovrà ricevere esplicitamente **`GRANT CONNECT ON DATABASE "family-smart" TO <nome_ruolo>;`** (oltre a `GRANT USAGE ON SCHEMA public` e ai permessi sulle tabelle).

---

## ⚙️ Bootstrap Deterministico delle Variabili d'Ambiente

Il caricamento delle configurazioni avviene all'avvio in modo deterministico tramite [backend/core/env.py](file:///c:/Users/Fabrizio/Desktop/app/smart/v14/backend/core/env.py):

1. `env.py` viene importato in cima a [backend/main.py](file:///c:/Users/Fabrizio/Desktop/app/smart/v14/backend/main.py) prima di qualunque altro modulo.
2. Legge la variabile d'ambiente `APP_ENV` (default `dev`).
3. Carica l'eventuale file `backend/.env.<APP_ENV>` con `override=False` (le variabili già passate al processo o al container Docker hanno **sempre la precedenza**).
4. [backend/core/settings.py](file:///c:/Users/Fabrizio/Desktop/app/smart/v14/backend/core/settings.py) valida e converte i valori in un oggetto tipizzato tramite `Pydantic BaseSettings`.

---

## 🚀 Avvio Rapido & Flussi Operativi

- **Ambiente di Sviluppo Locale (`dev`)**:
  ```cmd
  dev.bat
  ```
  Avvia il backend FastAPI e il frontend Vite (`http://localhost:5173`) usando `APP_ENV=dev`.

- **Ambiente di Test (`test-smart` su PostgreSQL 17 Proxmox — utente isolato `vita_test`)**:
  ```cmd
  test.bat
  ```
  Avvia il backend FastAPI su `http://localhost:8014` (`APP_ENV=test`, collegato a `192.168.11.15:5432/test-smart` tramite il ruolo dedicato non-superuser `vita_test`, senza alcun permesso su `family-smart`) e il frontend Vite su `http://localhost:5173`. Per riallineare `test-smart` a una copia fresca della produzione: `python -m backend.scripts.setup_test_smart_proxmox --refresh`.

- **Ambiente di Produzione (Proxmox `192.168.11.14` + DB `192.168.11.15`)**:
  - Compilazione pacchetti sul PC Windows: `.\build_all.ps1` (Docker `.tar` + APK Android) oppure `.\deploy_build_pc.ps1` (soli `.tar`).
  - Rilascio su Proxmox (`192.168.11.14`): esecuzione di `bash deploy_proxmox.sh`, che verifica prima la presenza di almeno **3 GB liberi** su `/` e `/var/lib/docker`, carica le immagini `vxame14_backend.tar` / `vxame14_frontend.tar`, allinea lo schema sul PostgreSQL 17 di produzione (`192.168.11.15:5432/family-smart`), avvia i servizi di `docker-compose.proxmox.yml` e, a health check superato, pulisce le sole immagini `<none>` senza tag (`docker image prune -f`, mai `-a`) stampando `df -h /` (vedi comando di emergenza in [MIGRAZIONE_PROXMOX.md](file:///c:/Users/Fabrizio/Desktop/app/smart/v14/docs/MIGRAZIONE_PROXMOX.md)).

---

## 🗄️ Gestione Migrazioni Database (Alembic)

- **Sviluppo**: `alembic-dev.bat upgrade head`
- **Test (`test-smart`)**: `alembic-test.bat upgrade head` *(usato anche per generare e collaudare nuove revisioni)*
- **Produzione (`family-smart` su Proxmox)**: **nessuno script `.bat` da Windows** — le migrazioni vengono eseguite automaticamente dal container `vita_backend` durante il deploy su Proxmox (`deploy_proxmox.sh` / entrypoint container). Ogni migrazione deve essere additiva e retrocompatibile con la versione backend precedente (regola Expand/Contract in [AGENTS.md](file:///c:/Users/Fabrizio/Desktop/app/smart/v14/AGENTS.md)).
