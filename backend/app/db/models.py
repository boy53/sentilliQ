"""SQLAlchemy declarative base and ORM models for multimodal analyses."""

from datetime import UTC, datetime
from enum import StrEnum
from typing import Any
from uuid import UUID, uuid4

import sqlalchemy as sa
from sqlalchemy import (
    JSON,
    BigInteger,
    Boolean,
    CheckConstraint,
    DateTime,
    Float,
    ForeignKey,
    Index,
    Integer,
    MetaData,
    String,
    Text,
    TypeDecorator,
    UniqueConstraint,
    Uuid,
    func,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, relationship

from app.utils.datetime import utc_now
from shared.constants import MAX_TEXT_CHARS, MAX_VIDEO_DURATION_SECONDS, MAX_VIDEO_SIZE_BYTES
from shared.contracts.base import SCHEMA_VERSION
from shared.contracts.enums import (
    AnalysisStatus,
    ConfidenceLevel,
    ErrorCode,
    GeocoderProvider,
    InputType,
    LocationEntityType,
    LocationProvenance,
    ModalityName,
    ModelRuntime,
    ModuleStatus,
    PipelineStage,
    RiskTier,
)

NAMING_CONVENTION: dict[str, str] = {
    "ix": "ix_%(column_0_label)s",
    "uq": "uq_%(table_name)s_%(column_0_name)s",
    "ck": "ck_%(table_name)s_%(constraint_name)s",
    "fk": "fk_%(table_name)s_%(column_0_name)s_%(referred_table_name)s",
    "pk": "pk_%(table_name)s",
}


class UTCDateTime(TypeDecorator[datetime]):
    """Timezone-aware UTC DateTime normalized consistently across PostgreSQL and SQLite."""

    impl = DateTime(timezone=True)
    cache_ok = True

    def process_bind_param(self, value: datetime | None, dialect: Any) -> datetime | None:
        if value is None:
            return None
        if value.tzinfo is None:
            return value.replace(tzinfo=UTC)
        return value.astimezone(UTC)

    def process_result_value(self, value: datetime | None, dialect: Any) -> datetime | None:
        if value is None:
            return None
        if value.tzinfo is None:
            return value.replace(tzinfo=UTC)
        return value.astimezone(UTC)


JSONBPayload = JSON().with_variant(JSONB(astext_type=Text()), "postgresql")


def _str_enum_type(enum_cls: type[StrEnum], length: int = 32) -> sa.Enum:
    """Create a portable VARCHAR + CHECK constraint enum mapped to StrEnum values."""
    return sa.Enum(
        enum_cls,
        native_enum=False,
        create_constraint=True,
        validate_strings=True,
        length=length,
        values_callable=lambda cls: [member.value for member in cls],
    )


class Base(DeclarativeBase):
    """Base class for all SQLAlchemy ORM models."""

    metadata = MetaData(naming_convention=NAMING_CONVENTION)


class Account(Base):
    __tablename__ = "accounts"

    id: Mapped[UUID] = mapped_column(sa.Uuid(), primary_key=True, default=uuid4)
    email: Mapped[str] = mapped_column(sa.String(254), unique=True)
    password_hash: Mapped[str] = mapped_column(sa.String(128))


class Workspace(Base):
    __tablename__ = "workspaces"

    id: Mapped[UUID] = mapped_column(sa.Uuid(), primary_key=True, default=uuid4)
    name: Mapped[str] = mapped_column(sa.String(120))


class WorkspaceMembership(Base):
    __tablename__ = "workspace_memberships"
    __table_args__ = (
        sa.CheckConstraint("role IN ('owner', 'admin', 'analyst', 'viewer')", name="role_allowed"),
        Index("ix_workspace_memberships_account_id", "account_id"),
    )

    workspace_id: Mapped[UUID] = mapped_column(sa.ForeignKey("workspaces.id"), primary_key=True)
    account_id: Mapped[UUID] = mapped_column(sa.ForeignKey("accounts.id"), primary_key=True)
    role: Mapped[str] = mapped_column(sa.String(16))


class LoginSession(Base):
    __tablename__ = "login_sessions"
    __table_args__ = (Index("ix_login_sessions_account_id", "account_id"),)

    token_hash: Mapped[str] = mapped_column(sa.String(64), primary_key=True)
    account_id: Mapped[UUID] = mapped_column(sa.ForeignKey("accounts.id"))
    expires_at: Mapped[datetime] = mapped_column(UTCDateTime())


class AccessAudit(Base):
    __tablename__ = "access_audit"
    __table_args__ = (Index("ix_access_audit_workspace_created", "workspace_id", "created_at"),)

    id: Mapped[UUID] = mapped_column(sa.Uuid(), primary_key=True, default=uuid4)
    workspace_id: Mapped[UUID | None] = mapped_column(sa.Uuid())
    actor_id: Mapped[UUID | None] = mapped_column(sa.Uuid())
    target_id: Mapped[UUID | None] = mapped_column(sa.Uuid())
    action: Mapped[str] = mapped_column(sa.String(48))
    request_id: Mapped[str | None] = mapped_column(sa.String(128))
    created_at: Mapped[datetime] = mapped_column(UTCDateTime(), default=utc_now)


class Analysis(Base):
    """Top-level multimodal analysis job, verdict summary, and JSONB report payload."""

    __tablename__ = "analyses"
    __table_args__ = (
        CheckConstraint(
            "progress_percent >= 0 AND progress_percent <= 100",
            name="progress_percent_bounds",
        ),
        CheckConstraint(
            "overall_risk_score IS NULL OR "
            "(overall_risk_score >= 0.0 AND overall_risk_score <= 1.0)",
            name="overall_risk_score_bounds",
        ),
        CheckConstraint(
            "confidence IS NULL OR (confidence >= 0.0 AND confidence <= 1.0)",
            name="confidence_bounds",
        ),
        CheckConstraint(
            "processing_ms IS NULL OR processing_ms >= 0",
            name="processing_ms_non_negative",
        ),
        CheckConstraint(
            "content_sha256 IS NULL OR length(content_sha256) = 64",
            name="content_sha256_len",
        ),
        CheckConstraint(
            f"input_text IS NULL OR length(input_text) <= {MAX_TEXT_CHARS}",
            name="input_text_max_len",
        ),
        CheckConstraint(
            "completed_at IS NULL OR completed_at >= created_at",
            name="completed_after_created",
        ),
        Index("ix_analyses_created_at", "created_at"),
        Index("ix_analyses_status_created_at", "status", "created_at"),
        Index("ix_analyses_input_type_created_at", "input_type", "created_at"),
        Index("ix_analyses_risk_tier_created_at", "risk_tier", "created_at"),
        Index("ix_analyses_access_scope_created_at", "access_scope", "created_at"),
        Index(
            "ix_analyses_sha256_input_type_status",
            "content_sha256",
            "input_type",
            "status",
        ),
    )

    id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid4)
    access_scope: Mapped[str | None] = mapped_column(String(80), nullable=True)
    schema_version: Mapped[str] = mapped_column(String(16), nullable=False, default=SCHEMA_VERSION)
    input_type: Mapped[InputType] = mapped_column(_str_enum_type(InputType, 32), nullable=False)
    status: Mapped[AnalysisStatus] = mapped_column(
        _str_enum_type(AnalysisStatus, 32),
        nullable=False,
        default=AnalysisStatus.QUEUED,
    )
    stage: Mapped[PipelineStage] = mapped_column(
        _str_enum_type(PipelineStage, 32),
        nullable=False,
        default=PipelineStage.QUEUED,
    )
    progress_percent: Mapped[int] = mapped_column(Integer, nullable=False, default=0)

    input_text: Mapped[str | None] = mapped_column(Text, nullable=True)
    source_context: Mapped[str | None] = mapped_column(String(500), nullable=True)
    title_or_snippet: Mapped[str | None] = mapped_column(String(300), nullable=True)
    content_sha256: Mapped[str | None] = mapped_column(String(64), nullable=True)
    cached: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)

    overall_risk_score: Mapped[float | None] = mapped_column(Float, nullable=True)
    risk_tier: Mapped[RiskTier | None] = mapped_column(_str_enum_type(RiskTier, 32), nullable=True)
    confidence: Mapped[float | None] = mapped_column(Float, nullable=True)
    confidence_level: Mapped[ConfidenceLevel | None] = mapped_column(
        _str_enum_type(ConfidenceLevel, 32),
        nullable=True,
    )

    fusion_payload: Mapped[dict[str, Any] | None] = mapped_column(JSONBPayload, nullable=True)
    report_payload: Mapped[dict[str, Any] | None] = mapped_column(JSONBPayload, nullable=True)

    error_code: Mapped[ErrorCode | None] = mapped_column(
        _str_enum_type(ErrorCode, 64),
        nullable=True,
    )
    error_message: Mapped[str | None] = mapped_column(String(1000), nullable=True)
    error_payload: Mapped[dict[str, Any] | None] = mapped_column(JSONBPayload, nullable=True)
    processing_ms: Mapped[int | None] = mapped_column(Integer, nullable=True)

    created_at: Mapped[datetime] = mapped_column(
        UTCDateTime,
        nullable=False,
        default=utc_now,
        server_default=func.now(),
    )
    updated_at: Mapped[datetime] = mapped_column(
        UTCDateTime,
        nullable=False,
        default=utc_now,
        onupdate=utc_now,
        server_default=func.now(),
    )
    completed_at: Mapped[datetime | None] = mapped_column(UTCDateTime, nullable=True)

    uploaded_file: Mapped["UploadedFileMetadata | None"] = relationship(
        back_populates="analysis",
        uselist=False,
        cascade="all, delete-orphan",
        passive_deletes=True,
    )
    module_results: Mapped[list["ModuleResult"]] = relationship(
        back_populates="analysis",
        cascade="all, delete-orphan",
        passive_deletes=True,
    )
    extracted_locations: Mapped[list["ExtractedLocation"]] = relationship(
        back_populates="analysis",
        cascade="all, delete-orphan",
        passive_deletes=True,
    )


