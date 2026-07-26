$ErrorActionPreference = "Stop"

$root = Split-Path -Parent $PSScriptRoot
$dashboard = Join-Path $root "apps\dashboard"

Push-Location $dashboard
try {
    if (-not (Test-Path ".env.local")) {
        Copy-Item ".env.local.example" ".env.local"
        Write-Host "Created apps/dashboard/.env.local from example. Review secrets before production use."
    }

    Write-Host "Generating Prisma client..."
    pnpm prisma generate

    Write-Host "Starting dashboard at http://localhost:3000"
    pnpm dev
}
finally {
    Pop-Location
}
