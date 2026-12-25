# Helper condiviso per build APK Android release di Vita (INFRA-008)
# Usato sia da build_apk.ps1 sia da build_all.ps1.
# Garanzie:
#   1. Nessuna password mai stampata o copiata nei layer Docker.
#   2. keystore.properties e smartagenda.keystore montati in sola lettura (:ro) a runtime.
#   3. Nessun inquinamento dello stream di output PowerShell (| Out-Host su tutti i comandi esterni).
#   4. versionCode strettamente crescente (> precedente) senza saltare numeri se una build precedente si e' interrotta.
#   5. Snapshot & ripristino automatico di changelog, version.json e apk\ se la build o l'upload falliscono.

function ConvertTo-DockerMountPath {
    param([Parameter(Mandatory = $true)][string]$WindowsPath)
    return ($WindowsPath -replace '\\', '/')
}

function Invoke-DockerPosixScript {
    param(
        [Parameter(Mandatory = $true)][string]$Image,
        [Parameter(Mandatory = $true)][string]$Script,
        [string[]]$DockerArgs = @()
    )
    $lfScript = (($Script -replace "`r`n", "`n") -replace "`r", "`n") + "`n"
    $b64 = [Convert]::ToBase64String([System.Text.Encoding]::UTF8.GetBytes($lfScript))
    & docker run --rm @DockerArgs $Image sh -c "printf '%s' '$b64' | base64 -d | sh"
}

function Read-JavaPropertiesMap {
    param([Parameter(Mandatory = $true)][string]$FilePath)
    $map = @{}
    foreach ($rawLine in (Get-Content -LiteralPath $FilePath -Encoding UTF8)) {
        $trimmed = $rawLine.Trim()
        if (-not $trimmed -or $trimmed.StartsWith('#') -or $trimmed.StartsWith('!')) {
            continue
        }
        $idx = $trimmed.IndexOf('=')
        if ($idx -lt 0) { $idx = $trimmed.IndexOf(':') }
        if ($idx -gt 0) {
            $k = $trimmed.Substring(0, $idx).Trim()
            $v = $trimmed.Substring($idx + 1).Trim()
            if (($v.StartsWith("'") -and $v.EndsWith("'")) -or ($v.StartsWith('"') -and $v.EndsWith('"'))) {
                if ($v.Length -ge 2) {
                    $v = $v.Substring(1, $v.Length - 2)
                }
            }
            $map[$k] = $v
        }
    }
    return $map
}

function Test-IsPlaceholderSecret {
    param([string]$Value)
    if ([string]::IsNullOrWhiteSpace($Value)) { return $true }
    $low = $Value.Trim().ToLowerInvariant()
    return ($low.Contains('change_me') -or $low.Contains('placeholder') -or $low -eq '***')
}

function Resolve-VitaKeystorePaths {
    param([Parameter(Mandatory = $true)][string]$AndroidDir)

    $propsPath = if ($env:VITA_KEYSTORE_PROPERTIES) {
        $env:VITA_KEYSTORE_PROPERTIES
    } else {
        Join-Path $AndroidDir "keystore.properties"
    }

    if (!(Test-Path -LiteralPath $propsPath)) {
        throw (
            "[ERRORE FIRMA APK] File 'keystore.properties' non trovato in: $propsPath`n" +
            "Copia 'frontend\android\keystore.properties.example' in 'frontend\android\keystore.properties' " +
            "e inserisci le credenziali reali della keystore (senza mai committarlo)."
        )
    }

    $props = Read-JavaPropertiesMap -FilePath $propsPath
    foreach ($reqKey in @('storeFile', 'storePassword', 'keyAlias', 'keyPassword')) {
        if ((-not $props.ContainsKey($reqKey)) -or (Test-IsPlaceholderSecret -Value $props[$reqKey])) {
            throw (
                "[ERRORE FIRMA APK] Campo '$reqKey' mancante, vuoto o con valore segnaposto (CHANGE_ME) in: $propsPath`n" +
                "Imposta valori reali validi in 'frontend\android\keystore.properties'."
            )
        }
    }

    $rawStoreFile = $props['storeFile']
    $keystorePath = if ($env:VITA_KEYSTORE_FILE) {
        $env:VITA_KEYSTORE_FILE
    } elseif ([System.IO.Path]::IsPathRooted($rawStoreFile)) {
        $rawStoreFile
    } else {
        Join-Path (Join-Path $AndroidDir "app") $rawStoreFile
    }

    if (!(Test-Path -LiteralPath $keystorePath)) {
        throw (
            "[ERRORE FIRMA APK] File keystore non trovato in: $keystorePath`n" +
            "Assicurati che 'smartagenda.keystore' sia presente sul disco locale (e conservane un backup esterno)."
        )
    }

    $storeFileName = [System.IO.Path]::GetFileName($rawStoreFile)
    if ([string]::IsNullOrWhiteSpace($storeFileName)) {
        $storeFileName = "smartagenda.keystore"
    }

    return [pscustomobject]@{
        PropertiesPath = (Resolve-Path -LiteralPath $propsPath).Path
        KeystorePath   = (Resolve-Path -LiteralPath $keystorePath).Path
        StoreFileName  = $storeFileName
        KeyAlias       = $props['keyAlias']
    }
}

