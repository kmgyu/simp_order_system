$ErrorActionPreference = "Stop"
$repoRoot = Split-Path -Parent $PSScriptRoot
Push-Location $repoRoot
try {
    if (-not (Test-Path -LiteralPath ".env")) {
        Copy-Item -LiteralPath ".env.example" -Destination ".env"
    }

    podman compose config --quiet
    if ($LASTEXITCODE -ne 0) { throw "Compose configuration validation failed." }

    podman info --format '{{.Host.OS}}' > $null
    if ($LASTEXITCODE -ne 0) { throw "Start the Podman machine before running this script." }

    podman compose up -d --build --wait --wait-timeout 180
    if ($LASTEXITCODE -ne 0) { throw "Podman Compose startup failed." }

    & (Join-Path $PSScriptRoot "verify-env.ps1")
    Write-Host "Environment startup and verification passed."
}
finally {
    Pop-Location
}
