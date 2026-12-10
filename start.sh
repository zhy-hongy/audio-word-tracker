#!/usr/bin/env bash
set -e

cd "$(dirname "$0")"

export HF_ENDPOINT="${HF_ENDPOINT:-https://hf-mirror.com}"

if [ ! -x ".venv/bin/python" ]; then
  echo "[1/2] Creating Python virtual environment..."
  python3 -m venv .venv
  echo "[2/2] Installing dependencies..."
  .venv/bin/python -m pip install -r requirements.txt
fi

exec .venv/bin/python run.py
