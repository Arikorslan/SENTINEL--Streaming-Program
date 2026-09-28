param([string]$Config)
$ErrorActionPreference = 'Stop'
$Root = Split-Path $PSScriptRoot -Parent
if (-not $Config) { $Config = Join-Path $Root 'config.json' }
& (Join-Path $Root '.venv\Scripts\python.exe') (Join-Path $Root 'run.py') --config $Config
exit $LASTEXITCODE
