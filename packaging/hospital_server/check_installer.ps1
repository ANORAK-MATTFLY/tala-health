# Check the hospital server's installer on this computer, which it changes: for GitHub's machines. Needs PowerShell 7.
# $Previous: the installer of a published version, to update from.
param([Parameter(Mandatory)][string]$Installer, [Parameter(Mandatory)][string]$Previous)
$ErrorActionPreference = "Stop"
$name = "TALA Health Server"
$folder = Join-Path $env:ProgramFiles $name
$data = Join-Path $env:ProgramData $name

function Install([string]$File = $Installer) {
    $setup = Start-Process $File -ArgumentList "/VERYSILENT", "/SUPPRESSMSGBOXES", "/LOG=$env:RUNNER_TEMP\setup.log" -Wait -PassThru
    if ($setup.ExitCode -ne 0) {
        Get-Content "$env:RUNNER_TEMP\setup.log" -Tail 40 -ErrorAction Ignore | Write-Host
        Get-Content "$data\update.log", "$data\server.log" -Tail 40 -ErrorAction Ignore | Write-Host
        throw "The installer exited with $($setup.ExitCode)"
    }
}

function Get-UpdateBackups { @(Get-ChildItem "$data\backups" -Filter *.talabackup -ErrorAction Ignore) }

function Wait-Server([int]$Seconds) {
    $deadline = (Get-Date).AddSeconds($Seconds)
    while ($true) {
        try {
            $health = Invoke-RestMethod https://127.0.0.1:8443/api/health -SkipCertificateCheck -TimeoutSec 5
            if ($health.server -eq "hospital") { return }
        } catch { }
        if ((Get-Date) -gt $deadline) {
            Get-ScheduledTaskInfo $name -ErrorAction Ignore | Format-List | Out-String | Write-Host
            Get-Content "$data\server.log" -Tail 50 -ErrorAction Ignore | Write-Host
            throw "The server does not answer"
        }
        Start-Sleep -Seconds 1
    }
}

# What the administrator's menu shows after these answers.
function Use-Menu([string[]]$Answers) {
    $shown = $Answers + "0" | & "$folder\tala-hospital-server.exe" | Out-String
    if ($LASTEXITCODE -ne 0) { throw "The menu failed: $shown" }
    $shown
}

