# Guida Installazione e Compilazione APK Android (con Tailscale Integrato)

Questa guida illustra il funzionamento dell'applicazione Android **Vita**, come installarla sullo smartphone e come ricompilarla.

---

## 📱 1. Come Installare l'APK sullo Smartphone

Il file APK pronto per l'installazione viene generato nella cartella **`apk/`** del progetto (e sincronizzato automaticamente su Google Drive se configurato):
👉 [`apk/vita.apk`](file:///c:/Users/Fabrizio/Desktop/app/smart/v14/apk/vita.apk) (oppure la specifica versione versionata `apk/vita-vX.Y.Z.apk`).

### Passaggi:
1. **Trasferimento del file**:
   - Scarica `vita-vX.Y.Z.apk` dalla cartella Google Drive condivisa (o dal popup di aggiornamento in-app) oppure trasferisci `apk/vita.apk` sullo smartphone.
2. **Installazione**:
   - Fai tap sul file `.apk` scaricato sullo smartphone.
   - Se Android mostra l'avviso di sicurezza, seleziona **"Impostazioni"** e consenti l'installazione da questa sorgente.
   - Tocca **"Installa"** (o **"Aggiorna"**) e infine **"Apri"**.
3. **Primo Accesso (Configurazione Una Tantum)**:
   - Al primissimo avvio, l'applicazione avvia il micro-proxy WireGuard interno (`tsnet`).
   - Verrà aperto automaticamente il browser del telefono con la schermata di login a Tailscale.
   - Effettua l'accesso con l'account Tailscale autorizzato e approva la connessione del dispositivo.
   - Da quel momento le chiavi crittografiche restano nella memoria interna protetta dell'app: **ai successivi avvii l'app si collega automaticamente in background**.

---

## 🔁 2. Come Funziona lo Script `.\build_apk.ps1` (o `.\build_all.ps1`)

Eseguendo nel terminale PowerShell:

```powershell
.\build_apk.ps1
```

(oppure `.\build_all.ps1` per generare in un solo comando sia i container per Proxmox sia l'APK Android), lo script esegue in automatico:

1. **Compilazione Frontend React** (`npm run build:mobile` con Vite): genera la build mobile ottimizzata e verifica l'integrità tramite `checkSync.js`.
2. **Sincronizzazione Asset** (`npx cap sync android`): copia gli asset web aggiornati nei sorgenti Android di Capacitor.
3. **Compilazione Micro-Proxy Tailscale Go** (`tsnetproxy.aar`): aggiorna la libreria nativa WireGuard ARM64 se necessario.
4. **Compilazione e Firma APK Android (Gradle + JDK 21 in Docker)**: compila e firma l'APK con il certificato stabile del progetto.
5. **Salvataggio & Sync Drive**: salva **`apk/vita.apk`** e **`apk/vita-vX.Y.Z.apk`** nella cartella **[`apk/`](file:///c:/Users/Fabrizio/Desktop/app/smart/v14/apk/)** e avvia `scripts/sync_apk_to_drive.ps1`.

> [!NOTE]
> L'unico prerequisito per eseguire `.\build_apk.ps1` o `.\build_all.ps1` è avere **Docker Desktop** avviato sul PC.
