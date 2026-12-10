"""ASR transcription service powered by faster-whisper with word-level timestamps."""

from __future__ import annotations

import gc
import io
import json
import os
import threading
import time
import uuid
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import av
import numpy as np
import zhconv

# Silence HuggingFace symlink warning on Windows
os.environ.setdefault("HF_HUB_DISABLE_SYMLINKS_WARNING", "1")

from faster_whisper import WhisperModel

ALLOWED_MODELS = ("tiny", "base", "small", "medium", "large-v3-turbo")

DEFAULT_MIXED_PROMPT = "以下是普通话和English混合语音。"


@dataclass
class AnalysisJob:
    job_id: str
    filename: str
    audio_path: str
    model_size: str
    language: str
    status: str = "queued"  # queued | decoding | loading_model | transcribing | completed | error
    stage_label: str = "等待开始..."
    progress: float = 0.0
    duration: float = 0.0
    detected_language: str = ""
    language_probability: float = 0.0
    device_used: str = "cpu"
    peaks: list[float] = field(default_factory=list)
    segments: list[dict[str, Any]] = field(default_factory=list)
    preview_text: str = ""
    error: str = ""
    created_at: float = field(default_factory=time.time)
    elapsed_seconds: float = 0.0
    initial_keywords: list[str] = field(default_factory=list)

    def to_status_dict(self) -> dict[str, Any]:
        return {
            "job_id": self.job_id,
            "filename": self.filename,
            "model_size": self.model_size,
            "language": self.language,
            "status": self.status,
            "stage_label": self.stage_label,
            "progress": round(self.progress, 1),
            "duration": round(self.duration, 3),
            "detected_language": self.detected_language,
            "language_probability": round(self.language_probability, 3),
            "device_used": self.device_used,
            "preview_text": self.preview_text[-260:],
            "segment_count": len(self.segments),
            "error": self.error,
            "created_at": self.created_at,
            "elapsed_seconds": round(self.elapsed_seconds, 2),
            "initial_keywords": self.initial_keywords,
        }

    def to_full_dict(self) -> dict[str, Any]:
        data = self.to_status_dict()
        data["peaks"] = self.peaks
        data["segments"] = self.segments
        data["audio_url"] = f"/api/jobs/{self.job_id}/audio"
        return data


