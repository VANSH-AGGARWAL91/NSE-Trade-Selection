# Creates Windows scheduled tasks for weekdays. Run once: powershell -ExecutionPolicy Bypass -File schedule_tasks.ps1
# Remove them with: Get-ScheduledTask -TaskPath '\IntradayScreener\' | Unregister-ScheduledTask
# Times are this PC's local time and assume it is set to India time. The PC must be on.
$root = $PSScriptRoot
$py = Join-Path $root '.venv\Scripts\python.exe'
$jobs = @(
    @{n='1 Premarket'; t='09:09'; a='premarket'},
    @{n='2 Scan 0930'; t='09:30'; a='scan --at 09:30'},
    @{n='3 Recheck 0945'; t='09:46'; a='recheck --at 09:45'},
    @{n='4 Recheck 1015'; t='10:16'; a='recheck --at 10:15'},
    @{n='5 Prepare'; t='18:30'; a='prepare'})
foreach ($j in $jobs) {
    $action = New-ScheduledTaskAction -Execute $py -Argument "-m intraday_screener $($j.a)" -WorkingDirectory $root
    $trigger = New-ScheduledTaskTrigger -Weekly -DaysOfWeek Monday,Tuesday,Wednesday,Thursday,Friday -At $j.t
    if ($j.n -eq '2 Scan 0930') { $trigger.StartBoundary = $trigger.StartBoundary -replace '09:30:00','09:30:08' }
    Register-ScheduledTask -TaskPath '\IntradayScreener\' -TaskName $j.n -Action $action -Trigger $trigger -Force | Out-Null
    Write-Output "Scheduled: $($j.n) at $($j.t)"
}
