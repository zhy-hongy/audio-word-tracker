"""One-click builder for a self-contained, zero-install, offline Windows portable bundle."""

from __future__ import annotations

import argparse
import os
import shutil
import sys
import urllib.request
import zipfile
from pathlib import Path

os.environ.setdefault("HF_ENDPOINT", "https://hf-mirror.com")
os.environ.setdefault("HF_HUB_DISABLE_SYMLINKS_WARNING", "1")

BASE_DIR = Path(__file__).resolve().parent
DIST_DIR = BASE_DIR / "dist"
CACHE_DIR = BASE_DIR / ".build_cache"
PORTABLE_NAME = "audio-word-tracker-portable"

SKIP_SITE_TOP_DIRS = {
    "pip",
    "setuptools",
    "pkg_resources",
    "wheel",
    "_distutils_hack",
    "__pycache__",
}


def _download_embed_python(py_ver: str) -> Path:
    CACHE_DIR.mkdir(parents=True, exist_ok=True)
    zip_name = f"python-{py_ver}-embed-amd64.zip"
    target = CACHE_DIR / zip_name
    if target.is_file() and target.stat().st_size > 5_000_000:
        print(f"[1/5] 使用已缓存的嵌入式 Python: {target.name}")
        return target

    urls = [
        f"https://registry.npmmirror.com/-/binary/python/{py_ver}/{zip_name}",
        f"https://mirrors.huaweicloud.com/python/{py_ver}/{zip_name}",
        f"https://www.python.org/ftp/python/{py_ver}/{zip_name}",
    ]

    last_err: Exception | None = None
    for url in urls:
        print(f"[1/5] 正在下载绿色嵌入式 Python ({url}) ...")
        try:
            req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
            with urllib.request.urlopen(req, timeout=60) as resp:
                data = resp.read()
            if len(data) < 5_000_000:
                raise RuntimeError(f"下载文件异常过小: {len(data)} bytes")
            target.write_bytes(data)
            print(f"      下载成功 ({len(data) / (1024 * 1024):.1f} MB)")
            return target
        except Exception as exc:
            last_err = exc
            print(f"      当前源失败 ({exc})，尝试下一个镜像...")

    raise RuntimeError(f"无法下载 {zip_name}: {last_err}")


def _copy_site_packages(src_site: Path, dst_site: Path) -> None:
    dst_site.mkdir(parents=True, exist_ok=True)
    for item in src_site.iterdir():
        name = item.name
        if name in SKIP_SITE_TOP_DIRS:
            continue
        if name.startswith(("pip-", "setuptools-", "wheel-")) and name.endswith(".dist-info"):
            continue
        if name.endswith((".pyc", ".pyo")):
            continue

        dst = dst_site / name
        if item.is_dir():
            shutil.copytree(
                item,
                dst,
                ignore=shutil.ignore_patterns("__pycache__", "*.pyc", "*.pyo"),
                dirs_exist_ok=True,
            )
        else:
            shutil.copy2(item, dst)


def _resolve_model_source(model_size: str) -> Path:
    # 1. Local models/ folder inside project
    for cand in (
        BASE_DIR / "models" / f"faster-whisper-{model_size}",
        BASE_DIR / "models" / model_size,
    ):
        if (cand / "model.bin").is_file() and (cand / "config.json").is_file():
            return cand

    # 2. Local HuggingFace cache (offline first, then online download if needed)
    from faster_whisper.utils import download_model

    try:
        cached = Path(download_model(model_size, local_files_only=True))
        if (cached / "model.bin").is_file():
            return cached
    except Exception:
        pass

    print(f"      本地缓存未找到模型 {model_size}，正在自动下载...")
    downloaded = Path(download_model(model_size))
    return downloaded


def _copy_model_files(src_dir: Path, dst_dir: Path) -> None:
    dst_dir.mkdir(parents=True, exist_ok=True)
    for item in src_dir.iterdir():
        if item.is_file():
            # follow_symlinks=True dereferences HF cache symlinks into real portable files
            shutil.copy2(item, dst_dir / item.name, follow_symlinks=True)


def _write_portable_readme(portable_dir: Path, models: list[str]) -> None:
    text = (
        "============================================================\r\n"
        "  声词追踪 · 中英混合 MP3 关键词识别与联动播放器（Windows 绿色便携版）\r\n"
        "============================================================\r\n\r\n"
        "【使用方式】\r\n"
        "1. 将整个文件夹解压到任意目录（支持中文路径或 U 盘，无需安装 Python）。\r\n"
        "2. 直接双击 start.bat 启动。\r\n"
        "3. 启动后会自动打开浏览器访问 http://127.0.0.1:8000。\r\n"
        "4. 上传 MP3 音频并输入中英文关键词即可离线解析、联动播放、实时计数和导出 CSV/JSON。\r\n\r\n"
        f"【已内置离线模型】{', '.join(models)}\r\n"
        "  - 使用上述内置模型可全程断网离线运行，无需下载任何文件。\r\n"
        "  - 如在有网环境下选择了其他未内置的更大模型（如 small/medium），会自动联网下载。\r\n\r\n"
        "【注意事项】\r\n"
        "- 请保持本目录内文件结构完整（不要删除 python-embed、models、backend、static 目录）。\r\n"
        "- 关闭黑色命令行窗口即可停止本地服务。\r\n"
    )
    (portable_dir / "便携版使用说明.txt").write_text(text, encoding="utf-8")


