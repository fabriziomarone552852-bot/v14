# Guida al Versioning e Rilascio di Smart Agenda

Questo documento definisce la procedura standard e automatica per l'aggiornamento di versione dell'applicazione, la gestione collaborativa su più chat contemporanee (Multi-Chat Workflow), la sincronizzazione del Changelog e la generazione dei pacchetti APK/Docker.

---

## 📌 1. Single Source of Truth & Stato di Pubblicazione (`published`)

La versione e lo storico sono gestiti centralmente in:
1. `frontend/package.json` -> chiave `"version": "X.Y.Z"`
2. `frontend/src/data/changelogs/v<MAJOR>.ts` (es. `v15.ts`, `v14.ts`, `v13.ts`) -> suddivisi per Major version e aggregati centralmente in `frontend/src/data/changelogData.ts` nell'array `CHANGELOG_HISTORY`.

Ogni voce di `CHANGELOG_HISTORY` possiede una proprietà booleana fondamentale:
- **`published: false`**: La versione è attualmente **in sviluppo / bozza** (non ancora rilasciata con un build APK o deploy sul server).
- **`published: true`**: La versione è stata **ufficialmente pubblicata e rilasciata**.

---

## 🔄 2. Multi-Chat Workflow (Lavorare con più chat contemporaneamente)

Quando si lavora contemporaneamente su più chat o sessioni diverse prima di un rilascio, per evitare di aumentare continuamente e frammentare la versione ad ogni singolo prompt:

