"""Top-level v1 API router."""

from fastapi import APIRouter

from app.api.v1 import accounts, analyses, health, intelligence
from app.schemas.errors import ErrorResponse

STANDARD_ERROR_RESPONSES: dict[int | str, dict[str, object]] = {
    401: {"model": ErrorResponse, "description": "Authentication required"},
    403: {"model": ErrorResponse, "description": "Additional permissions required"},
    404: {"model": ErrorResponse, "description": "Requested analysis record not found"},
    413: {"model": ErrorResponse, "description": "Payload exceeds maximum upload size"},
    415: {"model": ErrorResponse, "description": "Unsupported media type"},
    422: {"model": ErrorResponse, "description": "Request or media validation failure"},
    500: {"model": ErrorResponse, "description": "Unexpected internal server error"},
    503: {"model": ErrorResponse, "description": "Database or model dependency unavailable"},
    504: {"model": ErrorResponse, "description": "Analysis execution timed out"},
}

api_router = APIRouter(responses=STANDARD_ERROR_RESPONSES)
api_router.include_router(health.router, tags=["health"])
api_router.include_router(accounts.router, tags=["accounts"])
api_router.include_router(intelligence.router, tags=["intelligence"])
api_router.include_router(analyses.router, tags=["analyses"])
api_router.include_router(analyses.verification_router, tags=["analyses"])
