$ErrorActionPreference = "Stop"
. (Join-Path $PSScriptRoot "_common.ps1")

$RepoRoot = Get-RepoRoot
$FrontendWorkDir = Sync-FrontendToWorkDir -RepoRoot $RepoRoot

Push-Location $FrontendWorkDir
try {
    & npm run dev -- --host 127.0.0.1 --port 5173
} finally {
    Pop-Location
}
