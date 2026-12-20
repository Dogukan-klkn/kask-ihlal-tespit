# Stop the demo started by scripts\demo_start.ps1.
# The edge processes first package and upload every waiting violation (up to -EdgeWaitSeconds),
# then the streams, frontend and backend are stopped and PostgreSQL + MediaMTX are stopped
# (data is kept). -KeepDocker leaves the containers running.
# Usage (repo root):  powershell -ExecutionPolicy Bypass -File scripts\demo_stop.ps1
param(
    [int]$EdgeWaitSeconds = 180,
    [switch]$KeepDocker
)

$ErrorActionPreference = "Continue"
$Root = Split-Path -Parent $PSScriptRoot
$Demo = Join-Path $Root ".demo"
$PidFile = Join-Path $Demo "pids.json"
$StopFile = Join-Path $Demo "stop"

function Step($msg) { Write-Host "==> $msg" -ForegroundColor Cyan }
function Test-Alive([int]$id) { return $null -ne (Get-Process -Id $id -ErrorAction SilentlyContinue) }
function Stop-Tree([int]$id) { if (Test-Alive $id) { taskkill /PID $id /T /F *> $null } }

$procs = @()
# ForEach-Object unrolls the array (Windows PowerShell 5.1 returns a JSON array as one object).
if (Test-Path -LiteralPath $PidFile) { $procs = @(Get-Content -LiteralPath $PidFile -Raw | ConvertFrom-Json | ForEach-Object { $_ }) }
else { Write-Host "No .demo\pids.json: nothing started by demo_start.ps1 is recorded." }

$edges = @($procs | Where-Object { $_.name -like "edge-*" })
if ($edges.Count) {
    Step "Stopping the edge processes (waiting violations are packaged first, up to $EdgeWaitSeconds s)"
    New-Item -ItemType File -Force -Path $StopFile | Out-Null
    $end = (Get-Date).AddSeconds($EdgeWaitSeconds)
    while ((Get-Date) -lt $end -and @($edges | Where-Object { Test-Alive $_.pid }).Count) { Start-Sleep -Seconds 2 }
    foreach ($e in $edges) {
        if (Test-Alive $e.pid) { Write-Host "    $($e.name) still busy after $EdgeWaitSeconds s, killed (its waiting violations stay unsent)" -ForegroundColor Yellow }
        Stop-Tree $e.pid    # also ends the OCR child process
    }
}

Step "Stopping streams, frontend and backend"
foreach ($p in $procs | Where-Object { $_.name -notlike "edge-*" }) { Stop-Tree $p.pid; Write-Host "    $($p.name) stopped" }

if (-not $KeepDocker) {
    Step "Stopping PostgreSQL and MediaMTX (data is kept)"
    docker compose -f (Join-Path $Root "infra\docker-compose.yml") stop postgres mediamtx
}

Remove-Item -LiteralPath $PidFile, $StopFile -ErrorAction SilentlyContinue
Write-Host "Demo stopped." -ForegroundColor Green
