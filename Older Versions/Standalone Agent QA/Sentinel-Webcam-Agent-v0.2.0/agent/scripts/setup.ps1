# Installs dependencies only; does not start capture or install a startup task.
$ErrorActionPreference = 'Stop'
$Root = Split-Path $PSScriptRoot -Parent
py -3 -m venv (Join-Path $Root '.venv')
if ($LASTEXITCODE -ne 0) { throw 'Python 3.11+ with venv is required.' }
$Python = Join-Path $Root '.venv\Scripts\python.exe'
& $Python -m pip install --upgrade pip
if ($LASTEXITCODE -ne 0) { throw 'pip upgrade failed' }
& $Python -m pip install -r (Join-Path $Root 'requirements.txt')
if ($LASTEXITCODE -ne 0) { throw 'Dependency installation failed' }
Write-Host 'Installed. Configure JSON/INI and a private device.token before running.'
