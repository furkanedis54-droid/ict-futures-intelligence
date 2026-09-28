param([string]$TaskName = "ICT Reliable Altcoin Shard Soak", [switch]$StartNow)
$ErrorActionPreference = "Stop"
$root = (Resolve-Path (Join-Path $PSScriptRoot "..")).Path
$python = Join-Path $root ".venv\Scripts\pythonw.exe"
$runner = Join-Path $root "scripts\run_reliable_altcoin_shard_soak.py"
$config = Join-Path $root "configs\operations\reliable_altcoin_shard_soak_v1.json"
foreach ($path in @($python, $runner, $config)) { if (-not (Test-Path -LiteralPath $path)) { throw "Required path does not exist: $path" } }
$action = New-ScheduledTaskAction -Execute $python -Argument "-B `"$runner`" --config `"$config`"" -WorkingDirectory $root
$trigger = New-ScheduledTaskTrigger -AtLogOn -User $env:USERNAME
$settings = New-ScheduledTaskSettingsSet -AllowStartIfOnBatteries -DontStopIfGoingOnBatteries -StartWhenAvailable -WakeToRun -MultipleInstances IgnoreNew -RestartCount 999 -RestartInterval (New-TimeSpan -Minutes 1) -ExecutionTimeLimit ([TimeSpan]::Zero)
$principal = New-ScheduledTaskPrincipal -UserId $env:USERNAME -LogonType Interactive -RunLevel Limited
$task = New-ScheduledTask -Action $action -Trigger $trigger -Settings $settings -Principal $principal -Description "Observation-only reliable-altcoin shard soak; no strategy or order authority"
Register-ScheduledTask -TaskName $TaskName -InputObject $task -Force | Out-Null
if ($StartNow) { Start-ScheduledTask -TaskName $TaskName }
Get-ScheduledTask -TaskName $TaskName | Select-Object TaskName,State
