$rootDir = if ($PSScriptRoot) { $PSScriptRoot } else { (Get-Location).Path }
Set-Location $rootDir
$frontendDir = Join-Path $rootDir "frontend"
$androidDir = Join-Path $frontendDir "android"
$libsDir = Join-Path $androidDir "app\libs"
$tsnetDir = Join-Path $rootDir "android-tsnet"
$outputDir = Join-Path $rootDir "apk"

# Estrazione dinamica della versione da package.json
$packageJsonPath = Join-Path $frontendDir "package.json"
$appVersion = "14.0.0"
if (Test-Path $packageJsonPath) {
    try {
        $pkg = Get-Content $packageJsonPath -Raw | ConvertFrom-Json
        if ($pkg.version) {
            $appVersion = $pkg.version
        }
    } catch {}
}

# Auto-finalizzazione dello stato changelog (se la versione era in sviluppo/bozza)
$major = 15
if ($appVersion -match '^(\d+)') { $major = $matches[1] }
$targetChangelog = Join-Path $frontendDir "src\data\changelogs\v$major.ts"
if (!(Test-Path $targetChangelog)) {
    $targetChangelog = Join-Path $frontendDir "src\data\changelogData.ts"
}
if (Test-Path $targetChangelog) {
    $clContent = Get-Content $targetChangelog -Raw -Encoding UTF8
    if ($clContent -match 'published:\s*false') {
        Write-Host "Marcatura versione v$appVersion come pubblicata in $(Split-Path $targetChangelog -Leaf) (published: true)..." -ForegroundColor Cyan
        $clContent = $clContent -replace 'published:\s*false', 'published: true'
        [System.IO.File]::WriteAllText($targetChangelog, $clContent, [System.Text.UTF8Encoding]::new($false))
    }
}

# Auto-sincronizzazione di public/version.json (nuovo APK pubblicato: allinea version e apkVersion)
$versionJsonPath = Join-Path $frontendDir "public\version.json"
if (Test-Path $versionJsonPath) {
    try {
        $vJson = Get-Content $versionJsonPath -Raw | ConvertFrom-Json
        $vJson | Add-Member -NotePropertyName "version" -NotePropertyValue $appVersion -Force
        $vJson | Add-Member -NotePropertyName "apkVersion" -NotePropertyValue $appVersion -Force
        if (!($vJson.PSObject.Properties['serverVersion'])) {
            $vJson | Add-Member -NotePropertyName "serverVersion" -NotePropertyValue $appVersion -Force
        }
        [System.IO.File]::WriteAllText($versionJsonPath, ($vJson | ConvertTo-Json -Depth 5), [System.Text.UTF8Encoding]::new($false))
    } catch {}
}

# Calcolo del versionCode intero basato su major/minor (default: 14)
$versionCode = 14
if ($appVersion -match '^(\d+)') {
    $versionCode = [int]$matches[1]
}

Write-Host "=====================================================" -ForegroundColor Cyan
Write-Host "  COMPILAZIONE VITA APK v$appVersion" -ForegroundColor Cyan
Write-Host "  (CON TAILSCALE TSNET - versionCode: $versionCode)" -ForegroundColor Cyan
Write-Host "=====================================================" -ForegroundColor Cyan

# 1. Assicurati che le cartelle esistano
if (!(Test-Path $libsDir)) {
    New-Item -ItemType Directory -Force -Path $libsDir | Out-Null
}
if (!(Test-Path $outputDir)) {
    New-Item -ItemType Directory -Force -Path $outputDir | Out-Null
}

# 2. Compilazione Frontend React (Build Mobile-Only per APK Android)
Write-Host "`n[1/4] Compilazione Frontend React (Vite Mobile v$appVersion)..." -ForegroundColor Yellow
Set-Location $frontendDir
npm run build:mobile
if ($LASTEXITCODE -ne 0) {
    Write-Host "Errore durante la compilazione del frontend!" -ForegroundColor Red
    Set-Location $rootDir
    exit 1
}

# 3. Sincronizzazione Capacitor
Write-Host "`n[2/4] Sincronizzazione asset con Capacitor Android..." -ForegroundColor Yellow
npx cap sync android
if ($LASTEXITCODE -ne 0) {
    Write-Host "Errore durante la sincronizzazione di Capacitor!" -ForegroundColor Red
    Set-Location $rootDir
    exit 1
}

# 4. Compilazione libreria Go tsnetproxy.aar
Write-Host "`n[3/4] Compilazione Modulo Go tsnet (tsnetproxy.aar)..." -ForegroundColor Yellow
Set-Location $tsnetDir
docker build -t tsnet-builder -f Dockerfile.gomobile .
if ($LASTEXITCODE -ne 0) {
    Write-Host "Errore durante il build dell'immagine tsnet-builder!" -ForegroundColor Red
    Set-Location $rootDir
    exit 1
}

