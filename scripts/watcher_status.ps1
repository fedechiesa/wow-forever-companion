param([string]$Config = (Join-Path $env:LOCALAPPDATA 'WoWForeverCompanion\capture-config.json'))
& (Join-Path $PSScriptRoot 'Capture.ps1') -Action Status -Config $Config
