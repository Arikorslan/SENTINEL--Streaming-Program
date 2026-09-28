# Optional, explicit owner action. Starts at this user's next sign-in, not now.
[CmdletBinding(SupportsShouldProcess=$true)]
param([Parameter(Mandatory=$true)][string]$Config,
      [string]$TaskName='Sentinel Webcam Agent')
$ErrorActionPreference = 'Stop'
$Root = Split-Path $PSScriptRoot -Parent
$Python = (Resolve-Path (Join-Path $Root '.venv\Scripts\python.exe')).Path
$Run = (Resolve-Path (Join-Path $Root 'run.py')).Path
$Config = (Resolve-Path $Config).Path
& $Python $Run --config $Config --check-config
if ($LASTEXITCODE -ne 0) { throw 'Configuration/token validation failed' }
$User = [System.Security.Principal.WindowsIdentity]::GetCurrent().Name
$Action = New-ScheduledTaskAction -Execute $Python -Argument ('"'+$Run+'" --config "'+$Config+'"') -WorkingDirectory $Root
$Trigger = New-ScheduledTaskTrigger -AtLogOn -User $User
$Principal = New-ScheduledTaskPrincipal -UserId $User -LogonType Interactive -RunLevel Limited
$Settings = New-ScheduledTaskSettingsSet -ExecutionTimeLimit ([TimeSpan]::Zero) -MultipleInstances IgnoreNew -AllowStartIfOnBatteries -DontStopIfGoingOnBatteries
if ($PSCmdlet.ShouldProcess($TaskName,'Install an owner-visible automatic webcam capture task at sign-in')) {
  Register-ScheduledTask -TaskName $TaskName -Action $Action -Trigger $Trigger -Principal $Principal -Settings $Settings -Description 'Authorized Sentinel webcam agent. Automatically captures the first available configured webcam and sends frames to the configured backend. Disable this task to stop automatic capture.'
  Write-Host 'Registered for next sign-in. It has NOT been started now. Use Task Scheduler to inspect, start, stop, or disable it.'
}
