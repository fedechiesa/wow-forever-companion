param([ValidateSet('Start','Status')][string]$Action = 'Start')
$ErrorActionPreference = 'Stop'
$repo = Split-Path -Parent $PSScriptRoot
$python = Join-Path $repo 'backend\.venv\Scripts\python.exe'
if (-not (Test-Path -LiteralPath $python)) { throw 'Falta el venv del backend. Ver README.' }
& $python -X utf8 -B (Join-Path $repo 'backend\scripts\run_advisor_local.py') $Action.ToLowerInvariant()
if ($LASTEXITCODE) { throw 'Advisor no disponible; revisar el mensaje y los logs privados.' }
