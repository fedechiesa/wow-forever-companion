param([int]$ApiPort = 8001, [int]$WebPort = 5179)
$ErrorActionPreference = 'Stop'
$repo = Split-Path -Parent $PSScriptRoot
$python = Join-Path $repo 'backend\.venv\Scripts\python.exe'
$base = "http://127.0.0.1:$ApiPort"
try { $health = Invoke-RestMethod "$base/health" -TimeoutSec 2 } catch { $health = $null }
if ($health -and $health.mode -ne 'local_capture_read_only') { throw 'Puerto ocupado por otra API. Elegir ApiPort.' }
if (-not $health) {
    if (Get-NetTCPConnection -State Listen -LocalPort $ApiPort -ErrorAction SilentlyContinue) { throw 'Puerto API ocupado' }
    $arguments = '-X utf8 -B -m uvicorn app.capture_main:app --app-dir "' + (Join-Path $repo 'backend') + '" --host 127.0.0.1 --port ' + $ApiPort
    $oldOrigin = $env:CAPTURE_FRONTEND_ORIGIN
    try {
        $env:CAPTURE_FRONTEND_ORIGIN = "http://127.0.0.1:$WebPort"
        Start-Process -FilePath $python -ArgumentList $arguments -WorkingDirectory $repo -WindowStyle Hidden | Out-Null
    } finally { $env:CAPTURE_FRONTEND_ORIGIN = $oldOrigin }
}
if (-not (Get-NetTCPConnection -State Listen -LocalPort $WebPort -ErrorAction SilentlyContinue)) {
    $node = (Get-Command node.exe).Source
    $vite = Join-Path $repo 'frontend\node_modules\vite\bin\vite.js'
    $oldApi = $env:VITE_API_BASE_URL
    try {
        $env:VITE_API_BASE_URL = $base
        Start-Process -FilePath $node -ArgumentList ('"' + $vite + '" --host 127.0.0.1 --port ' + $WebPort + ' --strictPort') -WorkingDirectory (Join-Path $repo 'frontend') -WindowStyle Hidden | Out-Null
    } finally { $env:VITE_API_BASE_URL = $oldApi }
}
Write-Output "Dashboard: http://127.0.0.1:$WebPort/#evidence"
Write-Output 'Sólo lectura del archivo local. No conecta a PostgreSQL. Capture.ps1 funciona por separado.'
