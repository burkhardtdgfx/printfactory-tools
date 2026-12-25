@echo off
setlocal
cd /d "%~dp0"
title PrimeView - Build

echo.
echo  PrimeView wird gebaut. Das dauert beim ersten Mal einige Minuten.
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
rem PySide6-Essentials statt PySide6: ohne Addons (WebEngine, Quick/QML, Multimedia, 3D) - viel kleiner.
rem Eine alte .venv mit dem vollen PySide6 wird hier bereinigt.
".venv\Scripts\python.exe" -m pip uninstall -y -q PySide6 PySide6-Addons >nul 2>nul
".venv\Scripts\python.exe" -m pip install -r requirements.txt pyinstaller || goto :fail
rem PyMuPDF 2.0 bringt KI-Layout-Analyse (onnxruntime) mit - fuer PrimeView unnoetig, Reste entfernen
".venv\Scripts\python.exe" -m pip uninstall -y -q pymupdf4llm pymupdf-layout onnxruntime >nul 2>nul

echo  [3/5] PrimeView.exe erzeugen ...
".venv\Scripts\python.exe" -m PyInstaller --noconfirm --clean --windowed ^
    --name PrimeView --icon primeview.ico ^
    --add-data "primeview\icon.png;primeview" ^
    --exclude-module PySide6.QtWebEngineCore --exclude-module PySide6.QtWebEngineWidgets ^
    --exclude-module PySide6.Qt3DCore --exclude-module PySide6.QtQuick ^
    --exclude-module PySide6.QtQml --exclude-module PySide6.QtMultimedia ^
    --exclude-module tkinter ^
    --exclude-module pymupdf.layout --exclude-module pymupdf4llm --exclude-module onnxruntime ^
    --hidden-import primeview.corel --hidden-import primeview.cutprep --hidden-import primeview.outline --hidden-import shapely --collect-binaries shapely ^
    --hidden-import comtypes --hidden-import comtypes.client --hidden-import comtypes.client.dynamic ^
    --collect-submodules fontTools.ttLib.tables ^
    --hidden-import primeview.svgdoc --hidden-import primeview.aidoc --hidden-import primeview.objsel --hidden-import primeview.fitpage --hidden-import primeview.splitdlg --hidden-import primeview.bleed --hidden-import primeview.layers --hidden-import primeview.viewlayers --hidden-import primeview.imagedoc --hidden-import primeview.cutshape --hidden-import primeview.upscale --hidden-import primeview.upscaledlg --hidden-import primeview.groups --hidden-import primeview.cutlayer --hidden-import primeview.imgedit --hidden-import primeview.imgeditdlg --hidden-import primeview.vectorize --hidden-import primeview.vectorizedlg --hidden-import primeview.vecedit --hidden-import primeview.nodeedit --hidden-import primeview.snap --hidden-import primeview.nodetools --hidden-import primeview.props --hidden-import primeview.objmgr --hidden-import primeview.cocutpost --hidden-import primeview.imgmerge --hidden-import primeview.finishgen --hidden-import primeview.finishdlg --hidden-import primeview.slim --hidden-import primeview.holes --hidden-import primeview.guides --hidden-import primeview.palette --hidden-import primeview.presets --hidden-import primeview.check --hidden-import primeview.checkdock --hidden-import primeview.spin --hidden-import vtracer --collect-binaries vtracer --hidden-import PIL.ImageCms --hidden-import svglib.svglib --hidden-import reportlab.graphics.renderPDF ^
    --collect-data reportlab --collect-submodules reportlab.pdfbase --collect-submodules reportlab.graphics ^
    run.py || goto :fail

rem Software-OpenGL und fremdsprachige Qt-Uebersetzungen werden nicht gebraucht
del /q "dist\PrimeView\_internal\PySide6\opengl32sw.dll" >nul 2>nul
for %%f in ("dist\PrimeView\_internal\PySide6\translations\*.qm") do (
    echo %%~nf | findstr /i /r "_de\>" >nul || del /q "%%f" >nul 2>nul
)

echo  [4/5] Profilordner kopieren ...
if not exist "dist\PrimeView\profile" mkdir "dist\PrimeView\profile"
xcopy /y /q "profile\*" "dist\PrimeView\profile\" >nul 2>nul
copy /y "LIESMICH.txt" "dist\PrimeView\" >nul 2>nul

echo  [5/5] Setup-Programm erzeugen ...
rem "call" davor: sonst entfernt cmd in for /f die aeusseren Anfuehrungszeichen
set "PG_VER="
for /f "usebackq delims=" %%v in (`call ".venv\Scripts\python.exe" -c "import primeview; print(primeview.__version__)"`) do set "PG_VER=%%v"
if not defined PG_VER set "PG_VER=0.0.0"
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
    echo  Das Programm selbst liegt in:  %~dp0dist\PrimeView\PrimeView.exe
    echo.
    explorer "dist\PrimeView"
    pause
    exit /b 0
)
rem Virenscanner/OneDrive halten die neue Setup-Datei kurz offen (Fehler 110) - bis zu 3 Versuche
set /a TRY=0
:iscc
set /a TRY+=1
"%ISCC%" /Q /DAppVersion=%PG_VER% installer.iss && goto :iscc_ok
if %TRY% GEQ 3 goto :fail
echo        Setup-Erzeugung fehlgeschlagen - neuer Versuch in 5 Sekunden ^(%TRY%/3^) ...
timeout /t 5 /nobreak >nul
goto :iscc
:iscc_ok

echo.
echo  Fertig!
echo  Setup-Programm:  %~dp0dist\PrimeView_Setup_%PG_VER%.exe
echo  Damit PrimeView auf jedem Rechner installieren ^(Ghostscript wird nicht benoetigt^).
echo.
explorer "dist"
pause
exit /b 0

:fail
echo.
echo  FEHLER beim Bauen. Die Meldungen oben zeigen die Ursache.
pause
exit /b 1
