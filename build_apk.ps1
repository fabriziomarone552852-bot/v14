param(
    [int]$VersionCode = 0,
    [switch]$PublishExistingApk,
    [switch]$DryRunDrive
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

$major = 15
if ($appVersion -match '^(\d+)') { $major = $matches[1] }
$targetChangelog = Join-Path $frontendDir "src\data\changelogs\v$major.ts"
if (!(Test-Path $targetChangelog)) {
    $targetChangelog = Join-Path $frontendDir "src\data\changelogData.ts"
}

if (!(Test-Path $libsDir)) { New-Item -ItemType Directory -Force -Path $libsDir | Out-Null }
if (!(Test-Path $outputDir)) { New-Item -ItemType Directory -Force -Path $outputDir | Out-Null }

# 0.1 Pre-flight: verifica keystore (solo se si compila), immagine apk-builder senza segreti e versionCode crescente
Write-Host "Verifica prerequisiti firma Android release e versionCode..." -ForegroundColor Cyan
$keystoreInfo = if (-not $PublishExistingApk) { Resolve-VitaKeystorePaths -AndroidDir $androidDir } else { $null }
Ensure-VitaApkBuilderImage -FrontendDir $frontendDir
$vcInfo = Resolve-NextVitaVersionCode `
    -VersionJsonPath $versionJsonPath `
    -OutputDir $outputDir `
    -AppVersion $appVersion `
    -RequestedVersionCode $VersionCode `
    -PublishExistingApk:$PublishExistingApk
$resolvedVersionCode = $vcInfo.NextVersionCode
$previousVersionCode = $vcInfo.PreviousVersionCode

Write-Host "=====================================================" -ForegroundColor Cyan
if ($PublishExistingApk) {
    Write-Host "  FINALIZZAZIONE APK RELEASE GIA' COMPILATO v$appVersion" -ForegroundColor Cyan
} else {
    Write-Host "  COMPILAZIONE VITA APK RELEASE v$appVersion" -ForegroundColor Cyan
}
Write-Host "  (TSNET - versionCode: $previousVersionCode -> $resolvedVersionCode$(if ($DryRunDrive) { ' | DRY-RUN DRIVE' } else { '' }))" -ForegroundColor Cyan
Write-Host "=====================================================" -ForegroundColor Cyan

# Snapshot stato pre-build: se qualsiasi passo fallisce (o in -DryRunDrive), changelog, version.json e apk\ tornano intatti!
$metaSnapshot = Save-VitaReleaseMetadataSnapshot `
    -ChangelogPath $targetChangelog `
    -VersionJsonPath $versionJsonPath `
    -OutputDir $outputDir `
    -AppVersion $appVersion
$releaseSucceeded = $false

try {
    if ($PublishExistingApk) {
        [string]$finalApk = Join-Path $androidDir "app\build\outputs\apk\release\app-release.apk"
        if (!(Test-Path -LiteralPath $finalApk)) {
            throw "[ERRORE] APK release pre-compilato non trovato in: $finalApk"
        }
        Test-VitaReleaseApkArtifact `
            -ApkFilePath $finalApk `
            -ExpectedAppVersion $appVersion `
            -ExpectedVersionCode $resolvedVersionCode `
            -PreviousVersionCode $previousVersionCode | Out-Host
    } else {
        # Aggiorna changelog e version.json prima di Vite Mobile cosi' il bundle dentro l'APK ha i metadati allineati
        if (Test-Path $targetChangelog) {
            $clContent = Get-Content $targetChangelog -Raw -Encoding UTF8
            if ($clContent -match 'published:\s*false') {
                Write-Host "Marcatura versione v$appVersion come pubblicata in $(Split-Path $targetChangelog -Leaf) (published: true)..." -ForegroundColor Cyan
                $clContent = $clContent -replace 'published:\s*false', 'published: true'
                [System.IO.File]::WriteAllText($targetChangelog, $clContent, [System.Text.UTF8Encoding]::new($false))
            }
        }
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

        Write-Host "`n[1/4] Compilazione Frontend React (Vite Mobile v$appVersion)..." -ForegroundColor Yellow
        Set-Location $frontendDir
        $prevPref = $ErrorActionPreference
        $ErrorActionPreference = "Continue"
        try {
            npm run build:mobile
            if ($LASTEXITCODE -ne 0) { throw "Errore durante la compilazione del frontend mobile!" }

            Write-Host "`n[2/4] Sincronizzazione asset con Capacitor Android..." -ForegroundColor Yellow
            npx cap sync android
            if ($LASTEXITCODE -ne 0) { throw "Errore durante la sincronizzazione di Capacitor!" }

            Write-Host "`n[3/4] Compilazione Modulo Go tsnet (tsnetproxy.aar)..." -ForegroundColor Yellow
            Set-Location $tsnetDir
            docker build -t tsnet-builder -f Dockerfile.gomobile .
            if ($LASTEXITCODE -ne 0) { throw "Errore durante il build dell'immagine tsnet-builder!" }

            Write-Host "Estrazione di tsnetproxy.aar..." -ForegroundColor Yellow
            docker rm -f tsnet-worker-temp 2>$null | Out-Null
            docker run --name tsnet-worker-temp tsnet-builder
            if ($LASTEXITCODE -ne 0) { throw "Errore durante l'esecuzione di tsnet-builder!" }
            docker cp tsnet-worker-temp:/output/tsnetproxy.aar "$libsDir/tsnetproxy.aar"
            docker cp tsnet-worker-temp:/output/tsnetproxy-sources.jar "$libsDir/tsnetproxy-sources.jar"
            docker rm -f tsnet-worker-temp 2>$null | Out-Null
        } finally {
            $ErrorActionPreference = $prevPref
            Set-Location $rootDir
        }

        Write-Host "`n[4/4] Compilazione APK Android Release..." -ForegroundColor Yellow
        [string]$finalApk = Invoke-VitaGradleReleaseBuild `
            -FrontendDir $frontendDir `
            -AndroidDir $androidDir `
            -AppVersion $appVersion `
            -VersionCode $resolvedVersionCode `
            -PreviousVersionCode $previousVersionCode `
            -KeystoreInfo $keystoreInfo
    }

    if ([string]::IsNullOrWhiteSpace($finalApk) -or !(Test-Path -LiteralPath $finalApk)) {
        throw "[ERRORE] Percorso APK release non valido o file mancante: '$finalApk'"
    }

    $versionedApk = Join-Path $outputDir "vita-v$appVersion.apk"
    Copy-Item -LiteralPath $finalApk -Destination $versionedApk -Force
    Copy-Item -LiteralPath $finalApk -Destination (Join-Path $outputDir "vita.apk") -Force

    # Upload su Google Drive (o simulazione se -DryRunDrive)
    $syncDriveScript = Join-Path $rootDir "scripts\sync_apk_to_drive.ps1"
    $driveExitCode = 1
    if (Test-Path $syncDriveScript) {
        Write-Host "`nSincronizzazione automatica con Google Drive$(if ($DryRunDrive) { ' (DRY-RUN)' } else { '' })..." -ForegroundColor Cyan
        $prevPref = $ErrorActionPreference
        $ErrorActionPreference = "Continue"
        try {
            & $syncDriveScript -ApkPath $versionedApk -RootDir $rootDir -DryRun:$DryRunDrive
            $driveExitCode = $LASTEXITCODE
        } finally {
            $ErrorActionPreference = $prevPref
        }
    } else {
        throw "[ERRORE] Script sync_apk_to_drive.ps1 non trovato!"
    }

    if (($driveExitCode -ne 0) -and ($driveExitCode -ne 3)) {
        throw "[ERRORE] Upload su Google Drive FALLITO (Exit Code: $driveExitCode)!"
    }

    # In modalita' -PublishExistingApk marchiamo published:true e version.json SOLO a copia + Drive riusciti!
    if ($PublishExistingApk -and (-not $DryRunDrive)) {
        if (Test-Path $targetChangelog) {
            $clContent = Get-Content $targetChangelog -Raw -Encoding UTF8
            if ($clContent -match 'published:\s*false') {
                $clContent = $clContent -replace 'published:\s*false', 'published: true'
                [System.IO.File]::WriteAllText($targetChangelog, $clContent, [System.Text.UTF8Encoding]::new($false))
            }
        }
        if (Test-Path $versionJsonPath) {
            $vJson = Get-Content $versionJsonPath -Raw -Encoding UTF8 | ConvertFrom-Json
            $vJson | Add-Member -NotePropertyName "version" -NotePropertyValue $appVersion -Force
            $vJson | Add-Member -NotePropertyName "apkVersion" -NotePropertyValue $appVersion -Force
            $vJson | Add-Member -NotePropertyName "apkVersionCode" -NotePropertyValue $resolvedVersionCode -Force
            $vJson | Add-Member -NotePropertyName "serverVersion" -NotePropertyValue $appVersion -Force
            [System.IO.File]::WriteAllText($versionJsonPath, ($vJson | ConvertTo-Json -Depth 5), [System.Text.UTF8Encoding]::new($false))
        }
    }

    Write-Host "`n=====================================================" -ForegroundColor Green
    Write-Host "  VITA APK RELEASE PRONTO (v$appVersion, versionCode=$resolvedVersionCode)!" -ForegroundColor Green
    Write-Host "  APK locale: $versionedApk" -ForegroundColor White

    if ($DryRunDrive) {
        Write-Host "  Google Drive: simulazione DRY-RUN superata (nessun file caricato su Drive)." -ForegroundColor Cyan
        Write-Host "=====================================================" -ForegroundColor Green
    } elseif ($driveExitCode -eq 0) {
        Write-Host "  File caricato su Google Drive (App Mobile): vita-v$appVersion.apk" -ForegroundColor Cyan
        Write-Host "=====================================================" -ForegroundColor Green
        $releaseSucceeded = $true
    } elseif ($driveExitCode -eq 3) {
        Write-Host "  Google Drive: upload saltato ('credentials.json' assente su questo PC)." -ForegroundColor Yellow
        Write-Host "=====================================================" -ForegroundColor Yellow
        $releaseSucceeded = $true
    }
} finally {
    Set-Location $rootDir
    if (-not $releaseSucceeded) {
        $reason = if ($DryRunDrive) {
            "Simulazione -DryRunDrive conclusa (nessuna pubblicazione reale su Drive)"
        } else {
            "Build/pubblicazione APK interrotta o fallita"
        }
        Restore-VitaReleaseMetadataSnapshot -Snapshot $metaSnapshot -Reason $reason
    }
}
