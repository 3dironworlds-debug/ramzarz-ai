@echo off
setlocal EnableExtensions
cd /d "%~dp0"
if not exist ".venv\Scripts\python.exe" (
    echo [ERROR] Virtual environment not found. Run START.bat first.
    pause
    exit /b 1
)
".venv\Scripts\python.exe" -m app.diagnostics
pause
