"""
Test unitari e d'integrazione per la configurazione Android Release v15.9.15 (INFRA-008):
  - `frontend/android/app/build.gradle` senza password hardcoded, `applicationId` invariato e `minifyEnabled false`;
  - `frontend/.dockerignore` e `frontend/Dockerfile.apk-builder` senza copia di `.keystore` / `keystore.properties` nei layer;
  - `scripts/android_release_helper.ps1`: guardia `versionCode` strettamente crescente (> 15) e validazione `keystore.properties` senza mai stampare segreti.
"""
from __future__ import annotations

import json
import os
from pathlib import Path
import shutil
import subprocess
import pytest

REPO_ROOT = Path(__file__).resolve().parents[2]


def _find_powershell() -> str | None:
    return shutil.which("powershell.exe") or shutil.which("powershell") or shutil.which("pwsh")


def test_build_gradle_and_docker_configs_enforce_release_and_exclude_secrets():
    gradle_path = REPO_ROOT / "frontend" / "android" / "app" / "build.gradle"
    gradle_text = gradle_path.read_text(encoding="utf-8")

    # 1. Stesso applicationId e minifyEnabled false per aggiornamento in-place sicuro sopra v15.9.13.2
    assert 'applicationId "com.smartagenda.app"' in gradle_text
    assert "minifyEnabled false" in gradle_text

    # 2. Nessuna password hardcoded in build.gradle
    assert "storePassword '" not in gradle_text
    assert 'storePassword "' not in gradle_text
    assert "keyPassword '" not in gradle_text
    assert 'keyPassword "' not in gradle_text
    assert 'rootProject.file("keystore.properties")' in gradle_text
    assert "ERRORE FIRMA APK RELEASE" in gradle_text

    # 3. Modello keystore.properties.example presente con soli segnaposto
    example_path = REPO_ROOT / "frontend" / "android" / "keystore.properties.example"
    assert example_path.is_file()
    example_text = example_path.read_text(encoding="utf-8")
    assert "CHANGE_ME_KEYSTORE_PASSWORD" in example_text
    assert "CHANGE_ME_KEY_PASSWORD" in example_text

    # 4. frontend/.dockerignore esclude tutti i keystore, keystore.properties e .env reali
    dockerignore_text = (REPO_ROOT / "frontend" / ".dockerignore").read_text(encoding="utf-8")
    for pattern in ("*.keystore", "keystore.properties", "android/keystore.properties", ".env.*"):
        assert pattern in dockerignore_text

    # 5. Dockerfile.apk-builder usa assembleRelease e non copia l'albero sorgente nei layer
    apk_dockerfile = (REPO_ROOT / "frontend" / "Dockerfile.apk-builder").read_text(encoding="utf-8")
    assert "assembleRelease" in apk_dockerfile
    assert "assembleDebug" not in apk_dockerfile
    assert "\nCOPY . ." not in apk_dockerfile

    # 6. build_apk.ps1 e build_all.ps1 usano l'helper release con guardia versionCode e non assembleDebug
    for ps_name in ("build_apk.ps1", "build_all.ps1"):
        ps_text = (REPO_ROOT / ps_name).read_text(encoding="utf-8")
        assert "android_release_helper.ps1" in ps_text
        assert "Resolve-NextVitaVersionCode" in ps_text
        assert "Invoke-VitaGradleReleaseBuild" in ps_text
        assert "assembleDebug" not in ps_text


