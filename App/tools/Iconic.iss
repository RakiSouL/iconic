; Installer of Iconic (Inno Setup 6). Built by Crea-Setup.bat after Crea-EXE.bat.
; Paths are relative to this file (App\tools).
#ifndef AppVersion
  #define AppVersion "1.0"
#endif
#define AppName "Iconic"
#define AppExe "Iconic.exe"

[Setup]
; same AppId as 0.5, so the new version replaces the old one
AppId={{7B1E4C52-3A9D-4F0E-9C2B-5D6A1F8E2C47}
AppName={#AppName}
AppVersion={#AppVersion}
AppVerName={#AppName} {#AppVersion}
AppPublisher=Iconic
DefaultDirName={autopf}\Iconic
DefaultGroupName=Iconic
DisableProgramGroupPage=yes
PrivilegesRequired=admin
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
OutputDir=..\..\Versioni
OutputBaseFilename=Iconic-{#AppVersion}-Setup
Compression=lzma2
SolidCompression=yes
WizardStyle=modern
SetupIconFile=..\assets\logo.ico
UninstallDisplayIcon={app}\{#AppExe}
CloseApplications=yes
ShowLanguageDialog=auto

[Languages]
Name: "english"; MessagesFile: "compiler:Default.isl"
Name: "italian"; MessagesFile: "compiler:Languages\Italian.isl"
Name: "spanish"; MessagesFile: "compiler:Languages\Spanish.isl"
Name: "french"; MessagesFile: "compiler:Languages\French.isl"
Name: "german"; MessagesFile: "compiler:Languages\German.isl"

[Tasks]
Name: "desktopicon"; Description: "{cm:CreateDesktopIcon}"; GroupDescription: "{cm:AdditionalIcons}"

[InstallDelete]
; files of the previous version (0.5 had a different layout)
Type: filesandordirs; Name: "{app}\_internal"

[Files]
Source: "..\build\dist\Iconic\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs createallsubdirs

[Icons]
Name: "{autoprograms}\Iconic"; Filename: "{app}\{#AppExe}"
Name: "{autodesktop}\Iconic"; Filename: "{app}\{#AppExe}"; Tasks: desktopicon

[Run]
Filename: "{app}\{#AppExe}"; Description: "{cm:LaunchProgram,{#AppName}}"; Flags: nowait postinstall skipifsilent runascurrentuser
; automatic update from inside Iconic (silent install with /RELAUNCH): open it again
Filename: "{app}\{#AppExe}"; Flags: nowait runascurrentuser; Check: Relaunch

[UninstallRun]
; close Iconic if it runs near the clock: --quit closes it properly (screen colors back), taskkill if it does not answer
Filename: "{app}\{#AppExe}"; Parameters: "--quit"; Flags: runhidden waituntilterminated; RunOnceId: "QuitIconic"
Filename: "taskkill.exe"; Parameters: "/F /IM {#AppExe}"; Flags: runhidden; RunOnceId: "KillIconic"
; "Start with Windows" tasks created by Iconic
Filename: "powershell.exe"; Parameters: "-NoProfile -Command ""Get-ScheduledTask -TaskPath '\Iconic\' -ErrorAction SilentlyContinue | Unregister-ScheduledTask -Confirm:$false"""; Flags: runhidden; RunOnceId: "RemoveTasks"

[Code]
function Relaunch: Boolean;
begin
  Result := Pos('/RELAUNCH', Uppercase(GetCmdTail)) > 0;
end;
