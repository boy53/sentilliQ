"""Unit tests for SQLAlchemy models, constraints, relationships, and repositories."""

from collections.abc import Generator
from datetime import UTC, datetime, timedelta
from pathlib import Path
from uuid import uuid4

import pytest
from app.core.config import Settings
from app.core.exceptions import DatabaseError, PayloadTooLargeError
from app.db.models import (
    Analysis,
    Base,
    ExtractedLocation,
    UploadedFileMetadata,
)
from app.db.session import dispose_engine, get_engine, session_scope
from app.repositories import (
    AnalysisRepository,
    ExtractedLocationRepository,
    ModuleResultRepository,
    UploadedFileMetadataRepository,
)
from app.schemas.history import AnalysisHistoryQuery
from sqlalchemy import LargeBinary, inspect
from sqlalchemy.exc import IntegrityError, OperationalError

from shared.constants import MAX_VIDEO_SIZE_BYTES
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
from shared.contracts.geolocation import ResolvedLocation
from shared.exceptions import InputValidationError


@pytest.fixture()
def db_settings(tmp_path: Path) -> Generator[Settings, None, None]:
    """Provision an isolated SQLite database with schema initialized for repository tests."""
    dispose_engine()
    db_file = tmp_path / "repo_test.db"
    settings = Settings(_env_file=None, database_url=f"sqlite:///{db_file.as_posix()}")
    engine = get_engine(settings)
    Base.metadata.create_all(engine)
    try:
        yield settings
    finally:
        dispose_engine()


def test_schema_contains_expected_tables_and_no_binary_blobs() -> None:
    """Metadata defines the application tables and keeps binary media outside the database."""
    table_names = set(Base.metadata.tables.keys())
    assert table_names == {
        "analyses",
        "module_results",
        "extracted_locations",
        "uploaded_file_metadata",
        "accounts",
        "workspaces",
        "workspace_memberships",
        "login_sessions",
        "access_audit",
        "information_sources",
        "ingestion_runs",
        "intelligence_events",
        "ingested_reports",
        "event_timeline_entries",
        "watch_rules",
        "intelligence_alerts",
    }

    for table in Base.metadata.tables.values():
        for column in table.columns:
            assert not isinstance(column.type, LargeBinary), (
                f"Column {table.name}.{column.name} must not store binary BLOBs"
            )

    mapper_cols = {col.key for col in inspect(UploadedFileMetadata).columns}
    assert "storage_key" in mapper_cols
    assert "ela_storage_key" in mapper_cols
    assert "file_bytes" not in mapper_cols