# A request to the server, as a computer makes it.
function Invoke-Server([string]$Method, [string]$Path, $Body, [string]$Token) {
    $headers = if ($Token) { @{ Authorization = "Bearer $Token" } } else { @{} }
    $json = if ($null -ne $Body) { ConvertTo-Json -InputObject $Body -Depth 8 } else { $null }
    Invoke-RestMethod "https://127.0.0.1:8443$Path" -Method $Method -Body $json -ContentType "application/json; charset=utf-8" `
        -Headers $headers -SkipCertificateCheck -TimeoutSec 60
}

# The exam given by a computer is found again, with its patient: the history's key works on this Windows.
function Assert-History([string]$When) {
    $token = (Invoke-Server POST /api/auth/login @{ name = "Chef"; password = "4826" }).token
    $found = Invoke-Server GET "/api/breast/exams?q=WIN-4242" $null $token
    if ($found.exams.Count -ne 1 -or $found.exams[0].patient.name -ne "Essai Windows") {
        throw "${When}: the history does not have the exam: $($found | ConvertTo-Json -Depth 6)"
    }
    Write-Host "${When}: the history has the exam"
}

function Find-In([string]$Shown, [string]$Pattern) {
    if ($Shown -notmatch $Pattern) { throw "No '$Pattern' in: $Shown" }
    $Matches[1]
}

Install $Previous
Wait-Server 120
Use-Menu "2", "Ancien", "4826", "4826", "2" | Out-Null
$before = (Get-UpdateBackups).Count
Install
Wait-Server 180
if ((Get-UpdateBackups).Count -le $before) { throw "No backup before updating the published version" }
Find-In (Use-Menu "1") "(- Ancien, Administrateur)" | Out-Null
Write-Host "Updated the published version, after a backup, with its accounts"

# Back to the published version, and forward again: docs/going-back.md.
Use-Menu "2", "Apres", "4826", "4826", "1" | Out-Null
# Version 1.1.0 does not wait until the files are free: it may have to be run again, as the procedure says.
try { Install $Previous } catch { Write-Host "Second try: $_"; Start-Sleep -Seconds 20; Install $Previous }
Wait-Server 180
Find-In (Use-Menu "1") "(- Apres, )" | Out-Null
Write-Host "Back to the published version, with the same data"
$backup = Get-ChildItem "$data\backups" -Filter *-avant-mise-a-jour.talabackup | Select-Object -First 1
$backupCode = Find-In (Use-Menu "7", "") "Code de sauvegarde : (\S{29})"
Find-In (Use-Menu "8", $backup.FullName, $backupCode, "OUI") "(Sauvegarde restaur)" | Out-Null
Start-Sleep -Seconds 10
Wait-Server 180
$shown = Use-Menu "1"
Find-In $shown "(- Ancien, Administrateur)" | Out-Null
if ($shown -match "- Apres, ") { throw "The backup made before the update was not restored" }
Write-Host "Back to the published version, with the backup made before the update"
Install
Wait-Server 180
Find-In (Use-Menu "1") "(- Ancien, Administrateur)" | Out-Null
Write-Host "Updated again"

$process = Get-CimInstance Win32_Process -Filter "Name = 'tala-hospital-server.exe'"
$owner = (Invoke-CimMethod $process -MethodName GetOwnerSid).Sid
if ($owner -ne "S-1-5-19") { throw "It runs as $owner, not as Local Service" }
$runtime = "vcruntime140.dll", "vcruntime140_1.dll", "msvcp140.dll"
foreach ($dll in $runtime) {
    if (-not (Test-Path "$folder\_internal\artifacts\postgres\bin\$dll")) { throw "PostgreSQL has no ${dll}: missing on many PCs" }
}
$allowed = (Get-Acl "$data\certificate.pem").GetAccessRules($true, $true, [Security.Principal.SecurityIdentifier]).IdentityReference.Value
$others = $allowed | Where-Object { $_ -notin "S-1-5-18", "S-1-5-32-544", "S-1-5-19" }
if ($others) { throw "The private key can be read by $others" }
if (-not (Get-NetFirewallRule -Name $name -ErrorAction Ignore)) { throw "No firewall rule" }
Write-Host "Installed and running"

$shown = Use-Menu "2", "Chef", "4826", "4826", "2"
$code = Find-In $shown "Code +: (\S{19})"
Write-Host "Account created"

$token = (Invoke-Server POST /api/auth/login @{ name = "Chef"; password = "4826" }).token
$exam = @{
    id = "a1" * 16; at = (Get-Date).ToString("o"); analysed_by = "Chef"; model = "test"; model_version = "1.0.0"
    threshold = 0.42; app_version = "1.0.0"; summary = @(@{ side = "L"; outcome = "no_sign" })
    result = @{ breasts = @(); views = @(); problems = @(); evaluation = @{ threshold = 0.42 } }
    patient = @{ name = "Essai Windows"; number = "WIN-4242"; birth_date = ""; study_date = ""; accession_number = ""; study_uid = "" }
}
Invoke-Server POST /api/breast/exams/incoming @(, $exam) $token | Out-Null
Assert-History "Given by a computer"
if (-not ((Get-Content "$data\exams.key" -Raw) -like "DPAPI1:*")) { throw "The history's key is not protected by Windows" }

Stop-Process -Id $process.ProcessId -Force
Start-Sleep -Seconds 2
Wait-Server 180
Find-In (Use-Menu "1") "(- Chef, Administrateur)" | Out-Null
Write-Host "Started again after a crash, with its accounts"

$copies = Join-Path $env:RUNNER_TEMP "copies"
New-Item -ItemType Directory -Force $copies | Out-Null
$shown = Use-Menu "7", $copies
$backupCode = Find-In $shown "Code de sauvegarde : (\S{29})"
$copy = Get-ChildItem $copies -Filter *.talabackup | Select-Object -First 1
if (-not $copy) { throw "The backup was not copied: $shown" }
Use-Menu "2", "Temporaire", "4826", "4826", "1" | Out-Null
Find-In (Use-Menu "8", $copy.FullName, $backupCode, "OUI") "(Sauvegarde restaur)" | Out-Null
Start-Sleep -Seconds 10  # it stops by itself to use what was restored
Wait-Server 180
Write-Host "Backup restored, and started again"
Assert-History "After the restore"

# Without a backup, the update must stop and leave everything as it was.
Disable-ScheduledTask $name | Out-Null
Get-Process tala-hospital-server, postgres -ErrorAction Ignore | Where-Object { "$($_.Path)" -like "$folder*" } | Stop-Process -Force -ErrorAction Ignore
Start-Sleep -Seconds 3
$setup = Start-Process $Installer -ArgumentList "/VERYSILENT", "/SUPPRESSMSGBOXES" -Wait -PassThru
if ($setup.ExitCode -eq 0) { throw "It was updated without a backup" }
Enable-ScheduledTask $name | Out-Null
Start-ScheduledTask $name
Wait-Server 180
Write-Host "Not updated when the backup fails, and still working"

Install
Wait-Server 120
if (-not (Get-ChildItem "$data\backups" -Filter *-avant-mise-a-jour.talabackup)) { throw "No backup before the update" }
$shown = Use-Menu "1"
if ((Find-In $shown "Code +: (\S{19})") -ne $code) { throw "The code changed: every computer would refuse the server" }
Find-In $shown "(- Chef, Administrateur)" | Out-Null
if ($shown -match "Temporaire") { throw "The backup did not replace the accounts" }
Write-Host "Updated after a backup, with the same code and accounts"

$uninstall = Start-Process "$folder\unins000.exe" -ArgumentList "/VERYSILENT", "/SUPPRESSMSGBOXES" -Wait -PassThru
if ($uninstall.ExitCode -ne 0) { throw "The uninstaller exited with $($uninstall.ExitCode)" }
$left = Get-Process -ErrorAction Ignore | Where-Object { "$($_.Path)" -like "$folder*" }
if ($left) { throw "Still running after being uninstalled: $($left.Name -join ', ')" }
if (Get-ScheduledTask $name -ErrorAction Ignore) { throw "Its task is still there" }
if (Get-NetFirewallRule -Name $name -ErrorAction Ignore) { throw "The firewall is still open" }
if (-not (Test-Path "$data\postgres\PG_VERSION")) { throw "The accounts were deleted" }
Write-Host "Uninstalled; the accounts are kept"
exit 0
