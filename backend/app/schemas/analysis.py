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


__all__ = [
    "AnalysisRequest",
    "AnalysisResponse",
    "AnalysisResults",
    "MediaInputMetadata",
    "ModuleStageStatus",
    "ProcessingStatus",
    "TextAnalysisCreateRequest",
    "UrlAnalysisCreateRequest",
]
