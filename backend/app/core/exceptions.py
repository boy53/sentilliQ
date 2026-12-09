"""Application exceptions and global FastAPI error handlers."""

from collections.abc import Mapping, Sequence
from typing import Any
from uuid import UUID

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from pydantic import ValidationError as PydanticValidationError
from sqlalchemy.exc import SQLAlchemyError
from starlette.exceptions import HTTPException as StarletteHTTPException

from app.core.config import Settings
from app.core.logging import get_logger
from app.schemas.errors import ErrorCode, ErrorDetail, ErrorResponse, ValidationIssue
from app.utils.context import generate_request_id, get_request_id
from app.utils.datetime import utc_now
from shared.exceptions import (
    DomainError,
    InputValidationError,
    MediaValidationError,
    ServiceUnavailableError,
)

logger = get_logger(__name__)

_HTTP_STATUS_ERROR_CODES: dict[int, ErrorCode] = {
    404: ErrorCode.ANALYSIS_NOT_FOUND,
    413: ErrorCode.PAYLOAD_TOO_LARGE,
    415: ErrorCode.UNSUPPORTED_MEDIA_TYPE,
    429: ErrorCode.RATE_LIMIT_EXCEEDED,
    503: ErrorCode.MODEL_UNAVAILABLE,
    504: ErrorCode.INFERENCE_TIMEOUT,
}


class AppError(DomainError):
    """Structured HTTP-mappable application exception."""

    def __init__(
        self,
        *,
        error_code: ErrorCode,
        status_code: int,
        message: str,
        retryable: bool = False,
        issues: list[ValidationIssue] | None = None,
        details: dict[str, str | int | float | bool | None] | None = None,
        analysis_id: UUID | None = None,
    ) -> None:
        super().__init__(message)
        self.error_code = error_code
        self.status_code = status_code
        self.message = message
        self.retryable = retryable
        self.issues = issues or []
        self.details = details
        self.analysis_id = analysis_id


class PayloadTooLargeError(AppError):
    """Raised when an upload or request payload exceeds configured size limits."""

    def __init__(
        self,
        *,
        max_bytes: int,
        received_bytes: int,
        message: str | None = None,
    ) -> None:
        resolved_message = message or (
            f"Uploaded payload exceeds maximum allowed size of {max_bytes} bytes."
        )
        super().__init__(
            error_code=ErrorCode.PAYLOAD_TOO_LARGE,
            status_code=413,
            message=resolved_message,
            retryable=False,
            details={"max_bytes": max_bytes, "received_bytes": received_bytes},
        )


class UnsupportedMediaTypeError(AppError):
    """Raised when an uploaded file's MIME type is not supported."""

    def __init__(
        self,
        *,
        message: str = "Unsupported media type.",
        details: dict[str, str | int | float | bool | None] | None = None,
    ) -> None:
        super().__init__(
            error_code=ErrorCode.UNSUPPORTED_MEDIA_TYPE,
            status_code=415,
            message=message,
            retryable=False,
            details=details,
        )


class MediaSignatureMismatchError(AppError):
    """Raised when file content bytes do not match declared MIME metadata."""

    def __init__(
        self,
        *,
        message: str = "Media file signature does not match declared MIME type.",
        details: dict[str, str | int | float | bool | None] | None = None,
    ) -> None:
        super().__init__(
            error_code=ErrorCode.MEDIA_SIGNATURE_MISMATCH,
            status_code=422,
            message=message,
            retryable=False,
            details=details,
        )


class NotFoundError(AppError):
    """Raised when a requested resource cannot be located."""

    def __init__(
        self,
        *,
        message: str = "Requested resource was not found.",
        analysis_id: UUID | None = None,
    ) -> None:
        super().__init__(
            error_code=ErrorCode.ANALYSIS_NOT_FOUND,
            status_code=404,
            message=message,
            retryable=False,
            analysis_id=analysis_id,
        )


class RateLimitExceededError(AppError):
    """Raised when client request rate limits are exceeded."""

    def __init__(
        self,
        *,
        message: str = "Rate limit exceeded. Please retry shortly.",
        details: dict[str, str | int | float | bool | None] | None = None,
    ) -> None:
        super().__init__(
            error_code=ErrorCode.RATE_LIMIT_EXCEEDED,
            status_code=429,
            message=message,
            retryable=True,
            details=details,
        )


class DatabaseError(AppError):
    """Raised when PostgreSQL persistence or connectivity fails."""

    def __init__(
        self,
        *,
        message: str = "Database operation failed.",
        details: dict[str, str | int | float | bool | None] | None = None,
    ) -> None:
        super().__init__(
            error_code=ErrorCode.DATABASE_ERROR,
            status_code=503,
            message=message,
            retryable=True,
            details=details,
        )


class ModelUnavailableError(AppError):
    """Raised when a requested model artifact or inference runtime is unavailable."""

    def __init__(
        self,
        *,
        message: str = "Requested inference model is currently unavailable.",
        details: dict[str, str | int | float | bool | None] | None = None,
    ) -> None:
        super().__init__(
            error_code=ErrorCode.MODEL_UNAVAILABLE,
            status_code=503,
            message=message,
            retryable=True,
            details=details,
        )


