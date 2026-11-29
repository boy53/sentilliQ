"""Upload constraint and validated file upload dependency providers."""

from typing import Annotated

from fastapi import Depends, File, UploadFile

from app.dependencies.settings import SettingsDep
from app.utils.uploads import (
    UploadLimits,
    build_upload_limits,
    read_upload_with_limit,
    validate_content_type,
)


def get_upload_limits_dep(settings: SettingsDep) -> UploadLimits:
    """Resolve current upload constraints from application settings."""
    return build_upload_limits(settings)


UploadLimitsDep = Annotated[UploadLimits, Depends(get_upload_limits_dep)]


async def validate_image_upload(
    limits: UploadLimitsDep,
    file: Annotated[UploadFile, File(...)],
) -> bytes:
    """Validate MIME type and read an uploaded image within configured byte limits."""
    validate_content_type(file.content_type, limits.allowed_image_mime_types)
    return await read_upload_with_limit(
        file,
        max_bytes=limits.max_image_size_bytes,
        chunk_size=limits.upload_chunk_size_bytes,
    )


async def validate_video_upload(
    limits: UploadLimitsDep,
    file: Annotated[UploadFile, File(...)],
) -> bytes:
    """Validate MIME type and read an uploaded video within configured byte limits."""
    validate_content_type(file.content_type, limits.allowed_video_mime_types)
    return await read_upload_with_limit(
        file,
        max_bytes=limits.max_video_size_bytes,
        chunk_size=limits.upload_chunk_size_bytes,
    )
