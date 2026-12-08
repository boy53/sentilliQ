"""Analysis request, response, and status schemas for FastAPI endpoints."""

from pydantic import Field

from shared.contracts import (
    SCHEMA_VERSION,
    AnalysisRequest,
    AnalysisResponse,
    AnalysisResults,
    ContractBaseModel,
    InputType,
    MediaInputMetadata,
    ModuleStageStatus,
    ProcessingStatus,
)
from shared.contracts.base import SemVerStr
from shared.contracts.verification import EvidenceVerificationResult


class TextAnalysisCreateRequest(ContractBaseModel):
    """JSON body accepted by POST /api/v1/analyze/text."""

    schema_version: SemVerStr = SCHEMA_VERSION
    input_type: InputType = InputType.TEXT
    text: str
    source_context: str | None = Field(default=None, max_length=500)
    skip_cache: bool = False


class UrlAnalysisCreateRequest(ContractBaseModel):
    """JSON body accepted by POST /api/v1/analyze/url."""

    schema_version: SemVerStr = SCHEMA_VERSION
    input_type: InputType = InputType.URL
    url: str = Field(min_length=1, max_length=2048)
    source_context: str | None = Field(default=None, max_length=500)
    skip_cache: bool = False


class FactVerifyRequest(ContractBaseModel):
    """Request for evidence verification without the text classifier's minimum length."""

    schema_version: SemVerStr = SCHEMA_VERSION
    claim: str = Field(min_length=1, max_length=5000)
    title: str | None = Field(default=None, max_length=300)
    source_context: str | None = Field(default=None, max_length=500)
    skip_cache: bool = False


class FactVerifyResponse(ContractBaseModel):
    """Cited verification and its persisted analysis report."""

    schema_version: SemVerStr = SCHEMA_VERSION
    claim: str
    verification: EvidenceVerificationResult
    analysis: AnalysisResponse


__all__ = [
    "AnalysisRequest",
    "AnalysisResponse",
    "AnalysisResults",
    "FactVerifyRequest",
    "FactVerifyResponse",
    "MediaInputMetadata",
    "ModuleStageStatus",
    "ProcessingStatus",
    "TextAnalysisCreateRequest",
    "UrlAnalysisCreateRequest",
]
