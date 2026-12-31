$ErrorActionPreference = "Stop"
$taskName = "DorotaServer"
$pythonExe = Join-Path $PSScriptRoot ".venv\Scripts\python.exe"
$args = "-m uvicorn app:app --host 127.0.0.1 --port 8000"

$action = New-ScheduledTaskAction -Execute $pythonExe -Argument $args -WorkingDirectory $PSScriptRoot
$triggerLogon = New-ScheduledTaskTrigger -AtLogOn -User $env:USERNAME
$settings = New-ScheduledTaskSettingsSet -AllowStartIfOnBatteries -DontStopIfGoingOnBatteries -ExecutionTimeLimit (New-TimeSpan -Hours 0)

Register-ScheduledTask -TaskName $taskName -Action $action -Trigger $triggerLogon -Settings $settings -Force
Write-Host "Registered '$taskName' to start automatically at Windows logon."
