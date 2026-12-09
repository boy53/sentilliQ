"""Unit tests for RequestIDMiddleware, CORS, global exceptions, and upload limits."""

from typing import Annotated

import pytest
from app.core.config import Settings
from app.core.exceptions import NotFoundError, PayloadTooLargeError
from app.dependencies import RequestIDDep, validate_image_upload, validate_video_upload
from app.main import create_app
from app.schemas.errors import ErrorCode, ErrorResponse
from fastapi import Depends
from fastapi.testclient import TestClient
from pydantic import BaseModel

from shared.exceptions import InputValidationError, MediaValidationError, ServiceUnavailableError


class _EchoPayload(BaseModel):
    title: str
    count: int


def _build_test_app(*, max_request_body_bytes: int = 4096) -> TestClient:
    settings = Settings(
        _env_file=None,
        cors_origins=["http://localhost:5173"],
        max_image_upload_bytes=min(256, max_request_body_bytes),
        max_video_upload_bytes=min(1024, max_request_body_bytes),
        max_request_body_bytes=max_request_body_bytes,
        upload_chunk_size_bytes=4096,
    )
    test_app = create_app(settings)

    @test_app.get("/_test/context-id")
    def read_context_id(request_id: RequestIDDep) -> dict[str, str]:
        return {"request_id": request_id}

    @test_app.post("/_test/validate")
    def validate_payload(payload: _EchoPayload) -> dict[str, object]:
        return {"title": payload.title, "count": payload.count}

    @test_app.post("/_test/upload-image")
    async def upload_image(
        data: Annotated[bytes, Depends(validate_image_upload)],
    ) -> dict[str, int]:
        return {"size_bytes": len(data)}

    @test_app.post("/_test/upload-video")
    async def upload_video(
        data: Annotated[bytes, Depends(validate_video_upload)],
    ) -> dict[str, int]:
        return {"size_bytes": len(data)}

    @test_app.get("/_test/domain-input-error")
    def raise_input_error() -> None:
        raise InputValidationError("Claim text must be at least 50 characters.")

    @test_app.get("/_test/domain-media-error")
    def raise_media_error() -> None:
        raise MediaValidationError("Signature mismatch.")

    @test_app.get("/_test/domain-unavailable")
    def raise_unavailable() -> None:
        raise ServiceUnavailableError("Geocoder offline.")

    @test_app.get("/_test/app-not-found")
    def raise_not_found() -> None:
        raise NotFoundError(message="Analysis record missing.")

    @test_app.get("/_test/unhandled-crash")
    def raise_crash() -> None:
        raise RuntimeError("SECRET_INTERNAL_STACK_DETAIL")

    @test_app.get("/_test/payload-too-large")
    def raise_payload_too_large() -> None:
        raise PayloadTooLargeError(max_bytes=100, received_bytes=250)

    return TestClient(test_app, raise_server_exceptions=False)


def test_request_id_generation_preservation_and_sanitization() -> None:
    """RequestIDMiddleware generates UUIDs, preserves valid IDs, and replaces unsafe ones."""
    with _build_test_app() as client:
        generated = client.get("/_test/context-id")
        assert generated.status_code == 200
        gen_id = generated.headers["X-Request-ID"]
        assert generated.json()["request_id"] == gen_id
        assert len(gen_id) == 36

        custom = client.get("/_test/context-id", headers={"X-Request-ID": "req-abc_123.xyz"})
        assert custom.status_code == 200
        assert custom.headers["X-Request-ID"] == "req-abc_123.xyz"
        assert custom.json()["request_id"] == "req-abc_123.xyz"

        unsafe = client.get("/_test/context-id", headers={"X-Request-ID": "bad header value!@#"})
        assert unsafe.status_code == 200
        safe_id = unsafe.headers["X-Request-ID"]
        assert safe_id != "bad header value!@#"
        assert unsafe.json()["request_id"] == safe_id


def test_cors_allows_configured_origin_and_blocks_unknown_origin() -> None:
    """CORSMiddleware allows configured frontend origin and rejects unconfigured origins."""
    with _build_test_app() as client:
        preflight = client.options(
            "/api/v1/health",
            headers={
                "Origin": "http://localhost:5173",
                "Access-Control-Request-Method": "GET",
            },
        )
        assert preflight.status_code == 200
        assert preflight.headers.get("access-control-allow-origin") == "http://localhost:5173"

        allowed_get = client.get(
            "/api/v1/health",
            headers={"Origin": "http://localhost:5173"},
        )
        assert allowed_get.status_code == 200
        assert allowed_get.headers.get("access-control-allow-origin") == "http://localhost:5173"
        assert "X-Request-ID" in (allowed_get.headers.get("access-control-expose-headers") or "")

        disallowed = client.get(
            "/api/v1/health",
            headers={"Origin": "https://evil.example.com"},
        )
        assert disallowed.status_code == 200
        assert disallowed.headers.get("access-control-allow-origin") is None


