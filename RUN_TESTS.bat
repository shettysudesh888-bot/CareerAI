@echo off
setlocal EnableExtensions
REM Run CareerAI's automated tests (backend with pytest; frontend with vitest if Node.js is installed).
cd /d "%~dp0"
set "VPY=%CD%\.venv\Scripts\python.exe"
if not exist "%VPY%" (
  echo  Run SETUP_WINDOWS.bat first.
  pause
  exit /b 1
)
pushd backend
"%VPY%" -m pytest -q
set "RC=%ERRORLEVEL%"
popd
where npm >nul 2>&1
if not errorlevel 1 (
  if exist "frontend\node_modules" (
    pushd frontend
    call npx vitest run
    popd
  ) else (
    echo  Frontend tests skipped: run "npm ci" in the frontend folder first.
  )
)
pause
exit /b %RC%