class ModuleResult(Base):
    """Per-modality analytical output persisted independently for an Analysis."""

    __tablename__ = "module_results"
    __table_args__ = (
        UniqueConstraint("analysis_id", "module_name", name="uq_module_results_analysis_module"),
        CheckConstraint(
            "risk_score IS NULL OR (risk_score >= 0.0 AND risk_score <= 1.0)",
            name="risk_score_bounds",
        ),
        CheckConstraint(
            "confidence IS NULL OR (confidence >= 0.0 AND confidence <= 1.0)",
            name="confidence_bounds",
        ),
        CheckConstraint(
            "processing_ms IS NULL OR processing_ms >= 0",
            name="processing_ms_non_negative",
        ),
        CheckConstraint(
            "(status IN ('success', 'low_confidence')) OR "
            "(confidence IS NULL AND risk_score IS NULL)",
            name="non_predictive_null_scores",
        ),
        Index("ix_module_results_analysis_id", "analysis_id"),
        Index("ix_module_results_module_status", "module_name", "status"),
    )

    id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid4)
    analysis_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("analyses.id", ondelete="CASCADE"),
        nullable=False,
    )
    module_name: Mapped[ModalityName] = mapped_column(
        _str_enum_type(ModalityName, 32),
        nullable=False,
    )
    status: Mapped[ModuleStatus] = mapped_column(_str_enum_type(ModuleStatus, 32), nullable=False)
    status_reason: Mapped[str | None] = mapped_column(String(500), nullable=True)

    risk_score: Mapped[float | None] = mapped_column(Float, nullable=True)
    confidence: Mapped[float | None] = mapped_column(Float, nullable=True)
    confidence_level: Mapped[ConfidenceLevel | None] = mapped_column(
        _str_enum_type(ConfidenceLevel, 32),
        nullable=True,
    )

    model_id: Mapped[str | None] = mapped_column(String(128), nullable=True)
    model_version: Mapped[str | None] = mapped_column(String(64), nullable=True)
    runtime: Mapped[ModelRuntime | None] = mapped_column(
        _str_enum_type(ModelRuntime, 32),
        nullable=True,
    )
    processing_ms: Mapped[int | None] = mapped_column(Integer, nullable=True)

    result_payload: Mapped[dict[str, Any]] = mapped_column(
        JSONBPayload,
        nullable=False,
        default=dict,
    )
    warnings: Mapped[list[str]] = mapped_column(JSONBPayload, nullable=False, default=list)

    error_code: Mapped[ErrorCode | None] = mapped_column(
        _str_enum_type(ErrorCode, 64),
        nullable=True,
    )
    error_message: Mapped[str | None] = mapped_column(String(1000), nullable=True)

    created_at: Mapped[datetime] = mapped_column(
        UTCDateTime,
        nullable=False,
        default=utc_now,
        server_default=func.now(),
    )
    updated_at: Mapped[datetime] = mapped_column(
        UTCDateTime,
        nullable=False,
        default=utc_now,
        onupdate=utc_now,
        server_default=func.now(),
    )

    analysis: Mapped[Analysis] = relationship(back_populates="module_results")