class ASRManager:
    def __init__(self, data_dir: Path, models_dir: Path | None = None) -> None:
        self.data_dir = data_dir
        self.data_dir.mkdir(parents=True, exist_ok=True)
        self.models_dir = models_dir or (data_dir.parent / "models")
        self._jobs: dict[str, AnalysisJob] = {}
        self._jobs_lock = threading.Lock()
        self._models: dict[tuple[str, str, str], WhisperModel] = {}
        self._model_lock = threading.Lock()
        self._transcribe_lock = threading.Lock()
        self._load_saved_jobs()

    def find_local_model_dir(self, model_size: str) -> Path | None:
        """Look for a bundled offline CTranslate2 Whisper model inside models/."""
        if not self.models_dir.exists():
            return None
        candidates = (
            self.models_dir / f"faster-whisper-{model_size}",
            self.models_dir / model_size,
        )
        for cand in candidates:
            if (cand / "model.bin").is_file() and (cand / "config.json").is_file():
                return cand
        return None

    def list_local_models(self) -> list[str]:
        return [m for m in ALLOWED_MODELS if self.find_local_model_dir(m) is not None]

    def _load_saved_jobs(self) -> None:
        """Restore completed jobs from disk so browser refreshes keep parsed history."""
        for job_dir in sorted(
            self.data_dir.iterdir(),
            key=lambda p: p.stat().st_mtime,
            reverse=True,
        ):
            if not job_dir.is_dir():
                continue
            meta_file = job_dir / "result.json"
            if not meta_file.exists():
                continue
            try:
                raw = json.loads(meta_file.read_text(encoding="utf-8"))
                audio_path_str = raw.get("audio_path", "")
                audio_file = Path(audio_path_str) if audio_path_str else Path()
                if not audio_file.exists():
                    # Fallback if project folder was moved to another path
                    candidates = list(job_dir.glob("source.*"))
                    if not candidates:
                        continue
                    audio_file = candidates[0]
                audio_path = str(audio_file)
                job = AnalysisJob(
                    job_id=raw["job_id"],
                    filename=raw["filename"],
                    audio_path=audio_path,
                    model_size=raw.get("model_size", "base"),
                    language=raw.get("language", "auto"),
                    status="completed",
                    stage_label="解析完成",
                    progress=100.0,
                    duration=float(raw.get("duration", 0.0)),
                    detected_language=raw.get("detected_language", ""),
                    language_probability=float(raw.get("language_probability", 0.0)),
                    device_used=raw.get("device_used", "cpu"),
                    peaks=raw.get("peaks", []),
                    segments=raw.get("segments", []),
                    preview_text=raw.get("preview_text", ""),
                    created_at=float(raw.get("created_at", time.time())),
                    elapsed_seconds=float(raw.get("elapsed_seconds", 0.0)),
                    initial_keywords=raw.get("initial_keywords", []),
                )
                self._jobs[job.job_id] = job
            except Exception:
                continue

    def _save_job(self, job: AnalysisJob) -> None:
        job_dir = self.data_dir / job.job_id
        job_dir.mkdir(parents=True, exist_ok=True)
        payload = job.to_full_dict()
        payload["audio_path"] = job.audio_path
        (job_dir / "result.json").write_text(
            json.dumps(payload, ensure_ascii=False),
            encoding="utf-8",
        )

    def list_jobs(self) -> list[dict[str, Any]]:
        with self._jobs_lock:
            jobs = sorted(self._jobs.values(), key=lambda j: j.created_at, reverse=True)
            return [j.to_status_dict() for j in jobs[:25]]

    def get_job(self, job_id: str) -> AnalysisJob | None:
        with self._jobs_lock:
            return self._jobs.get(job_id)

    def _get_model(self, model_size: str, device_pref: str = "cpu") -> tuple[WhisperModel, str]:
        if model_size not in ALLOWED_MODELS:
            model_size = "base"

        local_dir = self.find_local_model_dir(model_size)
        model_source = str(local_dir) if local_dir else model_size
        local_only = local_dir is not None

        cpu_threads = max(2, min(8, (os.cpu_count() or 4)))

        with self._model_lock:
            if device_pref == "cuda":
                key = (model_source, "cuda", "float16")
                if key in self._models:
                    return self._models[key], "cuda"
                try:
                    model = WhisperModel(
                        model_source,
                        device="cuda",
                        compute_type="float16",
                        local_files_only=local_only,
                    )
                    self._models[key] = model
                    return model, "cuda"
                except Exception:
                    # Gracefully fall back to CPU int8 (e.g. older GPU / missing cuDNN)
                    pass

            key = (model_source, "cpu", "int8")
            if key not in self._models:
                try:
                    model = WhisperModel(
                        model_source,
                        device="cpu",
                        compute_type="int8",
                        cpu_threads=cpu_threads,
                        local_files_only=local_only,
                    )
                except Exception as exc:
                    if not local_only:
                        avail = self.list_local_models()
                        avail_hint = "、".join(avail) if avail else "无"
                        raise RuntimeError(
                            f"无法加载模型 {model_size}（若当前离线，请切换为已内置的本地模型：{avail_hint}）。原始错误：{exc}"
                        ) from exc
                    raise
                self._models[key] = model
            return self._models[key], "cpu"

    @staticmethod
    def _decode_audio_mono(audio_path: str, sampling_rate: int = 16000) -> np.ndarray:
        """Decode MP3/WAV/M4A/FLAC to 16kHz mono float32 ndarray (compatible with PyAV 19+)."""
        resampler = av.audio.resampler.AudioResampler(
            format="s16",
            layout="mono",
            rate=sampling_rate,
        )
        raw_buffer = io.BytesIO()
        dtype = np.int16

        with av.open(audio_path, mode="r") as container:
            audio_streams = [s for s in container.streams if s.type == "audio"]
            if not audio_streams:
                raise ValueError("文件中未找到音频轨道")
            for frame in container.decode(audio=0):
                frame.pts = None
                for resampled in resampler.resample(frame):
                    arr = resampled.to_ndarray()
                    dtype = arr.dtype
                    raw_buffer.write(arr.tobytes())
            # Flush resampler
            for resampled in resampler.resample(None):
                arr = resampled.to_ndarray()
                dtype = arr.dtype
                raw_buffer.write(arr.tobytes())

        del resampler
        gc.collect()

        buf = raw_buffer.getbuffer()
        if len(buf) == 0:
            return np.zeros(0, dtype=np.float32)
        audio = np.frombuffer(buf, dtype=dtype).astype(np.float32) / 32768.0
        return audio

    @staticmethod
    def _split_segments_by_sentence(
        segments: list[dict[str, Any]],
    ) -> list[dict[str, Any]]:
        """Split overly long Whisper segments on sentence-ending punctuation for crisp subtitle sync."""
        sentence_end_chars = ("。", "！", "？", "!", "?")
        result: list[dict[str, Any]] = []
        next_id = 0

        for seg in segments:
            words = seg.get("words") or []
            if len(words) < 6:
                item = dict(seg)
                item["id"] = next_id
                next_id += 1
                result.append(item)
                continue

            chunk: list[dict[str, Any]] = []
            for idx, w in enumerate(words):
                chunk.append(w)
                stripped = str(w.get("word", "")).rstrip()
                if not stripped:
                    continue
                ends_sentence = stripped.endswith(sentence_end_chars) or (
                    stripped.endswith(".")
                    and not stripped[:-1].isdigit()
                    and len(stripped) > 2
                )
                is_last = idx == len(words) - 1
                if ends_sentence and len(chunk) >= 3 and not is_last:
                    result.append(
                        {
                            "id": next_id,
                            "start": round(float(chunk[0]["start"]), 3),
                            "end": round(float(chunk[-1]["end"]), 3),
                            "text": "".join(x["word"] for x in chunk).strip(),
                            "words": chunk,
                        }
                    )
                    next_id += 1
                    chunk = []

            if chunk:
                result.append(
                    {
                        "id": next_id,
                        "start": round(float(chunk[0]["start"]), 3),
                        "end": round(float(chunk[-1]["end"]), 3),
                        "text": "".join(x["word"] for x in chunk).strip(),
                        "words": chunk,
                    }
                )
                next_id += 1

        return result

    @staticmethod
    def _compute_waveform_peaks(audio: np.ndarray, num_bars: int = 480) -> list[float]:
        total = len(audio)
        if total == 0:
            return [0.05] * 64
        bars = min(num_bars, max(32, total // 160))
        chunk_size = max(1, total // bars)
        usable = chunk_size * bars
        reshaped = np.abs(audio[:usable]).reshape(bars, chunk_size)
        # Blend RMS and peak for a crisp visual waveform
        rms = np.sqrt(np.mean(reshaped * reshaped, axis=1))
        peak = np.max(reshaped, axis=1)
        combined = 0.65 * rms + 0.35 * peak
        max_val = float(np.max(combined))
        if max_val > 1e-6:
            combined = combined / max_val
        return [round(max(0.03, min(1.0, float(v))), 3) for v in combined]

    def create_and_start_job(
        self,
        *,
        filename: str,
        audio_bytes: bytes,
        model_size: str = "base",
        language: str = "auto",
        keywords: list[str] | None = None,
        use_hotwords: bool = False,
        vad_filter: bool = True,
        to_simplified: bool = True,
        device_pref: str = "cpu",
    ) -> AnalysisJob:
        job_id = uuid.uuid4().hex[:12]
        job_dir = self.data_dir / job_id
        job_dir.mkdir(parents=True, exist_ok=True)

        ext = Path(filename).suffix.lower() or ".mp3"
        audio_path = job_dir / f"source{ext}"
        audio_path.write_bytes(audio_bytes)

        clean_keywords = [k.strip() for k in (keywords or []) if k.strip()]

        job = AnalysisJob(
            job_id=job_id,
            filename=filename,
            audio_path=str(audio_path),
            model_size=model_size if model_size in ALLOWED_MODELS else "base",
            language=language if language in ("auto", "zh", "en") else "auto",
            initial_keywords=clean_keywords,
        )
        with self._jobs_lock:
            self._jobs[job_id] = job

        worker = threading.Thread(
            target=self._run_job,
            args=(job, use_hotwords, vad_filter, to_simplified, device_pref),
            daemon=True,
        )
        worker.start()
        return job

    def _run_job(
        self,
        job: AnalysisJob,
        use_hotwords: bool,
        vad_filter: bool,
        to_simplified: bool,
        device_pref: str,
    ) -> None:
        t0 = time.perf_counter()
        try:
            job.status = "decoding"
            job.stage_label = "正在解码音频并生成波形..."
            job.progress = 3.0

            audio = self._decode_audio_mono(job.audio_path, sampling_rate=16000)
            duration = len(audio) / 16000.0
            job.duration = duration
            job.peaks = self._compute_waveform_peaks(audio, num_bars=480)
            job.progress = 8.0

            job.status = "loading_model"
            if self.find_local_model_dir(job.model_size):
                job.stage_label = f"正在加载本地离线模型 ({job.model_size})..."
            else:
                job.stage_label = f"正在加载语音识别模型 ({job.model_size})，首次使用会自动下载..."
            model, device_used = self._get_model(job.model_size, device_pref=device_pref)
            job.device_used = device_used
            job.progress = 14.0

            with self._transcribe_lock:
                job.status = "transcribing"
                job.stage_label = "正在进行中英混合语音识别与词级时间戳对齐..."

                lang_arg = None if job.language == "auto" else job.language
                hotwords_arg = (
                    " ".join(job.initial_keywords)
                    if (use_hotwords and job.initial_keywords)
                    else None
                )

                prompt_parts = []
                if to_simplified:
                    prompt_parts.append(DEFAULT_MIXED_PROMPT)
                if use_hotwords and job.initial_keywords:
                    prompt_parts.append(
                        "重点关注词汇：" + "、".join(job.initial_keywords[:20]) + "。"
                    )
                initial_prompt = " ".join(prompt_parts) if prompt_parts else None

                transcribe_kwargs: dict[str, Any] = {
                    "language": lang_arg,
                    "word_timestamps": True,
                    "vad_filter": vad_filter,
                    "initial_prompt": initial_prompt,
                    "beam_size": 5,
                    "condition_on_previous_text": False,
                }
                if vad_filter:
                    transcribe_kwargs["vad_parameters"] = {
                        "min_silence_duration_ms": 400,
                        "speech_pad_ms": 200,
                    }
                if hotwords_arg:
                    transcribe_kwargs["hotwords"] = hotwords_arg

                segments_gen, info = model.transcribe(audio, **transcribe_kwargs)
                job.detected_language = getattr(info, "language", "") or ""
                job.language_probability = float(
                    getattr(info, "language_probability", 0.0) or 0.0
                )
                if info.duration and info.duration > job.duration:
                    job.duration = float(info.duration)

                collected_segments: list[dict[str, Any]] = []
                preview_chunks: list[str] = []

                for seg_idx, seg in enumerate(segments_gen):
                    seg_text = seg.text or ""
                    if to_simplified:
                        seg_text = zhconv.convert(seg_text, "zh-cn")

                    words_list: list[dict[str, Any]] = []
                    if seg.words:
                        for w in seg.words:
                            w_str = w.word or ""
                            if to_simplified:
                                w_str = zhconv.convert(w_str, "zh-cn")
                            words_list.append(
                                {
                                    "word": w_str,
                                    "start": round(float(w.start), 3),
                                    "end": round(float(w.end), 3),
                                    "probability": round(
                                        float(getattr(w, "probability", 1.0) or 1.0), 3
                                    ),
                                }
                            )

                    seg_dict = {
                        "id": seg_idx,
                        "start": round(float(seg.start), 3),
                        "end": round(float(seg.end), 3),
                        "text": seg_text.strip(),
                        "words": words_list,
                    }
                    collected_segments.append(seg_dict)
                    job.segments = collected_segments
                    preview_chunks.append(seg_text.strip())
                    job.preview_text = " ".join(preview_chunks[-5:])

                    if job.duration > 0:
                        pct = 14.0 + (min(float(seg.end), job.duration) / job.duration) * 85.0
                        job.progress = min(99.0, pct)
                        job.stage_label = (
                            f"正在识别语音 ({seg.end:.1f}s / {job.duration:.1f}s)..."
                        )

            job.segments = self._split_segments_by_sentence(collected_segments)
            job.elapsed_seconds = time.perf_counter() - t0
            job.progress = 100.0
            job.status = "completed"
            job.stage_label = f"解析完成（耗时 {job.elapsed_seconds:.1f}s）"
            self._save_job(job)

        except Exception as exc:
            job.elapsed_seconds = time.perf_counter() - t0
            job.status = "error"
            job.error = f"{type(exc).__name__}: {exc}"
            job.stage_label = "解析失败"
