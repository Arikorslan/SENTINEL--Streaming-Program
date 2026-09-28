# Sentinel local installer (Windows PowerShell 5.1+ / PowerShell 7).
# Stop Sentinel before installing/upgrading. No passwords are stored by this script.
[CmdletBinding()]
param(
    [ValidateSet('full','server','desktop')][string]$Profile = 'full',
    [string]$Python = '',
    [int]$Port = 0,
    [string]$DataDir = '',
    [string]$ServerUrl = '',
    [string]$Admin = 'admin',
    [switch]$InstallSystemDeps,
    [switch]$SkipSystemDeps,
    [switch]$SkipAdmin
)
$ErrorActionPreference = 'Stop'
$Root = $PSScriptRoot
if ($Port -ne 0 -and ($Port -lt 1024 -or $Port -gt 65535)) { throw 'Port must be 1024-65535.' }
if ($InstallSystemDeps -and $SkipSystemDeps) { throw 'Choose either InstallSystemDeps or SkipSystemDeps, not both.' }

function Run-Checked {
    param([string]$Exe, [string[]]$Arguments)
    & $Exe @Arguments
    if ($LASTEXITCODE -ne 0) { throw "Command failed (exit $LASTEXITCODE): $Exe. Read the error above; setup stopped." }
}
function Refresh-Path {
    $env:Path = [Environment]::GetEnvironmentVariable('Path','Machine') + ';' +
                [Environment]::GetEnvironmentVariable('Path','User') + ';' + $env:Path
    if ($env:LOCALAPPDATA) { $env:Path += ";$env:LOCALAPPDATA\Microsoft\WinGet\Links" }
}
function Find-Python {
    $Candidates = @()
    if ($Python) { $Candidates += [pscustomobject]@{File=$Python; Args=@()} }
    else {
        $Launcher = Get-Command py -ErrorAction SilentlyContinue
        if ($Launcher) {
            foreach ($v in @('-3.13','-3.12','-3.11')) {
                $Candidates += [pscustomobject]@{File=$Launcher.Source; Args=@($v)}
            }
        }
        foreach ($name in @('python','python3')) {
            $Command = Get-Command $name -ErrorAction SilentlyContinue
            if ($Command -and $Command.Source -notlike '*WindowsApps*') {
                $Candidates += [pscustomobject]@{File=$Command.Source; Args=@()}
            }
        }
        foreach ($v in @('313','312','311')) {
            $Known = Join-Path $env:LOCALAPPDATA "Programs\Python\Python$v\python.exe"
            if (Test-Path $Known) { $Candidates += [pscustomobject]@{File=$Known; Args=@()} }
        }
    }
    foreach ($Candidate in $Candidates) {
        try {
            $Arguments = @($Candidate.Args) + @('-c', "import sys,struct; ok=(3,11)<=sys.version_info[:2]<=(3,13) and struct.calcsize('P')==8; print(sys.executable) if ok else None; sys.exit(0 if ok else 2)")
            $Resolved = & $Candidate.File @Arguments 2>$null
            if ($LASTEXITCODE -eq 0 -and $Resolved) { return ([string]($Resolved | Select-Object -Last 1)).Trim() }
        } catch { }
    }
    return $null
}
function Approve-SystemInstall {
    param([string]$What)
    if ($SkipSystemDeps) { return $false }
    if ($InstallSystemDeps) { return $true }
    $Answer = Read-Host "Install $What using winget? This may prompt for permission [y/N]"
    return $Answer -match '^(y|yes)$'
}
function Install-WingetPackage {
    param([string]$Id, [switch]$UserScope)
    $Winget = Get-Command winget -ErrorAction SilentlyContinue
    if (-not $Winget) { throw 'winget is unavailable. Install Microsoft App Installer, or install Python/FFmpeg manually and rerun setup.' }
    $Arguments = @('install','--exact','--id',$Id,'--accept-source-agreements','--accept-package-agreements','--disable-interactivity')
    if ($UserScope) { $Arguments += @('--scope','user') }
    Run-Checked -Exe $Winget.Source -Arguments $Arguments
    Refresh-Path
}

