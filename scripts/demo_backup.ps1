# Save the current demo state: database (pg_dump) + evidence files + edge hourly counts.
# Run with the demo stopped and PostgreSQL running:
#   powershell -ExecutionPolicy Bypass -File scripts\demo_stop.ps1 -KeepDocker
#   powershell -ExecutionPolicy Bypass -File scripts\demo_backup.ps1
# Output: demo_backup\ (git-ignored: evidence images show real people, never commit them).
# Restore with scripts\demo_restore.ps1.
param([string]$Out = "demo_backup")

$ErrorActionPreference = "Continue"
$Root = Split-Path -Parent $PSScriptRoot
$Dest = Join-Path $Root $Out
$Container = "kask-ihlal-postgres-1"

function Fail($msg) { Write-Host "ERROR: $msg" -ForegroundColor Red; exit 1 }

if (Test-Path -LiteralPath (Join-Path $Root ".demo\pids.json")) { Fail "the demo is running; stop it first: scripts\demo_stop.ps1 -KeepDocker" }
if ((cmd.exe /c "docker inspect -f {{.State.Health.Status}} $Container 2>nul") -ne "healthy") {
    Fail "PostgreSQL is not running; start it: docker compose -f infra\docker-compose.yml up -d postgres"
}
$envI = @{}
foreach ($line in Get-Content -LiteralPath (Join-Path $Root "infra\.env") -Encoding UTF8) {
    if ($line -cmatch '^\s*([A-Za-z_][A-Za-z0-9_]*)\s*=\s*(.*)$') { $envI[$Matches[1]] = $Matches[2].Trim() }
}
$pgUser = if ($envI["POSTGRES_USER"]) { $envI["POSTGRES_USER"] } else { "app" }
$pgDb = if ($envI["POSTGRES_DB"]) { $envI["POSTGRES_DB"] } else { "traffic" }

$tmp = "$Dest.new"
Remove-Item -LiteralPath $tmp -Recurse -Force -ErrorAction SilentlyContinue
New-Item -ItemType Directory -Force -Path $tmp | Out-Null

Write-Host "==> Database dump ($pgDb)"
cmd.exe /c "docker exec $Container pg_dump -U $pgUser -d $pgDb -Fc -f /tmp/demo.dump"
if ($LASTEXITCODE -ne 0) { Fail "pg_dump failed" }
cmd.exe /c "docker cp ${Container}:/tmp/demo.dump `"$tmp\traffic.dump`""
if ($LASTEXITCODE -ne 0) { Fail "docker cp failed" }
cmd.exe /c "docker exec $Container rm -f /tmp/demo.dump"

Write-Host "==> Evidence files and hourly counts"
$evidence = Join-Path $Root "backend\storage\evidence"
if (Test-Path -LiteralPath $evidence) { Copy-Item -LiteralPath $evidence -Destination (Join-Path $tmp "evidence") -Recurse }
$state = Join-Path $Root "edge\state"
if (Test-Path -LiteralPath $state) { Copy-Item -LiteralPath $state -Destination (Join-Path $tmp "edge_state") -Recurse }

# Replace the previous backup only once the new one is complete.
Remove-Item -LiteralPath $Dest -Recurse -Force -ErrorAction SilentlyContinue
# A virus scanner or file watcher may still hold the freshly copied files: retry for a while.
for ($i = 0; $i -lt 30 -and -not (Test-Path -LiteralPath $Dest); $i++) {
    try { Rename-Item -LiteralPath $tmp -NewName (Split-Path -Leaf $Dest) -ErrorAction Stop } catch { Start-Sleep -Seconds 2 }
}
if (-not (Test-Path -LiteralPath (Join-Path $Dest "traffic.dump"))) { Fail "cannot rename $tmp to $Dest; the backup is complete, rename the folder by hand" }
$files = @(Get-ChildItem -LiteralPath $Dest -Recurse -File)
Write-Host ("Backup saved: {0} ({1} files, {2:n0} MB)" -f $Out, $files.Count, (($files | Measure-Object Length -Sum).Sum / 1MB)) -ForegroundColor Green
