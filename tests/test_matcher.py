"""Unit tests for mixed English & Chinese word-level timestamp matching."""

from backend.matcher import match_keywords_in_segments


def test_mixed_en_zh_matching_and_boundaries():
    segments = [
        {
            "id": 0,
            "start": 0.0,
            "end": 5.0,
            "text": "今天我们测试 AI 模型，还有 Whisper 的音频识别能力。",
            "words": [
                {"word": "今天", "start": 0.10, "end": 0.50, "probability": 0.99},
                {"word": "我们", "start": 0.50, "end": 0.90, "probability": 0.99},
                {"word": "测试", "start": 0.90, "end": 1.30, "probability": 0.99},
                {"word": " AI", "start": 1.35, "end": 1.75, "probability": 0.98},
                {"word": " 模型，", "start": 1.75, "end": 2.35, "probability": 0.97},
                {"word": "还有", "start": 2.40, "end": 2.75, "probability": 0.99},
                {"word": " Whisper", "start": 2.80, "end": 3.30, "probability": 0.96},
                {"word": " 的", "start": 3.30, "end": 3.45, "probability": 0.99},
                {"word": "音頻", "start": 3.45, "end": 3.95, "probability": 0.95},  # Traditional Chinese!
                {"word": "识别", "start": 3.95, "end": 4.40, "probability": 0.98},
                {"word": "能力。", "start": 4.40, "end": 4.90, "probability": 0.99},
            ],
        },
        {
            "id": 1,
            "start": 5.2,
            "end": 9.0,
            "text": "We train a great AI model for machine learning.",
            "words": [
                {"word": " We", "start": 5.20, "end": 5.45, "probability": 0.99},
                {"word": " train", "start": 5.45, "end": 5.90, "probability": 0.99},  # contains 'ai' inside!
                {"word": " a", "start": 5.90, "end": 6.00, "probability": 0.99},
                {"word": " great", "start": 6.00, "end": 6.40, "probability": 0.99},
                {"word": " AI", "start": 6.45, "end": 6.80, "probability": 0.99},
                {"word": " model", "start": 6.80, "end": 7.25, "probability": 0.99},
                {"word": " for", "start": 7.25, "end": 7.45, "probability": 0.99},
                {"word": " machine", "start": 7.45, "end": 8.05, "probability": 0.99},
                {"word": " learning.", "start": 8.05, "end": 8.85, "probability": 0.99},
            ],
        },
    ]

    result = match_keywords_in_segments(
        segments,
        ["AI", "AI模型", "Whisper", "音频", "machine learning"],
        case_sensitive=False,
        whole_word_english=True,
        normalize_zh=True,
    )

    # 'AI' must match at seg 0 (1.35s) and seg 1 (6.45s), NOT inside 'train'
    assert result["per_keyword"]["AI"] == 2
    # 'AI模型' must match ' AI' + ' 模型，' despite spaces between EN and ZH
    assert result["per_keyword"]["AI模型"] == 1
    # 'Whisper' matches once
    assert result["per_keyword"]["Whisper"] == 1
    # '音频' (Simplified) matches '音頻' (Traditional)
    assert result["per_keyword"]["音频"] == 1
    # Multi-word English phrase
    assert result["per_keyword"]["machine learning"] == 1
    assert result["total_hits"] == 6

    ai_hits = [h for h in result["hits"] if h["keyword"] == "AI"]
    assert ai_hits[0]["start"] == 1.35
    assert ai_hits[0]["end"] == 1.75
    assert ai_hits[1]["start"] == 6.45
    assert ai_hits[1]["end"] == 6.80

    # Verify whole_word_english=False allows matching 'ai' inside 'train'
    partial = match_keywords_in_segments(
        segments,
        ["AI"],
        case_sensitive=False,
        whole_word_english=False,
    )
    assert partial["per_keyword"]["AI"] == 3


def test_subtoken_interpolation():
    segments = [
        {
            "id": 0,
            "start": 0.0,
            "end": 3.0,
            "text": "人工智能技术",
            "words": [
                {"word": "人工智能", "start": 0.0, "end": 2.0, "probability": 0.99},
                {"word": "技术", "start": 2.0, "end": 3.0, "probability": 0.99},
            ],
        }
    ]
    res = match_keywords_in_segments(segments, ["智能"])
    assert res["total_hits"] == 1
    hit = res["hits"][0]
    assert hit["start"] == 1.0
    assert hit["end"] == 2.0


def test_digit_and_camelcase_boundaries():
    segments = [
        {
            "id": 0,
            "start": 0.0,
            "end": 4.0,
            "text": "好好 sleep8个小时, usesWhisper, sleeping, train",
            "words": [
                {"word": "好好", "start": 0.0, "end": 0.5, "probability": 0.99},
                {"word": " sleep8", "start": 0.5, "end": 1.2, "probability": 0.99},
                {"word": "个小时,", "start": 1.2, "end": 1.8, "probability": 0.99},
                {"word": " usesWhisper,", "start": 1.8, "end": 2.8, "probability": 0.99},
                {"word": " sleeping,", "start": 2.8, "end": 3.4, "probability": 0.99},
                {"word": " train", "start": 3.4, "end": 4.0, "probability": 0.99},
            ],
        }
    ]
    res = match_keywords_in_segments(
        segments,
        ["sleep", "Whisper", "AI"],
        case_sensitive=False,
        whole_word_english=True,
    )
    # Matches 'sleep' in 'sleep8', does NOT match inside 'sleeping'
    assert res["per_keyword"]["sleep"] == 1
    # Matches 'Whisper' in 'usesWhisper' (camelCase boundary)
    assert res["per_keyword"]["Whisper"] == 1
    # Does NOT match 'AI' inside 'train'
    assert res["per_keyword"]["AI"] == 0


if __name__ == "__main__":
    test_mixed_en_zh_matching_and_boundaries()
    test_subtoken_interpolation()
    test_digit_and_camelcase_boundaries()
    print("ALL MATCHER TESTS PASSED")
