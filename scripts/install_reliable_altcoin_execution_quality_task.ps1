param([string]$TaskName = "ICT Reliable Altcoin Execution Quality", [switch]$StartNow)
$ErrorActionPreference = "Stop"
$root = (Resolve-Path (Join-Path $PSScriptRoot "..")).Path
$python = Join-Path $root ".venv\Scripts\pythonw.exe"
$runner = Join-Path $root "scripts\run_reliable_altcoin_execution_quality.py"
$config = Join-Path $root "configs\operations\reliable_altcoin_execution_quality_v1.json"
foreach ($path in @($python, $runner, $config)) { if (-not (Test-Path -LiteralPath $path)) { throw "Required path does not exist: $path" } }
$action = New-ScheduledTaskAction -Execute $python -Argument "-B `"$runner`" --config `"$config`"" -WorkingDirectory $root
$now = Get-Date
$minutesToQuarter = 15 - ($now.Minute % 15)
$firstRun = $now.AddMinutes($minutesToQuarter).AddSeconds(-$now.Second).AddMilliseconds(-$now.Millisecond)
$trigger = New-ScheduledTaskTrigger -Once -At $firstRun -RepetitionInterval (New-TimeSpan -Minutes 15) -RepetitionDuration (New-TimeSpan -Days 3650)
$settings = New-ScheduledTaskSettingsSet -AllowStartIfOnBatteries -DontStopIfGoingOnBatteries -MultipleInstances IgnoreNew -ExecutionTimeLimit (New-TimeSpan -Minutes 25)
$principal = New-ScheduledTaskPrincipal -UserId $env:USERNAME -LogonType Interactive -RunLevel Limited
$task = New-ScheduledTask -Action $action -Trigger $trigger -Settings $settings -Principal $principal -Description "UTC-aware observation-only reliable-altcoin quote/L1/depth dispatcher; no order authority"
Register-ScheduledTask -TaskName $TaskName -InputObject $task -Force | Out-Null
if ($StartNow) { Start-ScheduledTask -TaskName $TaskName }
Get-ScheduledTask -TaskName $TaskName | Select-Object TaskName,State
