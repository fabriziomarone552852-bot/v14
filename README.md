# 📅 Smart Agenda

Applicazione per la gestione intelligente dell'agenda personale, impegni, compiti, liste della spesa e tracciamento abitudini.
Il progetto è strutturato con un'architettura moderna **Dual-UI** (Desktop Web + Mobile App nativa Android) supportata da un backend sicuro collegato tramite **Tailscale WireGuard**.

---

## 🏛️ Architettura del Progetto

Il frontend è sviluppato in **React 19 + TypeScript + Vite + Tailwind CSS** e condivide al 100% la logica di business, le chiamate API e l'autenticazione JWT, separando in modo pulito l'interfaccia Desktop da quella Mobile.

```text
frontend/src/
│
├── 🧠 [MODULI CONDIVISI (CORE)]
│   ├── api/                   # Tutte le chiamate HTTP e websocket al server backend
│   ├── context/               # AuthContext (JWT, permessi, utente corrente), DayContext
│   ├── types/                 # Interfacce TypeScript (Eventi, Task, Spesa, Categorie)
│   └── utils/                 # Utility per formattazione date, conversioni, filtri
│
├── 💻 [VISTE DESKTOP WEB] (Visualizzazione classica per browser PC)
│   ├── components/            # AppShellLayout, Sidebar laterale estesa, Navbar PC
│   └── views/                 # HomePage, DayPage, WeekPage, MonthPage, YearPage, ecc.
│
├── 📱 [VISTE MOBILE APP] (Visualizzazione ottimizzata per smartphone Android)
│   └── mobile/
│       ├── components/        # MobileHeader, MobileDrawer, modali e componenti dedicati
│       ├── layouts/           # MobileAppShell.tsx (Layout nativo con supporto Safe-Area)
│       ├── views/             # MobileSettingsView (Hub unico: Profilo, Archivio, Admin, Logout)
│       └── routes/            # MobileRoutes.tsx (Rotte per smartphone)
│
└── 🔀 [ROUTING INTELLIGENTE]
    └── router/AppRouter.tsx   # Rileva se l'app gira su Android (Capacitor) o se è in modalità anteprima PC
```

---

## 📱 Struttura dell'App Mobile

L'applicazione per smartphone è progettata per l'uso ad una mano:

1. **Barra di Navigazione Inferiore (Bottom Bar)** con 3 macro-sezioni:
   - 📅 **Agenda**: vista principale degli appuntamenti e delle attività.
   - 🛒 **Spesa**: gestione liste spesa con checklist touch rapida.
   - ⚙️ **Impostazioni & Altro**: hub unificato che raggruppa:
     - Gestione Profilo e Cambio Password
     - **Archivio Dati** (Task completati, Note, Eventi, Obiettivi, Abitudini, Fornitori, Tag)
     - **Pannello Amministrazione / Superuser** (se admin)
     - Pulsante **Esci (Logout)**
2. **In Alto nella sezione Agenda**:
   - Selettore orizzontale a 4 pulsanti per cambiare al volo tra **Giorno (Day)**, **Settimana (Week)**, **Mese (Month)** e **Anno (Year)**.

---

## 💻 Come Sviluppare e Testare su PC (Senza passare l'APK)

Puoi sviluppare e testare sia l'interfaccia Desktop che quella Mobile direttamente dal browser del tuo computer con **hot-reload istantaneo in meno di 1 secondo**:

1. Apri un terminale nella cartella `frontend/` e avvia il server di sviluppo:
   ```bash
   npm run dev
   ```
2. Apri il browser all'indirizzo `http://localhost:5173`.
3. **Per passare alla vista Mobile**:
   - Clicca sul pulsante **"📱 Vista Mobile"** in basso nella sidebar desktop, oppure aggiungi `?mode=mobile` all'URL.
   - Premi `F12` nel browser e clicca sull'icona dello smartphone (*Toggle Device Toolbar*) per visualizzare l'app nelle dimensioni esatte di un telefono.
4. Ogni modifica salvata nei file della cartella `frontend/src/mobile/` si aggiornerà istantaneamente a schermo.

---

## 📦 Compilazione e Rilascio (Docker NAS & APK Android)

La compilazione dell'APK e delle immagini per il NAS è completamente automatizzata tramite script PowerShell:

### 🌟 Opzione 1: Rilascio Completo (NAS + APK)
```powershell
.\build_all.ps1
```
Compila ed esporta in un unico passaggio sia i container per il NAS (`vxame14_backend.tar` e `vxame14_frontend.tar`), sia l'APK Android (`apk/vita-vX.Y.Z.apk`), sincronizzando in automatico il controllo di versione in-app.

### 📱 Opzione 2: Solo APK Android
```powershell
.\build_apk.ps1
```
Compila solo il pacchetto APK per smartphone salvandolo in **[`apk/`](file:///c:/Users/Fabrizio/Desktop/app/smart/v14/apk/)**.

### 🌐 Opzione 3: Solo Web / NAS
```powershell
.\deploy_build_pc.ps1
```
Compila ed esporta solo le immagini per il NAS preservando la versione dell'APK. (Se usati separatamente per rilasciare entrambi, eseguire prima `build_apk.ps1` e poi `deploy_build_pc.ps1`).

### 🔄 Aggiornamenti In-Place
Tutte le compilazioni utilizzano lo stesso certificato crittografico (`smartagenda.keystore`). Quando installi una nuova versione dell'APK sullo smartphone, Android la riconoscerà automaticamente come un aggiornamento ufficiale, senza dover disinstallare l'app e senza perdere credenziali o dati memorizzati.

---

## 🔒 Connessione Sicura Tailscale (`tsnet`)

L'APK include un micro-proxy WireGuard integrato compilato in Go (`android-tsnet/tsnetproxy.go`):
- All'avvio dell'app, stabilisce un tunnel crittografato direttamente con il MagicDNS del server (`smartagenda.tailf3b58c.ts.net:8181`).
- Utilizza chiamate native `getifaddrs` da libc Bionic per garantire piena compatibilità con i criteri di sicurezza SELinux di Android 11+.
- Le credenziali del nodo vengono salvate nella memoria privata protetta dell'app (`/data/data/com.smartagenda.app/files/tsnet/`).
