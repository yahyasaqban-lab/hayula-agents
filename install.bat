@echo off
:: 🐉 Hayula Agents — Windows One-Click Installer
:: No Git, Brew, Snap needed — just double-click

@title Hayula Agents 🐉
color 0A
chcp 65001 >nul
setlocal enabledelayedexpansion

echo.
echo  ╔═══════════════════════════════════════╗
echo  ║    🐉 Hayula Agents  —  Windows Installation    ║
echo  ╚═══════════════════════════════════════╝
echo.

:: Step 1: Check Python
echo  [1/4] 🔍 Checking Python...
python --version >nul 2>&1
if %errorlevel% neq 0 (
    echo  ⚠️  Python not found! Downloading...
    echo  📥 Downloading Python 3.12...
    bitsadmin /transfer "Python" /priority high https://www.python.org/ftp/python/3.12.0/python-3.12.0-amd64.exe "%TEMP%\python-installer.exe" >nul 2>&1
    start /wait "" "%TEMP%\python-installer.exe" /quiet InstallAllUsers=1 PrependPath=1
    echo  ✅ Python installed!
) else (
    for /f "tokens=2" %%v in ('python --version 2^>^&1') do echo  ✅ Python %%v
)

:: Step 2: Create directory
echo  [2/4] 📁 Creating folder...
set "INSTALL_DIR=%USERPROFILE%\hayula-agents"
mkdir "%INSTALL_DIR%" 2>nul

:: Step 3: Download files
echo  [3/4] 📥 Downloading files...
set "BASE=https://git.hayula.xyz/y7/hayula-agents/raw/branch/main"
set "DIR=%INSTALL_DIR%"
powershell -Command "& {[Net.ServicePointManager]::SecurityProtocol=[Net.SecurityProtocolType]::Tls12; try{$w=New-Object Net.WebClient;$w.DownloadFile('%BASE%/hayula_agents.py','%DIR%/hayula_agents.py');$w.DownloadFile('%BASE%/setup_wizard.py','%DIR%/setup_wizard.py');$w.DownloadFile('%BASE%/setup.html','%DIR%/setup.html');Write-Host 'Download OK'}catch{Write-Host 'Error: '+$_.Exception.Message;exit 1}}" 2>nul
echo  ✅ Download complete!

:: Step 4: Install dependencies
echo  [4/4] 📦 Installing packages...
python -m pip install --quiet pyyaml requests 2>nul
echo  ✅ Done!

:: Create shortcut on desktop
powershell -Command "& {$ws=New-Object -ComObject WScript.Shell;$lnk=$ws.CreateShortcut([Environment]::GetFolderPath('Desktop')+'\Hayula Agent.lnk');$lnk.TargetPath='cmd.exe';$lnk.Arguments='/k cd /d %INSTALL_DIR% && python hayula_agents.py --interactive';$lnk.Save();$lnk2=$ws.CreateShortcut([Environment]::GetFolderPath('Desktop')+'\Hayula Setup.lnk');$lnk2.TargetPath='%INSTALL_DIR%\setup.html';$lnk2.Save();Write-Host 'Shortcuts created'}" 2>nul
echo  ✅ Desktop shortcuts created!

:: Done!
echo.
echo  ═══════════════════════════════════════
echo  ✅ Installation complete!
echo  ═══════════════════════════════════════
echo.
echo  📍 Location: %INSTALL_DIR%
echo.
echo  🖥️  Desktop shortcuts:
echo     🐉 Hayula Agent — Run Agent
echo     🎯 Hayula Setup — Open Setup
echo.
echo  Or run manually:
echo     cd %INSTALL_DIR%
echo     python setup_wizard.py
echo     python hayula_agents.py "your task"
echo.
pause
