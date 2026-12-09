$ErrorActionPreference = "Stop"
. (Join-Path $PSScriptRoot "_common.ps1")

$RepoRoot = Get-RepoRoot
$EnvFile = Join-Path $RepoRoot ".env"
$EnvExample = Join-Path $RepoRoot ".env.example"

if (-not (Test-Path $EnvFile) -and (Test-Path $EnvExample)) {
    Copy-Item $EnvExample $EnvFile
    Write-Host "Created .env from .env.example"
}

$BackendDir = Join-Path $RepoRoot "backend"
$VenvDir = Get-BackendVenvDir -RepoRoot $RepoRoot
$VenvPython = Join-Path $VenvDir "Scripts\python.exe"

if (-not (Test-Path $VenvPython)) {
    New-Item -ItemType Directory -Force -Path (Split-Path $VenvDir -Parent) | Out-Null
    Write-Host "Creating Python 3.12 virtual environment at $VenvDir..."
    $pyCmd = Get-Command py -ErrorAction SilentlyContinue
    if ($pyCmd) {
        & py -3.12 -m venv $VenvDir
    } else {
        & python -m venv $VenvDir
    }
}

Write-Host "Installing backend Python dependencies..."
& $VenvPython -m pip install --upgrade pip
if ($LASTEXITCODE -ne 0) {
    throw "Packaging tool upgrade failed with exit code $LASTEXITCODE"
}
& $VenvPython -m pip install -e "${BackendDir}[dev,nlp]"
if ($LASTEXITCODE -ne 0) {
    throw "Backend dependency installation failed with exit code $LASTEXITCODE"
}

Write-Host "Installing frontend Node dependencies..."
$FrontendWorkDir = Sync-FrontendToWorkDir -RepoRoot $RepoRoot
Push-Location $FrontendWorkDir
try {
    & npm.cmd ci --no-audit --no-fund
    if ($LASTEXITCODE -ne 0) {
        throw "Frontend npm dependency installation failed with exit code $LASTEXITCODE"
    }
} finally {
    Pop-Location
}
Write-Host "Setup complete."