Push-Location $Root
try {
    Write-Host 'Sentinel 0.1.5 - local setup' -ForegroundColor Cyan
    Write-Host 'Stop any running Sentinel backend/desktop before continuing.'
    $Executable = Find-Python
    if (-not $Executable) {
        if ($Python) { throw 'The specified Python is not a working 64-bit Python 3.11-3.13 interpreter.' }
        if (Approve-SystemInstall '64-bit Python 3.13') {
            Install-WingetPackage -Id 'Python.Python.3.13' -UserScope
            $Executable = Find-Python
        }
        if (-not $Executable) { throw 'Install 64-bit Python 3.11-3.13, then reopen the terminal and rerun setup. You can also pass -Python C:\path\python.exe.' }
    }
    if ($Profile -ne 'desktop' -and -not (Get-Command ffmpeg -ErrorAction SilentlyContinue)) {
        if (Approve-SystemInstall 'FFmpeg (Gyan.FFmpeg)') {
            Install-WingetPackage -Id 'Gyan.FFmpeg'
            if (-not (Get-Command ffmpeg -ErrorAction SilentlyContinue)) {
                Write-Warning 'FFmpeg was installed but is not yet on PATH. Reopen the terminal before recording.'
            }
        } else { Write-Warning 'FFmpeg skipped. Viewing can work; recording will remain unavailable until FFmpeg is installed.' }
    }
    $VenvPython = Join-Path $Root '.venv\Scripts\python.exe'
    if (-not (Test-Path $VenvPython)) {
        Run-Checked -Exe $Executable -Arguments @('-m','venv',(Join-Path $Root '.venv'))
    }
    Run-Checked -Exe $VenvPython -Arguments @('-c',"import sys,struct; assert (3,11)<=sys.version_info[:2]<=(3,13) and struct.calcsize('P')==8, 'Existing .venv uses unsupported Python. Rename .venv and rerun setup.'")
    Run-Checked -Exe $VenvPython -Arguments @('-m','pip','install','--upgrade','pip','setuptools','wheel')
    # Use portable pyproject definitions, not the Linux-only reference lock.
    $Spec = switch ($Profile) { 'full' {'.[desktop,ptz]'} 'server' {'.[ptz]'} 'desktop' {'.[desktop]'} }
    Run-Checked -Exe $VenvPython -Arguments @('-m','pip','install','--prefer-binary','-e',$Spec)
    $Arguments = @('scripts/manage.py','init','--profile',$Profile,'--admin',$Admin)
    if ($Port -ne 0) { $Arguments += @('--port',"$Port") }
    if ($DataDir) { $Arguments += @('--data-dir',$DataDir) }
    if ($ServerUrl) { $Arguments += @('--server-url',$ServerUrl) }
    if ($SkipAdmin) { $Arguments += '--skip-admin' }
    Run-Checked -Exe $VenvPython -Arguments $Arguments
    Run-Checked -Exe $VenvPython -Arguments @('scripts/manage.py','doctor')
    Write-Host ''
    Write-Host 'Setup complete.' -ForegroundColor Green
    if ($Profile -ne 'desktop') { Write-Host '1. Double-click start-server.bat (keep its window open).' }
    if ($Profile -ne 'server') { Write-Host '2. Double-click start-desktop.bat and use your admin login.' }
    Write-Host 'For the browser, use the Backend URL printed above. Default: http://127.0.0.1:8000'
    Write-Host 'These launchers are LOCAL only. See docs/DEPLOYMENT.md for VPN + HTTPS remote access.'
} catch {
    Write-Host "SETUP FAILED: $($_.Exception.Message)" -ForegroundColor Red
    Write-Host 'Do not run package-internal .py files directly. Rerun setup after resolving the error.'
    exit 1
} finally { Pop-Location }
