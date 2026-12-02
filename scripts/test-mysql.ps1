param (
    [switch]$AllTests
)

$ErrorActionPreference = "Stop"
$repoRoot = Split-Path -Parent $PSScriptRoot
$pythonPath = Join-Path $repoRoot "capybara_qr_order/venv/Scripts/python.exe"
if (-not (Test-Path -LiteralPath $pythonPath)) {
    throw "Project venv is missing. Prepare capybara_qr_order/venv first."
}

Push-Location $repoRoot
try {
    podman compose -p capybara-test -f compose.test.yml config --quiet
    if ($LASTEXITCODE -ne 0) { throw "Test Compose configuration validation failed." }

    podman compose -p capybara-test -f compose.test.yml up -d --wait --wait-timeout 180
    if ($LASTEXITCODE -ne 0) { throw "Test database startup failed." }

    Set-Location (Join-Path $repoRoot "capybara_qr_order")
    $target = if ($AllTests) { "tests" } else { "tests/test_database_environment.py" }
    & $pythonPath -B -m pytest --mysql -p no:cacheprovider -q $target
    if ($LASTEXITCODE -ne 0) { throw "MySQL pytest run failed (exit code $LASTEXITCODE)." }
}
finally {
    Pop-Location
}
