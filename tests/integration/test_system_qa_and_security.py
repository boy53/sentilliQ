"""Comprehensive system QA, security, error-resilience, and integration tests."""

import io
import tempfile
import time
from collections.abc import Sequence
from pathlib import Path
from uuid import UUID, uuid4

import numpy as np
import pytest
from app.core.config import REPO_ROOT, Settings
from app.db.models import Analysis, Base, UploadedFileMetadata
from app.db.session import dispose_engine, get_engine
from app.dependencies import (
    get_fusion_service,
    get_geolocation_service,
    get_nlp_service,
    get_ocr_service,
    get_video_frame_sampler,
    get_vision_service,
)
from app.main import create_app
from app.utils.uploads import normalize_source_context, sanitize_upload_filename
from fastapi.testclient import TestClient
from PIL import Image
from pydantic import ValidationError
from sqlalchemy import text as sql_text
from sqlalchemy.exc import OperationalError
from sqlalchemy.orm import Session

from ai.fusion.inference.service import FusionService
from ai.geolocation.config import GeolocationConfig
from ai.geolocation.extraction.ner import LocationMention
from ai.geolocation.resolution.disambiguator import (
    disambiguate_candidates,
    extract_document_context,
)
from shared.contracts.enums import (
    ErrorCode,
    GeocoderProvider,
    InputType,
    LocationEntityType,
    LocationProvenance,
    ModuleStatus,
)
from shared.contracts.geolocation import GeolocationResult
from shared.contracts.nlp import NLPResult
from shared.contracts.ocr import OCRResult
from shared.contracts.vision import VisionResult
from shared.interfaces.geocoder import GeocodeCandidateRecord
from shared.interfaces.vision_service import SampledFrame


def _make_jpeg_bytes(*, size: tuple[int, int] = (64, 64)) -> bytes:
    img = Image.new("RGB", size, (80, 120, 175))
    buf = io.BytesIO()
    img.save(buf, format="JPEG", quality=90)
    return buf.getvalue()


def _make_mp4_bytes(*, num_frames: int = 8, fps: float = 4.0) -> bytes:
    import cv2

    with tempfile.TemporaryDirectory() as td:
        tmp_path = Path(td) / "clip.mp4"
        fourcc = cv2.VideoWriter_fourcc(*"mp4v")
        writer = cv2.VideoWriter(str(tmp_path), fourcc, fps, (64, 64))
        try:
            for idx in range(num_frames):
                frame = np.full((64, 64, 3), (idx * 25) % 255, dtype=np.uint8)
                writer.write(frame)
        finally:
            writer.release()
        return tmp_path.read_bytes()


def _create_isolated_app(
    tmp_path: Path,
    *,
    init_schema: bool = True,
    **setting_overrides: object,
) -> tuple[object, Path]:
    dispose_engine()
    tmp_path.mkdir(parents=True, exist_ok=True)
    db_file = tmp_path / "qa_system.db"
    storage_dir = tmp_path / "storage"
    settings = Settings(
        _env_file=None,
        database_url=f"sqlite:///{db_file.as_posix()}",
        media_storage_dir=str(storage_dir),
        geocoder_allow_live=False,
        verification_allow_live=False,
        **setting_overrides,
    )
    if init_schema:
        engine = get_engine(settings)
        Base.metadata.create_all(engine)
    app = create_app(settings)
    return app, storage_dir


