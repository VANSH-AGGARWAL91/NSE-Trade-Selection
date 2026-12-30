# Runs the screener by itself. Run once: powershell -ExecutionPolicy Bypass -File schedule_tasks.ps1
# Remove with: Get-ScheduledTask -TaskPath '\IntradayScreener\' | Unregister-ScheduledTask
# Times are this PC's local time and assume it is set to India time. It never places orders.
# The PC must be on or asleep (not shut down) and signed in. A missed run starts once the PC is available again.
$ErrorActionPreference = 'Stop'
$root = $PSScriptRoot
$py = Join-Path $root '.venv\Scripts\python.exe'
if (-not (Test-Path $py)) { throw "Python not found at $py" }
$weekdays = 'Monday','Tuesday','Wednesday','Thursday','Friday'
$jobs = @(
    @{n='Daily picks'; t='09:16'; a='today'; d=$weekdays},
    @{n='Saturday update'; t='10:00'; a='prepare'; d='Saturday'})
$settings = New-ScheduledTaskSettingsSet -WakeToRun -StartWhenAvailable -AllowStartIfOnBatteries -DontStopIfGoingOnBatteries `
    -MultipleInstances IgnoreNew -ExecutionTimeLimit (New-TimeSpan -Hours 2)
foreach ($j in $jobs) {
    $action = New-ScheduledTaskAction -Execute $py -Argument "-m intraday_screener $($j.a)" -WorkingDirectory $root
    $trigger = New-ScheduledTaskTrigger -Weekly -DaysOfWeek $j.d -At $j.t
    Register-ScheduledTask -TaskPath '\IntradayScreener\' -TaskName $j.n -Action $action -Trigger $trigger -Settings $settings -Force | Out-Null
    Write-Output "Scheduled: $($j.n) at $($j.t)"
}
