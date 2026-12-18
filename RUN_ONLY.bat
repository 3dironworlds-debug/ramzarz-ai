@echo off
setlocal EnableExtensions
cd /d "%~dp0"
if not exist "logs" mkdir "logs"
if not exist ".venv\Scripts\python.exe" (
    echo [ERROR] Virtual environment not found. Run START.bat first.
    pause
    exit /b 1
)
".venv\Scripts\python.exe" -c "import chronos,torch" >nul 2>nul
if ERRORLEVEL 1 (
    echo [ERROR] AI dependencies are not installed yet.
    echo Run START.bat once to install Chronos and CUDA PyTorch.
    pause
    exit /b 1
)
echo Launching Ramzarz AI...
".venv\Scripts\python.exe" -X faulthandler -m app.main 1>>"logs\console.log" 2>&1
set "APP_EXIT=%ERRORLEVEL%"
if NOT "%APP_EXIT%"=="0" (
    echo [ERROR] Application exited with code %APP_EXIT%.
    echo Check the logs folder.
    pause
)
exit /b %APP_EXIT%
