"""Asynchronous job polling and stage progress contracts."""

from uuid import UUID

from pydantic import AwareDatetime, Field, model_validator

from shared.contracts.base import SCHEMA_VERSION, ContractBaseModel, SemVerStr
from shared.contracts.enums import AnalysisStatus, InputType, ModuleStatus, PipelineStage
from shared.contracts.errors import ErrorDetail


class ModuleStageStatus(ContractBaseModel):
    """Per-module status snapshot surfaced during polling."""

    nlp: ModuleStatus = ModuleStatus.MISSING_RESULTS
    vision: ModuleStatus = ModuleStatus.MISSING_RESULTS
    ocr: ModuleStatus = ModuleStatus.MISSING_RESULTS
    geolocation: ModuleStatus = ModuleStatus.MISSING_RESULTS
    fusion: ModuleStatus = ModuleStatus.MISSING_RESULTS


class ProcessingStatus(ContractBaseModel):
    """Live status response returned for queued or in-flight analyses."""

    schema_version: SemVerStr = SCHEMA_VERSION
    analysis_id: UUID
    input_type: InputType
    status: AnalysisStatus
    stage: PipelineStage
    progress_percent: int = Field(ge=0, le=100)
    module_statuses: ModuleStageStatus = Field(default_factory=ModuleStageStatus)
    message: str | None = Field(default=None, max_length=500)
    poll_after_ms: int = Field(default=1500, ge=250, le=30000)
    created_at: AwareDatetime
    updated_at: AwareDatetime
    error: ErrorDetail | None = None

    @model_validator(mode="after")
    def _validate_status_transitions(self) -> "ProcessingStatus":
        if self.updated_at < self.created_at:
            raise ValueError("updated_at must be >= created_at")

        if self.status == AnalysisStatus.COMPLETED:
            if self.stage != PipelineStage.COMPLETED:
                raise ValueError("stage must be 'completed' when status is 'completed'")
            if self.progress_percent != 100:
                raise ValueError("progress_percent must be 100 when status is 'completed'")
            if self.error is not None:
                raise ValueError("error must be None when status is 'completed'")
        elif self.status == AnalysisStatus.FAILED:
            if self.stage != PipelineStage.FAILED:
                raise ValueError("stage must be 'failed' when status is 'failed'")
            if self.error is None:
                raise ValueError("error is required when status is 'failed'")

        return self
