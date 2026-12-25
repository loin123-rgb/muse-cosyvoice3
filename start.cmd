@echo off
cd /d "%~dp0" || exit /b 1
if not exist ".studio\Scripts\python.exe" (
  echo Please complete the installation in README.md first.
  pause
  exit /b 1
)
".studio\Scripts\python.exe" -X utf8 bridge.py
if errorlevel 1 pause
