"""Health, liveness, readiness, OpenAPI, and model-free startup tests."""

import os
import subprocess
import sys

from app.core.config import REPO_ROOT, Settings
from app.dependencies import get_health_repository
from app.main import app, create_app
from app.repositories.base import ModelRegistryProbeResult
from fastapi.testclient import TestClient


class StubHealthRepository:
    """In-memory stub for HealthRepositoryProtocol."""

    def __init__(
        self,
        *,
        db_ok: bool,
        registry_status: str,
        models_registered: int = 0,
    ) -> None:
        self._db_ok = db_ok
        self._registry_status = registry_status
        self._models_registered = models_registered

    def check_database(self) -> bool:
        return self._db_ok

    def check_model_registry(self) -> ModelRegistryProbeResult:
        status = "loaded" if self._registry_status == "loaded" else "missing"
        return ModelRegistryProbeResult(
            status=status,
            models_registered=self._models_registered,
        )


def test_health_endpoint_returns_ok_and_request_id() -> None:
    """Health summary endpoint returns 200, metadata, timestamp, and X-Request-ID."""
    with TestClient(app) as client:
        response = client.get("/api/v1/health")

    assert response.status_code == 200
    assert response.headers.get("X-Request-ID")
    payload = response.json()
    assert payload["status"] == "ok"
    assert payload["version"] == "0.1.0"
    assert "service" in payload
    assert "environment" in payload
    assert "timestamp" in payload


def test_liveness_endpoint_returns_alive_without_dependencies() -> None:
    """Liveness probe succeeds immediately even if DB and registry are unavailable."""
    isolated_app = create_app(Settings(_env_file=None, model_registry_path="./missing.yaml"))
    isolated_app.dependency_overrides[get_health_repository] = lambda: StubHealthRepository(
        db_ok=False,
        registry_status="missing",
    )

    with TestClient(isolated_app) as client:
        response = client.get("/api/v1/health/live")

    assert response.status_code == 200
    payload = response.json()
    assert payload["status"] == "alive"
    assert payload["version"] == "0.1.0"
    assert "service" in payload
    assert "timestamp" in payload


def test_readiness_endpoint_reports_real_checks() -> None:
    """Readiness endpoint reports registry status and DB ping outcome."""
    with TestClient(app) as client:
        response = client.get("/api/v1/health/ready")

    payload = response.json()
    assert payload["status"] in ("ready", "degraded")
    assert response.status_code == (200 if payload["status"] == "ready" else 503)
    assert payload["checks"]["model_registry"] == "loaded"
    assert isinstance(payload["models_registered"], int)
    assert payload["models_registered"] >= 0
    assert isinstance(payload["registered_roles"], list)
    assert len(payload["registered_roles"]) == payload["models_registered"]
    assert payload["checks"]["database"] in ("connected", "unavailable")
    assert "timestamp" in payload


def test_readiness_endpoint_transitions_between_ready_and_degraded() -> None:
    """Readiness reports ready only when DB and model registry are both available."""
    cases = [
        (True, "loaded", 0, "ready", "connected", "loaded"),
        (False, "loaded", 0, "degraded", "unavailable", "loaded"),
        (True, "missing", 0, "degraded", "connected", "missing"),
    ]
    for db_ok, reg_status, count, expected_overall, expected_db, expected_reg in cases:
        test_app = create_app(Settings(_env_file=None))
        stub_repo = StubHealthRepository(
            db_ok=db_ok,
            registry_status=reg_status,
            models_registered=count,
        )
        test_app.dependency_overrides[get_health_repository] = lambda repo=stub_repo: repo
        with TestClient(test_app) as client:
            response = client.get("/api/v1/health/ready")
        assert response.status_code == (200 if expected_overall == "ready" else 503)
        payload = response.json()
        assert payload["status"] == expected_overall
        assert payload["checks"]["database"] == expected_db
        assert payload["checks"]["model_registry"] == expected_reg


def test_openapi_docs_and_error_schemas_are_generated() -> None:
    """OpenAPI v3 spec, Swagger UI, and ReDoc expose v1 health routes and ErrorResponse."""
    with TestClient(app) as client:
        schema_resp = client.get("/openapi.json")
        docs_resp = client.get("/docs")
        redoc_resp = client.get("/redoc")

    assert schema_resp.status_code == 200
    assert docs_resp.status_code == 200
    assert redoc_resp.status_code == 200

    schema = schema_resp.json()
    assert schema["openapi"].startswith("3.")
    assert "/api/v1/health" in schema["paths"]
    assert "/api/v1/health/live" in schema["paths"]
    assert "/api/v1/health/ready" in schema["paths"]
    assert "/api/v1/health/db" in schema["paths"]
    assert "ErrorResponse" in schema["components"]["schemas"]
    assert "ErrorDetail" in schema["components"]["schemas"]


def test_openapi_can_be_disabled_via_settings() -> None:
    """Setting openapi_enabled=False disables /openapi.json, /docs, and /redoc."""
    disabled_app = create_app(Settings(_env_file=None, openapi_enabled=False))
    with TestClient(disabled_app) as client:
        assert client.get("/openapi.json").status_code == 404
        assert client.get("/docs").status_code == 404
        assert client.get("/redoc").status_code == 404
        assert client.get("/").json()["docs_url"] is None


def test_backend_starts_without_ml_libraries_or_trained_models(monkeypatch) -> None:
    """Importing and booting app.main in a clean subprocess loads zero ML runtime packages."""
    backend_dir = REPO_ROOT / "backend"
    monkeypatch.setenv("PYTHONPATH", f"{REPO_ROOT}{os.pathsep}{backend_dir}")
    code = (
        "import sys, app.main; "
        "bad = [m for m in ('torch', 'transformers', 'easyocr', 'spacy', 'cv2') "
        "if m in sys.modules]; "
        "assert not bad, f'Unexpected ML modules imported: {bad}'"
    )
    subprocess.run([sys.executable, "-c", code], cwd=str(backend_dir), check=True)
