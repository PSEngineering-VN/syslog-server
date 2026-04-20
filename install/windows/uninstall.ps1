$ErrorActionPreference = "Stop"
$TaskName = "syslog-server"

$task = Get-ScheduledTask -TaskName $TaskName -ErrorAction SilentlyContinue
if ($null -eq $task) {
  Write-Host "Not installed: $TaskName"
  exit 0
}

Stop-ScheduledTask   -TaskName $TaskName -ErrorAction SilentlyContinue
Unregister-ScheduledTask -TaskName $TaskName -Confirm:$false
Write-Host "Uninstalled task: $TaskName"
Write-Host "(Log file in $env:LOCALAPPDATA\syslog-server\ preserved.)"
