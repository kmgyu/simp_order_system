param (
    [switch]$Volumes = $false
)

$ErrorActionPreference = "Stop"
Push-Location (Split-Path -Parent $PSScriptRoot)
try {
    if ($Volumes) {
        Write-Warning "Removing the Compose database volume."
        podman compose down -v
    }
    else {
        podman compose down
    }
    if ($LASTEXITCODE -ne 0) { throw "Podman Compose shutdown failed." }
}
finally {
    Pop-Location
}