function Ensure-VitaApkBuilderImage {
    param([Parameter(Mandatory = $true)][string]$FrontendDir)

    $prevPref = $ErrorActionPreference
    $ErrorActionPreference = "Continue"
    try {
        Push-Location $FrontendDir
        try {
            docker build -t apk-builder -f Dockerfile.apk-builder . | Out-Host
            if ($LASTEXITCODE -ne 0) {
                throw "[ERRORE] Compilazione immagine Docker 'apk-builder' fallita!"
            }
        } finally {
            Pop-Location
        }

        $layerScanScript = @'
set -e
found=$(find /app /root /opt /tmp -maxdepth 5 \( -name "*.keystore" -o -name "*.jks" -o -name "*.p12" -o -name "*.pem" -o -name "keystore.properties" -o \( -name ".env*" ! -name "*.example" \) \) 2>/dev/null | grep -v "^/opt/android-sdk" || true)
if [ -n "$found" ]; then
  echo "SEGRETI NELL IMMAGINE: $found"
  exit 1
fi
echo "[OK] 0 keystore/segreti nei layer di apk-builder"
'@
        Invoke-DockerPosixScript -Image "apk-builder" -Script $layerScanScript | Out-Host
        if ($LASTEXITCODE -ne 0) {
            throw "[ERRORE SICUREZZA] Rilevati file keystore o segreti dentro i layer dell'immagine 'apk-builder'!"
        }
    } finally {
        $ErrorActionPreference = $prevPref
    }
}