class ExtractedLocation(Base):
    """Normalized geospatial entity coordinates linked to an Analysis."""

    __tablename__ = "extracted_locations"
    __table_args__ = (
        CheckConstraint(
            "latitude >= -90.0 AND latitude <= 90.0",
            name="latitude_wgs84_bounds",
        ),
        CheckConstraint(
            "longitude >= -180.0 AND longitude <= 180.0",
            name="longitude_wgs84_bounds",
        ),
        CheckConstraint(
            "confidence >= 0.0 AND confidence <= 1.0",
            name="confidence_bounds",
        ),
        CheckConstraint(
            "country_code IS NULL OR length(country_code) = 2",
            name="country_code_iso2_len",
        ),
        CheckConstraint("length(trim(surface_form)) >= 1", name="surface_form_non_empty"),
        CheckConstraint("length(trim(resolved_name)) >= 1", name="resolved_name_non_empty"),
        Index("ix_extracted_locations_analysis_id", "analysis_id"),
        Index("ix_extracted_locations_lat_lon", "latitude", "longitude"),
        Index("ix_extracted_locations_country_code", "country_code"),
        Index("ix_extracted_locations_provenance", "provenance"),
    )

    id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid4)
    analysis_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("analyses.id", ondelete="CASCADE"),
        nullable=False,
    )

    surface_form: Mapped[str] = mapped_column(String(255), nullable=False)
    resolved_name: Mapped[str] = mapped_column(String(500), nullable=False)
    entity_type: Mapped[LocationEntityType] = mapped_column(
        _str_enum_type(LocationEntityType, 32),
        nullable=False,
    )
    provenance: Mapped[LocationProvenance] = mapped_column(
        _str_enum_type(LocationProvenance, 32),
        nullable=False,
    )
    latitude: Mapped[float] = mapped_column(Float, nullable=False)
    longitude: Mapped[float] = mapped_column(Float, nullable=False)
    country_code: Mapped[str | None] = mapped_column(String(2), nullable=True)
    admin_level: Mapped[str | None] = mapped_column(String(100), nullable=True)
    provider: Mapped[GeocoderProvider] = mapped_column(
        _str_enum_type(GeocoderProvider, 32),
        nullable=False,
    )
    confidence: Mapped[float] = mapped_column(Float, nullable=False)
    context_snippet: Mapped[str | None] = mapped_column(String(500), nullable=True)
    ambiguity_note: Mapped[str | None] = mapped_column(String(500), nullable=True)

    created_at: Mapped[datetime] = mapped_column(
        UTCDateTime,
        nullable=False,
        default=utc_now,
        server_default=func.now(),
    )

    analysis: Mapped[Analysis] = relationship(back_populates="extracted_locations")