def test_security_environment_settings_validation_and_secret_masking() -> None:
    """Settings blocks wildcard+credentials CORS and unsafe production configurations."""
    with pytest.raises(ValidationError, match="Wildcard '\\*'"):
        Settings(
            _env_file=None,
            cors_origins=["*"],
            cors_allow_credentials=True,
        )

    with pytest.raises(ValidationError, match="debug must be False"):
        Settings(
            _env_file=None,
            app_env="production",
            debug=True,
        )

    with pytest.raises(ValidationError, match="Placeholder POSTGRES_PASSWORD"):
        Settings(
            _env_file=None,
            app_env="production",
            postgres_user="postgres",
            postgres_password="CHANGE_ME_STRONG_PASSWORD",
            postgres_db="misinfo_db",
        )

    with pytest.raises(ValidationError, match="Placeholder password in DATABASE_URL"):
        Settings(
            _env_file=None,
            app_env="production",
            database_url="postgresql+psycopg://postgres:CHANGE_ME_STRONG_PASSWORD@db:5432/misinfo",
        )

    safe_prod = Settings(
        _env_file=None,
        app_env="production",
        debug=False,
        cors_origins=["https://verify.example.edu"],
        postgres_user="app_user",
        postgres_password="Sup3r$trong!UniquePassword99",
        postgres_db="misinfo_prod",
    )
    assert "Sup3r$trong!UniquePassword99" not in repr(safe_prod)
    assert "Sup3r$trong!UniquePassword99" not in repr(safe_prod.postgres_password)


def test_filename_sanitization_and_null_byte_guards() -> None:
    """Unsafe filenames, Windows device stems, ADS streams, and NUL bytes are neutralized."""
    cases = [
        ("../../etc/passwd", "image/jpeg"),
        ("..\\..\\Windows\\System32\\cmd.exe", "image/jpeg"),
        ("photo.jpg\\..\\..\\etc\\passwd", "image/jpeg"),
        ("exploit.html", "image/jpeg"),
        ("CON.jpg", "image/jpeg"),
        ("prn.secret.png", "image/png"),
        ("evil\x00name.png:Zone.Identifier", "image/png"),
        ("", "video/mp4"),
    ]
    for raw_name, mime in cases:
        sanitized = sanitize_upload_filename(raw_name, default_stem="upload", mime_type=mime)
        assert "/" not in sanitized
        assert "\\" not in sanitized
        assert ".." not in sanitized
        assert "\x00" not in sanitized
        assert ":" not in sanitized
        stem_head = Path(sanitized).stem.split(".", 1)[0].lower()
        assert stem_head not in {"con", "prn", "aux", "nul"}
        expected_ext = (
            ".mp4" if mime == "video/mp4" else (".png" if mime == "image/png" else ".jpg")
        )
        assert sanitized.endswith(expected_ext)

    with pytest.raises(Exception, match="must not exceed 500 characters"):
        normalize_source_context("a" * 501)


