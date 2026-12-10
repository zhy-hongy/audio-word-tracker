# 声词追踪 · 中英混合 MP3 关键词识别与联动播放器

基于 `FastAPI` + `faster-whisper` 的本地离线网页播放器：先提取中英混合音频的词级时间戳，再在播放过程中实时触发关键词识别、动态累加次数并记录命中时间与上下文，支持一键导出 CSV / JSON。

## 主要功能

- **中英混合词级识别**：使用 `faster-whisper`（内置 PyAV 解码，无需额外安装系统 FFmpeg），支持自动检测中英混合语境、热词增强、静音过滤（VAD）及繁转简统一。
- **改词即刻生效**：MP3 只需解析一次；解析完成后，随时增删改中英文目标单词或词组（如 `AI`、`Whisper`、`音频`、`AI模型`、`machine learning`），毫秒级即时重新匹配。
- **播放联动识别与记录**：
  - 交互式波形图上直观标出每个关键词的时间点与色标，点击即可精准跳转。
  - 播放经过目标词时，实时弹出命中提示、波纹脉冲、字幕词高亮、可选提示音。
  - 实时递增「播放已识别次数」与各词计数，并动态记录「音频时间点」「记录时刻」「第几次」和上下文。
  - 支持两种计数策略：**播放累加（重播也记录）** 与 **按位置去重**。
  - 后台切标签页播放时依然持续记录，不漏词。
- **数据导出**：一键导出 UTF-8 BOM CSV（Excel 直接打开无乱码）或 JSON 完整报告。

## 环境要求

- **Python 3.10 ~ 3.12**（推荐 3.12）
- 无需额外安装 FFmpeg（依赖中的 `av` 已内置音视频解码库）
- 首次解析时会自动下载所选 Whisper 模型（如 `base` 约 145MB）并缓存在本机，后续可完全离线使用

## 克隆后快速启动

### Windows（一键自动安装并启动）
直接双击 [`start.bat`](start.bat)。首次运行会自动创建 `.venv` 并安装 `requirements.txt` 中的依赖，完成后自动启动服务。

### macOS / Linux（一键自动安装并启动）
```bash
chmod +x start.sh
./start.sh
```

### 手动安装启动
```bash
python -m venv .venv
# Windows: .venv\Scripts\activate
# macOS/Linux: source .venv/bin/activate
pip install -r requirements.txt
uvicorn backend.main:app --host 127.0.0.1 --port 8000
```

启动后在浏览器打开 `http://127.0.0.1:8000`。

> 提示：国内环境默认已通过启动脚本配置 `HF_ENDPOINT=https://hf-mirror.com` 加速模型下载；如果在海外网络环境，可将其设为 `https://huggingface.co` 或取消该环境变量。

## 生成 Windows 绿色免安装离线便携包

如果希望把程序拷到其他 **没有安装 Python 且无外网** 的 Windows 电脑上解压双击即用：

1. 直接双击 [`build_portable.bat`](build_portable.bat)（或在终端执行 `.\.venv\Scripts\python.exe build_portable.py`，也可指定多个模型如 `--models base small`）。
2. 脚本会自动下载官方绿色嵌入式 Python、打包全部依赖及本地 Whisper 离线模型到 `dist/audio-word-tracker-portable/`，并生成 `dist/audio-word-tracker-win64-portable.zip`。
3. 将该压缩包上传到 **GitHub Releases** 或直接拷贝给其他 Windows 电脑，解压后双击 `start.bat` 即可完全离线运行。

## 快捷键

- `Space`：播放 / 暂停
- `←` / `→`：后退 / 前进 5 秒
- `[` / `]`：跳到上一个 / 下一个命中单词
