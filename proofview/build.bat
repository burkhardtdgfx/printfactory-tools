@echo off
setlocal
cd /d "%~dp0"
title ProofView - Build

echo.
echo  ProofView wird gebaut. Das dauert beim ersten Mal einige Minuten.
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
    echo  [1/5] Virtuelle Umgebung anlegen ...
    py -3 -m venv .venv || goto :fail
)

echo  [2/5] Pakete installieren ...
".venv\Scripts\python.exe" -m pip install --upgrade pip >nul || goto :fail
".venv\Scripts\python.exe" -m pip install -r requirements.txt pyinstaller || goto :fail

echo  [3/5] ProofView.exe erzeugen ...
".venv\Scripts\python.exe" -m PyInstaller --noconfirm --clean --windowed ^
    --name ProofView --icon proofview.ico ^
    --add-data "proofview\icon.png;proofview" ^
    --collect-submodules fontTools ^
    --exclude-module pymupdf.layout --exclude-module onnxruntime ^
    --exclude-module PySide6.QtWebEngineCore --exclude-module PySide6.QtWebEngineWidgets ^
    --exclude-module PySide6.Qt3DCore --exclude-module PySide6.QtQuick ^
    --exclude-module PySide6.QtQml --exclude-module PySide6.QtMultimedia ^
    --exclude-module tkinter --hidden-import proofview.imagedoc ^
    run.py || goto :fail

echo  [4/5] Profilordner kopieren ...
if not exist "dist\ProofView\profile" mkdir "dist\ProofView\profile"
xcopy /y /q "profile\*" "dist\ProofView\profile\" >nul 2>nul
copy /y "LIESMICH.txt" "dist\ProofView\" >nul 2>nul

echo  [5/5] Setup-Programm erzeugen ...
set "PV_VER="
for /f "usebackq delims=" %%v in (`call ".venv\Scripts\python.exe" -c "import proofview; print(proofview.__version__)"`) do set "PV_VER=%%v"
if not defined PV_VER set "PV_VER=0.0.0"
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
    echo  Das Programm selbst liegt in:  %~dp0dist\ProofView\ProofView.exe
    echo.
    explorer "dist\ProofView"
    pause
    exit /b 0
)
rem Virenscanner/OneDrive halten die neue Setup-Datei kurz offen (Fehler 110) - bis zu 3 Versuche
set /a TRY=0
:iscc
set /a TRY+=1
"%ISCC%" /Q /DAppVersion=%PV_VER% installer.iss && goto :iscc_ok
if %TRY% GEQ 3 goto :fail
echo        Setup-Erzeugung fehlgeschlagen - neuer Versuch in 5 Sekunden ^(%TRY%/3^) ...
timeout /t 5 /nobreak >nul
goto :iscc
:iscc_ok

echo.
echo  Fertig!
echo  Setup-Programm:  %~dp0dist\ProofView_Setup_%PV_VER%.exe
echo  Damit ProofView auf jedem Rechner installieren ^(Ghostscript dort ebenfalls installieren^).
echo.
explorer "dist"
pause
exit /b 0

:fail
echo.
echo  FEHLER beim Bauen. Die Meldungen oben zeigen die Ursache.
pause
exit /b 1
