"""Unit tests for Settings loading, environment parsing, and validation."""

from pathlib import Path

import pytest
from app.core.config import REPO_ROOT, Settings
from pydantic import ValidationError

from shared.constants import (
    MAX_IMAGE_SIZE_BYTES,
    MAX_VIDEO_DURATION_SECONDS,
    MAX_VIDEO_SIZE_BYTES,
)


def test_settings_defaults_align_with_shared_constants() -> None:
    """Default upload and duration limits match shared.constants."""
    settings = Settings(_env_file=None)
    assert settings.api_v1_prefix == "/api/v1"
    assert settings.max_image_upload_bytes == MAX_IMAGE_SIZE_BYTES
    assert settings.max_video_upload_bytes == MAX_VIDEO_SIZE_BYTES
    assert settings.max_video_duration_seconds == MAX_VIDEO_DURATION_SECONDS
    assert settings.max_request_body_bytes >= settings.max_video_upload_bytes
    assert settings.log_format in ("json", "text")


def test_settings_parse_env_vars_for_cors_and_logging(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Environment variables parse CSV/JSON lists and normalize log/env values."""
    monkeypatch.setenv("APP_ENV", "PRODUCTION")
    monkeypatch.setenv("LOG_LEVEL", "debug")
    monkeypatch.setenv("LOG_FORMAT", "TEXT")
    monkeypatch.setenv("API_V1_PREFIX", "/api/v1/")
    monkeypatch.setenv("CORS_ORIGINS", "http://localhost:5173, https://app.example.com")

    settings = Settings(_env_file=None)
    assert settings.app_env == "production"
    assert settings.log_level == "DEBUG"
    assert settings.log_format == "text"
    assert settings.api_v1_prefix == "/api/v1"
    assert settings.cors_origins == ["http://localhost:5173", "https://app.example.com"]


def test_settings_parse_json_array_cors_origins(monkeypatch: pytest.MonkeyPatch) -> None:
    """JSON-encoded CORS_ORIGINS list is parsed cleanly."""
    monkeypatch.setenv(
        "CORS_ORIGINS",
        '["http://localhost:5173", "http://127.0.0.1:4173"]',
    )
    settings = Settings(_env_file=None)
    assert settings.cors_origins == ["http://localhost:5173", "http://127.0.0.1:4173"]


def test_settings_reject_invalid_prefix_and_size_hierarchy() -> None:
    """Invalid API prefix or inconsistent upload limits raise ValidationError."""
    with pytest.raises(ValidationError):
        Settings(_env_file=None, api_v1_prefix="api/v1")

    with pytest.raises(ValidationError):
        Settings(_env_file=None, api_v1_prefix="/")

    with pytest.raises(ValidationError):
        Settings(
            _env_file=None,
            max_image_upload_bytes=10_000,
            max_video_upload_bytes=5_000,
            max_request_body_bytes=20_000,
        )

    with pytest.raises(ValidationError):
        Settings(
            _env_file=None,
            max_image_upload_bytes=1_000,
            max_video_upload_bytes=5_000,
            max_request_body_bytes=4_000,
        )


def test_resolve_repo_path_handles_relative_and_absolute() -> None:
    """Relative paths resolve against REPO_ROOT while absolute paths stay unchanged."""
    settings = Settings(_env_file=None)
    resolved_rel = settings.resolve_repo_path("./model_artifacts/registry.yaml")
    assert resolved_rel == (REPO_ROOT / "model_artifacts" / "registry.yaml").resolve()

    abs_target = Path("/tmp/custom-registry.yaml").resolve()
    assert settings.resolve_repo_path(str(abs_target)) == abs_target


def test_production_database_url_normalization_and_sqlite_rejection() -> None:
    """Normalize PostgreSQL scheme aliases and reject SQLite in production."""
    for raw in (
        "postgres://user:pass@db.example.com:5432/sentilliq",
        "postgresql://user:pass@db.example.com:5432/sentilliq",
        "postgresql+psycopg2://user:pass@db.example.com:5432/sentilliq",
    ):
        settings = Settings(
            _env_file=None,
            app_env="production",
            database_url=raw,
        )
        assert (
            settings.get_database_url()
            == "postgresql+psycopg://user:pass@db.example.com:5432/sentilliq"
        )

    with pytest.raises(ValidationError, match="SQLite database URLs are not permitted"):
        Settings(
            _env_file=None,
            app_env="production",
            database_url="sqlite:///./prod.db",
        )
