@echo off
setlocal
chcp 65001 >nul
set "PYTHONUTF8=1"
cd /d "%~dp0"
if not defined HF_ENDPOINT set "HF_ENDPOINT=https://hf-mirror.com"

if exist "python-embed\python.exe" (
    set "PY_EXE=python-embed\python.exe"
    goto :launch
)

if not exist ".venv\Scripts\python.exe" (
    echo [1/2] Creating Python virtual environment...
    python -m venv .venv
    if errorlevel 1 (
        echo [ERROR] Python not found. Please install Python 3.10 - 3.12 with PATH enabled.
        pause
        exit /b 1
    )
    echo [2/2] Installing dependencies from requirements.txt...
    ".venv\Scripts\python.exe" -m pip install -r requirements.txt
    if errorlevel 1 (
        echo [ERROR] Failed to install dependencies. Check your network and retry.
        pause
        exit /b 1
    )
)
set "PY_EXE=.venv\Scripts\python.exe"

:launch
"%PY_EXE%" run.py
if errorlevel 1 (
    echo.
    echo [ERROR] Server exited unexpectedly.
)
pause
