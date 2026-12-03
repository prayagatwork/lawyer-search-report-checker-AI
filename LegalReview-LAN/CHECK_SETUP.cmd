@echo off
cd /d "%~dp0"
if not exist "runtime\python\python.exe" (
  echo Run SETUP_WINDOWS.cmd first.
  pause
  exit /b 1
)
"runtime\python\python.exe" tools\diagnose.py --inference
pause
