"""Safe media upload inspection, temporary staging, and cleanup utilities."""

import shutil
import tempfile
from collections.abc import Iterator
from contextlib import contextmanager
from hashlib import sha256
from io import BytesIO
from pathlib import Path
from uuid import UUID

from app.core.exceptions import (
    AppError,
    MediaSignatureMismatchError,
    PayloadTooLargeError,
    UnsupportedMediaTypeError,
)
from shared.constants import ALLOWED_IMAGE_MIME_TYPES, ALLOWED_VIDEO_MIME_TYPES
from shared.contracts.enums import ErrorCode, InputType

_MIME_EXTENSIONS: dict[str, str] = {
    "image/jpeg": ".jpg",
    "image/png": ".png",
    "image/webp": ".webp",
    "video/mp4": ".mp4",
    "video/webm": ".webm",
}

_MIN_IMAGE_DIM = 16
_MAX_IMAGE_DIM = 8192
_MAX_IMAGE_PIXELS = 25_000_000


def sanitize_extension_for_mime(mime_type: str) -> str:
    """Return a canonical safe file suffix from an allowlisted MIME type."""
    ext = _MIME_EXTENSIONS.get(mime_type)
    if ext is None:
        raise UnsupportedMediaTypeError(message=f"Unsupported MIME type '{mime_type}'.")
    return ext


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


def compute_submission_sha256(
    *,
    input_type: InputType,
    text: str | None = None,
    media_bytes: bytes | None = None,
) -> str:
    """Compute a 64-character lowercase SHA-256 digest for submission deduplication."""
    digest = sha256()
    digest.update(input_type.value.encode("utf-8"))
    digest.update(b"\x00")
    normalized_text = " ".join((text or "").split()).strip()
    digest.update(normalized_text.encode("utf-8"))
    digest.update(b"\x00")
    if media_bytes:
        digest.update(media_bytes)
    return digest.hexdigest()


def verify_and_inspect_image_bytes(
    data: bytes,
    *,
    declared_mime: str,
    max_bytes: int,
) -> tuple[int, int]:
    """Validate image byte size, magic-byte container signature, and Pillow dimensions."""
    if len(data) == 0:
        raise AppError(
            error_code=ErrorCode.VALIDATION_ERROR,
            status_code=422,
            message="Uploaded image must not be empty.",
        )
    if len(data) > max_bytes:
        raise PayloadTooLargeError(max_bytes=max_bytes, received_bytes=len(data))
    if declared_mime not in ALLOWED_IMAGE_MIME_TYPES:
        raise UnsupportedMediaTypeError(message=f"Unsupported image MIME type '{declared_mime}'.")

    detected = detect_image_mime_from_bytes(data[:32])
    if detected is None or detected != declared_mime:
        raise MediaSignatureMismatchError(
            message=(
                f"Image signature ({detected or 'unknown'}) does not match "
                f"declared MIME '{declared_mime}'."
            ),
            details={"detected_mime": detected, "declared_mime": declared_mime},
        )

    # Lazy-import Pillow so importing app.main does not load image decoders at boot.
    from PIL import Image, UnidentifiedImageError

    try:
        with Image.open(BytesIO(data)) as img:
            img.verify()
        with Image.open(BytesIO(data)) as img_check:
            width, height = img_check.size
            if (
                width < _MIN_IMAGE_DIM
                or height < _MIN_IMAGE_DIM
                or width > _MAX_IMAGE_DIM
                or height > _MAX_IMAGE_DIM
            ):
                raise AppError(
                    error_code=ErrorCode.VALIDATION_ERROR,
                    status_code=422,
                    message=(
                        f"Image dimensions {width}x{height} outside allowed bounds "
                        f"[{_MIN_IMAGE_DIM}, {_MAX_IMAGE_DIM}]."
                    ),
                )
            if width * height > _MAX_IMAGE_PIXELS:
                raise PayloadTooLargeError(
                    max_bytes=max_bytes,
                    received_bytes=len(data),
                    message="Uploaded image exceeds maximum allowed pixel count.",
                )
            img_check.load()
    except AppError:
        raise
    except Image.DecompressionBombError as exc:
        raise PayloadTooLargeError(
            max_bytes=max_bytes,
            received_bytes=len(data),
            message="Uploaded image exceeds decompression pixel limits.",
        ) from exc
    except (UnidentifiedImageError, OSError, ValueError) as exc:
        raise AppError(
            error_code=ErrorCode.VALIDATION_ERROR,
            status_code=422,
            message=f"Uploaded image is corrupt or unreadable: {exc}",
        ) from exc

    return int(width), int(height)


def verify_video_magic_bytes(
    data: bytes,
    *,
    declared_mime: str,
    max_bytes: int,
) -> None:
    """Validate video byte cap and container signature prior to staging/probing."""
    if len(data) == 0:
        raise AppError(
            error_code=ErrorCode.VALIDATION_ERROR,
            status_code=422,
            message="Uploaded video must not be empty.",
        )
    if len(data) > max_bytes:
        raise PayloadTooLargeError(max_bytes=max_bytes, received_bytes=len(data))
    if declared_mime not in ALLOWED_VIDEO_MIME_TYPES:
        raise UnsupportedMediaTypeError(message=f"Unsupported video MIME type '{declared_mime}'.")

    detected = detect_video_mime_from_bytes(data[:32])
    if detected is None or detected != declared_mime:
        raise MediaSignatureMismatchError(
            message=(
                f"Video container signature ({detected or 'unknown'}) does not match "
                f"declared MIME '{declared_mime}'."
            ),
            details={"detected_mime": detected, "declared_mime": declared_mime},
        )


@contextmanager
def staged_media_workspace(
    data: bytes,
    *,
    mime_type: str,
    file_stem: str,
) -> Iterator[tuple[Path, Path]]:
    """Write uploaded bytes into an isolated temp workspace and always delete it on exit."""
    ext = sanitize_extension_for_mime(mime_type)
    tmp_root = Path(tempfile.mkdtemp(prefix="misinfo_stage_"))
    try:
        staged_path = tmp_root / f"{file_stem}{ext}"
        artifact_dir = tmp_root / "artifacts"
        artifact_dir.mkdir(parents=True, exist_ok=True)
        staged_path.write_bytes(data)
        yield staged_path, artifact_dir
    finally:
        shutil.rmtree(tmp_root, ignore_errors=True)


def persist_ela_artifact(
    temp_ela_path: Path | None,
    *,
    media_storage_dir: Path,
    analysis_id: UUID,
) -> tuple[str | None, str | None]:
    """Copy a generated ELA PNG heatmap from temp staging into media storage."""
    if temp_ela_path is None or not temp_ela_path.is_file():
        return None, None
    ela_dir = media_storage_dir / "ela"
    ela_dir.mkdir(parents=True, exist_ok=True)
    target = ela_dir / f"{analysis_id}.png"
    shutil.copy2(temp_ela_path, target)
    storage_key = f"ela/{analysis_id}.png"
    public_url = f"/media/ela/{analysis_id}.png"
    return storage_key, public_url


def cleanup_persisted_artifacts(
    *,
    media_storage_dir: Path,
    analysis_id: UUID,
) -> None:
    """Delete persisted derivative artifacts (e.g. ELA PNG) when an analysis is deleted."""
    ela_file = media_storage_dir / "ela" / f"{analysis_id}.png"
    if ela_file.is_file():
        ela_file.unlink(missing_ok=True)
    frames_dir = media_storage_dir / "frames" / str(analysis_id)
    if frames_dir.is_dir():
        shutil.rmtree(frames_dir, ignore_errors=True)
