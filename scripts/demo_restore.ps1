# Return to the saved demo state (scripts\demo_backup.ps1) with one command:
#   powershell -ExecutionPolicy Bypass -File scripts\demo_restore.ps1 -Start
# Stops a running demo, recreates the database from demo_backup\traffic.dump, replaces the
# evidence files and hourly counts, empties the edge outbox (packages made after the backup)
# and, with -Start, starts the demo again. Also works after the Docker volume was deleted.
param(
    [string]$From = "demo_backup",
    [switch]$Start,
    [switch]$SingleCamera,   # with -Start: run only CAM-01 (fallback for a slow computer)
    [switch]$AutoRun         # with -Start: videos and detection at once, without the demo button
)

$ErrorActionPreference = "Continue"
$Root = Split-Path -Parent $PSScriptRoot
$Src = Join-Path $Root $From
$Container = "kask-ihlal-postgres-1"

function Fail($msg) { Write-Host "ERROR: $msg" -ForegroundColor Red; exit 1 }
function Step($msg) { Write-Host "==> $msg" -ForegroundColor Cyan }
function Invoke-Sql([string]$db, [string]$sql) {
    cmd.exe /c "docker exec $Container psql -v ON_ERROR_STOP=1 -q -U $pgUser -d $db -c `"$sql`""
    return $LASTEXITCODE
}

if (-not (Test-Path -LiteralPath (Join-Path $Src "traffic.dump"))) { Fail "no backup at $From\traffic.dump (scripts\demo_backup.ps1)" }
$envI = @{}
foreach ($line in Get-Content -LiteralPath (Join-Path $Root "infra\.env") -Encoding UTF8) {
    if ($line -cmatch '^\s*([A-Za-z_][A-Za-z0-9_]*)\s*=\s*(.*)$') { $envI[$Matches[1]] = $Matches[2].Trim() }
}
$pgUser = if ($envI["POSTGRES_USER"]) { $envI["POSTGRES_USER"] } else { "app" }
$pgDb = if ($envI["POSTGRES_DB"]) { $envI["POSTGRES_DB"] } else { "traffic" }

if (Test-Path -LiteralPath (Join-Path $Root ".demo\pids.json")) {
    Step "Stopping the running demo"
    & powershell -ExecutionPolicy Bypass -File (Join-Path $PSScriptRoot "demo_stop.ps1") -KeepDocker -EdgeWaitSeconds 20
}

Step "Starting PostgreSQL"
cmd.exe /c "docker info >nul 2>&1"
if ($LASTEXITCODE -ne 0) { Fail "Docker is not running (start Docker Desktop)" }
cmd.exe /c "docker compose -f `"$(Join-Path $Root 'infra\docker-compose.yml')`" up -d postgres >nul 2>&1"
$end = (Get-Date).AddSeconds(120)
while ((cmd.exe /c "docker inspect -f {{.State.Health.Status}} $Container 2>nul") -ne "healthy") {
    if ((Get-Date) -gt $end) { Fail "PostgreSQL did not become healthy" }
    Start-Sleep -Seconds 2
}

Step "Recreating the database from the backup"
if ((Invoke-Sql "postgres" "DROP DATABASE IF EXISTS $pgDb WITH (FORCE)") -ne 0) { Fail "cannot drop database $pgDb" }
if ((Invoke-Sql "postgres" "CREATE DATABASE $pgDb") -ne 0) { Fail "cannot create database $pgDb" }
# Roles live in the cluster, not in the dump; the dump grants table rights to app_runtime.
$role = "DO `$`$ BEGIN IF NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'app_runtime') THEN CREATE ROLE app_runtime NOLOGIN; END IF; END `$`$"
if ((Invoke-Sql $pgDb $role) -ne 0) { Fail "cannot create role app_runtime" }
cmd.exe /c "docker cp `"$Src\traffic.dump`" ${Container}:/tmp/demo.dump"
cmd.exe /c "docker exec $Container pg_restore -U $pgUser -d $pgDb --exit-on-error /tmp/demo.dump"
if ($LASTEXITCODE -ne 0) { Fail "pg_restore failed" }
cmd.exe /c "docker exec $Container rm -f /tmp/demo.dump"
Push-Location (Join-Path $Root "backend")
cmd.exe /c "npm run db:app-user >nul 2>&1"      # the API's login (DATABASE_URL) and its grants
$appUser = $LASTEXITCODE
Pop-Location
if ($appUser -ne 0) { Fail "npm run db:app-user failed" }

Step "Evidence files, hourly counts, edge outbox"
foreach ($p in "backend\storage\evidence", "edge\state", "edge\outbox", "edge\evidence_tmp", "edge\outbox_rejected") {
    Remove-Item -LiteralPath (Join-Path $Root $p) -Recurse -Force -ErrorAction SilentlyContinue
}
New-Item -ItemType Directory -Force -Path (Join-Path $Root "backend\storage") | Out-Null
if (Test-Path -LiteralPath (Join-Path $Src "evidence")) { Copy-Item -LiteralPath (Join-Path $Src "evidence") -Destination (Join-Path $Root "backend\storage\evidence") -Recurse }
if (Test-Path -LiteralPath (Join-Path $Src "edge_state")) { Copy-Item -LiteralPath (Join-Path $Src "edge_state") -Destination (Join-Path $Root "edge\state") -Recurse }

Write-Host "Demo state restored from $From." -ForegroundColor Green
if ($Start) {
    $startArgs = @("-SkipBuild")
    if ($SingleCamera) { $startArgs += "-SingleCamera" }
    if ($AutoRun) { $startArgs += "-AutoRun" }
    & powershell -ExecutionPolicy Bypass -File (Join-Path $PSScriptRoot "demo_start.ps1") @startArgs
}
else { Write-Host "Start the demo: powershell -ExecutionPolicy Bypass -File scripts\demo_start.ps1 -SkipBuild" }
