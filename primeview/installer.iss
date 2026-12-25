; Inno-Setup-Skript für PrimeView (bis 1.7.14 PageView) – wird von build.bat aufgerufen
; Version kommt von build.bat:  ISCC.exe /DAppVersion=1.0.0 installer.iss

#ifndef AppVersion
  #define AppVersion "0.0.0"
#endif

[Setup]
; AppId unverändert von PageView: das Setup ersetzt die alte Installation (Deinstallationseintrag)
AppId={{239C704B-92E3-4B28-91E6-715D2635BF56}
AppName=PrimeView
AppVersion={#AppVersion}
AppVerName=PrimeView {#AppVersion}
AppPublisher=PrimeView
DefaultDirName={autopf}\PrimeView
DefaultGroupName=PrimeView
DisableProgramGroupPage=yes
UsePreviousAppDir=no
UsePreviousGroup=no
UninstallDisplayIcon={app}\PrimeView.exe
UninstallDisplayName=PrimeView {#AppVersion}
OutputDir=dist
OutputBaseFilename=PrimeView_Setup_{#AppVersion}
SetupIconFile=primeview.ico
Compression=lzma2/max
SolidCompression=yes
WizardStyle=modern
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
PrivilegesRequired=admin
ChangesAssociations=yes
CloseApplications=yes
RestartApplications=no

[Languages]
Name: "german"; MessagesFile: "compiler:Languages\German.isl"

[Tasks]
Name: "desktopicon"; Description: "Verknüpfung auf dem Desktop anlegen"; GroupDescription: "Zusätzlich:"
Name: "pdfopenwith"; Description: "PrimeView unter „Öffnen mit“ für PDF-Dateien eintragen"; GroupDescription: "Zusätzlich:"
Name: "svgopenwith"; Description: "PrimeView unter „Öffnen mit“ für SVG-Dateien eintragen"; GroupDescription: "Zusätzlich:"
Name: "aiopenwith"; Description: "PrimeView unter „Öffnen mit“ für Illustrator-Dateien (AI) eintragen"; GroupDescription: "Zusätzlich:"
Name: "imgopenwith"; Description: "PrimeView unter „Öffnen mit“ für Bilder (JPG, PNG, TIFF) eintragen"; GroupDescription: "Zusätzlich:"; Flags: unchecked

[InstallDelete]
; alte Programmdateien entfernen, damit bei Updates keine Reste bleiben
Type: filesandordirs; Name: "{app}\_internal"

[Files]
Source: "dist\PrimeView\PrimeView.exe"; DestDir: "{app}"; Flags: ignoreversion
Source: "dist\PrimeView\_internal\*"; DestDir: "{app}\_internal"; Flags: ignoreversion recursesubdirs createallsubdirs
Source: "dist\PrimeView\LIESMICH.txt"; DestDir: "{app}"; Flags: ignoreversion isreadme
; eigene Profile im Ordner „profile“ bei Updates nicht überschreiben
Source: "dist\PrimeView\profile\*"; DestDir: "{app}\profile"; Flags: onlyifdoesntexist recursesubdirs createallsubdirs skipifsourcedoesntexist
; eigene Profile aus der alten PageView-Installation übernehmen (der alte Ordner wird danach entfernt)
Source: "{autopf}\PageView\profile\*"; DestDir: "{app}\profile"; Flags: external onlyifdoesntexist recursesubdirs createallsubdirs skipifsourcedoesntexist

[Dirs]
Name: "{app}\profile"

[Icons]
Name: "{group}\PrimeView"; Filename: "{app}\PrimeView.exe"
Name: "{group}\LIESMICH"; Filename: "{app}\LIESMICH.txt"
Name: "{group}\PrimeView deinstallieren"; Filename: "{uninstallexe}"
Name: "{autodesktop}\PrimeView"; Filename: "{app}\PrimeView.exe"; Tasks: desktopicon

[Registry]
; „Öffnen mit“ für PDF – setzt PrimeView nicht als Standard-PDF-Programm
Root: HKA; Subkey: "Software\Classes\PrimeView.PDF"; ValueType: string; ValueName: ""; ValueData: "PDF-Dokument (PrimeView)"; Flags: uninsdeletekey; Tasks: pdfopenwith
Root: HKA; Subkey: "Software\Classes\PrimeView.PDF\DefaultIcon"; ValueType: string; ValueName: ""; ValueData: "{app}\PrimeView.exe,0"; Tasks: pdfopenwith
Root: HKA; Subkey: "Software\Classes\PrimeView.PDF\shell\open\command"; ValueType: string; ValueName: ""; ValueData: """{app}\PrimeView.exe"" ""%1"""; Tasks: pdfopenwith
Root: HKA; Subkey: "Software\Classes\.pdf\OpenWithProgids"; ValueType: string; ValueName: "PrimeView.PDF"; ValueData: ""; Flags: uninsdeletevalue; Tasks: pdfopenwith
Root: HKA; Subkey: "Software\Classes\Applications\PrimeView.exe\SupportedTypes"; ValueType: string; ValueName: ".pdf"; ValueData: ""; Flags: uninsdeletekey; Tasks: pdfopenwith
Root: HKA; Subkey: "Software\Classes\Applications\PrimeView.exe\shell\open\command"; ValueType: string; ValueName: ""; ValueData: """{app}\PrimeView.exe"" ""%1"""; Tasks: pdfopenwith
; SVG: „Öffnen mit“ (wird beim Öffnen in eine temporäre PDF umgewandelt)
Root: HKA; Subkey: "Software\Classes\PrimeView.SVG"; ValueType: string; ValueName: ""; ValueData: "SVG-Grafik (PrimeView)"; Flags: uninsdeletekey; Tasks: svgopenwith
Root: HKA; Subkey: "Software\Classes\PrimeView.SVG\DefaultIcon"; ValueType: string; ValueName: ""; ValueData: "{app}\PrimeView.exe,0"; Tasks: svgopenwith
Root: HKA; Subkey: "Software\Classes\PrimeView.SVG\shell\open\command"; ValueType: string; ValueName: ""; ValueData: """{app}\PrimeView.exe"" ""%1"""; Tasks: svgopenwith
Root: HKA; Subkey: "Software\Classes\.svg\OpenWithProgids"; ValueType: string; ValueName: "PrimeView.SVG"; ValueData: ""; Flags: uninsdeletevalue; Tasks: svgopenwith
Root: HKA; Subkey: "Software\Classes\.svgz\OpenWithProgids"; ValueType: string; ValueName: "PrimeView.SVG"; ValueData: ""; Flags: uninsdeletevalue; Tasks: svgopenwith
Root: HKA; Subkey: "Software\Classes\Applications\PrimeView.exe\SupportedTypes"; ValueType: string; ValueName: ".svg"; ValueData: ""; Tasks: svgopenwith
Root: HKA; Subkey: "Software\Classes\Applications\PrimeView.exe\SupportedTypes"; ValueType: string; ValueName: ".svgz"; ValueData: ""; Tasks: svgopenwith
Root: HKA; Subkey: "Software\Classes\Applications\PrimeView.exe\shell\open\command"; ValueType: string; ValueName: ""; ValueData: """{app}\PrimeView.exe"" ""%1"""; Tasks: svgopenwith
Root: HKA; Subkey: "Software\Classes\PrimeView.AI"; ValueType: string; ValueName: ""; ValueData: "Illustrator-Datei (PrimeView)"; Flags: uninsdeletekey; Tasks: aiopenwith
Root: HKA; Subkey: "Software\Classes\PrimeView.AI\DefaultIcon"; ValueType: string; ValueName: ""; ValueData: "{app}\PrimeView.exe,0"; Tasks: aiopenwith
Root: HKA; Subkey: "Software\Classes\PrimeView.AI\shell\open\command"; ValueType: string; ValueName: ""; ValueData: """{app}\PrimeView.exe"" ""%1"""; Tasks: aiopenwith
Root: HKA; Subkey: "Software\Classes\.ai\OpenWithProgids"; ValueType: string; ValueName: "PrimeView.AI"; ValueData: ""; Flags: uninsdeletevalue; Tasks: aiopenwith
Root: HKA; Subkey: "Software\Classes\Applications\PrimeView.exe\SupportedTypes"; ValueType: string; ValueName: ".ai"; ValueData: ""; Tasks: aiopenwith
Root: HKA; Subkey: "Software\Classes\Applications\PrimeView.exe\shell\open\command"; ValueType: string; ValueName: ""; ValueData: """{app}\PrimeView.exe"" ""%1"""; Tasks: aiopenwith
Root: HKA; Subkey: "Software\Classes\PrimeView.Image"; ValueType: string; ValueName: ""; ValueData: "Bild (PrimeView)"; Flags: uninsdeletekey; Tasks: imgopenwith
Root: HKA; Subkey: "Software\Classes\PrimeView.Image\DefaultIcon"; ValueType: string; ValueName: ""; ValueData: "{app}\PrimeView.exe,0"; Tasks: imgopenwith
Root: HKA; Subkey: "Software\Classes\PrimeView.Image\shell\open\command"; ValueType: string; ValueName: ""; ValueData: """{app}\PrimeView.exe"" ""%1"""; Tasks: imgopenwith
Root: HKA; Subkey: "Software\Classes\.jpg\OpenWithProgids"; ValueType: string; ValueName: "PrimeView.Image"; ValueData: ""; Flags: uninsdeletevalue; Tasks: imgopenwith
Root: HKA; Subkey: "Software\Classes\.jpeg\OpenWithProgids"; ValueType: string; ValueName: "PrimeView.Image"; ValueData: ""; Flags: uninsdeletevalue; Tasks: imgopenwith
Root: HKA; Subkey: "Software\Classes\.jpe\OpenWithProgids"; ValueType: string; ValueName: "PrimeView.Image"; ValueData: ""; Flags: uninsdeletevalue; Tasks: imgopenwith
Root: HKA; Subkey: "Software\Classes\.png\OpenWithProgids"; ValueType: string; ValueName: "PrimeView.Image"; ValueData: ""; Flags: uninsdeletevalue; Tasks: imgopenwith
Root: HKA; Subkey: "Software\Classes\.tif\OpenWithProgids"; ValueType: string; ValueName: "PrimeView.Image"; ValueData: ""; Flags: uninsdeletevalue; Tasks: imgopenwith
Root: HKA; Subkey: "Software\Classes\.tiff\OpenWithProgids"; ValueType: string; ValueName: "PrimeView.Image"; ValueData: ""; Flags: uninsdeletevalue; Tasks: imgopenwith
Root: HKA; Subkey: "Software\Classes\Applications\PrimeView.exe\SupportedTypes"; ValueType: string; ValueName: ".jpg"; ValueData: ""; Tasks: imgopenwith
Root: HKA; Subkey: "Software\Classes\Applications\PrimeView.exe\SupportedTypes"; ValueType: string; ValueName: ".jpeg"; ValueData: ""; Tasks: imgopenwith
Root: HKA; Subkey: "Software\Classes\Applications\PrimeView.exe\SupportedTypes"; ValueType: string; ValueName: ".jpe"; ValueData: ""; Tasks: imgopenwith
Root: HKA; Subkey: "Software\Classes\Applications\PrimeView.exe\SupportedTypes"; ValueType: string; ValueName: ".png"; ValueData: ""; Tasks: imgopenwith
Root: HKA; Subkey: "Software\Classes\Applications\PrimeView.exe\SupportedTypes"; ValueType: string; ValueName: ".tif"; ValueData: ""; Tasks: imgopenwith
Root: HKA; Subkey: "Software\Classes\Applications\PrimeView.exe\SupportedTypes"; ValueType: string; ValueName: ".tiff"; ValueData: ""; Tasks: imgopenwith
Root: HKA; Subkey: "Software\Classes\Applications\PrimeView.exe\shell\open\command"; ValueType: string; ValueName: ""; ValueData: """{app}\PrimeView.exe"" ""%1"""; Tasks: imgopenwith

; Reste von PageView (bis 1.7.14): „Öffnen mit“-Einträge entfernen
Root: HKA; Subkey: "Software\Classes\PageView.PDF"; ValueType: none; Flags: deletekey
Root: HKA; Subkey: "Software\Classes\Applications\PageView.exe"; ValueType: none; Flags: deletekey
Root: HKA; Subkey: "Software\Classes\.pdf\OpenWithProgids"; ValueType: none; ValueName: "PageView.PDF"; Flags: deletevalue

[Run]
Filename: "{app}\PrimeView.exe"; Description: "PrimeView starten"; Flags: postinstall nowait skipifsilent

[Code]
// Nach der Installation: alte PageView-Installation (Programmordner, Startmenü, Desktop-Verknüpfung) entfernen.
// Erst nach [Files], damit eigene Profile aus {autopf}\PageView\profile vorher übernommen werden.
procedure CurStepChanged(CurStep: TSetupStep);
begin
  if CurStep = ssPostInstall then
  begin
    DelTree(ExpandConstant('{autopf}\PageView'), True, True, True);
    DelTree(ExpandConstant('{autoprograms}\PageView'), True, True, True);
    DeleteFile(ExpandConstant('{autodesktop}\PageView.lnk'));
  end;
end;
