"""Unit tests for shared domain constants and guardrails."""

from shared.constants import (
    ALLOWED_IMAGE_MIME_TYPES,
    ALLOWED_VIDEO_MIME_TYPES,
    MAX_IMAGE_SIZE_BYTES,
    MAX_TEXT_CHARS,
    MAX_VIDEO_DURATION_SECONDS,
    MAX_VIDEO_KEYFRAMES,
    MAX_VIDEO_SIZE_BYTES,
    MIN_NLP_ALPHA_TOKENS,
    MIN_OCR_CONFIDENCE,
    MIN_TEXT_CHARS,
    OCR_DEDUP_SIMILARITY_THRESHOLD,
    VIDEO_SAMPLE_FPS,
)


def test_text_and_token_bounds_are_consistent() -> None:
    """Verify text character and minimum token thresholds are positive and ordered."""
    assert 0 < MIN_TEXT_CHARS < MAX_TEXT_CHARS
    assert MIN_NLP_ALPHA_TOKENS == 15


def test_media_and_ocr_guardrails_are_valid() -> None:
    """Verify media size/duration caps and OCR confidence/dedup thresholds."""
    assert 0 < MAX_IMAGE_SIZE_BYTES < MAX_VIDEO_SIZE_BYTES
    assert MAX_VIDEO_DURATION_SECONDS == 300
    assert VIDEO_SAMPLE_FPS == 1
    assert MAX_VIDEO_KEYFRAMES == 30
    assert 0.0 < MIN_OCR_CONFIDENCE < 1.0
    assert 0.0 < OCR_DEDUP_SIMILARITY_THRESHOLD < 1.0


def test_allowed_mime_types_are_disjoint() -> None:
    """Verify image and video MIME allowlists are non-empty and disjoint."""
    assert {"image/jpeg", "image/png", "image/webp"} == ALLOWED_IMAGE_MIME_TYPES
    assert {"video/mp4", "video/webm"} == ALLOWED_VIDEO_MIME_TYPES
    assert ALLOWED_IMAGE_MIME_TYPES.isdisjoint(ALLOWED_VIDEO_MIME_TYPES)
