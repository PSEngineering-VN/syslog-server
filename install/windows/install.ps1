# Install syslog-server as a Scheduled Task that runs at user logon.
# Usage:  .\install.ps1 [-BinaryPath <path>] [-DataDir <path>]
# No admin required. Runs while the user is logged in.

param(
  [string]$BinaryPath = (Join-Path (Get-Location) "syslog-server-windows.exe"),
  [string]$DataDir = ""
)
$ErrorActionPreference = "Stop"

if (-not (Test-Path $BinaryPath)) {
  Write-Error "Binary not found: $BinaryPath"
}
$BinaryPath = (Resolve-Path $BinaryPath).Path

$DefaultDataDir = Join-Path $env:LOCALAPPDATA "syslog-server"
if (-not $DataDir) {
  $entered = Read-Host "Data directory for persisted logs [$DefaultDataDir]"
  if ($entered) { $DataDir = $entered } else { $DataDir = $DefaultDataDir }
}
New-Item -ItemType Directory -Force -Path $DataDir | Out-Null

$TaskName = "syslog-server"
$LogDir   = Join-Path $env:LOCALAPPDATA "syslog-server"
$LogFile  = Join-Path $LogDir "syslog-server-run.log"
New-Item -ItemType Directory -Force -Path $LogDir | Out-Null

# cmd.exe wrapper so we can redirect stdout/stderr to a log file.
$Cmd = "/c `"`"$BinaryPath`" --data-dir `"$DataDir`" >> `"$LogFile`" 2>&1`""

$Action    = New-ScheduledTaskAction    -Execute "cmd.exe" -Argument $Cmd
$Trigger   = New-ScheduledTaskTrigger   -AtLogon -User $env:USERNAME
$Settings  = New-ScheduledTaskSettingsSet -StartWhenAvailable `
                -AllowStartIfOnBatteries -DontStopIfGoingOnBatteries `
                -ExecutionTimeLimit ([TimeSpan]::Zero)
$Principal = New-ScheduledTaskPrincipal -UserId $env:USERNAME -LogonType Interactive

Register-ScheduledTask -TaskName $TaskName -Action $Action -Trigger $Trigger `
  -Settings $Settings -Principal $Principal -Force | Out-Null

Start-ScheduledTask -TaskName $TaskName

Write-Host "Installed."
Write-Host "  task:    $TaskName"
Write-Host "  data:    $DataDir"
Write-Host "  run log: $LogFile"
Write-Host "  UI:      http://localhost:8080"
