# Start the whole demo with one command (README "Sistemi nasil calistiririm").
#   PostgreSQL + MediaMTX (Docker), backend (node dist/main), frontend (Vite dev server),
#   two looping video streams (ffmpeg -> RTSP) and two edge processes (CAM-01, CAM-02).
# Usage (repo root):  powershell -ExecutionPolicy Bypass -File scripts\demo_start.ps1
# Stop with scripts\demo_stop.ps1. Logs and process ids: .demo\ (git-ignored).
# Demo users (created when missing; local demo only):
#   admin@demo.local / Demo-Admin-2026, operator@demo.local / Demo-Operator-2026,
#   auditor@demo.local / Demo-Auditor-2026
param(
    [string]$Cam01Video = "samples\cam01.mp4",
    [string]$Cam02Video = "samples\cam02.mp4",
    [switch]$SkipBuild,         # reuse backend\dist (faster restart)
    [switch]$SingleCamera       # fallback for a slow computer: only CAM-01 (one stream, one edge process)
)

# Continue: in Windows PowerShell 5.1 a native tool writing to stderr (docker, npm) would abort
# the script under "Stop"; every step checks its own result instead.
$ErrorActionPreference = "Continue"
$Root = Split-Path -Parent $PSScriptRoot
$Demo = Join-Path $Root ".demo"
$Logs = Join-Path $Demo "logs"
$PidFile = Join-Path $Demo "pids.json"
$StopFile = Join-Path $Demo "stop"
$Api = "http://localhost:3000/api/v1"

$DemoUsers = @(
    @{ email = "admin@demo.local";    password = "Demo-Admin-2026";    fullName = "Demo Admin";    role = "ADMIN" },
    @{ email = "operator@demo.local"; password = "Demo-Operator-2026"; fullName = "Demo Operator"; role = "OPERATOR" },
    @{ email = "auditor@demo.local";  password = "Demo-Auditor-2026";  fullName = "Demo Auditor";  role = "AUDITOR" }
)
# plates: country of the plate rules (decision 96), given to both the edge and the backend camera.
# The CAM-01 demo video is from India; the default everywhere else is TR.
$Cameras = @(
    @{ id = "CAM-01"; name = "CAM-01 RideSafe (arka)";   stream = "cam01"; port = 8001; video = $Cam01Video; config = "config/cam01.yaml"; plates = "IN"; envKey = "CAM01_API_KEY" },
    @{ id = "CAM-02"; name = "CAM-02 HELMET (Mandalay)"; stream = "cam02"; port = 8002; video = $Cam02Video; config = "config/cam02.yaml"; plates = "TR"; envKey = "CAM02_API_KEY" }
)
if ($SingleCamera) { $Cameras = @($Cameras | Where-Object { $_.id -eq "CAM-01" }) }

function Step($msg) { Write-Host "==> $msg" -ForegroundColor Cyan }
function Fail($msg) { Write-Host "ERROR: $msg" -ForegroundColor Red; exit 1 }

# Listening on IPv4 or IPv6 loopback (Vite listens on ::1 only).
function Test-Port([int]$port) {
    foreach ($addr in [Net.IPAddress]::Loopback, [Net.IPAddress]::IPv6Loopback) {
        $c = New-Object Net.Sockets.TcpClient($addr.AddressFamily)
        try { $c.Connect($addr, $port); return $true } catch { } finally { $c.Close() }
    }
    return $false
}

function Wait-Until([scriptblock]$cond, [int]$seconds, [string]$what) {
    $end = (Get-Date).AddSeconds($seconds)
    while ((Get-Date) -lt $end) {
        if (& $cond) { return }
        Start-Sleep -Seconds 2
    }
    Fail "$what did not come up within $seconds s (see $Logs)"
}

function Read-EnvFile([string]$path) {
    $vals = @{}
    foreach ($line in Get-Content -LiteralPath $path -Encoding UTF8) {
        if ($line -cmatch '^\s*([A-Za-z_][A-Za-z0-9_]*)\s*=\s*(.*)$') { $vals[$Matches[1]] = $Matches[2].Trim().Trim('"') }
    }
    return $vals
}

