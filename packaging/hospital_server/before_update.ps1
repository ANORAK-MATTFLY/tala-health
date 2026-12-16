# Run by the installer of a new version, before it changes anything: before_update.ps1 <folder of the installed version>
# Ends with 0 once a new backup exists, or when there is nothing to back up yet.
# ASCII only: Windows PowerShell does not read this file as UTF-8.
param([Parameter(Mandatory)][string]$Folder)
$ErrorActionPreference = "Stop"
$program = Join-Path $Folder "tala-hospital-server.exe"
$data = Join-Path $env:ProgramData "TALA Health Server"

if (-not (Test-Path "$data\postgres\PG_VERSION")) { exit 0 }
$started = (Get-Date).AddSeconds(-1)
& $program backup
if ($LASTEXITCODE -eq 2) {
    # Version 1.1.0 does not know this command. Its menu does it: 7, no other folder, then quit.
    "7", "", "0" | & $program | Out-Null
}
$made = Get-ChildItem "$data\backups" -Filter *.talabackup -ErrorAction Ignore | Where-Object { $_.LastWriteTime -ge $started }
if (-not $made) { exit 1 }
exit 0