@pytest.mark.skipif(_find_powershell() is None, reason="PowerShell non disponibile nell'ambiente corrente")
def test_powershell_version_code_guard_increments_and_blocks_non_increasing_codes(tmp_path: Path):
    ps_exe = _find_powershell()
    assert ps_exe is not None
    helper_ps1 = REPO_ROOT / "scripts" / "android_release_helper.ps1"

    vjson_path = tmp_path / "version.json"
    out_dir = tmp_path / "apk"
    out_dir.mkdir()
    vjson_path.write_text(
        json.dumps({"version": "15.9.13.2", "apkVersion": "15.9.13.2", "apkVersionCode": 15}),
        encoding="utf-8",
    )

    def run_resolve(req_code: int) -> subprocess.CompletedProcess[str]:
        cmd = (
            f". '{helper_ps1}'; "
            f"$r = Resolve-NextVitaVersionCode -VersionJsonPath '{vjson_path}' -OutputDir '{out_dir}' "
            f"-RequestedVersionCode {req_code} -SkipDockerApkScan; "
            f"Write-Output (\"PREV=$($r.PreviousVersionCode);NEXT=$($r.NextVersionCode)\")"
        )
        return subprocess.run(
            [ps_exe, "-NoProfile", "-NonInteractive", "-ExecutionPolicy", "Bypass", "-Command", cmd],
            stdin=subprocess.DEVNULL,
            timeout=20,
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
        )

    # 1) Default automatico da 15 -> 16
    auto_16 = run_resolve(0)
    assert auto_16.returncode == 0, auto_16.stderr
    assert "PREV=15;NEXT=16" in auto_16.stdout

    # 2) Dopo pubblicazione con apkVersionCode=16 -> il successivo diventa automaticamente 17
    vjson_path.write_text(
        json.dumps({"version": "15.9.15", "apkVersion": "15.9.15", "apkVersionCode": 16}),
        encoding="utf-8",
    )
    auto_17 = run_resolve(0)
    assert auto_17.returncode == 0, auto_17.stderr
    assert "PREV=16;NEXT=17" in auto_17.stdout

    # 3) Tentativo con versionCode uguale (16) o inferiore (15) -> BLOCCO IMMEDIATO!
    for invalid_code in (15, 16):
        blocked = run_resolve(invalid_code)
        assert blocked.returncode != 0
        combined = f"{blocked.stdout}\n{blocked.stderr}"
        assert "ERRORE BLOCCANTE VERSIONCODE" in combined

    # 4) Rollback d'emergenza con versionCode esplicito superiore (18 > 16) -> CONSENTITO
    explicit_18 = run_resolve(18)
    assert explicit_18.returncode == 0, explicit_18.stderr
    assert "PREV=16;NEXT=18" in explicit_18.stdout

    # 5) Ripresa dopo build interrotta: version.json aveva gia' apkVersion="15.9.15", apkVersionCode=16,
    #    ma apk\vita-v15.9.15.apk NON esiste ancora -> NON deve saltare a 17, deve restare 16!
    vjson_path.write_text(
        json.dumps({"version": "15.9.15", "apkVersion": "15.9.15", "apkVersionCode": 16}),
        encoding="utf-8",
    )
    resume_cmd = (
        f". '{helper_ps1}'; "
        f"$r = Resolve-NextVitaVersionCode -VersionJsonPath '{vjson_path}' -OutputDir '{out_dir}' "
        f"-AppVersion '15.9.15' -SkipDockerApkScan; "
        f"Write-Output (\"PREV=$($r.PreviousVersionCode);NEXT=$($r.NextVersionCode);RESUMED=$($r.ResumedInterrupted)\")"
    )
    resumed = subprocess.run(
        [ps_exe, "-NoProfile", "-NonInteractive", "-ExecutionPolicy", "Bypass", "-Command", resume_cmd],
        stdin=subprocess.DEVNULL,
        timeout=20,
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
    )
    assert resumed.returncode == 0, resumed.stderr
    assert "PREV=15;NEXT=16;RESUMED=True" in resumed.stdout

    # Una volta che apk\vita-v15.9.15.apk esiste, la versione successiva passa regolarmente a 17
    (out_dir / "vita-v15.9.15.apk").write_bytes(b"fake-published-apk")
    after_pub = subprocess.run(
        [ps_exe, "-NoProfile", "-NonInteractive", "-ExecutionPolicy", "Bypass", "-Command", resume_cmd],
        stdin=subprocess.DEVNULL,
        timeout=20,
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
    )
    assert after_pub.returncode == 0, after_pub.stderr
    assert "PREV=16;NEXT=17;RESUMED=False" in after_pub.stdout


