# Script di build ed export solo Server Proxmox (senza nuova build APK Android)
$ErrorActionPreference = "Stop"

Write-Host "===========================================================" -ForegroundColor Cyan
Write-Host "  Avvio Build Docker Solo-Server Proxmox (Vita VxAme14)    " -ForegroundColor Cyan
Write-Host "===========================================================" -ForegroundColor Cyan

# 0. Auto-finalizzazione dello stato changelog (se in sviluppo/bozza)
$frontendDir = Join-Path (Get-Location) "frontend"
$pkgPath = Join-Path $frontendDir "package.json"
$major = 15
$serverVersion = "15.0.0"
if (Test-Path $pkgPath) {
    try {
        $pkg = Get-Content $pkgPath -Raw | ConvertFrom-Json
        if ($pkg.version) {
            $serverVersion = $pkg.version
            if ($pkg.version -match '^(\d+)') { $major = $matches[1] }
        }
    } catch {}
}
$targetChangelog = Join-Path $frontendDir "src\data\changelogs\v$major.ts"
if (!(Test-Path $targetChangelog)) {
    $targetChangelog = Join-Path $frontendDir "src\data\changelogData.ts"
}
if (Test-Path $targetChangelog) {
    $clContent = Get-Content $targetChangelog -Raw -Encoding UTF8
    if ($clContent -match 'published:\s*false') {
        Write-Host "Marcatura versione changelog in $(Split-Path $targetChangelog -Leaf) come pubblicata (published: true)..." -ForegroundColor Cyan
        $clContent = $clContent -replace 'published:\s*false', 'published: true'
        [System.IO.File]::WriteAllText($targetChangelog, $clContent, [System.Text.UTF8Encoding]::new($false))
    }
}

# 0.1 Allineamento version.json per rilascio SOLO SERVER:
#     mantiene invariata apkVersion (e version, letta dagli APK pre-v15.9.14) per NON mostrare
#     nessun popup di aggiornamento APK sui telefoni, aggiornando serverVersion alla nuova versione.
$versionJsonPath = Join-Path (Get-Location) "frontend\public\version.json"
if (Test-Path $versionJsonPath) {
    $vJson = Get-Content $versionJsonPath -Raw | ConvertFrom-Json
    $preservedApk = if ($vJson.PSObject.Properties['apkVersion'] -and $vJson.apkVersion) {
        [string]$vJson.apkVersion
    } else {
        [string]$vJson.version
    }
    $vJson | Add-Member -NotePropertyName "version" -NotePropertyValue $preservedApk -Force
    $vJson | Add-Member -NotePropertyName "apkVersion" -NotePropertyValue $preservedApk -Force
    $vJson | Add-Member -NotePropertyName "serverVersion" -NotePropertyValue $serverVersion -Force
    [System.IO.File]::WriteAllText($versionJsonPath, ($vJson | ConvertTo-Json -Depth 5), [System.Text.UTF8Encoding]::new($false))
    Write-Host "version.json aggiornato (serverVersion=v$serverVersion, apkVersion=v$preservedApk invariata -> nessun popup APK)" -ForegroundColor Green
}

# 1. Build Backend
Write-Host "`n[1/4] Build immagine Backend Python/FastAPI..." -ForegroundColor Yellow
docker build -t vxame14_backend:latest -f Dockerfile.backend .
if ($LASTEXITCODE -ne 0) {
    Write-Host "[ERRORE] Errore durante il build del Backend!" -ForegroundColor Red
    exit 1
}

# 1.1 Smoke test avvio Backend + Verifica sicurezza assenza file .env* e firebase-service-account.json nell'immagine (INFRA-006)
Write-Host "Verifica automatica integrità e assenza segreti nell'immagine Backend..." -ForegroundColor Cyan
docker run --rm -e DATABASE_URL="sqlite:///:memory:" -e APP_ENV=dev vxame14_backend:latest python -c "import pathlib, sys, backend.main; root = pathlib.Path('/app'); leaked = [str(p) for p in list(root.glob('.env*')) + list(root.glob('backend/.env*')) + list(root.glob('frontend/.env*')) + list(root.glob('*firebase*.json')) if not p.name.endswith('.example')]; assert not leaked, f'SEGRETI NELL IMMAGINE: {leaked}'; print('[OK] Modulo Backend validato e 0 file segreti presenti nell immagine!')"
if ($LASTEXITCODE -ne 0) {
    Write-Host "[ERRORE CRITICO] Il container Backend ha fallito la validazione o contiene file segreti! Impossibile proseguire." -ForegroundColor Red
    exit 1
}

# Verifica preventiva integrità rotte Nginx e versioning
node frontend/scripts/checkSync.js
if ($LASTEXITCODE -ne 0) {
    Write-Host "[ERRORE] Verifica integrità o allineamento rotte Nginx fallita!" -ForegroundColor Red
    exit 1
}

# 2. Build Frontend
Write-Host "`n[2/4] Build immagine Frontend React/Nginx..." -ForegroundColor Yellow
docker build -t vxame14_frontend:latest -f frontend/Dockerfile frontend/
if ($LASTEXITCODE -ne 0) {
    Write-Host "[ERRORE] Errore durante il build del Frontend!" -ForegroundColor Red
    exit 1
}

# 3. Export Backend tar
Write-Host "`n[3/4] Esportazione immagine Backend in vxame14_backend.tar..." -ForegroundColor Yellow
docker save -o vxame14_backend.tar vxame14_backend:latest

# 4. Export Frontend tar
Write-Host "`n[4/4] Esportazione immagine Frontend in vxame14_frontend.tar..." -ForegroundColor Yellow
docker save -o vxame14_frontend.tar vxame14_frontend:latest

Write-Host "`n===========================================================" -ForegroundColor Green
Write-Host " [OK] Build Solo-Server completata con successo (v$serverVersion)!" -ForegroundColor Green
Write-Host " File generati nella cartella del progetto:" -ForegroundColor Green
Write-Host "    - vxame14_backend.tar" -ForegroundColor White
Write-Host "    - vxame14_frontend.tar" -ForegroundColor White
Write-Host " -> Copia i .tar su Proxmox (/opt/docker-apps/vita/) ed esegui: bash deploy_proxmox.sh" -ForegroundColor Cyan
Write-Host "===========================================================" -ForegroundColor Green
