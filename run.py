"""Cross-platform launcher for Audio Word Tracker web player."""

from __future__ import annotations

import json
import os
import socket
import sys
import threading
import time
import urllib.request
import webbrowser

os.environ.setdefault("HF_ENDPOINT", "https://hf-mirror.com")
os.environ.setdefault("HF_HUB_DISABLE_SYMLINKS_WARNING", "1")


def _is_our_server(host: str, port: int) -> bool:
    try:
        with urllib.request.urlopen(f"http://{host}:{port}/api/health", timeout=1.5) as resp:
            data = json.loads(resp.read().decode("utf-8"))
            return data.get("status") == "ok" and "models" in data
    except Exception:
        return False


def _is_port_free(host: str, port: int) -> bool:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        s.settimeout(0.5)
        return s.connect_ex((host, port)) != 0


def _pick_port(host: str, preferred: int = 8000) -> tuple[int, bool]:
    """Return (port, already_running)."""
    if not _is_port_free(host, preferred):
        if _is_our_server(host, preferred):
            return preferred, True
        for p in range(preferred + 1, preferred + 20):
            if _is_port_free(host, p):
                return p, False
    return preferred, False


def _open_browser_when_ready(url: str) -> None:
    health_url = f"{url}/api/health"
    for _ in range(40):
        time.sleep(0.35)
        try:
            with urllib.request.urlopen(health_url, timeout=1.0) as resp:
                if resp.status == 200:
                    webbrowser.open(url)
                    return
        except Exception:
            continue


def _detect_local_models() -> list[str]:
    from pathlib import Path

    models_dir = Path(__file__).resolve().parent / "models"
    if not models_dir.exists():
        return []
    found: list[str] = []
    for name in ("tiny", "base", "small", "medium", "large-v3-turbo"):
        for cand in (models_dir / f"faster-whisper-{name}", models_dir / name):
            if (cand / "model.bin").is_file() and (cand / "config.json").is_file():
                found.append(name)
                break
    return found


def main() -> None:
    from pathlib import Path

    host = os.environ.get("HOST", "127.0.0.1")
    preferred_port = int(os.environ.get("PORT", "8000"))

    port, already_running = _pick_port(host, preferred_port)
    url = f"http://{host}:{port}"
    is_portable = (Path(__file__).resolve().parent / "python-embed" / "python.exe").is_file()
    local_models = _detect_local_models()

    print("====================================================")
    print("  声词追踪 · 中英混合 MP3 关键词识别与联动播放器")
    if is_portable:
        print("  运行模式: 绿色便携版（免安装）")
    if local_models:
        print(f"  内置离线模型: {', '.join(local_models)}")
    print(f"  访问地址: {url}")
    print("====================================================")

    if already_running:
        print(f"[提示] 服务已在 {url} 运行中，正在为您打开浏览器...")
        webbrowser.open(url)
        print("按 Ctrl+C 或直接关闭此窗口即可。")
        return

    if port != preferred_port:
        print(f"[提示] 端口 {preferred_port} 已被占用，自动切换至端口 {port}")

    if os.environ.get("NO_BROWSER") != "1":
        threading.Thread(target=_open_browser_when_ready, args=(url,), daemon=True).start()

    import uvicorn

    uvicorn.run("backend.main:app", host=host, port=port, log_level="info")


if __name__ == "__main__":
    try:
        main()
    except KeyboardInterrupt:
        print("\n服务已停止。")
    except Exception as exc:
        print(f"\n[启动失败] {type(exc).__name__}: {exc}", file=sys.stderr)
        sys.exit(1)
