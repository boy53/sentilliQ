"""Tests for Alembic offline PostgreSQL DDL generation and upgrade/downgrade parity."""

import io
from contextlib import redirect_stdout
from pathlib import Path

from alembic import command
from alembic.autogenerate import compare_metadata
from alembic.config import Config
from alembic.runtime.migration import MigrationContext
from app.core.config import REPO_ROOT
from app.db.models import Base
from sqlalchemy import create_engine, inspect

BACKEND_DIR = REPO_ROOT / "backend"


def _make_alembic_config(*, url: str, stdout: io.StringIO | None = None) -> Config:
    cfg = Config(str(BACKEND_DIR / "alembic.ini"), stdout=stdout or io.StringIO())
    cfg.set_main_option("script_location", str(BACKEND_DIR / "app" / "db" / "migrations"))
    cfg.set_main_option("sqlalchemy.url", url)
    return cfg


def test_offline_postgresql_migration_generates_expected_ddl() -> None:
    """Offline SQL generation emits PostgreSQL JSONB, UUID, TIMESTAMPTZ, FKs, and indexes."""
    buf = io.StringIO()
    cfg = _make_alembic_config(
        url="postgresql+psycopg://placeholder_user:placeholder_pass@localhost:5432/misinfo_db",
        stdout=buf,
    )
    with redirect_stdout(buf):
        command.upgrade(cfg, "head", sql=True)
    ddl = buf.getvalue()

    assert "CREATE TABLE analyses" in ddl
    assert "CREATE TABLE module_results" in ddl
    assert "CREATE TABLE extracted_locations" in ddl
    assert "CREATE TABLE uploaded_file_metadata" in ddl
    assert "JSONB" in ddl
    assert "UUID" in ddl
    assert "TIMESTAMP WITH TIME ZONE" in ddl
    assert "ON DELETE CASCADE" in ddl
    assert "CREATE INDEX ix_analyses_sha256_input_type_status" in ddl
    assert "CREATE INDEX ix_extracted_locations_lat_lon" in ddl
    assert (
        "ALTER TABLE uploaded_file_metadata DROP CONSTRAINT "
        "ck_uploaded_file_metadata_duration_seconds_bounds;" in ddl
    )
    assert (
        "ALTER TABLE uploaded_file_metadata ADD CONSTRAINT "
        "ck_uploaded_file_metadata_duration_seconds_bounds CHECK "
        "(duration_seconds IS NULL OR (duration_seconds > 0.0 AND duration_seconds <= 300));"
    ) in ddl


def test_migration_upgrade_compare_metadata_and_downgrade_roundtrip(tmp_path: Path) -> None:
    """Alembic upgrade -> Base.metadata diff check -> downgrade -> upgrade executes cleanly."""
    db_file = tmp_path / "alembic_roundtrip.db"
    url = f"sqlite:///{db_file.as_posix()}"
    cfg = _make_alembic_config(url=url)

    command.upgrade(cfg, "head")

    engine = create_engine(url)
    try:
        with engine.connect() as conn:
            inspector = inspect(conn)
            assert {
                "analyses",
                "module_results",
                "extracted_locations",
                "uploaded_file_metadata",
                "alembic_version",
            }.issubset(set(inspector.get_table_names()))

            mc = MigrationContext.configure(
                conn,
                opts={"compare_type": True, "compare_server_default": True},
            )
            diffs = compare_metadata(mc, Base.metadata)
            assert diffs == []
    finally:
        engine.dispose()

    command.downgrade(cfg, "base")

    engine_after_down = create_engine(url)
    try:
        with engine_after_down.connect() as conn:
            remaining = set(inspect(conn).get_table_names())
            assert "analyses" not in remaining
            assert "module_results" not in remaining
            assert "extracted_locations" not in remaining
            assert "uploaded_file_metadata" not in remaining
    finally:
        engine_after_down.dispose()

    command.upgrade(cfg, "head")
