param(
    [switch]$SkipSeed,
    [switch]$SkipDependencies,
    [switch]$SkipServer,
    [switch]$InstallRedis
)

$ErrorActionPreference = "Stop"
$Root = Split-Path -Parent $PSScriptRoot
Set-Location $Root
Write-Host "Virus-Coding setup — Code • Build • Innovate" -ForegroundColor Cyan

if (-not (Test-Path ".venv")) {
    Write-Host "Creating Python virtual environment..."
    python -m venv .venv
}

$Python = Join-Path $Root ".venv\Scripts\python.exe"
if (-not (Test-Path $Python)) {
    throw "Virtual environment python not found. Ensure Python 3.12+ is installed."
}

if (-not $SkipDependencies) {
    & $Python -m pip install --upgrade pip
    & $Python -m pip install -r requirements.txt -r requirements-dev.txt
}

if (-not (Test-Path ".env")) {
    Copy-Item ".env.example" ".env"
    Write-Host "Created .env from .env.example." -ForegroundColor Yellow
    Write-Host "Fill TIDB_DATABASE_URL, NEON_DATABASE_URL, Gmail SMTP and Google OAuth values, then re-run setup." -ForegroundColor Yellow
    exit 1
}

if ($InstallRedis) {
    $RedisDir = Join-Path $Root "tools\redis"
    $RedisServer = Join-Path $RedisDir "redis-server.exe"
    $NeedRedis = -not (Test-Path $RedisServer)
    if (-not $NeedRedis) {
        $VersionLine = & $RedisServer --version 2>$null
        if ($VersionLine -match "v=(\d+)\.(\d+)") {
            $Major = [int]$Matches[1]
            $Minor = [int]$Matches[2]
            if ($Major -lt 6 -or ($Major -eq 6 -and $Minor -lt 2)) {
                Write-Host "Existing portable Redis is too old for Celery; upgrading..." -ForegroundColor Yellow
                $NeedRedis = $true
            }
        }
    }
    if ($NeedRedis) {
        Write-Host "Downloading portable Redis 8 for local Windows development..."
        New-Item -ItemType Directory -Force -Path (Join-Path $Root "tools") | Out-Null
        $Zip = Join-Path $env:TEMP "virus-redis.zip"
        $Extract = Join-Path $env:TEMP "virus-redis-extract"
        Invoke-WebRequest -Uri "https://github.com/redis-windows/redis-windows/releases/download/8.12.1/Redis-8.12.1-Windows-x64-msys2.zip" -OutFile $Zip -UseBasicParsing
        if (Test-Path $Extract) { Remove-Item $Extract -Recurse -Force }
        Expand-Archive -Path $Zip -DestinationPath $Extract -Force
        $Inner = Get-ChildItem $Extract -Directory | Select-Object -First 1
        New-Item -ItemType Directory -Force -Path $RedisDir | Out-Null
        Copy-Item (Join-Path $Inner.FullName "*") $RedisDir -Recurse -Force
    }
}

$RedisRunning = $false
$RedisCli = Join-Path $Root "tools\redis\redis-cli.exe"
if (-not (Test-Path $RedisCli)) { $RedisCli = Join-Path $env:TEMP "redis-win\redis-cli.exe" }
try {
    if (Test-Path $RedisCli) {
        $Pong = & $RedisCli ping 2>$null
        $RedisRunning = ($Pong -match "PONG")
    }
} catch {}

if (-not $RedisRunning -and -not (Test-Path (Join-Path $Root "tools\redis\redis-server.exe")) -and -not $InstallRedis) {
    Write-Host "Redis is not running. Use -InstallRedis to download portable Redis, or start Docker/Redis manually." -ForegroundColor Yellow
} elseif (-not $RedisRunning -and (Test-Path (Join-Path $Root "tools\redis\redis-server.exe"))) {
    Start-Process -FilePath (Join-Path $Root "tools\redis\redis-server.exe") -ArgumentList '--port 6379 --bind 127.0.0.1 --save "" --appendonly no' -WorkingDirectory (Join-Path $Root "tools\redis") -WindowStyle Hidden
}

& $Python manage.py check
& $Python manage.py migrate --database=default --noinput
& $Python manage.py migrate --database=auth --noinput
& $Python manage.py warm_databases

if (-not $SkipSeed) {
    $Answer = Read-Host "Seed 20 courses / 100 lessons / 300 coding tasks now? It may take several minutes (y/N)"
    if ($Answer -match "^[yY]") {
        & $Python manage.py seed_platform
    }
}

Write-Host "Migrations complete." -ForegroundColor Green
Write-Host "Create an admin if needed: .venv\Scripts\python manage.py createsuperuser" -ForegroundColor Cyan

if (-not $SkipServer) {
    Write-Host "Starting ASGI server at http://127.0.0.1:8000 ..." -ForegroundColor Green
    & $Python -m uvicorn config.asgi:application --host 127.0.0.1 --port 8000 --reload --log-level info
}
