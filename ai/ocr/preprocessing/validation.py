"""Magic-byte validation, dimension caps, and safe RGB image loading for OCR."""

from dataclasses import dataclass
from pathlib import Path

import numpy as np

from ai.ocr.config import OCRConfig
from shared.constants import ALLOWED_IMAGE_MIME_TYPES
from shared.contracts.enums import ErrorCode
from shared.exceptions import MediaValidationError


class OCRValidationError(MediaValidationError):
    """Typed OCR media validation error carrying a canonical ErrorCode."""

    def __init__(self, message: str, *, error_code: ErrorCode = ErrorCode.VALIDATION_ERROR) -> None:
        super().__init__(message)
        self.error_code = error_code


class OCRMediaTooLargeError(OCRValidationError):
    """Raised when an image or video exceeds configured byte or pixel caps."""

    def __init__(self, message: str) -> None:
        super().__init__(message, error_code=ErrorCode.PAYLOAD_TOO_LARGE)


class OCRUnsupportedFormatError(OCRValidationError):
    """Raised when media MIME type or container signature is unsupported."""

    def __init__(self, message: str) -> None:
        super().__init__(message, error_code=ErrorCode.UNSUPPORTED_MEDIA_TYPE)


class OCRSignatureMismatchError(OCRValidationError):
    """Raised when file magic bytes disagree with declared MIME type."""

    def __init__(self, message: str) -> None:
        super().__init__(message, error_code=ErrorCode.MEDIA_SIGNATURE_MISMATCH)


class OCRVideoDurationExceededError(OCRValidationError):
    """Raised when probed video duration exceeds configured maximum seconds."""

    def __init__(self, message: str) -> None:
        super().__init__(message, error_code=ErrorCode.VIDEO_DURATION_EXCEEDED)


class OCRCorruptMediaError(OCRValidationError):
    """Raised when an image or video cannot be decoded cleanly."""

    def __init__(self, message: str) -> None:
        super().__init__(message, error_code=ErrorCode.VALIDATION_ERROR)


@dataclass(frozen=True, slots=True)
class ValidatedOCRImage:
    """Validated still-image file attributes for OCR processing."""

    path: Path
    mime_type: str
    size_bytes: int
    width: int
    height: int


def detect_image_mime_from_bytes(header: bytes) -> str | None:
    """Sniff JPEG, PNG, or WebP MIME type from leading file magic bytes."""
    if header.startswith(b"\xff\xd8\xff"):
        return "image/jpeg"
    if header.startswith(b"\x89PNG\r\n\x1a\n"):
        return "image/png"
    if len(header) >= 12 and header[:4] == b"RIFF" and header[8:12] == b"WEBP":
        return "image/webp"
    return None


def detect_video_mime_from_bytes(header: bytes) -> str | None:
    """Sniff MP4 or WebM MIME type from leading container magic bytes."""
    if len(header) >= 12 and header[4:8] == b"ftyp":
        return "video/mp4"
    if header.startswith(b"\x1a\x45\xdf\xa3"):
        return "video/webm"
    return None


def normalize_declared_mime(declared_mime_type: str | None) -> str | None:
    """Strip parameters and lowercase a declared MIME type string."""
    if not declared_mime_type:
        return None
    cleaned = declared_mime_type.split(";", 1)[0].strip().lower()
    return cleaned or None


def read_header_bytes(path: Path, count: int = 32) -> bytes:
    """Read leading header bytes from disk without loading the full payload."""
    with path.open("rb") as handle:
        return handle.read(count)


def validate_ocr_image_file(
    path: Path,
    *,
    config: OCRConfig | None = None,
    declared_mime_type: str | None = None,
) -> ValidatedOCRImage:
    """Validate file existence, byte cap, magic bytes, pixel bounds, and Pillow decode."""
    from PIL import Image, UnidentifiedImageError

    cfg = config or OCRConfig()
    resolved = Path(path)
    if not resolved.is_file():
        raise OCRCorruptMediaError(f"Image file does not exist: '{resolved}'.")

    size_bytes = resolved.stat().st_size
    if size_bytes <= 0:
        raise OCRCorruptMediaError("Image file must not be empty.")
    if size_bytes > cfg.max_image_bytes:
        raise OCRMediaTooLargeError(
            f"Image size {size_bytes} bytes exceeds limit of {cfg.max_image_bytes} bytes."
        )

    header = read_header_bytes(resolved, 32)
    detected_mime = detect_image_mime_from_bytes(header)
    normalized_declared = normalize_declared_mime(declared_mime_type)

    if normalized_declared is not None:
        if normalized_declared not in ALLOWED_IMAGE_MIME_TYPES:
            raise OCRUnsupportedFormatError(
                f"Unsupported declared image MIME type '{normalized_declared}'."
            )
        if detected_mime is None or detected_mime != normalized_declared:
            raise OCRSignatureMismatchError(
                f"File magic bytes ({detected_mime or 'unknown'}) do not match "
                f"declared MIME type '{normalized_declared}'."
            )

    if detected_mime is None or detected_mime not in ALLOWED_IMAGE_MIME_TYPES:
        raise OCRUnsupportedFormatError("Unsupported or unrecognized image container signature.")

    try:
        with Image.open(resolved) as img:
            img.verify()
        with Image.open(resolved) as img_check:
            width, height = img_check.size
            if (
                width < cfg.min_image_dim
                or height < cfg.min_image_dim
                or width > cfg.max_image_dim
                or height > cfg.max_image_dim
            ):
                raise OCRCorruptMediaError(
                    f"Image dimensions {width}x{height} outside allowed bounds "
                    f"[{cfg.min_image_dim}, {cfg.max_image_dim}]."
                )
            if width * height > cfg.max_image_pixels:
                raise OCRMediaTooLargeError(
                    f"Image pixel count {width * height} exceeds limit of {cfg.max_image_pixels}."
                )
            img_check.load()
    except OCRValidationError:
        raise
    except Image.DecompressionBombError as exc:
        raise OCRMediaTooLargeError(f"Image exceeds decompression pixel limit: {exc}") from exc
    except (UnidentifiedImageError, OSError, ValueError) as exc:
        raise OCRCorruptMediaError(f"Corrupt or unreadable image file: {exc}") from exc

    return ValidatedOCRImage(
        path=resolved,
        mime_type=detected_mime,
        size_bytes=size_bytes,
        width=width,
        height=height,
    )


def load_ocr_rgb_image(
    path: Path,
    *,
    config: OCRConfig | None = None,
    declared_mime_type: str | None = None,
) -> np.ndarray:
    """Validate an image on disk and load an EXIF-oriented RGB uint8 ndarray."""
    from PIL import Image, ImageOps

    validated = validate_ocr_image_file(
        path,
        config=config,
        declared_mime_type=declared_mime_type,
    )
    with Image.open(validated.path) as img:
        oriented = ImageOps.exif_transpose(img).convert("RGB")
        return np.asarray(oriented, dtype=np.uint8)
