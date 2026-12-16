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
Source: "before_update.ps1"; Flags: dontcopy

[Icons]
Name: "{autoprograms}\Serveur TALA Health"; Filename: "{app}\tala-hospital-server.exe"

[Run]
Filename: "{app}\tala-hospital-server.exe"; Description: "Voir l'adresse et le code du serveur, et créer les comptes"; Flags: nowait postinstall skipifsilent runascurrentuser

[UninstallRun]
Filename: "{sys}\WindowsPowerShell\v1.0\powershell.exe"; Parameters: "-NoProfile -ExecutionPolicy Bypass -File ""{app}\service.ps1"" remove"; Flags: runhidden; RunOnceId: "RemoveServer"

[Code]
function PowerShell(Script, Parameters: String): Boolean;
var
  ResultCode: Integer;
begin
  Result := Exec(ExpandConstant('{sys}\WindowsPowerShell\v1.0\powershell.exe'),
    '-NoProfile -ExecutionPolicy Bypass -File "' + Script + '" ' + Parameters,
    '', SW_HIDE, ewWaitUntilTerminated, ResultCode) and (ResultCode = 0);
end;

function Service(Action: String): Boolean;
begin
  Result := PowerShell(ExpandConstant('{app}\service.ps1'), Action);
end;

function BeforeUpdate(Step: String): Boolean;
begin
  Result := PowerShell(ExpandConstant('{tmp}\before_update.ps1'), '"' + ExpandConstant('{app}') + '" ' + Step);
end;

{ An update: back up first, then stop the running server, which holds its files. }
function PrepareToInstall(var NeedsRestart: Boolean): String;
begin
  Result := '';
  if FileExists(ExpandConstant('{app}\tala-hospital-server.exe')) then begin
    ExtractTemporaryFile('before_update.ps1');
    { Someone may need this update to repair a server that no longer starts: they can go on. The new version makes a
      backup itself before it converts the database. }
    if not BeforeUpdate('backup')
      and (SuppressibleMsgBox('La sauvegarde avant la mise à jour a échoué : le serveur est peut-être arrêté.' + #13#10#13#10
        + 'Conseil : répondez Non, redémarrez cet ordinateur, puis réessayez.' + #13#10#13#10
        + 'Faire la mise à jour quand même ?', mbError, MB_YESNO or MB_DEFBUTTON2, IDNO) <> IDYES) then begin
      Result := 'La sauvegarde avant la mise à jour a échoué. Rien n''a été changé : la version installée fonctionne comme avant.';
      exit;
    end;
  end;
  if FileExists(ExpandConstant('{app}\service.ps1')) then begin
    ExtractTemporaryFile('before_update.ps1');
    if not (Service('remove') and BeforeUpdate('free')) then begin
      Service('install');  { nothing was replaced: the installed version goes on }
      Result := 'Le serveur TALA Health n''a pas pu être arrêté. Redémarrez l''ordinateur, puis réessayez.';
    end;
  end;
end;

procedure CurStepChanged(CurStep: TSetupStep);
begin
  if (CurStep = ssPostInstall) and not Service('install') then
    SuppressibleMsgBox('Le serveur TALA Health est installé, mais n''a pas pu être mis en service. Relancez ce programme '
      + 'd''installation. Si cela continue, contactez la personne qui vous l''a donné.', mbCriticalError, MB_OK, IDOK);
end;
