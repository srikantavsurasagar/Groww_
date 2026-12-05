# Start the Groww RAG backend (FastAPI) for local development.
#
# Usage (from the repo root):
#   .\scripts\dev.ps1
#   .\scripts\dev.ps1 -Port 8001
#
# Creates/activates .venv if present, then runs uvicorn with reload.

param(
    [int]$Port = 8000,
    [string]$HostAddress = "127.0.0.1",
    [switch]$NoReload
)

$ErrorActionPreference = "Stop"

$RepoRoot = Split-Path -Parent $PSScriptRoot
Set-Location $RepoRoot

$VenvActivate = Join-Path $RepoRoot ".venv\Scripts\Activate.ps1"
if (Test-Path $VenvActivate) {
    . $VenvActivate
}
else {
    Write-Warning "No .venv found at $VenvActivate. Using the active Python environment."
}

$uvicornArgs = @(
    "backend.app.main:app",
    "--host", $HostAddress,
    "--port", "$Port"
)
if (-not $NoReload) {
    $uvicornArgs += "--reload"
}

Write-Host "Starting API on http://${HostAddress}:$Port (docs at /docs)" -ForegroundColor Cyan
python -m uvicorn @uvicornArgs
