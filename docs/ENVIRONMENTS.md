# Gestione Ambienti di Esecuzione (Multi-Environment)

Il sistema supporta tre ambienti isolati e distinti (`dev`, `test`, `prod`), ciascuno con il proprio database PostgreSQL target e parametri runtime dedicati.

---

## 🌍 Panoramica degli Ambienti

| Ambiente | `APP_ENV` | Configurazione | Target Server Database | Database | Porta DB | Persistenza | Avvio & Migrazioni |
| :--- | :--- | :--- | :--- | :--- | :---: | :--- | :--- |
| **Sviluppo (`dev`)** | `dev` | `backend/.env.dev` | PostgreSQL locale (Docker) | `family-smart` | `5433` | Locale / Sviluppo | `dev.bat`, `alembic-dev.bat` |
| **Test (`test`)** | `test` | `backend/.env.test` | PostgreSQL su NAS QNAP (`192.168.11.20`) | `test-smart` | `5432` → **`5433`** *(nuovo container PG 17 isolato)* | Persistente (Test) | `test.bat`, `alembic-test.bat` |
| **Produzione (`prod`)** | `prod` | Variabili container Proxmox ([docker-compose.proxmox.yml](file:///c:/Users/Fabrizio/Desktop/app/smart/v14/docker-compose.proxmox.yml) / `/opt/vita/.env`) | PostgreSQL 17 su LXC Proxmox (`192.168.11.15`) | `family-smart` | `5432` | Persistente (Produzione) | [deploy_proxmox.sh](file:///c:/Users/Fabrizio/Desktop/app/smart/v14/deploy_proxmox.sh) *(migrazioni applicate dal container al deploy)* |

> [!WARNING]
> **Script QNAP Legacy Disattivati**: `prod.bat`, `alembic-prod.bat` e `deploy_nas.sh` puntavano al vecchio ambiente di produzione sul NAS QNAP (`192.168.11.20:5432/family-smart`, dismesso al cutover Proxmox) e sono stati **disattivati intenzionalmente** (escono subito con errore esplicito) per impedire scritture o migrazioni accidentali sul server sbagliato.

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

- **Ambiente di Test (`test-smart` su QNAP)**:
  ```cmd
  test.bat
  ```
  Avvia il backend FastAPI su `http://localhost:8014` (`APP_ENV=test`, collegato a `test-smart` sul QNAP, in transizione dal vecchio PG 11 `:5432` al nuovo container isolato PostgreSQL 17 `:5433`) e il frontend Vite su `http://localhost:5173`.

- **Ambiente di Produzione (Proxmox `192.168.11.14` + DB `192.168.11.15`)**:
  - Compilazione pacchetti sul PC Windows: `.\build_all.ps1` (Docker `.tar` + APK Android) oppure `.\deploy_build_pc.ps1` (soli `.tar`).
  - Rilascio su Proxmox (`192.168.11.14`): esecuzione di `bash deploy_proxmox.sh`, che carica le immagini `vxame14_backend.tar` / `vxame14_frontend.tar`, avvia i servizi definiti in `docker-compose.proxmox.yml` e allinea lo schema sul PostgreSQL 17 di produzione (`192.168.11.15:5432/family-smart`).

---

## 🗄️ Gestione Migrazioni Database (Alembic)

- **Sviluppo**: `alembic-dev.bat upgrade head`
- **Test (`test-smart`)**: `alembic-test.bat upgrade head` *(usato anche per generare e collaudare nuove revisioni)*
- **Produzione (`family-smart` su Proxmox)**: **nessuno script `.bat` da Windows** — le migrazioni vengono eseguite automaticamente dal container `vita_backend` durante il deploy su Proxmox (`deploy_proxmox.sh` / entrypoint container). Ogni migrazione deve essere additiva e retrocompatibile con la versione backend precedente (regola Expand/Contract in [AGENTS.md](file:///c:/Users/Fabrizio/Desktop/app/smart/v14/AGENTS.md)).
