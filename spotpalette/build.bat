@echo off
setlocal
cd /d "%~dp0"
title SpotPalette - Build

echo.
echo  SpotPalette wird gebaut. Das dauert beim ersten Mal einige Minuten.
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

echo  [3/4] SpotPalette.exe erzeugen ...
".venv\Scripts\python.exe" -m PyInstaller --noconfirm --clean --windowed ^
    --name SpotPalette --icon spotpalette.ico ^
    --add-data "spotpalette\icon.png;spotpalette" ^
    --exclude-module PySide6.QtWebEngineCore --exclude-module PySide6.QtWebEngineWidgets ^
    --exclude-module PySide6.Qt3DCore --exclude-module PySide6.QtQuick ^
    --exclude-module PySide6.QtQml --exclude-module PySide6.QtMultimedia ^
    --exclude-module PySide6.QtNetwork --exclude-module tkinter ^
    run.py || goto :fail
copy /y "LIESMICH.txt" "dist\SpotPalette\" >nul 2>nul
if not exist "dist\SpotPalette\profile" mkdir "dist\SpotPalette\profile" >nul 2>nul
copy /y "profile\*.*" "dist\SpotPalette\profile\" >nul 2>nul
rem nicht benoetigt: Software-OpenGL und fremdsprachige Qt-Uebersetzungen
del /q "dist\SpotPalette\_internal\PySide6\opengl32sw.dll" >nul 2>nul
for %%f in ("dist\SpotPalette\_internal\PySide6\translations\*.qm") do (
    echo %%~nf | findstr /i /c:"_de" >nul || del /q "%%f" >nul 2>nul
)

echo  [4/4] Setup-Programm erzeugen ...
rem "call" davor: sonst entfernt cmd in for /f die aeusseren Anfuehrungszeichen
set "SP_VER="
for /f "usebackq delims=" %%v in (`call ".venv\Scripts\python.exe" -c "import spotpalette; print(spotpalette.__version__)"`) do set "SP_VER=%%v"
if not defined SP_VER set "SP_VER=0.0.0"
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
    echo  Das Programm selbst liegt in:  %~dp0dist\SpotPalette\SpotPalette.exe
    echo.
    explorer "dist\SpotPalette"
    pause
    exit /b 0
)
rem Setup zuerst in einen lokalen Temp-Ordner schreiben: Auf Desktop/OneDrive-Ordnern haelt der
rem Virenscanner die neue Setup-Datei offen (Fehler 110 "EndUpdateResource"). Bis zu 5 Versuche.
set "SP_OUT=%LOCALAPPDATA%\Temp\SpotPalette_Setup"
if not exist "%SP_OUT%" mkdir "%SP_OUT%" >nul 2>nul
del /q "%SP_OUT%\SpotPalette_Setup_*.exe" >nul 2>nul
set /a TRY=0
:iscc
set /a TRY+=1
"%ISCC%" /Q /DAppVersion=%SP_VER% /O"%SP_OUT%" installer.iss && goto :iscc_ok
if %TRY% GEQ 5 goto :iscc_fail
echo        Setup-Erzeugung fehlgeschlagen - neuer Versuch in 10 Sekunden ^(%TRY%/5^) ...
timeout /t 10 /nobreak >nul
goto :iscc
:iscc_ok
copy /y "%SP_OUT%\SpotPalette_Setup_%SP_VER%.exe" "dist\" >nul || (
    echo  HINWEIS: Kopieren nach dist fehlgeschlagen - das Setup liegt in %SP_OUT%
    explorer "%SP_OUT%"
    pause
    exit /b 0
)

echo.
echo  Fertig!
echo  Setup-Programm:  %~dp0dist\SpotPalette_Setup_%SP_VER%.exe
echo.
explorer "dist"
pause
exit /b 0

:iscc_fail
echo.
echo  Das Setup-Programm konnte nicht erzeugt werden ^(Virenscanner sperrt die Datei^).
echo  Das Programm selbst ist fertig und laeuft ohne Setup:
echo      %~dp0dist\SpotPalette\SpotPalette.exe
echo  Abhilfe: Ordner %SP_OUT% in Windows Defender als Ausnahme eintragen und build.bat erneut starten.
pause
exit /b 1

:fail
echo.
echo  FEHLER beim Bauen. Die Meldungen oben zeigen die Ursache.
pause
exit /b 1