@pytest.mark.skipif(_find_powershell() is None, reason="PowerShell non disponibile nell'ambiente corrente")
def test_invoke_gradle_release_returns_clean_single_string_and_snapshot_restores_on_failure(tmp_path: Path):
    """
    Riproduce e previene il bug PowerShell di pipeline inquinata:
      1) `Invoke-VitaGradleReleaseBuild` non deve MAI emettere righe vuote "" o log Gradle nello stream di ritorno
         (che facevano fallire `Copy-Item -LiteralPath $finalApk` con 'stringa vuota');
      2) `Save-VitaReleaseMetadataSnapshot` + `Restore-VitaReleaseMetadataSnapshot` devono ripristinare al byte
         `v15.ts`, `version.json` e `apk/` se la build o l'upload falliscono.
    """
    ps_exe = _find_powershell()
    assert ps_exe is not None
    helper_ps1 = REPO_ROOT / "scripts" / "android_release_helper.ps1"

    fe_dir = tmp_path / "frontend"
    android_dir = fe_dir / "android"
    release_dir = android_dir / "app" / "build" / "outputs" / "apk" / "release"
    release_dir.mkdir(parents=True)
    ks_file = android_dir / "app" / "smartagenda.keystore"
    ks_file.write_bytes(b"dummy-ks")
    props_file = android_dir / "keystore.properties"
    props_file.write_text(
        "storeFile=smartagenda.keystore\nstorePassword= dummy_secret_ok \nkeyAlias=smartagenda\nkeyPassword= dummy_secret_ok \n",
        encoding="utf-8",
    )

    cl_path = tmp_path / "v15.ts"
    vj_path = tmp_path / "version.json"
    apk_out = tmp_path / "apk"
    apk_out.mkdir()
    orig_cl = "export const X = [{ version: '15.9.15', published: false }];\n"
    orig_vj = '{"version":"15.9.13.2","apkVersion":"15.9.13.2","apkVersionCode":15}\n'
    cl_path.write_text(orig_cl, encoding="utf-8")
    vj_path.write_text(orig_vj, encoding="utf-8")
    (apk_out / "vita.apk").write_bytes(b"old-apk-v15-9-13-2")

    ps_script = f"""
$ErrorActionPreference = 'Stop'
. '{helper_ps1}'

# Mock di Invoke-DockerPosixScript e Test-VitaReleaseApkArtifact con righe vuote "" e log Gradle su stdout
function Invoke-DockerPosixScript {{
    param([string]$Image, [string]$Script, [string[]]$DockerArgs)
    Write-Output ""
    Write-Output "> Task :app:preBuild UP-TO-DATE"
    Write-Output ""
    Write-Output "BUILD SUCCESSFUL in 12s"
    [System.IO.File]::WriteAllBytes('{release_dir / "app-release.apk"}', [byte[]](1,2,3,4))
    $global:LASTEXITCODE = 0
}}
function Test-VitaReleaseApkArtifact {{
    param([string]$ApkFilePath, [string]$ExpectedAppVersion, [int]$ExpectedVersionCode, [int]$PreviousVersionCode)
    Write-Output ""
    Write-Output "aapt2 internal line that must not leak"
}}

$ks = [pscustomobject]@{{
    PropertiesPath = '{props_file}'
    KeystorePath   = '{ks_file}'
    StoreFileName  = 'smartagenda.keystore'
    KeyAlias       = 'smartagenda'
}}

$raw = @(Invoke-VitaGradleReleaseBuild -FrontendDir '{fe_dir}' -AndroidDir '{android_dir}' -AppVersion '15.9.15' -VersionCode 16 -PreviousVersionCode 15 -KeystoreInfo $ks)
if ($raw.Count -ne 1) {{ throw "PIPELINE_LEAK_COUNT=$($raw.Count)" }}
[string]$finalApk = $raw[0]
Copy-Item -LiteralPath $finalApk -Destination '{apk_out / "copied-check.apk"}' -Force
Write-Output "CLEAN_RETURN_OK:$($raw.Count)"

# Verifica snapshot + rollback su errore
$snap = Save-VitaReleaseMetadataSnapshot -ChangelogPath '{cl_path}' -VersionJsonPath '{vj_path}' -OutputDir '{apk_out}' -AppVersion '15.9.15'
[System.IO.File]::WriteAllText('{cl_path}', "published: true")
[System.IO.File]::WriteAllText('{vj_path}', '{{"apkVersion":"15.9.15","apkVersionCode":16}}')
[System.IO.File]::WriteAllBytes('{apk_out / "vita-v15.9.15.apk"}', [byte[]](9,9,9))
[System.IO.File]::WriteAllBytes('{apk_out / "vita.apk"}', [byte[]](9,9,9))

Restore-VitaReleaseMetadataSnapshot -Snapshot $snap -Reason 'Simulated build error'
Write-Output "RESTORE_OK"
"""
    res = subprocess.run(
        [ps_exe, "-NoProfile", "-NonInteractive", "-ExecutionPolicy", "Bypass", "-Command", ps_script],
        stdin=subprocess.DEVNULL,
        timeout=25,
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
    )
    assert res.returncode == 0, f"{res.stdout}\n{res.stderr}"
    assert "CLEAN_RETURN_OK:1" in res.stdout
    assert "RESTORE_OK" in res.stdout
    assert (apk_out / "copied-check.apk").is_file()
    assert cl_path.read_text(encoding="utf-8") == orig_cl
    assert vj_path.read_text(encoding="utf-8") == orig_vj
    assert not (apk_out / "vita-v15.9.15.apk").exists()
    assert (apk_out / "vita.apk").read_bytes() == b"old-apk-v15-9-13-2"