def test_analysis_lifecycle_sha256_cache_history_and_cascade_delete(
    db_settings: Settings,
) -> None:
    """AnalysisRepository supports CRUD, SHA-256 lookup, history filtering, and cascade delete."""
    sha = "a" * 64
    with session_scope(db_settings) as session:
        repo = AnalysisRepository(session)
        file_repo = UploadedFileMetadataRepository(session)
        mod_repo = ModuleResultRepository(session)
        loc_repo = ExtractedLocationRepository(session)

        created = repo.create(
            input_type=InputType.MEME,
            input_text="Breaking protests erupt in Geneva tonight according to viral post.",
            source_context="Unit test submission",
            title_or_snippet="Protests in Geneva",
            content_sha256=sha,
        )
        assert created.status == AnalysisStatus.QUEUED
        assert created.stage == PipelineStage.QUEUED
        assert created.progress_percent == 0
        assert created.created_at.tzinfo == UTC

        updated = repo.update_stage(
            created.id,
            status=AnalysisStatus.PROCESSING,
            stage=PipelineStage.PROCESSING_CV_OCR,
            progress_percent=35,
        )
        assert updated is not None
        assert updated.stage == PipelineStage.PROCESSING_CV_OCR

        file_meta = file_repo.create(
            analysis_id=created.id,
            original_filename="meme.jpg",
            storage_key=f"media/raw/{created.id}.jpg",
            mime_type="image/jpeg",
            size_bytes=4096,
            sha256=sha,
            width=800,
            height=600,
        )
        assert file_meta.storage_backend == "local"

        mod_repo.upsert(
            analysis_id=created.id,
            module_name=ModalityName.NLP,
            status=ModuleStatus.SUCCESS,
            risk_score=0.72,
            confidence=0.88,
            confidence_level=ConfidenceLevel.HIGH,
            model_id="deberta-v3-small-credibility",
            model_version="1.0.0",
            runtime=ModelRuntime.ONNX,
            processing_ms=120,
            result_payload={"risk_score": 0.72, "confidence": 0.88},
        )
        loc_repo.replace_for_analysis(
            created.id,
            [
                ResolvedLocation(
                    surface_form="Geneva",
                    resolved_name="Geneva, Switzerland",
                    entity_type=LocationEntityType.GPE,
                    provenance=LocationProvenance.USER_TEXT,
                    latitude=46.2044,
                    longitude=6.1432,
                    country_code="CH",
                    admin_level="canton_capital",
                    provider=GeocoderProvider.GEONAMESCACHE,
                    confidence=0.94,
                    context_snippet="Breaking protests erupt in Geneva tonight",
                )
            ],
        )

        repo.mark_completed(
            created.id,
            status=AnalysisStatus.COMPLETED,
            overall_risk_score=0.72,
            risk_tier=RiskTier.HIGH,
            confidence=0.88,
            confidence_level=ConfidenceLevel.HIGH,
            fusion_payload={"risk_tier": "high"},
            report_payload={"analysis_id": str(created.id), "status": "completed"},
            processing_ms=340,
            completed_at=datetime.now(UTC) + timedelta(seconds=1),
        )
        analysis_id = created.id

    with session_scope(db_settings) as session:
        repo = AnalysisRepository(session)
        loaded = repo.get_by_id(analysis_id, include_relations=True)
        assert loaded is not None
        assert loaded.uploaded_file is not None
        assert loaded.uploaded_file.storage_key == f"media/raw/{analysis_id}.jpg"
        assert len(loaded.module_results) == 1
        assert len(loaded.extracted_locations) == 1

        cached_hit = repo.find_cached_by_sha256(sha, InputType.MEME)
        assert cached_hit is not None
        assert cached_hit.id == analysis_id

        history = repo.get_history_page(
            AnalysisHistoryQuery(
                page=1,
                page_size=10,
                input_type=InputType.MEME,
                risk_tier=RiskTier.HIGH,
                search="geneva",
            )
        )
        assert history.total == 1
        assert history.total_pages == 1
        assert history.has_next is False
        assert history.items[0].location_count == 1
        assert history.items[0].analysis_id == analysis_id

        assert repo.delete_by_id(analysis_id) is True
        assert repo.delete_by_id(analysis_id) is False

    with session_scope(db_settings) as session:
        assert session.get(Analysis, analysis_id) is None
        assert UploadedFileMetadataRepository(session).get_by_analysis_id(analysis_id) is None
        assert ModuleResultRepository(session).list_by_analysis(analysis_id) == []
        assert ExtractedLocationRepository(session).list_by_analysis(analysis_id) == []


def test_module_result_upsert_and_non_penalization_constraint(db_settings: Settings) -> None:
    """ModuleResultRepository upserts idempotently and DB blocks scores on unavailable modules."""
    with session_scope(db_settings) as session:
        analysis = AnalysisRepository(session).create(input_type=InputType.TEXT)
        mod_repo = ModuleResultRepository(session)

        first = mod_repo.upsert(
            analysis_id=analysis.id,
            module_name=ModalityName.NLP,
            status=ModuleStatus.PROCESSING,
            result_payload={"status": "processing"},
        )
        second = mod_repo.upsert(
            analysis_id=analysis.id,
            module_name=ModalityName.NLP,
            status=ModuleStatus.SUCCESS,
            risk_score=0.25,
            confidence=0.91,
            confidence_level=ConfidenceLevel.HIGH,
            result_payload={"status": "success", "risk_score": 0.25},
        )
        assert first.id == second.id
        assert len(mod_repo.list_by_analysis(analysis.id)) == 1
        analysis_id = analysis.id

    with pytest.raises(IntegrityError):
        with session_scope(db_settings) as session:
            ModuleResultRepository(session).upsert(
                analysis_id=analysis_id,
                module_name=ModalityName.VISION,
                status=ModuleStatus.UNAVAILABLE_MODEL,
                risk_score=0.5,
                confidence=0.5,
                result_payload={},
            )


