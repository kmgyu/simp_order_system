$ErrorActionPreference = "Stop"
Push-Location (Split-Path -Parent $PSScriptRoot)
try {
    podman compose config --quiet
    if ($LASTEXITCODE -ne 0) { throw "Compose configuration validation failed." }

    podman compose exec -T backend python -B verify_environment.py
    if ($LASTEXITCODE -ne 0) { throw "Database/schema/seed verification failed." }

    foreach ($service in @("backend", "frontend")) {
        $containerPort = if ($service -eq "backend") { 3000 } else { 8080 }
        $binding = podman compose port $service $containerPort
        if ($LASTEXITCODE -ne 0) { throw "Unable to resolve the $service host port." }
        $binding = ($binding -join "").Trim()
        if ($binding -notmatch '^127\.0\.0\.1:\d+$') { throw "Unexpected host binding for $service." }

        $path = if ($service -eq "backend") { "/menu/1" } else { "/" }
        $ready = $false
        for ($attempt = 0; $attempt -lt 30; $attempt++) {
            try {
                $response = Invoke-WebRequest -Uri "http://$binding$path" -UseBasicParsing -TimeoutSec 5
                if ($response.StatusCode -eq 200) {
                    if ($service -eq "backend") {
                        $data = $response.Content | ConvertFrom-Json
                        if ($data.table_id -ne 1 -or @($data.categories).Count -lt 3) {
                            throw "Unexpected menu response."
                        }
                    }
                    $ready = $true
                    break
                }
            }
            catch {
                if ($attempt -eq 29) { throw "HTTP readiness failed for $service." }
                Start-Sleep -Seconds 2
            }
        }
        if (-not $ready) { throw "HTTP readiness failed for $service." }
        Write-Host "$service HTTP check passed at http://$binding$path"
    }
}
finally {
    Pop-Location
}
