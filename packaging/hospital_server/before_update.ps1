# Run by the installer of a new version, before it changes anything: before_update.ps1 <folder of the installed version>
# Ends with 0 once a new backup exists, or when there is nothing to back up yet.
# ASCII only: Windows PowerShell does not read this file as UTF-8.
param([Parameter(Mandatory)][string]$Folder)
$ErrorActionPreference = "Stop"
$program = Join-Path $Folder "tala-hospital-server.exe"
$data = Join-Path $env:ProgramData "TALA Health Server"
# For support: the installer runs this without a window. Not the menu's answers, which show the backup code.
function Write-Log([string]$Text) { Add-Content (Join-Path $data "update.log") "$(Get-Date -Format s) $Text" }

if (-not (Test-Path "$data\postgres\PG_VERSION")) { exit 0 }
$started = (Get-Date).AddSeconds(-1)
& $program backup
Write-Log "backup: ended with $LASTEXITCODE"
if ($LASTEXITCODE -eq 2) {
    # Version 1.1.0 does not know this command. Its menu does it: 7, no other folder, then quit. The first line is lost, as
    # Windows PowerShell may begin it with an invisible mark (BOM).
    $shown = "", "7", "", "0" | & $program | Measure-Object -Line
    Write-Log "menu: ended with $LASTEXITCODE after $($shown.Lines) lines"
}
$made = Get-ChildItem "$data\backups" -Filter *.talabackup -ErrorAction Ignore | Where-Object { $_.LastWriteTime -ge $started }
Write-Log "new backups: $(@($made).Count)"
if (-not $made) { exit 1 }
# Version 1.1.0 does not say in the name what it is for, and someone may look for it: see docs/going-back.md.
$made | Where-Object { $_.BaseName -notlike "*-avant-mise-a-jour" } |
    Rename-Item -NewName { "$($_.BaseName)-avant-mise-a-jour.talabackup" }
exit 0
