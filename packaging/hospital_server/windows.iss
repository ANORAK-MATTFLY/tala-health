; Windows installer (Inno Setup) of the hospital server. Built by .github/workflows/hospital-server.yml, or on a Windows PC
; after packaging the server as it does:  iscc /DAppVersion=1.0.0 packaging\hospital_server\windows.iss
; For the whole computer, so it needs an administrator. What it sets up is in service.ps1.

#ifndef AppVersion
  #define AppVersion "0.0.0"
#endif

[Setup]
; Never change AppId: Windows uses it to recognise an update of the same program.
AppId={{5D0B9C1E-6C0B-4E39-9E0B-2A7F3C5D8E41}
AppName=Serveur TALA Health
AppVersion={#AppVersion}
AppPublisher=TALA Health
DefaultDirName={autopf}\TALA Health Server
DisableProgramGroupPage=yes
PrivilegesRequired=admin
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
OutputDir=..\dist
OutputBaseFilename=TALA-Health-Server-Setup
SetupIconFile=..\..\client\windows\runner\resources\app_icon.ico
UninstallDisplayName=Serveur TALA Health
CloseApplications=no
Compression=lzma2
SolidCompression=yes
WizardStyle=modern

[Languages]
Name: "french"; MessagesFile: "compiler:Languages\French.isl"

[InstallDelete]
; An update must not mix the libraries of two versions.
Type: filesandordirs; Name: "{app}\_internal"

[Files]
Source: "..\dist\tala-hospital-server\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs
Source: "service.ps1"; DestDir: "{app}"; Flags: ignoreversion

[Icons]
Name: "{autoprograms}\Serveur TALA Health"; Filename: "{app}\tala-hospital-server.exe"

[Run]
Filename: "{app}\tala-hospital-server.exe"; Description: "Voir l'adresse et le code du serveur, et créer les comptes"; Flags: nowait postinstall skipifsilent runascurrentuser

[UninstallRun]
Filename: "{sys}\WindowsPowerShell\v1.0\powershell.exe"; Parameters: "-NoProfile -ExecutionPolicy Bypass -File ""{app}\service.ps1"" remove"; Flags: runhidden; RunOnceId: "RemoveServer"

[Code]
function Service(Action: String): Boolean;
var
  ResultCode: Integer;
begin
  Result := Exec(ExpandConstant('{sys}\WindowsPowerShell\v1.0\powershell.exe'),
    '-NoProfile -ExecutionPolicy Bypass -File "' + ExpandConstant('{app}\service.ps1') + '" ' + Action,
    '', SW_HIDE, ewWaitUntilTerminated, ResultCode) and (ResultCode = 0);
end;

{ An update: the running server holds its files. }
function PrepareToInstall(var NeedsRestart: Boolean): String;
begin
  Result := '';
  if FileExists(ExpandConstant('{app}\service.ps1')) and not Service('remove') then
    Result := 'Le serveur TALA Health n''a pas pu être arrêté. Redémarrez l''ordinateur, puis réessayez.';
end;

procedure CurStepChanged(CurStep: TSetupStep);
begin
  if (CurStep = ssPostInstall) and not Service('install') then
    SuppressibleMsgBox('Le serveur TALA Health est installé, mais n''a pas pu être mis en service. Relancez ce programme '
      + 'd''installation. Si cela continue, contactez la personne qui vous l''a donné.', mbCriticalError, MB_OK, IDOK);
end;
