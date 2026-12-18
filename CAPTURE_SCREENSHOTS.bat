@echo off
setlocal
cd /d "%~dp0"
if exist ".venv\Scripts\python.exe" (
  ".venv\Scripts\python.exe" -m app.capture_screenshots
) else (
  python -m app.capture_screenshots
)
if errorlevel 1 (
  echo Screenshot capture failed. Install the UI dependencies first.
  exit /b 1
)
