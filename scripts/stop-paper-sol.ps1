$ErrorActionPreference = "Stop"

$root = (Resolve-Path (Join-Path $PSScriptRoot "..")).Path

# Avoid Win32_Process/CIM here. On some Windows sessions that provider can hang,
# which makes an emergency restart of the paper bot unreliable.
$processes = Get-Process python -ErrorAction SilentlyContinue |
    Where-Object {
        $_.Path -and (
            $_.Path.StartsWith($root, [System.StringComparison]::OrdinalIgnoreCase) -or
            $_.Path.EndsWith("\Python313\python.exe", [System.StringComparison]::OrdinalIgnoreCase)
        )
    }

$shells = @()

if (-not $processes -and -not $shells) {
    Write-Host "No paper SOL Python services are running."
    exit 0
}

foreach ($process in $processes) {
    Write-Host "Stopping PID $($process.Id): $($process.Path)"
    Stop-Process -Id $process.Id -Force -ErrorAction SilentlyContinue
}

foreach ($shell in $shells) {
    Write-Host "Stopping shell PID $($shell.ProcessId): $($shell.CommandLine)"
    Stop-Process -Id $shell.ProcessId -Force -ErrorAction SilentlyContinue
}

Write-Host "Stopped paper SOL services."
