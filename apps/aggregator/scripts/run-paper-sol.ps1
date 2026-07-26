param(
    [string]$Python = "..\backtester\.venv\Scripts\python.exe",
    [string]$EnvFile = ".env.paper-sol"
)

$ErrorActionPreference = "Stop"

Get-Content $EnvFile | ForEach-Object {
    $line = $_.Trim()
    if ($line.Length -eq 0 -or $line.StartsWith("#")) {
        return
    }
    $parts = $line.Split("=", 2)
    if ($parts.Length -ne 2) {
        return
    }
    [Environment]::SetEnvironmentVariable($parts[0], $parts[1], "Process")
}

$env:PYTHONPATH = "src;..\..\packages\db\python"
& $Python -m tradingbot_aggregator.main
