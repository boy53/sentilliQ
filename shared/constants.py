"""Shared domain constants and input guardrails across backend and AI modules."""

MIN_TEXT_CHARS: int = 50
MAX_TEXT_CHARS: int = 10_000
MIN_NLP_ALPHA_TOKENS: int = 15

MAX_IMAGE_SIZE_BYTES: int = 10 * 1024 * 1024
MAX_VIDEO_SIZE_BYTES: int = 50 * 1024 * 1024
MAX_VIDEO_DURATION_SECONDS: int = 300

VIDEO_SAMPLE_FPS: int = 1
MAX_VIDEO_KEYFRAMES: int = 30

MIN_OCR_CONFIDENCE: float = 0.65
OCR_DEDUP_SIMILARITY_THRESHOLD: float = 0.85

ALLOWED_IMAGE_MIME_TYPES: frozenset[str] = frozenset(
    {
        "image/jpeg",
        "image/png",
        "image/webp",
    }
)

ALLOWED_VIDEO_MIME_TYPES: frozenset[str] = frozenset(
    {
        "video/mp4",
        "video/webm",
    }
)