### Regola per l'Assistente AI:
1. **Controllare `CHANGELOG_HISTORY[0].published`**:
   - **Se `published: false`**: Significa che c'è già una versione in fase di sviluppo aperta. **NON** aumentare la versione in `package.json` e **NON** creare una nuova voce. L'assistente deve semplicemente **aggiungere o unire** i propri punti (`features`, `improvements`, `fixes`, `highlights`) all'interno dell'oggetto in cima.
   - **Se `published: true`**: Significa che l'ultima versione è stata già rilasciata. L'assistente deve calcolare il nuovo numero SemVer (`MAJOR.MINOR.PATCH`), aggiornare `"version"` in `frontend/package.json` e creare una nuova voce in cima con **`published: false`**.
     - **PATCH (`X.Y.Z+1`)**: Correzioni di bug, fix di layout (UI/UX), piccoli aggiustamenti e refactoring minori invisibili all'utente.
     - **MINOR (`X.Y+1.0`)**: Nuove funzionalità aggiunte a *sezioni già esistenti*, nuovi componenti, nuove viste secondarie o aggiunte importanti ma retrocompatibili all'interno di moduli attuali.
     - **MAJOR (`X+1.0.0`)**: **Intere nuove MACRO-SEZIONI o moduli portanti** (es. l'aggiunta del modulo Shopping, della sezione Media/Serie TV, ecc. definiti come "Passo Fondamentale" nel Backlog), grandi riscritture architetturali o breaking changes. Se si introduce un intero nuovo dominio nell'app, è SEMPRE Major.

---

## 🛠️ 3. Struttura della Voce Changelog

```typescript
{
  id: 'v14.0.1',
  version: '14.0.1',
  date: 'Settembre 2026',
  title: 'Titolo sintetico dell\'aggiornamento',
  isLatest: true,
  published: false, // Diventerà true in automatico con build_apk o deploy
  highlights: [
    'Sintesi del miglioramento 1',
    'Sintesi del miglioramento 2',
  ],
  features: [
    'Descrizione nuova funzione...',
  ],
  improvements: [
    'Descrizione miglioramento...',
  ],
  fixes: [
    'Risolto problema di...',
  ],
}
```

---

## 🚀 4. Pubblicazione Automatica (Le 3 Modalità di Build)

L'applicazione utilizza una **versione unica per tutto l'ecosistema Vita** (`package.json`, `version.json`, Web e APK Android). Quando hai completato le modifiche e vuoi rilasciare l'aggiornamento, hai a disposizione 3 script PowerShell:

### 🌟 1. Compilazione Unificata Totale (Consigliata) — `.\build_all.ps1`
Esegui:
```powershell
.\build_all.ps1
```
Lo script:
1. Verifica in pre-flight (prima di toccare file) la presenza di `frontend/android/keystore.properties` e `frontend/android/app/smartagenda.keystore`, l'assenza di segreti nei layer di `apk-builder` e che il nuovo `versionCode` sia **strettamente maggiore** del precedente (`apkVersionCode` in `version.json` e `aapt2 dump badging` su `apk/*.apk`), fermandosi subito in caso contrario.
2. Salva uno snapshot pre-build di changelog, `version.json` e cartella `apk/`: **se qualsiasi passo della build, della copia o del caricamento su Drive si interrompe o fallisce**, il blocco `finally` ripristina automaticamente lo stato precedente (`published: false`, `apkVersion` e `apkVersionCode` invariati), evitando sia versioni segnate pubblicate senza APK disponibile sia salti di `versionCode` al lancio successivo.
3. Allinea changelog (`published: true`) e `version.json` (`version`, `apkVersion`, `serverVersion` e `apkVersionCode` incrementato di `+1`, es. `15 → 16`) per incorporarli nei bundle compilati.
4. Compila ed esporta i container Docker per il server Proxmox (`vxame14_backend.tar` e `vxame14_frontend.tar`).
5. Compila l'APK Android in modalità **`release` (`assembleRelease`, non `debuggable`)** montando `keystore.properties` e `smartagenda.keystore` in sola lettura (`:ro`), verifica certificato (`apksigner`), `versionCode` (`aapt2`) e `version.json` interno, salva [`apk/vita-vX.Y.Z.apk`](file:///c:/Users/Fabrizio/Desktop/app/smart/v14/apk/) e lo carica su Google Drive.
6. Opzioni aggiuntive:
   - `.\build_all.ps1 -DryRunDrive` (o `.\build_apk.ps1 -DryRunDrive`): esegue l'intero flusso con caricamento su Google Drive simulato (`--dry-run`) e ripristina automaticamente `published: false` / `version.json` a fine prova.
   - `.\build_apk.ps1 -PublishExistingApk`: completa i soli passi finali (verifica `aapt2`/`apksigner`, copia in `apk/`, upload su Drive e marcatura `published: true` / `version.json`) usando un `app-release.apk` già compilato su disco senza ricompilare.

### 🌐 2. Rilascio Solo Web / Server Proxmox — `.\deploy_build_pc.ps1`
Esegui:
```powershell
.\deploy_build_pc.ps1
```
Lo script imposta `published: true` nel changelog, aggiorna `serverVersion` in `version.json` (mantenendo invariati `apkVersion` e `apkVersionCode` così da non mostrare falsi popup di aggiornamento APK sui telefoni) e compila/esporta i container Docker per Proxmox.

### 📱 3. Compilazione Solo APK Android Release — `.\build_apk.ps1`
Esegui:
```powershell
.\build_apk.ps1
```
Lo script esegue gli stessi controlli pre-flight su keystore `:ro` e `versionCode` crescente, compila l'APK `release` salvandolo in [`apk/vita-vX.Y.Z.apk`](file:///c:/Users/Fabrizio/Desktop/app/smart/v14/apk/) e [`apk/vita.apk`](file:///c:/Users/Fabrizio/Desktop/app/smart/v14/apk/) e lo sincronizza su Google Drive.

> 💡 **Consiglio Operativo**: Per i rilasci completi (server + nuovo APK), **usa `.\build_all.ps1`**. Per i rilasci solo backend/web senza nuovo APK, **usa `.\deploy_build_pc.ps1`**.

---

## 🔐 5. Firma APK Android Release (`INFRA-008`), Backup Keystore & Rollback d'Emergenza

### A. Creazione Sicura di `frontend/android/keystore.properties` (Senza Stampare Password)
Né `smartagenda.keystore` né `keystore.properties` sono tracciati da Git o copiati nei layer Docker (vengono montati in sola lettura `:ro` solo durante `./gradlew assembleRelease`). Su un nuovo PC di sviluppo, copia `smartagenda.keystore` in `frontend/android/app/smartagenda.keystore` e genera `frontend/android/keystore.properties` da PowerShell senza mai mostrare la password a schermo o nella cronologia:

```powershell
$sp = Read-Host "Inserisci storePassword" -AsSecureString
$kp = Read-Host "Inserisci keyPassword" -AsSecureString
$b1 = [Runtime.InteropServices.Marshal]::SecureStringToBSTR($sp)
$b2 = [Runtime.InteropServices.Marshal]::SecureStringToBSTR($kp)
try {
    $lines = @(
        "storeFile=smartagenda.keystore",
        "storePassword=$([Runtime.InteropServices.Marshal]::PtrToStringBSTR($b1))",
        "keyAlias=smartagenda",
        "keyPassword=$([Runtime.InteropServices.Marshal]::PtrToStringBSTR($b2))"
    )
    [System.IO.File]::WriteAllLines((Resolve-Path "frontend\android").Path + "\keystore.properties", $lines, [System.Text.UTF8Encoding]::new($false))
    Write-Host "[OK] frontend/android/keystore.properties creato in sicurezza." -ForegroundColor Green
} finally {
    [Runtime.InteropServices.Marshal]::ZeroFreeBSTR($b1)
    [Runtime.InteropServices.Marshal]::ZeroFreeBSTR($b2)
}
```

> [!CAUTION]
> **Backup Esterno Obbligatorio della Keystore**: Conserva sempre una copia esterna offline (chiavetta cifrata / password manager personale, mai nel repository Git) di **`smartagenda.keystore`** e delle relative credenziali (`keystore.properties`). Se il certificato `CN=SmartAgenda` andasse perso, Android impedirebbe qualsiasi aggiornamento in-place dell'app costringendo a disinstallarla e perdere i dati locali non sincronizzati.

### B. Rollback d'Emergenza di un APK Pubblicato (`versionCode` Monotono)
Android **non consente mai** di installare sopra l'app esistente un APK con `versionCode` inferiore a quello attualmente installato sul telefono (rifiuterebbe l'aggiornamento con `INSTALL_FAILED_VERSION_DOWNGRADE`, la cui unica alternativa sarebbe disinstallare perdendo login, cache IndexedDB e outbox offline).