$script:Procs = @()
function Start-Logged([string]$name, [string]$file, [string[]]$argList, [string]$dir) {
    $p = Start-Process -FilePath $file -ArgumentList $argList -WorkingDirectory $dir -WindowStyle Hidden -PassThru `
        -RedirectStandardOutput (Join-Path $Logs "$name.log") -RedirectStandardError (Join-Path $Logs "$name.err.log")
    $script:Procs += [pscustomobject]@{ name = $name; pid = $p.Id }
    $script:Procs | ConvertTo-Json | Set-Content -LiteralPath $PidFile -Encoding UTF8
    return $p
}

function Invoke-Api([string]$method, [string]$path, $body, [string]$token, [switch]$Quiet) {
    $h = @{}
    if ($token) { $h["Authorization"] = "Bearer $token" }
    $json = $null
    if ($null -ne $body) { $json = [Text.Encoding]::UTF8.GetBytes(($body | ConvertTo-Json -Depth 5)) }
    try {
        return Invoke-RestMethod -Method $method -Uri "$Api$path" -Headers $h -ContentType "application/json; charset=utf-8" -Body $json -ErrorAction Stop
    } catch {
        if ($Quiet) { return $null }
        Fail "$method $path failed: $($_.Exception.Message)"
    }
}

# Native command through cmd.exe, output appended to a log; returns the exit code.
function Invoke-Logged([string]$cmdLine, [string]$log) {
    cmd.exe /c "$cmdLine >> `"$log`" 2>&1"
    return $LASTEXITCODE
}
function Test-Docker { cmd.exe /c "docker info >nul 2>&1"; return $LASTEXITCODE -eq 0 }

# ------------------------------------------------------------------ checks
Step "Checking prerequisites"
if (Test-Path -LiteralPath $PidFile) { Fail "a demo seems to be running (.demo\pids.json). Run scripts\demo_stop.ps1 first." }
foreach ($port in @(3000, 5173) + @($Cameras | ForEach-Object { $_.port })) { if (Test-Port $port) { Fail "port $port is already in use" } }
foreach ($cmd in "docker", "node", "npm", "ffmpeg") {
    if (-not (Get-Command $cmd -ErrorAction SilentlyContinue)) { Fail "'$cmd' not found on PATH (README: on kosullar)" }
}
$need = @("backend\.env", "frontend\.env", "infra\.env", "backend\node_modules", "frontend\node_modules",
          "edge\.venv\Scripts\python.exe", "models\yolo26s-helmet6-v2.pt") + @($Cameras | ForEach-Object { $_.video })
foreach ($n in $need) { if (-not (Test-Path -LiteralPath (Join-Path $Root $n))) { Fail "missing: $n (README: on kosullar)" } }
$freeGB = (Get-PSDrive -Name ($Root.Substring(0, 1))).Free / 1GB
if ($freeGB -lt 15) { Write-Host ("WARNING: only {0:n1} GB free on the system disk; two edge processes may need ~15 GB (page file)" -f $freeGB) -ForegroundColor Yellow }

New-Item -ItemType Directory -Force -Path $Logs | Out-Null
Remove-Item -LiteralPath $StopFile -ErrorAction SilentlyContinue

