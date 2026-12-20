# Hayula Agents One-Line Installer for Windows
# Usage (PowerShell):
#   irm https://raw.githubusercontent.com/yahyasaqban-lab/hayula-agents/main/install.ps1 | iex

$ErrorActionPreference = 'Stop'

$RepoUrl = if ($env:HAYULA_REPO_URL) { $env:HAYULA_REPO_URL } else { 'https://github.com/yahyasaqban-lab/hayula-agents.git' }
$Branch  = if ($env:HAYULA_REF) { $env:HAYULA_REF } else { 'main' }
$HomeDir = if ($env:HAYULA_HOME) { $env:HAYULA_HOME } else { Join-Path $HOME 'hayula-agents' }
$AppDir  = Join-Path $HomeDir 'app'
$VenvDir = Join-Path $HomeDir 'venv'
$Extras  = if ($env:HAYULA_EXTRAS) { $env:HAYULA_EXTRAS } else { '' }

Write-Host '🐉 Installing Hayula Agents...' -ForegroundColor Cyan

try {
    [Net.ServicePointManager]::SecurityProtocol = [Net.SecurityProtocolType]::Tls12 -bor [Net.SecurityProtocolType]::Tls11 -bor [Net.SecurityProtocolType]::Tls
} catch { }

function Test-PythonWorks {
    param([string]$Exe, [string[]]$PrefixArgs = @())
    try {
        $out = & $Exe @PrefixArgs -c "import sys; print(sys.version_info[0]*100 + sys.version_info[1])" 2>$null
        if ($LASTEXITCODE -ne 0 -or $out -notmatch '^(\d+)$') { return $false }
        return ([int]$Matches[1] -ge 310)
    } catch { return $false }
}

$Python = $null; $PyArgs = @()
if ((Get-Command py -ErrorAction SilentlyContinue) -and (Test-PythonWorks 'py' @('-3'))) {
    $Python = 'py'; $PyArgs = @('-3')
} elseif ((Get-Command python -ErrorAction SilentlyContinue) -and (Test-PythonWorks 'python')) {
    $Python = 'python'
}

if (-not $Python) {
    Write-Host 'Python 3.10+ not found — attempting automatic install via winget...'
    $Winget = Get-Command winget -ErrorAction SilentlyContinue
    if ($Winget) {
        & winget install --id Python.Python.3.13 -e --accept-source-agreements --accept-package-agreements --silent
        $env:Path = [Environment]::GetEnvironmentVariable('Path', 'Machine') + ';' + [Environment]::GetEnvironmentVariable('Path', 'User')
        if ((Get-Command py -ErrorAction SilentlyContinue) -and (Test-PythonWorks 'py' @('-3'))) {
            $Python = 'py'; $PyArgs = @('-3')
        } elseif ((Get-Command python -ErrorAction SilentlyContinue) -and (Test-PythonWorks 'python')) {
            $Python = 'python'
        }
    }
    if (-not $Python) {
        throw "Python 3.10+ is required. Install it with: winget install Python.Python.3.13"
    }
}

New-Item -ItemType Directory -Force -Path $HomeDir | Out-Null

$HasGit = [bool](Get-Command git -ErrorAction SilentlyContinue)
if ($HasGit) {
    if (Test-Path (Join-Path $AppDir '.git')) {
        git -C $AppDir pull --ff-only
    } else {
        git clone --depth 1 --branch $Branch $RepoUrl $AppDir
    }
} else {
    Write-Host 'git not found — downloading source archive over HTTPS...'
    $ZipUrl  = "https://codeload.github.com/yahyasaqban-lab/hayula-agents/zip/refs/heads/$Branch"
    $ZipPath = Join-Path $env:TEMP 'hayula-agents.zip'
    $TmpDir  = Join-Path $env:TEMP 'hayula-agents-extract'
    Invoke-WebRequest -Uri $ZipUrl -OutFile $ZipPath -UseBasicParsing
    if (Test-Path $TmpDir) { Remove-Item -Recurse -Force $TmpDir }
    Expand-Archive -Path $ZipPath -DestinationPath $TmpDir -Force
    if (Test-Path $AppDir) { Remove-Item -Recurse -Force $AppDir }
    $Extracted = Get-ChildItem $TmpDir | Select-Object -First 1
    Move-Item $Extracted.FullName $AppDir
    Remove-Item $ZipPath, $TmpDir -Force -ErrorAction SilentlyContinue
}

& $Python @PyArgs -m venv $VenvDir
$VenvPy = Join-Path $VenvDir 'Scripts\python.exe'
& $VenvPy -m pip install --upgrade pip -q
$Spec = if ($Extras) { "${AppDir}[${Extras}]" } else { $AppDir }
& $VenvPy -m pip install --upgrade $Spec -q

$ScriptsDir = Join-Path $VenvDir 'Scripts'
$UserPath = [Environment]::GetEnvironmentVariable('Path', 'User')
if ($UserPath -notlike "*$ScriptsDir*") {
    [Environment]::SetEnvironmentVariable('Path', "$ScriptsDir;$UserPath", 'User')
}

Write-Host "✅ Hayula Agents installed!" -ForegroundColor Green
Write-Host "   Open a new terminal and run: hayula setup"
