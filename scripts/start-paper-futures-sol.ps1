param(
    [switch]$ReplayOnly,
    [switch]$KeepSignalBacklog
)

$ErrorActionPreference = "Stop"

$root = Split-Path -Parent $PSScriptRoot
$symbols = @(
    "SOLUSDT",
    "BTCUSDT",
    "ETHUSDT",
    "BNBUSDT",
    "XRPUSDT",
    "ADAUSDT",
    "DOGEUSDT",
    "AVAXUSDT",
    "LINKUSDT",
    "PAXGUSDT",
    "XAUUSDT"
)
$mlSymbols = @(
    "SOLUSDT",
    "BTCUSDT",
    "ETHUSDT",
    "BNBUSDT",
    "XRPUSDT",
    "ADAUSDT",
    "DOGEUSDT",
    "AVAXUSDT",
    "LINKUSDT",
    "PAXGUSDT",
    "XAUUSDT"
)

function Reset-RedisGroup {
    param(
        [string]$Stream,
        [string]$Group
    )

    try {
        docker exec trading-bot-redis redis-cli XGROUP DESTROY $Stream $Group | Out-Null
    }
    catch {
        Write-Host "Could not reset group $Group on $Stream. Continuing startup."
    }
}

Write-Host "Stopping existing paper services before starting futures-paper expanded universe..."
& (Join-Path $PSScriptRoot "stop-paper-sol.ps1")

Write-Host "Starting futures-paper expanded universe pipeline..."
if (-not $KeepSignalBacklog) {
    Write-Host "Resetting consumer groups to latest streams to avoid stale backlog entries..."
    foreach ($symbol in $symbols) {
        Reset-RedisGroup -Stream "md:binance:${symbol}:candle:5m" -Group "engine-ta-paper-futures-sol"
        Reset-RedisGroup -Stream "md:binance:${symbol}:candle:5m" -Group "engine-ml-paper-futures-sol"
    }
    Reset-RedisGroup -Stream "signal:ta" -Group "aggregator-paper-futures-sol"
    Reset-RedisGroup -Stream "signal:ml" -Group "aggregator-paper-futures-sol"
    Reset-RedisGroup -Stream "signal:arb" -Group "aggregator-paper-futures-sol"
    Reset-RedisGroup -Stream "signal:sentiment" -Group "aggregator-paper-futures-sol"
    foreach ($symbol in $symbols) {
        Reset-RedisGroup -Stream "md:binance:${symbol}:depth" -Group "engine-arb-paper-futures-sol"
    }
}

if (-not $ReplayOnly) {
    Write-Host "1. ingestor expanded Binance websocket universe"
    Start-Process powershell -WindowStyle Hidden -WorkingDirectory "$root\apps\ingestor" -ArgumentList @(
        "-NoExit",
        "-ExecutionPolicy", "Bypass",
        "-File", ".\scripts\run-paper-sol.ps1",
        "-EnvFile", ".env.paper-futures-sol"
    )
}
else {
    Write-Host "1. ingestor skipped; replay-only mode"
}

Write-Host "2. engine-ta expanded smart-aggressive two-way futures profile"
Start-Process powershell -WindowStyle Hidden -WorkingDirectory "$root\apps\engine-ta" -ArgumentList @(
    "-NoExit",
    "-ExecutionPolicy", "Bypass",
    "-File", ".\scripts\run-paper-sol.ps1",
    "-EnvFile", ".env.paper-futures-sol"
)

Write-Host "3. engine-ml expanded XGBoost inference"
foreach ($symbol in $mlSymbols) {
    Start-Process powershell -WindowStyle Hidden -WorkingDirectory "$root\apps\engine-ml" -ArgumentList @(
        "-NoExit",
        "-ExecutionPolicy", "Bypass",
        "-File", ".\scripts\run-paper-ml.ps1",
        "-EnvFile", ".env.paper-futures-sol-$symbol"
    )
}

Write-Host "4. engine-arb Binance orderbook market-making/arb signal feed"
Start-Process powershell -WindowStyle Hidden -WorkingDirectory "$root\apps\engine-arb" -ArgumentList @(
    "-NoExit",
    "-ExecutionPolicy", "Bypass",
    "-File", ".\scripts\run-paper-arb.ps1",
    "-EnvFile", ".env.paper-futures-sol"
)

Write-Host "5. engine-sentiment RSS/news keyword-fallback signal feed"
Start-Process powershell -WindowStyle Hidden -WorkingDirectory "$root\apps\engine-sentiment" -ArgumentList @(
    "-NoExit",
    "-ExecutionPolicy", "Bypass",
    "-File", ".\scripts\run-paper-sentiment.ps1",
    "-EnvFile", ".env.paper-futures-sol"
)

Write-Host "6. aggregator futures-paper expanded universe long/short with TA+ML+SENT + ARB telemetry"
Start-Process powershell -WindowStyle Hidden -WorkingDirectory "$root\apps\aggregator" -ArgumentList @(
    "-NoExit",
    "-ExecutionPolicy", "Bypass",
    "-File", ".\scripts\run-paper-sol.ps1",
    "-EnvFile", ".env.paper-futures-sol"
)

Write-Host "Futures-paper expanded universe pipeline start commands launched."
Write-Host "Check status with: .\scripts\status-paper-futures-sol.ps1"
if ($ReplayOnly) {
    Write-Host "Replay data with: .\scripts\replay-sol-from-db.ps1 -Limit 250 -DelayMs 250"
}
