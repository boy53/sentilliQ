"""Unit tests for env-driven DB credentials, session management, and DB health checks."""

from pathlib import Path

import pytest
from app.core.config import REPO_ROOT, Settings
from app.core.exceptions import DatabaseError
from app.db.session import (
    DatabaseHealthStatus,
    check_database_health,
    dispose_engine,
    session_scope,
)
from app.dependencies import DbSessionDep
from app.main import create_app
from app.schemas.errors import ErrorCode, ErrorResponse
from app.schemas.health import DatabaseHealthResponse
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, text
from sqlalchemy.exc import OperationalError


def test_no_hardcoded_db_passwords_in_defaults_or_alembic_ini() -> None:
    """Settings defaults, alembic.ini, and .env.example contain no real DB passwords."""
    settings = Settings(_env_file=None)
    assert settings.database_url is None
    assert settings.postgres_password is None
    assert settings.get_database_url() is None

    alembic_ini = (REPO_ROOT / "backend" / "alembic.ini").read_text(encoding="utf-8")
    assert "postgres:postgres@" not in alembic_ini

    env_example = (REPO_ROOT / ".env.example").read_text(encoding="utf-8")
    assert "postgres:postgres@" not in env_example
    assert "POSTGRES_PASSWORD=postgres\n" not in env_example


def test_settings_builds_escaped_database_url_from_postgres_env_vars(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """POSTGRES_* environment variables assemble an escaped DSN masked by SecretStr."""
    monkeypatch.setenv("POSTGRES_USER", "misinfo_user")
    monkeypatch.setenv("POSTGRES_PASSWORD", "p@ss:word/123")
    monkeypatch.setenv("POSTGRES_HOST", "db.internal")
    monkeypatch.setenv("POSTGRES_PORT", "5433")
    monkeypatch.setenv("POSTGRES_DB", "misinfo_prod")
    monkeypatch.delenv("DATABASE_URL", raising=False)

    settings = Settings(_env_file=None)
    url = settings.get_database_url()
    assert url is not None
    assert url.startswith("postgresql+psycopg://misinfo_user:")
    assert "p%40ss%3Aword%2F123" in url
    assert "@db.internal:5433/misinfo_prod" in url
    assert "p@ss:word/123" not in repr(settings.postgres_password)


def test_database_url_takes_precedence_and_missing_raises_database_error(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """DATABASE_URL overrides POSTGRES_*; missing credentials raise DatabaseError."""
    settings_missing = Settings(_env_file=None)
    with pytest.raises(DatabaseError) as exc_info:
        settings_missing.require_database_url()
    assert exc_info.value.error_code == ErrorCode.DATABASE_ERROR
    assert exc_info.value.status_code == 503
    assert exc_info.value.retryable is True

    monkeypatch.setenv("DATABASE_URL", "postgresql+psycopg://u:pw@host:5432/db")
    monkeypatch.setenv("POSTGRES_USER", "other")
    monkeypatch.setenv("POSTGRES_PASSWORD", "other_pw")
    monkeypatch.setenv("POSTGRES_DB", "other_db")
    settings_set = Settings(_env_file=None)
    assert settings_set.require_database_url() == "postgresql+psycopg://u:pw@host:5432/db"


def test_session_scope_commits_rolls_back_and_translates_operational_errors(
    tmp_path: Path,
) -> None:
    """session_scope handles commit, rollback on error, and OperationalError translation."""
    dispose_engine()
    db_file = tmp_path / "session_test.db"
    settings = Settings(_env_file=None, database_url=f"sqlite:///{db_file.as_posix()}")

    try:
        with session_scope(settings) as session:
            session.execute(text("CREATE TABLE sample_items (id INTEGER PRIMARY KEY, name TEXT)"))
            session.execute(text("INSERT INTO sample_items (id, name) VALUES (1, 'alpha')"))

        with pytest.raises(ValueError):
            with session_scope(settings) as session:
                session.execute(text("INSERT INTO sample_items (id, name) VALUES (2, 'beta')"))
                raise ValueError("force rollback")

        with session_scope(settings) as session:
            count = session.execute(text("SELECT COUNT(*) FROM sample_items")).scalar_one()
            assert count == 1

        with pytest.raises(DatabaseError) as db_exc:
            with session_scope(settings) as session:
                raise OperationalError("SELECT 1", {}, Exception("connection dropped"))
        assert db_exc.value.status_code == 503
        assert db_exc.value.error_code == ErrorCode.DATABASE_ERROR
    finally:
        dispose_engine()


def test_get_db_dependency_translates_operational_error_to_503_json(tmp_path: Path) -> None:
    """FastAPI route using DbSessionDep returns canonical 503 ErrorResponse on DB outage."""
    dispose_engine()
    db_file = tmp_path / "dep_test.db"
    settings = Settings(_env_file=None, database_url=f"sqlite:///{db_file.as_posix()}")
    test_app = create_app(settings)

    @test_app.get("/_test/db-drop")
    def simulate_db_drop(db: DbSessionDep) -> dict[str, str]:
        raise OperationalError("SELECT 1", {}, Exception("server closed connection"))

    try:
        with TestClient(test_app, raise_server_exceptions=False) as client:
            resp = client.get("/_test/db-drop", headers={"X-Request-ID": "db-err-1"})
        assert resp.status_code == 503
        assert resp.headers["X-Request-ID"] == "db-err-1"
        parsed = ErrorResponse.model_validate(resp.json())
        assert parsed.error.code == ErrorCode.DATABASE_ERROR
        assert parsed.error.retryable is True
    finally:
        dispose_engine()


def test_check_database_health_and_endpoint_handle_connected_and_unavailable() -> None:
    """DB health probe reports connected with latency or unavailable without crashing."""
    unconfigured = Settings(_env_file=None)
    status_missing = check_database_health(unconfigured)
    assert status_missing.connected is False
    assert status_missing.latency_ms is None
    assert status_missing.error is not None

    mem_engine = create_engine("sqlite:///:memory:")
    try:
        status_ok = check_database_health(engine_override=mem_engine)
        assert isinstance(status_ok, DatabaseHealthStatus)
        assert status_ok.connected is True
        assert status_ok.latency_ms is not None and status_ok.latency_ms >= 0.0
    finally:
        mem_engine.dispose()

    broken_settings = Settings(
        _env_file=None,
        database_url="postgresql+psycopg://invalid:invalid@127.0.0.1:1/nonexistent",
        database_connect_timeout_seconds=1,
    )
    app_offline = create_app(broken_settings)
    with TestClient(app_offline) as client:
        db_resp = client.get("/api/v1/health/db")
        ready_resp = client.get("/api/v1/health/ready")
        live_resp = client.get("/api/v1/health/live")

    assert live_resp.status_code == 200
    assert live_resp.json()["status"] == "alive"

    assert db_resp.status_code == 200
    parsed_db = DatabaseHealthResponse.model_validate(db_resp.json())
    assert parsed_db.status == "unavailable"

    assert ready_resp.status_code == 200
    assert ready_resp.json()["status"] == "degraded"
    assert ready_resp.json()["checks"]["database"] == "unavailable"
