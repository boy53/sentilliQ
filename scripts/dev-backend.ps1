$ErrorActionPreference = "Stop"
. (Join-Path $PSScriptRoot "_common.ps1")

$RepoRoot = Get-RepoRoot
$BackendDir = Join-Path $RepoRoot "backend"
$VenvDir = Get-BackendVenvDir -RepoRoot $RepoRoot
$VenvPython = Join-Path $VenvDir "Scripts\python.exe"

if (-not (Test-Path $VenvPython)) {
    throw "Backend virtual environment not found at $VenvDir. Run scripts/setup.ps1 first."
}

$env:PYTHONPATH = $RepoRoot
Push-Location $BackendDir
try {
    & $VenvPython -m uvicorn app.main:app --reload --host 127.0.0.1 --port 8000 --no-access-log
} finally {
    Pop-Location
}
