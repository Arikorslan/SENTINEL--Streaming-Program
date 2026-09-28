@echo off
setlocal
cd /d "%~dp0"
echo Sentinel setup - review setup.ps1 before running it.
echo This uses a process-only execution-policy override, not a machine-wide policy change.
powershell.exe -NoProfile -ExecutionPolicy Bypass -File "%~dp0setup.ps1" %*
set "RESULT=%ERRORLEVEL%"
echo.
if not "%RESULT%"=="0" echo Setup failed. Please copy the error above.
pause
exit /b %RESULT%
