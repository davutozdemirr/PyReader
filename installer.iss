[Setup]
AppId={{E6887F2D-A96C-4BAC-BCFD-4DB8190AFD30}
AppName=PyReader
AppVersion=4.2.0
AppPublisher=PyReader
AppPublisherURL=https://github.com/davutozdemirr/PyReader
DefaultDirName={localappdata}\Programs\PyReader
PrivilegesRequired=lowest
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
MinVersion=10.0
UninstallDisplayIcon={app}\PyReader.exe
SetupIconFile=client\art\PyReader.ico
OutputDir=dist
OutputBaseFilename=PyReader-Setup-4.2.0-x64
WizardStyle=modern
Compression=lzma2/fast
SolidCompression=yes
CloseApplications=no
RestartApplications=no
ShowLanguageDialog=yes
LanguageDetectionMethod=none
DisableProgramGroupPage=yes

[Languages]
Name: "en"; MessagesFile: "compiler:Default.isl"
Name: "tr"; MessagesFile: "compiler:Languages\Turkish.isl"

[Tasks]
Name: "desktopicon"; Description: "{cm:CreateDesktopIcon}"; Flags: unchecked

[Files]
Source: "dist\PyReader.exe"; DestDir: "{app}"; Flags: ignoreversion

[Icons]
Name: "{userprograms}\PyReader"; Filename: "{app}\PyReader.exe"
Name: "{userdesktop}\PyReader"; Filename: "{app}\PyReader.exe"; Tasks: desktopicon

[Run]
Filename: "{app}\PyReader.exe"; Description: "{cm:LaunchProgram,PyReader}"; Flags: nowait postinstall skipifsilent

[Code]
procedure CurStepChanged(CurStep: TSetupStep);
var
  Folder: String;
begin
  if CurStep = ssPostInstall then begin
    Folder := ExpandConstant('{localappdata}\PyReader');
    if not FileExists(Folder + '\language.txt') then begin
      ForceDirectories(Folder);
      SaveStringToFile(Folder + '\language.txt', ActiveLanguage, False);
    end;
  end;
end;
