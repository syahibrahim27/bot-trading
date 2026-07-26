param(
    [switch]$ReplayOnly
)

$ErrorActionPreference = "Stop"

$root = Split-Path -Parent $PSScriptRoot

Write-Host "Starting paper SOL pipeline..."
if (-not $ReplayOnly) {
    Write-Host "1. ingestor SOLUSDT native Binance websocket"
    Start-Process powershell -WindowStyle Hidden -WorkingDirectory "$root\apps\ingestor" -ArgumentList @(
        "-NoExit",
        "-ExecutionPolicy", "Bypass",
        "-File", ".\scripts\run-paper-sol.ps1"
    )
}
else {
    Write-Host "1. ingestor skipped; replay-only mode"
}

Write-Host "2. engine-ta SOLUSDT fast_ma/ema200_long_only"
Start-Process powershell -WindowStyle Hidden -WorkingDirectory "$root\apps\engine-ta" -ArgumentList @(
    "-NoExit",
    "-ExecutionPolicy", "Bypass",
    "-File", ".\scripts\run-paper-sol.ps1"
)

Write-Host "3. aggregator paper SOL buy-only"
Start-Process powershell -WindowStyle Hidden -WorkingDirectory "$root\apps\aggregator" -ArgumentList @(
    "-NoExit",
    "-ExecutionPolicy", "Bypass",
    "-File", ".\scripts\run-paper-sol.ps1"
)

Write-Host "Paper SOL pipeline start commands launched."
Write-Host "Check status with: .\scripts\status-paper-sol.ps1"
if ($ReplayOnly) {
    Write-Host "Replay data with: .\scripts\replay-sol-from-db.ps1 -Limit 250 -DelayMs 250"
}
