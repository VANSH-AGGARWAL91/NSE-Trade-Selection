# Builds the full history and runs the backtest. Takes many hours; safe to stop and run again, it continues where it left off.
# Run: powershell -ExecutionPolicy Bypass -File build_history.ps1
Set-Location $PSScriptRoot
$py = Join-Path $PSScriptRoot '.venv\Scripts\python.exe'
# If a download is already running, wait: two at once would exceed the Upstox request limit.
while (Get-CimInstance Win32_Process -Filter "Name like 'python%'" | Where-Object { $_.CommandLine -match 'intraday_screener (download|prepare)' }) { Start-Sleep 15 }
# Each download runs twice; the second pass only retries what failed.
foreach ($step in 'download-daily', 'download-daily', 'download-minutes', 'download-minutes', 'panel', 'backtest') {
    Write-Output "$(Get-Date -Format 'yyyy-MM-dd HH:mm:ss') START $step"
    & $py -m intraday_screener $step
    if ($LASTEXITCODE -ne 0) { Write-Output "$(Get-Date -Format 'yyyy-MM-dd HH:mm:ss') STOPPED at $step (exit $LASTEXITCODE)"; exit 1 }
}
Write-Output "$(Get-Date -Format 'yyyy-MM-dd HH:mm:ss') ALL DONE"
