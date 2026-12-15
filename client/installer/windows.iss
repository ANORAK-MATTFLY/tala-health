; Windows installer (Inno Setup): the app with the packaged server inside. Built by .github/workflows/installers.yml, or
; on a Windows PC after building both as it does:  iscc /DAppVersion=1.0.0 installer\windows.iss   (from client\)
; Installs for the current user, so no administrator rights are needed.

#ifndef AppVersion
  #define AppVersion "0.0.0"
#endif

[Setup]
; Never change AppId: Windows uses it to recognise an update of the same app.
AppId={{AA4C3754-3A50-45FE-B334-57B0A7A332E3}
AppName=TALA Health
AppVersion={#AppVersion}
AppPublisher=TALA Health
DefaultDirName={autopf}\TALA Health
DisableProgramGroupPage=yes
PrivilegesRequired=lowest
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
OutputDir=..\build\installer
OutputBaseFilename=TALA-Health-Setup
SetupIconFile=..\windows\runner\resources\app_icon.ico
UninstallDisplayIcon={app}\tala_health.exe
Compression=lzma2
SolidCompression=yes
WizardStyle=modern

[Languages]
Name: "french"; MessagesFile: "compiler:Languages\French.isl"

[Tasks]
Name: "desktopicon"; Description: "{cm:CreateDesktopIcon}"

[InstallDelete]
; An update must not mix the libraries of two versions.
Type: filesandordirs; Name: "{app}\tala-server"

[Files]
Source: "..\build\windows\x64\runner\Release\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs
Source: "..\..\packaging\dist\tala-server\*"; DestDir: "{app}\tala-server"; Flags: ignoreversion recursesubdirs

[Icons]
Name: "{autoprograms}\TALA Health"; Filename: "{app}\tala_health.exe"
Name: "{autodesktop}\TALA Health"; Filename: "{app}\tala_health.exe"; Tasks: desktopicon

[Run]
Filename: "{app}\tala_health.exe"; Description: "{cm:LaunchProgram,TALA Health}"; Flags: nowait postinstall skipifsilent
