@echo off
setlocal EnableExtensions
REM ============================================================================
REM  CareerAI - one-time setup for Windows 10/11 (64-bit)
REM  Creates .venv in THIS folder, installs Python packages, downloads the pinned
REM  MiniLM model and the official O*NET 31.0 CSV files, and builds the index.
REM  Touches nothing outside this folder (except pip's and Hugging Face's caches).
REM  Options:  /rebuild-frontend   rebuild frontend\dist with Node.js (optional)
REM ============================================================================
cd /d "%~dp0"
title CareerAI setup
echo.
echo  CareerAI setup - folder: %CD%
echo  -------------------------------------------------------------------------

REM ---- 1. find Python 3.11 - 3.13 --------------------------------------------
set "PY="
for %%V in (3.13 3.12 3.11) do (
  if not defined PY (
    py -%%V -c "import sys" >nul 2>&1 && set "PY=py -%%V"
  )
)
if not defined PY (
  python -c "import sys; sys.exit(0 if (3,11)<=sys.version_info[:2]<=(3,13) else 1)" >nul 2>&1 && set "PY=python"
)
if not defined PY (
  echo  [ERROR] Python 3.11, 3.12 or 3.13 ^(64-bit^) was not found.
  echo          Install it from https://www.python.org/downloads/windows/ and tick "Add python.exe to PATH".
  goto :fail
)
echo  [1/8] Using Python: %PY%

REM ---- 2. virtual environment -------------------------------------------------
if not exist ".venv\Scripts\python.exe" (
  echo  [2/8] Creating virtual environment .venv ...
  %PY% -m venv .venv || goto :fail
) else (
  echo  [2/8] Virtual environment .venv already exists
)
set "VPY=%CD%\.venv\Scripts\python.exe"

REM ---- 3. Python packages ------------------------------------------------------
echo  [3/8] Installing Python packages ^(first run downloads about 1 GB^) ...
"%VPY%" -m pip install --upgrade pip >nul || goto :fail
"%VPY%" -m pip install torch==2.15.0 --index-url https://download.pytorch.org/whl/cpu || goto :fail
"%VPY%" -m pip install -r backend\requirements.txt || goto :fail
"%VPY%" -m pip install -r backend\requirements-dev.txt >nul 2>&1

REM ---- 4. configuration ----------------------------------------------------------
if not exist ".env" (
  copy /y ".env.example" ".env" >nul
  echo  [4/8] Created .env from .env.example
) else (
  echo  [4/8] Keeping existing .env
)

REM ---- 5. frontend -------------------------------------------------------------
if /i "%~1"=="/rebuild-frontend" goto :buildfront
if exist "frontend\dist\index.html" (
  echo  [5/8] Using the prebuilt frontend in frontend\dist
  goto :model
)
:buildfront
where npm >nul 2>&1
if errorlevel 1 (
  echo  [ERROR] frontend\dist is missing and Node.js/npm was not found. Install Node.js 20+ from https://nodejs.org/
  goto :fail
)
echo  [5/8] Building the frontend with npm ...
pushd frontend
call npm ci || (popd & goto :fail)
call npm run build || (popd & goto :fail)
popd

:model
REM ---- 6. model and O*NET data --------------------------------------------------
echo  [6/8] Downloading and verifying sentence-transformers/all-MiniLM-L6-v2 ...
"%VPY%" backend\scripts\download_model.py
if errorlevel 2 goto :fail
echo  [6/8] Downloading the official O*NET 31.0 database files ...
"%VPY%" backend\scripts\download_onet.py || goto :fail

REM ---- 7. indexes and ResumeAtlas cache ---------------------------------------
echo  [7/8] Building the pretrained O*NET occupation index ^(a few minutes on a laptop CPU^) ...
"%VPY%" backend\scripts\build_index.py || goto :fail
echo  [7/8] Building the 43-category ResumeAtlas affinity cache ...
"%VPY%" backend\scripts\build_resumeatlas_assets.py || goto :fail
REM ---- 8. self-check -----------------------------------------------------------
echo  [8/8] Running self-check ...
"%VPY%" backend\scripts\self_check.py || goto :fail

echo.
echo  -------------------------------------------------------------------------
echo  Setup complete. Start CareerAI with START_CAREERAI.bat
echo  -------------------------------------------------------------------------
pause
exit /b 0

:fail
echo.
echo  *** Setup did not finish. Read the message above; see docs\TROUBLESHOOTING.md ***
pause
exit /b 1