function Resolve-NextVitaVersionCode {
    param(
        [Parameter(Mandatory = $true)][string]$VersionJsonPath,
        [Parameter(Mandatory = $true)][string]$OutputDir,
        [string]$AppVersion = "",
        [int]$RequestedVersionCode = 0,
        [int]$BaselineMinVersionCode = 15,
        [switch]$PublishExistingApk,
        [switch]$SkipDockerApkScan
    )

    $jsonVersionCode = 0
    $jsonApkVersion = ""
    if (Test-Path -LiteralPath $VersionJsonPath) {
        $vJson = Get-Content -LiteralPath $VersionJsonPath -Raw -Encoding UTF8 | ConvertFrom-Json
        if ($vJson.PSObject.Properties['apkVersion'] -and $vJson.apkVersion) {
            $jsonApkVersion = [string]$vJson.apkVersion
        }
        if ($vJson.PSObject.Properties['apkVersionCode'] -and $null -ne $vJson.apkVersionCode) {
            $parsed = 0
            if ([int]::TryParse([string]$vJson.apkVersionCode, [ref]$parsed)) {
                $jsonVersionCode = $parsed
            }
        }
    }

    $maxAllApkCode = 0
    $maxOtherApkCode = 0
    if ((-not $SkipDockerApkScan) -and (Test-Path -LiteralPath $OutputDir)) {
        $apkFiles = @(Get-ChildItem -LiteralPath $OutputDir -Filter "*.apk" -File -ErrorAction SilentlyContinue)
        if ($apkFiles.Count -gt 0) {
            $outMount = ConvertTo-DockerMountPath -WindowsPath (Resolve-Path -LiteralPath $OutputDir).Path
            $prevPref = $ErrorActionPreference
            $ErrorActionPreference = "Continue"
            try {
                $apkScanScript = @'
for f in /apks/*.apk; do
  if [ -f "$f" ]; then
    aapt2 dump badging "$f" 2>/dev/null | head -n 1 || true
  fi
done
'@
                $dumpLines = Invoke-DockerPosixScript `
                    -Image "apk-builder" `
                    -DockerArgs @("-v", "${outMount}:/apks:ro") `
                    -Script $apkScanScript
                if ($LASTEXITCODE -eq 0 -and $dumpLines) {
                    foreach ($line in @($dumpLines)) {
                        if ($line -match "versionCode='(\d+)'") {
                            $code = [int]$matches[1]
                            $vName = if ($line -match "versionName='([^']+)'") { $matches[1] } else { "" }
                            if ($code -gt $maxAllApkCode) { $maxAllApkCode = $code }
                            if ([string]::IsNullOrWhiteSpace($AppVersion) -or ($vName -ne $AppVersion)) {
                                if ($code -gt $maxOtherApkCode) { $maxOtherApkCode = $code }
                            }
                        }
                    }
                }
            } finally {
                $ErrorActionPreference = $prevPref
            }
        }
    }

    $currentVersionApkExists = if (-not [string]::IsNullOrWhiteSpace($AppVersion)) {
        Test-Path -LiteralPath (Join-Path $OutputDir "vita-v$AppVersion.apk")
    } else {
        $false
    }

    # Ripresa sicura: se una build precedente della STESSA versione si era interrotta prima di generare
    # apk\vita-v<AppVersion>.apk lasciando apkVersion==AppVersion in version.json, riusa quel codice senza saltare numeri.
    $isInterruptedSameVersion = (
        (-not [string]::IsNullOrWhiteSpace($AppVersion)) -and
        ($jsonApkVersion -eq $AppVersion) -and
        (-not $currentVersionApkExists) -and
        ($jsonVersionCode -gt [Math]::Max($BaselineMinVersionCode, $maxOtherApkCode))
    )

    if ($PublishExistingApk) {
        $previousMax = [Math]::Max($BaselineMinVersionCode, $maxOtherApkCode)
        if ((-not $isInterruptedSameVersion) -and ($jsonApkVersion -ne $AppVersion) -and ($jsonVersionCode -gt $previousMax)) {
            $previousMax = $jsonVersionCode
        }
        $nextCode = if ($RequestedVersionCode -gt 0) {
            $RequestedVersionCode
        } elseif ($isInterruptedSameVersion) {
            $jsonVersionCode
        } else {
            $previousMax + 1
        }
    } elseif ($isInterruptedSameVersion) {
        $previousMax = [Math]::Max($BaselineMinVersionCode, $maxOtherApkCode)
        $nextCode = if ($RequestedVersionCode -gt 0) { $RequestedVersionCode } else { $jsonVersionCode }
    } else {
        $previousMax = [Math]::Max($BaselineMinVersionCode, [Math]::Max($jsonVersionCode, $maxAllApkCode))
        $nextCode = if ($RequestedVersionCode -gt 0) { $RequestedVersionCode } else { $previousMax + 1 }
    }

    if ($nextCode -le $previousMax) {
        throw (
            "[ERRORE BLOCCANTE VERSIONCODE] Il nuovo versionCode ($nextCode) NON e' maggiore del precedente ($previousMax)!`n" +
            "Android rifiuta l'installazione sopra un APK con versionCode uguale o superiore senza disinstallare.`n" +
            "Passa un -VersionCode strettamente maggiore di $previousMax (es. $($previousMax + 1))."
        )
    }

    return [pscustomobject]@{
        PreviousVersionCode    = $previousMax
        NextVersionCode        = $nextCode
        JsonVersionCode        = $jsonVersionCode
        ApkFilesMaxVersionCode = $maxAllApkCode
        ResumedInterrupted     = $isInterruptedSameVersion
    }
}

function Save-VitaReleaseMetadataSnapshot {
    param(
        [Parameter(Mandatory = $true)][string]$ChangelogPath,
        [Parameter(Mandatory = $true)][string]$VersionJsonPath,
        [Parameter(Mandatory = $true)][string]$OutputDir,
        [Parameter(Mandatory = $true)][string]$AppVersion
    )
    $versionedApk = Join-Path $OutputDir "vita-v$AppVersion.apk"
    $latestApk = Join-Path $OutputDir "vita.apk"
    return [pscustomobject]@{
        ChangelogPath      = $ChangelogPath
        ChangelogExisted   = (Test-Path -LiteralPath $ChangelogPath)
        ChangelogBytes     = if (Test-Path -LiteralPath $ChangelogPath) { [System.IO.File]::ReadAllBytes($ChangelogPath) } else { $null }
        VersionJsonPath    = $VersionJsonPath
        VersionJsonExisted = (Test-Path -LiteralPath $VersionJsonPath)
        VersionJsonBytes   = if (Test-Path -LiteralPath $VersionJsonPath) { [System.IO.File]::ReadAllBytes($VersionJsonPath) } else { $null }
        VersionedApkPath   = $versionedApk
        VersionedExisted   = (Test-Path -LiteralPath $versionedApk)
        VersionedApkBytes  = if (Test-Path -LiteralPath $versionedApk) { [System.IO.File]::ReadAllBytes($versionedApk) } else { $null }
        LatestApkPath      = $latestApk
        LatestApkExisted   = (Test-Path -LiteralPath $latestApk)
        LatestApkBytes     = if (Test-Path -LiteralPath $latestApk) { [System.IO.File]::ReadAllBytes($latestApk) } else { $null }
    }
}

function Restore-VitaReleaseMetadataSnapshot {
    param(
        [Parameter(Mandatory = $true)][psobject]$Snapshot,
        [string]$Reason = "Errore durante la build"
    )
    Write-Host "`n[RIPRISTINO STATO] $Reason -> ripristino automatico di changelog, version.json e cartella apk\..." -ForegroundColor Yellow
    if ($Snapshot.ChangelogExisted -and $null -ne $Snapshot.ChangelogBytes) {
        [System.IO.File]::WriteAllBytes($Snapshot.ChangelogPath, $Snapshot.ChangelogBytes)
    }
    if ($Snapshot.VersionJsonExisted -and $null -ne $Snapshot.VersionJsonBytes) {
        [System.IO.File]::WriteAllBytes($Snapshot.VersionJsonPath, $Snapshot.VersionJsonBytes)
    }
    if ($Snapshot.VersionedExisted -and $null -ne $Snapshot.VersionedApkBytes) {
        [System.IO.File]::WriteAllBytes($Snapshot.VersionedApkPath, $Snapshot.VersionedApkBytes)
    } elseif (Test-Path -LiteralPath $Snapshot.VersionedApkPath) {
        Remove-Item -LiteralPath $Snapshot.VersionedApkPath -Force -ErrorAction SilentlyContinue
    }
    if ($Snapshot.LatestApkExisted -and $null -ne $Snapshot.LatestApkBytes) {
        [System.IO.File]::WriteAllBytes($Snapshot.LatestApkPath, $Snapshot.LatestApkBytes)
    } elseif (Test-Path -LiteralPath $Snapshot.LatestApkPath) {
        Remove-Item -LiteralPath $Snapshot.LatestApkPath -Force -ErrorAction SilentlyContinue
    }
    Write-Host "[RIPRISTINO STATO] Stato pre-build ripristinato (nessun salto di versionCode e nessuna versione lasciata pubblicata senza APK)." -ForegroundColor Green
}

function Test-VitaReleaseApkArtifact {
    param(
        [Parameter(Mandatory = $true)][string]$ApkFilePath,
        [Parameter(Mandatory = $true)][string]$ExpectedAppVersion,
        [Parameter(Mandatory = $true)][int]$ExpectedVersionCode,
        [Parameter(Mandatory = $true)][int]$PreviousVersionCode
    )

    if (!(Test-Path -LiteralPath $ApkFilePath)) {
        throw "[ERRORE] File APK release non trovato: $ApkFilePath"
    }

    $resolvedApk = (Resolve-Path -LiteralPath $ApkFilePath).Path
    $apkDirMount = ConvertTo-DockerMountPath -WindowsPath ([System.IO.Path]::GetDirectoryName($resolvedApk))
    $apkFileName = [System.IO.Path]::GetFileName($resolvedApk)
    $apkContainerPath = "/apkcheck/$apkFileName"

    $prevPref = $ErrorActionPreference
    $ErrorActionPreference = "Continue"
    try {
        $badgingOut = docker run --rm -v "${apkDirMount}:/apkcheck:ro" apk-builder aapt2 dump badging $apkContainerPath
        if ($LASTEXITCODE -ne 0 -or -not $badgingOut) {
            throw "[ERRORE] Impossibile leggere i metadati dell'APK con aapt2: $resolvedApk"
        }
        $badgingText = ($badgingOut | Out-String)
        $firstLine = ($badgingOut | Select-Object -First 1)
        if ($firstLine -notmatch "name='com\.smartagenda\.app'") {
            throw "[ERRORE BLOCCANTE] applicationId inatteso nell'APK: $firstLine"
        }
        if ($firstLine -notmatch "versionCode='(\d+)'") {
            throw "[ERRORE BLOCCANTE] Impossibile estrarre versionCode dall'APK: $firstLine"
        }
        $compiledCode = [int]$matches[1]
        if (($compiledCode -ne $ExpectedVersionCode) -or ($compiledCode -le $PreviousVersionCode)) {
            throw "[ERRORE BLOCCANTE] versionCode nell'APK ($compiledCode) non valido (atteso $ExpectedVersionCode > $PreviousVersionCode)!"
        }
        if ($firstLine -match "versionName='([^']+)'") {
            $compiledName = $matches[1]
            if ($compiledName -ne $ExpectedAppVersion) {
                throw "[ERRORE BLOCCANTE] versionName nell'APK ('$compiledName') diverso da package.json ('$ExpectedAppVersion')!"
            }
        }
        if ($badgingText -match "application-debuggable") {
            throw "[ERRORE BLOCCANTE] L'APK contiene ancora 'application-debuggable'! Attesa build release."
        }

        $embeddedJsonRaw = docker run --rm -v "${apkDirMount}:/apkcheck:ro" apk-builder unzip -p $apkContainerPath assets/public/version.json
        if ($LASTEXITCODE -eq 0 -and $embeddedJsonRaw) {
            $embeddedJson = (($embeddedJsonRaw | Out-String).Trim() | ConvertFrom-Json)
            if ($embeddedJson.PSObject.Properties['apkVersionCode'] -and ([int]$embeddedJson.apkVersionCode -ne $ExpectedVersionCode)) {
                throw "[ERRORE BLOCCANTE] version.json dentro l'APK ha apkVersionCode=$($embeddedJson.apkVersionCode) invece di $ExpectedVersionCode!"
            }
        }

        $certOut = docker run --rm -v "${apkDirMount}:/apkcheck:ro" apk-builder apksigner verify --verbose --print-certs $apkContainerPath
        if ($LASTEXITCODE -ne 0) {
            throw "[ERRORE BLOCCANTE] Verifica firma apksigner fallita sull'APK release!"
        }
        $sha256Line = ($certOut | Where-Object { $_ -match "Signer #1 certificate SHA-256 digest:" } | Select-Object -First 1)
        Write-Host "[OK] APK release verificato: package=com.smartagenda.app, versionName=$ExpectedAppVersion, versionCode=$compiledCode (> $PreviousVersionCode), debuggable=false" -ForegroundColor Green
        if ($sha256Line) {
            Write-Host "[OK] $sha256Line" -ForegroundColor Green
        }
    } finally {
        $ErrorActionPreference = $prevPref
    }
}

function Invoke-VitaGradleReleaseBuild {
    [OutputType([string])]
    param(
        [Parameter(Mandatory = $true)][string]$FrontendDir,
        [Parameter(Mandatory = $true)][string]$AndroidDir,
        [Parameter(Mandatory = $true)][string]$AppVersion,
        [Parameter(Mandatory = $true)][int]$VersionCode,
        [Parameter(Mandatory = $true)][int]$PreviousVersionCode,
        [Parameter(Mandatory = $true)][psobject]$KeystoreInfo
    )

    if ($VersionCode -le $PreviousVersionCode) {
        throw "[ERRORE BLOCCANTE VERSIONCODE] Rifiutata compilazione con versionCode=$VersionCode <= precedente ($PreviousVersionCode)!"
    }

    $releaseApkRel = "app\build\outputs\apk\release\app-release.apk"
    $finalApkPath = Join-Path $AndroidDir $releaseApkRel
    if (Test-Path -LiteralPath $finalApkPath) {
        Remove-Item -LiteralPath $finalApkPath -Force -ErrorAction SilentlyContinue
    }

    $frontendMount = ConvertTo-DockerMountPath -WindowsPath (Resolve-Path -LiteralPath $FrontendDir).Path
    $ksPropsMount = ConvertTo-DockerMountPath -WindowsPath $KeystoreInfo.PropertiesPath
    $ksFileMount = ConvertTo-DockerMountPath -WindowsPath $KeystoreInfo.KeystorePath
    $targetKsContainerPath = "/app/android/app/$($KeystoreInfo.StoreFileName)"

    $gradleScript = @"
set -e
if touch /app/android/keystore.properties 2>/dev/null; then
  echo '[ERRORE SICUREZZA] keystore.properties non risulta montato in sola lettura (:ro)!'
  exit 1
fi
if touch "$targetKsContainerPath" 2>/dev/null; then
  echo '[ERRORE SICUREZZA] keystore non risulta montata in sola lettura (:ro)!'
  exit 1
fi
sh ./gradlew assembleRelease -PversionName="$AppVersion" -PversionCode="$VersionCode" --no-daemon
"@

    $prevPref = $ErrorActionPreference
    $ErrorActionPreference = "Continue"
    try {
        Write-Host "Esecuzione Gradle assembleRelease (versionName=$AppVersion, versionCode=$VersionCode, keystore :ro)..." -ForegroundColor Cyan
        # IMPORTANTE: '| Out-Host' impedisce a PowerShell di inserire le righe stdout di Gradle (incluse righe vuote "")
        # nel valore di ritorno della funzione, che altrimenti trasformerebbe $finalApk in Object[] invece di [string]!
        Invoke-DockerPosixScript `
            -Image "apk-builder" `
            -DockerArgs @(
                "-v", "vita_android_gradle_cache:/root/.gradle",
                "-v", "${frontendMount}:/app",
                "-v", "${ksPropsMount}:/app/android/keystore.properties:ro",
                "-v", "${ksFileMount}:${targetKsContainerPath}:ro",
                "-w", "/app/android"
            ) `
            -Script $gradleScript | Out-Host
        $gradleExit = $LASTEXITCODE
        if ($gradleExit -ne 0) {
            throw "[ERRORE] Compilazione Gradle assembleRelease fallita (Exit Code: $gradleExit)!"
        }
    } finally {
        $ErrorActionPreference = $prevPref
    }

    Test-VitaReleaseApkArtifact `
        -ApkFilePath $finalApkPath `
        -ExpectedAppVersion $AppVersion `
        -ExpectedVersionCode $VersionCode `
        -PreviousVersionCode $PreviousVersionCode | Out-Host

    return [string]((Resolve-Path -LiteralPath $finalApkPath).Path)
}