class InvalidInputTypeError(AppError):
    """Raised when the submission input_type is invalid for the endpoint."""

    def __init__(
        self,
        *,
        message: str = "Invalid input_type for this analysis endpoint.",
        details: dict[str, str | int | float | bool | None] | None = None,
    ) -> None:
        super().__init__(
            error_code=ErrorCode.INVALID_INPUT_TYPE,
            status_code=422,
            message=message,
            retryable=False,
            details=details,
        )


class TextLengthValidationError(AppError):
    """Raised when submitted text length falls outside permitted character limits."""

    def __init__(
        self,
        *,
        error_code: ErrorCode,
        message: str,
        details: dict[str, str | int | float | bool | None] | None = None,
    ) -> None:
        super().__init__(
            error_code=error_code,
            status_code=422,
            message=message,
            retryable=False,
            details=details,
        )


class VideoDurationExceededAppError(AppError):
    """Raised when uploaded video duration exceeds configured maximum seconds."""

    def __init__(
        self,
        *,
        message: str = "Uploaded video duration exceeds configured limit.",
        details: dict[str, str | int | float | bool | None] | None = None,
    ) -> None:
        super().__init__(
            error_code=ErrorCode.VIDEO_DURATION_EXCEEDED,
            status_code=422,
            message=message,
            retryable=False,
            details=details,
        )


class InferenceTimeoutError(AppError):
    """Raised when multimodal inference exceeds configured request timeout."""

    def __init__(
        self,
        *,
        message: str = "Analysis timed out before completion.",
        analysis_id: UUID | None = None,
    ) -> None:
        super().__init__(
            error_code=ErrorCode.INFERENCE_TIMEOUT,
            status_code=504,
            message=message,
            retryable=True,
            analysis_id=analysis_id,
        )


class InferenceExecutionError(AppError):
    """Raised when an unhandled inference runtime error interrupts execution."""

    def __init__(
        self,
        *,
        message: str = "Analysis execution failed due to an inference runtime error.",
        analysis_id: UUID | None = None,
    ) -> None:
        super().__init__(
            error_code=ErrorCode.INFERENCE_FAILURE,
            status_code=500,
            message=message,
            retryable=True,
            analysis_id=analysis_id,
        )


def resolve_request_id_from_request(request: Request) -> str:
    """Resolve the active request ID from request state, ContextVar, or fallback UUID4."""
    state_request_id = getattr(request.state, "request_id", None)
    if isinstance(state_request_id, str) and state_request_id:
        return state_request_id
    ctx_request_id = get_request_id()
    if ctx_request_id:
        return ctx_request_id
    return generate_request_id()


def format_validation_issues(errors: Sequence[Mapping[str, Any]]) -> list[ValidationIssue]:
    """Convert FastAPI/Pydantic validation errors into canonical ValidationIssue items."""
    issues: list[ValidationIssue] = []
    for err in errors:
        raw_loc = err.get("loc") or ("body",)
        field = ".".join(str(part) for part in raw_loc) if raw_loc else "body"
        message = str(err.get("msg") or "Invalid value.")
        code = str(err.get("type") or "validation_error")
        issues.append(
            ValidationIssue(
                field=(field or "body")[:200],
                message=(message or "Invalid value.")[:500],
                code=(code or "validation_error")[:100],
            )
        )
    return issues


def build_error_payload(
    *,
    code: ErrorCode,
    message: str,
    retryable: bool = False,
    issues: list[ValidationIssue] | None = None,
    details: dict[str, str | int | float | bool | None] | None = None,
    request_id: str | None = None,
    analysis_id: UUID | None = None,
) -> dict[str, Any]:
    """Build and validate a canonical ErrorResponse dictionary."""
    safe_message = (message or "An error occurred.")[:1000]
    response_model = ErrorResponse(
        error=ErrorDetail(
            code=code,
            message=safe_message,
            retryable=retryable,
            details=details,
        ),
        issues=issues or [],
        request_id=request_id[:128] if request_id else None,
        analysis_id=analysis_id,
        timestamp=utc_now(),
    )
    return response_model.model_dump(mode="json")


def error_json_response(
    *,
    status_code: int,
    code: ErrorCode,
    message: str,
    request_id: str,
    header_name: str,
    retryable: bool = False,
    issues: list[ValidationIssue] | None = None,
    details: dict[str, str | int | float | bool | None] | None = None,
    analysis_id: UUID | None = None,
) -> JSONResponse:
    """Create a canonical JSONResponse with the correlation header attached."""
    payload = build_error_payload(
        code=code,
        message=message,
        retryable=retryable,
        issues=issues,
        details=details,
        request_id=request_id,
        analysis_id=analysis_id,
    )
    return JSONResponse(
        status_code=status_code,
        content=payload,
        headers={header_name: request_id},
    )


