@echo off
:: 🐉 Hayula Agents — Windows一键安装 (One-Click Installer)
:: لا يحتاج Git, Brew, Snap, Chocolatey — فقط انقر نقرا مزدوجا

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
echo  [1/4] 🔍 جارٍ التحقق من Python...
python --version >nul 2>&1
if %errorlevel% neq 0 (
    echo  ⚠️  Python غير موجود! جارٍ التحميل...
    echo  📥 تحميل Python 3.12 من الموقع الرسمي...
    bitsadmin /transfer "Python" /priority high https://www.python.org/ftp/python/3.12.0/python-3.12.0-amd64.exe "%TEMP%\python-installer.exe" >nul 2>&1
    start /wait "" "%TEMP%\python-installer.exe" /quiet InstallAllUsers=1 PrependPath=1
    echo  ✅ Python تم التثبيت!
) else (
    for /f "tokens=2" %%v in ('python --version 2^>^&1') do echo  ✅ Python %%v
)

:: Step 2: Create directory
echo  [2/4] 📁 إنشاء المجلد...
set "INSTALL_DIR=%USERPROFILE%\hayula-agents"
mkdir "%INSTALL_DIR%" 2>nul

:: Step 3: Download files using PowerShell (no curl needed!)
echo  [3/4] 📥 تحميل الملفات...
powershell -Command "
    Invoke-WebRequest -Uri 'https://git.hayula.xyz/y7/hayula-agents/raw/branch/main/hayula_agents.py' -OutFile '%INSTALL_DIR%\hayula_agents.py'
    Invoke-WebRequest -Uri 'https://git.hayula.xyz/y7/hayula-agents/raw/branch/main/setup_wizard.py' -OutFile '%INSTALL_DIR%\setup_wizard.py'
    Invoke-WebRequest -Uri 'https://git.hayula.xyz/y7/hayula-agents/raw/branch/main/setup.html' -OutFile '%INSTALL_DIR%\setup.html'
" 2>nul
echo  ✅ تم التحميل!

:: Step 4: Install dependencies
echo  [4/4] 📦 تثبيت الحزم...
python -m pip install --quiet pyyaml requests 2>nul
echo  ✅ تم!

:: Create shortcut on desktop
powershell -Command "
    \$ws = New-Object -ComObject WScript.Shell
    \$lnk = \$ws.CreateShortcut('%USERPROFILE%\\Desktop\\Hayula Agent 🐉.lnk')
    \$lnk.TargetPath = 'cmd.exe'
    \$lnk.Arguments = '/k cd /d %INSTALL_DIR% \x26\x26 python hayula_agents.py --interactive'
    \$lnk.IconLocation = '%INSTALL_DIR%\\hayula_agents.py, 0'
    \$lnk.Save()

    \$lnk2 = \$ws.CreateShortcut('%USERPROFILE%\\Desktop\\Hayula Setup 🎯.lnk')
    \$lnk2.TargetPath = '%INSTALL_DIR%\\setup.html'
    \$lnk2.Save()

    echo ✅ اختصارات سطح المكتب تم إنشاؤها
" 2>nul

:: Done!
echo.
echo  ═══════════════════════════════════════
echo  ✅ تم التثبيت بنجاح!
echo  ═══════════════════════════════════════
echo.
echo  📍 الموقع: %INSTALL_DIR%
echo.
echo  🖥️  اختصارات على سطح المكتب:
echo     🐉 Hayula Agent — تشغيل مباشر
echo     🎯 Hayula Setup — الإعداد
echo.
echo  أو شغل يدوي:
echo     cd %INSTALL_DIR%
echo     python setup_wizard.py
echo     python hayula_agents.py "مهمتك"
echo.
pause
