"""FastAPI web server for mixed EN/ZH MP3 word recognition and synced playback."""

from __future__ import annotations

import mimetypes
import re
from pathlib import Path
from typing import Any

from fastapi import FastAPI, File, Form, HTTPException, UploadFile
from fastapi.responses import FileResponse, HTMLResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

from .asr_service import ALLOWED_MODELS, ASRManager
from .matcher import match_keywords_in_segments

BASE_DIR = Path(__file__).resolve().parent.parent
STATIC_DIR = BASE_DIR / "static"
DATA_DIR = BASE_DIR / "data"
MODELS_DIR = BASE_DIR / "models"
SAMPLE_DIR = BASE_DIR / "sample"

app = FastAPI(title="声词追踪 · 中英混合音频关键词识别播放器", version="1.0.0")
asr_manager = ASRManager(DATA_DIR, models_dir=MODELS_DIR)

STATIC_DIR.mkdir(parents=True, exist_ok=True)
app.mount("/static", StaticFiles(directory=str(STATIC_DIR)), name="static")


def _parse_keywords(raw: str) -> list[str]:
    if not raw or not raw.strip():
        return []
    parts = re.split(r"[,，;\n\r|]+", raw)
    return [p.strip() for p in parts if p.strip()]


class MatchRequest(BaseModel):
    keywords: list[str] = Field(default_factory=list)
    case_sensitive: bool = False
    whole_word_english: bool = True
    normalize_zh: bool = True


class SampleAnalyzeRequest(BaseModel):
    keywords: str = "AI, Whisper, 音频, 模型"
    model_size: str = "base"
    language: str = "auto"
    use_hotwords: bool = False
    vad_filter: bool = True
    to_simplified: bool = True


@app.get("/", response_class=HTMLResponse)
def index() -> FileResponse:
    index_path = STATIC_DIR / "index.html"
    if not index_path.exists():
        raise HTTPException(status_code=404, detail="Frontend index.html not found")
    return FileResponse(str(index_path))


@app.get("/api/health")
def health() -> dict[str, Any]:
    sample_mp3 = SAMPLE_DIR / "demo_mixed_en_zh.mp3"
    return {
        "status": "ok",
        "models": list(ALLOWED_MODELS),
        "local_models": asr_manager.list_local_models(),
        "portable_mode": (BASE_DIR / "python-embed").exists(),
        "has_sample": sample_mp3.exists(),
        "sample_name": sample_mp3.name if sample_mp3.exists() else "",
    }


@app.get("/api/jobs")
def list_jobs() -> dict[str, Any]:
    return {"jobs": asr_manager.list_jobs()}


@app.post("/api/analyze")
async def analyze_audio(
    file: UploadFile = File(...),
    keywords: str = Form(""),
    model_size: str = Form("base"),
    language: str = Form("auto"),
    use_hotwords: bool = Form(False),
    vad_filter: bool = Form(True),
    to_simplified: bool = Form(True),
) -> dict[str, Any]:
    if not file.filename:
        raise HTTPException(status_code=400, detail="请先选择音频文件")

    content = await file.read()
    if not content:
        raise HTTPException(status_code=400, detail="上传的音频文件为空")

    job = asr_manager.create_and_start_job(
        filename=file.filename,
        audio_bytes=content,
        model_size=model_size,
        language=language,
        keywords=_parse_keywords(keywords),
        use_hotwords=use_hotwords,
        vad_filter=vad_filter,
        to_simplified=to_simplified,
    )
    return job.to_status_dict()


@app.post("/api/analyze-sample")
def analyze_sample(req: SampleAnalyzeRequest) -> dict[str, Any]:
    sample_mp3 = SAMPLE_DIR / "demo_mixed_en_zh.mp3"
    if not sample_mp3.exists():
        raise HTTPException(status_code=404, detail="内置演示音频不存在")

    job = asr_manager.create_and_start_job(
        filename=sample_mp3.name,
        audio_bytes=sample_mp3.read_bytes(),
        model_size=req.model_size,
        language=req.language,
        keywords=_parse_keywords(req.keywords),
        use_hotwords=req.use_hotwords,
        vad_filter=req.vad_filter,
        to_simplified=req.to_simplified,
    )
    return job.to_status_dict()


@app.get("/api/jobs/{job_id}")
def get_job(job_id: str) -> dict[str, Any]:
    job = asr_manager.get_job(job_id)
    if not job:
        raise HTTPException(status_code=404, detail="未找到该解析任务")
    if job.status == "completed":
        return job.to_full_dict()
    return job.to_status_dict()


@app.post("/api/jobs/{job_id}/match")
def match_job_keywords(job_id: str, req: MatchRequest) -> dict[str, Any]:
    job = asr_manager.get_job(job_id)
    if not job:
        raise HTTPException(status_code=404, detail="未找到该解析任务")
    if job.status != "completed":
        raise HTTPException(status_code=409, detail="音频尚未解析完成")

    return match_keywords_in_segments(
        job.segments,
        req.keywords,
        case_sensitive=req.case_sensitive,
        whole_word_english=req.whole_word_english,
        normalize_zh=req.normalize_zh,
    )


@app.get("/api/jobs/{job_id}/audio")
def get_job_audio(job_id: str) -> FileResponse:
    job = asr_manager.get_job(job_id)
    if not job:
        raise HTTPException(status_code=404, detail="未找到该解析任务")
    audio_path = Path(job.audio_path)
    if not audio_path.exists():
        raise HTTPException(status_code=404, detail="音频文件不存在")
    media_type, _ = mimetypes.guess_type(str(audio_path))
    return FileResponse(
        path=str(audio_path),
        media_type=media_type or "audio/mpeg",
        filename=job.filename,
    )
