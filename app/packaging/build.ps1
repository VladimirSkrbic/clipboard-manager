<#
.SYNOPSIS
    Build DCXI ClipboardManager: lint -> tests -> icon -> PyInstaller (onedir + onefile) -> ZIP.
    Stops on the first failure. The venv and build intermediates live outside OneDrive;
    only the final artifacts go to <repo>\release.
#>
[CmdletBinding()]
param(
    [int]$KeepReleases = 3
)

$ErrorActionPreference = 'Stop'

$AppDir   = Split-Path $PSScriptRoot -Parent
$RepoRoot = Split-Path $AppDir -Parent
$Python   = Join-Path $env:USERPROFILE 'dev\clipboard-manager-venv\Scripts\python.exe'
$BuildDir = Join-Path $env:USERPROFILE 'dev\clipboard-manager-build'
$Release  = Join-Path $RepoRoot 'release'
$Spec     = Join-Path $PSScriptRoot 'clipboard_manager.spec'

function Invoke-Step {
    param([string]$Name, [scriptblock]$Command)
    Write-Host "==> $Name" -ForegroundColor Cyan
    $global:LASTEXITCODE = 0
    & $Command
    if ($LASTEXITCODE -ne 0) { throw "$Name failed (exit code $LASTEXITCODE)" }
}

if (-not (Test-Path $Python)) { throw "Python venv not found: $Python (see README.md)" }

$initFile = Join-Path $AppDir 'src\clipboard_manager\__init__.py'
$Version = [regex]::Match((Get-Content $initFile -Raw), '__version__ = "([^"]+)"').Groups[1].Value
if (-not $Version) { throw "Version not found in $initFile" }
Write-Host "Building DCXI ClipboardManager $Version" -ForegroundColor Green

$exeTarget = Join-Path $Release "DCXI-ClipboardManager-$Version.exe"
$zipTarget = Join-Path $Release "DCXI-ClipboardManager-$Version-portable.zip"
if ((Test-Path $exeTarget) -or (Test-Path $zipTarget)) {
    throw "Release $Version already exists. Bump __version__ in $initFile first."
}

Push-Location $AppDir
try {
    Invoke-Step 'Lint (ruff check)'  { & $Python -m ruff check . }
    Invoke-Step 'Format (ruff format --check)' { & $Python -m ruff format --check . }
    Invoke-Step 'Tests (pytest)'     { & $Python -m pytest -q -p no:cacheprovider }
}
finally {
    Pop-Location
}

if (Test-Path $BuildDir) { Remove-Item $BuildDir -Recurse -Force }
New-Item -ItemType Directory -Force $BuildDir | Out-Null
New-Item -ItemType Directory -Force $Release | Out-Null

Invoke-Step 'Icon' { & $Python (Join-Path $PSScriptRoot 'make_icon.py') (Join-Path $BuildDir 'app.ico') }

$env:CM_BUILD_DIR = $BuildDir
$distDir = Join-Path $BuildDir 'dist'
$workDir = Join-Path $BuildDir 'work'

try {
    $env:CM_ONEFILE = '0'
    Invoke-Step 'PyInstaller (onedir)' {
        & $Python -m PyInstaller --noconfirm --clean --log-level WARN `
            --distpath $distDir --workpath $workDir $Spec
    }
    $onedir = Join-Path $distDir 'DCXI-ClipboardManager'
    Copy-Item (Join-Path $RepoRoot 'THIRD-PARTY-NOTICES.md') $onedir
    Invoke-Step 'ZIP (portable)' {
        Compress-Archive -Path $onedir -DestinationPath $zipTarget -CompressionLevel Optimal
    }

    $env:CM_ONEFILE = '1'
    Invoke-Step 'PyInstaller (onefile)' {
        & $Python -m PyInstaller --noconfirm --log-level WARN `
            --distpath $distDir --workpath $workDir $Spec
    }
    Copy-Item (Join-Path $distDir "DCXI-ClipboardManager-$Version.exe") $exeTarget
}
finally {
    Remove-Item Env:CM_ONEFILE, Env:CM_BUILD_DIR -ErrorAction SilentlyContinue
    # Drive C: is small: never keep build intermediates.
    if (Test-Path $BuildDir) { Remove-Item $BuildDir -Recurse -Force -ErrorAction SilentlyContinue }
}

# Keep only the newest releases.
# (Also matches the releases from before the rename, named ClipboardManager-<version>.)
$old = Get-ChildItem $Release -Filter '*ClipboardManager-*.exe' |
    Sort-Object LastWriteTime -Descending | Select-Object -Skip $KeepReleases
foreach ($file in $old) {
    foreach ($path in @($file.FullName, (Join-Path $Release "$($file.BaseName)-portable.zip"))) {
        try { Remove-Item $path -Force -ErrorAction Stop } catch { Write-Warning "Could not delete $path (still running?)" }
    }
}

$exeSize = [math]::Round((Get-Item $exeTarget).Length / 1MB, 1)
$zipSize = [math]::Round((Get-Item $zipTarget).Length / 1MB, 1)
Write-Host ""
Write-Host "Done." -ForegroundColor Green
Write-Host "  EXE: $exeTarget ($exeSize MB)"
Write-Host "  ZIP: $zipTarget ($zipSize MB)"
