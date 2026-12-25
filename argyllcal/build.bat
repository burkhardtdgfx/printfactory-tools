@echo off
setlocal
cd /d "%~dp0"
title ArgyllCal - Build

echo.
echo  ArgyllCal wird gebaut. Das dauert beim ersten Mal einige Minuten.
echo.

where py >nul 2>nul
if errorlevel 1 (
    echo  FEHLER: Python wurde nicht gefunden.
    echo  Bitte Python 3.11 oder neuer von https://www.python.org/downloads/ installieren
    echo  ^(beim Setup "Add python.exe to PATH" anhaken^) und build.bat erneut starten.
    pause
    exit /b 1
)

if not exist ".venv\Scripts\python.exe" (
    echo  [1/4] Virtuelle Umgebung anlegen ...
    py -3 -m venv .venv || goto :fail
)

echo  [2/4] Pakete installieren ...
".venv\Scripts\python.exe" -m pip install --upgrade pip >nul || goto :fail
".venv\Scripts\python.exe" -m pip install -r requirements.txt pyinstaller || goto :fail

echo  [3/4] ArgyllCal.exe erzeugen ...
".venv\Scripts\python.exe" -m PyInstaller --noconfirm --clean --windowed ^
    --name ArgyllCal --icon argyllcal.ico ^
    --add-data "argyllcal\icon.png;argyllcal" ^
    --exclude-module PySide6.QtWebEngineCore --exclude-module PySide6.QtWebEngineWidgets ^
    --exclude-module PySide6.Qt3DCore --exclude-module PySide6.QtQuick ^
    --exclude-module PySide6.QtQml --exclude-module PySide6.QtMultimedia ^
    --exclude-module PySide6.QtNetwork --exclude-module tkinter ^
    run.py || goto :fail
copy /y "LIESMICH.txt" "dist\ArgyllCal\" >nul 2>nul

echo  [4/4] Setup-Programm erzeugen ...
rem "call" davor: sonst entfernt cmd in for /f die aeusseren Anfuehrungszeichen
set "AK_VER="
for /f "usebackq delims=" %%v in (`call ".venv\Scripts\python.exe" -c "import argyllcal; print(argyllcal.__version__)"`) do set "AK_VER=%%v"
if not defined AK_VER set "AK_VER=0.0.0"
set "ISCC="
if exist "%ProgramFiles(x86)%\Inno Setup 6\ISCC.exe" set "ISCC=%ProgramFiles(x86)%\Inno Setup 6\ISCC.exe"
if exist "%ProgramFiles%\Inno Setup 6\ISCC.exe" set "ISCC=%ProgramFiles%\Inno Setup 6\ISCC.exe"
if exist "%LOCALAPPDATA%\Programs\Inno Setup 6\ISCC.exe" set "ISCC=%LOCALAPPDATA%\Programs\Inno Setup 6\ISCC.exe"
if not defined ISCC (
    echo        Inno Setup 6 fehlt - wird ueber winget installiert ^(einmalig^) ...
    winget install -e --id JRSoftware.InnoSetup --silent --accept-package-agreements --accept-source-agreements >nul 2>nul
    if exist "%ProgramFiles(x86)%\Inno Setup 6\ISCC.exe" set "ISCC=%ProgramFiles(x86)%\Inno Setup 6\ISCC.exe"
    if exist "%LOCALAPPDATA%\Programs\Inno Setup 6\ISCC.exe" set "ISCC=%LOCALAPPDATA%\Programs\Inno Setup 6\ISCC.exe"
)
if not defined ISCC (
    echo.
    echo  HINWEIS: Inno Setup 6 wurde nicht gefunden - kein Setup-Programm erzeugt.
    echo  Kostenlos unter https://jrsoftware.org/isdl.php installieren und build.bat erneut starten.
    echo  Das Programm selbst liegt in:  %~dp0dist\ArgyllCal\ArgyllCal.exe
    echo.
    explorer "dist\ArgyllCal"
    pause
    exit /b 0
)
rem Virenscanner/OneDrive halten die neue Setup-Datei kurz offen (Fehler 110) - bis zu 3 Versuche
set /a TRY=0
:iscc
set /a TRY+=1
"%ISCC%" /Q /DAppVersion=%AK_VER% installer.iss && goto :iscc_ok
if %TRY% GEQ 3 goto :fail
echo        Setup-Erzeugung fehlgeschlagen - neuer Versuch in 5 Sekunden ^(%TRY%/3^) ...
timeout /t 5 /nobreak >nul
goto :iscc
:iscc_ok

echo.
echo  Fertig!
echo  Setup-Programm:  %~dp0dist\ArgyllCal_Setup_%AK_VER%.exe
echo  ArgyllCMS wird nicht mitgeliefert - einmal von https://www.argyllcms.com installieren
echo  ^(inkl. USB-Treiber fuer das Messgeraet^).
echo.
explorer "dist"
pause
exit /b 0

:fail
echo.
echo  FEHLER beim Bauen. Die Meldungen oben zeigen die Ursache.
pause
exit /b 1
