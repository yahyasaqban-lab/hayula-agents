@echo off
:: Hayula Agents - Windows installer
:: From a clone: double-click install.bat
:: Otherwise it downloads the release archive (set HAYULA_SHA256 to verify it).
::   set HAYULA_REF=v3.0.1
::   set HAYULA_SHA256=<checksum from the release page>
::   set HAYULA_EXTRAS=mcp,keyring
setlocal enabledelayedexpansion
chcp 65001 >nul
title Hayula Agents

if "%HAYULA_REF%"=="" set "HAYULA_REF=v3.0.1"
if "%HAYULA_REPO_URL%"=="" set "HAYULA_REPO_URL=https://github.com/yahyasaqban-lab/hayula-agents"
if "%HAYULA_HOME%"=="" set "HAYULA_HOME=%USERPROFILE%\hayula-agents"
set "INSTALL_DIR=%HAYULA_HOME%"

echo.
echo  ======================================
echo     Hayula Agents - Windows install
echo  ======================================
echo.

:: [1/4] Python 3.10+
echo  [1/4] Checking Python...
set "PY="
where py >nul 2>&1 && (py -3 -c "import sys; sys.exit(0 if sys.version_info >= (3,10) else 1)" >nul 2>&1 && set "PY=py -3")
if "%PY%"=="" (
  where python >nul 2>&1 && (python -c "import sys; sys.exit(0 if sys.version_info >= (3,10) else 1)" >nul 2>&1 && set "PY=python")
)
if "%PY%"=="" (
  echo  Python 3.10+ not found.
  where winget >nul 2>&1
  if !errorlevel! equ 0 (
    echo  Installing Python 3.12 with winget...
    winget install -e --id Python.Python.3.12 --accept-package-agreements --accept-source-agreements
    echo  Close this window, open a new one, and run install.bat again.
  ) else (
    echo  Install Python from https://www.python.org/downloads/ ^(tick "Add python.exe to PATH"^), then run this again.
  )
  pause
  exit /b 1
)
for /f "tokens=*" %%v in ('%PY% -c "import platform; print(platform.python_version())"') do echo  OK  Python %%v

:: [2/4] Source
echo  [2/4] Getting Hayula Agents...
set "SRC="
if exist "%~dp0pyproject.toml" (
  set "SRC=%~dp0"
  if "!SRC:~-1!"=="\" set "SRC=!SRC:~0,-1!"
  echo  OK  Installing from this folder
) else (
  set "TMPD=%TEMP%\hayula-install-%RANDOM%"
  mkdir "!TMPD!"
  powershell -NoProfile -ExecutionPolicy Bypass -Command ^
    "$ErrorActionPreference='Stop';" ^
    "[Net.ServicePointManager]::SecurityProtocol=[Net.SecurityProtocolType]::Tls12;" ^
    "$zip=Join-Path $env:TMPD 'src.zip';" ^
    "Invoke-WebRequest -UseBasicParsing -Uri ($env:HAYULA_REPO_URL + '/archive/' + $env:HAYULA_REF + '.zip') -OutFile $zip;" ^
    "$h=(Get-FileHash $zip -Algorithm SHA256).Hash.ToLower();" ^
    "if ($env:HAYULA_SHA256) { if ($h -ne $env:HAYULA_SHA256.ToLower()) { Write-Host ('Checksum mismatch: ' + $h); exit 1 } else { Write-Host ' OK  checksum verified' } }" ^
    "else { Write-Host (' WARNING: archive not verified (sha256 ' + $h + '). Set HAYULA_SHA256 to verify.') };" ^
    "Expand-Archive -Path $zip -DestinationPath $env:TMPD -Force"
  if !errorlevel! neq 0 ( echo  Download or verification failed. & pause & exit /b 1 )
  for /d %%d in ("!TMPD!\*") do set "SRC=%%d"
)

:: [3/4] Virtual environment + package
echo  [3/4] Installing packages...
if not exist "%INSTALL_DIR%" mkdir "%INSTALL_DIR%"
%PY% -m venv "%INSTALL_DIR%\venv" || ( echo  Could not create the virtual environment. & pause & exit /b 1 )
"%INSTALL_DIR%\venv\Scripts\python.exe" -m pip install --upgrade pip -q
set "SPEC=!SRC!"
if not "%HAYULA_EXTRAS%"=="" set "SPEC=!SRC![%HAYULA_EXTRAS%]"
"%INSTALL_DIR%\venv\Scripts\python.exe" -m pip install -q --upgrade "!SPEC!" || ( echo  pip install failed. & pause & exit /b 1 )
echo  OK  Installed

:: [4/4] Shortcuts
echo  [4/4] Creating desktop shortcuts...
set "EXE=%INSTALL_DIR%\venv\Scripts\hayula.exe"
powershell -NoProfile -Command ^
  "$ws=New-Object -ComObject WScript.Shell; $d=[Environment]::GetFolderPath('Desktop');" ^
  "$a=$ws.CreateShortcut((Join-Path $d 'Hayula Agent.lnk')); $a.TargetPath=$env:EXE; $a.Arguments='--interactive'; $a.WorkingDirectory=$env:USERPROFILE; $a.Save();" ^
  "$b=$ws.CreateShortcut((Join-Path $d 'Hayula Dashboard.lnk')); $b.TargetPath=$env:EXE; $b.Arguments='dashboard'; $b.WorkingDirectory=$env:USERPROFILE; $b.Save();" ^
  "$c=$ws.CreateShortcut((Join-Path $d 'Hayula Setup.lnk')); $c.TargetPath=$env:EXE; $c.Arguments='setup'; $c.WorkingDirectory=$env:USERPROFILE; $c.Save()"

echo.
echo  ======================================
echo   Done!  Desktop shortcuts: Hayula Agent, Hayula Dashboard, Hayula Setup
echo  ======================================
echo.
echo   First run:   "%EXE%" setup
echo   Run a task:  "%EXE%" "your task"
echo.
pause
