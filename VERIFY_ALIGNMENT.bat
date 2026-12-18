@echo off
setlocal EnableExtensions
cd /d "%~dp0"

if not exist ".venv\Scripts\python.exe" (
    echo [ERROR] Virtual environment not found. Run START.bat first.
    pause
    exit /b 1
)

".venv\Scripts\python.exe" -m app.verify_alignment
if ERRORLEVEL 1 (
    echo.
    echo [ERROR] Alignment verification failed.
    pause
    exit /b 1
)

echo.
echo [PASS] Time alignment verification completed.
pause
