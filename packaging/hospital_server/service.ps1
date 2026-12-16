# Run by the installer, as administrator:  service.ps1 install | remove
# The server runs as a scheduled task: part of Windows, so there is nothing else to install. It starts with the computer,
# without anyone signed in, and Windows tries every minute to start it again if it has stopped.
# ASCII only: Windows PowerShell does not read this file as UTF-8.
param([Parameter(Mandatory)][ValidateSet("install", "remove")][string]$Action)
$ErrorActionPreference = "Stop"
$name = "TALA Health Server"
$program = Join-Path $PSScriptRoot "tala-hospital-server.exe"
$data = Join-Path $env:ProgramData $name
$port = 8443

function Remove-Server {
    Unregister-ScheduledTask -TaskName $name -Confirm:$false -ErrorAction Ignore
    Remove-NetFirewallRule -Name $name -ErrorAction Ignore
    # Everything from this folder but the uninstaller, which may be running this: the server, its PostgreSQL (not another one), and the administrator's menu if it was left
    # open. Again until none is left, as PostgreSQL starts new processes. It loses nothing: it is made to recover from a
    # sudden stop.
    $deadline = (Get-Date).AddSeconds(30)
    while ($running = Get-Process -ErrorAction Ignore |
            Where-Object { $_.Path -and $_.Path.StartsWith("$PSScriptRoot\", "OrdinalIgnoreCase") -and $_.Name -notlike "unins*" }) {
        if ((Get-Date) -gt $deadline) { throw "Still running: $($running.Name -join ', ')" }
        $running | Stop-Process -Force -ErrorAction Ignore
        Start-Sleep -Milliseconds 500
    }
}

function Install-Server {
    Remove-Server
    # The accounts and the private key: for Windows, administrators and the server (Local Service) only.
    # By their numbers, as their names depend on the language of Windows.
    New-Item -ItemType Directory -Force $data | Out-Null
    icacls $data /inheritance:r /grant:r "*S-1-5-18:(OI)(CI)F" "*S-1-5-32-544:(OI)(CI)F" "*S-1-5-19:(OI)(CI)M" | Out-Null
    if ($LASTEXITCODE -ne 0) { throw "Could not protect $data" }
    & $program prepare
    if ($LASTEXITCODE -ne 0) { throw "Could not create the certificate" }

    # Private networks only, whatever kind of network Windows thinks this is.
    New-NetFirewallRule -Name $name -DisplayName $name -Direction Inbound -Action Allow -Program $program -Protocol TCP `
        -LocalPort $port -RemoteAddress LocalSubnet, 10.0.0.0/8, 172.16.0.0/12, 192.168.0.0/16 | Out-Null

    $triggers = @(
        (New-ScheduledTaskTrigger -AtStartup),
        (New-ScheduledTaskTrigger -Once -At (Get-Date) -RepetitionInterval (New-TimeSpan -Minutes 1))
    )
    $settings = New-ScheduledTaskSettingsSet -MultipleInstances IgnoreNew -ExecutionTimeLimit ([TimeSpan]::Zero) `
        -AllowStartIfOnBatteries -DontStopIfGoingOnBatteries -StartWhenAvailable
    Register-ScheduledTask -TaskName $name -Action (New-ScheduledTaskAction -Execute $program -Argument "run") `
        -Trigger $triggers -Settings $settings `
        -Principal (New-ScheduledTaskPrincipal -UserId "S-1-5-19" -LogonType ServiceAccount) | Out-Null
    Start-ScheduledTask -TaskName $name
}

if ($Action -eq "install") { Install-Server } else { Remove-Server }