Write-Host "Estrazione di tsnetproxy.aar..." -ForegroundColor Yellow
docker rm -f tsnet-worker-temp 2>$null
docker run --name tsnet-worker-temp tsnet-builder
docker cp tsnet-worker-temp:/output/tsnetproxy.aar "$libsDir/tsnetproxy.aar"
docker cp tsnet-worker-temp:/output/tsnetproxy-sources.jar "$libsDir/tsnetproxy-sources.jar"
docker rm -f tsnet-worker-temp 2>$null

# 5. Compilazione APK con Gradle
Write-Host "`n[4/4] Compilazione APK Android..." -ForegroundColor Yellow
Set-Location $frontendDir
docker build -t apk-builder -f Dockerfile.apk-builder .
if ($LASTEXITCODE -ne 0) {
    Write-Host "Errore durante il build dell'immagine apk-builder!" -ForegroundColor Red
    Set-Location $rootDir
    exit 1
}

$oldApk = Join-Path $androidDir "app\build\outputs\apk\debug\app-debug.apk"
if (Test-Path $oldApk) {
    Remove-Item $oldApk -Force -ErrorAction SilentlyContinue
}

Write-Host "Esecuzione Gradle assembleDebug (versionName=$appVersion, versionCode=$versionCode)..." -ForegroundColor Yellow
$frontendMount = $frontendDir -replace '\\', '/'
docker rm -f apk-runner 2>$null
docker run --name apk-runner -v "${frontendMount}:/app" -w /app/android apk-builder ./gradlew assembleDebug -PversionName="$appVersion" -PversionCode="$versionCode" --no-daemon
$gradleExitCode = $LASTEXITCODE
docker rm -f apk-runner 2>$null

if ($gradleExitCode -ne 0) {
    Write-Host "`nErrore durante la compilazione Gradle (Exit Code: $gradleExitCode)!" -ForegroundColor Red
    Set-Location $rootDir
    exit 1
}

Set-Location $rootDir
$finalApk = Join-Path $androidDir "app\build\outputs\apk\debug\app-debug.apk"
$versionedApk = Join-Path $outputDir "vita-v$appVersion.apk"

if (Test-Path $finalApk) {
    # Copia nella cartella apk/
    Copy-Item $finalApk $versionedApk -Force
    Copy-Item $finalApk (Join-Path $outputDir "vita.apk") -Force

    # Upload su Google Drive
    $syncDriveScript = Join-Path $rootDir "scripts\sync_apk_to_drive.ps1"
    $driveExitCode = 1
    if (Test-Path $syncDriveScript) {
        Write-Host "`nSincronizzazione automatica con Google Drive..." -ForegroundColor Cyan
        & $syncDriveScript -ApkPath $versionedApk -RootDir $rootDir
        $driveExitCode = $LASTEXITCODE
    } else {
        Write-Host "[ERRORE] Script sync_apk_to_drive.ps1 non trovato!" -ForegroundColor Red
    }

    Write-Host "`n=====================================================" -ForegroundColor Green
    Write-Host "  VITA APK COMPILATO CON SUCCESSO (v$appVersion)!" -ForegroundColor Green
    Write-Host "  APK locale: $versionedApk" -ForegroundColor White

    if ($driveExitCode -eq 0) {
        Write-Host "  File caricato su Google Drive (App Mobile):" -ForegroundColor Cyan
        Write-Host "    - vita-v$appVersion.apk" -ForegroundColor White
        Write-Host "    -> APK sincronizzato! Versioni precedenti in 'old versions/'" -ForegroundColor Green
        Write-Host "=====================================================" -ForegroundColor Green
    } elseif ($driveExitCode -eq 3) {
        Write-Host "  Google Drive: upload saltato ('credentials.json' assente su questo PC)." -ForegroundColor Yellow
        Write-Host "=====================================================" -ForegroundColor Yellow
    } else {
        Write-Host "  [ERRORE] Upload su Google Drive FALLITO (Exit Code: $driveExitCode)!" -ForegroundColor Red
        Write-Host "  Rilancia: .\scripts\sync_apk_to_drive.ps1 -ApkPath `"$versionedApk`"" -ForegroundColor Red
        Write-Host "=====================================================" -ForegroundColor Red
        exit 1
    }
} else {
    Write-Host "`nAPK non trovato nel percorso atteso. Controlla i log precedenti." -ForegroundColor Red
    exit 1
}
