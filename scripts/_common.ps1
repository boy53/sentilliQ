function Get-RepoRoot {
    return (Resolve-Path (Join-Path $PSScriptRoot "..")).Path
}

function Test-IsGoogleDrive {
    param([Parameter(Mandatory = $true)][string]$RepoRoot)
    $driveLetter = $RepoRoot.Substring(0, 1)
    $drive = Get-PSDrive -Name $driveLetter -ErrorAction SilentlyContinue
    return [bool]($drive -and ($drive.Description -match "Google Drive"))
}

function Get-BackendVenvDir {
    param([Parameter(Mandatory = $true)][string]$RepoRoot)
    if ($env:BACKEND_VENV_DIR) {
        return $env:BACKEND_VENV_DIR
    }
    if (Test-IsGoogleDrive -RepoRoot $RepoRoot) {
        return (Join-Path $env:LOCALAPPDATA "multimodal-misinfo-fyp\backend-venv")
    }
    return (Join-Path $RepoRoot "backend\.venv")
}

function Get-FrontendWorkDir {
    param([Parameter(Mandatory = $true)][string]$RepoRoot)
    if ($env:FRONTEND_WORK_DIR) {
        return $env:FRONTEND_WORK_DIR
    }
    if (Test-IsGoogleDrive -RepoRoot $RepoRoot) {
        return (Join-Path $env:LOCALAPPDATA "multimodal-misinfo-fyp\frontend-workspace")
    }
    return (Join-Path $RepoRoot "frontend")
}

function Sync-FrontendToWorkDir {
    param([Parameter(Mandatory = $true)][string]$RepoRoot)
    $srcDir = Join-Path $RepoRoot "frontend"
    $workDir = Get-FrontendWorkDir -RepoRoot $RepoRoot
    if ($srcDir -ne $workDir) {
        New-Item -ItemType Directory -Force -Path $workDir | Out-Null
        & robocopy $srcDir $workDir /MIR /XD node_modules dist coverage .vite /NFL /NDL /NJH /NJS /NP | Out-Null
        if ($LASTEXITCODE -ge 8) {
            throw "robocopy to frontend workspace failed with exit code $LASTEXITCODE"
        }
        $global:LASTEXITCODE = 0
    }
    return $workDir
}

function Sync-FrontendFromWorkDir {
    param([Parameter(Mandatory = $true)][string]$RepoRoot)
    $srcDir = Join-Path $RepoRoot "frontend"
    $workDir = Get-FrontendWorkDir -RepoRoot $RepoRoot
    if ($srcDir -ne $workDir) {
        foreach ($sub in @("src", "tests")) {
            & robocopy (Join-Path $workDir $sub) (Join-Path $srcDir $sub) /MIR /NFL /NDL /NJH /NJS /NP | Out-Null
            if ($LASTEXITCODE -ge 8) {
                throw "robocopy $sub back to repo failed with exit code $LASTEXITCODE"
            }
        }
        $lockFile = Join-Path $workDir "package-lock.json"
        if (Test-Path $lockFile) {
            Copy-Item -Force $lockFile (Join-Path $srcDir "package-lock.json")
        }
        $global:LASTEXITCODE = 0
    }
}
