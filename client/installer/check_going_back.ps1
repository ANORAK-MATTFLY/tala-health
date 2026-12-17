# Update the published app, then go back to it, with accounts made before and after: for GitHub's machines. Needs PowerShell 7.
# The procedure is in docs/going-back.md.
param([Parameter(Mandatory)][string]$Installer, [Parameter(Mandatory)][string]$Previous)
$ErrorActionPreference = "Stop"
$folder = Join-Path $env:RUNNER_TEMP "tala-going-back"
$data = Join-Path $env:LOCALAPPDATA "TALA Health"
$log = Join-Path $data "server.log"
Remove-Item $data -Recurse -Force -ErrorAction Ignore

function Write-Step([string]$Text) { Write-Host "$(Get-Date -Format HH:mm:ss) $Text" }

function Stop-App {
    Write-Step "Stopping the app"
    Get-Process tala_health -ErrorAction Ignore | Stop-Process -Force
    $deadline = (Get-Date).AddSeconds(30)
    while (Get-Process tala-server, redis-server -ErrorAction Ignore) {
        if ((Get-Date) -gt $deadline) { throw "The server did not stop with the app" }
        Start-Sleep -Seconds 1
    }
}

# Installs this version over the other one, starts it, and gives the address of the server inside it.
function Start-App([string]$File) {
    if ($File) {
        Write-Step "Installing $File"
        $setupLog = "$env:RUNNER_TEMP\setup.log"
        $setup = Start-Process $File -ArgumentList "/VERYSILENT", "/SUPPRESSMSGBOXES", "/DIR=$folder", "/LOG=$setupLog" -PassThru
        $setup.Handle | Out-Null  # without it, PowerShell does not keep the exit code
        if (-not $setup.WaitForExit(8 * 60 * 1000)) {
            Get-Content $setupLog -Tail 40 -ErrorAction Ignore | Write-Host
            Get-Process | Where-Object { "$($_.Path)" -like "$folder*" -or $_.Name -like "*Setup*" } | Out-String | Write-Host
            throw "The installer is stuck"
        }
        if ($setup.ExitCode -ne 0) {
            Get-Content $setupLog -Tail 40 -ErrorAction Ignore | Write-Host
            throw "The installer exited with $($setup.ExitCode)"
        }
    }
    Remove-Item $log -ErrorAction Ignore
    Write-Step "Starting the app"
    Start-Process "$folder\tala_health.exe" | Out-Null
    $deadline = (Get-Date).AddMinutes(5)
    while ($true) {
        $ready = if (Test-Path $log) { Select-String -Path $log -Pattern "Ready on (\S+)" | Select-Object -Last 1 }
        if ($ready) { return $ready.Matches[0].Groups[1].Value }
        if ((Get-Date) -gt $deadline) { Get-Content $log -ErrorAction Ignore | Write-Host; throw "The server in the app did not start" }
        Start-Sleep -Seconds 1
    }
}

function Send([string]$Address, $Body, [string]$Token) {
    $headers = if ($Token) { @{ Authorization = "Bearer $Token" } } else { @{} }
    Invoke-RestMethod $Address -Method Post -Body ($Body | ConvertTo-Json) -ContentType "application/json" -Headers $headers -TimeoutSec 60
}

# Signs in, and gives the names of the accounts.
function Get-Accounts([string]$Url) {
    $script:token = (Send "$Url/api/auth/login" @{ name = "Chef"; password = "4826" }).token
    (Invoke-RestMethod "$Url/api/accounts" -Headers @{ Authorization = "Bearer $token" } -TimeoutSec 60).name -join ", "
}

function Assert-Accounts([string]$Url, [string]$Expected, [string]$When) {
    $names = Get-Accounts $Url
    if ($names -ne $Expected) { throw "${When}: accounts '$names' instead of '$Expected'" }
    Write-Host "${When}: $names"
}

$url = Start-App $Previous
Send "$url/api/auth/setup" @{ name = "Chef"; password = "4826" } | Out-Null
Stop-App

$url = Start-App $Installer
Assert-Accounts $url "Chef" "Updated"
Send "$url/api/accounts" @{ name = "Apres"; password = "4826"; role = "doctor" } $token | Out-Null
Stop-App

$url = Start-App $Previous
Assert-Accounts $url "Apres, Chef" "Back, with the same database"
Stop-App

$copy = Get-ChildItem "$data\backups" -Filter tala-*-avant-mise-a-jour.sqlite3 | Select-Object -Last 1
if (-not $copy) { throw "No copy was made before the update" }
Copy-Item $copy.FullName "$data\tala.sqlite3" -Force
$url = Start-App
Assert-Accounts $url "Chef" "Back, with the copy made before the update"
Stop-App

$url = Start-App $Installer
Assert-Accounts $url "Chef" "Updated again"
Stop-App
