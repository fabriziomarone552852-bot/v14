param(
    [int]$VersionCode = 0
)

$ErrorActionPreference = "Stop"

$rootDir = if ($PSScriptRoot) { $PSScriptRoot } else { (Get-Location).Path }
Set-Location $rootDir
$frontendDir = Join-Path $rootDir "frontend"
$androidDir = Join-Path $frontendDir "android"
$libsDir = Join-Path $androidDir "app\libs"
$tsnetDir = Join-Path $rootDir "android-tsnet"
$outputDir = Join-Path $rootDir "apk"
$versionJsonPath = Join-Path $frontendDir "public\version.json"

. (Join-Path $rootDir "scripts\android_release_helper.ps1")

# 0. Estrazione dinamica della versione da package.json
$packageJsonPath = Join-Path $frontendDir "package.json"
$appVersion = "15.0.0"
if (Test-Path $packageJsonPath) {
    $pkg = Get-Content $packageJsonPath -Raw -Encoding UTF8 | ConvertFrom-Json
    if ($pkg.version) {
        $appVersion = [string]$pkg.version
    }
}

# 0.1 Pre-flight: verifica keystore, immagine apk-builder senza segreti e versionCode strettamente crescente
#     PRIMA di modificare changelog o version.json!
Write-Host "Verifica prerequisiti firma Android release e versionCode..." -ForegroundColor Cyan
$keystoreInfo = Resolve-VitaKeystorePaths -AndroidDir $androidDir
Ensure-VitaApkBuilderImage -FrontendDir $frontendDir
$vcInfo = Resolve-NextVitaVersionCode `
    -VersionJsonPath $versionJsonPath `
    -OutputDir $outputDir `
    -RequestedVersionCode $VersionCode
$resolvedVersionCode = $vcInfo.NextVersionCode
$previousVersionCode = $vcInfo.PreviousVersionCode

Write-Host "=====================================================" -ForegroundColor Cyan
Write-Host "  COMPILAZIONE VITA APK RELEASE v$appVersion" -ForegroundColor Cyan
Write-Host "  (TSNET - versionCode: $previousVersionCode -> $resolvedVersionCode)" -ForegroundColor Cyan
Write-Host "=====================================================" -ForegroundColor Cyan

# 0.2 Auto-finalizzazione dello stato changelog (se la versione era in sviluppo/bozza)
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

# 0.3 Auto-sincronizzazione di public/version.json (nuovo APK pubblicato: allinea version, apkVersion e apkVersionCode)
if (Test-Path $versionJsonPath) {
    $vJson = Get-Content $versionJsonPath -Raw -Encoding UTF8 | ConvertFrom-Json
    $vJson | Add-Member -NotePropertyName "version" -NotePropertyValue $appVersion -Force
    $vJson | Add-Member -NotePropertyName "apkVersion" -NotePropertyValue $appVersion -Force
    $vJson | Add-Member -NotePropertyName "apkVersionCode" -NotePropertyValue $resolvedVersionCode -Force
    if (!($vJson.PSObject.Properties['serverVersion'])) {
        $vJson | Add-Member -NotePropertyName "serverVersion" -NotePropertyValue $appVersion -Force
    }
    [System.IO.File]::WriteAllText($versionJsonPath, ($vJson | ConvertTo-Json -Depth 5), [System.Text.UTF8Encoding]::new($false))
}

# 1. Assicurati che le cartelle esistano
if (!(Test-Path $libsDir)) { New-Item -ItemType Directory -Force -Path $libsDir | Out-Null }
if (!(Test-Path $outputDir)) { New-Item -ItemType Directory -Force -Path $outputDir | Out-Null }

# 2. Compilazione Frontend React (Build Mobile-Only per APK Android)
Write-Host "`n[1/4] Compilazione Frontend React (Vite Mobile v$appVersion)..." -ForegroundColor Yellow
Set-Location $frontendDir
$prevPref = $ErrorActionPreference
$ErrorActionPreference = "Continue"
try {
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
    docker rm -f tsnet-worker-temp 2>$null | Out-Null
    docker run --name tsnet-worker-temp tsnet-builder
    docker cp tsnet-worker-temp:/output/tsnetproxy.aar "$libsDir/tsnetproxy.aar"
    docker cp tsnet-worker-temp:/output/tsnetproxy-sources.jar "$libsDir/tsnetproxy-sources.jar"
    docker rm -f tsnet-worker-temp 2>$null | Out-Null
} finally {
    $ErrorActionPreference = $prevPref
}

# 5. Compilazione APK release con Gradle (keystore montata in :ro + verifica apksigner e versionCode)
Write-Host "`n[4/4] Compilazione APK Android Release..." -ForegroundColor Yellow
Set-Location $rootDir
$finalApk = Invoke-VitaGradleReleaseBuild `
    -FrontendDir $frontendDir `
    -AndroidDir $androidDir `
    -AppVersion $appVersion `
    -VersionCode $resolvedVersionCode `
    -PreviousVersionCode $previousVersionCode `
    -KeystoreInfo $keystoreInfo

$versionedApk = Join-Path $outputDir "vita-v$appVersion.apk"
Copy-Item -LiteralPath $finalApk -Destination $versionedApk -Force
Copy-Item -LiteralPath $finalApk -Destination (Join-Path $outputDir "vita.apk") -Force

# Upload su Google Drive
$syncDriveScript = Join-Path $rootDir "scripts\sync_apk_to_drive.ps1"
$driveExitCode = 1
if (Test-Path $syncDriveScript) {
    Write-Host "`nSincronizzazione automatica con Google Drive..." -ForegroundColor Cyan
    $prevPref = $ErrorActionPreference
    $ErrorActionPreference = "Continue"
    try {
        & $syncDriveScript -ApkPath $versionedApk -RootDir $rootDir
        $driveExitCode = $LASTEXITCODE
    } finally {
        $ErrorActionPreference = $prevPref
    }
} else {
    Write-Host "[ERRORE] Script sync_apk_to_drive.ps1 non trovato!" -ForegroundColor Red
}

Write-Host "`n=====================================================" -ForegroundColor Green
Write-Host "  VITA APK RELEASE COMPILATO CON SUCCESSO (v$appVersion, versionCode=$resolvedVersionCode)!" -ForegroundColor Green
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
