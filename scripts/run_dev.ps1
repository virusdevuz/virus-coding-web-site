param(
    [switch]$InstallRedis,
    [switch]$SkipMigrations,
    [switch]$SkipSeed,
    [switch]$Worker
)

$ErrorActionPreference = "Stop"
$Root = Split-Path -Parent $PSScriptRoot
Set-Location $Root
$Python = Join-Path $Root ".venv\Scripts\python.exe"
if (-not (Test-Path $Python)) { $Python = "python" }

if (-not (Test-Path ".env")) { throw "Missing .env. Run scripts\setup.ps1 first." }

$Redis = Get-NetTCPConnection -LocalPort 6379 -State Listen -ErrorAction SilentlyContinue
if (-not $Redis) {
    $RedisExe = Join-Path $Root "tools\redis\redis-server.exe"
    if (-not (Test-Path $RedisExe)) {
        if ($InstallRedis) { & (Join-Path $PSScriptRoot "setup.ps1") -SkipDependencies -SkipSeed -SkipServer -InstallRedis }
        else { throw "Redis is not running. Start it or run: scripts\run_dev.ps1 -InstallRedis" }
    }
    Start-Process -FilePath $RedisExe -ArgumentList "--port 6379 --bind 127.0.0.1 --save `"`" --appendonly no" -WindowStyle Hidden
    Start-Sleep -Seconds 1
}

& $Python manage.py warm_databases
if (-not $SkipMigrations) {
    & $Python manage.py migrate --database=default --noinput
    & $Python manage.py migrate --database=auth --noinput
}
if (-not $SkipSeed) {
    $Count = (& $Python manage.py shell -c "from apps.courses.models import Course; print(Course.objects.count())" 2>$null | Select-Object -Last 1)
    if ($Count -match '^0$') { & $Python manage.py seed_platform }
}

if ($Worker) {
    $RedisCli = Join-Path $Root "tools\redis\redis-cli.exe"
    if (Test-Path $RedisCli) {
        $RedisInfo = (& $RedisCli INFO server 2>$null) -join "`n"
        if ($RedisInfo -match "redis_version:(\d+)\.(\d+)") {
            $Major = [int]$Matches[1]
            $Minor = [int]$Matches[2]
            if ($Major -lt 6 -or ($Major -eq 6 -and $Minor -lt 2)) {
                throw "Celery worker requires Redis 6.2+. Run scripts\setup.ps1 -InstallRedis to upgrade the portable Redis."
            }
        }
    }
    Start-Process -FilePath $Python -ArgumentList @("-m","celery","-A","config","worker","-l","info","--pool=solo") -WorkingDirectory $Root -WindowStyle Hidden
    Start-Process -FilePath $Python -ArgumentList @("-m","celery","-A","config","beat","-l","info","--schedule","logs\celerybeat-schedule") -WorkingDirectory $Root -WindowStyle Hidden
    Write-Host "Celery worker and beat started." -ForegroundColor Green
}

Write-Host "Starting Virus-Coding ASGI server on :8000..." -ForegroundColor Cyan
& $Python -m uvicorn config.asgi:application --host 127.0.0.1 --port 8000 --reload --log-level info