# ------------------------------------------------------------------ docker
Step "Starting PostgreSQL and MediaMTX (Docker)"
if (-not (Test-Docker)) {
    $dd = Join-Path $env:ProgramFiles "Docker\Docker\Docker Desktop.exe"
    if (-not (Test-Path -LiteralPath $dd)) { Fail "Docker is not running" }
    Write-Host "    starting Docker Desktop..."
    Start-Process -FilePath $dd
    Wait-Until { Test-Docker } 180 "Docker Desktop"
}
$compose = Join-Path $Root "infra\docker-compose.yml"
$dockerLog = Join-Path $Logs "docker.log"
if ((Invoke-Logged "docker compose -f `"$compose`" up -d postgres mediamtx" $dockerLog) -ne 0) { Fail "docker compose up failed (.demo\logs\docker.log)" }
Wait-Until { (cmd.exe /c "docker inspect -f {{.State.Health.Status}} kask-ihlal-postgres-1 2>nul") -eq "healthy" } 120 "PostgreSQL"

# ------------------------------------------------------------------ backend
$backend = Join-Path $Root "backend"
Push-Location $backend
try {
    Step "Preparing the database (migrations, app user, first Admin)"
    $setupLog = Join-Path $Logs "backend-setup.log"
    if (-not (Test-Path -LiteralPath "src\generated")) {
        if ((Invoke-Logged "npm run prisma:generate" $setupLog) -ne 0) { Fail "prisma generate failed (.demo\logs\backend-setup.log)" }
    }
    if ((Invoke-Logged "npm run db:migrate" $setupLog) -ne 0) { Fail "npm run db:migrate failed (.demo\logs\backend-setup.log)" }
    if ((Invoke-Logged "npm run db:seed" $setupLog) -ne 0) { Fail "npm run db:seed failed (.demo\logs\backend-setup.log)" }
    if (-not $SkipBuild -or -not (Test-Path -LiteralPath "dist\main.js")) {
        Step "Building the backend"
        if ((Invoke-Logged "npm run build" $setupLog) -ne 0) { Fail "npm run build failed (.demo\logs\backend-setup.log)" }
    }
} finally { Pop-Location }

Step "Starting the backend (http://localhost:3000)"
Start-Logged "backend" "node" @("dist/main") $backend | Out-Null
Wait-Until { Test-Port 3000 } 90 "Backend"

# ------------------------------------------------------------------ users and cameras
Step "Demo users and cameras"
$envB = Read-EnvFile (Join-Path $backend ".env")
$token = $null
foreach ($cred in @(@{ e = $envB["SEED_ADMIN_EMAIL"]; p = $envB["SEED_ADMIN_PASSWORD"] }, @{ e = $DemoUsers[0].email; p = $DemoUsers[0].password })) {
    if (-not $token -and $cred.e -and $cred.p) {
        $login = Invoke-Api POST "/auth/login" @{ email = $cred.e; password = $cred.p } -Quiet
        if ($login) { $token = $login.accessToken }
    }
}
if (-not $token) { Fail "cannot log in with SEED_ADMIN_* from backend\.env" }
$existing = @((Invoke-Api GET "/users?pageSize=100" $null $token).items)
foreach ($u in $DemoUsers) {
    if ($existing | Where-Object { $_.email -eq $u.email }) { Write-Host "    user $($u.email) exists" }
    else { Invoke-Api POST "/users" $u $token | Out-Null; Write-Host "    user $($u.email) created ($($u.role))" }
}
$haveCams = @(Invoke-Api GET "/cameras" $null $token | ForEach-Object { $_.id })
$envLines = @()
foreach ($c in $Cameras) {
    $fields = @{ name = $c.name; streamUrl = "http://localhost:$($c.port)/stream/$($c.id).mjpg"; plateFormat = $c.plates }
    if ($haveCams -contains $c.id) {
        $fields["rotateKey"] = $true
        $r = Invoke-Api PATCH "/cameras/$($c.id)" $fields $token
    } else {
        $fields["id"] = $c.id
        $r = Invoke-Api POST "/cameras" $fields $token
    }
    if (-not $r.apiKey) { Fail "no API key returned for $($c.id)" }
    $envLines += "$($c.envKey)=$($r.apiKey)"
    Write-Host "    camera $($c.id) ready (new key written to edge\.env)"
}
# UTF-8 without BOM: the edge reads KEY=VALUE lines.
[IO.File]::WriteAllText((Join-Path $Root "edge\.env"), (($envLines -join "`n") + "`n"), (New-Object Text.UTF8Encoding($false)))

# ------------------------------------------------------------------ frontend
Step "Starting the frontend (http://localhost:5173)"
Start-Logged "frontend" "cmd.exe" @("/c", "npm run dev -- --port 5173 --strictPort") (Join-Path $Root "frontend") | Out-Null
Wait-Until { Test-Port 5173 } 90 "Frontend"

# ------------------------------------------------------------------ streams and edge
Step "Starting the video streams (RTSP)"
foreach ($c in $Cameras) {
    $video = (Resolve-Path -LiteralPath (Join-Path $Root $c.video)).Path
    Start-Logged "stream-$($c.stream)" "ffmpeg" @("-nostdin", "-loglevel", "error", "-re", "-stream_loop", "-1", "-i", "`"$video`"",
        "-c", "copy", "-rtsp_transport", "tcp", "-f", "rtsp", "rtsp://localhost:8554/$($c.stream)") $Root | Out-Null
}
Start-Sleep -Seconds 3

Step "Starting the edge processes (model loading takes ~30 s)"
$edge = Join-Path $Root "edge"
$py = Join-Path $edge ".venv\Scripts\python.exe"
$runner = Join-Path $Root "scripts\edge_runner.py"
foreach ($c in $Cameras) {
    Start-Logged "edge-$($c.stream)" $py @("`"$runner`"", "`"$StopFile`"", "--config", $c.config, "--plate-format", $c.plates) $edge | Out-Null
}
foreach ($c in $Cameras) { Wait-Until { Test-Port $c.port } 180 "Edge $($c.id)" }

Write-Host ""
Write-Host "Demo is running." -ForegroundColor Green
Write-Host "  Panel:      http://localhost:5173"
foreach ($u in $DemoUsers) { Write-Host ("  {0,-9} {1} / {2}" -f $u.role, $u.email, $u.password) }
if ($SingleCamera) { Write-Host "  Single camera mode: only CAM-01 runs; CAM-02 is shown as offline" }
Write-Host ("  Live views: " + (($Cameras | ForEach-Object { "http://localhost:$($_.port)/stream/$($_.id).mjpg" }) -join " , "))
Write-Host "  Logs:       .demo\logs\"
Write-Host "  Stop:       powershell -ExecutionPolicy Bypass -File scripts\demo_stop.ps1"
