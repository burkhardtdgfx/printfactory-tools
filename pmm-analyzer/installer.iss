; Inno-Setup-Skript für PMM-Analyzer – wird von build.bat aufgerufen
; Version kommt von build.bat:  ISCC.exe /DAppVersion=2.4.0 installer.iss

#ifndef AppVersion
  #define AppVersion "0.0.0"
#endif

[Setup]
AppId={{B7D2A4E1-5C3F-4A86-8E19-2F6D0C9B7A35}
AppName=PMM-Analyzer
AppVersion={#AppVersion}
AppVerName=PMM-Analyzer {#AppVersion}
AppPublisher=PMM-Analyzer
DefaultDirName={autopf}\PMM-Analyzer
DefaultGroupName=PMM-Analyzer
DisableProgramGroupPage=yes
UninstallDisplayIcon={app}\PMM-Analyzer.exe
UninstallDisplayName=PMM-Analyzer {#AppVersion}
OutputDir=dist
OutputBaseFilename=PMM-Analyzer_Setup_{#AppVersion}
SetupIconFile=pmm_analyzer.ico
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
Name: "pmmopenwith"; Description: "PMM-Analyzer unter „Öffnen mit“ für PMM-Dateien (.pmm) eintragen"; GroupDescription: "Zusätzlich:"

[InstallDelete]
; alte Programmdateien entfernen, damit bei Updates keine Reste bleiben
Type: filesandordirs; Name: "{app}\_internal"

[Files]
Source: "dist\PMM-Analyzer\PMM-Analyzer.exe"; DestDir: "{app}"; Flags: ignoreversion
Source: "dist\PMM-Analyzer\_internal\*"; DestDir: "{app}\_internal"; Flags: ignoreversion recursesubdirs createallsubdirs
Source: "dist\PMM-Analyzer\LIESMICH.txt"; DestDir: "{app}"; Flags: ignoreversion isreadme

[Icons]
Name: "{group}\PMM-Analyzer"; Filename: "{app}\PMM-Analyzer.exe"
Name: "{group}\LIESMICH"; Filename: "{app}\LIESMICH.txt"
Name: "{group}\PMM-Analyzer deinstallieren"; Filename: "{uninstallexe}"
Name: "{autodesktop}\PMM-Analyzer"; Filename: "{app}\PMM-Analyzer.exe"; Tasks: desktopicon

[Registry]
; „Öffnen mit“ für .pmm – setzt PMM-Analyzer nicht als Standardprogramm
Root: HKA; Subkey: "Software\Classes\PMM-Analyzer.PMM"; ValueType: string; ValueName: ""; ValueData: "PrintFactory-PMM (PMM-Analyzer)"; Flags: uninsdeletekey; Tasks: pmmopenwith
Root: HKA; Subkey: "Software\Classes\PMM-Analyzer.PMM\DefaultIcon"; ValueType: string; ValueName: ""; ValueData: "{app}\PMM-Analyzer.exe,0"; Tasks: pmmopenwith
Root: HKA; Subkey: "Software\Classes\PMM-Analyzer.PMM\shell\open\command"; ValueType: string; ValueName: ""; ValueData: """{app}\PMM-Analyzer.exe"" ""%1"""; Tasks: pmmopenwith
Root: HKA; Subkey: "Software\Classes\.pmm\OpenWithProgids"; ValueType: string; ValueName: "PMM-Analyzer.PMM"; ValueData: ""; Flags: uninsdeletevalue; Tasks: pmmopenwith
Root: HKA; Subkey: "Software\Classes\Applications\PMM-Analyzer.exe\SupportedTypes"; ValueType: string; ValueName: ".pmm"; ValueData: ""; Flags: uninsdeletekey; Tasks: pmmopenwith
Root: HKA; Subkey: "Software\Classes\Applications\PMM-Analyzer.exe\shell\open\command"; ValueType: string; ValueName: ""; ValueData: """{app}\PMM-Analyzer.exe"" ""%1"""; Tasks: pmmopenwith

[Run]
Filename: "{app}\PMM-Analyzer.exe"; Description: "PMM-Analyzer starten"; Flags: postinstall nowait skipifsilent
