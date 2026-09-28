@echo off
setlocal
cd /d "%~dp0"
if not exist "%~dp0.venv\Scripts\python.exe" (
  echo Please run setup.bat first.
  pause
  exit /b 1
)
"%~dp0.venv\Scripts\python.exe" "%~dp0scripts\manage.py" desktop %*
set "RESULT=%ERRORLEVEL%"
if not "%RESULT%"=="0" (
  echo Command failed. Please copy the error above.
  pause
)
exit /b %RESULT%