def test_global_exception_handlers_emit_canonical_error_responses() -> None:
    """All HTTP, validation, domain, and unhandled errors return canonical ErrorResponse."""
    with _build_test_app() as client:
        not_found = client.get("/api/v1/does-not-exist", headers={"X-Request-ID": "trace-404"})
        assert not_found.status_code == 404
        assert not_found.headers["X-Request-ID"] == "trace-404"
        parsed_404 = ErrorResponse.model_validate(not_found.json())
        assert parsed_404.error.code == ErrorCode.ANALYSIS_NOT_FOUND
        assert parsed_404.request_id == "trace-404"

        invalid = client.post(
            "/_test/validate",
            json={"title": "ok", "count": "not-an-int"},
            headers={"X-Request-ID": "trace-422"},
        )
        assert invalid.status_code == 422
        assert invalid.headers["X-Request-ID"] == "trace-422"
        parsed_422 = ErrorResponse.model_validate(invalid.json())
        assert parsed_422.error.code == ErrorCode.VALIDATION_ERROR
        assert len(parsed_422.issues) >= 1
        assert parsed_422.issues[0].field == "body.count"

        input_err = client.get("/_test/domain-input-error")
        assert input_err.status_code == 422
        assert ErrorResponse.model_validate(input_err.json()).error.code == (
            ErrorCode.VALIDATION_ERROR
        )

        media_err = client.get("/_test/domain-media-error")
        assert media_err.status_code == 422
        assert ErrorResponse.model_validate(media_err.json()).error.code == (
            ErrorCode.MEDIA_SIGNATURE_MISMATCH
        )

        unavail_err = client.get("/_test/domain-unavailable")
        assert unavail_err.status_code == 503
        parsed_503 = ErrorResponse.model_validate(unavail_err.json())
        assert parsed_503.error.code == ErrorCode.MODEL_UNAVAILABLE
        assert parsed_503.error.retryable is True

        app_not_found = client.get("/_test/app-not-found")
        assert app_not_found.status_code == 404
        assert ErrorResponse.model_validate(app_not_found.json()).error.code == (
            ErrorCode.ANALYSIS_NOT_FOUND
        )

        crash = client.get("/_test/unhandled-crash", headers={"X-Request-ID": "trace-500"})
        assert crash.status_code == 500
        assert crash.headers["X-Request-ID"] == "trace-500"
        parsed_500 = ErrorResponse.model_validate(crash.json())
        assert parsed_500.error.code == ErrorCode.INTERNAL_ERROR
        assert "SECRET_INTERNAL_STACK_DETAIL" not in crash.text


def test_upload_size_limit_middleware_rejects_oversized_content_length() -> None:
    """UploadSizeLimitMiddleware returns 413 ErrorResponse before reading oversized bodies."""
    with _build_test_app(max_request_body_bytes=512) as client:
        oversized = client.post(
            "/_test/validate",
            content=b"x" * 1024,
            headers={
                "Content-Type": "application/json",
                "X-Request-ID": "trace-413",
            },
        )

    assert oversized.status_code == 413
    assert oversized.headers["X-Request-ID"] == "trace-413"
    parsed = ErrorResponse.model_validate(oversized.json())
    assert parsed.error.code == ErrorCode.PAYLOAD_TOO_LARGE
    assert parsed.request_id == "trace-413"


@pytest.mark.asyncio
async def test_upload_size_limit_middleware_rejects_oversized_stream_without_content_length() -> (
    None
):
    """Streamed requests lacking Content-Length still trigger 413 once max_body_bytes passes."""
    from app.middleware.upload_limits import UploadSizeLimitMiddleware

    async def dummy_app(scope, receive, send) -> None:
        while True:
            msg = await receive()
            if not msg.get("more_body", False):
                break
        await send({"type": "http.response.start", "status": 200, "headers": []})
        await send({"type": "http.response.body", "body": b"ok", "more_body": False})

    middleware = UploadSizeLimitMiddleware(dummy_app, max_body_bytes=100)
    chunks = [
        {"type": "http.request", "body": b"a" * 60, "more_body": True},
        {"type": "http.request", "body": b"b" * 60, "more_body": False},
    ]

    async def receive():
        return chunks.pop(0)

    sent_messages: list[dict[str, object]] = []

    async def send(message) -> None:
        sent_messages.append(message)

    scope = {
        "type": "http",
        "method": "POST",
        "path": "/upload",
        "headers": [],
        "state": {"request_id": "stream-413"},
    }
    await middleware(scope, receive, send)

    assert sent_messages[0]["status"] == 413
    body_bytes = sent_messages[1]["body"]
    assert isinstance(body_bytes, bytes)
    parsed = ErrorResponse.model_validate_json(body_bytes.decode("utf-8"))
    assert parsed.error.code == ErrorCode.PAYLOAD_TOO_LARGE
    assert parsed.request_id == "stream-413"


