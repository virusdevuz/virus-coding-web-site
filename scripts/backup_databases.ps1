param(
    [string]$OutputDirectory = "backups"
)

$ErrorActionPreference = "Stop"
$Root = Split-Path -Parent $PSScriptRoot
Set-Location $Root
$PgDump = Get-Command pg_dump -ErrorAction SilentlyContinue
if (-not $PgDump) {
    Write-Host "pg_dump topilmadi. PostgreSQL client tools o'rnatilishi kerak." -ForegroundColor Red
    exit 1
}
if (-not (Test-Path ".env")) { throw ".env topilmadi." }

$EnvMap = @{}
Get-Content ".env" | ForEach-Object {
    if ($_ -match "^\s*([A-Z0-9_]+)\s*=\s*(.*)\s*$") {
        $EnvMap[$matches[1]] = $matches[2]
    }
}
if (-not $EnvMap["TIDB_DATABASE_URL"] -or -not $EnvMap["NEON_DATABASE_URL"]) {
    throw "TIDB_DATABASE_URL yoki NEON_DATABASE_URL .env da mavjud emas."
}
New-Item -ItemType Directory -Force -Path $OutputDirectory | Out-Null
$Stamp = Get-Date -Format "yyyyMMdd-HHmmss"
$MainFile = Join-Path $OutputDirectory "virus-main-$Stamp.dump"
$AuthFile = Join-Path $OutputDirectory "virus-auth-$Stamp.dump"

Write-Host "Main database backup yaratilmoqda..." -ForegroundColor Cyan
& $PgDump $EnvMap["TIDB_DATABASE_URL"] --format=custom --no-owner --file=$MainFile
Write-Host "Auth database backup yaratilmoqda..." -ForegroundColor Cyan
& $PgDump $EnvMap["NEON_DATABASE_URL"] --format=custom --no-owner --file=$AuthFile
Write-Host "Backups tayyor: $MainFile, $AuthFile" -ForegroundColor Green
Write-Host "Restore: pg_restore --clean --if-exists --no-owner --dbname=<URL> <file>" -ForegroundColor Yellow
