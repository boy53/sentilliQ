"""Repository for externalized UploadedFileMetadata records (no binary blobs)."""

from uuid import UUID

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.exceptions import PayloadTooLargeError
from app.db.models import UploadedFileMetadata
from app.repositories.base import BaseRepository
from app.utils.datetime import utc_now
from shared.constants import MAX_VIDEO_SIZE_BYTES
from shared.exceptions import InputValidationError

_ALLOWED_STORAGE_BACKENDS = frozenset({"local", "s3"})


def _validate_external_storage_key(key: str, *, field_name: str) -> str:
    cleaned = key.strip()
    if not cleaned:
        raise InputValidationError(f"{field_name} must not be empty.")
    if cleaned.lower().startswith("data:"):
        raise InputValidationError(
            f"{field_name} must reference external storage, not an inline data URI."
        )
    return cleaned


class UploadedFileMetadataRepository(BaseRepository):
    """Data-access operations for uploaded_file_metadata pointers."""

    def __init__(self, db: Session) -> None:
        super().__init__(db=db)

    def create(
        self,
        *,
        analysis_id: UUID,
        original_filename: str,
        storage_key: str,
        mime_type: str,
        size_bytes: int,
        sha256: str,
        storage_backend: str = "local",
        width: int | None = None,
        height: int | None = None,
        duration_seconds: float | None = None,
        ela_storage_key: str | None = None,
    ) -> UploadedFileMetadata:
        """Persist validated metadata and external storage pointer for an uploaded file."""
        if storage_backend not in _ALLOWED_STORAGE_BACKENDS:
            raise InputValidationError(
                f"Unsupported storage_backend '{storage_backend}'. Allowed: local, s3."
            )
        if size_bytes <= 0:
            raise InputValidationError("Uploaded file size_bytes must be positive.")
        if size_bytes > MAX_VIDEO_SIZE_BYTES:
            raise PayloadTooLargeError(max_bytes=MAX_VIDEO_SIZE_BYTES, received_bytes=size_bytes)

        validated_key = _validate_external_storage_key(storage_key, field_name="storage_key")
        validated_ela_key = (
            _validate_external_storage_key(ela_storage_key, field_name="ela_storage_key")
            if ela_storage_key is not None
            else None
        )

        with self._db_op() as session:
            record = UploadedFileMetadata(
                analysis_id=analysis_id,
                original_filename=original_filename[:255],
                storage_backend=storage_backend,
                storage_key=validated_key,
                mime_type=mime_type,
                size_bytes=size_bytes,
                sha256=sha256,
                width=width,
                height=height,
                duration_seconds=duration_seconds,
                ela_storage_key=validated_ela_key,
            )
            session.add(record)
            session.flush()
            return record

    def get_by_analysis_id(self, analysis_id: UUID) -> UploadedFileMetadata | None:
        """Fetch file metadata linked to a given Analysis."""
        with self._db_op() as session:
            stmt = select(UploadedFileMetadata).where(
                UploadedFileMetadata.analysis_id == analysis_id
            )
            return session.scalar(stmt)

    def get_by_storage_key(self, storage_key: str) -> UploadedFileMetadata | None:
        """Fetch file metadata by external storage key."""
        with self._db_op() as session:
            stmt = select(UploadedFileMetadata).where(
                UploadedFileMetadata.storage_key == storage_key
            )
            return session.scalar(stmt)

    def list_by_sha256(self, sha256: str) -> list[UploadedFileMetadata]:
        """Return all uploaded file metadata records sharing a SHA-256 digest."""
        with self._db_op() as session:
            stmt = (
                select(UploadedFileMetadata)
                .where(UploadedFileMetadata.sha256 == sha256)
                .order_by(UploadedFileMetadata.created_at.desc())
            )
            return list(session.scalars(stmt).all())

    def update_ela_storage_key(
        self,
        analysis_id: UUID,
        ela_storage_key: str,
    ) -> UploadedFileMetadata | None:
        """Attach the generated ELA heatmap storage key to existing file metadata."""
        validated_ela_key = _validate_external_storage_key(
            ela_storage_key,
            field_name="ela_storage_key",
        )
        with self._db_op() as session:
            stmt = select(UploadedFileMetadata).where(
                UploadedFileMetadata.analysis_id == analysis_id
            )
            record = session.scalar(stmt)
            if record is None:
                return None
            record.ela_storage_key = validated_ela_key
            record.updated_at = utc_now()
            session.flush()
            return record
