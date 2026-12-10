#!/usr/bin/env bash
set -e

cd "$(dirname "$0")"

export HF_ENDPOINT="${HF_ENDPOINT:-https://hf-mirror.com}"

if [ ! -x ".venv/bin/python" ]; then
  echo "[1/2] 首次运行：正在创建 Python 虚拟环境..."
  python3 -m venv .venv
  echo "[2/2] 正在安装项目依赖（首次安装约需几分钟）..."
  .venv/bin/python -m pip install -r requirements.txt
fi

echo "===================================================="
echo "  声词追踪 · 中英混合 MP3 关键词识别与联动播放器"
echo "  启动后请访问: http://127.0.0.1:8000"
echo "===================================================="
exec .venv/bin/python -m uvicorn backend.main:app --host 127.0.0.1 --port 8000
