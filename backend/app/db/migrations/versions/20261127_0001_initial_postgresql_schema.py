"""Initial PostgreSQL schema for analyses, module results, locations, and file metadata.

Revision ID: 20261127_0001
Revises:
Create Date: 2026-11-27 16:40:00+00:00

"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

# revision identifiers, used by Alembic.
revision: str = "20261127_0001"
down_revision: str | Sequence[str] | None = None
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

_JSONB_TYPE = sa.JSON().with_variant(postgresql.JSONB(astext_type=sa.Text()), "postgresql")


def upgrade() -> None:
    op.create_table(
        "analyses",
        sa.Column("id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("schema_version", sa.String(length=16), nullable=False),
        sa.Column(
            "input_type",
            sa.Enum(
                "text",
                "image",
                "meme",
                "screenshot",
                "video",
                name="inputtype",
                native_enum=False,
                create_constraint=True,
                length=32,
            ),
            nullable=False,
        ),
        sa.Column(
            "status",
            sa.Enum(
                "queued",
                "processing",
                "completed",
                "partial",
                "failed",
                name="analysisstatus",
                native_enum=False,
                create_constraint=True,
                length=32,
            ),
            nullable=False,
        ),
        sa.Column(
            "stage",
            sa.Enum(
                "queued",
                "validating",
                "processing_cv_ocr",
                "processing_nlp_geo",
                "fusing_report",
                "completed",
                "failed",
                name="pipelinestage",
                native_enum=False,
                create_constraint=True,
                length=32,
            ),
            nullable=False,
        ),
        sa.Column("progress_percent", sa.Integer(), nullable=False),
        sa.Column("input_text", sa.Text(), nullable=True),
        sa.Column("source_context", sa.String(length=500), nullable=True),
        sa.Column("title_or_snippet", sa.String(length=300), nullable=True),
        sa.Column("content_sha256", sa.String(length=64), nullable=True),
        sa.Column("cached", sa.Boolean(), nullable=False),
        sa.Column("overall_risk_score", sa.Float(), nullable=True),
        sa.Column(
            "risk_tier",
            sa.Enum(
                "low",
                "moderate",
                "high",
                "inconclusive",
                name="risktier",
                native_enum=False,
                create_constraint=True,
                length=32,
            ),
            nullable=True,
        ),
        sa.Column("confidence", sa.Float(), nullable=True),
        sa.Column(
            "confidence_level",
            sa.Enum(
                "low",
                "medium",
                "high",
                name="confidencelevel",
                native_enum=False,
                create_constraint=True,
                length=32,
            ),
            nullable=True,
        ),
        sa.Column("fusion_payload", _JSONB_TYPE, nullable=True),
        sa.Column("report_payload", _JSONB_TYPE, nullable=True),
        sa.Column(
            "error_code",
            sa.Enum(
                "VALIDATION_ERROR",
                "INVALID_INPUT_TYPE",
                "TEXT_TOO_SHORT",
                "TEXT_TOO_LONG",
                "PAYLOAD_TOO_LARGE",
                "UNSUPPORTED_MEDIA_TYPE",
                "MEDIA_SIGNATURE_MISMATCH",
                "VIDEO_DURATION_EXCEEDED",
                "ANALYSIS_NOT_FOUND",
                "MODEL_UNAVAILABLE",
                "INFERENCE_TIMEOUT",
                "INFERENCE_FAILURE",
                "GEOCODER_RATE_LIMITED",
                "STORAGE_ERROR",
                "DATABASE_ERROR",
                "RATE_LIMIT_EXCEEDED",
                "INTERNAL_ERROR",
                name="errorcode",
                native_enum=False,
                create_constraint=True,
                length=64,
            ),
            nullable=True,
        ),
        sa.Column("error_message", sa.String(length=1000), nullable=True),
        sa.Column("error_payload", _JSONB_TYPE, nullable=True),
        sa.Column("processing_ms", sa.Integer(), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("(CURRENT_TIMESTAMP)"),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("(CURRENT_TIMESTAMP)"),
            nullable=False,
        ),
        sa.Column("completed_at", sa.DateTime(timezone=True), nullable=True),
        sa.CheckConstraint(
            "completed_at IS NULL OR completed_at >= created_at",
            name="completed_after_created",
        ),
        sa.CheckConstraint(
            "confidence IS NULL OR (confidence >= 0.0 AND confidence <= 1.0)",
            name="confidence_bounds",
        ),
        sa.CheckConstraint(
            "content_sha256 IS NULL OR length(content_sha256) = 64",
            name="content_sha256_len",
        ),
        sa.CheckConstraint(
            "input_text IS NULL OR length(input_text) <= 10000",
            name="input_text_max_len",
        ),
        sa.CheckConstraint(
            "overall_risk_score IS NULL OR "
            "(overall_risk_score >= 0.0 AND overall_risk_score <= 1.0)",
            name="overall_risk_score_bounds",
        ),
        sa.CheckConstraint(
            "processing_ms IS NULL OR processing_ms >= 0",
            name="processing_ms_non_negative",
        ),
        sa.CheckConstraint(
            "progress_percent >= 0 AND progress_percent <= 100",
            name="progress_percent_bounds",
        ),
        sa.PrimaryKeyConstraint("id", name="pk_analyses"),
    )
    op.create_index("ix_analyses_created_at", "analyses", ["created_at"], unique=False)
    op.create_index(
        "ix_analyses_input_type_created_at",
        "analyses",
        ["input_type", "created_at"],
        unique=False,
    )
    op.create_index(
        "ix_analyses_risk_tier_created_at",
        "analyses",
        ["risk_tier", "created_at"],
        unique=False,
    )
    op.create_index(
        "ix_analyses_sha256_input_type_status",
        "analyses",
        ["content_sha256", "input_type", "status"],
        unique=False,
    )
    op.create_index(
        "ix_analyses_status_created_at",
        "analyses",
        ["status", "created_at"],
        unique=False,
    )

    op.create_table(
        "extracted_locations",
        sa.Column("id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("analysis_id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("surface_form", sa.String(length=255), nullable=False),
        sa.Column("resolved_name", sa.String(length=500), nullable=False),
        sa.Column(
            "entity_type",
            sa.Enum(
                "GPE",
                "LOC",
                "FAC",
                "EXIF_GPS",
                name="locationentitytype",
                native_enum=False,
                create_constraint=True,
                length=32,
            ),
            nullable=False,
        ),
        sa.Column(
            "provenance",
            sa.Enum(
                "user_text",
                "ocr_text",
                "exif_gps",
                name="locationprovenance",
                native_enum=False,
                create_constraint=True,
                length=32,
            ),
            nullable=False,
        ),
        sa.Column("latitude", sa.Float(), nullable=False),
        sa.Column("longitude", sa.Float(), nullable=False),
        sa.Column("country_code", sa.String(length=2), nullable=True),
        sa.Column("admin_level", sa.String(length=100), nullable=True),
        sa.Column(
            "provider",
            sa.Enum(
                "postgres_cache",
                "geonamescache",
                "nominatim",
                "exif_metadata",
                "unresolved",
                name="geocoderprovider",
                native_enum=False,
                create_constraint=True,
                length=32,
            ),
            nullable=False,
        ),
        sa.Column("confidence", sa.Float(), nullable=False),
        sa.Column("context_snippet", sa.String(length=500), nullable=True),
        sa.Column("ambiguity_note", sa.String(length=500), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("(CURRENT_TIMESTAMP)"),
            nullable=False,
        ),
        sa.CheckConstraint(
            "confidence >= 0.0 AND confidence <= 1.0",
            name="confidence_bounds",
        ),
        sa.CheckConstraint(
            "country_code IS NULL OR length(country_code) = 2",
            name="country_code_iso2_len",
        ),
        sa.CheckConstraint(
            "latitude >= -90.0 AND latitude <= 90.0",
            name="latitude_wgs84_bounds",
        ),
        sa.CheckConstraint(
            "longitude >= -180.0 AND longitude <= 180.0",
            name="longitude_wgs84_bounds",
        ),
        sa.CheckConstraint(
            "length(trim(resolved_name)) >= 1",
            name="resolved_name_non_empty",
        ),
        sa.CheckConstraint(
            "length(trim(surface_form)) >= 1",
            name="surface_form_non_empty",
        ),
        sa.ForeignKeyConstraint(
            ["analysis_id"],
            ["analyses.id"],
            name="fk_extracted_locations_analysis_id_analyses",
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name="pk_extracted_locations"),
    )
    op.create_index(
        "ix_extracted_locations_analysis_id",
        "extracted_locations",
        ["analysis_id"],
        unique=False,
    )
    op.create_index(
        "ix_extracted_locations_country_code",
        "extracted_locations",
        ["country_code"],
        unique=False,
    )
    op.create_index(
        "ix_extracted_locations_lat_lon",
        "extracted_locations",
        ["latitude", "longitude"],
        unique=False,
    )
    op.create_index(
        "ix_extracted_locations_provenance",
        "extracted_locations",
        ["provenance"],
        unique=False,
    )

    op.create_table(
        "module_results",
        sa.Column("id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("analysis_id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column(
            "module_name",
            sa.Enum(
                "nlp",
                "vision",
                "ocr",
                "geolocation",
                "cross_modal",
                name="modalityname",
                native_enum=False,
                create_constraint=True,
                length=32,
            ),
            nullable=False,
        ),
        sa.Column(
            "status",
            sa.Enum(
                "success",
                "failure",
                "processing",
                "unavailable_model",
                "insufficient_input",
                "low_confidence",
                "missing_results",
                name="modulestatus",
                native_enum=False,
                create_constraint=True,
                length=32,
            ),
            nullable=False,
        ),
        sa.Column("status_reason", sa.String(length=500), nullable=True),
        sa.Column("risk_score", sa.Float(), nullable=True),
        sa.Column("confidence", sa.Float(), nullable=True),
        sa.Column(
            "confidence_level",
            sa.Enum(
                "low",
                "medium",
                "high",
                name="confidencelevel",
                native_enum=False,
                create_constraint=True,
                length=32,
            ),
            nullable=True,
        ),
        sa.Column("model_id", sa.String(length=128), nullable=True),
        sa.Column("model_version", sa.String(length=64), nullable=True),
        sa.Column(
            "runtime",
            sa.Enum(
                "onnx",
                "pytorch",
                "spacy",
                "paddle",
                "easyocr",
                "deterministic",
                "hybrid",
                name="modelruntime",
                native_enum=False,
                create_constraint=True,
                length=32,
            ),
            nullable=True,
        ),
        sa.Column("processing_ms", sa.Integer(), nullable=True),
        sa.Column("result_payload", _JSONB_TYPE, nullable=False),
        sa.Column("warnings", _JSONB_TYPE, nullable=False),
        sa.Column(
            "error_code",
            sa.Enum(
                "VALIDATION_ERROR",
                "INVALID_INPUT_TYPE",
                "TEXT_TOO_SHORT",
                "TEXT_TOO_LONG",
                "PAYLOAD_TOO_LARGE",
                "UNSUPPORTED_MEDIA_TYPE",
                "MEDIA_SIGNATURE_MISMATCH",
                "VIDEO_DURATION_EXCEEDED",
                "ANALYSIS_NOT_FOUND",
                "MODEL_UNAVAILABLE",
                "INFERENCE_TIMEOUT",
                "INFERENCE_FAILURE",
                "GEOCODER_RATE_LIMITED",
                "STORAGE_ERROR",
                "DATABASE_ERROR",
                "RATE_LIMIT_EXCEEDED",
                "INTERNAL_ERROR",
                name="errorcode",
                native_enum=False,
                create_constraint=True,
                length=64,
            ),
            nullable=True,
        ),
        sa.Column("error_message", sa.String(length=1000), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("(CURRENT_TIMESTAMP)"),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("(CURRENT_TIMESTAMP)"),
            nullable=False,
        ),
        sa.CheckConstraint(
            "confidence IS NULL OR (confidence >= 0.0 AND confidence <= 1.0)",
            name="confidence_bounds",
        ),
        sa.CheckConstraint(
            "(status IN ('success', 'low_confidence')) OR "
            "(confidence IS NULL AND risk_score IS NULL)",
            name="non_predictive_null_scores",
        ),
        sa.CheckConstraint(
            "processing_ms IS NULL OR processing_ms >= 0",
            name="processing_ms_non_negative",
        ),
        sa.CheckConstraint(
            "risk_score IS NULL OR (risk_score >= 0.0 AND risk_score <= 1.0)",
            name="risk_score_bounds",
        ),
        sa.ForeignKeyConstraint(
            ["analysis_id"],
            ["analyses.id"],
            name="fk_module_results_analysis_id_analyses",
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name="pk_module_results"),
        sa.UniqueConstraint(
            "analysis_id",
            "module_name",
            name="uq_module_results_analysis_module",
        ),
    )
    op.create_index(
        "ix_module_results_analysis_id",
        "module_results",
        ["analysis_id"],
        unique=False,
    )
    op.create_index(
        "ix_module_results_module_status",
        "module_results",
        ["module_name", "status"],
        unique=False,
    )

    op.create_table(
        "uploaded_file_metadata",
        sa.Column("id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("analysis_id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("original_filename", sa.String(length=255), nullable=False),
        sa.Column("storage_backend", sa.String(length=32), nullable=False),
        sa.Column("storage_key", sa.String(length=512), nullable=False),
        sa.Column("mime_type", sa.String(length=100), nullable=False),
        sa.Column(
            "size_bytes",
            sa.BigInteger().with_variant(sa.Integer(), "sqlite"),
            nullable=False,
        ),
        sa.Column("sha256", sa.String(length=64), nullable=False),
        sa.Column("width", sa.Integer(), nullable=True),
        sa.Column("height", sa.Integer(), nullable=True),
        sa.Column("duration_seconds", sa.Float(), nullable=True),
        sa.Column("ela_storage_key", sa.String(length=512), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("(CURRENT_TIMESTAMP)"),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("(CURRENT_TIMESTAMP)"),
            nullable=False,
        ),
        sa.CheckConstraint(
            "duration_seconds IS NULL OR (duration_seconds > 0.0 AND duration_seconds <= 60)",
            name="duration_seconds_bounds",
        ),
        sa.CheckConstraint(
            "ela_storage_key IS NULL OR "
            "(length(trim(ela_storage_key)) >= 1 AND ela_storage_key NOT LIKE 'data:%')",
            name="ela_storage_key_external_ref",
        ),
        sa.CheckConstraint(
            "height IS NULL OR height > 0",
            name="height_positive",
        ),
        sa.CheckConstraint(
            "length(sha256) = 64",
            name="sha256_len",
        ),
        sa.CheckConstraint(
            "size_bytes > 0 AND size_bytes <= 52428800",
            name="size_bytes_bounds",
        ),
        sa.CheckConstraint(
            "storage_backend IN ('local', 's3')",
            name="storage_backend_allowed",
        ),
        sa.CheckConstraint(
            "length(trim(storage_key)) >= 1 AND storage_key NOT LIKE 'data:%'",
            name="storage_key_external_ref",
        ),
        sa.CheckConstraint(
            "width IS NULL OR width > 0",
            name="width_positive",
        ),
        sa.ForeignKeyConstraint(
            ["analysis_id"],
            ["analyses.id"],
            name="fk_uploaded_file_metadata_analysis_id_analyses",
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name="pk_uploaded_file_metadata"),
        sa.UniqueConstraint("analysis_id", name="uq_uploaded_file_metadata_analysis_id"),
        sa.UniqueConstraint("storage_key", name="uq_uploaded_file_metadata_storage_key"),
    )
    op.create_index(
        "ix_uploaded_file_metadata_mime_type",
        "uploaded_file_metadata",
        ["mime_type"],
        unique=False,
    )
    op.create_index(
        "ix_uploaded_file_metadata_sha256",
        "uploaded_file_metadata",
        ["sha256"],
        unique=False,
    )


def downgrade() -> None:
    op.drop_index("ix_uploaded_file_metadata_sha256", table_name="uploaded_file_metadata")
    op.drop_index("ix_uploaded_file_metadata_mime_type", table_name="uploaded_file_metadata")
    op.drop_table("uploaded_file_metadata")

    op.drop_index("ix_module_results_module_status", table_name="module_results")
    op.drop_index("ix_module_results_analysis_id", table_name="module_results")
    op.drop_table("module_results")

    op.drop_index("ix_extracted_locations_provenance", table_name="extracted_locations")
    op.drop_index("ix_extracted_locations_lat_lon", table_name="extracted_locations")
    op.drop_index("ix_extracted_locations_country_code", table_name="extracted_locations")
    op.drop_index("ix_extracted_locations_analysis_id", table_name="extracted_locations")
    op.drop_table("extracted_locations")

    op.drop_index("ix_analyses_status_created_at", table_name="analyses")
    op.drop_index("ix_analyses_sha256_input_type_status", table_name="analyses")
    op.drop_index("ix_analyses_risk_tier_created_at", table_name="analyses")
    op.drop_index("ix_analyses_input_type_created_at", table_name="analyses")
    op.drop_index("ix_analyses_created_at", table_name="analyses")
    op.drop_table("analyses")
