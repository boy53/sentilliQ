"""Paginated analysis history query and summary contracts."""

import math
from uuid import UUID

from pydantic import AwareDatetime, Field, model_validator

from shared.contracts.base import (
    SCHEMA_VERSION,
    ConfidenceScore,
    ContractBaseModel,
    NonNegativeInt,
    Score01,
    SemVerStr,
)
from shared.contracts.enums import AnalysisStatus, InputType, RiskTier


class AnalysisHistoryItem(ContractBaseModel):
    """Compact summary record displayed in the Analysis History explorer."""

    analysis_id: UUID
    input_type: InputType
    status: AnalysisStatus
    risk_tier: RiskTier | None = None
    overall_risk_score: Score01 | None = None
    confidence: ConfidenceScore | None = None
    title_or_snippet: str | None = Field(default=None, max_length=300)
    location_count: NonNegativeInt = 0
    created_at: AwareDatetime
    completed_at: AwareDatetime | None = None


class AnalysisHistoryQuery(ContractBaseModel):
    """Query parameters for filtering and paginating analysis history."""

    page: int = Field(default=1, ge=1)
    page_size: int = Field(default=20, ge=1, le=100)
    input_type: InputType | None = None
    status: AnalysisStatus | None = None
    risk_tier: RiskTier | None = None
    search: str | None = Field(default=None, max_length=200)


class AnalysisHistory(ContractBaseModel):
    """Paginated response envelope for past analysis summaries."""

    schema_version: SemVerStr = SCHEMA_VERSION
    items: list[AnalysisHistoryItem] = Field(default_factory=list)
    total: NonNegativeInt
    page: int = Field(ge=1)
    page_size: int = Field(ge=1, le=100)
    total_pages: NonNegativeInt
    has_next: bool

    @model_validator(mode="after")
    def _validate_pagination(self) -> "AnalysisHistory":
        if len(self.items) > self.page_size:
            raise ValueError("items length cannot exceed page_size")
        if len(self.items) > self.total:
            raise ValueError("items length cannot exceed total")

        expected_pages = 0 if self.total == 0 else math.ceil(self.total / self.page_size)
        if self.total_pages != expected_pages:
            raise ValueError(
                f"total_pages {self.total_pages} does not match expected {expected_pages}"
            )
        expected_has_next = self.page < expected_pages
        if self.has_next != expected_has_next:
            raise ValueError(
                f"has_next {self.has_next} does not match expected {expected_has_next}"
            )
        return self
