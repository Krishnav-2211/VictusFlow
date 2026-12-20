@echo off
setlocal
cd /d "%~dp0"
echo === VictusFlow setup ===

where node >nul 2>nul
if errorlevel 1 (
  echo [ERROR] Node.js was not found. Install the LTS version from https://nodejs.org and run this again.
  pause
  exit /b 1
)

set "PY="
where py >nul 2>nul
if not errorlevel 1 set "PY=py -3"
if not defined PY (
  where python >nul 2>nul
  if not errorlevel 1 set "PY=python"
)
if not defined PY (
  echo [ERROR] Python was not found. Install Python 3.10 or newer from https://www.python.org and run this again.
  pause
  exit /b 1
)

if not exist ".venv\Scripts\python.exe" (
  echo Creating Python environment...
  %PY% -m venv .venv
  if errorlevel 1 goto :fail
)

echo Installing Python packages...
".venv\Scripts\python.exe" -m pip install --upgrade pip
".venv\Scripts\python.exe" -m pip install -r requirements.txt
if errorlevel 1 goto :fail

echo Installing app packages (this downloads Electron, about 100 MB)...
call npm install
if errorlevel 1 goto :fail

echo.
echo Setup complete. Start VictusFlow with start.bat
echo On first launch it looks for Whisper automatically. If it cannot find it, open Settings.
pause
exit /b 0

:fail
echo.
echo [ERROR] Setup failed. Read the messages above.
pause
exit /b 1
