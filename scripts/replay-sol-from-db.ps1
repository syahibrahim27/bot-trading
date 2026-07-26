param(
    [string]$Python = ".\apps\backtester\.venv\Scripts\python.exe",
    [string]$Symbol = "SOLUSDT",
    [int]$Limit = 250,
    [int]$DelayMs = 250
)

$ErrorActionPreference = "Stop"
$root = Split-Path -Parent $PSScriptRoot
Push-Location $root
try {
    $env:DATABASE_URL = "postgresql://trader:trader@localhost:55432/trading_bot"
    $env:REDIS_URL = "redis://localhost:6380/0"
    & $Python .\scripts\replay-sol-from-db.py --symbol $Symbol --exchange binance --timeframe 5m --limit $Limit --delay-ms $DelayMs
}
finally {
    Pop-Location
}
