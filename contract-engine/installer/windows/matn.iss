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
#ifndef BuildChannel
  #define BuildChannel "production"
#endif

[Setup]
AppId={{8F64B3A4-2E8C-4D7E-A71F-8D6C3F0E9A11}
AppName={cm:MyAppTitle}
AppVersion={#MyAppVersion}
AppPublisher={#MyAppPublisher}
DefaultDirName={localappdata}\Matn\Program
DisableProgramGroupPage=yes
PrivilegesRequired=lowest
PrivilegesRequiredOverridesAllowed=dialog
OutputDir=..\..\build\windows
#if BuildChannel == "qa"
OutputBaseFilename=Matn-QA-Setup-{#MyAppVersion}
#else
OutputBaseFilename=Matn-Setup-{#MyAppVersion}
#endif
Compression=lzma2
SolidCompression=yes
WizardStyle=modern
ShowLanguageDialog=auto
UninstallDisplayIcon={app}\{#MyAppExeName}
UninstallDisplayName={cm:MyAppTitle}

[Languages]
Name: "arabic"; MessagesFile: "compiler:Languages\Arabic.isl"
Name: "english"; MessagesFile: "compiler:Default.isl"

[CustomMessages]
arabic.MyAppTitle=مَتْن — محرّر العقود
english.MyAppTitle=Matn — Contract Editor
arabic.DataPreservedNote=تُحفظ بيانات المكتب (OfficeData) والترخيص (License) في مجلدات منفصلة ولا تُحذف عند الترقية أو إلغاء التثبيت.
english.DataPreservedNote=OfficeData and License live in separate folders and are never deleted during upgrade or uninstall.
arabic.LaunchMatn=تشغيل برنامج مَتْن الآن
english.LaunchMatn=Launch Matn now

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
Filename: "{app}\{#MyAppExeName}"; Parameters: "--data-dir ""{localappdata}\Matn\OfficeData"""; Description: "{cm:LaunchMatn}"; Flags: nowait postinstall skipifsilent

[Code]
procedure CurPageChanged(CurPageID: Integer);
begin
  if CurPageID = wpFinished then
    WizardForm.FinishedLabel.Caption := WizardForm.FinishedLabel.Caption + #13#10 + #13#10 + ExpandConstant('{cm:DataPreservedNote}');
end;