def test_validation_matrix_unsafe_filenames_and_authorized_media_access(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Test endpoint validations, filename sanitization, ELA auth, traversal, and symlinks."""
    app, storage_dir = _create_isolated_app(
        tmp_path,
        max_image_upload_bytes=120_000,
        max_video_upload_bytes=250_000,
        max_request_body_bytes=300_000,
    )
    try:
        with TestClient(app) as client:
            assert client.get("/").status_code == 200
            assert client.get("/api/v1/health/live").json()["status"] == "alive"
            assert client.get("/api/v1/health/db").status_code == 200

            # Negative and non-numeric Content-Length headers.
            neg_len = client.post(
                "/api/v1/analyze/text",
                content=b'{"text":"hello"}',
                headers={"Content-Type": "application/json", "Content-Length": "-5"},
            )
            assert neg_len.status_code == 400
            assert neg_len.json()["error"]["code"] == ErrorCode.VALIDATION_ERROR.value

            bad_len = client.post(
                "/api/v1/analyze/text",
                content=b'{"text":"hello"}',
                headers={"Content-Type": "application/json", "Content-Length": "abc"},
            )
            assert bad_len.status_code == 400
            assert bad_len.json()["error"]["code"] == ErrorCode.VALIDATION_ERROR.value

            # Oversize source_context (> 500 chars) and NUL bytes across text, image, video, search.
            valid_text = "x" * 60
            long_ctx_text = client.post(
                "/api/v1/analyze/text",
                json={"text": valid_text, "source_context": "c" * 501},
            )
            assert long_ctx_text.status_code == 422

            nul_text = client.post(
                "/api/v1/analyze/text",
                json={"text": f"{valid_text}\x00suffix"},
            )
            assert nul_text.status_code == 422
            assert nul_text.json()["error"]["code"] == ErrorCode.VALIDATION_ERROR.value

            nul_search = client.get("/api/v1/analyses?search=test%00drop")
            assert nul_search.status_code == 422

            long_text = client.post("/api/v1/analyze/text", json={"text": "a" * 10_001})
            assert long_text.status_code == 422
            assert long_text.json()["error"]["code"] == ErrorCode.TEXT_TOO_LONG.value

            jpeg_bytes = _make_jpeg_bytes(size=(64, 64))
            long_ctx_img = client.post(
                "/api/v1/analyze/image",
                files={"file": ("ok.jpg", jpeg_bytes, "image/jpeg")},
                data={"source_context": "s" * 501},
            )
            assert long_ctx_img.status_code == 422

            tiny_jpeg = _make_jpeg_bytes(size=(8, 8))
            tiny_resp = client.post(
                "/api/v1/analyze/image",
                files={"file": ("tiny.jpg", tiny_jpeg, "image/jpeg")},
            )
            assert tiny_resp.status_code == 422

            corrupt_jpeg = client.post(
                "/api/v1/analyze/image",
                files={"file": ("corrupt.jpg", b"\xff\xd8\xff\xe0corrupt-data", "image/jpeg")},
            )
            assert corrupt_jpeg.status_code == 422

            # Submit unsafe traversal filename -> persisted sanitized + valid ELA serving.
            safe_submit = client.post(
                "/api/v1/analyze/image",
                files={
                    "file": (
                        "../../etc/CON.html",
                        jpeg_bytes,
                        "image/jpeg",
                    )
                },
                data={"source_context": "  social post  "},
            )
            assert safe_submit.status_code == 200
            body = safe_submit.json()
            aid = UUID(body["analysis_id"])
            ela_url = body["results"]["vision"]["ela"]["artifact_url"]
            assert ela_url == f"/media/ela/{aid}.png"
            manip_weights = (
                REPO_ROOT
                / "model_artifacts"
                / "vision"
                / "dinov2_manipulation_baseline"
                / "model.safetensors"
            )
            if manip_weights.is_file():
                vision_payload = body["results"]["vision"]
                assert vision_payload["status"] in ("success", "low_confidence")
                assert vision_payload["manipulation"]["status"] in ("success", "low_confidence")
                assert vision_payload["manipulation"]["manipulation_score"] is not None
                assert vision_payload["deepfake"]["status"] == "missing_results"
                assert vision_payload["deepfake"]["faces_detected"] == 0
                assert vision_payload["visual_risk_score"] is not None
                assert vision_payload["model_meta"]["model_id"] == "dinov2-forensics-guard-tiny"
                assert body["final_result"]["overall_risk_score"] is not None

            with Session(get_engine(app.state.settings)) as session:
                file_row = session.query(UploadedFileMetadata).filter_by(analysis_id=aid).one()
                analysis_row = session.get(Analysis, aid)
                assert file_row.original_filename == "image.jpg"
                assert file_row.storage_key == f"uploads/{aid}.jpg"
                assert analysis_row is not None
                assert analysis_row.source_context == "social post"
                assert "/" not in (analysis_row.title_or_snippet or "")

            # Authorized ELA heatmap fetch succeeds with safe headers and PNG signature.
            ela_ok = client.get(ela_url)
            assert ela_ok.status_code == 200
            assert ela_ok.headers["content-type"] == "image/png"
            assert ela_ok.headers["x-content-type-options"] == "nosniff"
            assert ela_ok.content.startswith(b"\x89PNG\r\n\x1a\n")

            # Unauthorized/orphan ELA file on disk without DB Analysis record -> 404.
            orphan_id = uuid4()
            orphan_path = storage_dir / "ela" / f"{orphan_id}.png"
            orphan_path.write_bytes(ela_ok.content)
            orphan_resp = client.get(f"/media/ela/{orphan_id}.png")
            assert orphan_resp.status_code == 404
            assert orphan_resp.json()["error"]["code"] == ErrorCode.ANALYSIS_NOT_FOUND.value

            # Path traversal and arbitrary /media paths -> uniform 404, zero file leaks.
            for bad_path in (
                "/media/ela/../../.env.example",
                "/media/ela/..%2F..%2F.env.example.png",
                "/media/ela/not-a-uuid.png",
                "/media/uploads/secret.jpg",
                "/media/",
            ):
                bad_resp = client.get(bad_path)
                assert bad_resp.status_code == 404
                assert "POSTGRES_PASSWORD" not in bad_resp.text

            # Symlink target inside storage/ela pointing outside storage -> blocked with 404.
            sym_id = uuid4()
            sym_target = storage_dir / "ela" / f"{sym_id}.png"
            try:
                sym_target.symlink_to(REPO_ROOT / ".env.example")
            except OSError:
                sym_target.write_bytes(b"simulated-symlink-target")
                orig_is_symlink = Path.is_symlink
                monkeypatch.setattr(
                    Path,
                    "is_symlink",
                    lambda self: True if self == sym_target else orig_is_symlink(self),
                )
            sym_resp = client.get(f"/media/ela/{sym_id}.png")
            assert sym_resp.status_code == 404

            # After deleting analysis, ELA endpoint must deny further reads (404).
            del_resp = client.delete(f"/api/v1/analyses/{aid}")
            assert del_resp.status_code == 204
            after_del = client.get(ela_url)
            assert after_del.status_code == 404
    finally:
        dispose_engine()


def test_geolocation_word_boundary_disambiguation_regressions() -> None:
    """Substrings ('exhausting' vs 'austin', 'US' vs 'Australia') must not false-match."""
    exhausting_text = "After an exhausting summit in Georgia, diplomats paused talks."
    bare_georgia = LocationMention(
        surface_form="Georgia",
        normalized_name="Georgia",
        entity_type=LocationEntityType.GPE,
        provenance=LocationProvenance.USER_TEXT,
    )
    ctx = extract_document_context([bare_georgia], user_text=exhausting_text)
    assert "US" not in ctx.mentioned_countries
    assert "texas" not in ctx.mentioned_us_states

    us_qualifier = LocationMention(
        surface_form="Springfield",
        normalized_name="Springfield",
        entity_type=LocationEntityType.GPE,
        provenance=LocationProvenance.USER_TEXT,
        paired_qualifier="US",
    )
    candidates = [
        GeocodeCandidateRecord(
            name="Springfield",
            display_name="Springfield, New South Wales, Australia",
            latitude=-32.0,
            longitude=149.0,
            country_code="AU",
            country_name="Australia",
            state_or_admin="New South Wales",
            place_type="city",
            importance=0.90,
        ),
        GeocodeCandidateRecord(
            name="Springfield",
            display_name="Springfield, Illinois, United States",
            latitude=39.7817,
            longitude=-89.6501,
            country_code="US",
            country_name="United States",
            state_or_admin="Illinois",
            place_type="city",
            importance=0.65,
        ),
    ]
    resolved = disambiguate_candidates(
        us_qualifier,
        candidates,
        doc_context=extract_document_context([us_qualifier]),
        provider=GeocoderProvider.NOMINATIM,
        config=GeolocationConfig(),
    )
    assert resolved.country_code == "US"
    assert resolved.latitude == pytest.approx(39.7817)


def test_parallel_vision_ocr_shared_timeout_budget(tmp_path: Path) -> None:
    """Dual slow Vision + OCR workers share a single stage deadline (no 2x accumulation)."""

    class _SlowVision:
        def analyze(
            self,
            media_path: Path,
            *,
            input_type: InputType = InputType.IMAGE,
            declared_mime_type: str | None = None,
            shared_frames: Sequence[SampledFrame] | None = None,
            artifact_output_dir: Path | None = None,
            artifact_url_prefix: str | None = None,
        ) -> VisionResult:
            del media_path, input_type, declared_mime_type, shared_frames
            del artifact_output_dir, artifact_url_prefix
            time.sleep(1.20)
            return VisionResult(status=ModuleStatus.UNAVAILABLE_MODEL)

    class _SlowOCR:
        def extract(
            self,
            media_path: Path,
            *,
            input_type: InputType = InputType.IMAGE,
            declared_mime_type: str | None = None,
            shared_frames: Sequence[SampledFrame] | None = None,
            languages: Sequence[str] | None = None,
        ) -> OCRResult:
            del media_path, input_type, declared_mime_type, shared_frames, languages
            time.sleep(1.20)
            return OCRResult(status=ModuleStatus.UNAVAILABLE_MODEL)

    class _FastNLP:
        def analyze(self, *, user_text: str | None, ocr_text: str | None = None) -> NLPResult:
            del user_text, ocr_text
            return NLPResult(status=ModuleStatus.INSUFFICIENT_INPUT, alphabetic_token_count=0)

    class _FastGeo:
        def analyze(
            self,
            *,
            entities: object = None,
            user_text: str | None = None,
            ocr_text: str | None = None,
            exif_gps: object = None,
        ) -> GeolocationResult:
            del entities, user_text, ocr_text, exif_gps
            return GeolocationResult(status=ModuleStatus.MISSING_RESULTS)

    class _UnusedSampler:
        def sample(self, *args: object, **kwargs: object) -> object:
            raise AssertionError("Video sampler should not run for image inputs")

    empty_registry = tmp_path / "empty_registry.yaml"
    empty_registry.write_text("schema_version: '1.0'\nmodels: {}\n", encoding="utf-8")
    app, _ = _create_isolated_app(
        tmp_path,
        model_registry_path=str(empty_registry),
        module_timeout_seconds=0.10,
        image_analysis_timeout_seconds=5.0,
    )
    app.dependency_overrides[get_vision_service] = lambda: _SlowVision()
    app.dependency_overrides[get_ocr_service] = lambda: _SlowOCR()
    app.dependency_overrides[get_nlp_service] = lambda: _FastNLP()
    app.dependency_overrides[get_geolocation_service] = lambda: _FastGeo()
    app.dependency_overrides[get_video_frame_sampler] = lambda: _UnusedSampler()
    app.dependency_overrides[get_fusion_service] = lambda: FusionService()

    try:
        with TestClient(app) as client:
            assert client.get("/api/v1/health/live").status_code == 200
            t0 = time.perf_counter()
            resp = client.post(
                "/api/v1/analyze/image",
                files={"file": ("slow.jpg", _make_jpeg_bytes(), "image/jpeg")},
            )
            elapsed = time.perf_counter() - t0

        assert resp.status_code == 200
        body = resp.json()
        assert body["status"] == "partial"
        assert body["results"]["vision"]["error"]["code"] == ErrorCode.INFERENCE_TIMEOUT.value
        assert body["results"]["ocr"]["error"]["code"] == ErrorCode.INFERENCE_TIMEOUT.value
        assert body["processing_ms"] < 350
        assert elapsed < 1.10
    finally:
        app.dependency_overrides.clear()
        dispose_engine()


def test_database_failures_and_unhandled_error_sanitization(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Missing schema, operational drops, and internal exceptions return safe structured JSON."""
    # 1. Missing schema (ProgrammingError/OperationalError no such table) -> 503 DATABASE_ERROR.
    unmigrated_app, _ = _create_isolated_app(tmp_path / "unmigrated", init_schema=False)
    try:
        with TestClient(unmigrated_app, raise_server_exceptions=False) as client:
            r_text = client.post(
                "/api/v1/analyze/text",
                json={
                    "text": (
                        "Unmigrated schema database failure verification claim with more than "
                        "fifteen alphabetic words included and checked here."
                    )
                },
            )
            r_list = client.get("/api/v1/analyses")
            r_get = client.get(f"/api/v1/analyses/{uuid4()}")
            r_del = client.delete(f"/api/v1/analyses/{uuid4()}")
            for r in (r_text, r_list, r_get, r_del):
                assert r.status_code == 503
                payload = r.json()
                assert payload["error"]["code"] == ErrorCode.DATABASE_ERROR.value
                assert payload["error"]["retryable"] is True
                assert "SELECT" not in r.text and "INSERT" not in r.text
    finally:
        dispose_engine()

    # 2. Missing model registry file + OperationalError on write + sanitized internal 500 error.
    app, _ = _create_isolated_app(
        tmp_path / "missing_reg",
        model_registry_path="./model_artifacts/does_not_exist.yaml",
    )
    try:
        with TestClient(app, raise_server_exceptions=False) as client:
            ready = client.get("/api/v1/health/ready")
            assert ready.status_code == 503
            assert ready.json()["status"] == "degraded"
            assert ready.json()["checks"]["model_registry"] == "missing"

            # Video endpoint still functions gracefully even when registry is missing.
            vid_resp = client.post(
                "/api/v1/analyze/video",
                files={"file": ("clip.mp4", _make_mp4_bytes(), "video/mp4")},
            )
            assert vid_resp.status_code == 200
            assert vid_resp.json()["status"] == "partial"
            assert vid_resp.json()["final_result"]["overall_risk_score"] is None

            # Simulated OperationalError on DB ping / write returns 503 cleanly.
            with Session(get_engine(app.state.settings)) as s:
                assert s.execute(sql_text("SELECT 1")).scalar_one() == 1

            monkeypatch.setattr(
                "app.services.analysis_orchestrator.AnalysisOrchestrator._lookup_cached_response",
                lambda *args, **kwargs: (_ for _ in ()).throw(
                    OperationalError("SELECT", {}, Exception("INTERNAL_CONN_SECRET"))
                ),
            )
            db_drop = client.post(
                "/api/v1/analyze/text",
                json={
                    "text": (
                        "Database failure simulation statement containing more than fifteen "
                        "alphabetic words to bypass text length guards cleanly."
                    )
                },
            )
            assert db_drop.status_code == 503
            assert db_drop.json()["error"]["code"] == ErrorCode.DATABASE_ERROR.value
            assert "INTERNAL_CONN_SECRET" not in db_drop.text

            # Unexpected internal exception must not leak internal message string to clients.
            monkeypatch.setattr(
                "app.services.analysis_orchestrator.AnalysisOrchestrator._lookup_cached_response",
                lambda *args, **kwargs: (_ for _ in ()).throw(
                    RuntimeError("SENSITIVE_INTERNAL_DB_PATH_XYZ")
                ),
            )
            internal_err = client.post(
                "/api/v1/analyze/text",
                json={
                    "text": (
                        "Unhandled exception simulation statement containing more than fifteen "
                        "alphabetic words to test sanitized internal error handling."
                    )
                },
            )
            assert internal_err.status_code == 500
            assert internal_err.json()["error"]["code"] == ErrorCode.INFERENCE_FAILURE.value
            assert "SENSITIVE_INTERNAL_DB_PATH_XYZ" not in internal_err.text
    finally:
        app.dependency_overrides.clear()
        dispose_engine()

    # Keep unused protocol helper imports verified against orchestrator overrides.
    assert callable(get_nlp_service)
    assert callable(get_geolocation_service)
    assert callable(get_video_frame_sampler)
