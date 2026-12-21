; Inno Setup 6 script for Matn standalone Windows desktop installer
; Separates immutable Program runtime from user OfficeData and License directories.

#define MyAppName "Matn"
#define MyAppArName "مَتْن — محرّر العقود"
#define MyAppVersion "0.3.0"
#define MyAppPublisher "Matn"
#define MyAppExeName "Matn.exe"
#ifndef DistDir
  #define DistDir "..\..\dist\Matn"
#endif

[Setup]
AppId={{8F64B3A4-2E8C-4D7E-A71F-8D6C3F0E9A11}
AppName={#MyAppName}
AppVersion={#MyAppVersion}
AppPublisher={#MyAppPublisher}
DefaultDirName={localappdata}\Matn\Program
DisableProgramGroupPage=yes
PrivilegesRequired=lowest
PrivilegesRequiredOverridesAllowed=dialog
OutputDir=..\..\build\windows
OutputBaseFilename=Matn-Setup-{#MyAppVersion}
Compression=lzma2
SolidCompression=yes
WizardStyle=modern
UninstallDisplayIcon={app}\{#MyAppExeName}

[Languages]
Name: "english"; MessagesFile: "compiler:Default.isl"

[Tasks]
Name: "desktopicon"; Description: "{cm:CreateDesktopIcon}"; GroupDescription: "{cm:AdditionalIcons}"

[Dirs]
; Office data and license live strictly outside Program\ and are NEVER deleted on upgrade/uninstall.
Name: "{localappdata}\Matn\OfficeData"; Flags: uninsneveruninstall
Name: "{localappdata}\Matn\OfficeData\vault"; Flags: uninsneveruninstall
Name: "{localappdata}\Matn\OfficeData\library"; Flags: uninsneveruninstall
Name: "{localappdata}\Matn\OfficeData\backups"; Flags: uninsneveruninstall
Name: "{localappdata}\Matn\License"; Flags: uninsneveruninstall

[Files]
Source: "{#DistDir}\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs createallsubdirs

[Icons]
Name: "{autoprograms}\{#MyAppName}"; Filename: "{app}\{#MyAppExeName}"; Parameters: "--data-dir ""{localappdata}\Matn\OfficeData"""
Name: "{autodesktop}\{#MyAppName}"; Filename: "{app}\{#MyAppExeName}"; Parameters: "--data-dir ""{localappdata}\Matn\OfficeData"""; Tasks: desktopicon

[Run]
Filename: "{app}\{#MyAppExeName}"; Parameters: "--data-dir ""{localappdata}\Matn\OfficeData"""; Description: "{cm:LaunchProgram,{#MyAppName}}"; Flags: nowait postinstall skipifsilent