Se un nuovo APK appena pubblicato (es. `v15.9.15` con `versionCode=16`) presentasse un problema bloccante e servisse ripubblicare d'urgenza il codice del tag precedente (es. `v15.9.13.2`):
1. Assicurati che `git status` sia pulito, poi posizionati sul codice stabile da ripubblicare (o crea una patch di ripristino su `main`) mantenendo `scripts/android_release_helper.ps1` e `build_apk.ps1`.
2. Lancia la build APK forzando un **`-VersionCode` strettamente superiore** a quello già installato sui telefoni (es. `17` se l'APK da sostituire aveva `16`):
   ```powershell
   .\build_apk.ps1 -VersionCode 17
   ```
3. Lo script verificherà `17 > 16`, firmerà il codice stabile con `smartagenda.keystore` (`versionCode=17`), aggiornerà `apkVersionCode: 17` e caricherà l'APK su Google Drive: tutti gli smartphone potranno installarlo **direttamente sopra** la versione difettosa senza disinstallare e senza perdere alcun dato locale.

---

## 📱 6. Visualizzazione nell'Interfaccia Utente

- **Desktop Web**: Nel pulsante `ℹ️` delle impostazioni utente, il changelog mostra il badge `"In sviluppo"` per le versioni con `published: false` e `"Pubblicata"` per le versioni con `published: true`.
- **Mobile Web / App**: Nella schermata dedicata `/settings/changelog`, le versioni in sviluppo mostrano il badge pulsante ambra `"In sviluppo"`, mentre quelle rilasciate mostrano la data di pubblicazione.