def test_extracted_locations_replace_bbox_and_wgs84_constraints(db_settings: Settings) -> None:
    """ExtractedLocationRepository replaces pins, queries bounding boxes, and checks WGS-84."""
    with session_scope(db_settings) as session:
        analysis = AnalysisRepository(session).create(input_type=InputType.TEXT)
        loc_repo = ExtractedLocationRepository(session)

        loc_repo.replace_for_analysis(
            analysis.id,
            [
                ResolvedLocation(
                    surface_form="Paris",
                    resolved_name="Paris, France",
                    entity_type=LocationEntityType.GPE,
                    provenance=LocationProvenance.USER_TEXT,
                    latitude=48.8566,
                    longitude=2.3522,
                    country_code="FR",
                    provider=GeocoderProvider.GEONAMESCACHE,
                    confidence=0.95,
                ),
                ResolvedLocation(
                    surface_form="Tokyo",
                    resolved_name="Tokyo, Japan",
                    entity_type=LocationEntityType.GPE,
                    provenance=LocationProvenance.OCR_TEXT,
                    latitude=35.6762,
                    longitude=139.6503,
                    country_code="JP",
                    provider=GeocoderProvider.NOMINATIM,
                    confidence=0.92,
                ),
            ],
        )

        europe = loc_repo.list_in_bounding_box(
            min_lat=40.0,
            max_lat=55.0,
            min_lon=-5.0,
            max_lon=10.0,
        )
        assert [loc.surface_form for loc in europe] == ["Paris"]

        loc_repo.replace_for_analysis(
            analysis.id,
            [
                ResolvedLocation(
                    surface_form="London",
                    resolved_name="London, United Kingdom",
                    entity_type=LocationEntityType.GPE,
                    provenance=LocationProvenance.USER_TEXT,
                    latitude=51.5072,
                    longitude=-0.1276,
                    country_code="GB",
                    provider=GeocoderProvider.POSTGRES_CACHE,
                    confidence=0.97,
                )
            ],
        )
        current = loc_repo.list_by_analysis(analysis.id)
        assert [loc.surface_form for loc in current] == ["London"]
        analysis_id = analysis.id

    with pytest.raises(IntegrityError):
        with session_scope(db_settings) as session:
            session.add(
                ExtractedLocation(
                    analysis_id=analysis_id,
                    surface_form="Invalid",
                    resolved_name="Invalid Point",
                    entity_type=LocationEntityType.LOC,
                    provenance=LocationProvenance.USER_TEXT,
                    latitude=95.0,
                    longitude=0.0,
                    provider=GeocoderProvider.UNRESOLVED,
                    confidence=0.5,
                )
            )
            session.flush()


def test_uploaded_file_metadata_rejects_inline_blobs_oversize_and_duplicates(
    db_settings: Settings,
) -> None:
    """UploadedFileMetadataRepository enforces external keys, size caps, and uniqueness."""
    sha = "b" * 64
    with session_scope(db_settings) as session:
        a1 = AnalysisRepository(session).create(input_type=InputType.IMAGE)
        a2 = AnalysisRepository(session).create(input_type=InputType.IMAGE)
        file_repo = UploadedFileMetadataRepository(session)

        with pytest.raises(InputValidationError):
            file_repo.create(
                analysis_id=a1.id,
                original_filename="inline.png",
                storage_key="data:image/png;base64,AAAA",
                mime_type="image/png",
                size_bytes=128,
                sha256=sha,
            )

        with pytest.raises(PayloadTooLargeError):
            file_repo.create(
                analysis_id=a1.id,
                original_filename="huge.mp4",
                storage_key=f"media/raw/{a1.id}.mp4",
                mime_type="video/mp4",
                size_bytes=MAX_VIDEO_SIZE_BYTES + 1,
                sha256=sha,
            )

        created = file_repo.create(
            analysis_id=a1.id,
            original_filename="photo.png",
            storage_key=f"media/raw/{a1.id}.png",
            mime_type="image/png",
            size_bytes=2048,
            sha256=sha,
        )
        updated = file_repo.update_ela_storage_key(a1.id, f"media/ela/{a1.id}_ela.png")
        assert updated is not None
        assert updated.ela_storage_key == f"media/ela/{a1.id}_ela.png"
        assert file_repo.get_by_storage_key(created.storage_key) is not None
        assert len(file_repo.list_by_sha256(sha)) == 1
        a2_id = a2.id
        duplicate_key = created.storage_key

    with pytest.raises(IntegrityError):
        with session_scope(db_settings) as session:
            UploadedFileMetadataRepository(session).create(
                analysis_id=a2_id,
                original_filename="dup.png",
                storage_key=duplicate_key,
                mime_type="image/png",
                size_bytes=1024,
                sha256=sha,
            )


def test_repository_translates_operational_error_to_database_error(
    db_settings: Settings,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Repository methods roll back and raise DatabaseError when connection drops."""
    with session_scope(db_settings) as session:
        repo = AnalysisRepository(session)

        def _broken_scalar(*_args, **_kwargs):
            raise OperationalError("SELECT 1", {}, Exception("lost connection"))

        monkeypatch.setattr(session, "scalar", _broken_scalar)
        with pytest.raises(DatabaseError) as exc_info:
            repo.get_by_id(uuid4())
        assert exc_info.value.status_code == 503
        assert exc_info.value.error_code == ErrorCode.DATABASE_ERROR
