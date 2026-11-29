"""Deterministic text normalization, sentence segmentation, and input preparation."""

import re
import unicodedata
from dataclasses import dataclass
from typing import Literal

PREPROCESSING_VERSION = "1.0.0"

_ZERO_WIDTH_RE = re.compile(r"[\u200b-\u200d\ufeff]")
_URL_RE = re.compile(r"https?://\S+|www\.\S+", re.IGNORECASE)
_HORIZONTAL_SPACE_RE = re.compile(r"[ \t]+")
_MULTI_NEWLINE_RE = re.compile(r"\n{3,}")
_ALPHA_TOKEN_RE = re.compile(r"[^\W\d_]+")
_SENTENCE_SPLIT_RE = re.compile(r"(?<=[.!?])\s+(?=[\"'\(\[]?[A-Z0-9])|\n+")


@dataclass(frozen=True, slots=True)
class SentenceSpan:
    """Single sentence slice preserving exact character offsets into prepared text."""

    text: str
    start: int
    end: int


@dataclass(frozen=True, slots=True)
class TextSegment:
    """Origin segment range inside combined PreparedText."""

    source: Literal["user_text", "ocr_text"]
    start: int
    end: int


@dataclass(frozen=True, slots=True)
class PreparedText:
    """Normalized, bounded input ready for tokenization, classification, and NER."""

    text: str
    segments: tuple[TextSegment, ...]
    alphabetic_token_count: int
    truncated: bool

    def source_for_span(
        self,
        start: int,
        end: int,
    ) -> Literal["user_text", "ocr_text", "combined"]:
        """Return whether a [start, end) span came from user_text, ocr_text, or both."""
        if not self.segments:
            return "combined"
        matching = [
            segment.source
            for segment in self.segments
            if start >= segment.start and end <= segment.end
        ]
        if len(matching) == 1:
            return matching[0]
        overlapping = {
            segment.source
            for segment in self.segments
            if start < segment.end and end > segment.start
        }
        if len(overlapping) == 1:
            return next(iter(overlapping))
        return "combined"


def normalize_text(text: str | None) -> str:
    """Apply Unicode NFKC, URL stripping, and whitespace cleanup without lowercasing."""
    if not text:
        return ""
    cleaned = unicodedata.normalize("NFKC", text)
    cleaned = _ZERO_WIDTH_RE.sub("", cleaned)
    cleaned = "".join(
        ch if (ch in ("\n", "\t") or unicodedata.category(ch)[0] != "C") else " " for ch in cleaned
    )
    cleaned = _URL_RE.sub(" ", cleaned)
    lines = [_HORIZONTAL_SPACE_RE.sub(" ", line).strip() for line in cleaned.splitlines()]
    joined = "\n".join(lines)
    joined = _MULTI_NEWLINE_RE.sub("\n\n", joined)
    return joined.strip()


def count_alphabetic_tokens(text: str) -> int:
    """Count alphabetic word tokens (letters-only words) in normalized text."""
    if not text:
        return 0
    return len(_ALPHA_TOKEN_RE.findall(text))


def split_sentences(text: str) -> list[SentenceSpan]:
    """Split text into non-empty SentenceSpan items with exact character offsets."""
    if not text or not text.strip():
        return []
    spans: list[SentenceSpan] = []
    cursor = 0
    for match in _SENTENCE_SPLIT_RE.finditer(text):
        raw_end = match.start()
        _append_trimmed_span(spans, text, cursor, raw_end)
        cursor = match.end()
    _append_trimmed_span(spans, text, cursor, len(text))
    return spans


def _append_trimmed_span(
    spans: list[SentenceSpan],
    text: str,
    raw_start: int,
    raw_end: int,
) -> None:
    start = raw_start
    end = raw_end
    while start < end and text[start].isspace():
        start += 1
    while end > start and text[end - 1].isspace():
        end -= 1
    if end > start:
        spans.append(SentenceSpan(text=text[start:end], start=start, end=end))


def prepare_input(
    user_text: str | None,
    ocr_text: str | None = None,
    *,
    max_chars: int = 20_000,
) -> PreparedText:
    """Normalize user and OCR text, track provenance segments, and enforce max_chars."""
    norm_user = normalize_text(user_text)
    norm_ocr = normalize_text(ocr_text)

    parts: list[tuple[Literal["user_text", "ocr_text"], str]] = []
    if norm_user:
        parts.append(("user_text", norm_user))
    if norm_ocr:
        parts.append(("ocr_text", norm_ocr))

    if not parts:
        return PreparedText(text="", segments=(), alphabetic_token_count=0, truncated=False)

    chunks: list[str] = []
    segments: list[TextSegment] = []
    offset = 0
    for idx, (source, content) in enumerate(parts):
        if idx > 0:
            chunks.append("\n\n")
            offset += 2
        start = offset
        end = start + len(content)
        chunks.append(content)
        segments.append(TextSegment(source=source, start=start, end=end))
        offset = end

    combined = "".join(chunks)
    truncated = len(combined) > max_chars
    if truncated:
        combined = combined[:max_chars].rstrip()
        bounded_segments: list[TextSegment] = []
        limit = len(combined)
        for seg in segments:
            if seg.start < limit:
                bounded_segments.append(
                    TextSegment(
                        source=seg.source,
                        start=seg.start,
                        end=min(seg.end, limit),
                    )
                )
        segments = bounded_segments

    return PreparedText(
        text=combined,
        segments=tuple(segments),
        alphabetic_token_count=count_alphabetic_tokens(combined),
        truncated=truncated,
    )