class UploadedFileMetadata(Base):
    """External media storage pointer and validated metadata (never stores raw file bytes)."""

    __tablename__ = "uploaded_file_metadata"
    __table_args__ = (
        UniqueConstraint("analysis_id", name="uq_uploaded_file_metadata_analysis_id"),
        UniqueConstraint("storage_key", name="uq_uploaded_file_metadata_storage_key"),
        CheckConstraint(
            f"size_bytes > 0 AND size_bytes <= {MAX_VIDEO_SIZE_BYTES}",
            name="size_bytes_bounds",
        ),
        CheckConstraint(
            f"duration_seconds IS NULL OR "
            f"(duration_seconds > 0.0 AND duration_seconds <= {MAX_VIDEO_DURATION_SECONDS})",
            name="duration_seconds_bounds",
        ),
        CheckConstraint("width IS NULL OR width > 0", name="width_positive"),
        CheckConstraint("height IS NULL OR height > 0", name="height_positive"),
        CheckConstraint("length(sha256) = 64", name="sha256_len"),
        CheckConstraint("storage_backend IN ('local', 's3')", name="storage_backend_allowed"),
        CheckConstraint(
            "length(trim(storage_key)) >= 1 AND storage_key NOT LIKE 'data:%'",
            name="storage_key_external_ref",
        ),
        CheckConstraint(
            "ela_storage_key IS NULL OR "
            "(length(trim(ela_storage_key)) >= 1 AND ela_storage_key NOT LIKE 'data:%')",
            name="ela_storage_key_external_ref",
        ),
        Index("ix_uploaded_file_metadata_sha256", "sha256"),
        Index("ix_uploaded_file_metadata_mime_type", "mime_type"),
    )

    id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid4)
    analysis_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("analyses.id", ondelete="CASCADE"),
        nullable=False,
    )

    original_filename: Mapped[str] = mapped_column(String(255), nullable=False)
    storage_backend: Mapped[str] = mapped_column(String(32), nullable=False, default="local")
    storage_key: Mapped[str] = mapped_column(String(512), nullable=False)
    mime_type: Mapped[str] = mapped_column(String(100), nullable=False)
    size_bytes: Mapped[int] = mapped_column(
        BigInteger().with_variant(Integer(), "sqlite"),
        nullable=False,
    )
    sha256: Mapped[str] = mapped_column(String(64), nullable=False)
    width: Mapped[int | None] = mapped_column(Integer, nullable=True)
    height: Mapped[int | None] = mapped_column(Integer, nullable=True)
    duration_seconds: Mapped[float | None] = mapped_column(Float, nullable=True)
    ela_storage_key: Mapped[str | None] = mapped_column(String(512), nullable=True)

    created_at: Mapped[datetime] = mapped_column(
        UTCDateTime,
        nullable=False,
        default=utc_now,
        server_default=func.now(),
    )
    updated_at: Mapped[datetime] = mapped_column(
        UTCDateTime,
        nullable=False,
        default=utc_now,
        onupdate=utc_now,
        server_default=func.now(),
    )

    analysis: Mapped[Analysis] = relationship(back_populates="uploaded_file")
