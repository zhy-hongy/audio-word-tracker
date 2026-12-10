@echo off
chcp 65001 >nul
cd /d "%~dp0"

if not defined HF_ENDPOINT set HF_ENDPOINT=https://hf-mirror.com

if not exist ".venv\Scripts\python.exe" (
    echo [1/2] 首次运行：正在创建 Python 虚拟环境...
    python -m venv .venv
    if errorlevel 1 (
        echo [错误] 未检测到 Python，请先安装 Python 3.10 ~ 3.12 并勾选 Add Python to PATH。
        pause
        exit /b 1
    )
    echo [2/2] 正在安装项目依赖（首次安装约需几分钟）...
    ".venv\Scripts\python.exe" -m pip install -r requirements.txt
    if errorlevel 1 (
        echo [错误] 依赖安装失败，请检查网络连接后重试。
        pause
        exit /b 1
    )
)

echo ====================================================
echo   声词追踪 · 中英混合 MP3 关键词识别与联动播放器
echo   启动后请访问: http://127.0.0.1:8000
echo ====================================================
".venv\Scripts\python.exe" -m uvicorn backend.main:app --host 127.0.0.1 --port 8000
pause
