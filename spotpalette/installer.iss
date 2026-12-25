; Inno-Setup-Skript für SpotPalette – wird von build.bat aufgerufen
; Version kommt von build.bat:  ISCC.exe /DAppVersion=1.0.0 installer.iss

#ifndef AppVersion
  #define AppVersion "0.0.0"
#endif

[Setup]
AppId={{BFB7B73C-E0B9-4FCC-84B1-3F60D4FCC776}
AppName=SpotPalette
AppVersion={#AppVersion}
AppVerName=SpotPalette {#AppVersion}
AppPublisher=SpotPalette
DefaultDirName={autopf}\SpotPalette
DefaultGroupName=SpotPalette
DisableProgramGroupPage=yes
UninstallDisplayIcon={app}\SpotPalette.exe
UninstallDisplayName=SpotPalette {#AppVersion}
OutputDir=dist
OutputBaseFilename=SpotPalette_Setup_{#AppVersion}
SetupIconFile=spotpalette.ico
Compression=lzma2/max
SolidCompression=yes
WizardStyle=modern
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
PrivilegesRequired=admin
CloseApplications=yes
RestartApplications=no

[Languages]
Name: "german"; MessagesFile: "compiler:Languages\German.isl"

[Tasks]
Name: "desktopicon"; Description: "Verknüpfung auf dem Desktop anlegen"; GroupDescription: "Zusätzlich:"
Name: "aseopenwith"; Description: "SpotPalette unter „Öffnen mit“ für .ase-Dateien anbieten"; GroupDescription: "Zusätzlich:"

[InstallDelete]
; alte Programmdateien entfernen, damit bei Updates keine Reste bleiben
Type: filesandordirs; Name: "{app}\_internal"

[Files]
Source: "dist\SpotPalette\SpotPalette.exe"; DestDir: "{app}"; Flags: ignoreversion
Source: "dist\SpotPalette\_internal\*"; DestDir: "{app}\_internal"; Flags: ignoreversion recursesubdirs createallsubdirs
Source: "dist\SpotPalette\LIESMICH.txt"; DestDir: "{app}"; Flags: ignoreversion isreadme
Source: "dist\SpotPalette\profile\*"; DestDir: "{app}\profile"; Flags: ignoreversion recursesubdirs createallsubdirs onlyifdoesntexist uninsneveruninstall

[Registry]
Root: HKA; Subkey: "Software\Classes\SpotPalette.ase"; ValueType: string; ValueName: ""; ValueData: "Adobe Swatch Exchange"; Flags: uninsdeletekey; Tasks: aseopenwith
Root: HKA; Subkey: "Software\Classes\SpotPalette.ase\DefaultIcon"; ValueType: string; ValueName: ""; ValueData: "{app}\SpotPalette.exe,0"; Tasks: aseopenwith
Root: HKA; Subkey: "Software\Classes\SpotPalette.ase\shell\open\command"; ValueType: string; ValueName: ""; ValueData: """{app}\SpotPalette.exe"" ""%1"""; Tasks: aseopenwith
Root: HKA; Subkey: "Software\Classes\.ase\OpenWithProgids"; ValueType: string; ValueName: "SpotPalette.ase"; ValueData: ""; Flags: uninsdeletevalue; Tasks: aseopenwith

[Icons]
Name: "{group}\SpotPalette"; Filename: "{app}\SpotPalette.exe"
Name: "{group}\LIESMICH"; Filename: "{app}\LIESMICH.txt"
Name: "{group}\SpotPalette deinstallieren"; Filename: "{uninstallexe}"
Name: "{autodesktop}\SpotPalette"; Filename: "{app}\SpotPalette.exe"; Tasks: desktopicon

[Run]
Filename: "{app}\SpotPalette.exe"; Description: "SpotPalette starten"; Flags: postinstall nowait skipifsilent
