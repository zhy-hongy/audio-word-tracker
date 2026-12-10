"""Mixed English & Chinese word-level timestamp matcher."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

import zhconv


def _is_ascii_letter(ch: str) -> bool:
    code = ord(ch)
    return (65 <= code <= 90) or (97 <= code <= 122)


def _is_ascii_digit(ch: str) -> bool:
    code = ord(ch)
    return 48 <= code <= 57


def _is_cjk(ch: str) -> bool:
    code = ord(ch)
    return (
        0x4E00 <= code <= 0x9FFF
        or 0x3400 <= code <= 0x4DBF
        or 0xF900 <= code <= 0xFAFF
        or 0x3000 <= code <= 0x303F
        or 0xFF00 <= code <= 0xFFEF
    )


@dataclass
class _CharMeta:
    token_idx: int
    ns_idx: int
    ns_len: int
    raw_pos: int
    orig_ch: str


def _normalize_pieces(
    pieces: list[tuple[str, int, int]],
    case_sensitive: bool,
    normalize_zh: bool,
) -> tuple[str, list[_CharMeta]]:
    """
    Build a normalized search string from (token_text, token_idx, raw_offset) pieces.

    Rules for mixed Chinese/English matching:
    - Optionally convert Traditional Chinese to Simplified Chinese (zh-cn).
    - Optionally lowercase ASCII/Unicode text.
    - Collapse whitespace runs to a single space.
    - Strip spaces adjacent to CJK characters so 'AI 模型' and 'AI模型' match identically.
    - Keep spaces between ASCII/Latin words so 'machine learning' stays distinct.
    """
    raw_stream: list[tuple[str, _CharMeta]] = []

    for token_text, token_idx, raw_offset in pieces:
        if not token_text:
            continue
        # Convert char-by-char only if length changes, else bulk convert for speed & accuracy
        converted = zhconv.convert(token_text, "zh-cn") if normalize_zh else token_text
        if len(converted) != len(token_text):
            converted = "".join(
                zhconv.convert(c, "zh-cn") if normalize_zh else c for c in token_text
            )
            if len(converted) != len(token_text):
                converted = token_text
        if not case_sensitive:
            converted = converted.lower()

        ns_positions = [i for i, c in enumerate(token_text) if not c.isspace()]
        ns_len = max(len(ns_positions), 1)
        ns_map = {pos: idx for idx, pos in enumerate(ns_positions)}
        last_ns = 0

        for idx, ch in enumerate(converted):
            if idx in ns_map:
                last_ns = ns_map[idx]
            norm_ch = " " if ch.isspace() else ch
            raw_stream.append(
                (
                    norm_ch,
                    _CharMeta(
                        token_idx=token_idx,
                        ns_idx=last_ns,
                        ns_len=ns_len,
                        raw_pos=raw_offset + idx,
                        orig_ch=token_text[idx],
                    ),
                )
            )

    # Collapse consecutive spaces
    collapsed: list[tuple[str, _CharMeta]] = []
    for ch, meta in raw_stream:
        if ch == " ":
            if not collapsed or collapsed[-1][0] == " ":
                continue
        collapsed.append((ch, meta))

    if collapsed and collapsed[-1][0] == " ":
        collapsed.pop()

    # Drop spaces touching CJK characters
    filtered_chars: list[str] = []
    filtered_meta: list[_CharMeta] = []
    n = len(collapsed)
    for i, (ch, meta) in enumerate(collapsed):
        if ch == " ":
            prev_ch = collapsed[i - 1][0] if i > 0 else ""
            next_ch = collapsed[i + 1][0] if i + 1 < n else ""
            if (prev_ch and _is_cjk(prev_ch)) or (next_ch and _is_cjk(next_ch)):
                continue
        filtered_chars.append(ch)
        filtered_meta.append(meta)

    return "".join(filtered_chars), filtered_meta


def normalize_keyword(
    keyword: str,
    case_sensitive: bool = False,
    normalize_zh: bool = True,
) -> str:
    cleaned = keyword.strip()
    if not cleaned:
        return ""
    norm, _ = _normalize_pieces([(cleaned, 0, 0)], case_sensitive, normalize_zh)
    return norm


def _interpolate_time(
    token: dict[str, Any],
    ns_idx: int,
    ns_len: int,
    is_end: bool,
) -> float:
    start = float(token.get("start", 0.0))
    end = float(token.get("end", start))
    dur = max(0.0, end - start)
    if ns_len <= 1 or dur == 0.0:
        return end if is_end else start
    frac = (ns_idx + 1) / ns_len if is_end else ns_idx / ns_len
    frac = max(0.0, min(1.0, frac))
    return start + dur * frac


def match_keywords_in_segments(
    segments: list[dict[str, Any]],
    keywords: list[str],
    *,
    case_sensitive: bool = False,
    whole_word_english: bool = True,
    normalize_zh: bool = True,
) -> dict[str, Any]:
    """
    Search multiple EN/ZH keywords across transcribed segments with word-level timestamps.

    Returns:
        {
            "keywords": [...],
            "hits": [...],            # chronologically sorted matches
            "per_keyword": {...},     # total counts per keyword
            "total_hits": int,
            "segments": [...],        # segments with display_text & highlight spans
        }
    """
    # Deduplicate keywords while preserving order
    clean_keywords: list[str] = []
    seen_norm: set[str] = set()
    norm_keywords: list[str] = []

    for kw in keywords:
        trimmed = kw.strip()
        if not trimmed:
            continue
        nk = normalize_keyword(trimmed, case_sensitive=case_sensitive, normalize_zh=normalize_zh)
        if not nk:
            continue
        dedup_key = nk if not case_sensitive else trimmed
        if dedup_key in seen_norm:
            continue
        seen_norm.add(dedup_key)
        clean_keywords.append(trimmed)
        norm_keywords.append(nk)

    all_hits: list[dict[str, Any]] = []
    out_segments: list[dict[str, Any]] = []

    for seg in segments:
        words = seg.get("words") or []
        if not words:
            words = [
                {
                    "word": seg.get("text", ""),
                    "start": seg.get("start", 0.0),
                    "end": seg.get("end", seg.get("start", 0.0)),
                    "probability": 1.0,
                }
            ]

        pieces: list[tuple[str, int, int]] = []
        raw_parts: list[str] = []
        cursor = 0
        for idx, w in enumerate(words):
            w_text = str(w.get("word", ""))
            pieces.append((w_text, idx, cursor))
            raw_parts.append(w_text)
            cursor += len(w_text)

        display_text = "".join(raw_parts)
        norm_text, char_meta = _normalize_pieces(
            pieces,
            case_sensitive=case_sensitive,
            normalize_zh=normalize_zh,
        )

        seg_hits: list[dict[str, Any]] = []

        for kw_idx, (orig_kw, norm_kw) in enumerate(zip(clean_keywords, norm_keywords)):
            kw_len = len(norm_kw)
            if kw_len == 0 or kw_len > len(norm_text):
                continue

            starts_letter = _is_ascii_letter(norm_kw[0])
            ends_letter = _is_ascii_letter(norm_kw[-1])
            starts_digit = _is_ascii_digit(norm_kw[0])
            ends_digit = _is_ascii_digit(norm_kw[-1])

            search_from = 0
            while True:
                pos = norm_text.find(norm_kw, search_from)
                if pos == -1:
                    break
                end_pos = pos + kw_len

                boundary_ok = True
                if whole_word_english:
                    if starts_letter and pos > 0 and _is_ascii_letter(norm_text[pos - 1]):
                        # Allow camelCase boundary when ASR omits space (e.g. "usesWhisper")
                        is_camel = (
                            char_meta[pos - 1].orig_ch.islower()
                            and char_meta[pos].orig_ch.isupper()
                        )
                        if not is_camel:
                            boundary_ok = False
                    elif starts_digit and pos > 0 and _is_ascii_digit(norm_text[pos - 1]):
                        boundary_ok = False

                    if (
                        ends_letter
                        and end_pos < len(norm_text)
                        and _is_ascii_letter(norm_text[end_pos])
                    ):
                        is_camel = (
                            char_meta[end_pos - 1].orig_ch.islower()
                            and char_meta[end_pos].orig_ch.isupper()
                        )
                        if not is_camel:
                            boundary_ok = False
                    elif (
                        ends_digit
                        and end_pos < len(norm_text)
                        and _is_ascii_digit(norm_text[end_pos])
                    ):
                        boundary_ok = False

                if boundary_ok:
                    m_start = char_meta[pos]
                    m_end = char_meta[end_pos - 1]
                    tok_start = words[m_start.token_idx]
                    tok_end = words[m_end.token_idx]

                    t_start = _interpolate_time(
                        tok_start, m_start.ns_idx, m_start.ns_len, is_end=False
                    )
                    t_end = _interpolate_time(
                        tok_end, m_end.ns_idx, m_end.ns_len, is_end=True
                    )
                    if t_end < t_start:
                        t_end = t_start

                    raw_start = m_start.raw_pos
                    raw_end = m_end.raw_pos + 1
                    matched_text = display_text[raw_start:raw_end].strip()

                    hit = {
                        "keyword": orig_kw,
                        "keyword_index": kw_idx,
                        "matched_text": matched_text or orig_kw,
                        "start": round(t_start, 3),
                        "end": round(t_end, 3),
                        "segment_id": seg.get("id", 0),
                        "raw_start": raw_start,
                        "raw_end": raw_end,
                        "context": display_text.strip(),
                    }
                    seg_hits.append(hit)
                    all_hits.append(hit)
                    search_from = end_pos
                else:
                    search_from = pos + 1

        seg_hits.sort(key=lambda h: (h["raw_start"], -(h["raw_end"] - h["raw_start"])))
        out_segments.append(
            {
                "id": seg.get("id", 0),
                "start": round(float(seg.get("start", 0.0)), 3),
                "end": round(float(seg.get("end", 0.0)), 3),
                "text": display_text,
                "highlights": [
                    {
                        "raw_start": h["raw_start"],
                        "raw_end": h["raw_end"],
                        "keyword": h["keyword"],
                        "keyword_index": h["keyword_index"],
                        "start": h["start"],
                        "end": h["end"],
                    }
                    for h in seg_hits
                ],
            }
        )

    # Sort all hits chronologically and assign stable IDs & per-keyword occurrence index
    all_hits.sort(key=lambda h: (h["start"], h["end"], h["keyword_index"]))
    per_keyword: dict[str, int] = {kw: 0 for kw in clean_keywords}
    seg_highlight_id_lookup: dict[tuple[int, int, int, int], str] = {}

    for idx, hit in enumerate(all_hits):
        hit_id = f"hit_{idx}"
        hit["id"] = hit_id
        per_keyword[hit["keyword"]] += 1
        hit["keyword_occurrence"] = per_keyword[hit["keyword"]]
        hit["global_occurrence"] = idx + 1
        seg_highlight_id_lookup[
            (hit["segment_id"], hit["raw_start"], hit["raw_end"], hit["keyword_index"])
        ] = hit_id

    for seg in out_segments:
        for hl in seg["highlights"]:
            hl["hit_id"] = seg_highlight_id_lookup.get(
                (seg["id"], hl["raw_start"], hl["raw_end"], hl["keyword_index"]),
                "",
            )

    return {
        "keywords": clean_keywords,
        "hits": all_hits,
        "per_keyword": per_keyword,
        "total_hits": len(all_hits),
        "segments": out_segments,
    }
