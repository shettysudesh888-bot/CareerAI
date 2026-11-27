@echo off
setlocal EnableExtensions
REM Stop the CareerAI server started from THIS folder. Only the process recorded in run\careerai.pid
REM is stopped, after checking its command line. Other programs are never touched.
cd /d "%~dp0"
set "VPY=%CD%\.venv\Scripts\python.exe"
if not exist "%VPY%" (
  echo  CareerAI is not set up in this folder.
  exit /b 0
)
"%VPY%" backend\scripts\stop_server.py
timeout /t 3 >nul
