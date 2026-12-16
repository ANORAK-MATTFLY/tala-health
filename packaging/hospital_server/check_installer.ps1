# Check the hospital server's installer on this computer, which it changes: for GitHub's machines. Needs PowerShell 7.
param([Parameter(Mandatory)][string]$Installer)
$ErrorActionPreference = "Stop"
$name = "TALA Health Server"
$folder = Join-Path $env:ProgramFiles $name
$data = Join-Path $env:ProgramData $name

function Install {
    $setup = Start-Process $Installer -ArgumentList "/VERYSILENT", "/SUPPRESSMSGBOXES" -Wait -PassThru
    if ($setup.ExitCode -ne 0) { throw "The installer exited with $($setup.ExitCode)" }
}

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

function Get-Code {
    $shown = "0" | & "$folder\tala-hospital-server.exe" | Out-String
    if ($shown -notmatch "Code +: (\S{19})") { throw "No code in: $shown" }
    $Matches[1]
}

Install
Wait-Server 120
$process = Get-CimInstance Win32_Process -Filter "Name = 'tala-hospital-server.exe'"
$owner = (Invoke-CimMethod $process -MethodName GetOwnerSid).Sid
if ($owner -ne "S-1-5-19") { throw "It runs as $owner, not as Local Service" }
$allowed = (Get-Acl "$data\certificate.pem").GetAccessRules($true, $true, [Security.Principal.SecurityIdentifier]).IdentityReference.Value
$others = $allowed | Where-Object { $_ -notin "S-1-5-18", "S-1-5-32-544", "S-1-5-19" }
if ($others) { throw "The private key can be read by $others" }
if (-not (Get-NetFirewallRule -Name $name -ErrorAction Ignore)) { throw "No firewall rule" }
Write-Host "Installed and running"

$code = Get-Code
Stop-Process -Id $process.ProcessId -Force
Start-Sleep -Seconds 2
Wait-Server 120
Write-Host "Started again after a crash"

Install
Wait-Server 120
if ((Get-Code) -ne $code) { throw "The code changed with the update: every computer would refuse the server" }
Write-Host "Updated, with the same code"

$uninstall = Start-Process "$folder\unins000.exe" -ArgumentList "/VERYSILENT", "/SUPPRESSMSGBOXES" -Wait -PassThru
if ($uninstall.ExitCode -ne 0) { throw "The uninstaller exited with $($uninstall.ExitCode)" }
if (Get-Process tala-hospital-server -ErrorAction Ignore) { throw "It still runs after being uninstalled" }
if (Get-ScheduledTask $name -ErrorAction Ignore) { throw "Its task is still there" }
if (Get-NetFirewallRule -Name $name -ErrorAction Ignore) { throw "The firewall is still open" }
if (-not (Test-Path "$data\tala.sqlite3")) { throw "The accounts were deleted" }
Write-Host "Uninstalled; the accounts are kept"
exit 0