def register_exception_handlers(app: FastAPI, settings: Settings) -> None:
    """Register global exception handlers mapping errors to canonical ErrorResponse."""
    header_name = settings.request_id_header

    @app.exception_handler(AppError)
    async def handle_app_error(request: Request, exc: AppError) -> JSONResponse:
        request_id = resolve_request_id_from_request(request)
        response = error_json_response(
            status_code=exc.status_code,
            code=exc.error_code,
            message=exc.message,
            request_id=request_id,
            header_name=header_name,
            retryable=exc.retryable,
            issues=exc.issues,
            details=exc.details,
            analysis_id=exc.analysis_id,
        )
        if exc.analysis_id is not None:
            response.headers["Cache-Control"] = "no-store"
            anonymous_cookie = getattr(request.state, "anonymous_analysis_cookie", None)
            if anonymous_cookie is not None:
                response.headers.append("Set-Cookie", anonymous_cookie)
        return response

    @app.exception_handler(InputValidationError)
    async def handle_input_validation_error(
        request: Request,
        exc: InputValidationError,
    ) -> JSONResponse:
        request_id = resolve_request_id_from_request(request)
        return error_json_response(
            status_code=422,
            code=ErrorCode.VALIDATION_ERROR,
            message=str(exc) or "Input validation failed.",
            request_id=request_id,
            header_name=header_name,
        )

    @app.exception_handler(MediaValidationError)
    async def handle_media_validation_error(
        request: Request,
        exc: MediaValidationError,
    ) -> JSONResponse:
        request_id = resolve_request_id_from_request(request)
        return error_json_response(
            status_code=422,
            code=ErrorCode.MEDIA_SIGNATURE_MISMATCH,
            message=str(exc) or "Media validation failed.",
            request_id=request_id,
            header_name=header_name,
        )

    @app.exception_handler(ServiceUnavailableError)
    async def handle_service_unavailable_error(
        request: Request,
        exc: ServiceUnavailableError,
    ) -> JSONResponse:
        request_id = resolve_request_id_from_request(request)
        return error_json_response(
            status_code=503,
            code=ErrorCode.MODEL_UNAVAILABLE,
            message=str(exc) or "Required service is unavailable.",
            request_id=request_id,
            header_name=header_name,
            retryable=True,
        )

    @app.exception_handler(RequestValidationError)
    async def handle_request_validation_error(
        request: Request,
        exc: RequestValidationError,
    ) -> JSONResponse:
        request_id = resolve_request_id_from_request(request)
        issues = format_validation_issues(exc.errors())
        return error_json_response(
            status_code=422,
            code=ErrorCode.VALIDATION_ERROR,
            message="Request validation failed.",
            request_id=request_id,
            header_name=header_name,
            issues=issues,
        )

    @app.exception_handler(PydanticValidationError)
    async def handle_pydantic_validation_error(
        request: Request,
        exc: PydanticValidationError,
    ) -> JSONResponse:
        request_id = resolve_request_id_from_request(request)
        issues = format_validation_issues(exc.errors())
        return error_json_response(
            status_code=422,
            code=ErrorCode.VALIDATION_ERROR,
            message="Payload validation failed.",
            request_id=request_id,
            header_name=header_name,
            issues=issues,
        )

    @app.exception_handler(StarletteHTTPException)
    async def handle_http_exception(
        request: Request,
        exc: StarletteHTTPException,
    ) -> JSONResponse:
        request_id = resolve_request_id_from_request(request)
        status_code = exc.status_code
        if status_code in _HTTP_STATUS_ERROR_CODES:
            error_code = _HTTP_STATUS_ERROR_CODES[status_code]
        elif status_code >= 500:
            error_code = ErrorCode.INTERNAL_ERROR
        else:
            error_code = ErrorCode.VALIDATION_ERROR

        detail_message = exc.detail if isinstance(exc.detail, str) else "HTTP request error."
        return error_json_response(
            status_code=status_code,
            code=error_code,
            message=detail_message,
            request_id=request_id,
            header_name=header_name,
            retryable=status_code in {429, 503, 504},
        )

    @app.exception_handler(SQLAlchemyError)
    async def handle_sqlalchemy_error(
        request: Request,
        exc: SQLAlchemyError,
    ) -> JSONResponse:
        request_id = resolve_request_id_from_request(request)
        logger.warning(
            "SQLAlchemy error translated at API boundary.",
            extra={"error_type": type(exc).__name__, "http_path": request.url.path},
        )
        return error_json_response(
            status_code=503,
            code=ErrorCode.DATABASE_ERROR,
            message="Database operation failed.",
            request_id=request_id,
            header_name=header_name,
            retryable=True,
            details={"reason": type(exc).__name__},
        )

    @app.exception_handler(Exception)
    async def handle_unhandled_exception(request: Request, exc: Exception) -> JSONResponse:
        request_id = resolve_request_id_from_request(request)
        logger.exception(
            "Unhandled server exception during request processing.",
            extra={
                "http_method": request.method,
                "http_path": request.url.path,
            },
        )
        return error_json_response(
            status_code=500,
            code=ErrorCode.INTERNAL_ERROR,
            message="An unexpected internal server error occurred.",
            request_id=request_id,
            header_name=header_name,
            retryable=False,
        )
