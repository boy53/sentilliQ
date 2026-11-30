"""Cross-artifact tests verifying docs/JSON_EXAMPLES.md and TypeScript type parity."""

import re
from enum import StrEnum
from pathlib import Path

from shared.contracts import (
    SCHEMA_VERSION,
    AnalysisHistory,
    AnalysisRequest,
    AnalysisResponse,
    ErrorResponse,
    ProcessingStatus,
)
from shared.contracts import (
    enums as py_enums,
)

REPO_ROOT = Path(__file__).resolve().parents[2]
DOCS_EXAMPLES_PATH = REPO_ROOT / "docs" / "JSON_EXAMPLES.md"
TS_ENUMS_PATH = REPO_ROOT / "frontend" / "src" / "types" / "enums.ts"
TS_COMMON_PATH = REPO_ROOT / "frontend" / "src" / "types" / "common.ts"
TS_TYPES_DIR = REPO_ROOT / "frontend" / "src" / "types"

SCHEMA_MAP = {
    "AnalysisRequest": AnalysisRequest,
    "AnalysisResponse": AnalysisResponse,
    "ProcessingStatus": ProcessingStatus,
    "AnalysisHistory": AnalysisHistory,
    "ErrorResponse": ErrorResponse,
}


def test_docs_json_examples_validate_against_pydantic_schemas() -> None:
    """Every annotated JSON example in docs/JSON_EXAMPLES.md must validate cleanly."""
    markdown = DOCS_EXAMPLES_PATH.read_text(encoding="utf-8")
    pattern = re.compile(
        r"<!--\s*schema:\s*(\w+)\s*-->\s*```json\s*(.*?)\s*```",
        re.DOTALL,
    )
    matches = pattern.findall(markdown)
    assert len(matches) >= 9, "Expected at least 9 schema-annotated JSON examples"

    seen_schemas: set[str] = set()
    for schema_name, raw_json in matches:
        assert schema_name in SCHEMA_MAP, f"Unknown schema marker: {schema_name}"
        schema_cls = SCHEMA_MAP[schema_name]
        parsed = schema_cls.model_validate_json(raw_json)
        reparsed = schema_cls.model_validate_json(parsed.model_dump_json())
        assert reparsed == parsed
        seen_schemas.add(schema_name)

    assert seen_schemas == set(SCHEMA_MAP.keys())


def test_typescript_enums_and_interfaces_match_python_contracts() -> None:
    """Verify every Python StrEnum value and core contract interface exists in TypeScript."""
    ts_enums_text = TS_ENUMS_PATH.read_text(encoding="utf-8")
    ts_common_text = TS_COMMON_PATH.read_text(encoding="utf-8")

    assert f'SCHEMA_VERSION = "{SCHEMA_VERSION}"' in ts_common_text

    enum_classes = [
        obj
        for obj in vars(py_enums).values()
        if isinstance(obj, type) and issubclass(obj, StrEnum) and obj is not StrEnum
    ]
    assert len(enum_classes) == 13

    for enum_cls in enum_classes:
        assert f"export type {enum_cls.__name__}" in ts_enums_text
        for member in enum_cls:
            assert f'"{member.value}"' in ts_enums_text, (
                f"Missing enum member '{member.value}' for {enum_cls.__name__} in enums.ts"
            )

    all_ts_content = "\n".join(
        path.read_text(encoding="utf-8") for path in TS_TYPES_DIR.glob("*.ts")
    )
    expected_interfaces = [
        "AnalysisRequest",
        "AnalysisResponse",
        "NLPResult",
        "VisionResult",
        "OCRResult",
        "GeolocationResult",
        "FusionResult",
        "AnalysisHistory",
        "ProcessingStatus",
        "ErrorResponse",
        "ModelMetadata",
        "EvidenceVerificationResult",
        "EvidencePassage",
        "ClaimVerificationItem",
        "KnowledgeSourceResult",
        "UrlExtractionSummary",
    ]
    for interface_name in expected_interfaces:
        assert f"export interface {interface_name}" in all_ts_content


