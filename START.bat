@echo off
setlocal EnableExtensions
cd /d "%~dp0"

title Ramzarz AI 0.3.5 - XGBoost + Chronos-2
if not exist "logs" mkdir "logs"

echo ============================================================
echo   Ramzarz AI 0.3.5 - Dual AI Setup and Launch
echo ============================================================
echo.

where py.exe >nul 2>nul
if %ERRORLEVEL% EQU 0 (
    set "PY=py.exe"
    goto :python_found
)
where python.exe >nul 2>nul
if %ERRORLEVEL% EQU 0 (
    set "PY=python.exe"
    goto :python_found
)

echo [ERROR] Python was not found.
echo Install Python 3.11 or 3.12 and enable Add Python to PATH.
pause
exit /b 1

:python_found
if not exist ".venv\Scripts\python.exe" (
    echo [1/4] Creating virtual environment...
    "%PY%" -m venv ".venv"
    if ERRORLEVEL 1 goto :fail
) else (
    echo [1/4] Virtual environment already exists.
)

 echo [2/4] Updating pip...
".venv\Scripts\python.exe" -m pip install --upgrade pip
if ERRORLEVEL 1 goto :fail

 echo [3/4] Checking NVIDIA CUDA PyTorch...
".venv\Scripts\python.exe" -c "import torch,sys; sys.exit(0 if torch.cuda.is_available() else 1)" >nul 2>nul
if ERRORLEVEL 1 (
    echo Installing CUDA-enabled PyTorch for NVIDIA GPU...
    ".venv\Scripts\python.exe" -m pip install --upgrade torch==2.7.1 --index-url https://download.pytorch.org/whl/cu118
    if ERRORLEVEL 1 (
        echo CUDA PyTorch install failed. Installing CPU fallback...
        ".venv\Scripts\python.exe" -m pip install --upgrade torch==2.7.1 --index-url https://download.pytorch.org/whl/cpu
        if ERRORLEVEL 1 goto :fail
    )
) else (
    echo [OK] CUDA-enabled PyTorch is already available.
)

 echo [4/4] Installing/updating application dependencies...
".venv\Scripts\python.exe" -m pip install -r "requirements.txt"
if ERRORLEVEL 1 goto :fail

echo.
echo Launching application...
echo On first launch Chronos-2 will download once into models\chronos-2.
echo Later launches use the local Chronos model and do not download it again.
echo XGBoost is installed as a Python package and does not download model weights.
echo.
".venv\Scripts\python.exe" -X faulthandler -m app.main 1>>"logs\console.log" 2>&1
set "APP_EXIT=%ERRORLEVEL%"
if NOT "%APP_EXIT%"=="0" (
    echo [ERROR] Application exited with code %APP_EXIT%.
    echo Check the logs folder.
    pause
    exit /b %APP_EXIT%
)
exit /b 0

:fail
echo.
echo [ERROR] Setup failed. Check the output above.
pause
exit /b 1
