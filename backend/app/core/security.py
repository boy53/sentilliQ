"""Media and upload validation constraints exposed from settings and shared constants."""

from app.core.config import Settings
from shared.constants import (
    ALLOWED_IMAGE_MIME_TYPES,
    ALLOWED_VIDEO_MIME_TYPES,
    MAX_IMAGE_SIZE_BYTES,
    MAX_VIDEO_DURATION_SECONDS,
    MAX_VIDEO_SIZE_BYTES,
)


def get_upload_limits(settings: Settings | None = None) -> dict[str, object]:
    """Return configured ingestion limits derived from runtime settings and shared constants."""
    max_image = settings.max_image_upload_bytes if settings is not None else MAX_IMAGE_SIZE_BYTES
    max_video = settings.max_video_upload_bytes if settings is not None else MAX_VIDEO_SIZE_BYTES
    max_duration = (
        settings.max_video_duration_seconds if settings is not None else MAX_VIDEO_DURATION_SECONDS
    )
    return {
        "max_image_size_bytes": max_image,
        "max_video_size_bytes": max_video,
        "max_video_duration_seconds": max_duration,
        "allowed_image_mime_types": sorted(ALLOWED_IMAGE_MIME_TYPES),
        "allowed_video_mime_types": sorted(ALLOWED_VIDEO_MIME_TYPES),
    }