def test_upload_dependencies_enforce_mime_empty_and_size_limits() -> None:
    """Image and video upload dependencies reject bad MIME, empty files, and oversize files."""
    with _build_test_app(max_request_body_bytes=8192) as client:
        ok_img = client.post(
            "/_test/upload-image",
            files={"file": ("sample.png", b"\x89PNG\r\n\x1a\n" + b"0" * 32, "image/png")},
        )
        assert ok_img.status_code == 200
        assert ok_img.json()["size_bytes"] == 40

        bad_mime = client.post(
            "/_test/upload-image",
            files={"file": ("note.txt", b"hello world", "text/plain")},
        )
        assert bad_mime.status_code == 415
        assert ErrorResponse.model_validate(bad_mime.json()).error.code == (
            ErrorCode.UNSUPPORTED_MEDIA_TYPE
        )

        empty_file = client.post(
            "/_test/upload-image",
            files={"file": ("empty.png", b"", "image/png")},
        )
        assert empty_file.status_code == 422
        assert ErrorResponse.model_validate(empty_file.json()).error.code == (
            ErrorCode.VALIDATION_ERROR
        )

        too_big_image = client.post(
            "/_test/upload-image",
            files={"file": ("huge.jpg", b"a" * 300, "image/jpeg")},
        )
        assert too_big_image.status_code == 413
        assert ErrorResponse.model_validate(too_big_image.json()).error.code == (
            ErrorCode.PAYLOAD_TOO_LARGE
        )

        ok_video = client.post(
            "/_test/upload-video",
            files={"file": ("clip.mp4", b"v" * 512, "video/mp4")},
        )
        assert ok_video.status_code == 200
        assert ok_video.json()["size_bytes"] == 512

        too_big_video = client.post(
            "/_test/upload-video",
            files={"file": ("huge.mp4", b"v" * 1500, "video/mp4")},
        )
        assert too_big_video.status_code == 413
        assert ErrorResponse.model_validate(too_big_video.json()).error.code == (
            ErrorCode.PAYLOAD_TOO_LARGE
        )


def test_per_ip_rate_limit_blocks_31st_analyze_request_with_429() -> None:
    """Default 30 analyses/minute per IP allows 30 requests and rejects the 31st with HTTP 429."""
    from pydantic import ValidationError

    settings = Settings(
        _env_file=None,
        app_env="production",
        debug=False,
        cors_origins=["https://sentilliq.netlify.app"],
        database_url="postgresql://postgres:postgres@127.0.0.1:5432/misinfo_db",
        verify_model_checksums_on_startup=False,
        allow_public_verification=True,
    )
    assert settings.analyze_rate_limit_requests == 30
    assert settings.analyze_rate_limit_window_seconds == 60

    with pytest.raises(ValidationError, match="Wildcard '\\*'"):
        Settings(
            _env_file=None,
            app_env="production",
            debug=False,
            cors_origins=["*"],
            cors_allow_credentials=False,
        )

    app = create_app(settings)

    @app.post("/api/v1/analyze/ping")
    def analyze_ping() -> dict[str, bool]:
        return {"ok": True}

    with TestClient(app, client=("203.0.113.10", 50000)) as client:
        headers_ip_a = {"Origin": "https://sentilliq.netlify.app"}
        for _ in range(30):
            resp = client.post("/api/v1/analyze/ping", headers=headers_ip_a)
            assert resp.status_code == 200
            assert (
                resp.headers.get("access-control-allow-origin") == "https://sentilliq.netlify.app"
            )

        blocked = client.post("/api/v1/analyze/ping", headers=headers_ip_a)
        assert blocked.status_code == 429
        assert blocked.headers.get("retry-after") is not None
        assert blocked.headers.get("x-request-id") is not None
        assert blocked.headers.get("access-control-allow-origin") == "https://sentilliq.netlify.app"
        parsed = ErrorResponse.model_validate(blocked.json())
        assert parsed.error.code == ErrorCode.RATE_LIMIT_EXCEEDED
        assert parsed.error.retryable is True

        health_resp = client.get("/api/v1/health/live", headers=headers_ip_a)
        assert health_resp.status_code == 200

        blocked_verification = client.post(
            "/api/v1/verify",
            json={"claim": "The report can be verified."},
            headers={**headers_ip_a, "X-Forwarded-For": "198.51.100.77"},
        )
        assert blocked_verification.status_code == 429
        assert blocked_verification.json()["error"]["code"] == ErrorCode.RATE_LIMIT_EXCEEDED

        with TestClient(app, client=("198.51.100.77", 50001)) as other_client:
            invalid_verification = other_client.post("/api/v1/verify", json={})
            assert invalid_verification.status_code == 422

            other_ip_resp = other_client.post(
                "/api/v1/analyze/ping", headers={"Origin": "https://evil.example.com"}
            )
            assert other_ip_resp.status_code == 200
            assert other_ip_resp.headers.get("access-control-allow-origin") is None
