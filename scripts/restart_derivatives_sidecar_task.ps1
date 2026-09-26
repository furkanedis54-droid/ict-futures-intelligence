param(
    [string]$TaskName = "ICT Derivatives Sidecar Supervisor",
    [int]$StartupWaitSeconds = 30
)

$ErrorActionPreference = "Stop"
$root = (Resolve-Path (Join-Path $PSScriptRoot "..")).Path
$sidecarConfig = "derivatives_sidecar_v1.json"

$task = Get-ScheduledTask -TaskName $TaskName
if ($task.State -eq "Running") {
    Stop-ScheduledTask -TaskName $TaskName
    Start-Sleep -Seconds 5
}

# Task Scheduler may stop the supervisor before Python can terminate its child.
# Cleanup is limited to this repository's exact sidecar command and config.
$owned = Get-CimInstance Win32_Process | Where-Object {
    $_.Name -like "python*.exe" -and
    $_.ExecutablePath -like "$root\*" -and
    $_.CommandLine -like "*scripts*run_derivatives_sidecar.py*" -and
    $_.CommandLine -like "*$sidecarConfig*"
}
$owned | ForEach-Object {
    Stop-Process -Id $_.ProcessId -ErrorAction SilentlyContinue
}
if ($owned) {
    Start-Sleep -Seconds 3
}

Start-ScheduledTask -TaskName $TaskName
Start-Sleep -Seconds $StartupWaitSeconds

$heartbeatPath = Join-Path $root "artifacts\derivatives-sidecar-supervisor\heartbeat.json"
$heartbeat = if (Test-Path -LiteralPath $heartbeatPath) {
    Get-Content -Raw -LiteralPath $heartbeatPath | ConvertFrom-Json
} else {
    $null
}

[pscustomobject]@{
    TaskName = $TaskName
    TaskState = (Get-ScheduledTask -TaskName $TaskName).State
    CleanedChildProcesses = @($owned).Count
    SupervisorPid = $heartbeat.supervisor_pid
    ChildPid = $heartbeat.child_pid
    HeartbeatAt = $heartbeat.generated_at
    ChildRunning = $heartbeat.child_running
    SidecarHealth = $heartbeat.sidecar_health.status
    Authority = $heartbeat.authority
    RealOrderSubmission = $heartbeat.real_order_submission
}
