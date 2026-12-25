; Inno-Setup-Skript für ArgyllCal – wird von build.bat aufgerufen
; Version kommt von build.bat:  ISCC.exe /DAppVersion=2.1.0 installer.iss
; AppId unverändert von ArgyllCal 2.0.x – das Setup ersetzt die alte Installation.

#ifndef AppVersion
  #define AppVersion "0.0.0"
#endif

[Setup]
AppId={{EE320058-1087-4580-8B69-A91680D8375F}
AppName=ArgyllCal
AppVersion={#AppVersion}
AppVerName=ArgyllCal {#AppVersion}
AppPublisher=ArgyllCal
DefaultDirName={autopf}\ArgyllCal
DefaultGroupName=ArgyllCal
DisableProgramGroupPage=yes
UsePreviousAppDir=no
UsePreviousGroup=no
UninstallDisplayIcon={app}\ArgyllCal.exe
UninstallDisplayName=ArgyllCal {#AppVersion}
OutputDir=dist
OutputBaseFilename=ArgyllCal_Setup_{#AppVersion}
SetupIconFile=argyllcal.ico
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

[InstallDelete]
; alte Programmdateien entfernen, damit bei Updates keine Reste bleiben
Type: filesandordirs; Name: "{app}\_internal"
; Vorgänger ArgyllKalibrator 2.0.x (gleiche AppId, anderer Ordner/Name)
Type: filesandordirs; Name: "{autopf}\ArgyllKalibrator"
Type: filesandordirs; Name: "{autoprograms}\ArgyllKalibrator"
Type: files; Name: "{autodesktop}\ArgyllKalibrator.lnk"

[Files]
Source: "dist\ArgyllCal\ArgyllCal.exe"; DestDir: "{app}"; Flags: ignoreversion
Source: "dist\ArgyllCal\_internal\*"; DestDir: "{app}\_internal"; Flags: ignoreversion recursesubdirs createallsubdirs
Source: "dist\ArgyllCal\LIESMICH.txt"; DestDir: "{app}"; Flags: ignoreversion isreadme

[Icons]
Name: "{group}\ArgyllCal"; Filename: "{app}\ArgyllCal.exe"
Name: "{group}\LIESMICH"; Filename: "{app}\LIESMICH.txt"
Name: "{group}\ArgyllCal deinstallieren"; Filename: "{uninstallexe}"
Name: "{autodesktop}\ArgyllCal"; Filename: "{app}\ArgyllCal.exe"; Tasks: desktopicon

[Run]
Filename: "{app}\ArgyllCal.exe"; Description: "ArgyllCal starten"; Flags: postinstall nowait skipifsilent