def _zip_directory(src_dir: Path, zip_path: Path) -> None:
    if zip_path.exists():
        zip_path.unlink()
    root_parent = src_dir.parent
    files = [p for p in src_dir.rglob("*") if p.is_file()]
    total = len(files)
    with zipfile.ZipFile(zip_path, "w", compression=zipfile.ZIP_DEFLATED, compresslevel=6) as zf:
        for idx, file_path in enumerate(files, 1):
            arcname = file_path.relative_to(root_parent)
            zf.write(file_path, arcname)
            if idx % 400 == 0 or idx == total:
                print(f"      压缩进度: {idx}/{total} 个文件...", flush=True)


def build_portable(models: list[str], make_zip: bool = True) -> Path:
    if sys.platform != "win32":
        raise RuntimeError("此脚本用于生成 Windows 绿色便携包，请在 Windows 上运行。")

    py_ver = f"{sys.version_info.major}.{sys.version_info.minor}.{sys.version_info.micro}"
    py_tag = f"{sys.version_info.major}{sys.version_info.minor}"

    venv_site = BASE_DIR / ".venv" / "Lib" / "site-packages"
    if not venv_site.is_dir():
        raise RuntimeError("未找到 .venv/Lib/site-packages，请先运行一次 start.bat 安装依赖。")

    embed_zip = _download_embed_python(py_ver)

    portable_dir = DIST_DIR / PORTABLE_NAME
    if portable_dir.exists():
        print("[清理] 删除旧的构建目录...")
        shutil.rmtree(portable_dir)
    portable_dir.mkdir(parents=True, exist_ok=True)

    # 2. Extract embedded Python & configure ._pth
    print("[2/5] 正在部署独立嵌入式 Python 运行时...")
    py_embed_dir = portable_dir / "python-embed"
    py_embed_dir.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(embed_zip, "r") as zf:
        zf.extractall(py_embed_dir)

    pth_file = py_embed_dir / f"python{py_tag}._pth"
    pth_content = "\r\n".join(
        [
            f"python{py_tag}.zip",
            ".",
            r"Lib\site-packages",
            "..",
            "import site",
            "",
        ]
    )
    pth_file.write_text(pth_content, encoding="ascii")

    # 3. Copy site-packages from .venv
    print("[3/5] 正在打包 Python 依赖库（免重下、免本机路径绑定）...")
    _copy_site_packages(venv_site, py_embed_dir / "Lib" / "site-packages")

    # 4. Copy application files & bundled Whisper models
    print("[4/5] 正在复制程序代码与离线 Whisper 模型...")
    for folder in ("backend", "static", "sample"):
        src = BASE_DIR / folder
        if src.is_dir():
            shutil.copytree(
                src,
                portable_dir / folder,
                ignore=shutil.ignore_patterns("__pycache__", "*.pyc", "*.pyo"),
            )

    for fname in ("run.py", "start.bat", "README.md", "requirements.txt"):
        src = BASE_DIR / fname
        if src.is_file():
            shutil.copy2(src, portable_dir / fname)

    models_out = portable_dir / "models"
    for m in models:
        src_model = _resolve_model_source(m)
        dst_model = models_out / f"faster-whisper-{m}"
        print(f"      打包离线模型: {m} ({src_model} -> models/{dst_model.name})")
        _copy_model_files(src_model, dst_model)

    _write_portable_readme(portable_dir, models)

    dir_mb = sum(p.stat().st_size for p in portable_dir.rglob("*") if p.is_file()) / (1024 * 1024)
    print(f"      便携目录构建完成: {portable_dir} ({dir_mb:.1f} MB)")

    if make_zip:
        zip_path = DIST_DIR / "audio-word-tracker-win64-portable.zip"
        print(f"[5/5] 正在生成便携压缩包: {zip_path.name} ...")
        _zip_directory(portable_dir, zip_path)
        zip_mb = zip_path.stat().st_size / (1024 * 1024)
        print(f"\n构建完成！\n  便携目录: {portable_dir}\n  发布压缩包: {zip_path} ({zip_mb:.1f} MB)")
        return zip_path

    print(f"\n构建完成！\n  便携目录: {portable_dir}")
    return portable_dir


def main() -> None:
    parser = argparse.ArgumentParser(description="构建 Windows 绿色免安装离线便携包")
    parser.add_argument(
        "--models",
        nargs="+",
        default=["base"],
        choices=["tiny", "base", "small", "medium", "large-v3-turbo"],
        help="要内置到便携包中的 Whisper 模型（默认: base）",
    )
    parser.add_argument(
        "--no-zip",
        action="store_true",
        help="仅生成文件夹，不压缩为 zip",
    )
    args = parser.parse_args()
    build_portable(models=args.models, make_zip=not args.no_zip)


if __name__ == "__main__":
    main()
