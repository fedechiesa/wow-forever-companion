[CmdletBinding()]
param(
    [ValidateSet('Start','Stop','Status','PlanStartup','EnableStartup','DisableStartup')]
    [string]$Action = 'Status',
    [string]$Config = (Join-Path $env:LOCALAPPDATA 'WoWForeverCompanion\capture-config.json'),
    [switch]$Approved
)
$ErrorActionPreference = 'Stop'
$repo = Split-Path -Parent $PSScriptRoot
$python = Join-Path $repo 'backend\.venv\Scripts\python.exe'
$pythonw = Join-Path $repo 'backend\.venv\Scripts\pythonw.exe'
$runner = Join-Path $repo 'backend\scripts\run_capture.py'
$taskName = 'WoW Forever Companion Capture'

if ($Action -eq 'DisableStartup') {
    Unregister-ScheduledTask -TaskName $taskName -Confirm:$false
    Write-Output 'Autoarranque retirado. Capturas conservadas; Stop detiene el watcher actual.'
    return
}
$Config = (Resolve-Path -LiteralPath $Config).Path
foreach ($value in @($python, $pythonw, $runner, $Config)) {
    if ($value.Contains('"')) { throw 'Ruta con comillas no admitida' }
    if (-not (Test-Path -LiteralPath $value -PathType Leaf)) { throw 'Falta un archivo del lanzador' }
}
$arguments = '-X utf8 -B "' + $runner + '" run --config "' + $Config + '"'
function Read-CaptureStatus {
    $result = & $python -X utf8 -B $runner status --config $Config
    if ($LASTEXITCODE) { throw 'Estado no disponible; revisar configuración privada' }
    return ($result | ConvertFrom-Json)
}
function Read-CaptureTask {
    # Enumerate by exact name; a missing task differs from a failed query.
    return Get-ScheduledTask | Where-Object { $_.TaskName -eq $taskName -and $_.TaskPath -eq '\' }
}
function Wait-CaptureStarted {
    $deadline = [DateTime]::UtcNow.AddSeconds(20)
    do {
        $state = Read-CaptureStatus
        if ($state.running -and $state.health -in @('watching','degraded','starting')) { return $state }
        Start-Sleep -Milliseconds 500
    } while ([DateTime]::UtcNow -lt $deadline)
    throw 'El watcher no inició; consultar Status y el Programador de tareas'
}
switch ($Action) {
    'Status' {
        $state = Read-CaptureStatus
        try {
            $task = Read-CaptureTask
            $taskState = if ($task) { [string]$task.State } else { 'not_installed' }
            $taskInfo = if ($task) { Get-ScheduledTaskInfo -TaskName $taskName } else { $null }
            $state | Add-Member NoteProperty startup_task $taskState
            $state | Add-Member NoteProperty startup_enabled ([bool]($task -and $task.Settings.Enabled))
            if ($taskInfo) { $state | Add-Member NoteProperty task_last_result $taskInfo.LastTaskResult }
        } catch { $state | Add-Member NoteProperty startup_task 'query_failed' }
        $state | ConvertTo-Json -Depth 5
    }
    'Stop' {
        & $python -X utf8 -B $runner stop --config $Config
        if ($LASTEXITCODE) { throw 'No se pudo solicitar la parada' }
        Write-Output 'Parada limpia solicitada. Esperar a que Status muestre running=false.'
    }
    'Start' {
        $state = Read-CaptureStatus
        if ($state.running) { Write-Output 'Recolector ya activo'; break }
        $task = Read-CaptureTask
        if ($task -and $task.State -ne 'Disabled') {
            $installed = @($task.Actions)
            if ($installed.Count -ne 1 -or $installed[0].Execute -ne $pythonw -or $installed[0].Arguments -ne $arguments) {
                throw 'La tarea existente no coincide con este lanzador; no se modifica'
            }
            Start-ScheduledTask -TaskName $taskName
        } else {
            Start-Process -FilePath $pythonw -ArgumentList $arguments -WorkingDirectory $repo -WindowStyle Hidden | Out-Null
        }
        Wait-CaptureStarted | ConvertTo-Json -Depth 5
    }
    'PlanStartup' {
        $state = Read-CaptureStatus
        [ordered]@{
            task_name=$taskName; execute=$pythonw; arguments=$arguments; working_directory=$repo
            user=[Security.Principal.WindowsIdentity]::GetCurrent().Name
            trigger='Inicio de sesión del usuario actual'; privileges='Limited / Interactive / sin contraseña'
            multiple_instances='IgnoreNew + lock del runner'; restart_count=3; restart_interval_seconds=60
            execution_time_limit='Sin límite'; source=$state.source; archive=$state.archive
            after_install='Conservar watcher activo; iniciar tarea respetando el lock existente'
            enabled=$true; sql_import=$false; network=$false
        } | ConvertTo-Json -Depth 5
    }
    'EnableStartup' {
        if (-not $Approved) { throw 'Primero revisar PlanStartup y obtener autorización explícita; después usar -Approved' }
        if (Read-CaptureTask) { throw 'La tarea ya existe; no se sobrescribe' }
        $state = Read-CaptureStatus
        $userName = [Security.Principal.WindowsIdentity]::GetCurrent().Name
        $taskAction = New-ScheduledTaskAction -Execute $pythonw -Argument $arguments -WorkingDirectory $repo
        $trigger = New-ScheduledTaskTrigger -AtLogOn -User $userName
        $principal = New-ScheduledTaskPrincipal -UserId $userName -LogonType Interactive -RunLevel Limited
        $settings = New-ScheduledTaskSettingsSet -RestartCount 3 -RestartInterval (New-TimeSpan -Minutes 1) -ExecutionTimeLimit ([TimeSpan]::Zero) -MultipleInstances IgnoreNew -StartWhenAvailable -AllowStartIfOnBatteries -DontStopIfGoingOnBatteries
        Register-ScheduledTask -TaskName $taskName -Action $taskAction -Trigger $trigger -Principal $principal -Settings $settings -Description 'Archiva un SavedVariables local; no modifica WoW ni importa SQL.' | Out-Null
        # Preserve the current collector. The runner returns success when its
        # lifetime lock is already owned, without starting a second watcher.
        Start-ScheduledTask -TaskName $taskName
        Wait-CaptureStarted | ConvertTo-Json -Depth 5
        Write-Output 'Autoarranque instalado y habilitado. Se conserva cualquier watcher activo; la tarea respeta su lock.'
    }
}
