@echo off
:: Hayula Agents - Windows installer
::
:: One command (Win+R, CMD or PowerShell):
::   cmd /c "curl.exe -fsSLo %PUBLIC%\hayula-install.bat https://raw.githubusercontent.com/yahyasaqban-lab/hayula-agents/main/install.bat && %PUBLIC%\hayula-install.bat"
::
:: From a clone: double-click install.bat
:: Optional settings:
::   set HAYULA_REF=v3.1.0
::   set HAYULA_SHA256=<checksum from the release page>
::   set HAYULA_EXTRAS=mcp,keyring
::   set HAYULA_NO_SETUP=1     (don't start the setup wizard at the end)
setlocal enabledelayedexpansion
chcp 65001 >nul
title Hayula Agents

if "%HAYULA_REF%"=="" set "HAYULA_REF=v3.1.0"
if "%HAYULA_REPO_URL%"=="" set "HAYULA_REPO_URL=https://github.com/yahyasaqban-lab/hayula-agents"
if "%HAYULA_HOME%"=="" set "HAYULA_HOME=%USERPROFILE%\hayula-agents"
set "INSTALL_DIR=%HAYULA_HOME%"
if /i "%CI%"=="true" set "HAYULA_NO_SETUP=1"

echo.
echo  ======================================
echo     Hayula Agents - Windows install
echo  ======================================
echo.

:: [1/5] Python 3.10+
echo  [1/5] Checking Python...
call :findpy
if not defined PY (
  where winget >nul 2>&1
  if !errorlevel! neq 0 (
    echo  Python 3.10+ is needed. Install it from https://www.python.org/downloads/
    echo  ^(tick "Add python.exe to PATH"^), then run the install command again.
    goto :fail
  )
  echo  Python not found - installing Python 3.12 ^(this takes a minute^)...
  winget install -e --id Python.Python.3.12 --source winget --scope user --silent --accept-package-agreements --accept-source-agreements
  call :refreshpath
  call :findpy
)
if not defined PY (
  echo  Python was installed, but this window can't see it yet.
  echo  Close this window and run the same install command again.
  goto :fail
)
%PY% -c "import platform; print(' OK  Python', platform.python_version())"

:: [2/5] Source
echo  [2/5] Downloading Hayula Agents...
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
    "else { Write-Host (' OK  Downloaded ' + $env:HAYULA_REF + ' (sha256 ' + $h + ')') };" ^
    "Expand-Archive -Path $zip -DestinationPath $env:TMPD -Force"
  if !errorlevel! neq 0 (
    echo  Download failed. Check your internet connection and try again.
    goto :fail
  )
  for /d %%d in ("!TMPD!\*") do set "SRC=%%d"
)

:: [3/5] Virtual environment + package
echo  [3/5] Installing packages ^(this takes a minute^)...
if not exist "%INSTALL_DIR%" mkdir "%INSTALL_DIR%"
%PY% -m venv "%INSTALL_DIR%\venv" || ( echo  Could not create the virtual environment. & goto :fail )
"%INSTALL_DIR%\venv\Scripts\python.exe" -m pip install --disable-pip-version-check --upgrade pip -q
set "SPEC=!SRC!"
if not "%HAYULA_EXTRAS%"=="" set "SPEC=!SRC![%HAYULA_EXTRAS%]"
"%INSTALL_DIR%\venv\Scripts\python.exe" -m pip install --disable-pip-version-check --upgrade "!SPEC!" || ( echo  pip install failed. & goto :fail )
echo  OK  Installed

:: [4/5] hayula command on PATH
echo  [4/5] Adding the hayula command...
set "BIN=%INSTALL_DIR%\venv\Scripts"
powershell -NoProfile -Command ^
  "$p=[Environment]::GetEnvironmentVariable('Path','User'); if (-not $p) { $p='' };" ^
  "if (($p -split ';') -notcontains $env:BIN) { [Environment]::SetEnvironmentVariable('Path', (($p.TrimEnd(';') + ';' + $env:BIN).TrimStart(';')), 'User') }"
echo  OK  Open a new window and type: hayula

:: [5/5] Shortcuts
echo  [5/5] Creating desktop shortcuts...
set "EXE=%BIN%\hayula.exe"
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
if defined HAYULA_NO_SETUP exit /b 0
echo  Starting setup: choose a provider and paste your API key.
echo.
"%EXE%" setup
echo.
echo  All set. Double-click "Hayula Agent" on your desktop to start.
pause
exit /b 0

:fail
if not defined HAYULA_NO_SETUP pause
exit /b 1

:: Sets PY to a Python 3.10+ command, or leaves it undefined.
:findpy
set "PY="
where py >nul 2>&1 && (py -3 -c "import sys; sys.exit(0 if sys.version_info >= (3,10) else 1)" >nul 2>&1 && set "PY=py -3")
if defined PY exit /b 0
where python >nul 2>&1 && (python -c "import sys; sys.exit(0 if sys.version_info >= (3,10) else 1)" >nul 2>&1 && set "PY=python")
if defined PY exit /b 0
for %%f in ("%LOCALAPPDATA%\Programs\Python\Launcher\py.exe" "%LOCALAPPDATA%\Programs\Python\Python312\python.exe") do (
  if not defined PY if exist %%f (
    %%f -c "import sys; sys.exit(0 if sys.version_info >= (3,10) else 1)" >nul 2>&1 && set "PY=%%f"
  )
)
exit /b 0

:: Picks up PATH changes made by installers (e.g. winget) without a new window.
:refreshpath
for /f "usebackq delims=" %%p in (`powershell -NoProfile -Command "[Environment]::GetEnvironmentVariable('Path','User') + ';' + [Environment]::GetEnvironmentVariable('Path','Machine')"`) do set "PATH=%%p;%PATH%"
exit /b 0
