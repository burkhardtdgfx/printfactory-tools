@echo off
setlocal
cd /d "%~dp0"
title PMM-Analyzer - Build

echo.
echo  PMM-Analyzer wird gebaut. Das dauert beim ersten Mal einige Minuten.
echo.

REM colour-science (aktuelle Versionen) laeuft nur mit Python 3.10 bis 3.13.
REM Mit Python 3.14 holt pip sonst eine uralte Version, die mit NumPy 2 abstuerzt.
set "PYV="
for %%v in (3.13 3.12 3.11 3.10) do (
    if not defined PYV (
        py -%%v -c "import sys" >nul 2>nul && set "PYV=%%v"
    )
)
if not defined PYV (
    echo  FEHLER: Keine passende Python-Version gefunden ^(benoetigt 3.10 bis 3.13^).
    echo  Bitte Python 3.12 oder 3.13 von https://www.python.org/downloads/ installieren
    echo  ^(neben einer evtl. vorhandenen neueren Version^) und build.bat erneut starten.
    pause
    exit /b 1
)
echo  Verwende Python %PYV%

if not exist ".venv-build\Scripts\python.exe" (
    echo  [1/5] Virtuelle Umgebung anlegen ...
    py -%PYV% -m venv .venv-build || goto :fail
)

echo  [2/5] Pakete installieren ...
".venv-build\Scripts\python.exe" -m pip install --upgrade pip >nul || goto :fail
".venv-build\Scripts\python.exe" -m pip install --upgrade -r requirements.txt pyinstaller || goto :fail

echo  [3/5] PMM-Analyzer.exe erzeugen ...
REM --windowed         : kein Konsolenfenster
REM --collect-all colour : colour-science laedt Referenzdaten zur Laufzeit nach
REM --hidden-import    : matplotlib-Qt-Backend fuer die 3D-Ansicht, eigene Module
REM --add-data         : ISOcoated-v2-Referenzprofil und Icons einbetten
REM --exclude-module   : nicht benoetigte Qt-Teile weglassen (kleinerer Ordner)
".venv-build\Scripts\python.exe" -m PyInstaller --noconfirm --clean --windowed ^
    --name PMM-Analyzer --icon pmm_analyzer.ico ^
    --collect-all colour ^
    --hidden-import matplotlib.backends.backend_qtagg ^
    --hidden-import pf_style ^
    --hidden-import pmm_output ^
    --hidden-import pf_certify ^
    --hidden-import monitor_color ^
    --hidden-import icc_predict ^
    --hidden-import spot_rating ^
    --hidden-import laminat ^
    --hidden-import PIL.ImageCms ^
    --exclude-module pymupdf.layout --exclude-module onnxruntime ^
    --add-data "ISOcoated_v2_eci.icc;." ^
    --add-data "pmm_analyzer.ico;." ^
    --add-data "pmm_analyzer_icon.png;." ^
    --exclude-module PySide6.QtWebEngineCore --exclude-module PySide6.QtWebEngineWidgets ^
    --exclude-module PySide6.Qt3DCore --exclude-module PySide6.QtQuick ^
    --exclude-module PySide6.QtQml --exclude-module PySide6.QtMultimedia ^
    --exclude-module tkinter ^
    pmm_analyzer_gui.py || goto :fail

echo  [4/5] LIESMICH kopieren ...
copy /y "LIESMICH.txt" "dist\PMM-Analyzer\" >nul 2>nul

echo  [5/5] Setup-Programm erzeugen ...
set "PMM_VER="
for /f "usebackq delims=" %%v in (`call ".venv-build\Scripts\python.exe" -c "import pmm_analyzer; print(pmm_analyzer.__version__)"`) do set "PMM_VER=%%v"
if not defined PMM_VER set "PMM_VER=0.0.0"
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
    echo  Das Programm selbst liegt in:  %~dp0dist\PMM-Analyzer\PMM-Analyzer.exe
    echo.
    explorer "dist\PMM-Analyzer"
    pause
    exit /b 0
)
rem Virenscanner/OneDrive halten die neue Setup-Datei kurz offen (Fehler 110) - bis zu 3 Versuche
set /a TRY=0
:iscc
set /a TRY+=1
"%ISCC%" /Q /DAppVersion=%PMM_VER% installer.iss && goto :iscc_ok
if %TRY% GEQ 3 goto :fail
echo        Setup-Erzeugung fehlgeschlagen - neuer Versuch in 5 Sekunden ^(%TRY%/3^) ...
timeout /t 5 /nobreak >nul
goto :iscc
:iscc_ok

echo.
echo  Fertig!
echo  Setup-Programm:  %~dp0dist\PMM-Analyzer_Setup_%PMM_VER%.exe
echo  Damit PMM-Analyzer auf jedem Rechner installieren ^(Python wird dort nicht gebraucht^).
echo.
explorer "dist"
pause
exit /b 0

:fail
echo.
echo  FEHLER beim Bauen. Die Meldungen oben zeigen die Ursache.
pause
exit /b 1