def test_frontend_services_match_backend_openapi_and_component_isolation() -> None:
    """Verify frontend service endpoints match FastAPI OpenAPI and UI avoids direct HTTP calls."""
    import sys

    backend_dir = REPO_ROOT / "backend"
    if str(backend_dir) not in sys.path:
        sys.path.insert(0, str(backend_dir))

    from app.main import app  # noqa: PLC0415

    openapi = app.openapi()
    paths: dict[str, dict[str, object]] = openapi["paths"]

    expected_routes = {
        ("/api/v1/health", "get"),
        ("/api/v1/health/ready", "get"),
        ("/api/v1/health/live", "get"),
        ("/api/v1/health/db", "get"),
        ("/api/v1/analyze/text", "post"),
        ("/api/v1/analyze/url", "post"),
        ("/api/v1/analyze/image", "post"),
        ("/api/v1/analyze/video", "post"),
        ("/api/v1/analyses", "get"),
        ("/api/v1/analyses/{analysis_id}", "get"),
        ("/api/v1/analyses/{analysis_id}", "delete"),
    }
    for path, method in expected_routes:
        assert path in paths, f"Missing OpenAPI route: {path}"
        assert method in paths[path], f"Missing OpenAPI method {method.upper()} for {path}"

    # Verify TextAnalysisCreateRequest & UrlAnalysisCreateRequest schema fields match TS types.
    schemas = openapi["components"]["schemas"]
    text_req_props = set(schemas["TextAnalysisCreateRequest"]["properties"].keys())
    assert text_req_props == {
        "schema_version",
        "input_type",
        "text",
        "source_context",
        "skip_cache",
    }
    url_req_props = set(schemas["UrlAnalysisCreateRequest"]["properties"].keys())
    assert url_req_props == {
        "schema_version",
        "input_type",
        "url",
        "source_context",
        "skip_cache",
    }

    # Verify multipart form field names on image & video endpoints match analysisService.ts.
    image_body_ref = paths["/api/v1/analyze/image"]["post"]["requestBody"]["content"][
        "multipart/form-data"
    ]["schema"]["$ref"]
    image_schema_name = image_body_ref.rsplit("/", 1)[-1]
    assert set(schemas[image_schema_name]["properties"].keys()) == {
        "file",
        "input_type",
        "text",
        "source_context",
        "skip_cache",
    }

    video_body_ref = paths["/api/v1/analyze/video"]["post"]["requestBody"]["content"][
        "multipart/form-data"
    ]["schema"]["$ref"]
    video_schema_name = video_body_ref.rsplit("/", 1)[-1]
    assert set(schemas[video_schema_name]["properties"].keys()) == {
        "file",
        "text",
        "source_context",
        "skip_cache",
    }

    # Verify service-layer isolation: React UI layers never import axios or call fetch().
    analysis_svc_text = (
        REPO_ROOT / "frontend" / "src" / "services" / "analysisService.ts"
    ).read_text(encoding="utf-8")
    health_svc_text = (REPO_ROOT / "frontend" / "src" / "services" / "healthService.ts").read_text(
        encoding="utf-8"
    )

    for endpoint in (
        "/analyze/text",
        "/analyze/url",
        "/analyze/image",
        "/analyze/video",
        "/analyses",
        "/analyses/${encodedId}",
    ):
        assert endpoint in analysis_svc_text
    for endpoint in ("/health", "/health/ready", "/health/live", "/health/db"):
        assert endpoint in health_svc_text

    ui_dirs = ("components", "features", "pages", "layouts", "hooks")
    src_root = REPO_ROOT / "frontend" / "src"
    for subdir in ui_dirs:
        for file_path in (src_root / subdir).rglob("*"):
            if file_path.suffix not in {".ts", ".tsx"}:
                continue
            content = file_path.read_text(encoding="utf-8")
            assert not re.search(r"""from\s+["']axios["']""", content), (
                f"Direct axios import found outside services/: {file_path}"
            )
            assert not re.search(r"""\bfetch\s*\(""", content), (
                f"Direct fetch() call found outside services/: {file_path}"
            )
