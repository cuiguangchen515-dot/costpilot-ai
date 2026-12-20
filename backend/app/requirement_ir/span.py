"""Unicode code point span（M4.1-R2 第 1 节）。

主 span 基准固定为 ``original_unicode_codepoint_half_open``：
- 以原始输入文本为基准；
- 左闭右开 ``[start, end)``；
- 与 Python 字符串切片一致；
- 不受 NFC/空白归一化影响；
- utf8_byte_span 只作辅助。
"""
from __future__ import annotations

import re
from dataclasses import dataclass

SPAN_BASIS = "original_unicode_codepoint_half_open"


class SpanError(ValueError):
    """span 与原文不一致。"""


@dataclass(frozen=True)
class SpanMatch:
    start: int
    end: int
    text: str


def utf8_byte_span(text: str, start: int, end: int) -> list[int]:
    if start < 0 or end < start or end > len(text):
        raise SpanError(f"invalid code point span [{start},{end}) for length {len(text)}")
    return [len(text[:start].encode("utf-8")), len(text[:end].encode("utf-8"))]


def find_span(
    text: str,
    pattern: str,
    *,
    group: int = 0,
    start: int = 0,
    flags: int = 0,
) -> SpanMatch | None:
    """在原始文本中定位匹配；索引即 Unicode code point。"""
    match = re.search(pattern, text[start:], flags)
    if match is None:
        return None
    begin, finish = match.span(group)
    begin += start
    finish += start
    return SpanMatch(begin, finish, text[begin:finish])


def validate_span(text: str, start: int, end: int, matched_text: str | None = None) -> None:
    if not isinstance(start, int) or not isinstance(end, int):
        raise SpanError("span indices must be integers")
    if start < 0 or end < start or end > len(text):
        raise SpanError(f"span [{start},{end}) out of range for {len(text)} code points")
    if matched_text is not None and text[start:end] != matched_text:
        raise SpanError(
            f"span [{start},{end}) does not match text: {text[start:end]!r} != {matched_text!r}"
        )


__all__ = [
    "SPAN_BASIS",
    "SpanError",
    "SpanMatch",
    "find_span",
    "utf8_byte_span",
    "validate_span",
]
