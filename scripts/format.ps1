$ErrorActionPreference = "Stop"
. (Join-Path $PSScriptRoot "_common.ps1")

$RepoRoot = Get-RepoRoot
$BackendDir = Join-Path $RepoRoot "backend"
$VenvDir = Get-BackendVenvDir -RepoRoot $RepoRoot
$VenvPython = Join-Path $VenvDir "Scripts\python.exe"

if (-not (Test-Path $VenvPython)) {
    throw "Backend virtual environment not found at $VenvDir. Run scripts/setup.ps1 first."
}

Write-Host "Formatting Python code with Ruff..."
& $VenvPython -m ruff check --config (Join-Path $BackendDir "pyproject.toml") --fix `
    (Join-Path $RepoRoot "backend\app") `
    (Join-Path $RepoRoot "backend\tests") `
    (Join-Path $RepoRoot "shared") `
    (Join-Path $RepoRoot "ai") `
    (Join-Path $RepoRoot "tests")
if ($LASTEXITCODE -ne 0) { throw "Ruff check --fix failed" }

& $VenvPython -m ruff format --config (Join-Path $BackendDir "pyproject.toml") `
    (Join-Path $RepoRoot "backend\app") `
    (Join-Path $RepoRoot "backend\tests") `
    (Join-Path $RepoRoot "shared") `
    (Join-Path $RepoRoot "ai") `
    (Join-Path $RepoRoot "tests")
if ($LASTEXITCODE -ne 0) { throw "Ruff format failed" }

Write-Host "Formatting frontend code with Prettier..."
$FrontendWorkDir = Sync-FrontendToWorkDir -RepoRoot $RepoRoot
Push-Location $FrontendWorkDir
try {
    & npm run format
    if ($LASTEXITCODE -ne 0) { throw "Prettier format failed" }
} finally {
    Pop-Location
}
Sync-FrontendFromWorkDir -RepoRoot $RepoRoot
