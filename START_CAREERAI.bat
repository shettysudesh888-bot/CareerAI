@echo off
setlocal EnableExtensions
REM Start CareerAI in its own window and open the browser. Stop it with STOP_CAREERAI.bat.
cd /d "%~dp0"
set "VPY=%CD%\.venv\Scripts\python.exe"
if not exist "%VPY%" (
  echo  CareerAI is not set up yet. Run SETUP_WINDOWS.bat first.
  pause
  exit /b 1
)
if not exist "data\index\catalog.json" (
  echo  The O*NET index has not been built. Run SETUP_WINDOWS.bat first.
  pause
  exit /b 1
)
start "CareerAI server" /min "%VPY%" backend\scripts\run_server.py
"%VPY%" backend\scripts\wait_and_open.py
if errorlevel 2 pause
exit /b 0
