@echo off
cd /d "%~dp0" || exit /b 1
if not exist ".venv\Scripts\python.exe" (
  echo Please complete the installation in README.md first.
  pause
  exit /b 1
)
".venv\Scripts\python.exe" -X utf8 bridge.py
if errorlevel 1 pause
