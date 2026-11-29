"""Upload constraint definitions, sanitization helpers, and bounded stream readers."""

import re
import unicodedata
from collections.abc import Collection
from dataclasses import dataclass
from pathlib import Path
from typing import TYPE_CHECKING

from fastapi import UploadFile

from app.schemas.errors import ValidationIssue
from shared.constants import ALLOWED_IMAGE_MIME_TYPES, ALLOWED_VIDEO_MIME_TYPES
from shared.contracts import ErrorCode

if TYPE_CHECKING:
    from app.core.config import Settings

_MAX_SOURCE_CONTEXT_CHARS = 500
_UNSAFE_FILENAME_CHARS_RE = re.compile(r'[<>:"/\\|?*]')
_SAFE_EXTENSION_RE = re.compile(r"^\.[a-z0-9]{1,10}$")
_WINDOWS_RESERVED_STEMS = frozenset(
    {
        "con",
        "prn",
        "aux",
        "nul",
        "com1",
        "com2",
        "com3",
        "com4",
        "com5",
        "com6",
        "com7",
        "com8",
        "com9",
        "lpt1",
        "lpt2",
        "lpt3",
        "lpt4",
        "lpt5",
        "lpt6",
        "lpt7",
        "lpt8",
        "lpt9",
    }
)


def reject_null_bytes(value: str | None, *, field_name: str) -> str | None:
    """Reject strings containing NUL bytes before database or filesystem handling."""
    if value is not None and "\x00" in value:
        from app.core.exceptions import AppError

        raise AppError(
            error_code=ErrorCode.VALIDATION_ERROR,
            status_code=422,
            message=f"Field '{field_name}' must not contain NUL bytes.",
            issues=[
                ValidationIssue(
                    field=field_name,
                    message="NUL bytes are not allowed.",
                    code="null_byte_forbidden",
                )
            ],
        )
    return value


def normalize_source_context(source_context: str | None) -> str | None:
    """Validate and trim optional source_context to a 500-character non-empty cap."""
    reject_null_bytes(source_context, field_name="source_context")
    if source_context is None:
        return None
    cleaned = source_context.strip()
    if not cleaned:
        return None
    if len(cleaned) > _MAX_SOURCE_CONTEXT_CHARS:
        from app.core.exceptions import AppError

        raise AppError(
            error_code=ErrorCode.VALIDATION_ERROR,
            status_code=422,
            message=f"source_context must not exceed {_MAX_SOURCE_CONTEXT_CHARS} characters.",
            issues=[
                ValidationIssue(
                    field="source_context",
                    message=f"Maximum length is {_MAX_SOURCE_CONTEXT_CHARS} characters.",
                    code="string_too_long",
                )
            ],
        )
    return cleaned


def sanitize_upload_filename(
    filename: str | None,
    *,
    default_stem: str = "upload",
    mime_type: str | None = None,
) -> str:
    """Strip path traversal, control bytes, ADS tags, and Windows device names."""
    from app.services.media_staging import sanitize_extension_for_mime

    raw = filename or ""
    stripped_ctrl = "".join(ch for ch in raw if ch != "\x00" and unicodedata.category(ch)[0] != "C")
    normalized_slashes = stripped_ctrl.replace("\\", "/")
    segments = [seg for seg in normalized_slashes.split("/") if seg and seg not in {".", ".."}]
    last_segment = segments[-1] if segments else ""
    without_ads = last_segment.split(":", 1)[0]
    cleaned = _UNSAFE_FILENAME_CHARS_RE.sub("_", without_ads)
    cleaned = re.sub(r"\s+", " ", cleaned).strip(" .")

    if cleaned:
        candidate_path = Path(cleaned)
        raw_stem = candidate_path.stem.strip(" ._")
        raw_ext = candidate_path.suffix.lower()
    else:
        raw_stem = ""
        raw_ext = ""

    if mime_type is not None:
        ext = sanitize_extension_for_mime(mime_type)
    elif raw_ext and _SAFE_EXTENSION_RE.fullmatch(raw_ext):
        ext = raw_ext
    else:
        ext = ".bin"

    stem = raw_stem
    if (
        not stem
        or stem.lower() in _WINDOWS_RESERVED_STEMS
        or stem.split(".", 1)[0].lower() in _WINDOWS_RESERVED_STEMS
    ):
        stem = default_stem

    max_stem_len = max(1, 255 - len(ext))
    return f"{stem[:max_stem_len]}{ext}"


@dataclass(frozen=True, slots=True)
class UploadLimits:
    """Resolved upload size, duration, and MIME type constraints."""

    max_image_size_bytes: int
    max_video_size_bytes: int
    max_request_body_bytes: int
    max_video_duration_seconds: int
    upload_chunk_size_bytes: int
    allowed_image_mime_types: tuple[str, ...]
    allowed_video_mime_types: tuple[str, ...]


def build_upload_limits(settings: "Settings") -> UploadLimits:
    """Construct an UploadLimits snapshot from runtime settings and shared constants."""
    return UploadLimits(
        max_image_size_bytes=settings.max_image_upload_bytes,
        max_video_size_bytes=settings.max_video_upload_bytes,
        max_request_body_bytes=settings.max_request_body_bytes,
        max_video_duration_seconds=settings.max_video_duration_seconds,
        upload_chunk_size_bytes=settings.upload_chunk_size_bytes,
        allowed_image_mime_types=tuple(sorted(ALLOWED_IMAGE_MIME_TYPES)),
        allowed_video_mime_types=tuple(sorted(ALLOWED_VIDEO_MIME_TYPES)),
    )


def validate_content_type(
    content_type: str | None,
    allowed_mime_types: Collection[str],
) -> str:
    """Normalize and validate an uploaded file's MIME content type."""
    from app.core.exceptions import UnsupportedMediaTypeError

    normalized = (content_type or "").split(";", 1)[0].strip().lower()
    allowed = {mime.lower() for mime in allowed_mime_types}
    if not normalized or normalized not in allowed:
        allowed_str = ", ".join(sorted(allowed))
        raise UnsupportedMediaTypeError(
            message=f"Unsupported media type '{normalized or 'unknown'}'. Allowed: {allowed_str}.",
            details={
                "received_content_type": normalized or None,
                "allowed_content_types": allowed_str,
            },
        )
    return normalized


async def read_upload_with_limit(
    upload_file: UploadFile,
    *,
    max_bytes: int,
    chunk_size: int = 1024 * 1024,
) -> bytes:
    """Read an UploadFile in chunks, enforcing non-empty and maximum byte limits."""
    from app.core.exceptions import AppError, PayloadTooLargeError

    chunks: list[bytes] = []
    total_bytes = 0
    while True:
        chunk = await upload_file.read(chunk_size)
        if not chunk:
            break
        total_bytes += len(chunk)
        if total_bytes > max_bytes:
            raise PayloadTooLargeError(max_bytes=max_bytes, received_bytes=total_bytes)
        chunks.append(chunk)

    if total_bytes == 0:
        raise AppError(
            error_code=ErrorCode.VALIDATION_ERROR,
            status_code=422,
            message="Uploaded file must not be empty.",
        )

    return b"".join(chunks)
