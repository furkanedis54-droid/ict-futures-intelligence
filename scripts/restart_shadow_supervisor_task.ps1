param(
    [string]$TaskName = "ICT Forward Shadow Supervisor",
    [int]$StartupWaitSeconds = 20
)

$ErrorActionPreference = "Stop"
$root = (Resolve-Path (Join-Path $PSScriptRoot "..")).Path
$collectorConfig = "exp0022c_delivery_shadow_100_v1.json"

$task = Get-ScheduledTask -TaskName $TaskName
if ($task.State -eq "Running") {
    Stop-ScheduledTask -TaskName $TaskName
    Start-Sleep -Seconds 5
}

# Task Scheduler can terminate the supervisor without allowing Python's finally
# block to stop its child. Limit cleanup to this repository's exact frozen
# shadow command; never kill arbitrary Python processes.
$owned = Get-CimInstance Win32_Process | Where-Object {
    $_.Name -like "python*.exe" -and
    $_.ExecutablePath -like "$root\*" -and
    $_.CommandLine -like "*src.cli.live_runner*" -and
    $_.CommandLine -like "*$collectorConfig*" -and
    $_.CommandLine -like "*--htf-shadow-only*"
}

$owned | Sort-Object ParentProcessId -Descending | ForEach-Object {
    Stop-Process -Id $_.ProcessId -ErrorAction SilentlyContinue
}
if ($owned) {
    Start-Sleep -Seconds 3
}

Start-ScheduledTask -TaskName $TaskName
Start-Sleep -Seconds $StartupWaitSeconds

$heartbeatPath = Join-Path $root "artifacts\shadow-supervisor\heartbeat.json"
$heartbeat = if (Test-Path -LiteralPath $heartbeatPath) {
    Get-Content -Raw -LiteralPath $heartbeatPath | ConvertFrom-Json
} else {
    $null
}

[pscustomobject]@{
    TaskName = $TaskName
    TaskState = (Get-ScheduledTask -TaskName $TaskName).State
    CleanedCollectorProcesses = @($owned).Count
    SupervisorPid = $heartbeat.supervisor_pid
    CollectorPid = $heartbeat.collector_pid
    HeartbeatAt = $heartbeat.generated_at
    CollectorRunning = $heartbeat.collector_running
    Authority = $heartbeat.authority
    RealOrderSubmission = $heartbeat.real_order_submission
}
