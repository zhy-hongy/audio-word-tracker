"""End-to-end verification of ASR transcription + mixed EN/ZH keyword matching."""

from __future__ import annotations

import os
import time
from pathlib import Path

os.environ.setdefault("HF_ENDPOINT", "https://hf-mirror.com")

from backend.asr_service import ASRManager
from backend.matcher import match_keywords_in_segments


def main() -> None:
    base_dir = Path(__file__).resolve().parent.parent
    mgr = ASRManager(base_dir / "data")
    mp3 = base_dir / "sample" / "demo_mixed_en_zh.mp3"
    assert mp3.exists(), f"Missing demo mp3: {mp3}"

    keywords = ["AI", "Whisper", "音频", "模型"]
    job = mgr.create_and_start_job(
        filename=mp3.name,
        audio_bytes=mp3.read_bytes(),
        model_size="base",
        language="auto",
        keywords=keywords,
    )

    last_stage = ""
    while job.status not in ("completed", "error"):
        stage = f"[{job.status}] {job.progress:.1f}% - {job.stage_label}"
        if stage != last_stage:
            print(stage, flush=True)
            last_stage = stage
        time.sleep(1.5)

    print(f"FINAL STATUS: {job.status} | ERROR: {job.error}")
    assert job.status == "completed", f"Job failed: {job.error}"

    print(
        f"Duration: {job.duration:.2f}s | Detected lang: {job.detected_language} "
        f"({job.language_probability:.2f}) | Elapsed: {job.elapsed_seconds:.2f}s | Peaks: {len(job.peaks)}"
    )
    print("\n--- TRANSCRIPT SEGMENTS ---")
    for seg in job.segments:
        print(f"  [{seg['start']:06.2f} -> {seg['end']:06.2f}] {seg['text']}")

    res = match_keywords_in_segments(job.segments, keywords)
    print("\n--- KEYWORD MATCH SUMMARY ---")
    print("Per keyword:", res["per_keyword"], "| Total hits:", res["total_hits"])
    for hit in res["hits"]:
        print(
            f"  {hit['id']}: kw={hit['keyword']!r} matched={hit['matched_text']!r} "
            f"time={hit['start']:.3f}s..{hit['end']:.3f}s (#{hit['keyword_occurrence']})"
        )

    assert res["total_hits"] >= 6, f"Expected >= 6 hits in mixed demo audio, got {res['total_hits']}"
    print("\nE2E TRANSCRIPTION & MATCHING PASSED!")


if __name__ == "__main__":
    main()
