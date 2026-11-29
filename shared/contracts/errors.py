"""Standard API and module error response contracts."""

from uuid import UUID

from pydantic import AwareDatetime, Field

from shared.contracts.base import SCHEMA_VERSION, ContractBaseModel, SemVerStr
from shared.contracts.enums import ErrorCode


class ValidationIssue(ContractBaseModel):
    """Field-level validation failure detail."""

    field: str = Field(min_length=1, max_length=200)
    message: str = Field(min_length=1, max_length=500)
    code: str = Field(min_length=1, max_length=100)


class ErrorDetail(ContractBaseModel):
    """Structured error payload shared by module failures and HTTP error responses."""

    code: ErrorCode
    message: str = Field(min_length=1, max_length=1000)
    retryable: bool = False
    details: dict[str, str | int | float | bool | None] | None = None


class ErrorResponse(ContractBaseModel):
    """Canonical HTTP API error envelope."""

    schema_version: SemVerStr = SCHEMA_VERSION
    error: ErrorDetail
    issues: list[ValidationIssue] = Field(default_factory=list)
    request_id: str | None = Field(default=None, max_length=128)
    analysis_id: UUID | None = None
    timestamp: AwareDatetime
