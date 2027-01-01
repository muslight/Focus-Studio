@echo off
cd /d "%~dp0"
"%~dp0runtime\python.exe" -B "%~dp0install-dependencies.py"
if errorlevel 1 (
  echo Installation failed. See install-dependencies.log and retry.
  pause
  exit /b 1
)
echo Dependencies installed.