; Inno-Setup-Skript für ProofView – wird von build.bat aufgerufen
; Version kommt von build.bat:  ISCC.exe /DAppVersion=1.6.0 installer.iss

#ifndef AppVersion
  #define AppVersion "0.0.0"
#endif

[Setup]
AppId={{6E3C1F0A-6B2D-4F8E-9C51-3A7D2B8E4F10}
AppName=ProofView
AppVersion={#AppVersion}
AppVerName=ProofView {#AppVersion}
AppPublisher=ProofView
DefaultDirName={autopf}\ProofView
DefaultGroupName=ProofView
DisableProgramGroupPage=yes
UninstallDisplayIcon={app}\ProofView.exe
UninstallDisplayName=ProofView {#AppVersion}
OutputDir=dist
OutputBaseFilename=ProofView_Setup_{#AppVersion}
SetupIconFile=proofview.ico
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
Name: "pdfopenwith"; Description: "ProofView unter „Öffnen mit“ für PDF-Dateien eintragen"; GroupDescription: "Zusätzlich:"
Name: "imgopenwith"; Description: "ProofView unter „Öffnen mit“ für Bilder (JPG, PNG, TIFF) eintragen"; GroupDescription: "Zusätzlich:"

[InstallDelete]
; alte Programmdateien entfernen, damit bei Updates keine Reste bleiben
Type: filesandordirs; Name: "{app}\_internal"

[Files]
Source: "dist\ProofView\ProofView.exe"; DestDir: "{app}"; Flags: ignoreversion
Source: "dist\ProofView\_internal\*"; DestDir: "{app}\_internal"; Flags: ignoreversion recursesubdirs createallsubdirs
Source: "dist\ProofView\LIESMICH.txt"; DestDir: "{app}"; Flags: ignoreversion isreadme
; eigene Profile im Ordner „profile“ bei Updates nicht überschreiben
Source: "dist\ProofView\profile\*"; DestDir: "{app}\profile"; Flags: onlyifdoesntexist recursesubdirs createallsubdirs skipifsourcedoesntexist

[Dirs]
Name: "{app}\profile"

[Icons]
Name: "{group}\ProofView"; Filename: "{app}\ProofView.exe"
Name: "{group}\LIESMICH"; Filename: "{app}\LIESMICH.txt"
Name: "{group}\ProofView deinstallieren"; Filename: "{uninstallexe}"
Name: "{autodesktop}\ProofView"; Filename: "{app}\ProofView.exe"; Tasks: desktopicon

[Registry]
; „Öffnen mit“ für PDF – setzt ProofView nicht als Standard-PDF-Programm
Root: HKA; Subkey: "Software\Classes\ProofView.PDF"; ValueType: string; ValueName: ""; ValueData: "PDF-Dokument (ProofView)"; Flags: uninsdeletekey; Tasks: pdfopenwith
Root: HKA; Subkey: "Software\Classes\ProofView.PDF\DefaultIcon"; ValueType: string; ValueName: ""; ValueData: "{app}\ProofView.exe,0"; Tasks: pdfopenwith
Root: HKA; Subkey: "Software\Classes\ProofView.PDF\shell\open\command"; ValueType: string; ValueName: ""; ValueData: """{app}\ProofView.exe"" ""%1"""; Tasks: pdfopenwith
Root: HKA; Subkey: "Software\Classes\.pdf\OpenWithProgids"; ValueType: string; ValueName: "ProofView.PDF"; ValueData: ""; Flags: uninsdeletevalue; Tasks: pdfopenwith
Root: HKA; Subkey: "Software\Classes\Applications\ProofView.exe\SupportedTypes"; ValueType: string; ValueName: ".pdf"; ValueData: ""; Flags: uninsdeletekey; Tasks: pdfopenwith
Root: HKA; Subkey: "Software\Classes\Applications\ProofView.exe\shell\open\command"; ValueType: string; ValueName: ""; ValueData: """{app}\ProofView.exe"" ""%1"""; Tasks: pdfopenwith

; „Öffnen mit“ für Bilder (Softproof von JPG, PNG, TIFF) – ändert kein Standardprogramm
Root: HKA; Subkey: "Software\Classes\ProofView.Image"; ValueType: string; ValueName: ""; ValueData: "Bild (ProofView)"; Flags: uninsdeletekey; Tasks: imgopenwith
Root: HKA; Subkey: "Software\Classes\ProofView.Image\DefaultIcon"; ValueType: string; ValueName: ""; ValueData: "{app}\ProofView.exe,0"; Tasks: imgopenwith
Root: HKA; Subkey: "Software\Classes\ProofView.Image\shell\open\command"; ValueType: string; ValueName: ""; ValueData: """{app}\ProofView.exe"" ""%1"""; Tasks: imgopenwith
Root: HKA; Subkey: "Software\Classes\.jpg\OpenWithProgids"; ValueType: string; ValueName: "ProofView.Image"; ValueData: ""; Flags: uninsdeletevalue; Tasks: imgopenwith
Root: HKA; Subkey: "Software\Classes\Applications\ProofView.exe\SupportedTypes"; ValueType: string; ValueName: ".jpg"; ValueData: ""; Tasks: imgopenwith
Root: HKA; Subkey: "Software\Classes\.jpeg\OpenWithProgids"; ValueType: string; ValueName: "ProofView.Image"; ValueData: ""; Flags: uninsdeletevalue; Tasks: imgopenwith
Root: HKA; Subkey: "Software\Classes\Applications\ProofView.exe\SupportedTypes"; ValueType: string; ValueName: ".jpeg"; ValueData: ""; Tasks: imgopenwith
Root: HKA; Subkey: "Software\Classes\.png\OpenWithProgids"; ValueType: string; ValueName: "ProofView.Image"; ValueData: ""; Flags: uninsdeletevalue; Tasks: imgopenwith
Root: HKA; Subkey: "Software\Classes\Applications\ProofView.exe\SupportedTypes"; ValueType: string; ValueName: ".png"; ValueData: ""; Tasks: imgopenwith
Root: HKA; Subkey: "Software\Classes\.tif\OpenWithProgids"; ValueType: string; ValueName: "ProofView.Image"; ValueData: ""; Flags: uninsdeletevalue; Tasks: imgopenwith
Root: HKA; Subkey: "Software\Classes\Applications\ProofView.exe\SupportedTypes"; ValueType: string; ValueName: ".tif"; ValueData: ""; Tasks: imgopenwith
Root: HKA; Subkey: "Software\Classes\.tiff\OpenWithProgids"; ValueType: string; ValueName: "ProofView.Image"; ValueData: ""; Flags: uninsdeletevalue; Tasks: imgopenwith
Root: HKA; Subkey: "Software\Classes\Applications\ProofView.exe\SupportedTypes"; ValueType: string; ValueName: ".tiff"; ValueData: ""; Tasks: imgopenwith

[Run]
Filename: "https://ghostscript.com/releases/gsdnld.html"; Description: "Ghostscript-Downloadseite öffnen (wird für ProofView benötigt)"; Flags: postinstall shellexec skipifsilent; Check: not GhostscriptInstalled
Filename: "{app}\ProofView.exe"; Description: "ProofView starten"; Flags: postinstall nowait skipifsilent; Check: GhostscriptInstalled

[Code]
function GhostscriptInstalled: Boolean;
var
  names: TArrayOfString;
begin
  Result := RegGetSubkeyNames(HKLM64, 'SOFTWARE\Artifex\GPL Ghostscript', names) or
            RegGetSubkeyNames(HKLM64, 'SOFTWARE\GPL Ghostscript', names) or
            RegGetSubkeyNames(HKLM64, 'SOFTWARE\Artifex Ghostscript', names) or
            DirExists(ExpandConstant('{commonpf64}\gs'));
end;

procedure InitializeWizard;
begin
  if not GhostscriptInstalled then
    MsgBox('Ghostscript wurde auf diesem Rechner nicht gefunden.' + #13#10#13#10 +
           'ProofView braucht Ghostscript (64 Bit, kostenlos) für das farbverbindliche ' +
           'Rendering. Die Installation von ProofView läuft trotzdem weiter – am Ende kann ' +
           'die Downloadseite geöffnet werden.', mbInformation, MB_OK);
end;
