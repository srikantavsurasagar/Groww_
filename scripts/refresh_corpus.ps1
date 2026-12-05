# Rebuild the RAG corpus end-to-end:
#   load -> chunk -> embed -> index
#
# Usage (from the repo root):
#   .\scripts\refresh_corpus.ps1
#   .\scripts\refresh_corpus.ps1 -Stage load
#
# Stage 1 (load) is implemented in Phase 1; later stages follow in order.
# Each stage is invoked separately so a failure stops the chain.

param(
    [ValidateSet("all", "load", "chunk", "embed", "index")]
    [string]$Stage = "all"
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

$Stages = if ($Stage -eq "all") { @("load", "chunk", "embed", "index") } else { @($Stage) }

foreach ($step in $Stages) {
    Write-Host "==> ingest $step" -ForegroundColor Cyan
    python -m backend.app.cli.ingest $step
    if ($LASTEXITCODE -ne 0) {
        throw "ingest $step failed with exit code $LASTEXITCODE"
    }
}

Write-Host "Corpus refresh complete." -ForegroundColor Green
