@echo off
rem Sets up Skyfall in .\.venv inside this folder. No admin, no system changes.
rem Needs Python 3.11+ installed "for me only" (python.org installer, untick "for all users"),
rem or the per-user Microsoft Store Python.
setlocal
cd /d "%~dp0"
set "__COMPAT_LAYER=RunAsInvoker"
where py >nul 2>&1 && (set "PY=py -3") || (set "PY=python")
%PY% -c "import sys; assert sys.version_info >= (3,11)" 2>nul || (
  echo Python 3.11 or newer was not found. Install it per-user from python.org, then run this again.
  pause & exit /b 1
)
if not exist .venv %PY% -m venv .venv || (echo Could not create .venv & pause & exit /b 1)
.venv\Scripts\python -m pip install --upgrade pip
.venv\Scripts\python -m pip install -r requirements.txt || (echo pip install failed & pause & exit /b 1)
echo.
set /p WH="Also install local Whisper speech recognition (about 200 MB)? [y/N] "
if /i "%WH%"=="y" .venv\Scripts\python -m pip install -r requirements-whisper.txt
echo.
echo Done. Start Skyfall with:  .venv\Scripts\pythonw run_skyfall.py
pause
