@echo off
setlocal
chcp 65001 >nul
set "PYTHONUTF8=1"
cd /d "%~dp0"
if not defined HF_ENDPOINT set "HF_ENDPOINT=https://hf-mirror.com"

if not exist ".venv\Scripts\python.exe" (
    echo [ERROR] .venv not found. Please run start.bat once first to install dependencies.
    pause
    exit /b 1
)

".venv\Scripts\python.exe" build_portable.py %*
if errorlevel 1 (
    echo.
    echo [ERROR] Portable build failed.
)
pause
