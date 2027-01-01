# scripts/test_dev_ports.ps1
# Gestione sicura delle porte 8014 (backend Vita) e 5173 (frontend Vite) per test.bat:
# - `-Action preflight`: controlla le porte; se occupate da un vecchio server di Vita lo chiude
#   insieme a tutti i figli; se occupate da un altro programma avvisa SENZA chiuderlo (exit 1).
# - `-Action cleanup`: alla chiusura di test.bat chiude eventuali processi di Vita rimasti
#   sulle porte 8014 / 5173 (o il PID del backend avviato).
param(
    [Parameter(Mandatory = $true)]
    [ValidateSet('preflight', 'cleanup')]
    [string]$Action,
    [string]$ProjectRoot = '',
    [int]$BackendPid = 0,
    [int[]]$Ports = @(8014, 5173)
)

$ErrorActionPreference = 'SilentlyContinue'
if ([string]::IsNullOrWhiteSpace($ProjectRoot)) {
    $scriptDir = if ($PSScriptRoot) { $PSScriptRoot } else { Split-Path -Parent $MyInvocation.MyCommand.Path }
    $ProjectRoot = (Resolve-Path (Join-Path $scriptDir '..')).Path
}
$TargetPorts = $Ports
$NormRoot = $ProjectRoot.TrimEnd('\').ToLowerInvariant()

function Get-ListeningPidsForPort {
    param([int]$Port)
    $pids = New-Object System.Collections.Generic.HashSet[int]
    $conns = Get-NetTCPConnection -LocalPort $Port -State Listen -ErrorAction SilentlyContinue
    if ($conns) {
        foreach ($c in $conns) {
            if ($c.OwningProcess -gt 0) { [void]$pids.Add([int]$c.OwningProcess) }
        }
    } else {
        $lines = netstat -ano -p tcp | Select-String ":$Port\s+.*LISTENING\s+(\d+)$"
        foreach ($m in $lines) {
            $p = [int]$m.Matches[0].Groups[1].Value
            if ($p -gt 0) { [void]$pids.Add($p) }
        }
    }
    return @($pids)
}

function Get-ProcessInfo {
    param([int]$ProcId)
    $p = Get-CimInstance Win32_Process -Filter "ProcessId = $ProcId" -ErrorAction SilentlyContinue
    if (-not $p) { return $null }
    return [PSCustomObject]@{
        Pid         = [int]$p.ProcessId
        ParentPid   = [int]$p.ParentProcessId
        Name        = [string]$p.Name
        CommandLine = [string]($p.CommandLine)
    }
}

function Test-IsVitaProcess {
    param($Info, [int]$Port)
    if (-not $Info) { return $false }
    $cmd = if ($Info.CommandLine) { [string]$Info.CommandLine } else { '' }
    $cmd = $cmd.ToLowerInvariant()

    if ($cmd.Contains($NormRoot)) { return $true }
    if ($Port -eq 8014) {
        if ($cmd -match 'backend\.main:app' -or ($cmd -match 'uvicorn' -and $cmd -match '8014')) {
            return $true
        }
    }
    if ($Port -eq 5173) {
        if ($cmd -match 'vite' -and ($cmd.Contains('frontend') -or $cmd.Contains('smart'))) {
            return $true
        }
    }
    # Risali di un livello al processo padre (es. worker figlio di uvicorn --reload o cmd /k)
    if ($Info.ParentPid -gt 4 -and $Info.ParentPid -ne $Info.Pid) {
        $parent = Get-ProcessInfo -ProcId $Info.ParentPid
        if ($parent) {
            $pcmd = if ($parent.CommandLine) { ([string]$parent.CommandLine).ToLowerInvariant() } else { '' }
            if ($pcmd.Contains($NormRoot) -or $pcmd -match 'backend\.main:app' -or ($pcmd -match 'uvicorn' -and $pcmd -match '8014')) {
                return $true
            }
        }
    }
    return $false
}

function Stop-ProcessTree {
    param([int]$RootPid)
    if ($RootPid -le 4) { return }
    & taskkill /PID $RootPid /T /F 2>&1 | Out-Null
}

if ($Action -eq 'preflight') {
    $blockedByExternal = $false

    foreach ($port in $TargetPorts) {
        $pids = Get-ListeningPidsForPort -Port $port
        foreach ($procId in $pids) {
            $info = Get-ProcessInfo -ProcId $procId
            if (-not $info) { continue }

            if (Test-IsVitaProcess -Info $info -Port $port) {
                Write-Host "[test.bat] Porta $port occupata da un vecchio server di Vita ($($info.Name), PID $procId): chiusura con figli in corso..." -ForegroundColor Yellow
                # Se il padre è un reloader/wrapper di Vita, chiudi dalla radice Vita per non lasciare figli orfani
                $killTarget = $procId
                if ($info.ParentPid -gt 4) {
                    $parent = Get-ProcessInfo -ProcId $info.ParentPid
                    if ($parent -and (Test-IsVitaProcess -Info $parent -Port $port) -and ($parent.Name -notmatch 'explorer|WindowsTerminal|Code')) {
                        $killTarget = $parent.Pid
                    }
                }
                Stop-ProcessTree -RootPid $killTarget
                Stop-ProcessTree -RootPid $procId
                Start-Sleep -Milliseconds 400
            } else {
                Write-Host "[ERRORE] La porta $port e' occupata da un altro programma: $($info.Name) (PID $procId)." -ForegroundColor Red
                Write-Host "         Il processo NON e' stato chiuso automaticamente. Chiudilo manualmente e rilancia test.bat." -ForegroundColor Red
                $blockedByExternal = $true
            }
        }
    }

    if ($blockedByExternal) {
        exit 1
    }

    # Verifica finale che le porte siano libere dopo la chiusura dei vecchi processi Vita
    foreach ($port in $TargetPorts) {
        $left = Get-ListeningPidsForPort -Port $port
        if ($left.Count -gt 0) {
            Start-Sleep -Milliseconds 600
            $left = Get-ListeningPidsForPort -Port $port
            if ($left.Count -gt 0) {
                Write-Host "[ERRORE] La porta $port risulta ancora occupata (PID: $($left -join ', '))." -ForegroundColor Red
                exit 1
            }
        }
    }
    Write-Host "[test.bat] Porte 8014 e 5173 libere e pronte." -ForegroundColor Green
    exit 0
}

if ($Action -eq 'cleanup') {
    if ($BackendPid -gt 4) {
        Stop-ProcessTree -RootPid $BackendPid
    }
    foreach ($port in $TargetPorts) {
        $pids = Get-ListeningPidsForPort -Port $port
        foreach ($procId in $pids) {
            $info = Get-ProcessInfo -ProcId $procId
            if ($info -and (Test-IsVitaProcess -Info $info -Port $port)) {
                $killTarget = $procId
                if ($info.ParentPid -gt 4) {
                    $parent = Get-ProcessInfo -ProcId $info.ParentPid
                    if ($parent -and (Test-IsVitaProcess -Info $parent -Port $port) -and ($parent.Name -notmatch 'explorer|WindowsTerminal|Code')) {
                        $killTarget = $parent.Pid
                    }
                }
                Stop-ProcessTree -RootPid $killTarget
                Stop-ProcessTree -RootPid $procId
            }
        }
    }
    Write-Host "[test.bat] Pulizia processi Vita completata." -ForegroundColor Cyan
    exit 0
}
