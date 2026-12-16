# Run by the installer of a new version, before it changes anything: before_update.ps1 <folder of the installed version> <step>
#   backup  ends with 0 once a new backup exists, or when there is nothing to back up yet
#   free    ends with 0 once nothing uses the files any more, after service.ps1 remove: Windows may hold them for a moment,
#           and an installation that fails in the middle would leave a mix of two versions
# ASCII only: Windows PowerShell does not read this file as UTF-8.
param([Parameter(Mandatory)][string]$Folder, [Parameter(Mandatory)][ValidateSet("backup", "free")][string]$Step)
$ErrorActionPreference = "Stop"
$program = Join-Path $Folder "tala-hospital-server.exe"
$data = Join-Path $env:ProgramData "TALA Health Server"
# For support: the installer runs this without a window. Not the menu's answers, which show the backup code.
function Write-Log([string]$Text) { Add-Content (Join-Path $data "update.log") "$(Get-Date -Format s) $Text" }

if ($Step -eq "free") {
    $deadline = (Get-Date).AddSeconds(60)
    while ($true) {
        Get-Process -ErrorAction Ignore | Where-Object { $_.Path -and $_.Path.StartsWith("$Folder\", "OrdinalIgnoreCase") } |
            Stop-Process -Force -ErrorAction Ignore
        $used = Get-ChildItem $Folder -Recurse -Include *.exe, *.dll, *.pyd | Where-Object {
            try { [IO.File]::Open($_.FullName, "Open", "ReadWrite", "None").Close(); $false } catch { $true }
        } | Select-Object -First 1
        if (-not $used) { exit 0 }
        Write-Log "still in use: $($used.FullName)"
        if ((Get-Date) -gt $deadline) { exit 1 }
        Start-Sleep -Seconds 1
    }
}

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