@pytest.mark.skipif(_find_powershell() is None, reason="PowerShell non disponibile nell'ambiente corrente")
def test_powershell_keystore_guard_rejects_missing_or_placeholder_without_printing_secrets(tmp_path: Path):
    ps_exe = _find_powershell()
    assert ps_exe is not None
    helper_ps1 = REPO_ROOT / "scripts" / "android_release_helper.ps1"

    android_dir = tmp_path / "android"
    (android_dir / "app").mkdir(parents=True)

    clean_env = {
        k: v
        for k, v in os.environ.items()
        if k not in ("VITA_KEYSTORE_PROPERTIES", "VITA_KEYSTORE_FILE")
    }

    def run_ks_check() -> subprocess.CompletedProcess[str]:
        cmd = (
            f". '{helper_ps1}'; "
            f"$k = Resolve-VitaKeystorePaths -AndroidDir '{android_dir}'; "
            f"Write-Output (\"OK:$($k.StoreFileName):$($k.KeyAlias)\")"
        )
        return subprocess.run(
            [ps_exe, "-NoProfile", "-NonInteractive", "-ExecutionPolicy", "Bypass", "-Command", cmd],
            stdin=subprocess.DEVNULL,
            timeout=20,
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            env=clean_env,
        )

    # 1) keystore.properties assente -> errore chiaro in italiano
    missing_props = run_ks_check()
    assert missing_props.returncode != 0
    assert "ERRORE FIRMA APK" in f"{missing_props.stdout}\n{missing_props.stderr}"

    # 2) keystore.properties copiato da .example con CHANGE_ME -> bloccato
    props_file = android_dir / "keystore.properties"
    props_file.write_text(
        (REPO_ROOT / "frontend" / "android" / "keystore.properties.example").read_text(encoding="utf-8"),
        encoding="utf-8",
    )
    placeholder_res = run_ks_check()
    assert placeholder_res.returncode != 0
    assert "CHANGE_ME" in f"{placeholder_res.stdout}\n{placeholder_res.stderr}"

    # 3) Password valide ma file .keystore mancante -> bloccato SENZA mai stampare la password
    test_secret = "NeverPrintThisKeystorePass_778899!"
    props_file.write_text(
        f"storeFile=smartagenda.keystore\nstorePassword={test_secret}\nkeyAlias=smartagenda\nkeyPassword={test_secret}\n",
        encoding="utf-8",
    )
    missing_ks = run_ks_check()
    assert missing_ks.returncode != 0
    combined_err = f"{missing_ks.stdout}\n{missing_ks.stderr}"
    assert "File keystore non trovato" in combined_err
    assert test_secret not in combined_err

    # 4) Sia keystore.properties sia smartagenda.keystore presenti -> OK e 0 segreti stampati
    (android_dir / "app" / "smartagenda.keystore").write_bytes(b"dummy-keystore-bytes")
    ok_res = run_ks_check()
    assert ok_res.returncode == 0, ok_res.stderr
    assert "OK:smartagenda.keystore:smartagenda" in ok_res.stdout
    assert test_secret not in f"{ok_res.stdout}\n{ok_res.stderr}"
