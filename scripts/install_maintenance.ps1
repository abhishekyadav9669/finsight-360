# Register a task for the current Windows user and this installed demo.
$ErrorActionPreference = 'Stop'
$root = (Resolve-Path -LiteralPath (Join-Path $PSScriptRoot '..')).Path
$python = Join-Path $root '.venv\Scripts\pythonw.exe'
if (-not (Test-Path -LiteralPath $python -PathType Leaf)) {
    throw 'Run Start-FinSight.cmd before installing scheduled maintenance.'
}

$taskName = 'FinSight 360 Local Maintenance'
$arguments = '-m scripts.local_maintenance'
$existing = Get-ScheduledTask -ErrorAction Stop | Where-Object TaskName -eq $taskName
if ($existing) {
    if ($existing.TaskPath -ne '\' -or $existing.Actions.Count -ne 1 -or
        $existing.Actions.Execute -ne $python -or
        $existing.Actions.Arguments -ne $arguments -or
        $existing.Actions.WorkingDirectory -ne $root) {
        throw 'A task with this name already exists for a different installation.'
    }
    $existing | Select-Object TaskName, State
    return
}

$action = New-ScheduledTaskAction -Execute $python -Argument $arguments -WorkingDirectory $root
$trigger = New-ScheduledTaskTrigger -Once -At (Get-Date).AddMinutes(1) -RepetitionInterval (New-TimeSpan -Minutes 5)
$principal = New-ScheduledTaskPrincipal -UserId ([Security.Principal.WindowsIdentity]::GetCurrent().Name) -LogonType Interactive -RunLevel Limited
$settings = New-ScheduledTaskSettingsSet -MultipleInstances IgnoreNew -StartWhenAvailable -AllowStartIfOnBatteries -DontStopIfGoingOnBatteries -ExecutionTimeLimit (New-TimeSpan -Hours 1)
$task = @{
    TaskName = $taskName
    Action = $action
    Trigger = $trigger
    Principal = $principal
    Settings = $settings
    Description = 'Checks local readiness and keeps verified encrypted FinSight 360 backups.'
}
Register-ScheduledTask @task | Select-Object TaskName, State
